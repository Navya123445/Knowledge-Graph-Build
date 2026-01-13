"""
General Document Pipeline Test Script

Simple test script to run the full pipeline on any document:
1. Document Ingestion
2. Graph Building (Decision Atom Extraction)
3. Draft Generation
4. Graph Export to CSV

Usage:
    python test_any_document.py <document_path> [matter_id]

Example:
    python test_any_document.py "test_docs/LOI - Zephyr.pdf" zephyr_loi_test_001

The script will automatically export the complete ontology graph (nodes, edges, 
decision atoms, clauses) to a CSV file in the output/ directory after processing.
"""

import sys
import os
import logging
import time
import traceback
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any, List
from contextlib import contextmanager

# Try importing psutil for performance monitoring (optional)
try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False
    # Create a dummy psutil-like interface
    class DummyProcess:
        def memory_info(self):
            class MemoryInfo:
                rss = 0
            return MemoryInfo()
        def cpu_percent(self, interval=None):
            return 0.0
    class DummyPsutil:
        @staticmethod
        def Process(pid):
            return DummyProcess()
    psutil = DummyPsutil()

# Get script location and project root
script_dir = Path(__file__).parent
project_root = script_dir / "contexual_intelligence"

# Add contexual_intelligence to path for imports
sys.path.insert(0, str(project_root))

# Optional: Setup OpenTelemetry if available (for observability)
try:
    from opentelemetry_config import setup_opentelemetry
    # Only setup OTEL if explicitly enabled via environment variable
    if os.getenv("ENABLE_OTEL", "").lower() in ("true", "1", "yes"):
        setup_opentelemetry(
            service_name=os.getenv("OTEL_SERVICE_NAME", "qlaws-pipeline-test"),
            traces_exporter=os.getenv("OTEL_TRACES_EXPORTER", "otlp"),
            metrics_exporter=os.getenv("OTEL_METRICS_EXPORTER", "none"),
            logs_exporter="none",
            otlp_endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317"),
            otlp_protocol=os.getenv("OTEL_EXPORTER_OTLP_PROTOCOL", "grpc"),
            environment=os.getenv("OTEL_ENVIRONMENT", "development"),
            enable_console=False
        )
except ImportError:
    # OpenTelemetry not available - continue without it
    pass
except Exception as e:
    # OpenTelemetry setup failed - continue without it
    print(f"[WARN] OpenTelemetry setup failed: {e}", file=sys.stderr)

# Try importing dependencies with helpful error messages
try:
    from services.ingestion.document_ingestion_service import DocumentIngestionService
    from services.ontology.graph_builder import AutonomousGraphBuilder
    from services.drafting.draft_generator import DraftGenerator
    from services.ontology.ontology_service import OntologyService
    # Import from root-level script (now in same directory)
    sys.path.insert(0, str(script_dir))
    from export_graph_to_csv import export_graph_to_csv
except ImportError as e:
    print(f"❌ Missing dependencies: {e}", file=sys.stderr)
    print("Please install requirements: pip install -r requirements.txt", file=sys.stderr)
    print("Or install specific packages: pip install PyMuPDF pdfplumber python-docx PyPDF2 neo4j openai PyYAML", file=sys.stderr)
    sys.exit(1)

# Setup detailed logging with timestamped log file
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
log_filename = f"test_pipeline_{timestamp}.log"
log_file_path = project_root / "output" / log_filename
log_file_path.parent.mkdir(exist_ok=True)

