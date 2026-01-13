"""
Experiment Tracker

Tracks experiments and results, stores comparison data, and generates statistical reports.
"""

import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime
from dataclasses import dataclass, asdict
from services.evaluation.ab_testing_service import ExperimentResult, ExperimentGroup

logger = logging.getLogger(__name__)


@dataclass
class Experiment:
    """Experiment definition and metadata"""
    experiment_id: str
    name: str
    description: str
    created_at: str
    status: str  # "planned", "running", "completed", "cancelled"
    split_ratio: float
    target_sample_size: int
    metadata: Dict[str, Any]


@dataclass
class ExperimentRecord:
    """Complete experiment record with results"""
    experiment: Experiment
    results: List[ExperimentResult]
    summary: Dict[str, Any]
    completed_at: Optional[str]


class ExperimentTracker:
    """
    Tracks experiments and generates statistical reports.
    
    Features:
    - Experiment registration and tracking
    - Result storage
    - Statistical report generation
    - Comparison data management
    """
    
    def __init__(self, storage_path: Optional[str] = None):
        """
        Initialize experiment tracker.
        
        Args:
            storage_path: Path to store experiment data JSON file
        """
        if storage_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            storage_path = project_root / "contexual_intelligence" / "output" / "experiments.json"
        
        self.storage_path = Path(storage_path)
        self.experiments: Dict[str, Experiment] = {}
        self.records: Dict[str, ExperimentRecord] = {}
        
        # Load existing experiments
        self._load_experiments()
        
        logger.info(f"Experiment tracker initialized (storage: {self.storage_path})")
    
    def _load_experiments(self) -> None:
        """Load experiments from storage file"""
        if not self.storage_path.exists():
            return
        
        try:
            with open(self.storage_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Load experiments
            for exp_data in data.get("experiments", []):
                exp = Experiment(**exp_data)
                self.experiments[exp.experiment_id] = exp
            
            logger.info(f"Loaded {len(self.experiments)} experiments from storage")
        except Exception as e:
            logger.warning(f"Error loading experiments: {e}")
    
    def _save_experiments(self) -> None:
        """Save experiments to storage file"""
        # Ensure directory exists
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        
        data = {
            "experiments": [asdict(exp) for exp in self.experiments.values()],
            "last_updated": datetime.now().isoformat()
        }
        
        with open(self.storage_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        logger.debug(f"Saved {len(self.experiments)} experiments to storage")
    
    def register_experiment(
        self,
        experiment_id: str,
        name: str,
        description: str,
        split_ratio: float = 0.5,
        target_sample_size: int = 50,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Experiment:
        """
        Register a new experiment.
        
        Args:
            experiment_id: Unique experiment identifier
            name: Experiment name
            description: Experiment description
            split_ratio: Split ratio for treatment group
            target_sample_size: Target sample size
            metadata: Optional metadata
        
        Returns:
            Experiment object
        """
        experiment = Experiment(
            experiment_id=experiment_id,
            name=name,
            description=description,
            created_at=datetime.now().isoformat(),
            status="planned",
            split_ratio=split_ratio,
            target_sample_size=target_sample_size,
            metadata=metadata or {}
        )
        
        self.experiments[experiment_id] = experiment
        self._save_experiments()
        
        logger.info(f"Registered experiment: {experiment_id} - {name}")
        
        return experiment
    
    def start_experiment(self, experiment_id: str) -> None:
        """
        Mark experiment as running.
        
        Args:
            experiment_id: Experiment identifier
        """
        if experiment_id in self.experiments:
            self.experiments[experiment_id].status = "running"
            self._save_experiments()
            logger.info(f"Started experiment: {experiment_id}")
        else:
            logger.warning(f"Experiment not found: {experiment_id}")
    
    def complete_experiment(
        self,
        experiment_id: str,
        results: List[ExperimentResult],
        summary: Dict[str, Any]
    ) -> ExperimentRecord:
        """
        Mark experiment as completed and store results.
        
        Args:
            experiment_id: Experiment identifier
            results: List of experiment results
            summary: Experiment summary
        
        Returns:
            ExperimentRecord
        """
        if experiment_id not in self.experiments:
            logger.warning(f"Experiment not found: {experiment_id}")
            return None
        
        experiment = self.experiments[experiment_id]
        experiment.status = "completed"
        
        record = ExperimentRecord(
            experiment=experiment,
            results=results,
            summary=summary,
            completed_at=datetime.now().isoformat()
        )
        
        self.records[experiment_id] = record
        self._save_experiments()
        
        logger.info(f"Completed experiment: {experiment_id} with {len(results)} results")
        
        return record
    
    def get_experiment(self, experiment_id: str) -> Optional[Experiment]:
        """
        Get experiment by ID.
        
        Args:
            experiment_id: Experiment identifier
        
        Returns:
            Experiment if found, None otherwise
        """
        return self.experiments.get(experiment_id)
    
    def get_experiment_record(self, experiment_id: str) -> Optional[ExperimentRecord]:
        """
        Get experiment record with results.
        
        Args:
            experiment_id: Experiment identifier
        
        Returns:
            ExperimentRecord if found, None otherwise
        """
        return self.records.get(experiment_id)
    
    def generate_statistical_report(
        self,
        experiment_id: str
    ) -> Dict[str, Any]:
        """
        Generate statistical report for an experiment.
        
        Args:
            experiment_id: Experiment identifier
        
        Returns:
            Dictionary with statistical report
        """
        record = self.get_experiment_record(experiment_id)
        if not record:
            logger.warning(f"No record found for experiment: {experiment_id}")
            return {}
        
        report = {
            "experiment_id": experiment_id,
            "experiment_name": record.experiment.name,
            "status": record.experiment.status,
            "created_at": record.experiment.created_at,
            "completed_at": record.completed_at,
            "total_results": len(record.results),
            "metrics": {}
        }
        
        # Aggregate results by metric
        for result in record.results:
            metric_name = result.metric_name
            if metric_name not in report["metrics"]:
                report["metrics"][metric_name] = {
                    "control_value": result.control_value,
                    "treatment_value": result.treatment_value,
                    "difference": result.difference,
                    "percent_improvement": result.percent_improvement,
                    "is_significant": result.is_significant,
                    "p_value": result.p_value,
                    "sample_size_control": result.sample_size_control,
                    "sample_size_treatment": result.sample_size_treatment
                }
        
        # Add summary
        report["summary"] = record.summary
        
        return report
    
    def list_experiments(self, status: Optional[str] = None) -> List[Experiment]:
        """
        List all experiments, optionally filtered by status.
        
        Args:
            status: Optional status filter
        
        Returns:
            List of experiments
        """
        experiments = list(self.experiments.values())
        if status:
            experiments = [e for e in experiments if e.status == status]
        return experiments

