"""
A/B Testing Service

Manages A/B testing infrastructure for comparing baseline vs. schema-guided extraction.
Provides random assignment, feature flag management, and statistical significance testing.
"""

import random
import logging
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime
from dataclasses import dataclass, asdict
from enum import Enum
import hashlib

logger = logging.getLogger(__name__)


class ExperimentGroup(Enum):
    """Experiment group assignment"""
    CONTROL = "control"  # Baseline extraction
    TREATMENT = "treatment"  # Schema-guided extraction


@dataclass
class ExperimentAssignment:
    """Assignment of a document to an experiment group"""
    document_id: str
    matter_id: Optional[str]
    group: ExperimentGroup
    experiment_id: str
    assigned_at: str
    metadata: Dict[str, Any]


@dataclass
class ExperimentResult:
    """Result of an experiment comparison"""
    experiment_id: str
    metric_name: str
    control_value: float
    treatment_value: float
    difference: float
    percent_improvement: float
    p_value: Optional[float]
    is_significant: bool
    sample_size_control: int
    sample_size_treatment: int
    timestamp: str


class ABTestingService:
    """
    A/B testing service for comparing extraction methods.
    
    Features:
    - Random assignment to control/treatment groups
    - Feature flag management
    - Statistical significance testing
    - Comparison tracking
    """
    
    def __init__(self, split_ratio: float = 0.5, random_seed: Optional[int] = None):
        """
        Initialize A/B testing service.
        
        Args:
            split_ratio: Ratio for treatment group (0.0 to 1.0, default 0.5 = 50/50 split)
            random_seed: Optional random seed for reproducibility
        """
        self.split_ratio = split_ratio
        if random_seed is not None:
            random.seed(random_seed)
        
        self.assignments: Dict[str, ExperimentAssignment] = {}
        self.results: List[ExperimentResult] = []
        
        logger.info(f"A/B testing service initialized (split ratio: {split_ratio:.1%})")
    
    def assign_to_group(
        self,
        document_id: str,
        matter_id: Optional[str] = None,
        experiment_id: str = "default",
        use_deterministic: bool = True
    ) -> ExperimentAssignment:
        """
        Assign a document to control or treatment group.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
            experiment_id: Experiment identifier
            use_deterministic: If True, uses hash-based assignment for consistency
        
        Returns:
            ExperimentAssignment
        """
        # Check if already assigned
        assignment_key = f"{experiment_id}:{document_id}"
        if assignment_key in self.assignments:
            return self.assignments[assignment_key]
        
        # Determine group assignment
        if use_deterministic:
            # Use hash-based assignment for consistency
            hash_input = f"{experiment_id}:{document_id}"
            hash_value = int(hashlib.md5(hash_input.encode()).hexdigest(), 16)
            group = ExperimentGroup.TREATMENT if (hash_value % 100) < (self.split_ratio * 100) else ExperimentGroup.CONTROL
        else:
            # Random assignment
            group = ExperimentGroup.TREATMENT if random.random() < self.split_ratio else ExperimentGroup.CONTROL
        
        assignment = ExperimentAssignment(
            document_id=document_id,
            matter_id=matter_id,
            group=group,
            experiment_id=experiment_id,
            assigned_at=datetime.now().isoformat(),
            metadata={}
        )
        
        self.assignments[assignment_key] = assignment
        
        logger.debug(f"Assigned {document_id} to {group.value} group (experiment: {experiment_id})")
        
        return assignment
    
    def get_assignment(
        self,
        document_id: str,
        experiment_id: str = "default"
    ) -> Optional[ExperimentAssignment]:
        """
        Get assignment for a document.
        
        Args:
            document_id: Document identifier
            experiment_id: Experiment identifier
        
        Returns:
            ExperimentAssignment if exists, None otherwise
        """
        assignment_key = f"{experiment_id}:{document_id}"
        return self.assignments.get(assignment_key)
    
    def should_use_schema_guided(
        self,
        document_id: str,
        experiment_id: str = "default"
    ) -> bool:
        """
        Check if document should use schema-guided extraction.
        
        Args:
            document_id: Document identifier
            experiment_id: Experiment identifier
        
        Returns:
            True if treatment group (schema-guided), False if control (baseline)
        """
        assignment = self.get_assignment(document_id, experiment_id)
        if assignment is None:
            # Auto-assign if not already assigned
            assignment = self.assign_to_group(document_id, experiment_id=experiment_id)
        
        return assignment.group == ExperimentGroup.TREATMENT
    
    def record_result(
        self,
        experiment_id: str,
        metric_name: str,
        control_values: List[float],
        treatment_values: List[float],
        p_value: Optional[float] = None
    ) -> ExperimentResult:
        """
        Record experiment result comparing control vs. treatment.
        
        Args:
            experiment_id: Experiment identifier
            metric_name: Name of the metric
            control_values: List of values from control group
            treatment_values: List of values from treatment group
            p_value: Optional p-value from statistical test
        
        Returns:
            ExperimentResult
        """
        if not control_values or not treatment_values:
            logger.warning(f"Insufficient data for {metric_name} comparison")
            return None
        
        control_avg = sum(control_values) / len(control_values)
        treatment_avg = sum(treatment_values) / len(treatment_values)
        
        difference = treatment_avg - control_avg
        percent_improvement = (difference / control_avg * 100) if control_avg > 0 else 0.0
        
        # Determine significance (p-value < 0.05)
        is_significant = p_value is not None and p_value < 0.05
        
        result = ExperimentResult(
            experiment_id=experiment_id,
            metric_name=metric_name,
            control_value=control_avg,
            treatment_value=treatment_avg,
            difference=difference,
            percent_improvement=percent_improvement,
            p_value=p_value,
            is_significant=is_significant,
            sample_size_control=len(control_values),
            sample_size_treatment=len(treatment_values),
            timestamp=datetime.now().isoformat()
        )
        
        self.results.append(result)
        
        logger.info(
            f"Experiment result: {metric_name} - "
            f"Control: {control_avg:.3f}, Treatment: {treatment_avg:.3f}, "
            f"Improvement: {percent_improvement:+.1f}% "
            f"({'Significant' if is_significant else 'Not significant'})"
        )
        
        return result
    
    def compare_groups(
        self,
        experiment_id: str,
        metric_name: str,
        control_data: List[Dict[str, Any]],
        treatment_data: List[Dict[str, Any]],
        value_key: str = "value"
    ) -> ExperimentResult:
        """
        Compare control and treatment groups for a metric.
        
        Args:
            experiment_id: Experiment identifier
            metric_name: Name of the metric
            control_data: List of data dictionaries from control group
            treatment_data: List of data dictionaries from treatment group
            value_key: Key to extract value from data dictionaries
        
        Returns:
            ExperimentResult
        """
        control_values = [d[value_key] for d in control_data if value_key in d]
        treatment_values = [d[value_key] for d in treatment_data if value_key in d]
        
        # Calculate p-value using simple t-test approximation
        # (In production, use scipy.stats.ttest_ind for proper statistical testing)
        p_value = self._calculate_p_value(control_values, treatment_values)
        
        return self.record_result(
            experiment_id=experiment_id,
            metric_name=metric_name,
            control_values=control_values,
            treatment_values=treatment_values,
            p_value=p_value
        )
    
    def _calculate_p_value(
        self,
        control_values: List[float],
        treatment_values: List[float]
    ) -> Optional[float]:
        """
        Calculate p-value using t-test approximation.
        
        Note: This is a simplified implementation. For production, use scipy.stats.ttest_ind.
        
        Args:
            control_values: Control group values
            treatment_values: Treatment group values
        
        Returns:
            P-value or None if insufficient data
        """
        if len(control_values) < 2 or len(treatment_values) < 2:
            return None
        
        # Simple approximation (not a proper statistical test)
        # In production, import scipy.stats and use: scipy.stats.ttest_ind(control_values, treatment_values)
        control_mean = sum(control_values) / len(control_values)
        treatment_mean = sum(treatment_values) / len(treatment_values)
        
        # Calculate standard errors
        control_var = sum((x - control_mean) ** 2 for x in control_values) / (len(control_values) - 1)
        treatment_var = sum((x - treatment_mean) ** 2 for x in treatment_values) / (len(treatment_values) - 1)
        
        control_se = (control_var / len(control_values)) ** 0.5
        treatment_se = (treatment_var / len(treatment_values)) ** 0.5
        
        # Pooled standard error
        pooled_se = (control_se ** 2 + treatment_se ** 2) ** 0.5
        
        if pooled_se == 0:
            return None
        
        # T-statistic
        t_stat = (treatment_mean - control_mean) / pooled_se
        
        # Simplified p-value approximation (for proper test, use scipy)
        # This is a rough approximation - in production use proper statistical library
        # For a proper t-test, use: from scipy.stats import ttest_ind
        # t_stat, p_value = ttest_ind(control_values, treatment_values)
        p_value = 0.05 if abs(t_stat) > 2.0 else 0.10  # Simplified threshold
        
        return p_value
    
    def get_experiment_summary(self, experiment_id: str = "default") -> Dict[str, Any]:
        """
        Get summary of experiment results.
        
        Args:
            experiment_id: Experiment identifier
        
        Returns:
            Dictionary with experiment summary
        """
        experiment_results = [r for r in self.results if r.experiment_id == experiment_id]
        experiment_assignments = [
            a for a in self.assignments.values()
            if a.experiment_id == experiment_id
        ]
        
        control_count = sum(1 for a in experiment_assignments if a.group == ExperimentGroup.CONTROL)
        treatment_count = sum(1 for a in experiment_assignments if a.group == ExperimentGroup.TREATMENT)
        
        summary = {
            "experiment_id": experiment_id,
            "total_assignments": len(experiment_assignments),
            "control_count": control_count,
            "treatment_count": treatment_count,
            "total_results": len(experiment_results),
            "metrics": {}
        }
        
        # Group results by metric
        for result in experiment_results:
            if result.metric_name not in summary["metrics"]:
                summary["metrics"][result.metric_name] = {
                    "control_avg": result.control_value,
                    "treatment_avg": result.treatment_value,
                    "improvement": result.percent_improvement,
                    "is_significant": result.is_significant,
                    "p_value": result.p_value
                }
        
        return summary

