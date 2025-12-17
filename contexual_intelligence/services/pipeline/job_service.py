"""
Pipeline Job Service for Async Processing

Handles async execution of document processing pipeline with progress tracking.
"""

import uuid
import time
import threading
from typing import Optional, Dict, Any, Callable, List
from enum import Enum
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class JobStatus(Enum):
    """Job status enumeration"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ProgressTracker:
    """
    Tracks progress of pipeline execution with real-time updates.
    """
    
    def __init__(self, job_id: str):
        self.job_id = job_id
        self.stages = {}
        self.current_stage = None
        self.current_substage = None
        self.overall_progress = 0.0
        self.start_time = time.time()
        self.last_update = time.time()
        self.lock = threading.Lock()
        self.callbacks: List[Callable] = []
    
    def add_callback(self, callback: Callable[[Dict[str, Any]], None]):
        """Add a callback function to be called on progress updates"""
        self.callbacks.append(callback)
    
    def update_stage(self, stage_name: str, progress: float, substage: Optional[str] = None, details: Optional[Dict] = None):
        """
        Update progress for a stage.
        
        Args:
            stage_name: Name of the stage (e.g., "PDF Parsing", "Graph Building")
            progress: Progress percentage (0.0 to 100.0)
            substage: Optional substage name
            details: Optional additional details
        """
        with self.lock:
            self.current_stage = stage_name
            self.current_substage = substage
            self.stages[stage_name] = {
                "progress": progress,
                "substage": substage,
                "details": details or {},
                "updated_at": time.time()
            }
            self.last_update = time.time()
            
            # Calculate overall progress (weighted by stage importance)
            self._calculate_overall_progress()
            
            # Notify callbacks
            self._notify_callbacks()
    
    def _calculate_overall_progress(self):
        """Calculate overall progress based on stage weights"""
        # Stage weights (sum should be 100)
        weights = {
            "PDF Parsing": 40.0,
            "Clause Segmentation": 5.0,
            "Graph Building": 35.0,
            "Decision Atom Extraction": 10.0,
            "Draft Generation": 10.0
        }
        
        total_weight = 0.0
        weighted_progress = 0.0
        
        for stage_name, weight in weights.items():
            if stage_name in self.stages:
                stage_progress = self.stages[stage_name]["progress"]
                weighted_progress += (stage_progress / 100.0) * weight
                total_weight += weight
        
        if total_weight > 0:
            self.overall_progress = (weighted_progress / total_weight) * 100.0
        else:
            self.overall_progress = 0.0
    
    def _notify_callbacks(self):
        """Notify all registered callbacks"""
        progress_data = self.get_progress()
        for callback in self.callbacks:
            try:
                callback(progress_data)
            except Exception as e:
                logger.warning(f"Error in progress callback: {e}")
    
    def get_progress(self) -> Dict[str, Any]:
        """Get current progress state"""
        with self.lock:
            elapsed = time.time() - self.start_time
            return {
                "job_id": self.job_id,
                "status": "running",
                "overall_progress": round(self.overall_progress, 2),
                "current_stage": self.current_stage,
                "current_substage": self.current_substage,
                "stages": self.stages.copy(),
                "elapsed_seconds": round(elapsed, 2),
                "estimated_remaining_seconds": self._estimate_remaining(),
                "updated_at": datetime.now().isoformat()
            }
    
    def _estimate_remaining(self) -> Optional[float]:
        """Estimate remaining time based on current progress"""
        if self.overall_progress <= 0:
            return None
        
        elapsed = time.time() - self.start_time
        if elapsed > 0 and self.overall_progress > 0:
            total_estimated = (elapsed / (self.overall_progress / 100.0))
            remaining = total_estimated - elapsed
            return max(0, round(remaining, 2))
        return None
    
    def complete(self, result: Optional[Dict[str, Any]] = None):
        """Mark progress as complete"""
        with self.lock:
            self.overall_progress = 100.0
            self.current_stage = "Completed"
            self.current_substage = None
            if result:
                self.stages["Final"] = {
                    "progress": 100.0,
                    "details": result,
                    "updated_at": time.time()
                }
            self._notify_callbacks()
    
    def fail(self, error: str):
        """Mark progress as failed"""
        with self.lock:
            self.current_stage = "Failed"
            self.stages["Error"] = {
                "progress": 0.0,
                "details": {"error": error},
                "updated_at": time.time()
            }
            self._notify_callbacks()


class PipelineJob:
    """
    Represents an async pipeline job.
    """
    
    def __init__(self, job_id: str, document_path: str, matter_id: Optional[str] = None, tenant_id: str = "default"):
        self.job_id = job_id
        self.document_path = document_path
        self.matter_id = matter_id
        self.tenant_id = tenant_id
        self.status = JobStatus.PENDING
        self.progress = ProgressTracker(job_id)
        self.result: Optional[Dict[str, Any]] = None
        self.error: Optional[str] = None
        self.created_at = datetime.now()
        self.started_at: Optional[datetime] = None
        self.completed_at: Optional[datetime] = None
        self.thread: Optional[threading.Thread] = None
    
    def start(self, pipeline_func: Callable):
        """Start the job in a background thread"""
        if self.status != JobStatus.PENDING:
            raise ValueError(f"Job {self.job_id} is not in PENDING status")
        
        self.status = JobStatus.RUNNING
        self.started_at = datetime.now()
        
        def run_pipeline():
            try:
                # Execute pipeline with progress callbacks
                self.result = pipeline_func(
                    document_path=self.document_path,
                    matter_id=self.matter_id,
                    tenant_id=self.tenant_id,
                    progress_tracker=self.progress
                )
                self.status = JobStatus.COMPLETED
                self.completed_at = datetime.now()
                self.progress.complete(self.result)
            except Exception as e:
                self.status = JobStatus.FAILED
                self.error = str(e)
                self.completed_at = datetime.now()
                self.progress.fail(str(e))
                logger.error(f"Job {self.job_id} failed: {e}", exc_info=True)
        
        self.thread = threading.Thread(target=run_pipeline, daemon=True)
        self.thread.start()
    
    def cancel(self):
        """Cancel the job"""
        if self.status == JobStatus.RUNNING:
            self.status = JobStatus.CANCELLED
            # Note: Actual cancellation would require more sophisticated handling
    
    def get_status(self) -> Dict[str, Any]:
        """Get current job status"""
        return {
            "job_id": self.job_id,
            "status": self.status.value,
            "document_path": self.document_path,
            "matter_id": self.matter_id,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "progress": self.progress.get_progress(),
            "result": self.result,
            "error": self.error
        }


class JobService:
    """
    Service for managing async pipeline jobs.
    """
    
    def __init__(self):
        self.jobs: Dict[str, PipelineJob] = {}
        self.lock = threading.Lock()
    
    def create_job(
        self,
        document_path: str,
        matter_id: Optional[str] = None,
        tenant_id: str = "default"
    ) -> str:
        """
        Create a new pipeline job.
        
        Returns:
            Job ID
        """
        job_id = str(uuid.uuid4())
        job = PipelineJob(job_id, document_path, matter_id, tenant_id)
        
        with self.lock:
            self.jobs[job_id] = job
        
        return job_id
    
    def start_job(self, job_id: str, pipeline_func: Callable):
        """Start a job"""
        with self.lock:
            if job_id not in self.jobs:
                raise ValueError(f"Job {job_id} not found")
            job = self.jobs[job_id]
        
        job.start(pipeline_func)
    
    def get_job(self, job_id: str) -> Optional[PipelineJob]:
        """Get a job by ID"""
        with self.lock:
            return self.jobs.get(job_id)
    
    def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get job status"""
        job = self.get_job(job_id)
        if job:
            return job.get_status()
        return None
    
    def add_progress_callback(self, job_id: str, callback: Callable):
        """Add a progress callback to a job"""
        job = self.get_job(job_id)
        if job:
            job.progress.add_callback(callback)
    
    def cleanup_old_jobs(self, max_age_hours: int = 24):
        """Clean up old completed/failed jobs"""
        cutoff_time = time.time() - (max_age_hours * 3600)
        
        with self.lock:
            to_remove = []
            for job_id, job in self.jobs.items():
                if job.completed_at and job.completed_at.timestamp() < cutoff_time:
                    to_remove.append(job_id)
            
            for job_id in to_remove:
                del self.jobs[job_id]
        
        logger.info(f"Cleaned up {len(to_remove)} old jobs")