# Create formatters
detailed_formatter = logging.Formatter(
    '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

console_formatter = logging.Formatter(
    '%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%H:%M:%S'
)

# Setup root logger
root_logger = logging.getLogger()
root_logger.setLevel(logging.DEBUG)

# File handler (detailed)
file_handler = logging.FileHandler(log_file_path, encoding='utf-8')
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(detailed_formatter)

# Console handler (simpler)
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(console_formatter)

# Filter out verbose debug messages from console
class ConsoleFilter(logging.Filter):
    def filter(self, record):
        # Filter out verbose debug messages
        if record.levelno == logging.DEBUG:
            # Only show important debug messages
            if any(keyword in record.getMessage() for keyword in [
                "Query took", "took", "Duration:", "completed in"
            ]):
                return True
            return False
        # Filter out internal logging noise
        msg = record.getMessage()
        if any(skip in msg for skip in [
            "self.logger.", "Message:", "logger.info(f", "logger.debug(f"
        ]):
            return False
        return True

console_handler.addFilter(ConsoleFilter())

# Clear existing handlers and add new ones
root_logger.handlers.clear()
root_logger.addHandler(file_handler)
root_logger.addHandler(console_handler)

logger = logging.getLogger(__name__)


class PerformanceMonitor:
    """Monitor performance metrics for pipeline operations."""
    
    def __init__(self):
        if PSUTIL_AVAILABLE:
            self.process = psutil.Process(os.getpid())
            self.initial_memory = self.process.memory_info().rss / 1024 / 1024  # MB
        else:
            self.process = None
            self.initial_memory = 0.0
    
    def get_memory_usage(self) -> float:
        """Get current memory usage in MB."""
        if PSUTIL_AVAILABLE and self.process:
            return self.process.memory_info().rss / 1024 / 1024
        return 0.0
    
    def get_memory_delta(self) -> float:
        """Get memory increase since initialization in MB."""
        return self.get_memory_usage() - self.initial_memory
    
    def get_cpu_percent(self) -> float:
        """Get current CPU usage percentage."""
        if PSUTIL_AVAILABLE and self.process:
            return self.process.cpu_percent(interval=0.1)
        return 0.0


class PipelineTimer:
    """Context manager for timing pipeline stages with detailed metrics."""
    
    def __init__(self, stage_name: str, logger_instance, monitor: Optional[PerformanceMonitor] = None):
        self.stage_name = stage_name
        self.logger = logger_instance
        self.monitor = monitor or PerformanceMonitor()
        self.start_time = None
        self.end_time = None
        self.duration = None
        self.substeps: List[Dict[str, Any]] = []
        self.start_memory = None
        self.end_memory = None
        # Extract stage number from stage_name (e.g., "STAGE 1: Document Ingestion" -> "1")
        import re
        match = re.search(r'STAGE (\d+):', stage_name)
        self.stage_num = match.group(1) if match else "?"
    
    def __enter__(self):
        self.start_time = time.time()
        self.start_memory = self.monitor.get_memory_usage()
        self.logger.info(f"⏱️  STARTING: {self.stage_name}")
        self.logger.debug(f"   Memory: {self.start_memory:.1f} MB | CPU: {self.monitor.get_cpu_percent():.1f}%")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.end_time = time.time()
        self.end_memory = self.monitor.get_memory_usage()
        self.duration = self.end_time - self.start_time
        memory_delta = self.end_memory - self.start_memory
        status = "✅" if exc_type is None else "❌"
        
        self.logger.info(f"{status} COMPLETED: STAGE {self.stage_num}: {self.stage_name} (Duration: {self.duration:.2f}s)")
        self.logger.info(f"   Memory: {self.start_memory:.1f} MB → {self.end_memory:.1f} MB (Δ{memory_delta:+.1f} MB)")
        self.logger.info(f"   CPU: {self.monitor.get_cpu_percent():.1f}%")
        
        # Log slow substeps (>1 second)
        slow_substeps = [s for s in self.substeps if s.get('duration', 0) > 1.0]
        if slow_substeps:
            self.logger.warning(f"   ⚠️  Slow substeps detected:")
            for substep in slow_substeps:
                self.logger.warning(f"      - {substep['name']}: {substep['duration']:.2f}s")
        
        return False  # Don't suppress exceptions
    
    def log_substep(self, substep_name: str, details: str = "", track_memory: bool = False):
        """Log a substep within the stage with timing and optional memory tracking."""
        substep_start = time.time()
        elapsed = substep_start - self.start_time
        
        memory_info = ""
        if track_memory:
            current_memory = self.monitor.get_memory_usage()
            memory_info = f" | Mem: {current_memory:.1f} MB"
        
        self.logger.info(f"   └─ [{elapsed:6.2f}s]{memory_info} {substep_name} {details}")
        
        # Track substep for performance analysis
        if hasattr(self, 'substeps'):
            # Calculate duration if this is a completion
            substep_duration = time.time() - substep_start
            self.substeps.append({
                'name': substep_name,
                'elapsed': elapsed,
                'duration': substep_duration,
                'memory': self.monitor.get_memory_usage() if track_memory else None
            })
    
    @contextmanager
    def substep_timer(self, substep_name: str, track_memory: bool = False):
        """Context manager for timing individual substeps."""
        substep_start = time.time()
        elapsed = substep_start - self.start_time
        start_memory = self.monitor.get_memory_usage() if track_memory else None
        
        self.logger.debug(f"   └─ [{elapsed:6.2f}s] STARTING: {substep_name}")
        
        try:
            yield
        finally:
            substep_end = time.time()
            substep_duration = substep_end - substep_start
            elapsed_total = substep_end - self.start_time
            
            memory_info = ""
            if track_memory:
                end_memory = self.monitor.get_memory_usage()
                memory_delta = end_memory - start_memory if start_memory else 0
                memory_info = f" | Mem: {start_memory:.1f}→{end_memory:.1f} MB (Δ{memory_delta:+.1f})"
            
            # Log warning if substep is slow
            status_icon = "⚠️" if substep_duration > 2.0 else "✓"
            self.logger.info(f"   └─ [{elapsed_total:6.2f}s]{memory_info} {status_icon} {substep_name} ({substep_duration:.2f}s)")
            
            # Track for analysis
            self.substeps.append({
                'name': substep_name,
                'elapsed': elapsed_total,
                'duration': substep_duration,
                'memory': end_memory if track_memory else None,
                'slow': substep_duration > 2.0
            })
    


def test_document_pipeline(
    document_path: str,
    matter_id: Optional[str] = None,
    tenant_id: str = "test_tenant",
    progress_tracker: Optional[Any] = None
) -> dict:
    """
    Run full pipeline on any document with detailed timing, logging, and performance monitoring.
    
    Args:
        document_path: Path to document file (PDF)
        matter_id: Optional matter ID (auto-generated if not provided)
        tenant_id: Tenant identifier
        
    Returns:
        Dictionary with test results
    """
    pipeline_start_time = time.time()
    monitor = PerformanceMonitor()
    
    # Log initial system state
    logger.info(f"System State - Memory: {monitor.get_memory_usage():.1f} MB | CPU: {monitor.get_cpu_percent():.1f}%")
    
    # Generate matter_id if not provided
    if not matter_id:
        doc_name = Path(document_path).stem
        matter_id = f"test_{doc_name.lower().replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    logger.info("="*100)
    logger.info("GENERAL DOCUMENT PIPELINE TEST")
    logger.info("="*100)
    logger.info(f"Document: {document_path}")
    logger.info(f"Matter ID: {matter_id}")
    logger.info(f"Tenant ID: {tenant_id}")
    logger.info(f"Log File: {log_file_path}")
    logger.info("="*100)
    
    results = {
        "document_path": document_path,
        "matter_id": matter_id,
        "tenant_id": tenant_id,
        "stages": {},
        "timings": {},
        "success": False,
        "error": None,
        "log_file": str(log_file_path)
    }
    
    try:
        # Stage 1: Document Ingestion
        logger.info("⏱️  STARTING: STAGE 1: Document Ingestion")
        with PipelineTimer("STAGE 1: Document Ingestion", logger, monitor) as timer:
            logger.info("-"*100)
            
            with timer.substep_timer("File existence check"):
                if not os.path.exists(document_path):
                    raise FileNotFoundError(f"Document not found: {document_path}")
                file_size = os.path.getsize(document_path)
                logger.debug(f"      File size: {file_size:,} bytes ({file_size/1024/1024:.2f} MB)")
            
            with timer.substep_timer("Initialize DocumentIngestionService"):
                ingestion_service = DocumentIngestionService()
            
            with timer.substep_timer("Parse PDF document", track_memory=True):
                parse_start = time.time()
                document = ingestion_service.ingest_document(
                    file_path=document_path,
                    matter_id=matter_id,
                    tenant_id=tenant_id,
                    progress_tracker=progress_tracker
                )
                parse_duration = time.time() - parse_start
                logger.debug(f"      PDF parsing took {parse_duration:.2f}s")
                logger.debug(f"      Extracted {len(document.content)} characters")
            
            with timer.substep_timer("Document classification"):
                doc_type = document.metadata.get('classified_type', 'unknown')
                logger.debug(f"      Classified as: {doc_type}")
            
            logger.info(f"✅ Document ingested: {document.id}")
            logger.info(f"   - Title: {document.title}")
            logger.info(f"   - Type: {doc_type}")
            logger.info(f"   - Content length: {len(document.content)} characters")
            logger.info(f"   - Pages: {document.metadata.get('pages', 'N/A')}")
            
            results["stages"]["ingestion"] = {
                "status": "success",
                "document_id": document.id,
                "title": document.title,
                "document_type": doc_type,
                "content_length": len(document.content),
                "pages": document.metadata.get("pages", 0)
            }
        
        # Store timing AFTER context manager exits (when timer.duration is set)
        results["timings"]["ingestion"] = timer.duration if timer.duration is not None else 0
        
        # Stage 2: Graph Building (Decision Atom Extraction)
        logger.info("⏱️  STARTING: STAGE 2: Graph Building & Decision Atom Extraction")
        graph_summary = None
        decision_atoms = []
        draft_result = None
        
        with PipelineTimer("STAGE 2: Graph Building & Decision Atom Extraction", logger, monitor) as timer:
            logger.info("-"*100)
            
            with timer.substep_timer("Initialize AutonomousGraphBuilder", track_memory=True):
                graph_builder = AutonomousGraphBuilder()
                logger.debug(f"      Graph builder initialized")
            
            with timer.substep_timer("Build graph from document", track_memory=True):
                graph_start = time.time()
                logger.debug(f"      Starting graph construction...")
                graph_summary = graph_builder.build_graph_from_document(
                    document=document,
                    matter_id=matter_id
                )
                graph_duration = time.time() - graph_start
                logger.debug(f"      Graph construction completed in {graph_duration:.2f}s")
            
            # Check for errors in graph_summary (e.g., Neo4j connection failures)
            if graph_summary and graph_summary.get('error'):
                error_msg = graph_summary.get('error_message', graph_summary.get('error', 'Unknown error'))
                logger.error(f"❌ Graph building failed: {error_msg}")
                logger.error("   Pipeline cannot continue without Neo4j connection.")
                results["stages"]["graph_building"] = {
                    "status": "failed",
                    "error": error_msg,
                    "nodes_created": 0,
                    "edges_created": 0,
                    "clauses_created": 0,
                    "decision_atoms_created": 0
                }
                # Set decision_atoms to empty list for downstream processing
                decision_atoms = []
            elif graph_summary:
                logger.info(f"✅ Graph built successfully")
                # Use total_nodes if available (includes hybrid nodes), otherwise fallback to nodes_created
                total_nodes = graph_summary.get('total_nodes', graph_summary.get('nodes_created', 0))
                hybrid_nodes = graph_summary.get('hybrid_nodes_created', 0)
                basic_nodes = graph_summary.get('nodes_created', 0)
                logger.info(f"   - Nodes created: {total_nodes} (basic: {basic_nodes}, hybrid: {hybrid_nodes})")
                logger.info(f"   - Edges created: {graph_summary.get('total_edges', graph_summary.get('edges_created', 0))}")
                logger.info(f"   - Clauses: {graph_summary.get('clauses_created', 0)}")
                logger.info(f"   - Decision Atoms: {graph_summary.get('decision_atoms_created', 0)}")
            
                with timer.substep_timer("Query Decision Atoms from graph"):
                    query_start = time.time()
                    ontology_service = OntologyService()
                    decision_atoms = ontology_service.get_matter_deal_facts(
                        matter_id=matter_id,
                        tenant_id=tenant_id
                    )
                    query_duration = time.time() - query_start
                    logger.debug(f"      Query took {query_duration:.3f}s, found {len(decision_atoms)} atoms")
                
                logger.info(f"\nDecision Atoms Extracted ({len(decision_atoms)}):")
                for atom in decision_atoms[:15]:  # Show first 15
                    logger.info(f"   - {atom.name}: {atom.value} ({atom.value_type}) [confidence: {atom.confidence_score:.2f}]")
                if len(decision_atoms) > 15:
                    logger.info(f"   ... and {len(decision_atoms) - 15} more")
                
                results["stages"]["graph_building"] = {
                    "status": "success",
                    "document_id": document.id,
                    "nodes_created": graph_summary.get("nodes_created", 0),
                    "edges_created": graph_summary.get("edges_created", 0),
                    "clauses_created": graph_summary.get("clauses_created", 0),
                    "decision_atoms_created": graph_summary.get("decision_atoms_created", 0),
                    "decision_atoms": [
                        {
                            "name": a.name,
                            "value": a.value,
                            "value_type": a.value_type,
                            "confidence": a.confidence_score
                        }
                        for a in decision_atoms
                    ]
                }
        
        # Store timing AFTER context manager exits (when timer.duration is set)
        results["timings"]["graph_building"] = timer.duration if timer.duration is not None else 0
        
        # Stage 3: Draft Generation (if Decision Atoms found)
        logger.info("⏱️  STARTING: STAGE 3: Draft Generation")
        with PipelineTimer("STAGE 3: Draft Generation", logger, monitor) as timer:
            logger.info("-"*100)
            
            if len(decision_atoms) == 0:
                with timer.substep_timer("Check Decision Atoms availability"):
                    logger.warning("⚠️  No Decision Atoms found. Skipping draft generation.")
                    logger.info("   (This is normal for some document types that don't contain extractable Decision Atoms)")
                results["stages"]["draft_generation"] = {
                    "status": "skipped",
                    "reason": "No Decision Atoms found"
                }
            else:
                with timer.substep_timer("Initialize DraftGenerator"):
                    draft_generator = DraftGenerator()
                
                with timer.substep_timer("Generate draft (includes all substeps)", track_memory=True):
                    draft_start = time.time()
                    
                    with timer.substep_timer("Retrieve Decision Atoms"):
                        logger.debug(f"      Using {len(decision_atoms)} Decision Atoms")
                    
                    with timer.substep_timer("Evaluate policies"):
                        logger.debug(f"      Policy evaluation in progress...")
                    
                    with timer.substep_timer("Detect dependencies"):
                        logger.debug(f"      Dependency detection in progress...")
                    
                    with timer.substep_timer("Find precedents"):
                        logger.debug(f"      Precedent search in progress...")
                    
                    with timer.substep_timer("Build prompt"):
                        logger.debug(f"      Prompt construction in progress...")
                    
                    with timer.substep_timer("LLM generation", track_memory=True):
                        llm_start = time.time()
                        logger.debug(f"      Calling LLM API...")
                        draft_result = draft_generator.generate_draft(
                            matter_id=matter_id,
                            source_document_id=document.id,
                            tenant_id=tenant_id,
                            user_id="test_user"
                        )
                        llm_duration = time.time() - llm_start
                        logger.debug(f"      LLM call completed in {llm_duration:.2f}s")
                        logger.debug(f"      Generated {len(draft_result['draft_text'])} characters")
                    
                    draft_duration = time.time() - draft_start
                    logger.debug(f"      Total draft generation: {draft_duration:.2f}s")
                
                logger.info(f"✅ Draft generated ({len(draft_result['draft_text'])} characters)")
                logger.info(f"   - Decision Atoms used: {len(draft_result['decision_atoms_used'])}")
                logger.info(f"   - Policy violations: {len(draft_result['metadata'].get('policy_violations', []))}")
                logger.info(f"   - Inconsistencies: {len(draft_result['metadata'].get('inconsistencies', []))}")
                
                # Show draft preview
                logger.info(f"\nDraft Preview (first 800 characters):")
                logger.info("-"*100)
                logger.info(draft_result['draft_text'][:800] + "..." if len(draft_result['draft_text']) > 800 else draft_result['draft_text'])
                logger.info("-"*100)
                
                with timer.substep_timer("Save draft to file"):
                    output_dir = project_root / "output"
                    output_dir.mkdir(exist_ok=True)
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    draft_filename = f"generated_draft_{Path(document_path).stem}_{timestamp}.txt"
                    draft_path = output_dir / draft_filename
                    
                    save_start = time.time()
                    with open(draft_path, 'w', encoding='utf-8') as f:
                        f.write(draft_result['draft_text'])
                    save_duration = time.time() - save_start
                    logger.debug(f"      File save took {save_duration:.3f}s")
                
                logger.info(f"\n✅ Draft saved: {draft_path}")
                
                results["stages"]["draft_generation"] = {
                    "status": "success",
                    "draft_length": len(draft_result['draft_text']),
                    "atoms_used": len(draft_result['decision_atoms_used']),
                    "policy_violations": len(draft_result['metadata'].get('policy_violations', [])),
                    "inconsistencies": len(draft_result['metadata'].get('inconsistencies', [])),
                    "draft_file": str(draft_path),
                    "metadata": draft_result['metadata']
                }
                results["draft_result"] = draft_result
        
        # Store timing AFTER context manager exits (when timer.duration is set)
        if "draft_generation" not in results["timings"]:
            results["timings"]["draft_generation"] = timer.duration if timer.duration is not None else 0
        
        # Summary
        pipeline_end_time = time.time()
        total_duration = pipeline_end_time - pipeline_start_time
        
        logger.info("\n" + "="*100)
        logger.info("PIPELINE TEST SUMMARY")
        logger.info("="*100)
        logger.info(f"✅ Document ingested: {document.title}")
        
        # Check if graph building failed
        graph_status = results["stages"].get("graph_building", {}).get("status", "unknown")
        if graph_status == "failed":
            logger.error(f"❌ Graph building failed: {results['stages']['graph_building'].get('error', 'Unknown error')}")
            logger.error("   Pipeline cannot continue without a valid graph.")
        elif graph_summary:
            logger.info(f"✅ Graph built: {graph_summary.get('decision_atoms_created', 0)} Decision Atoms extracted")
        else:
            logger.warning("⚠️  Graph building status unknown")
        
        if draft_result and len(decision_atoms) > 0:
            logger.info(f"✅ Draft generated: {len(draft_result['draft_text'])} characters")
        else:
            logger.info("⚠️  Draft generation skipped (no Decision Atoms)")
        
        # Show CSV export status
        if "csv_export" in results.get("stages", {}):
            csv_status = results["stages"]["csv_export"].get("status", "unknown")
            if csv_status == "success":
                csv_file = results["stages"]["csv_export"].get("csv_file", "")
                logger.info(f"✅ Graph exported to CSV: {csv_file}")
            else:
                logger.info(f"⚠️  CSV export: {csv_status}")
        
        logger.info("\n" + "-"*100)
        logger.info("TIMING BREAKDOWN")
        logger.info("-"*100)
        ingestion_time = results['timings'].get('ingestion', 0) or 0
        graph_time = results['timings'].get('graph_building', 0) or 0
        draft_time = results['timings'].get('draft_generation', 0) or 0
        csv_export_time = results['timings'].get('csv_export', 0) or 0
        
        # Calculate percentages only if total_duration > 0
        if total_duration > 0:
            logger.info(f"Stage 1 - Document Ingestion:     {ingestion_time:.2f}s ({ingestion_time/total_duration*100:.1f}%)")
            logger.info(f"Stage 2 - Graph Building:          {graph_time:.2f}s ({graph_time/total_duration*100:.1f}%)")
            if draft_time > 0:
                logger.info(f"Stage 3 - Draft Generation:        {draft_time:.2f}s ({draft_time/total_duration*100:.1f}%)")
            if csv_export_time > 0:
                logger.info(f"Stage 4 - CSV Export:               {csv_export_time:.2f}s ({csv_export_time/total_duration*100:.1f}%)")
        else:
            logger.info(f"Stage 1 - Document Ingestion:     {ingestion_time:.2f}s")
            logger.info(f"Stage 2 - Graph Building:          {graph_time:.2f}s")
            if draft_time > 0:
                logger.info(f"Stage 3 - Draft Generation:        {draft_time:.2f}s")
            if csv_export_time > 0:
                logger.info(f"Stage 4 - CSV Export:               {csv_export_time:.2f}s")
        logger.info("-"*100)
        logger.info(f"TOTAL PIPELINE TIME:                {total_duration:.2f}s")
        
        # Performance summary
        final_memory = monitor.get_memory_usage()
        memory_delta = final_memory - monitor.initial_memory
        logger.info(f"\n" + "-"*100)
        logger.info("PERFORMANCE SUMMARY")
        logger.info("-"*100)
        logger.info(f"Initial Memory:  {monitor.initial_memory:.1f} MB")
        logger.info(f"Final Memory:    {final_memory:.1f} MB")
        logger.info(f"Memory Delta:    {memory_delta:+.1f} MB")
        logger.info(f"Peak CPU Usage:  {monitor.get_cpu_percent():.1f}%")
        logger.info(f"Average Speed:   {len(document.content) / total_duration:.0f} chars/sec")
        if memory_delta > 100:
            logger.warning(f"⚠️  High memory usage detected: {memory_delta:.1f} MB increase")
        logger.info("-"*100)
        logger.info("="*100)
        logger.info(f"📄 Detailed log saved to: {log_file_path}")
        logger.info("="*100)
        
        # Determine overall success - pipeline fails if graph building failed
        graph_status = results["stages"].get("graph_building", {}).get("status", "unknown")
        overall_success = graph_status != "failed"
        
        results["success"] = overall_success
        results["timings"]["total"] = total_duration
        results["performance"] = {
            "initial_memory_mb": monitor.initial_memory,
            "final_memory_mb": final_memory,
            "memory_delta_mb": memory_delta,
            "peak_cpu_percent": monitor.get_cpu_percent(),
            "processing_speed_chars_per_sec": len(document.content) / total_duration if total_duration > 0 else 0
        }
        
        # Stage 4: Export Graph to CSV
        try:
            logger.info("⏱️  STARTING: STAGE 4: Graph Export to CSV")
            with PipelineTimer("STAGE 4: Graph Export to CSV", logger, monitor) as export_timer:
                logger.info("-"*100)
                
                with export_timer.substep_timer("Export graph to CSV"):
                    csv_file = export_graph_to_csv(
                        matter_id=matter_id,
                        document_id=document.id,
                        output_file=None  # Auto-generate filename
                    )
                    
                    if csv_file:
                        logger.info(f"✅ Graph exported to CSV: {csv_file}")
                        results["stages"]["csv_export"] = {
                            "status": "success",
                            "csv_file": csv_file
                        }
                    else:
                        logger.warning("⚠️  CSV export failed or Neo4j not available")
                        results["stages"]["csv_export"] = {
                            "status": "failed",
                            "reason": "Export function returned None"
                        }
            
            # Store timing AFTER context manager exits (when export_timer.duration is set)
            results["timings"]["csv_export"] = export_timer.duration if export_timer.duration is not None else 0
        except Exception as e:
            logger.warning(f"⚠️  CSV export error: {e}")
            logger.debug(f"   Traceback: {traceback.format_exc()}")
            results["stages"]["csv_export"] = {
                "status": "error",
                "error": str(e)
            }
            # If exception occurred, timing might not be set, so default to 0
            if "csv_export" not in results["timings"]:
                results["timings"]["csv_export"] = 0
        
        return results
        
    except Exception as e:
        logger.error(f"\n❌ Pipeline test FAILED: {e}", exc_info=True)
        results["success"] = False
        results["error"] = str(e)
        results["traceback"] = str(e.__traceback__)
        return results


def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print(__doc__)
        print("\nUsage:")
        print(f"  python {sys.argv[0]} <document_path> [matter_id]")
        print("\nExample:")
        print(f'  python {sys.argv[0]} "test_docs/LOI - Zephyr.pdf" zephyr_loi_test_001')
        sys.exit(1)
    
    # Handle paths with spaces - PowerShell may split them
    # Try to reconstruct the path by joining args until we find a .pdf or .docx
    document_path = None
    matter_id = None
    
    # Strategy: Look for file extension to find where path ends
    for i in range(1, len(sys.argv)):
        arg = sys.argv[i]
        # Check if this arg ends with a file extension
        if any(arg.lower().endswith(ext) for ext in ['.pdf', '.docx', '.doc', '.txt']):
            # Reconstruct path from args 1 to i+1
            document_path = ' '.join(sys.argv[1:i+1])
            # Next arg (if exists) is matter_id
            matter_id = sys.argv[i+1] if len(sys.argv) > i+1 else None
            break
    
    # Fallback: if no extension found, use first arg as path
    if document_path is None:
        document_path = sys.argv[1]
        matter_id = sys.argv[2] if len(sys.argv) > 2 else None
    
    # Convert to absolute path if relative (relative to script directory, not project_root)
    if not os.path.isabs(document_path):
        # Try relative to script directory first (where test_docs is)
        potential_path = script_dir / document_path
        if potential_path.exists():
            document_path = str(potential_path)
        else:
            # Fallback to project_root
            document_path = str(project_root / document_path)
    
    # Normalize path (handle forward/backward slashes, remove quotes if present)
    document_path = os.path.normpath(document_path.strip('"\''))
    
    # Verify file exists
    if not os.path.exists(document_path):
        logger.error(f"❌ Document not found: {document_path}")
        logger.error(f"   Arguments received: {sys.argv[1:]}")
        logger.error(f"   Reconstructed path: {document_path}")
        logger.error(f"   Script directory: {script_dir}")
        logger.error(f"   Project root: {project_root}")
        # Try to find similar files
        test_docs_dir = script_dir / "test_docs"
        if test_docs_dir.exists():
            logger.error(f"   Available files in test_docs/:")
            for f in sorted(test_docs_dir.glob("*.pdf")):
                logger.error(f"     - {f.name}")
        sys.exit(1)
    
    results = test_document_pipeline(document_path, matter_id)
    
    if results["success"]:
        logger.info("\n✅ Pipeline test completed successfully!")
        sys.exit(0)
    else:
        error_msg = results.get('error', 'Unknown error')
        # Also check for graph building errors
        graph_error = results.get("stages", {}).get("graph_building", {}).get("error")
        if graph_error:
            error_msg = f"Graph building failed: {graph_error}"
        logger.error(f"\n❌ Pipeline test failed: {error_msg}")
        logger.error("\n💡 Troubleshooting tips:")
        logger.error("   1. Check if Neo4j is running: docker ps | findstr neo4j")
        logger.error("   2. Verify Neo4j connection: Check settings in .env file")
        logger.error("   3. Check Neo4j logs for errors")
        logger.error("   4. Try running: python repair_neo4j_database.py")
        sys.exit(1)


if __name__ == "__main__":
    main()

