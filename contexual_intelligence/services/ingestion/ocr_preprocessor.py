"""
OCR Preprocessing Service

Provides image preprocessing for improved OCR accuracy:
- Deskewing (rotation correction)
- Noise reduction
- Contrast enhancement
- Binarization
- Layout analysis
- Text ordering
"""

import numpy as np
from typing import Tuple, Optional, Dict, Any, List
import logging

logger = logging.getLogger(__name__)

# Try importing required libraries
try:
    import cv2
    HAS_OPENCV = True
except ImportError:
    HAS_OPENCV = False
    cv2 = None

try:
    from scipy import ndimage
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False
    ndimage = None

try:
    from skimage import filters, restoration, transform
    HAS_SKIMAGE = True
except ImportError:
    HAS_SKIMAGE = False
    filters = None
    restoration = None
    transform = None


class OCRPreprocessor:
    """
    Preprocesses images for improved OCR accuracy.
    """
    
    def __init__(self):
        if not HAS_OPENCV:
            logger.warning("OpenCV not available. OCR preprocessing will be limited.")
        if not HAS_SCIPY:
            logger.warning("SciPy not available. Deskewing will be disabled.")
        if not HAS_SKIMAGE:
            logger.warning("scikit-image not available. Advanced preprocessing will be disabled.")
    
    def preprocess_image(
        self,
        img_array: np.ndarray,
        enable_deskew: bool = True,
        enable_denoise: bool = True,
        enable_contrast: bool = True,
        enable_binarization: bool = True
    ) -> np.ndarray:
        """
        Preprocess image for improved OCR accuracy.
        
        Args:
            img_array: Input image as numpy array (RGB or grayscale)
            enable_deskew: Enable deskewing (rotation correction)
            enable_denoise: Enable noise reduction
            enable_contrast: Enable contrast enhancement
            enable_binarization: Enable binarization (grayscale -> black/white)
            
        Returns:
            Preprocessed image as numpy array
        """
        if not HAS_OPENCV:
            logger.warning("OpenCV not available. Returning original image.")
            return img_array
        
        try:
            # Convert to grayscale if needed
            if len(img_array.shape) == 3:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            else:
                gray = img_array.copy()
            
            # 1. Deskew (rotate if page is tilted)
            if enable_deskew and HAS_SCIPY:
                angle = self._detect_skew_angle(gray)
                if abs(angle) > 0.5:  # Only correct if significant skew
                    logger.debug(f"Detected skew angle: {angle:.2f} degrees. Correcting...")
                    gray = ndimage.rotate(gray, angle, reshape=False, mode='nearest')
            
            # 2. Noise reduction
            if enable_denoise:
                gray = cv2.fastNlMeansDenoising(gray, h=10, templateWindowSize=7, searchWindowSize=21)
            
            # 3. Contrast enhancement (CLAHE - Contrast Limited Adaptive Histogram Equalization)
            if enable_contrast:
                clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                gray = clahe.apply(gray)
            
            # 4. Binarization (adaptive threshold)
            if enable_binarization:
                binary = cv2.adaptiveThreshold(
                    gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                    cv2.THRESH_BINARY, 11, 2
                )
                return binary
            
            return gray
            
        except Exception as e:
            logger.warning(f"OCR preprocessing failed: {e}. Returning original image.")
            return img_array
    
    def _detect_skew_angle(self, img: np.ndarray) -> float:
        """
        Detect skew angle of an image using Hough line transform.
        
        Args:
            img: Grayscale image
            
        Returns:
            Skew angle in degrees
        """
        if not HAS_OPENCV:
            return 0.0
        
        try:
            # Edge detection
            edges = cv2.Canny(img, 50, 150, apertureSize=3)
            
            # Hough line transform to detect lines
            lines = cv2.HoughLines(edges, 1, np.pi / 180, 200)
            
            if lines is None or len(lines) == 0:
                return 0.0
            
            # Calculate angles of detected lines
            angles = []
            for line in lines[:20]:  # Use first 20 lines
                rho, theta = line[0]
                angle = np.degrees(theta) - 90
                # Normalize angle to -45 to 45 degrees
                if angle < -45:
                    angle += 90
                elif angle > 45:
                    angle -= 90
                angles.append(angle)
            
            # Return median angle (more robust than mean)
            if angles:
                return np.median(angles)
            else:
                return 0.0
                
        except Exception as e:
            logger.debug(f"Skew detection failed: {e}")
            return 0.0
    
    def detect_columns(self, img_array: np.ndarray) -> List[Tuple[int, int]]:
        """
        Detect column boundaries in an image using vertical projection.
        
        Args:
            img_array: Grayscale or binary image
            
        Returns:
            List of (start, end) column boundaries
        """
        if not HAS_OPENCV:
            return []
        
        try:
            # Convert to grayscale if needed
            if len(img_array.shape) == 3:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            else:
                gray = img_array.copy()
            
            # Binarize if needed
            if len(np.unique(gray)) > 2:
                _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            else:
                binary = gray
            
            # Vertical projection (sum of black pixels per column)
            vertical_projection = np.sum(binary < 128, axis=0)
            
            # Find column boundaries (valleys in projection)
            column_boundaries = self._find_column_boundaries(vertical_projection)
            
            return column_boundaries
            
        except Exception as e:
            logger.warning(f"Column detection failed: {e}")
            return []
    
    def _find_column_boundaries(self, vertical_projection: np.ndarray, min_gap: int = 50) -> List[Tuple[int, int]]:
        """
        Find column boundaries from vertical projection.
        
        Args:
            vertical_projection: Array of pixel sums per column
            min_gap: Minimum gap between columns
            
        Returns:
            List of (start, end) column boundaries
        """
        if len(vertical_projection) == 0:
            return []
        
        # Normalize projection
        max_val = np.max(vertical_projection)
        if max_val == 0:
            return [(0, len(vertical_projection))]
        
        normalized = vertical_projection / max_val
        
        # Find valleys (low values indicate column gaps)
        threshold = 0.1  # Threshold for column gap
        is_gap = normalized < threshold
        
        # Find continuous gap regions
        boundaries = []
        in_gap = False
        gap_start = 0
        
        for i, is_gap_pixel in enumerate(is_gap):
            if is_gap_pixel and not in_gap:
                # Start of gap
                in_gap = True
                gap_start = i
            elif not is_gap_pixel and in_gap:
                # End of gap
                if i - gap_start >= min_gap:
                    # Significant gap found
                    boundaries.append((gap_start, i))
                in_gap = False
        
        # If no gaps found, treat as single column
        if not boundaries:
            return [(0, len(vertical_projection))]
        
        # Convert gaps to column boundaries
        column_boundaries = []
        prev_end = 0
        
        for gap_start, gap_end in boundaries:
            if gap_start > prev_end:
                column_boundaries.append((prev_end, gap_start))
            prev_end = gap_end
        
        # Add final column
        if prev_end < len(vertical_projection):
            column_boundaries.append((prev_end, len(vertical_projection)))
        
        return column_boundaries if column_boundaries else [(0, len(vertical_projection))]
    
    def extract_text_with_column_ordering(
        self,
        img_array: np.ndarray,
        ocr_reader,
        confidence_threshold: float = 0.3
    ) -> str:
        """
        Extract text preserving multi-column layout and reading order.
        
        Args:
            img_array: Input image
            ocr_reader: EasyOCR reader instance
            confidence_threshold: Minimum confidence for OCR results
            
        Returns:
            Extracted text with proper ordering
        """
        try:
            # Detect columns
            column_boundaries = self.detect_columns(img_array)
            
            if len(column_boundaries) <= 1:
                # Single column - extract directly
                results = ocr_reader.readtext(img_array)
                text_lines = []
                for (bbox, text, confidence) in results:
                    if confidence > confidence_threshold:
                        text_lines.append(text)
                return "\n".join(text_lines)
            
            # Multi-column - extract from each column separately
            text_by_column = []
            
            for col_idx, (start, end) in enumerate(column_boundaries):
                # Extract column region
                column_img = img_array[:, start:end]
                
                # Perform OCR on column
                results = ocr_reader.readtext(column_img)
                
                # Collect text with position information
                column_text_items = []
                for (bbox, text, confidence) in results:
                    if confidence > confidence_threshold:
                        # Calculate vertical position (top of bbox)
                        y_pos = bbox[0][1] if len(bbox) > 0 else 0
                        column_text_items.append((y_pos, text))
                
                # Sort by vertical position (top to bottom)
                column_text_items.sort(key=lambda x: x[0])
                column_text = "\n".join([text for _, text in column_text_items])
                
                text_by_column.append((col_idx, column_text))
            
            # Merge columns in reading order (left to right, top to bottom)
            # For now, simple left-to-right merge
            merged_text = "\n\n".join([text for _, text in sorted(text_by_column, key=lambda x: x[0])])
            
            return merged_text
            
        except Exception as e:
            logger.warning(f"Column-ordered extraction failed: {e}. Falling back to standard extraction.")
            # Fallback to standard extraction
            results = ocr_reader.readtext(img_array)
            text_lines = [text for (bbox, text, conf) in results if conf > confidence_threshold]
            return "\n".join(text_lines)
    
    def detect_tables(self, img_array: np.ndarray) -> List[Dict[str, Any]]:
        """
        Detect tables in an image using line detection.
        
        Args:
            img_array: Input image
            
        Returns:
            List of table dictionaries with bbox and detected structure
        """
        if not HAS_OPENCV:
            return []
        
        try:
            # Convert to grayscale if needed
            if len(img_array.shape) == 3:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            else:
                gray = img_array.copy()
            
            # Detect horizontal and vertical lines (table borders)
            # Horizontal lines
            horizontal_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (40, 1))
            detected_lines_h = cv2.morphologyEx(gray, cv2.MORPH_OPEN, horizontal_kernel, iterations=2)
            horizontal_lines = cv2.HoughLinesP(detected_lines_h, 1, np.pi/180, 100, minLineLength=100, maxLineGap=10)
            
            # Vertical lines
            vertical_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 40))
            detected_lines_v = cv2.morphologyEx(gray, cv2.MORPH_OPEN, vertical_kernel, iterations=2)
            vertical_lines = cv2.HoughLinesP(detected_lines_v, 1, np.pi/180, 100, minLineLength=100, maxLineGap=10)
            
            # If we have both horizontal and vertical lines, likely a table
            if horizontal_lines is not None and vertical_lines is not None and \
               len(horizontal_lines) >= 2 and len(vertical_lines) >= 2:
                # Calculate table bounding box
                all_lines = np.concatenate([horizontal_lines, vertical_lines])
                x_coords = []
                y_coords = []
                for line in all_lines:
                    x1, y1, x2, y2 = line[0]
                    x_coords.extend([x1, x2])
                    y_coords.extend([y1, y2])
                
                if x_coords and y_coords:
                    table_bbox = {
                        "x_min": min(x_coords),
                        "y_min": min(y_coords),
                        "x_max": max(x_coords),
                        "y_max": max(y_coords)
                    }
                    
                    return [{
                        "bbox": table_bbox,
                        "type": "table",
                        "confidence": 0.7,
                        "rows": len(horizontal_lines) - 1,
                        "cols": len(vertical_lines) - 1
                    }]
            
            return []
            
        except Exception as e:
            logger.debug(f"Table detection failed: {e}")
            return []
            
            # Multi-column - extract from each column separately
            text_by_column = []
            
            for col_idx, (start, end) in enumerate(column_boundaries):
                # Extract column region
                column_img = img_array[:, start:end]
                
                # Perform OCR on column
                results = ocr_reader.readtext(column_img)
                
                # Collect text with position information
                column_text_items = []
                for (bbox, text, confidence) in results:
                    if confidence > confidence_threshold:
                        # Calculate vertical position (top of bbox)
                        y_pos = bbox[0][1] if len(bbox) > 0 else 0
                        column_text_items.append((y_pos, text))
                
                # Sort by vertical position (top to bottom)
                column_text_items.sort(key=lambda x: x[0])
                column_text = "\n".join([text for _, text in column_text_items])
                
                text_by_column.append((col_idx, column_text))
            
            # Merge columns in reading order (left to right, top to bottom)
            # For now, simple left-to-right merge
            merged_text = "\n\n".join([text for _, text in sorted(text_by_column, key=lambda x: x[0])])
            
            return merged_text
            
        except Exception as e:
            logger.warning(f"Column-ordered extraction failed: {e}. Falling back to standard extraction.")
            # Fallback to standard extraction
            results = ocr_reader.readtext(img_array)
            text_lines = [text for (bbox, text, conf) in results if conf > confidence_threshold]
            return "\n".join(text_lines)
    
    def detect_tables(self, img_array: np.ndarray) -> List[Dict[str, Any]]:
        """
        Detect tables in an image using line detection.
        
        Args:
            img_array: Input image
            
        Returns:
            List of table dictionaries with bbox and detected structure
        """
        if not HAS_OPENCV:
            return []
        
        try:
            # Convert to grayscale if needed
            if len(img_array.shape) == 3:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            else:
                gray = img_array.copy()
            
            # Detect horizontal and vertical lines (table borders)
            # Horizontal lines
            horizontal_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (40, 1))
            detected_lines_h = cv2.morphologyEx(gray, cv2.MORPH_OPEN, horizontal_kernel, iterations=2)
            horizontal_lines = cv2.HoughLinesP(detected_lines_h, 1, np.pi/180, 100, minLineLength=100, maxLineGap=10)
            
            # Vertical lines
            vertical_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 40))
            detected_lines_v = cv2.morphologyEx(gray, cv2.MORPH_OPEN, vertical_kernel, iterations=2)
            vertical_lines = cv2.HoughLinesP(detected_lines_v, 1, np.pi/180, 100, minLineLength=100, maxLineGap=10)
            
            # If we have both horizontal and vertical lines, likely a table
            if horizontal_lines is not None and vertical_lines is not None and \
               len(horizontal_lines) >= 2 and len(vertical_lines) >= 2:
                # Calculate table bounding box
                all_lines = np.concatenate([horizontal_lines, vertical_lines])
                x_coords = []
                y_coords = []
                for line in all_lines:
                    x1, y1, x2, y2 = line[0]
                    x_coords.extend([x1, x2])
                    y_coords.extend([y1, y2])
                
                if x_coords and y_coords:
                    table_bbox = {
                        "x_min": min(x_coords),
                        "y_min": min(y_coords),
                        "x_max": max(x_coords),
                        "y_max": max(y_coords)
                    }
                    
                    return [{
                        "bbox": table_bbox,
                        "type": "table",
                        "confidence": 0.7,
                        "rows": len(horizontal_lines) - 1,
                        "cols": len(vertical_lines) - 1
                    }]
            
            return []
            
        except Exception as e:
            logger.debug(f"Table detection failed: {e}")
            return []

