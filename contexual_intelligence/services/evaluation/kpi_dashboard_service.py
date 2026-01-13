"""
KPI Dashboard Service

Provides real-time KPI tracking, automated alerting, and historical trend analysis
for the pipeline evaluation metrics.
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from services.evaluation.evaluation_harness import EvaluationHarness, EvaluationResult, MetricResult

logger = logging.getLogger(__name__)


@dataclass
class Alert:
    """Alert for threshold violation"""
    metric_name: str
    current_value: float
    threshold: float
    severity: str  # "critical", "warning", "info"
    message: str
    timestamp: str


@dataclass
class TrendData:
    """Trend data for a metric"""
    metric_name: str
    values: List[float]
    timestamps: List[str]
    trend: str  # "increasing", "decreasing", "stable"
    change_percent: float


class KPIDashboardService:
    """
    KPI Dashboard service for real-time tracking and alerting.
    
    Features:
    - Real-time KPI tracking
    - Automated alerting for threshold violations
    - Historical trend analysis
    - Dashboard data generation
    """
    
    def __init__(self, evaluation_harness: Optional[EvaluationHarness] = None):
        """
        Initialize KPI dashboard service.
        
        Args:
            evaluation_harness: Optional EvaluationHarness instance
        """
        self.evaluation_harness = evaluation_harness or EvaluationHarness()
        self.alerts: List[Alert] = []
        self.trend_history: Dict[str, List[float]] = {}
        
        # Thresholds for alerting
        self.thresholds = {
            "extraction_completeness": {"warning": 0.75, "critical": 0.60},
            "draft_completeness": {"warning": 0.80, "critical": 0.65},
            "processing_time": {"warning": 300, "critical": 600},  # seconds
            "user_satisfaction": {"warning": 3.5, "critical": 3.0},
            "policy_compliance": {"warning": 0.85, "critical": 0.70}
        }
        
        logger.info("KPI dashboard service initialized")
    
    def update_metrics(self, evaluation_result: EvaluationResult) -> List[Alert]:
        """
        Update metrics from evaluation result and check for alerts.
        
        Args:
            evaluation_result: EvaluationResult to process
        
        Returns:
            List of alerts generated
        """
        new_alerts = []
        
        for metric in evaluation_result.metrics:
            # Update trend history
            if metric.metric_name not in self.trend_history:
                self.trend_history[metric.metric_name] = []
            self.trend_history[metric.metric_name].append(metric.value)
            
            # Check thresholds and generate alerts
            alerts = self._check_thresholds(metric)
            new_alerts.extend(alerts)
            self.alerts.extend(alerts)
        
        return new_alerts
    
    def _check_thresholds(self, metric: MetricResult) -> List[Alert]:
        """
        Check if metric violates thresholds and generate alerts.
        
        Args:
            metric: MetricResult to check
        
        Returns:
            List of alerts
        """
        alerts = []
        
        if metric.metric_name not in self.thresholds:
            return alerts
        
        thresholds = self.thresholds[metric.metric_name]
        
        # Check critical threshold
        if "critical" in thresholds:
            if metric.value < thresholds["critical"]:
                alert = Alert(
                    metric_name=metric.metric_name,
                    current_value=metric.value,
                    threshold=thresholds["critical"],
                    severity="critical",
                    message=f"{metric.metric_name} is below critical threshold: {metric.value:.2%} < {thresholds['critical']:.2%}",
                    timestamp=datetime.now().isoformat()
                )
                alerts.append(alert)
                logger.warning(f"CRITICAL ALERT: {alert.message}")
        
        # Check warning threshold
        if "warning" in thresholds:
            if thresholds["critical"] < metric.value < thresholds["warning"]:
                alert = Alert(
                    metric_name=metric.metric_name,
                    current_value=metric.value,
                    threshold=thresholds["warning"],
                    severity="warning",
                    message=f"{metric.metric_name} is below warning threshold: {metric.value:.2%} < {thresholds['warning']:.2%}",
                    timestamp=datetime.now().isoformat()
                )
                alerts.append(alert)
                logger.warning(f"WARNING: {alert.message}")
        
        return alerts
    
    def get_dashboard_data(
        self,
        time_range_hours: int = 24,
        include_trends: bool = True
    ) -> Dict[str, Any]:
        """
        Get dashboard data for KPI visualization.
        
        Args:
            time_range_hours: Time range for data (default: 24 hours)
            include_trends: Whether to include trend analysis
        
        Returns:
            Dictionary with dashboard data
        """
        # Get base dashboard data from evaluation harness
        dashboard_data = self.evaluation_harness.get_dashboard_data()
        
        # Add alerts
        recent_alerts = [
            alert for alert in self.alerts
            if datetime.fromisoformat(alert.timestamp) > datetime.now() - timedelta(hours=time_range_hours)
        ]
        
        dashboard_data["alerts"] = {
            "total": len(recent_alerts),
            "critical": len([a for a in recent_alerts if a.severity == "critical"]),
            "warning": len([a for a in recent_alerts if a.severity == "warning"]),
            "recent": [asdict(a) for a in recent_alerts[-10:]]  # Last 10 alerts
        }
        
        # Add trends if requested
        if include_trends:
            dashboard_data["trends"] = self._calculate_trends()
        
        # Add status summary
        dashboard_data["status"] = self._calculate_status(dashboard_data["metrics"])
        
        return dashboard_data
    
    def _calculate_trends(self) -> Dict[str, TrendData]:
        """
        Calculate trends for all metrics.
        
        Returns:
            Dictionary of trend data by metric name
        """
        trends = {}
        
        for metric_name, values in self.trend_history.items():
            if len(values) < 2:
                continue
            
            # Simple trend calculation (compare first half to second half)
            mid_point = len(values) // 2
            first_half_avg = sum(values[:mid_point]) / len(values[:mid_point])
            second_half_avg = sum(values[mid_point:]) / len(values[mid_point:])
            
            if first_half_avg == 0:
                change_percent = 0.0
            else:
                change_percent = ((second_half_avg - first_half_avg) / first_half_avg) * 100
            
            if change_percent > 5:
                trend = "increasing"
            elif change_percent < -5:
                trend = "decreasing"
            else:
                trend = "stable"
            
            trends[metric_name] = TrendData(
                metric_name=metric_name,
                values=values,
                timestamps=[datetime.now().isoformat()] * len(values),  # Simplified
                trend=trend,
                change_percent=change_percent
            )
        
        return trends
    
    def _calculate_status(self, metrics: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calculate overall status summary.
        
        Args:
            metrics: Dictionary of metric data
        
        Returns:
            Status summary dictionary
        """
        total_metrics = len(metrics)
        passing_metrics = 0
        warning_metrics = 0
        failing_metrics = 0
        
        for metric_name, data in metrics.items():
            if "target" in data and "average" in data:
                if data["average"] >= data["target"]:
                    passing_metrics += 1
                elif data["average"] >= data.get("baseline", 0):
                    warning_metrics += 1
                else:
                    failing_metrics += 1
        
        overall_status = "healthy"
        if failing_metrics > 0:
            overall_status = "critical"
        elif warning_metrics > total_metrics * 0.3:
            overall_status = "warning"
        
        return {
            "overall_status": overall_status,
            "total_metrics": total_metrics,
            "passing": passing_metrics,
            "warning": warning_metrics,
            "failing": failing_metrics,
            "pass_rate": passing_metrics / total_metrics if total_metrics > 0 else 0.0
        }
    
    def get_metric_summary(self, metric_name: str) -> Dict[str, Any]:
        """
        Get detailed summary for a specific metric.
        
        Args:
            metric_name: Name of the metric
        
        Returns:
            Dictionary with metric summary
        """
        dashboard_data = self.evaluation_harness.get_dashboard_data()
        
        if metric_name not in dashboard_data["metrics"]:
            return {"error": f"Metric {metric_name} not found"}
        
        metric_data = dashboard_data["metrics"][metric_name]
        
        # Get trend if available
        trend = None
        if metric_name in self.trend_history:
            trends = self._calculate_trends()
            if metric_name in trends:
                trend = asdict(trends[metric_name])
        
        # Get recent alerts
        recent_alerts = [
            asdict(a) for a in self.alerts
            if a.metric_name == metric_name
        ][-5:]  # Last 5 alerts
        
        return {
            "metric_name": metric_name,
            "current_value": metric_data["average"],
            "target": metric_data["target"],
            "baseline": metric_data.get("baseline"),
            "min": metric_data["min"],
            "max": metric_data["max"],
            "unit": metric_data["unit"],
            "sample_count": metric_data["count"],
            "trend": trend,
            "recent_alerts": recent_alerts,
            "status": "pass" if metric_data["average"] >= metric_data["target"] else "fail"
        }
    
    def clear_alerts(self, older_than_hours: int = 24) -> int:
        """
        Clear old alerts.
        
        Args:
            older_than_hours: Clear alerts older than this many hours
        
        Returns:
            Number of alerts cleared
        """
        cutoff_time = datetime.now() - timedelta(hours=older_than_hours)
        
        initial_count = len(self.alerts)
        self.alerts = [
            alert for alert in self.alerts
            if datetime.fromisoformat(alert.timestamp) > cutoff_time
        ]
        
        cleared = initial_count - len(self.alerts)
        logger.info(f"Cleared {cleared} alerts older than {older_than_hours} hours")
        
        return cleared

