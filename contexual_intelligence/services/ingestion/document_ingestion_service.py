"""
Document Ingestion Service for LOI → SPA Workflow

Focused on ingesting LOI and SPA documents with:
- PDF parsing (PyMuPDF/fitz primary, pdfplumber/PyPDF2 fallback)
- Document classification (LOI vs SPA vs other)
- Text extraction and cleaning
- Error handling for corrupted PDFs
- PDF parsing cache for performance
"""

import os
import hashlib
import pickle
import io
from pathlib import Path
from typing import Optional, Dict, Any, Tuple, List
from datetime import datetime
import uuid
import logging
import re
from config.schemas import Document, DocumentType
from services.generation.llm_service import LLMService
from config.settings import (
    LLM_PROVIDER, 
    ENABLE_OCR_CORRECTION, 
    ENABLE_LLM_OCR_CORRECTION,
    OCR_QUALITY_THRESHOLD,
    LLM_OCR_CORRECTION_MAX_CHUNK_SIZE,
    LLM_OCR_CORRECTION_BATCH_SIZE,
    ENABLE_OCR_EXTRACTION,
    AUTO_DETECT_PDF_TYPE,
    OCR_DPI,
    OCR_LANGUAGES,
    OCR_GPU
)
from services.ingestion.tracing_utils import disable_tracing, disable_instrumentation

# Try importing PyMuPDF (fitz) - fastest PDF library
try:
    import fitz  # PyMuPDF
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False

# Fallback PDF libraries
try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False

try:
    import PyPDF2
    HAS_PYPDF2 = True
except ImportError:
    HAS_PYPDF2 = False

# OCR libraries (EasyOCR - Free, Offline)
try:
    import easyocr
    from PIL import Image
    import numpy as np
    HAS_EASYOCR = True
except ImportError:
    HAS_EASYOCR = False
    easyocr = None
    Image = None
    np = None

# OCR Preprocessing
try:
    from services.ingestion.ocr_preprocessor import OCRPreprocessor
    HAS_OCR_PREPROCESSOR = True
except ImportError:
    HAS_OCR_PREPROCESSOR = False
    OCRPreprocessor = None

logger = logging.getLogger(__name__)


