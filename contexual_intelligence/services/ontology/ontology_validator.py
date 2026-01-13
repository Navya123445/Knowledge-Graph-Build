"""
Ontology Validator

Validates extracted nodes and relationships against manual ontology reference.
Provides accuracy metrics and identifies missing/mismatched items.
"""

from typing import List, Dict, Any, Optional, Tuple
import logging
import csv
from pathlib import Path

logger = logging.getLogger(__name__)


class OntologyValidator:
    """
    Validates extracted graph against manual ontology reference.
    
    This service:
    1. Compares extracted nodes to reference ontology
    2. Compares extracted relationships to reference ontology
    3. Calculates accuracy metrics
    4. Identifies missing and mismatched items
    """
    
    def __init__(self, reference_nodes_csv: Optional[str] = None, reference_edges_csv: Optional[str] = None):
        """
        Initialize validator with reference ontology.
        
        Args:
            reference_nodes_csv: Path to reference nodes CSV (reference ontology)
            reference_edges_csv: Path to reference edges CSV (reference ontology)
        """
        self.reference_nodes = []
        self.reference_edges = []
        
        if reference_nodes_csv:
            self.reference_nodes = self._load_nodes_csv(reference_nodes_csv)
        if reference_edges_csv:
            self.reference_edges = self._load_edges_csv(reference_edges_csv)
    
    def validate_against_ontology(
        self,
        extracted_nodes: List[Dict[str, Any]],
        extracted_relationships: List[Dict[str, Any]],
        reference_nodes: Optional[List[Dict]] = None,
        reference_edges: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """
        Validate extracted graph against reference ontology.
        
        Args:
            extracted_nodes: List of extracted node dictionaries
            extracted_relationships: List of extracted relationship dictionaries
            reference_nodes: Optional reference nodes (overrides loaded CSV)
            reference_edges: Optional reference edges (overrides loaded CSV)
        
        Returns:
            Validation results dictionary with accuracy metrics
        """
        logger.info("Validating extracted graph against reference ontology")
        
        ref_nodes = reference_nodes or self.reference_nodes
        ref_edges = reference_edges or self.reference_edges
        
        if not ref_nodes and not ref_edges:
            logger.warning("No reference ontology provided for validation")
            return {
                "accuracy": 0.0,
                "node_metrics": {},
                "relationship_metrics": {},
                "missing_nodes": [],
                "missing_relationships": [],
                "extra_nodes": [],
                "extra_relationships": []
            }
        
        # Validate nodes
        node_metrics = self._validate_nodes(extracted_nodes, ref_nodes)
        
        # Validate relationships
        relationship_metrics = self._validate_relationships(extracted_relationships, ref_edges)
        
        # Calculate overall accuracy
        overall_accuracy = (
            node_metrics.get("f1_score", 0.0) + relationship_metrics.get("f1_score", 0.0)
        ) / 2.0
        
        return {
            "accuracy": overall_accuracy,
            "node_metrics": node_metrics,
            "relationship_metrics": relationship_metrics,
            "missing_nodes": node_metrics.get("missing", []),
            "missing_relationships": relationship_metrics.get("missing", []),
            "extra_nodes": node_metrics.get("extra", []),
            "extra_relationships": relationship_metrics.get("extra", []),
            "low_confidence_items": self._identify_low_confidence_items(
                extracted_nodes, extracted_relationships
            )
        }
    
    def _validate_nodes(
        self,
        extracted_nodes: List[Dict],
        reference_nodes: List[Dict]
    ) -> Dict[str, Any]:
        """Validate extracted nodes against reference"""
        
        # Extract node names/labels
        ref_node_names = {row.get("Node_Label", "").strip() for row in reference_nodes if row.get("Node_Label")}
        extracted_node_names = {
            n.get("name", "").strip() 
            for n in extracted_nodes 
            if n.get("name")
        }
        
        # Calculate metrics
        true_positives = len(ref_node_names & extracted_node_names)
        false_positives = len(extracted_node_names - ref_node_names)
        false_negatives = len(ref_node_names - extracted_node_names)
        
        precision = true_positives / len(extracted_node_names) if extracted_node_names else 0.0
        recall = true_positives / len(ref_node_names) if ref_node_names else 0.0
        f1_score = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
        
        missing = list(ref_node_names - extracted_node_names)
        extra = list(extracted_node_names - ref_node_names)
        
        return {
            "precision": precision,
            "recall": recall,
            "f1_score": f1_score,
            "true_positives": true_positives,
            "false_positives": false_positives,
            "false_negatives": false_negatives,
            "missing": missing[:20],  # Limit to first 20
            "extra": extra[:20]
        }
    
    def _validate_relationships(
        self,
        extracted_relationships: List[Dict],
        reference_edges: List[Dict]
    ) -> Dict[str, Any]:
        """Validate extracted relationships against reference"""
        
        # Create relationship tuples (source, edge_type, target)
        ref_rels = set()
        for row in reference_edges:
            source = row.get("Source_Node", "").strip()
            edge_type = row.get("Edge_Type", "").strip()
            target = row.get("Target_Node", "").strip()
            if source and edge_type and target:
                ref_rels.add((source, edge_type, target))
        
        extracted_rels = set()
        for rel in extracted_relationships:
            source = (rel.get("source_node_name") or rel.get("source") or "").strip()
            edge_type = (rel.get("relationship_type") or rel.get("edge_type") or rel.get("type") or "").strip()
            target = (rel.get("target_node_name") or rel.get("target") or "").strip()
            if source and edge_type and target:
                extracted_rels.add((source, edge_type, target))
        
        # Calculate metrics
        true_positives = len(ref_rels & extracted_rels)
        false_positives = len(extracted_rels - ref_rels)
        false_negatives = len(ref_rels - extracted_rels)
        
        precision = true_positives / len(extracted_rels) if extracted_rels else 0.0
        recall = true_positives / len(ref_rels) if ref_rels else 0.0
        f1_score = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
        
        missing = list(ref_rels - extracted_rels)
        extra = list(extracted_rels - ref_rels)
        
        return {
            "precision": precision,
            "recall": recall,
            "f1_score": f1_score,
            "true_positives": true_positives,
            "false_positives": false_positives,
            "false_negatives": false_negatives,
            "missing": [f"{s} -[{t}]-> {d}" for s, t, d in list(missing)[:20]],
            "extra": [f"{s} -[{t}]-> {d}" for s, t, d in list(extra)[:20]]
        }
    
    def _identify_low_confidence_items(
        self,
        extracted_nodes: List[Dict],
        extracted_relationships: List[Dict],
        threshold: float = 0.85
    ) -> Dict[str, List[Dict]]:
        """Identify items with low confidence scores"""
        
        low_conf_nodes = [
            n for n in extracted_nodes
            if n.get("confidence", 1.0) < threshold
        ]
        
        low_conf_relationships = [
            r for r in extracted_relationships
            if r.get("confidence", 1.0) < threshold
        ]
        
        return {
            "nodes": low_conf_nodes[:10],
            "relationships": low_conf_relationships[:10]
        }
    
    def _load_nodes_csv(self, csv_path: str) -> List[Dict]:
        """Load reference nodes from CSV"""
        nodes = []
        try:
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                nodes = list(reader)
            logger.info(f"Loaded {len(nodes)} reference nodes from {csv_path}")
        except Exception as e:
            logger.error(f"Error loading nodes CSV: {e}")
        return nodes
    
    def _load_edges_csv(self, csv_path: str) -> List[Dict]:
        """Load reference edges from CSV"""
        edges = []
        try:
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                edges = list(reader)
            logger.info(f"Loaded {len(edges)} reference edges from {csv_path}")
        except Exception as e:
            logger.error(f"Error loading edges CSV: {e}")
        return edges

