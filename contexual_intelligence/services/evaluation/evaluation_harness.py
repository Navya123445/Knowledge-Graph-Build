"""
Evaluation Harness

Automated metrics collection system for pipeline evaluation.
Integrates with pipeline for real-time tracking and provides dashboard data.
"""

import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime
from dataclasses import dataclass, asdict
import os

logger = logging.getLogger(__name__)


@dataclass
class MetricResult:
    """Result of a single metric evaluation"""
    metric_name: str
    value: float
    target: float
    baseline: Optional[float]
    unit: str
    timestamp: str
    status: str  # "pass", "fail", "warning"
    metadata: Dict[str, Any]


@dataclass
class EvaluationResult:
    """Complete evaluation result for a document or matter"""
    matter_id: Optional[str]
    document_id: Optional[str]
    timestamp: str
    metrics: List[MetricResult]
    overall_score: float
    phase: str
    metadata: Dict[str, Any]


class EvaluationHarness:
    """
    Evaluation harness for automated metrics collection.
    
    Provides:
    - Real-time metrics tracking
    - Integration with pipeline
    - Success criteria validation
    - Dashboard data generation
    """
    
    def __init__(self, success_criteria_path: Optional[str] = None):
        """
        Initialize evaluation harness.
        
        Args:
            success_criteria_path: Path to success_criteria.json file
        """
        # Load success criteria
        if success_criteria_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            success_criteria_path = project_root / "contexual_intelligence" / "config" / "success_criteria.json"
        
        self.success_criteria_path = Path(success_criteria_path)
        self.success_criteria = self._load_success_criteria()
        
        # Metrics storage (in-memory for now, can be extended to database)
        self.metrics_history: List[EvaluationResult] = []
        
        logger.info("Evaluation harness initialized")
    
    def _load_success_criteria(self) -> Dict[str, Any]:
        """Load success criteria from JSON file"""
        try:
            with open(self.success_criteria_path, 'r', encoding='utf-8') as f:
                criteria = json.load(f)
            logger.info(f"Loaded success criteria from {self.success_criteria_path}")
            return criteria
        except FileNotFoundError:
            logger.warning(f"Success criteria file not found: {self.success_criteria_path}")
            return {}
        except json.JSONDecodeError as e:
            logger.error(f"Error parsing success criteria: {e}")
            return {}
    
    def evaluate_structural_completeness(
        self,
        required_fields_extracted: int,
        total_required_fields: int,
        matter_id: Optional[str] = None,
        document_id: Optional[str] = None
    ) -> MetricResult:
        """
        Evaluate structural completeness metric.
        
        Args:
            required_fields_extracted: Number of required fields that were extracted
            total_required_fields: Total number of required fields
            matter_id: Optional matter ID
            document_id: Optional document ID
        
        Returns:
            MetricResult with completeness score
        """
        if total_required_fields == 0:
            completeness = 0.0
        else:
            completeness = required_fields_extracted / total_required_fields
        
        target = self.success_criteria.get("success_criteria", {}).get(
            "structural_completeness", {}
        ).get("target", 0.90)
        
        baseline = self.success_criteria.get("success_criteria", {}).get(
            "structural_completeness", {}
        ).get("baseline", 0.55)
        
        status = "pass" if completeness >= target else ("warning" if completeness >= baseline else "fail")
        
        return MetricResult(
            metric_name="structural_completeness",
            value=completeness,
            target=target,
            baseline=baseline,
            unit="percentage",
            timestamp=datetime.now().isoformat(),
            status=status,
            metadata={
                "required_fields_extracted": required_fields_extracted,
                "total_required_fields": total_required_fields,
                "matter_id": matter_id,
                "document_id": document_id
            }
        )
    
    def evaluate_cross_clause_consistency(
        self,
        consistent_items: int,
        total_items: int,
        matter_id: Optional[str] = None
    ) -> MetricResult:
        """
        Evaluate cross-clause consistency metric.
        
        Args:
            consistent_items: Number of items that are consistent
            total_items: Total number of items to check
            matter_id: Optional matter ID
        
        Returns:
            MetricResult with consistency score
        """
        if total_items == 0:
            consistency = 1.0
        else:
            consistency = consistent_items / total_items
        
        target = self.success_criteria.get("success_criteria", {}).get(
            "cross_clause_consistency", {}
        ).get("target", 1.0)
        
        status = "pass" if consistency >= target else "fail"
        
        return MetricResult(
            metric_name="cross_clause_consistency",
            value=consistency,
            target=target,
            baseline=None,
            unit="percentage",
            timestamp=datetime.now().isoformat(),
            status=status,
            metadata={
                "consistent_items": consistent_items,
                "total_items": total_items,
                "matter_id": matter_id
            }
        )
    
    def evaluate_policy_compliance(
        self,
        compliant_rules: int,
        total_rules: int,
        matter_id: Optional[str] = None
    ) -> MetricResult:
        """
        Evaluate policy compliance metric.
        
        Args:
            compliant_rules: Number of rules that are compliant
            total_rules: Total number of rules checked
            matter_id: Optional matter ID
        
        Returns:
            MetricResult with compliance score
        """
        if total_rules == 0:
            compliance = 1.0
        else:
            compliance = compliant_rules / total_rules
        
        target = self.success_criteria.get("success_criteria", {}).get(
            "policy_compliance", {}
        ).get("target", 0.95)
        
        status = "pass" if compliance >= target else ("warning" if compliance >= 0.80 else "fail")
        
        return MetricResult(
            metric_name="policy_compliance",
            value=compliance,
            target=target,
            baseline=None,
            unit="percentage",
            timestamp=datetime.now().isoformat(),
            status=status,
            metadata={
                "compliant_rules": compliant_rules,
                "total_rules": total_rules,
                "matter_id": matter_id
            }
        )
    
    def evaluate_time_to_partner_ready(
        self,
        time_seconds: float,
        matter_id: Optional[str] = None
    ) -> MetricResult:
        """
        Evaluate time-to-partner-ready metric.
        
        Args:
            time_seconds: Time taken from intake to review-ready draft (in seconds)
            matter_id: Optional matter ID
        
        Returns:
            MetricResult with time metric
        """
        target = self.success_criteria.get("success_criteria", {}).get(
            "time_to_partner_ready", {}
        ).get("target", 180)  # 3 minutes in seconds
        
        status = "pass" if time_seconds <= target else ("warning" if time_seconds <= target * 1.5 else "fail")
        
        return MetricResult(
            metric_name="time_to_partner_ready",
            value=time_seconds,
            target=target,
            baseline=None,
            unit="seconds",
            timestamp=datetime.now().isoformat(),
            status=status,
            metadata={
                "matter_id": matter_id,
                "time_minutes": time_seconds / 60
            }
        )
    
    def evaluate_extraction_completeness(
        self,
        fields_extracted: int,
        total_required_fields: int,
        document_id: Optional[str] = None
    ) -> MetricResult:
        """
        Evaluate extraction completeness (few-shot learning metric).
        
        Args:
            fields_extracted: Number of fields extracted
            total_required_fields: Total required fields
            document_id: Optional document ID
        
        Returns:
            MetricResult with extraction completeness score
        """
        if total_required_fields == 0:
            completeness = 0.0
        else:
            completeness = fields_extracted / total_required_fields
        
        target = self.success_criteria.get("few_shot_learning_metrics", {}).get(
            "extraction_completeness", {}
        ).get("target", 0.85)
        
        baseline = self.success_criteria.get("few_shot_learning_metrics", {}).get(
            "extraction_completeness", {}
        ).get("baseline", 0.55)
        
        status = "pass" if completeness >= target else ("warning" if completeness >= baseline else "fail")
        
        return MetricResult(
            metric_name="extraction_completeness",
            value=completeness,
            target=target,
            baseline=baseline,
            unit="percentage",
            timestamp=datetime.now().isoformat(),
            status=status,
            metadata={
                "fields_extracted": fields_extracted,
                "total_required_fields": total_required_fields,
                "document_id": document_id
            }
        )
    
    def evaluate_draft_completeness(
        self,
        complete_sections: int,
        total_sections: int,
        matter_id: Optional[str] = None
    ) -> MetricResult:
        """
        Evaluate draft completeness (few-shot learning metric).
        
        Args:
            complete_sections: Number of sections fully populated
            total_sections: Total number of sections
            matter_id: Optional matter ID
        
        Returns:
            MetricResult with draft completeness score
        """
        if total_sections == 0:
            completeness = 0.0
        else:
            completeness = complete_sections / total_sections
        
        target = self.success_criteria.get("few_shot_learning_metrics", {}).get(
            "draft_completeness", {}
        ).get("target", 0.90)
        
        baseline = self.success_criteria.get("few_shot_learning_metrics", {}).get(
            "draft_completeness", {}
        ).get("baseline", 0.65)
        
        status = "pass" if completeness >= target else ("warning" if completeness >= baseline else "fail")
        
        return MetricResult(
            metric_name="draft_completeness",
            value=completeness,
            target=target,
            baseline=baseline,
            unit="percentage",
            timestamp=datetime.now().isoformat(),
            status=status,
            metadata={
                "complete_sections": complete_sections,
                "total_sections": total_sections,
                "matter_id": matter_id
            }
        )
    
    def evaluate_all_metrics(
        self,
        metrics_data: Dict[str, Any],
        matter_id: Optional[str] = None,
        document_id: Optional[str] = None,
        phase: str = "unknown"
    ) -> EvaluationResult:
        """
        Evaluate all metrics for a document or matter.
        
        Args:
            metrics_data: Dictionary containing metric values
            matter_id: Optional matter ID
            document_id: Optional document ID
            phase: Current phase name
        
        Returns:
            EvaluationResult with all metrics
        """
        results = []
        
        # Structural completeness
        if "structural_completeness" in metrics_data:
            data = metrics_data["structural_completeness"]
            results.append(self.evaluate_structural_completeness(
                data.get("required_fields_extracted", 0),
                data.get("total_required_fields", 0),
                matter_id,
                document_id
            ))
        
        # Cross-clause consistency
        if "cross_clause_consistency" in metrics_data:
            data = metrics_data["cross_clause_consistency"]
            results.append(self.evaluate_cross_clause_consistency(
                data.get("consistent_items", 0),
                data.get("total_items", 0),
                matter_id
            ))
        
        # Policy compliance
        if "policy_compliance" in metrics_data:
            data = metrics_data["policy_compliance"]
            results.append(self.evaluate_policy_compliance(
                data.get("compliant_rules", 0),
                data.get("total_rules", 0),
                matter_id
            ))
        
        # Time to partner ready
        if "time_to_partner_ready" in metrics_data:
            results.append(self.evaluate_time_to_partner_ready(
                metrics_data["time_to_partner_ready"],
                matter_id
            ))
        
        # Extraction completeness
        if "extraction_completeness" in metrics_data:
            data = metrics_data["extraction_completeness"]
            results.append(self.evaluate_extraction_completeness(
                data.get("fields_extracted", 0),
                data.get("total_required_fields", 0),
                document_id
            ))
        
        # Draft completeness
        if "draft_completeness" in metrics_data:
            data = metrics_data["draft_completeness"]
            results.append(self.evaluate_draft_completeness(
                data.get("complete_sections", 0),
                data.get("total_sections", 0),
                matter_id
            ))
        
        # Calculate overall score (average of all metrics)
        if results:
            overall_score = sum(r.value for r in results) / len(results)
        else:
            overall_score = 0.0
        
        evaluation_result = EvaluationResult(
            matter_id=matter_id,
            document_id=document_id,
            timestamp=datetime.now().isoformat(),
            metrics=results,
            overall_score=overall_score,
            phase=phase,
            metadata=metrics_data
        )
        
        # Store in history
        self.metrics_history.append(evaluation_result)
        
        return evaluation_result
    
    def get_dashboard_data(self, limit: int = 100) -> Dict[str, Any]:
        """
        Get data for KPI dashboard.
        
        Args:
            limit: Maximum number of recent evaluations to include
        
        Returns:
            Dictionary with dashboard data
        """
        recent_evaluations = self.metrics_history[-limit:] if len(self.metrics_history) > limit else self.metrics_history
        
        # Aggregate metrics
        metric_aggregates = {}
        for evaluation in recent_evaluations:
            for metric in evaluation.metrics:
                if metric.metric_name not in metric_aggregates:
                    metric_aggregates[metric.metric_name] = {
                        "values": [],
                        "target": metric.target,
                        "baseline": metric.baseline,
                        "unit": metric.unit
                    }
                metric_aggregates[metric.metric_name]["values"].append(metric.value)
        
        # Calculate averages
        dashboard_data = {
            "timestamp": datetime.now().isoformat(),
            "total_evaluations": len(self.metrics_history),
            "recent_evaluations": len(recent_evaluations),
            "metrics": {}
        }
        
        for metric_name, data in metric_aggregates.items():
            values = data["values"]
            dashboard_data["metrics"][metric_name] = {
                "average": sum(values) / len(values) if values else 0.0,
                "min": min(values) if values else 0.0,
                "max": max(values) if values else 0.0,
                "target": data["target"],
                "baseline": data["baseline"],
                "unit": data["unit"],
                "count": len(values)
            }
        
        return dashboard_data
    
    def check_go_no_go_criteria(self, phase: str) -> Dict[str, Any]:
        """
        Check if Go/No-Go criteria are met for a phase.
        
        Args:
            phase: Phase name (e.g., "phase_1", "phase_2")
        
        Returns:
            Dictionary with criteria check results
        """
        criteria = self.success_criteria.get("go_no_go_criteria", {}).get(phase, {})
        
        if not criteria:
            return {
                "phase": phase,
                "status": "unknown",
                "message": f"No criteria defined for {phase}",
                "criteria": []
            }
        
        # For now, return the criteria list
        # In production, this would check actual system state
        return {
            "phase": phase,
            "status": "pending",
            "description": criteria.get("description", ""),
            "criteria": criteria.get("criteria", []),
            "message": "Criteria checking not yet implemented - manual verification required"
        }

