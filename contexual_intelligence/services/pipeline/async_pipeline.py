"""
Async Pipeline Service

Provides async execution of the document processing pipeline with progress tracking.
"""

import logging
from typing import Optional, Dict, Any, Callable
from services.pipeline.job_service import JobService, PipelineJob, ProgressTracker
from services.ingestion.document_ingestion_service import DocumentIngestionService
from services.ontology.graph_builder import AutonomousGraphBuilder
from services.ontology.ontology_service import OntologyService
from services.drafting.draft_generator import DraftGenerator

logger = logging.getLogger(__name__)


def create_async_pipeline_function() -> Callable:
    """
    Create an async pipeline function that can be used with JobService.
    
    Returns:
        Function that accepts (document_path, matter_id, tenant_id, progress_tracker) and returns results
    """
    def run_pipeline(
        document_path: str,
        matter_id: Optional[str] = None,
        tenant_id: str = "default",
        progress_tracker: Optional[ProgressTracker] = None
    ) -> Dict[str, Any]:
        """
        Run the complete document processing pipeline.
        
        Args:
            document_path: Path to document file
            matter_id: Optional matter ID
            tenant_id: Tenant identifier
            progress_tracker: Progress tracker for updates
        
        Returns:
            Dictionary with pipeline results
        """
        results = {
            "success": False,
            "document": None,
            "graph_summary": None,
            "decision_atoms": None,
            "draft": None,
            "error": None
        }
        
        try:
            # Stage 1: Document Ingestion
            if progress_tracker:
                progress_tracker.update_stage("PDF Parsing", 0.0, "Starting")
            
            ingestion_service = DocumentIngestionService()
            document = ingestion_service.ingest_document(
                file_path=document_path,
                matter_id=matter_id,
                tenant_id=tenant_id,
                progress_tracker=progress_tracker
            )
            results["document"] = {
                "id": document.id,
                "title": document.title,
                "type": document.metadata.get("classified_type", "unknown"),
                "pages": document.metadata.get("pages", 0)
            }
            
            if progress_tracker:
                progress_tracker.update_stage("Clause Segmentation", 0.0, "Starting")
            
            # Stage 2: Graph Building
            if progress_tracker:
                progress_tracker.update_stage("Graph Building", 0.0, "Initializing graph builder")
            
            graph_builder = AutonomousGraphBuilder()
            graph_summary = graph_builder.build_graph_from_document(
                document=document,
                matter_id=matter_id
            )
            results["graph_summary"] = graph_summary
            
            if progress_tracker:
                progress_tracker.update_stage("Graph Building", 50.0, "Graph built, querying decision atoms")
            
            # Query Decision Atoms
            ontology_service = OntologyService()
            decision_atoms = ontology_service.get_matter_deal_facts(
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            results["decision_atoms"] = [
                {
                    "name": atom.name,
                    "value": atom.value,
                    "value_type": atom.value_type,
                    "confidence": atom.confidence_score
                }
                for atom in decision_atoms
            ]
            
            if progress_tracker:
                progress_tracker.update_stage("Graph Building", 100.0, "Completed")
                progress_tracker.update_stage("Draft Generation", 0.0, "Starting")
            
            # Stage 3: Draft Generation
            draft_generator = DraftGenerator()
            draft = draft_generator.generate_draft(
                matter_id=matter_id,
                document_type=document.metadata.get("classified_type", "SPA"),
                tenant_id=tenant_id
            )
            results["draft"] = {
                "content": draft.get("content", ""),
                "sections": draft.get("sections", [])
            }
            
            if progress_tracker:
                progress_tracker.update_stage("Draft Generation", 100.0, "Completed")
            
            results["success"] = True
            return results
            
        except Exception as e:
            logger.error(f"Pipeline execution failed: {e}", exc_info=True)
            results["error"] = str(e)
            if progress_tracker:
                progress_tracker.fail(str(e))
            raise
    
    return run_pipeline


# Global job service instance
_job_service = JobService()


def create_pipeline_job(
    document_path: str,
    matter_id: Optional[str] = None,
    tenant_id: str = "default"
) -> str:
    """
    Create a new async pipeline job.
    
    Args:
        document_path: Path to document file
        matter_id: Optional matter ID
        tenant_id: Tenant identifier
    
    Returns:
        Job ID for tracking progress
    """
    job_id = _job_service.create_job(document_path, matter_id, tenant_id)
    pipeline_func = create_async_pipeline_function()
    _job_service.start_job(job_id, pipeline_func)
    return job_id


def get_job_status(job_id: str) -> Optional[Dict[str, Any]]:
    """Get status of a pipeline job"""
    return _job_service.get_job_status(job_id)


def add_progress_callback(job_id: str, callback: Callable):
    """Add a progress callback to a job"""
    _job_service.add_progress_callback(job_id, callback)

