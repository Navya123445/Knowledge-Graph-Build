"""
Baseline Metrics Collector

Collects baseline performance measurements from the current system
before enhancements are implemented. Used for comparison and improvement tracking.
"""

import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime
from dataclasses import dataclass, asdict

logger = logging.getLogger(__name__)


@dataclass
class BaselineMeasurement:
    """Single baseline measurement"""
    metric_name: str
    value: float
    unit: str
    timestamp: str
    sample_size: int
    metadata: Dict[str, Any]


@dataclass
class BaselineReport:
    """Complete baseline performance report"""
    collected_at: str
    measurements: List[BaselineMeasurement]
    notes: str
    system_version: str


class BaselineMetricsCollector:
    """
    Collects baseline performance measurements from current system.
    
    Measures:
    - Extraction completeness (~50-60% expected)
    - Section completion (~60-70% expected)
    - Placeholder rate (~20-30% expected)
    - Processing time
    - Other baseline metrics
    """
    
    def __init__(self, output_path: Optional[str] = None):
        """
        Initialize baseline metrics collector.
        
        Args:
            output_path: Path to save baseline report JSON file
        """
        if output_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            output_path = project_root / "contexual_intelligence" / "output" / "baseline_metrics.json"
        
        self.output_path = Path(output_path)
        self.measurements: List[BaselineMeasurement] = []
        
        logger.info(f"Baseline metrics collector initialized (output: {self.output_path})")
    
    def measure_extraction_completeness(
        self,
        fields_extracted: int,
        total_required_fields: int,
        sample_size: int = 1,
        document_ids: Optional[List[str]] = None
    ) -> BaselineMeasurement:
        """
        Measure extraction completeness baseline.
        
        Args:
            fields_extracted: Number of fields extracted
            total_required_fields: Total required fields
            sample_size: Number of documents measured
            document_ids: Optional list of document IDs
        
        Returns:
            BaselineMeasurement
        """
        if total_required_fields == 0:
            completeness = 0.0
        else:
            completeness = fields_extracted / total_required_fields
        
        measurement = BaselineMeasurement(
            metric_name="extraction_completeness",
            value=completeness,
            unit="percentage",
            timestamp=datetime.now().isoformat(),
            sample_size=sample_size,
            metadata={
                "fields_extracted": fields_extracted,
                "total_required_fields": total_required_fields,
                "document_ids": document_ids or []
            }
        )
        
        self.measurements.append(measurement)
        logger.info(f"Baseline extraction completeness: {completeness:.2%} (sample size: {sample_size})")
        
        return measurement
    
    def measure_section_completion(
        self,
        complete_sections: int,
        total_sections: int,
        sample_size: int = 1,
        matter_ids: Optional[List[str]] = None
    ) -> BaselineMeasurement:
        """
        Measure section completion baseline.
        
        Args:
            complete_sections: Number of complete sections
            total_sections: Total sections
            sample_size: Number of documents measured
            matter_ids: Optional list of matter IDs
        
        Returns:
            BaselineMeasurement
        """
        if total_sections == 0:
            completion = 0.0
        else:
            completion = complete_sections / total_sections
        
        measurement = BaselineMeasurement(
            metric_name="section_completion",
            value=completion,
            unit="percentage",
            timestamp=datetime.now().isoformat(),
            sample_size=sample_size,
            metadata={
                "complete_sections": complete_sections,
                "total_sections": total_sections,
                "matter_ids": matter_ids or []
            }
        )
        
        self.measurements.append(measurement)
        logger.info(f"Baseline section completion: {completion:.2%} (sample size: {sample_size})")
        
        return measurement
    
    def measure_placeholder_rate(
        self,
        placeholder_count: int,
        total_words: int,
        sample_size: int = 1,
        document_ids: Optional[List[str]] = None
    ) -> BaselineMeasurement:
        """
        Measure placeholder rate baseline.
        
        Args:
            placeholder_count: Number of placeholders found
            total_words: Total words in generated content
            sample_size: Number of documents measured
            document_ids: Optional list of document IDs
        
        Returns:
            BaselineMeasurement
        """
        if total_words == 0:
            rate = 0.0
        else:
            rate = placeholder_count / total_words
        
        measurement = BaselineMeasurement(
            metric_name="placeholder_rate",
            value=rate,
            unit="percentage",
            timestamp=datetime.now().isoformat(),
            sample_size=sample_size,
            metadata={
                "placeholder_count": placeholder_count,
                "total_words": total_words,
                "document_ids": document_ids or []
            }
        )
        
        self.measurements.append(measurement)
        logger.info(f"Baseline placeholder rate: {rate:.2%} (sample size: {sample_size})")
        
        return measurement
    
    def measure_processing_time(
        self,
        time_seconds: float,
        sample_size: int = 1,
        document_ids: Optional[List[str]] = None
    ) -> BaselineMeasurement:
        """
        Measure processing time baseline.
        
        Args:
            time_seconds: Average processing time in seconds
            sample_size: Number of documents measured
            document_ids: Optional list of document IDs
        
        Returns:
            BaselineMeasurement
        """
        measurement = BaselineMeasurement(
            metric_name="processing_time",
            value=time_seconds,
            unit="seconds",
            timestamp=datetime.now().isoformat(),
            sample_size=sample_size,
            metadata={
                "time_minutes": time_seconds / 60,
                "document_ids": document_ids or []
            }
        )
        
        self.measurements.append(measurement)
        logger.info(f"Baseline processing time: {time_seconds:.2f}s ({time_seconds/60:.2f} min) (sample size: {sample_size})")
        
        return measurement
    
    def collect_from_pipeline(
        self,
        pipeline_results: List[Dict[str, Any]],
        system_version: str = "baseline"
    ) -> BaselineReport:
        """
        Collect baseline metrics from pipeline results.
        
        Args:
            pipeline_results: List of pipeline result dictionaries
            system_version: System version identifier
        
        Returns:
            BaselineReport
        """
        logger.info(f"Collecting baseline metrics from {len(pipeline_results)} pipeline results")
        
        # Aggregate metrics
        total_fields_extracted = 0
        total_required_fields = 0
        total_complete_sections = 0
        total_sections = 0
        total_placeholders = 0
        total_words = 0
        processing_times = []
        document_ids = []
        
        for result in pipeline_results:
            # Extraction completeness
            if "extraction" in result:
                extraction = result["extraction"]
                total_fields_extracted += extraction.get("fields_extracted", 0)
                total_required_fields += extraction.get("total_required_fields", 0)
            
            # Section completion
            if "draft" in result:
                draft = result["draft"]
                total_complete_sections += draft.get("complete_sections", 0)
                total_sections += draft.get("total_sections", 0)
                total_placeholders += draft.get("placeholder_count", 0)
                total_words += draft.get("total_words", 0)
            
            # Processing time
            if "processing_time" in result:
                processing_times.append(result["processing_time"])
            
            # Document IDs
            if "document_id" in result:
                document_ids.append(result["document_id"])
        
        # Create measurements
        if total_required_fields > 0:
            self.measure_extraction_completeness(
                total_fields_extracted,
                total_required_fields,
                len(pipeline_results),
                document_ids
            )
        
        if total_sections > 0:
            self.measure_section_completion(
                total_complete_sections,
                total_sections,
                len(pipeline_results),
                [r.get("matter_id") for r in pipeline_results if "matter_id" in r]
            )
        
        if total_words > 0:
            self.measure_placeholder_rate(
                total_placeholders,
                total_words,
                len(pipeline_results),
                document_ids
            )
        
        if processing_times:
            avg_time = sum(processing_times) / len(processing_times)
            self.measure_processing_time(
                avg_time,
                len(pipeline_results),
                document_ids
            )
        
        # Create report
        report = BaselineReport(
            collected_at=datetime.now().isoformat(),
            measurements=self.measurements,
            notes=f"Baseline measurements from current system (pre-enhancement). Sample size: {len(pipeline_results)} documents.",
            system_version=system_version
        )
        
        # Save report
        self.save_report(report)
        
        return report
    
    def save_report(self, report: BaselineReport) -> None:
        """
        Save baseline report to JSON file.
        
        Args:
            report: BaselineReport to save
        """
        # Ensure output directory exists
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Convert to dict for JSON serialization
        report_dict = {
            "collected_at": report.collected_at,
            "system_version": report.system_version,
            "notes": report.notes,
            "measurements": [asdict(m) for m in report.measurements]
        }
        
        with open(self.output_path, 'w', encoding='utf-8') as f:
            json.dump(report_dict, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Baseline report saved to {self.output_path}")
    
    def load_report(self) -> Optional[BaselineReport]:
        """
        Load baseline report from JSON file.
        
        Returns:
            BaselineReport if file exists, None otherwise
        """
        if not self.output_path.exists():
            logger.warning(f"Baseline report not found: {self.output_path}")
            return None
        
        try:
            with open(self.output_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            measurements = [
                BaselineMeasurement(**m) for m in data.get("measurements", [])
            ]
            
            report = BaselineReport(
                collected_at=data.get("collected_at", ""),
                measurements=measurements,
                notes=data.get("notes", ""),
                system_version=data.get("system_version", "unknown")
            )
            
            logger.info(f"Baseline report loaded from {self.output_path}")
            return report
            
        except Exception as e:
            logger.error(f"Error loading baseline report: {e}")
            return None
    
    def get_summary(self) -> Dict[str, Any]:
        """
        Get summary of baseline measurements.
        
        Returns:
            Dictionary with summary statistics
        """
        summary = {
            "total_measurements": len(self.measurements),
            "metrics": {}
        }
        
        # Group by metric name
        metric_groups = {}
        for measurement in self.measurements:
            name = measurement.metric_name
            if name not in metric_groups:
                metric_groups[name] = []
            metric_groups[name].append(measurement.value)
        
        # Calculate statistics
        for name, values in metric_groups.items():
            summary["metrics"][name] = {
                "average": sum(values) / len(values) if values else 0.0,
                "min": min(values) if values else 0.0,
                "max": max(values) if values else 0.0,
                "count": len(values),
                "unit": self.measurements[0].unit if self.measurements else "unknown"
            }
        
        return summary