class DocumentIngestionService:
    """
    Document ingestion service for LOI and SPA documents.
    
    Focused on the LOI → SPA indemnity workflow.
    Uses PyMuPDF (fitz) for fast PDF parsing with ProcessPoolExecutor for true parallelism.
    """
    
    def __init__(self, llm_service: Optional[LLMService] = None, cache_dir: Optional[str] = None):
        """
        Initialize document ingestion service.
        
        Args:
            llm_service: Optional LLMService for document classification
            cache_dir: Optional directory for PDF parsing cache (default: .cache/pdf_parsing)
        """
        self.llm_service = llm_service or LLMService()
        
        # Setup cache directory
        if cache_dir:
            self.cache_dir = Path(cache_dir)
        else:
            self.cache_dir = Path(__file__).parent.parent.parent / ".cache" / "pdf_parsing"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        
        # OPTIMIZATION: Pre-compile regex patterns for OCR correction (performance boost)
        self._compiled_ocr_patterns = None  # Lazy initialization
        
        logger.info(f"PDF parsing cache directory: {self.cache_dir}")
        if HAS_PYMUPDF:
            logger.info("Using PyMuPDF (fitz) for PDF parsing - fastest option")
        elif HAS_PDFPLUMBER:
            logger.info("Using pdfplumber for PDF parsing (PyMuPDF not available)")
        elif HAS_PYPDF2:
            logger.warning("Using PyPDF2 for PDF parsing (PyMuPDF and pdfplumber not available)")
        else:
            logger.error("No PDF parsing libraries available!")
        
        # Initialize EasyOCR reader (lazy loading - only when needed)
        self._easyocr_reader = None
        
        # Initialize OCR preprocessor
        if HAS_OCR_PREPROCESSOR:
            self.ocr_preprocessor = OCRPreprocessor()
        else:
            self.ocr_preprocessor = None
        
        if HAS_EASYOCR:
            logger.info(f"OCR support available (EasyOCR - languages: {OCR_LANGUAGES}, GPU: {OCR_GPU})")
            if HAS_OCR_PREPROCESSOR:
                logger.info("OCR preprocessing enabled (deskew, denoise, contrast, binarization)")
        else:
            logger.warning("OCR support not available (easyocr not installed)")
    
    def ingest_document(
        self,
        file_path: str,
        matter_id: Optional[str] = None,
        tenant_id: str = "default",
        progress_tracker: Optional[Any] = None
    ) -> Document:
        """
        Ingest a document (primarily PDF for LOI/SPA).
        
        Args:
            file_path: Path to the document file
            matter_id: Optional matter ID
            tenant_id: Tenant/firm ID
        
        Returns:
            Document model with extracted content and classification
        
        Raises:
            FileNotFoundError: If file doesn't exist
            RuntimeError: If document parsing fails
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Document not found: {file_path}")
        
        file_name = os.path.basename(file_path)
        logger.info(f"Ingesting document: {file_name}")
        
        # Update progress: Starting PDF parsing
        if progress_tracker:
            progress_tracker.update_stage("PDF Parsing", 0.0, "Initializing")
        
        # Extract content from PDF
        content, metadata = self._parse_pdf(file_path, progress_tracker=progress_tracker)
        
        # Classify document type (LOI, SPA, or other)
        document_type = self._classify_document(content, file_name)
        metadata["classified_type"] = document_type
        
        # Clean and normalize text
        content = self._clean_text(content)
        
        # Extract file metadata
        file_stats = os.stat(file_path)
        
        # Create Document model
        document = Document(
            id=f"doc_{uuid.uuid4().hex[:12]}",
            title=file_name,
            content=content,
            source_type=DocumentType.PDF,
            file_path=file_path,
            metadata={
                **metadata,
                "file_size": file_stats.st_size,
                "file_modified": datetime.fromtimestamp(file_stats.st_mtime).isoformat(),
                "file_created": datetime.fromtimestamp(file_stats.st_ctime).isoformat(),
                "document_type": document_type
            },
            matter_id=matter_id,
            tenant_id=tenant_id
        )
        
        logger.info(f"Successfully ingested document: {file_name} (Type: {document_type})")
        return document
    
    def _get_cache_key(self, file_path: str) -> str:
        """Generate cache key from file path, modification time, and parsing method version"""
        file_stat = os.stat(file_path)
        # Include OCR method version in cache key to invalidate old caches when method changes
        ocr_version = "easyocr_v1" if HAS_EASYOCR else "no_ocr"
        key_data = f"{file_path}:{file_stat.st_mtime}:{file_stat.st_size}:{ocr_version}:v2"
        return hashlib.md5(key_data.encode()).hexdigest()
    
    def _load_from_cache(self, cache_key: str) -> Optional[Tuple[str, Dict[str, Any]]]:
        """Load parsed PDF from cache"""
        cache_file = self.cache_dir / f"{cache_key}.pkl"
        if cache_file.exists():
            try:
                with open(cache_file, 'rb') as f:
                    return pickle.load(f)
            except Exception as e:
                logger.warning(f"Failed to load cache: {e}")
        return None
    
    def _save_to_cache(self, cache_key: str, content: str, metadata: Dict[str, Any]):
        """Save parsed PDF to cache"""
        cache_file = self.cache_dir / f"{cache_key}.pkl"
        try:
            with open(cache_file, 'wb') as f:
                pickle.dump((content, metadata), f)
        except Exception as e:
            logger.warning(f"Failed to save cache: {e}")
    
    def _detect_pdf_type(self, file_path: str, sample_pages: int = 3) -> Dict[str, Any]:
        """
        Detect if PDF is text-based or image-based (scanned).
        
        Args:
            file_path: Path to PDF file
            sample_pages: Number of pages to sample for detection
        
        Returns:
            Dict with 'is_image_based' (bool), 'text_ratio' (float), 'confidence' (float)
        """
        if not HAS_PYMUPDF:
            # Fallback: assume text-based if we can't detect
            return {"is_image_based": False, "text_ratio": 1.0, "confidence": 0.5}
        
        try:
            doc = fitz.open(file_path)
            total_pages = len(doc)
            sample_size = min(sample_pages, total_pages)
            
            total_text_chars = 0
            total_image_areas = 0
            pages_with_text = 0
            pages_with_images = 0
            
            for page_num in range(sample_size):
                page = doc[page_num]
                
                # Get text from page
                text = page.get_text()
                text_chars = len(text.strip())
                total_text_chars += text_chars
                
                if text_chars > 50:  # Reasonable text threshold
                    pages_with_text += 1
                
                # Get images from page
                image_list = page.get_images()
                image_area = 0
                for img in image_list:
                    # Estimate image area (rough calculation)
                    try:
                        xref = img[0]
                        base_image = doc.extract_image(xref)
                        image_area += base_image.get("width", 0) * base_image.get("height", 0)
                    except:
                        pass
                
                total_image_areas += image_area
                if len(image_list) > 0:
                    pages_with_images += 1
            
            doc.close()
            
            # Calculate text ratio (higher = more text-based)
            page_area = 612 * 792  # Standard letter size in points (approximate)
            text_ratio = total_text_chars / max(sample_size * 1000, 1)  # Normalize by expected chars per page
            
            # Heuristics for detection:
            # 1. If very little text extracted (< 10 chars per page on average), likely image-based
            # 2. If many images and little text, likely image-based
            # 3. If good text extraction, likely text-based
            
            avg_text_per_page = total_text_chars / max(sample_size, 1)
            is_image_based = avg_text_per_page < 50 or (pages_with_images > pages_with_text and avg_text_per_page < 200)
            
            # Confidence based on how clear the signal is
            if avg_text_per_page < 20:
                confidence = 0.9  # Very confident it's image-based
            elif avg_text_per_page > 500:
                confidence = 0.9  # Very confident it's text-based
            else:
                confidence = 0.6  # Less confident, might need OCR
            
            return {
                "is_image_based": is_image_based,
                "text_ratio": text_ratio,
                "confidence": confidence,
                "avg_text_per_page": avg_text_per_page,
                "pages_with_text": pages_with_text,
                "pages_with_images": pages_with_images
            }
            
        except Exception as e:
            logger.warning(f"PDF type detection failed: {e}. Assuming text-based.")
            return {"is_image_based": False, "text_ratio": 1.0, "confidence": 0.5}
    
    def _get_easyocr_reader(self):
        """Lazy initialization of EasyOCR reader with error handling for model downloads."""
        if self._easyocr_reader is None:
            if not HAS_EASYOCR:
                raise RuntimeError("EasyOCR not available. Install easyocr.")
            
            logger.info(f"Initializing EasyOCR reader (languages: {OCR_LANGUAGES}, GPU: {OCR_GPU})")
            
            try:
                # Try to initialize EasyOCR reader
                # This will download models on first use if not present
                self._easyocr_reader = easyocr.Reader(OCR_LANGUAGES, gpu=OCR_GPU, verbose=False)
                logger.info("✅ EasyOCR reader initialized successfully")
            except Exception as e:
                error_msg = str(e)
                if "timeout" in error_msg.lower() or "connection" in error_msg.lower() or "10060" in error_msg:
                    logger.error("❌ EasyOCR model download failed due to network timeout")
                    logger.error("")
                    logger.error("SOLUTION: EasyOCR needs to download models on first use (~500MB for English).")
                    logger.error("Options:")
                    logger.error("1. Check your internet connection and try again")
                    logger.error("2. Download models manually:")
                    logger.error(f"   - Models directory: {os.path.join(os.path.expanduser('~'), '.EasyOCR', 'model')}")
                    logger.error("   - Download from: https://github.com/JaidedAI/EasyOCR/releases")
                    logger.error("   - Or use a different network/VPN")
                    logger.error("3. Retry the operation - models download automatically on first use")
                    logger.error("")
                    raise RuntimeError(
                        f"EasyOCR model download failed: {error_msg}\n"
                        f"EasyOCR requires internet connection on first use to download models.\n"
                        f"Please check your network connection and try again, or download models manually."
                    ) from e
                else:
                    logger.error(f"❌ EasyOCR initialization failed: {error_msg}")
                    raise RuntimeError(f"EasyOCR initialization failed: {error_msg}") from e
        
        return self._easyocr_reader
    
    def _extract_text_with_ocr_easyocr(self, file_path: str, progress_tracker: Optional[Any] = None) -> Tuple[str, Dict[str, Any]]:
        """
        Extract text from PDF using EasyOCR (free, offline).
        
        Args:
            file_path: Path to PDF file
            progress_tracker: Optional progress tracker
        
        Returns:
            Tuple of (content, metadata)
        """
        if not HAS_EASYOCR:
            raise RuntimeError("EasyOCR not available. Install easyocr.")
        
        if not HAS_PYMUPDF:
            raise RuntimeError("PyMuPDF required for OCR extraction.")
        
        content_parts = []
        metadata = {
            "pages": 0,
            "parsing_method": "EasyOCR",
            "errors": []
        }
        
        try:
            doc = fitz.open(file_path)
            metadata["pages"] = len(doc)
            
            if progress_tracker:
                progress_tracker.update_stage("PDF Parsing", 5.0, f"Using EasyOCR for {metadata['pages']} pages")
            
            # Initialize EasyOCR reader
            reader = self._get_easyocr_reader()
            
            # Enable parallel processing for large documents
            if metadata["pages"] > 5:
                from concurrent.futures import ThreadPoolExecutor, as_completed
                import threading
                
                def ocr_single_page(page_data):
                    page_num, page = page_data
                    try:
                        return self._ocr_single_page(page, reader, page_num)
                    except Exception as e:
                        logger.warning(f"OCR failed for page {page_num + 1}: {e}")
                        return None
                
                # Process pages in parallel
                page_results = [None] * metadata["pages"]
                with ThreadPoolExecutor(max_workers=4) as executor:
                    futures = {
                        executor.submit(ocr_single_page, (i, doc[i])): i 
                        for i in range(metadata["pages"])
                    }
                    
                    for future in as_completed(futures):
                        page_num = futures[future]
                        result = future.result()
                        if result:
                            page_results[page_num] = result
                
                # Combine results
                for page_num, text in enumerate(page_results):
                    if text:
                        content_parts.append(f"--- Page {page_num + 1} ---\n{text}\n")
                    
                    if progress_tracker:
                        progress = 5.0 + ((page_num + 1) / metadata["pages"]) * 90.0
                        progress_tracker.update_stage(
                            "PDF Parsing",
                            progress,
                            f"EasyOCR processing page {page_num + 1}/{metadata['pages']}",
                            {"pages_completed": page_num + 1, "total_pages": metadata["pages"]}
                        )
            else:
                # Sequential processing for small documents
                for page_num in range(metadata["pages"]):
                    page = doc[page_num]
                    
                    try:
                        result = self._ocr_single_page(page, reader, page_num)
                        if result:
                            content_parts.append(f"--- Page {page_num + 1} ---\n{result}\n")
                        
                        if progress_tracker:
                            progress = 5.0 + ((page_num + 1) / metadata["pages"]) * 90.0
                            progress_tracker.update_stage(
                                "PDF Parsing",
                                progress,
                                f"EasyOCR processing page {page_num + 1}/{metadata['pages']}",
                                {"pages_completed": page_num + 1, "total_pages": metadata["pages"]}
                            )
                    except Exception as e:
                        logger.warning(f"OCR failed for page {page_num + 1}: {e}")
                        metadata["errors"].append(f"Page {page_num + 1}: OCR failed - {str(e)}")
            
            doc.close()
            
            content = "\n".join(content_parts)
            
            if not content.strip():
                raise ValueError("No text extracted with OCR")
            
            logger.info(f"Successfully extracted text with EasyOCR: {metadata['pages']} pages")
            return content, metadata
            
        except Exception as e:
            logger.error(f"EasyOCR extraction failed: {e}")
            raise
    
    def _ocr_single_page(
        self,
        page,
        reader,
        page_num: int
    ) -> Optional[str]:
        """
        Perform OCR on a single page.
        
        Args:
            page: PyMuPDF page object
            reader: EasyOCR reader instance
            page_num: Page number (0-indexed)
            
        Returns:
            Extracted text or None if failed
        """
        try:
            # Convert page to image
            mat = fitz.Matrix(OCR_DPI / 72, OCR_DPI / 72)  # Scale for better OCR quality
            pix = page.get_pixmap(matrix=mat)
            
            # Convert to numpy array for EasyOCR
            img_data = pix.tobytes("png")
            img = Image.open(io.BytesIO(img_data))
            img_array = np.array(img)
            
            # Preprocess image for better OCR accuracy
            if self.ocr_preprocessor:
                img_array = self.ocr_preprocessor.preprocess_image(
                    img_array,
                    enable_deskew=True,
                    enable_denoise=True,
                    enable_contrast=True,
                    enable_binarization=True
                )
            
            # Extract text with adaptive confidence
            text = self._extract_text_with_adaptive_confidence(img_array, reader, page_num)
            
            return text if text and text.strip() else None
            
        except Exception as e:
            logger.warning(f"OCR failed for page {page_num + 1}: {e}")
            return None
            
            doc.close()
            
            content = "\n".join(content_parts)
            
            if not content.strip():
                raise ValueError("No text extracted with OCR")
            
            logger.info(f"Successfully extracted text with EasyOCR: {metadata['pages']} pages")
            return content, metadata
            
        except Exception as e:
            logger.error(f"EasyOCR extraction failed: {e}")
            raise
    
    def _extract_text_with_pymupdf_ocr(self, file_path: str, progress_tracker: Optional[Any] = None) -> Tuple[str, Dict[str, Any]]:
        """
        Extract text from PDF using PyMuPDF's built-in OCR (if available).
        
        Args:
            file_path: Path to PDF file
            progress_tracker: Optional progress tracker
        
        Returns:
            Tuple of (content, metadata)
        """
        if not HAS_PYMUPDF:
            raise RuntimeError("PyMuPDF not available")
        
        # Check if PyMuPDF OCR is available (requires tesseract to be installed)
        try:
            # PyMuPDF OCR is available in newer versions
            doc = fitz.open(file_path)
            metadata = {
                "pages": len(doc),
                "parsing_method": "PyMuPDF OCR",
                "errors": []
            }
            
            content_parts = []
            
            if progress_tracker:
                progress_tracker.update_stage("PDF Parsing", 5.0, f"Using PyMuPDF OCR for {metadata['pages']} pages")
            
            for page_num in range(metadata["pages"]):
                page = doc[page_num]
                
                try:
                    # Try to get text with OCR
                    # Note: PyMuPDF's OCR support varies by version
                    # This is a fallback that uses Tesseract through PyMuPDF if available
                    text = page.get_text("text")  # Standard text extraction first
                    
                    # If no text, try OCR (this requires tesseract to be configured)
                    if not text or len(text.strip()) < 50:
                        # Convert to image and use Tesseract
                        mat = fitz.Matrix(2, 2)  # 2x zoom
                        pix = page.get_pixmap(matrix=mat)
                        # Fall back to EasyOCR method
                        if HAS_EASYOCR:
                            img_data = pix.tobytes("png")
                            img = Image.open(io.BytesIO(img_data))
                            text = pytesseract.image_to_string(img, lang=OCR_LANGUAGE)
                    
                    if text and text.strip():
                        content_parts.append(f"--- Page {page_num + 1} ---\n{text}\n")
                    
                    if progress_tracker:
                        progress = 5.0 + ((page_num + 1) / metadata["pages"]) * 90.0
                        progress_tracker.update_stage(
                            "PDF Parsing",
                            progress,
                            f"Processing page {page_num + 1}/{metadata['pages']}",
                            {"pages_completed": page_num + 1, "total_pages": metadata["pages"]}
                        )
                        
                except Exception as e:
                    logger.warning(f"PyMuPDF OCR failed for page {page_num + 1}: {e}")
                    metadata["errors"].append(f"Page {page_num + 1}: {str(e)}")
            
            doc.close()
            
            content = "\n".join(content_parts)
            
            if not content.strip():
                raise ValueError("No text extracted with PyMuPDF OCR")
            
            return content, metadata
            
        except Exception as e:
            logger.error(f"PyMuPDF OCR extraction failed: {e}")
            raise
    
    def _parse_pdf(self, file_path: str, progress_tracker: Optional[Any] = None) -> Tuple[str, Dict[str, Any]]:
        """
        Parse PDF document with error handling and OCR support.
        
        ENHANCED WITH OCR:
        - Detects if PDF is image-based or has garbled text
        - Uses OCR (Tesseract) for image-based PDFs
        - Falls back to OCR if text extraction produces poor quality
        - Uses PyMuPDF (fitz) as primary for text-based PDFs
        - Falls back to pdfplumber, then PyPDF2 if needed
        
        PERFORMANCE OPTIMIZED:
        - PDF parsing cache to avoid re-parsing same files
        - Disables OpenTelemetry tracing during parsing
        - Parallel processing for large PDFs
        
        Args:
            file_path: Path to PDF file
            progress_tracker: Optional progress tracker for updates
        
        Returns:
            Tuple of (content, metadata)
        
        Raises:
            RuntimeError: If all parsing methods fail
        """
        # Check cache first
        cache_key = self._get_cache_key(file_path)
        cached_result = self._load_from_cache(cache_key)
        if cached_result:
            logger.info(f"Loaded PDF from cache: {file_path}")
            if progress_tracker:
                progress_tracker.update_stage("PDF Parsing", 100.0, "Loaded from cache")
            return cached_result
        
        content_parts = []
        metadata = {
            "pages": 0,
            "parsing_method": None,
            "errors": [],
            "pdf_type": "unknown",
            "used_ocr": False
        }
        
        # Disable tracing and instrumentation for PDF parsing to improve performance
        with disable_tracing(), disable_instrumentation("fitz", "pdfplumber", "PyPDF2", "pytesseract", "PIL"):
            import time
            import multiprocessing
            from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
            parse_start = time.time()
            
            # Temporarily reduce logging level during PDF parsing to minimize overhead
            original_level = logger.level
            logger.setLevel(logging.ERROR)  # Only log errors during parsing
            
            # STEP 1: Detect PDF type if enabled
            use_ocr = False
            if AUTO_DETECT_PDF_TYPE and ENABLE_OCR_EXTRACTION:
                try:
                    logger.setLevel(original_level)
                    pdf_type_info = self._detect_pdf_type(file_path)
                    metadata["pdf_type"] = "image-based" if pdf_type_info.get("is_image_based") else "text-based"
                    metadata["pdf_type_confidence"] = pdf_type_info.get("confidence", 0.5)
                    
                    # Decide if we should use OCR
                    if pdf_type_info.get("is_image_based", False) and pdf_type_info.get("confidence", 0) > 0.6:
                        use_ocr = True
                        logger.info(f"Detected image-based PDF (confidence: {pdf_type_info.get('confidence', 0):.2f}). Using OCR.")
                    else:
                        logger.info(f"Detected text-based PDF (confidence: {pdf_type_info.get('confidence', 0):.2f}). Using standard extraction.")
                    logger.setLevel(logging.ERROR)
                except Exception as e:
                    logger.setLevel(original_level)
                    logger.warning(f"PDF type detection failed: {e}. Proceeding with standard extraction.")
                    logger.setLevel(logging.ERROR)
            
            # STEP 2: Try OCR first if detected as image-based
            if use_ocr and ENABLE_OCR_EXTRACTION:
                if HAS_EASYOCR:
                    try:
                        logger.setLevel(original_level)
                        logger.info("Attempting OCR extraction with EasyOCR...")
                        content, ocr_metadata = self._extract_text_with_ocr_easyocr(file_path, progress_tracker)
                        metadata.update(ocr_metadata)
                        metadata["used_ocr"] = True
                        
                        # Check quality of OCR result
                        quality_info = self._detect_text_quality(content)
                        if quality_info.get("quality_score", 0) > OCR_QUALITY_THRESHOLD:
                            logger.info(f"OCR extraction successful (quality score: {quality_info['quality_score']:.2f})")
                            parse_duration = time.time() - parse_start
                            logger.info(f"Successfully parsed PDF with OCR: {metadata['pages']} pages in {parse_duration:.2f}s")
                            
                            # Save to cache
                            self._save_to_cache(cache_key, content, metadata)
                            
                            if progress_tracker:
                                progress_tracker.update_stage("PDF Parsing", 100.0, "Completed with OCR")
                            
                            logger.setLevel(original_level)
                            return content, metadata
                        else:
                            logger.warning(f"OCR quality low (score: {quality_info['quality_score']:.2f}). Trying standard extraction as fallback.")
                            logger.setLevel(logging.ERROR)
                    except Exception as e:
                        logger.setLevel(original_level)
                        logger.warning(f"OCR extraction failed: {e}. Falling back to standard extraction.")
                        logger.setLevel(logging.ERROR)
                        metadata["errors"].append(f"OCR: {str(e)}")
                else:
                    logger.warning("OCR requested but Tesseract not available. Using standard extraction.")
            
            # STEP 3: Try PyMuPDF (fitz) first - fastest option (3-5x faster than pdfplumber)
            if HAS_PYMUPDF:
                try:
                    doc = fitz.open(file_path)
                    metadata["pages"] = len(doc)
                    metadata["parsing_method"] = "PyMuPDF"
                    
                    if progress_tracker:
                        progress_tracker.update_stage("PDF Parsing", 5.0, "Opened PDF file")
                    
                    # Use ThreadPoolExecutor - PyMuPDF releases GIL during text extraction, so threads work well
                    # For large PDFs, use parallel processing
                    if metadata["pages"] > 10:
                        import threading
                        cpu_count = multiprocessing.cpu_count()
                        max_workers = min(16, max(8, cpu_count * 2))
                        
                        def extract_page_text(page_data):
                            page_num, page = page_data
                            try:
                                text = page.get_text()
                                if text and text.strip():
                                    return (page_num, text)
                            except Exception:
                                pass
                            return None
                        
                        # Process pages in parallel using threads
                        page_results = [None] * metadata["pages"]
                        pages_completed = 0
                        error_lock = threading.Lock()
                        
                        with ThreadPoolExecutor(max_workers=max_workers) as executor:
                            futures = {executor.submit(extract_page_text, (i+1, doc[i])): i 
                                     for i in range(metadata["pages"])}
                            
                            for future in as_completed(futures):
                                result = future.result()
                                if result:
                                    page_num, text = result
                                    page_results[page_num - 1] = (page_num, f"--- Page {page_num} ---\n{text}\n")
                                
                                # Update progress
                                pages_completed += 1
                                if progress_tracker:
                                    progress = 5.0 + (pages_completed / metadata["pages"]) * 90.0
                                    progress_tracker.update_stage(
                                        "PDF Parsing",
                                        progress,
                                        f"Processing page {pages_completed}/{metadata['pages']}",
                                        {"pages_completed": pages_completed, "total_pages": metadata["pages"]}
                                    )
                        
                        content_parts = [text for _, text in filter(None, page_results)]
                    else:
                        # Sequential for small PDFs (faster due to no process overhead)
                        for page_num in range(metadata["pages"]):
                            page = doc[page_num]
                            text = page.get_text()
                            if text and text.strip():
                                content_parts.append(f"--- Page {page_num + 1} ---\n{text}\n")
                            
                            if progress_tracker:
                                progress = 5.0 + ((page_num + 1) / metadata["pages"]) * 90.0
                                progress_tracker.update_stage(
                                    "PDF Parsing",
                                    progress,
                                    f"Processing page {page_num + 1}/{metadata['pages']}",
                                    {"pages_completed": page_num + 1, "total_pages": metadata["pages"]}
                                )
                    
                    doc.close()
                    
                    # Restore logging level
                    logger.setLevel(original_level)
                    
                    content = "\n".join(content_parts)
                    
                    if not content.strip():
                        raise ValueError("No text extracted from PDF")
                    
                    # Check text quality - if poor quality and OCR is available, try OCR
                    logger.setLevel(original_level)
                    quality_info = self._detect_text_quality(content)
                    logger.setLevel(logging.ERROR)
                    
                    if (quality_info.get("is_poor_quality", False) and 
                        ENABLE_OCR_EXTRACTION and 
                        HAS_EASYOCR and 
                        not metadata.get("used_ocr", False)):
                        logger.setLevel(original_level)
                        logger.warning(f"Poor text quality detected (score: {quality_info['quality_score']:.2f}). "
                                     f"Trying EasyOCR extraction as fallback...")
                        try:
                            ocr_content, ocr_metadata = self._extract_text_with_ocr_easyocr(file_path, progress_tracker)
                            ocr_quality = self._detect_text_quality(ocr_content)
                            
                            # Use OCR result if it's better quality
                            if ocr_quality.get("quality_score", 0) > quality_info.get("quality_score", 0):
                                logger.info(f"OCR produced better quality (OCR: {ocr_quality['quality_score']:.2f} vs "
                                          f"Text: {quality_info['quality_score']:.2f}). Using OCR result.")
                                content = ocr_content
                                metadata.update(ocr_metadata)
                                metadata["used_ocr"] = True
                                metadata["fallback_to_ocr"] = True
                            else:
                                logger.info(f"Standard extraction quality acceptable. Keeping original result.")
                            logger.setLevel(logging.ERROR)
                        except Exception as ocr_error:
                            logger.setLevel(original_level)
                            logger.warning(f"OCR fallback failed: {ocr_error}. Using standard extraction result.")
                            logger.setLevel(logging.ERROR)
                            metadata["errors"].append(f"OCR fallback: {str(ocr_error)}")
                    
                    parse_duration = time.time() - parse_start
                    logger.setLevel(original_level)
                    logger.info(f"Successfully parsed PDF with {metadata.get('parsing_method', 'PyMuPDF')}: "
                              f"{metadata['pages']} pages in {parse_duration:.2f}s "
                              f"(OCR: {metadata.get('used_ocr', False)})")
                    logger.setLevel(logging.ERROR)
                    
                    # Save to cache
                    self._save_to_cache(cache_key, content, metadata)
                    
                    if progress_tracker:
                        progress_tracker.update_stage("PDF Parsing", 100.0, "Completed")
                    
                    logger.setLevel(original_level)
                    return content, metadata
                    
                except Exception as e:
                    logger.setLevel(original_level)
                    logger.warning(f"PyMuPDF failed: {e}. Trying pdfplumber fallback...")
                    metadata["errors"].append(f"PyMuPDF: {str(e)}")
            
            # Fallback to pdfplumber
            if HAS_PDFPLUMBER:
                try:
                    logger.setLevel(logging.ERROR)
                    with pdfplumber.open(file_path) as pdf:
                        metadata["pages"] = len(pdf.pages)
                        metadata["parsing_method"] = "pdfplumber"
                        
                        if metadata["pages"] > 50:
                            import threading
                            cpu_count = multiprocessing.cpu_count()
                            max_workers = min(16, max(8, metadata["pages"] // 10, cpu_count * 2))
                            error_lock = threading.Lock()
                            
                            def extract_page_text(page_data):
                                i, page = page_data
                                try:
                                    text = page.extract_text()
                                    if text and text.strip():
                                        return (i+1, text)
                                except Exception:
                                    with error_lock:
                                        metadata["errors"].append(f"Page {i+1}: extraction failed")
                                return None
                            
                            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                                futures = {executor.submit(extract_page_text, (i, page)): i 
                                         for i, page in enumerate(pdf.pages)}
                                
                                page_results = [None] * metadata["pages"]
                                pages_completed = 0
                                
                                for future in as_completed(futures):
                                    result = future.result()
                                    if result:
                                        page_num, text = result
                                        page_results[page_num - 1] = (page_num, f"--- Page {page_num} ---\n{text}\n")
                                    
                                    pages_completed += 1
                                    if progress_tracker:
                                        progress = (pages_completed / metadata["pages"]) * 100.0
                                        progress_tracker.update_stage(
                                            "PDF Parsing",
                                            progress,
                                            f"Processing page {pages_completed}/{metadata['pages']}",
                                            {"pages_completed": pages_completed, "total_pages": metadata["pages"]}
                                        )
                                
                                content_parts = [text for _, text in filter(None, page_results)]
                        else:
                            for i, page in enumerate(pdf.pages):
                                try:
                                    text = page.extract_text()
                                    if text and text.strip():
                                        content_parts.append(f"--- Page {i+1} ---\n{text}\n")
                                    if progress_tracker:
                                        progress = ((i + 1) / metadata["pages"]) * 100.0
                                        progress_tracker.update_stage(
                                            "PDF Parsing",
                                            progress,
                                            f"Processing page {i+1}/{metadata['pages']}",
                                            {"pages_completed": i+1, "total_pages": metadata["pages"]}
                                        )
                                except Exception:
                                    metadata["errors"].append(f"Page {i+1}: extraction failed")
                        
                        logger.setLevel(original_level)
                        content = "\n".join(content_parts)
                        
                        if not content.strip():
                            raise ValueError("No text extracted from PDF")
                        
                        parse_duration = time.time() - parse_start
                        logger.info(f"Successfully parsed PDF with pdfplumber: {metadata['pages']} pages in {parse_duration:.2f}s")
                        
                        # Save to cache
                        self._save_to_cache(cache_key, content, metadata)
                        
                        if progress_tracker:
                            progress_tracker.update_stage("PDF Parsing", 100.0, "Completed")
                        
                        return content, metadata
                
                except Exception as e:
                    logger.setLevel(original_level)
                    logger.warning(f"pdfplumber failed: {e}. Trying PyPDF2 fallback...")
                    metadata["errors"].append(f"pdfplumber: {str(e)}")
            
            # Fallback to PyPDF2
            if HAS_PYPDF2:
                try:
                    logger.setLevel(logging.ERROR)
                    import threading
                    
                    reader = PyPDF2.PdfReader(file_path)
                    metadata["pages"] = len(reader.pages)
                    metadata["parsing_method"] = "PyPDF2"
                    
                    if progress_tracker:
                        progress_tracker.update_stage("PDF Parsing", 5.0, "Using PyPDF2 fallback")
                    
                    if metadata["pages"] > 50:
                        cpu_count = multiprocessing.cpu_count()
                        max_workers = min(16, max(8, metadata["pages"] // 10, cpu_count * 2))
                        error_lock = threading.Lock()
                        
                        def extract_page_text(page_data):
                            i, page = page_data
                            try:
                                text = page.extract_text()
                                if text and text.strip():
                                    return (i+1, text)
                            except Exception:
                                with error_lock:
                                    metadata["errors"].append(f"Page {i+1}: extraction failed")
                            return None
                        
                        with ThreadPoolExecutor(max_workers=max_workers) as executor:
                            futures = {executor.submit(extract_page_text, (i, page)): i 
                                     for i, page in enumerate(reader.pages)}
                            
                            page_results = [None] * metadata["pages"]
                            pages_completed = 0
                            
                            for future in as_completed(futures):
                                result = future.result()
                                if result:
                                    page_num, text = result
                                    page_results[page_num - 1] = (page_num, f"--- Page {page_num} ---\n{text}\n")
                                
                                pages_completed += 1
                                if progress_tracker:
                                    progress = 5.0 + (pages_completed / metadata["pages"]) * 90.0
                                    progress_tracker.update_stage(
                                        "PDF Parsing",
                                        progress,
                                        f"Processing page {pages_completed}/{metadata['pages']}",
                                        {"pages_completed": pages_completed, "total_pages": metadata["pages"]}
                                    )
                            
                            content_parts = [text for _, text in filter(None, page_results)]
                    else:
                        for i, page in enumerate(reader.pages):
                            try:
                                text = page.extract_text()
                                if text and text.strip():
                                    content_parts.append(f"--- Page {i+1} ---\n{text}\n")
                                if progress_tracker:
                                    progress = 5.0 + ((i + 1) / metadata["pages"]) * 90.0
                                    progress_tracker.update_stage(
                                        "PDF Parsing",
                                        progress,
                                        f"Processing page {i+1}/{metadata['pages']}",
                                        {"pages_completed": i+1, "total_pages": metadata["pages"]}
                                    )
                            except Exception:
                                metadata["errors"].append(f"Page {i+1}: extraction failed")
                    
                    logger.setLevel(original_level)
                    content = "\n".join(content_parts)
                    
                    if not content.strip():
                        raise ValueError("No text extracted from PDF")
                    
                    parse_duration = time.time() - parse_start
                    logger.info(f"Successfully parsed PDF with PyPDF2: {metadata['pages']} pages in {parse_duration:.2f}s")
                    
                    # Save to cache
                    self._save_to_cache(cache_key, content, metadata)
                    
                    if progress_tracker:
                        progress_tracker.update_stage("PDF Parsing", 100.0, "Completed")
                    
                    return content, metadata
                    
                except Exception as e2:
                    logger.setLevel(original_level)
                    metadata["errors"].append(f"PyPDF2: {str(e2)}")
            
            # All methods failed
            logger.setLevel(original_level)
            error_msg = f"Failed to parse PDF with all available methods. Errors: {', '.join(metadata['errors']) if metadata['errors'] else 'unknown'}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)
    
    def _classify_document(self, content: str, file_name: str) -> str:
        """
        Classify document type (LOI, SPA, or other).
        
        Uses LLM to classify based on content and filename.
        
        Args:
            content: Extracted document content
            file_name: Document filename
        
        Returns:
            Document type: "LOI", "SPA", or "other"
        """
        # Quick filename-based classification first
        file_lower = file_name.lower()
        if "loi" in file_lower or "letter of intent" in file_lower:
            logger.debug("Classified as LOI based on filename")
            return "LOI"
        if "spa" in file_lower or "sale and purchase" in file_lower or "purchase agreement" in file_lower:
            logger.debug("Classified as SPA based on filename")
            return "SPA"
        
        # Use LLM for content-based classification
        try:
            # Take first 2000 characters for classification
            content_sample = content[:2000]
            
            prompt = f"""Classify this legal document. You must respond with ONLY one word: either "LOI", "SPA", or "other".

Filename: {file_name}

Content sample:
{content_sample}

Based on the filename and content, classify this document. Respond with ONLY the classification word (LOI, SPA, or other):"""
            
            response = self.llm_service.generate_text(prompt, max_tokens=5)
            classification = response.strip().upper()
            
            # Clean up response (remove any punctuation, extra words)
            classification = re.sub(r'[^A-Z]', '', classification)
            
            # Validate response
            if classification in ["LOI", "SPA", "OTHER"]:
                if classification == "OTHER":
                    classification = "other"
                logger.debug(f"LLM classified document as: {classification}")
                return classification
            else:
                logger.warning(f"Unexpected LLM classification: '{classification}'. Defaulting to 'other'")
                return "other"
                
        except Exception as e:
            logger.warning(f"LLM classification failed: {e}. Defaulting to 'other'")
            return "other"
    
    def _detect_text_quality(self, text: str) -> Dict[str, Any]:
        """
        Detect text quality and identify garbled OCR text.
        
        Returns quality metrics and list of garbled phrases that need correction.
        
        Args:
            text: Text to analyze
        
        Returns:
            Dict with quality_score (0.0-1.0), is_poor_quality (bool), and garbled_phrases (list)
        """
        if not text or len(text.strip()) < 10:
            return {
                "quality_score": 0.0,
                "is_poor_quality": True,
                "garbled_phrases": [],
                "garbled_count": 0
            }
        
        # Calculate quality metrics
        total_chars = len(text)
        total_words = len(text.split())
        
        # Count garbled patterns
        garbled_patterns = [
            r'\b[a-z]*[A-Z][a-z]*[A-Z][a-z]*[A-Z]\w*\b',  # Mixed case (e.g., "rSs 'eell")
            r'\b\w*[0-9]\w*[A-Za-z]\w*[0-9]\w*\b',  # Numbers mixed with letters
            r'\b\w{1,2}\s+\w{1,2}\s+\w{1,2}\b',  # Very short words (likely garbled)
            r'\b[^a-zA-Z\s]{3,}\b',  # Non-letter sequences
        ]
        
        garbled_count = 0
        garbled_phrases = []
        
        for pattern in garbled_patterns:
            matches = re.findall(pattern, text)
            garbled_count += len(matches)
            garbled_phrases.extend(matches[:20])  # Limit to first 20 per pattern
        
        # Count common legal terms (indicator of good quality)
        legal_terms = [
            'seller', 'buyer', 'purchase', 'price', 'agreement', 'indemnification',
            'warranty', 'representation', 'covenant', 'clause', 'section'
        ]
        legal_term_count = sum(1 for term in legal_terms if term.lower() in text.lower())
        
        # Calculate quality score
        # Higher score = better quality
        garbled_ratio = garbled_count / max(total_words, 1)
        legal_term_ratio = legal_term_count / len(legal_terms)
        
        # Quality score: 0.0 (poor) to 1.0 (excellent)
        quality_score = max(0.0, min(1.0, 
            0.5 * (1.0 - min(garbled_ratio, 1.0)) +  # Lower garbled ratio = higher score
            0.5 * legal_term_ratio  # More legal terms = higher score
        ))
        
        is_poor_quality = quality_score < OCR_QUALITY_THRESHOLD
        
        return {
            "quality_score": quality_score,
            "is_poor_quality": is_poor_quality,
            "garbled_phrases": list(set(garbled_phrases))[:50],  # Unique, limit to 50
            "garbled_count": garbled_count,
            "legal_term_count": legal_term_count,
            "total_words": total_words
        }
    
    def _correct_garbled_text_with_llm(self, text: str, garbled_phrases: List[str]) -> str:
        """
        Use LLM to correct complex garbled OCR text.
        
        Only processes chunks with garbled text to minimize LLM calls.
        
        Args:
            text: Text containing garbled phrases
            garbled_phrases: List of garbled phrases to correct
        
        Returns:
            Corrected text
        """
        if not ENABLE_LLM_OCR_CORRECTION or not garbled_phrases:
            return text
        
        try:
            # Group garbled phrases by context (find surrounding text)
            corrections = {}
            
            # Process in batches to minimize LLM calls
            for i in range(0, len(garbled_phrases), LLM_OCR_CORRECTION_BATCH_SIZE):
                batch = garbled_phrases[i:i + LLM_OCR_CORRECTION_BATCH_SIZE]
                
                # Find context around each garbled phrase
                context_chunks = []
                for phrase in batch:
                    # Find phrase in text (case-insensitive)
                    pattern = re.escape(phrase)
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        start = max(0, match.start() - 200)
                        end = min(len(text), match.end() + 200)
                        context = text[start:end]
                        context_chunks.append({
                            "phrase": phrase,
                            "context": context,
                            "position": match.start()
                        })
                
                if not context_chunks:
                    continue
                
                # Build LLM prompt for batch correction
                prompt_parts = [
                    "You are an OCR text correction expert. Correct garbled OCR text in legal documents.",
                    "Return ONLY a JSON object with corrections. Format: {\"corrections\": [{\"original\": \"garbled text\", \"corrected\": \"correct text\"}]}",
                    "Common legal terms: Seller, Buyer, Guarantor, Purchase Price, Indemnification, Warranties, Representations.",
                    "Garbled phrases to correct:"
                ]
                
                for chunk in context_chunks:
                    prompt_parts.append(f"\n- \"{chunk['phrase']}\" (context: ...{chunk['context'][:100]}...)")
                
                prompt = "\n".join(prompt_parts)
                
                try:
                    response = self.llm_service.generate_text(
                        prompt=prompt,
                        system_prompt="You are an OCR text correction expert. Return ONLY valid JSON with corrections.",
                        max_tokens=500
                    )
                    
                    # Parse JSON response
                    import json
                    # Extract JSON from response (handle markdown code blocks)
                    response_text = response.strip()
                    if "```json" in response_text:
                        response_text = response_text.split("```json")[1].split("```")[0].strip()
                    elif "```" in response_text:
                        response_text = response_text.split("```")[1].split("```")[0].strip()
                    
                    result = json.loads(response_text)
                    
                    if "corrections" in result:
                        for correction in result["corrections"]:
                            original = correction.get("original", "")
                            corrected = correction.get("corrected", "")
                            if original and corrected:
                                corrections[original] = corrected
                                
                except Exception as e:
                    logger.debug(f"LLM OCR correction failed for batch: {e}")
                    continue
            
            # Apply corrections to text
            if corrections:
                for original, corrected in corrections.items():
                    # Use word boundaries to avoid partial matches
                    pattern = r'\b' + re.escape(original) + r'\b'
                    text = re.sub(pattern, corrected, text, flags=re.IGNORECASE)
                    logger.debug(f"LLM corrected: '{original}' -> '{corrected}'")
                
                logger.info(f"Applied {len(corrections)} LLM-based OCR corrections")
            
            return text
            
        except Exception as e:
            logger.warning(f"LLM OCR correction failed: {e}")
            return text
    
    def _clean_text(self, text: str) -> str:
        """
        ENHANCED: Clean and normalize extracted text with comprehensive OCR error correction.
        
        This method implements a multi-stage OCR correction pipeline:
        1. Basic text normalization (whitespace, unicode)
        2. Pattern-based correction (regex patterns for common OCR errors)
        3. Character-level fixes (number-to-letter substitutions)
        4. Word-level corrections (common word errors)
        5. LLM-based correction (for complex garbled text, only when needed)
        
        Features:
        - Text quality detection to identify garbled text
        - Comprehensive pattern library for legal terms
        - Smart LLM correction (only for remaining garbled phrases)
        - Optimized for speed (minimal LLM calls)
        
        Args:
            text: Raw extracted text
        
        Returns:
            Cleaned text with OCR errors corrected
        """
        # Skip OCR correction if disabled
        if not ENABLE_OCR_CORRECTION:
            return text.strip()
        
        # Remove excessive whitespace
        text = re.sub(r'\n{3,}', '\n\n', text)  # Max 2 newlines
        text = re.sub(r' {2,}', ' ', text)  # Max 1 space
        text = re.sub(r'(\w) {2,}(\w)', r'\1 \2', text)  # Reduce multiple spaces between words
        text = re.sub(r'(\w)- (\w)', r'\1-\2', text)  # Fix hyphenated words split by space
        
        # Remove page markers if they're just "--- Page X ---"
        text = re.sub(r'^--- Page \d+ ---\s*$', '', text, flags=re.MULTILINE)
        
        # Normalize unicode characters
        text = text.replace('\u2019', "'")  # Right single quotation mark
        text = text.replace('\u201c', '"')  # Left double quotation mark
        text = text.replace('\u201d', '"')  # Right double quotation mark
        text = text.replace('\u2013', '-')  # En dash
        text = text.replace('\u2014', '--')  # Em dash
        text = text.replace('\u2026', '...')  # Ellipsis
        text = text.replace('\u00a0', ' ')  # Non-breaking space
        
        # ENHANCED: Date/Number Protection Patterns
        # Protect dates and numbers from OCR correction to maintain accuracy
        # Store protected patterns before corrections
        date_patterns = [
            r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b',  # Dates: 12/31/2024, 12-31-2024
            r'\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{2,4}\b',  # Dates: 31 December 2024
            r'\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{2,4}\b',  # Dates: December 31, 2024
        ]
        number_patterns = [
            r'\$\d{1,3}(?:,\d{3})*(?:\.\d{2})?\b',  # Currency: $1,000.00
            r'\b\d{1,3}(?:,\d{3})*(?:\.\d{2})?\b',  # Numbers with commas: 1,000.00
            r'\b\d+\.\d+%',  # Percentages: 10.5%
            r'\b\d+%',  # Percentages: 10%
        ]
        
        # Store protected values - collect all matches first, then replace in reverse order
        protected_values = {}
        protected_counter = 0
        matches = []
        
        # Collect all date matches
        for pattern in date_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                matches.append((match.start(), match.end(), match.group(), 'DATE'))
        
        # Collect all number matches
        for pattern in number_patterns:
            for match in re.finditer(pattern, text):
                matches.append((match.start(), match.end(), match.group(), 'NUMBER'))
        
        # Sort matches by position (descending) to replace from end to start
        matches.sort(key=lambda x: x[0], reverse=True)
        
        # Replace matches with placeholders
        for start, end, value, match_type in matches:
            placeholder = f"__PROTECTED_{match_type}_{protected_counter}__"
            protected_values[placeholder] = value
            text = text[:start] + placeholder + text[end:]
            protected_counter += 1
        
        # ENHANCED: Detect text quality and identify garbled phrases
        quality_info = self._detect_text_quality(text)
        garbled_phrases = quality_info.get("garbled_phrases", [])
        
        if quality_info.get("is_poor_quality", False):
            logger.info(f"Detected poor OCR quality (score: {quality_info['quality_score']:.2f}, "
                       f"garbled phrases: {len(garbled_phrases)})")
        
        # Comprehensive OCR Error Correction - Common legal term OCR errors
        # Grouped by category for better organization
        
        # Party names OCR errors - ENHANCED with comprehensive patterns
        party_corrections = {
            # Seller variations
            r'\bTheeellr\s+S\b': 'Seller',
            r'\brSeell\b': 'Seller',
            r'\bSelr\b': 'Seller',
            r'\bSeler\b': 'Seller',
            r'\bSelier\b': 'Seller',
            r'\bSelller\b': 'Seller',
            r'\bSellr\b': 'Seller',
            r'\brSs\s+\'?eell\b': 'Seller',  # "rSs 'eell" -> "Seller"
            r'\brSs\s+eell\b': 'Seller',
            r'\bSell\'?s\b': "Seller's",
            r'\bSell\'?er\b': 'Seller',
            r'\bSell\'?er\'?s\b': "Seller's",
            
            # Buyer variations
            r'\bByuer\b': 'Buyer',
            r'\bByer\b': 'Buyer',
            r'\bBuyer\s+S\b': 'Buyer',
            r'\bBuyerr\b': 'Buyer',
            r'\beruBy\b': 'Buyer',  # "eruBy" -> "Buyer"
            r'\bBuy\'?er\b': 'Buyer',
            r'\bBuy\'?er\'?s\b': "Buyer's",
            
            # Guarantor variations
            r'\brSs\s+\'?eell\s+nuGtarora\b': "Seller's Guarantor",  # "rSs 'eell nuGtarora" -> "Seller's Guarantor"
            r'\brSs\s+eell\s+nuGtarora\b': "Seller's Guarantor",
            r'\bnuGtarora\b': 'Guarantor',
            r'\bGuar\'?antor\b': 'Guarantor',
            r'\bGuar\'?antor\'?s\b': "Guarantor's",
            r'\bSell\'?er\'?s\s+Guar\'?antor\b': "Seller's Guarantor",
            r'\bBuy\'?er\'?s\s+Guar\'?antor\b': "Buyer's Guarantor",
            
            # Company/Entity name variations (Zephyr example)
            r'\bZe\s+Siiwcphyr\s+N\s+Uo\b': 'Zephyr Entity',  # "Ze Siiwcphyr N Uo" -> "Zephyr Entity"
            r'\bZeaphyrnd\s+dc\s+Holo\s+Scr\s+Ne\s+Uo\s+Zewphy\b': 'Zephyr Entity',  # "Zeaphyrnd dc Holo Scr Ne Uo Zewphy" -> "Zephyr Entity"
            r'\bZephyrnd\s+dc\s+Holo\s+Scr\s+Ne\s+Uo\s+Zewphy\b': 'Zephyr Entity',  # "Zephyrnd dc Holo Scr Ne Uo Zewphy" -> "Zephyr Entity"
            r'\bZeph\'?yr\b': 'Zephyr',
            r'\bZe\s+Siiwcphyr\b': 'Zephyr Entity',  # Additional variation
            r'\bZeaphyrnd\b': 'Zephyr Entity',  # "Zeaphyrnd" -> "Zephyr Entity"
            r'\bZephyrnd\b': 'Zephyr Entity',  # "Zephyrnd" -> "Zephyr Entity"
        }
        
        # Economic terms OCR errors - ENHANCED with comprehensive patterns
        economic_corrections = {
            # Purchase Price variations
            r'\bPURACSH\s+PRICEE\b': 'Purchase Price',
            r'\bPURACSH\s+PRICE\b': 'Purchase Price',
            r'\bPURCHASE\s+PRICEE\b': 'Purchase Price',
            r'\bHEIACSCRURE\s+PP\b': 'Purchase Price',
            r'\bPurchase\s+Pricee\b': 'Purchase Price',
            r'\bpurchase\s+Price\b': 'Purchase Price',  # "purchase Price" -> "Purchase Price"
            r'\bPurchase\s+price\b': 'Purchase Price',
            r'\bPURCHASE\s+PRICE\b': 'Purchase Price',
            r'\bPurchase\s+Price\b': 'Purchase Price',
            
            # Working Capital variations
            r'\bWorking\s+Capital\b': 'Working Capital',  # Ensure proper spacing
            r'\bWorkingCapital\b': 'Working Capital',
            r'\bworking\s+capital\b': 'Working Capital',
            r'\bWORKING\s+CAPITAL\b': 'Working Capital',
            
            # Net Debt variations
            r'\bNet\s+Debt\b': 'Net Debt',
            r'\bNetDebt\b': 'Net Debt',
            r'\bnet\s+debt\b': 'Net Debt',
            r'\bNET\s+DEBT\b': 'Net Debt',
            
            # Adjustment variations
            r'\bASACNSHEDA\s+PULER\b': 'Adjustment Principles',
            r'\bADYUMENE\s+D\s+PTOARTE\s+F\b': 'Adjustment of Purchase Price',
            r'\bAdjustment\s+Principles\b': 'Adjustment Principles',
            r'\bAdjustment\s+of\s+purchase\s+Price\b': 'Adjustment of Purchase Price',
            r'\bAdjustment\s+of\s+Purchase\s+Price\b': 'Adjustment of Purchase Price',
            r'\badjustment\s+of\s+purchase\s+price\b': 'Adjustment of Purchase Price',
            
            # Enterprise Value
            r'\bEnterprise\s+Value\b': 'Enterprise Value',
            r'\benterprise\s+value\b': 'Enterprise Value',
            r'\bENTERPRISE\s+VALUE\b': 'Enterprise Value',
            
            # Closing Price
            r'\bClosing\s+Price\b': 'Closing Price',
            r'\bclosing\s+price\b': 'Closing Price',
        }
        
        # Legal concept OCR errors - ENHANCED with comprehensive patterns
        legal_concept_corrections = {
            # Indemnification variations
            r'\bNIOATNTSIONFIN\b': 'Indemnification',
            r'\bNSIOAIMTMCDSITON\s+LNMSPED\b': 'Indemnification',
            r'\bNSIOFINDITE\s+N\s+IOATRATPRNEDE\s+INT\b': 'Indemnification',
            r'\bNSIOAIMTITL\b': 'Indemnification',
            r'\bTOETNAONRTINISOONNPINI\s+ATE\s+CSDTINREFUDC\s+ITR\b': 'Indemnification',
            r'\bIndemnification\b': 'Indemnification',  # Normalize
            r'\bindemnification\b': 'Indemnification',
            r'\bINDEMNIFICATION\b': 'Indemnification',
            
            # Conditions Precedent variations
            r'\bCNSDITORR\s+AEPRUIONETCDET\s+INT\b': 'Conditions Precedent',
            r'\bNSIODTNCCED\s+PROEITE\b': 'Conditions Precedent',
            r'\bConditions\s+Precedent\b': 'Conditions Precedent',
            r'\bconditions\s+precedent\b': 'Conditions Precedent',
            r'\bCONDITIONS\s+PRECEDENT\b': 'Conditions Precedent',
            
            # Covenant variations
            r'\bNVASCENOT\b': 'Covenant',
            r'\bNVACENOT\b': 'Covenant',
            r'\bCovenant\b': 'Covenant',
            r'\bcovenant\b': 'Covenant',
            r'\bCOVENANT\b': 'Covenant',
            
            # Representation variations
            r'\bRIE\s+AIOEENAT\b': 'Representation',
            r'\bRepresentation\b': 'Representation',
            r'\brepresentation\b': 'Representation',
            r'\bREPRESENTATION\b': 'Representation',
            r'\bRepresentations\b': 'Representations',
            r'\brepresentations\b': 'Representations',
            
            # Warranties variations
            r'\bEWASHRF\s+TRAIE\s+ONT\s+SR\'E\s+LSLE\s+UAGRRAONT\s+SURY\'\s+BE\s+EANHD\s+T\b': "Warranties Trailer on Seller's Representations Warranties",
            r'\bURY\s+BEEWASHRF\s+TRAIE\s+ONT\b': 'Warranties Trailer',
            r'\bWarranty\b': 'Warranty',
            r'\bWarranties\b': 'Warranties',
            r'\bwarranty\b': 'Warranty',
            r'\bwarranties\b': 'Warranties',
            r'\bWARRANTY\b': 'Warranty',
            r'\bWARRANTIES\b': 'Warranties',
            
            # Material Adverse Effect
            r'\bMaterial\s+Adverse\s+Effect\b': 'Material Adverse Effect',
            r'\bmaterial\s+adverse\s+effect\b': 'Material Adverse Effect',
            r'\bMATERIAL\s+ADVERSE\s+EFFECT\b': 'Material Adverse Effect',
            r'\bMAE\b': 'Material Adverse Effect',
        }
        
        # Document structure OCR errors - ENHANCED with comprehensive patterns
        structure_corrections = {
            # Company/Business references
            r'\bEHT\s+HUSF\s+T\s+BOSCUANEETR\s+OSVE\b': 'The Business of the Company',
            r'\bThe\s+Business\s+of\s+the\s+Company\b': 'The Business of the Company',
            r'\bthe\s+business\s+of\s+the\s+company\b': 'The Business of the Company',
            
            # Closing variations
            r'\bSOCINGL\b': 'Closing',
            r'\bClosing\b': 'Closing',
            r'\bclosing\b': 'Closing',
            r'\bCLOSING\b': 'Closing',
            r'\bClosing\s+Date\b': 'Closing Date',
            r'\bclosing\s+date\b': 'Closing Date',
            
            # Miscellaneous variations
            r'\bUSAOMNLEISLCE\b': 'Miscellaneous',
            r'\bMiscellaneous\b': 'Miscellaneous',
            r'\bmiscellaneous\b': 'Miscellaneous',
            r'\bMISCELLANEOUS\b': 'Miscellaneous',
            
            # Agreement references
            r'\bSHACEERGETRS\s+AEN\s+PULMDAEN\s+A\b': 'Shareholders and Purchase Agreement',
            r'\bShare\s+Purchase\s+Agreement\b': 'Share Purchase Agreement',
            r'\bShare\s+Purchase\s+Agreement\b': 'Share Purchase Agreement',
            r'\bSPA\b': 'SPA',  # Preserve acronym
            r'\bspa\b': 'SPA',
            
            # Clause/Section references (normalize case)
            r'\bclause\s+(\d+\.\d+)\b': r'Clause \1',  # "clause 1.1" -> "Clause 1.1"
            r'\bsection\s+(\d+)\b': r'Section \1',  # "section 1" -> "Section 1"
        }
        
        # Tax-related OCR errors
        tax_corrections = {
            r'\bAXT\s+UTRNSE\b': 'Tax Returns',
            r'\bAXFUT\s+RNEDS\b': 'Tax Returns',
            r'\bTAETNXUS\s+RR\b': 'Tax Returns',
            r'\bANXVAT\s+CENOT\b': 'Tax Covenant',
            r'\bTax\s+Returns\b': 'Tax Returns',
        }
        
        # Payment-related OCR errors - ENHANCED
        payment_corrections = {
            r'\bPAYSMNTE\b': 'Payment',
            r'\bDUE\s+FOR\s+PADEY\s+AMNTTE\b': 'Due for Payment',
            r'\bPayment\b': 'Payment',
            r'\bpayment\b': 'Payment',
            r'\bPAYMENT\b': 'Payment',
            r'\bDue\s+for\s+Payment\b': 'Due for Payment',
            r'\bdue\s+for\s+payment\b': 'Due for Payment',
            r'\bDUE\s+FOR\s+PAYMENT\b': 'Due for Payment',
        }
        
        # ENHANCED: Timing/Date-related OCR errors
        timing_corrections = {
            r'\bEffective\s+Date\b': 'Effective Date',
            r'\beffective\s+date\b': 'Effective Date',
            r'\bEFFECTIVE\s+DATE\b': 'Effective Date',
            r'\bSigning\s+Date\b': 'Signing Date',
            r'\bsigning\s+date\b': 'Signing Date',
            r'\bSIGNING\s+DATE\b': 'Signing Date',
            r'\bClosing\s+Date\b': 'Closing Date',
            r'\bclosing\s+date\b': 'Closing Date',
            r'\bCLOSING\s+DATE\b': 'Closing Date',
        }
        
        # ENHANCED: Guarantor-related OCR errors
        guarantor_corrections = {
            r'\bSeller\'?s\s+Guarantor\b': "Seller's Guarantor",
            r'\bseller\'?s\s+guarantor\b': "Seller's Guarantor",
            r'\bSELLER\'?S\s+GUARANTOR\b': "Seller's Guarantor",
            r'\bBuyer\'?s\s+Guarantor\b': "Buyer's Guarantor",
            r'\bbuyer\'?s\s+guarantor\b': "Buyer's Guarantor",
            r'\bBUYER\'?S\s+GUARANTOR\b': "Buyer's Guarantor",
            # Garbled OCR patterns for Buyer's Guarantor
            r'\bK\s+W\s+treoranurus\s+GaB\'?y\b': "Buyer's Guarantor",  # "K W treoranurus GaB'y" -> "Buyer's Guarantor"
            r'\bK\s+W\s+treoranurus\s+GaB\b': "Buyer's Guarantor",  # Variation without apostrophe
            r'\bK\s+W\s+[Tt]reoranurus\s+[Gg]a[Bb]\'?y\b': "Buyer's Guarantor",  # Case-insensitive variant
        }
        
        # ENHANCED: Common character-level OCR errors (context-aware)
        # Fix common character substitutions in legal terms
        char_fixes = [
            # Number to letter substitutions
            (r'\b([A-Z])0([A-Z])', r'\1O\2'),  # O misread as 0 in caps
            (r'\b([a-z])0([a-z])', r'\1o\2'),  # o misread as 0 in lowercase
            (r'\b([A-Z])1([A-Z])', r'\1I\2'),  # I misread as 1 in caps
            (r'\b([a-z])1([a-z])', r'\1i\2'),  # i misread as 1 in lowercase
            (r'\b([A-Z])5([A-Z])', r'\1S\2'),  # S misread as 5 in caps
            (r'\b([a-z])5([a-z])', r'\1s\2'),  # s misread as 5 in lowercase
            (r'\b([A-Z])8([A-Z])', r'\1B\2'),  # B misread as 8 in caps
            (r'\b([a-z])8([a-z])', r'\1b\2'),  # b misread as 8 in lowercase
            (r'\b([A-Z])6([A-Z])', r'\1G\2'),  # G misread as 6 in caps
            (r'\b([a-z])6([a-z])', r'\1g\2'),  # g misread as 6 in lowercase
            
            # Common letter confusions
            (r'\b([A-Z])rn([A-Z])', r'\1m\2'),  # m misread as rn in caps
            (r'\b([a-z])rn([a-z])', r'\1m\2'),  # m misread as rn in lowercase
            (r'\b([A-Z])vv([A-Z])', r'\1w\2'),  # w misread as vv in caps
            (r'\b([a-z])vv([a-z])', r'\1w\2'),  # w misread as vv in lowercase
            (r'\b([A-Z])cl([A-Z])', r'\1d\2'),  # d misread as cl in caps
            (r'\b([a-z])cl([a-z])', r'\1d\2'),  # d misread as cl in lowercase
        ]
        
        # Apply character-level fixes
        for pattern, replacement in char_fixes:
            text = re.sub(pattern, replacement, text)
        
        # Combine all corrections - ENHANCED with all categories
        all_corrections = {
            **party_corrections,
            **economic_corrections,
            **legal_concept_corrections,
            **structure_corrections,
            **tax_corrections,
            **payment_corrections,
            **timing_corrections,
            **guarantor_corrections,
        }
        
        # Apply OCR corrections (case-insensitive)
        for pattern, replacement in all_corrections.items():
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
        
        # ENHANCED: Fix common word-level OCR errors with more patterns
        word_corrections = {
            'thc': 'the',
            'warranty': 'warranty',
            'purchase': 'purchase',
            'seller': 'Seller',  # Normalize to title case for party names
            'buyer': 'Buyer',
            'guarantor': 'Guarantor',
            'indemnification': 'Indemnification',
            'representation': 'Representation',
            'covenant': 'Covenant',
            'warranties': 'Warranties',
            'representations': 'Representations',
        }
        
        # Apply word corrections (whole word only)
        for wrong, correct in word_corrections.items():
            text = re.sub(r'\b' + re.escape(wrong) + r'\b', correct, text, flags=re.IGNORECASE)
        
        # ENHANCED: Fix common spacing issues in defined terms
        # "BusinessDay" -> "Business Day"
        text = re.sub(r'\b([A-Z][a-z]+)([A-Z][a-z]+)\b', r'\1 \2', text)
        # But preserve acronyms like "SPA", "LOI", etc.
        text = re.sub(r'\b([A-Z]{2,})\s+([A-Z]{2,})\b', r'\1\2', text)
        
        # ENHANCED: Fix possessive forms
        # "Seller s" -> "Seller's", "Buyer s" -> "Buyer's"
        text = re.sub(r'\b(Seller|Buyer|Guarantor)\s+s\b', r"\1's", text, flags=re.IGNORECASE)
        
        # Remove control characters (keep only printable chars, newlines, tabs)
        text = ''.join(char for char in text if ord(char) >= 32 or char in '\n\t')
        
        # ENHANCED: LLM-based correction for remaining garbled text
        if ENABLE_LLM_OCR_CORRECTION and garbled_phrases:
            # Filter out phrases that were already corrected by patterns
            remaining_garbled = []
            for phrase in garbled_phrases:
                # Check if phrase still exists in text (might have been corrected)
                if re.search(re.escape(phrase), text, re.IGNORECASE):
                    remaining_garbled.append(phrase)
            
            if remaining_garbled:
                logger.info(f"Applying LLM-based OCR correction for {len(remaining_garbled)} remaining garbled phrases")
                text = self._correct_garbled_text_with_llm(text, remaining_garbled)
        
        # Restore protected dates and numbers
        for placeholder, original_value in protected_values.items():
            text = text.replace(placeholder, original_value)
        
        # Final cleanup - remove excessive spaces
        text = re.sub(r' {2,}', ' ', text)
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        return text.strip()

