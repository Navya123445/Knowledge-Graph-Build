"""
Hybrid Graph Builder

Combines LLM-based extraction with validation and refinement for maximum accuracy.
"""

from typing import List, Dict, Any, Optional
from services.ontology.semantic_relationship_inferencer import SemanticRelationshipInferencer
from services.ontology.ontology_aware_node_creator import OntologyAwareNodeCreator
from services.ontology.ontology_validator import OntologyValidator
# GraphRefiner functionality merged into this file
from services.ontology.neo4j_client import Neo4jClient
from services.ontology.universal_node_mapper import UniversalNodeMapper
from services.generation.llm_service import LLMService
from config.ontology_schema import NodeType, EdgeType
import logging

logger = logging.getLogger(__name__)


class HybridGraphBuilder:
    """
    Hybrid approach that combines:
    1. LLM-based extraction (flexible, adaptive)
    2. Pattern-based validation (ensures accuracy)
    3. Universal ontology patterns (document-agnostic)
    4. Confidence scoring (filters uncertain results)
    """
    
    def __init__(
        self,
        llm_service: Optional[LLMService] = None,
        neo4j_client: Optional[Neo4jClient] = None,
        reference_nodes_csv: Optional[str] = None,
        reference_edges_csv: Optional[str] = None,
        confidence_threshold: float = 0.85
    ):
        """
        Initialize Hybrid Graph Builder.
        
        Args:
            llm_service: LLM service instance
            neo4j_client: Neo4j client instance
            reference_nodes_csv: Path to reference nodes CSV (for validation, optional)
            reference_edges_csv: Path to reference edges CSV (for validation, optional)
            confidence_threshold: Minimum confidence to keep items (0.0-1.0)
        """
        self.llm_service = llm_service or LLMService()
        self.neo4j = neo4j_client or Neo4jClient()
        self.confidence_threshold = confidence_threshold
        
        # Initialize universal node mapper
        self.node_mapper = UniversalNodeMapper()
        
        # Initialize services
        self.relationship_inferencer = SemanticRelationshipInferencer(
            llm_service=self.llm_service,
            neo4j_client=self.neo4j
        )
        
        self.node_creator = OntologyAwareNodeCreator(
            llm_service=self.llm_service,
            neo4j_client=self.neo4j
        )
        
        self.validator = OntologyValidator(
            reference_nodes_csv=reference_nodes_csv,
            reference_edges_csv=reference_edges_csv
        )
        
        # Graph refinement methods are now internal to this class (merged from GraphRefiner)
    
    def build_graph_with_validation(
        self,
        document_id: str,
        document_content: str,
        existing_nodes: List[Dict[str, Any]],
        clauses: List[Dict[str, Any]],
        matter_id: Optional[str] = None,
        reference_nodes: Optional[List[Dict]] = None,
        reference_edges: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """
        Build graph with validation against manual ontology.
        
        Args:
            document_id: Document identifier
            document_content: Full document text
            existing_nodes: Already extracted nodes (from basic extraction)
            clauses: List of clause dictionaries
            matter_id: Optional matter identifier
            reference_nodes: Optional reference nodes (overrides CSV)
            reference_edges: Optional reference edges (overrides CSV)
        
        Returns:
            Summary dictionary with counts and validation metrics
        """
        logger.info(f"Building hybrid graph for document: {document_id}")
        
        summary = {
            "nodes_created": 0,
            "edges_created": 0,
            "validation_accuracy": 0.0,
            "needs_review": []
        }
        
        # Stage 1: LLM-based node creation (fill missing ontology nodes)
        logger.info("Stage 1: Creating missing ontology nodes with LLM...")
        logger.info(f"Input: {len(existing_nodes)} existing nodes")
        new_nodes = self.node_creator.create_missing_ontology_nodes(
            document_id=document_id,
            document_content=document_content,
            existing_nodes=existing_nodes
        )
        
        # Map new nodes using universal mapper
        mapped_new_nodes = []
        for node_data in new_nodes:
            node_type, enhanced_props = self.node_mapper.map_node_type(node_data)
            mapped_new_nodes.append(enhanced_props)
        
        all_nodes = existing_nodes + mapped_new_nodes
        logger.info(f"Stage 1 complete: {len(mapped_new_nodes)} new nodes created, total: {len(all_nodes)} nodes")
        
        # Stage 2: LLM-based relationship inference
        logger.info("Stage 2: Inferring semantic relationships with LLM...")
        inferred_relationships = self.relationship_inferencer.infer_relationships_for_document(
            document_id=document_id,
            document_content=document_content,
            clauses=clauses
        )
        
        # Stage 3: Validate against reference ontology (if available)
        validation_results = None
        if reference_nodes or reference_edges or self.validator.reference_nodes:
            logger.info("Stage 3: Validating against reference ontology...")
            validation_results = self.validator.validate_against_ontology(
                extracted_nodes=all_nodes,
                extracted_relationships=inferred_relationships,
                reference_nodes=reference_nodes,
                reference_edges=reference_edges
            )
            
            summary["validation_accuracy"] = validation_results.get("accuracy", 0.0)
            summary["node_precision"] = validation_results.get("node_metrics", {}).get("precision", 0.0)
            summary["node_recall"] = validation_results.get("node_metrics", {}).get("recall", 0.0)
            summary["node_f1"] = validation_results.get("node_metrics", {}).get("f1_score", 0.0)
            summary["rel_precision"] = validation_results.get("relationship_metrics", {}).get("precision", 0.0)
            summary["rel_recall"] = validation_results.get("relationship_metrics", {}).get("recall", 0.0)
            summary["rel_f1"] = validation_results.get("relationship_metrics", {}).get("f1_score", 0.0)
            
            logger.info(f"Validation accuracy: {summary['validation_accuracy']:.2%}")
            logger.info(f"Node F1: {summary['node_f1']:.2%}, Relationship F1: {summary['rel_f1']:.2%}")
        
        # Stage 4: Refine based on validation
        logger.info("Stage 4: Refining graph based on validation...")
        refined_nodes = self._refine_nodes(
            nodes=all_nodes,
            validation_results=validation_results or {},
            confidence_threshold=self.confidence_threshold
        )
        
        refined_relationships = self._refine_relationships(
            relationships=inferred_relationships,
            validation_results=validation_results or {},
            confidence_threshold=self.confidence_threshold
        )
        
        # Stage 5: Create nodes and relationships in Neo4j
        logger.info("Stage 5: Creating nodes and relationships in graph...")
        
        # Create new ontology nodes
        for node_data in new_nodes:
            if node_data.get("confidence", 1.0) >= self.confidence_threshold:
                node_id = self._create_ontology_node(node_data, document_id, matter_id)
                if node_id:
                    summary["nodes_created"] += 1
        
        # Create inferred relationships
        for rel_data in refined_relationships:
            if rel_data.get("confidence", 1.0) >= self.confidence_threshold:
                success = self._create_inferred_relationship(rel_data, document_id, all_nodes)
                if success:
                    summary["edges_created"] += 1
        
        # Identify items needing review
        if validation_results:
            summary["needs_review"] = validation_results.get("low_confidence_items", {})
            summary["missing_nodes"] = validation_results.get("missing_nodes", [])[:10]
            summary["missing_relationships"] = validation_results.get("missing_relationships", [])[:10]
        
        logger.info(f"Hybrid graph building complete: {summary['nodes_created']} nodes, {summary['edges_created']} relationships")
        return summary
    
    def _create_ontology_node(
        self,
        node_data: Dict[str, Any],
        document_id: str,
        matter_id: Optional[str]
    ) -> Optional[str]:
        """Create an ontology node in Neo4j"""
        try:
            node_type_str = node_data.get("node_type")
            if not node_type_str:
                return None
            
            # Map to NodeType enum
            node_type_map = {
                "Party": NodeType.PARTY,
                "Obligation": NodeType.OBLIGATION,
                "ObligationSet": NodeType.OBLIGATION_SET,
                "LegalConcept": NodeType.LEGAL_CONCEPT,
                "EconomicTerm": NodeType.ECONOMIC_TERM,
                "TimingConcept": NodeType.TIMING_CONCEPT,
                "EventConcept": NodeType.EVENT_CONCEPT,
                "ContractualObject": NodeType.CONTRACTUAL_OBJECT,
                "Qualifier": NodeType.QUALIFIER,
                "ContextualConcept": NodeType.CONTEXTUAL_CONCEPT,
                "LegalEntity": NodeType.LEGAL_ENTITY
            }
            
            node_type = node_type_map.get(node_type_str)
            if not node_type:
                logger.warning(f"Unknown node type: {node_type_str}")
                return None
            
            # Prepare node properties
            import uuid
            from datetime import datetime
            
            node_props = {
                "id": str(uuid.uuid4()),
                "name": node_data.get("name"),
                "document_id": document_id,
                "matter_id": matter_id,
                "confidence": node_data.get("confidence", 0.8),
                "evidence_text": node_data.get("evidence_text", ""),
                "created_at": datetime.now().isoformat(),
                **node_data.get("properties", {})
            }
            
            node_id = self.neo4j.create_node(node_type, node_props)
            return node_id
            
        except Exception as e:
            logger.warning(f"Error creating ontology node: {e}")
            return None
    
    def _create_inferred_relationship(
        self,
        rel_data: Dict[str, Any],
        document_id: str,
        all_nodes: List[Dict[str, Any]]
    ) -> bool:
        """Create an inferred relationship in Neo4j"""
        try:
            source_name = rel_data.get("source_node_name")
            target_name = rel_data.get("target_node_name")
            relationship_type_str = rel_data.get("relationship_type")
            
            if not (source_name and target_name and relationship_type_str):
                return False
            
            # Find source and target nodes
            source_node = next(
                (n for n in all_nodes if n.get("name") == source_name),
                None
            )
            target_node = next(
                (n for n in all_nodes if n.get("name") == target_name),
                None
            )
            
            if not source_node or not target_node:
                logger.warning(f"Could not find nodes for relationship: {source_name} -> {target_name}")
                return False
            
            # Get node IDs
            source_id = source_node.get("id") or source_node.get("name")
            target_id = target_node.get("id") or target_node.get("name")
            
            # Map relationship type to EdgeType enum
            edge_type_map = {
                "OBLIGATED_TO": EdgeType.OBLIGATED_TO,
                "OBLIGATES": EdgeType.OBLIGATES,
                "BACKED_BY": EdgeType.BACKED_BY,
                "GUARANTEES": EdgeType.GUARANTEES,
                "PERFORMED_BY": EdgeType.PERFORMED_BY,
                "SURVIVES_UNTIL": EdgeType.SURVIVES_UNTIL,
                "DUE_AT": EdgeType.DUE_AT,
                "SET_BY": EdgeType.SET_BY,
                "TRIGGERED_BY": EdgeType.TRIGGERED_BY,
                "TERMINATES_UPON": EdgeType.TERMINATES_UPON,
                "REQUIRED_FOR": EdgeType.REQUIRED_FOR,
                "CAPPED_BY": EdgeType.CAPPED_BY,
                "SUBJECT_TO": EdgeType.SUBJECT_TO,
                "QUALIFIED_BY": EdgeType.QUALIFIED_BY,
                "LIMITED_BY": EdgeType.LIMITED_BY,
                "INCLUDED_IN": EdgeType.INCLUDED_IN,
                "GOVERNED_BY": EdgeType.GOVERNED_BY,
                "QUALIFIES": EdgeType.QUALIFIES,
                "LIMITS": EdgeType.LIMITS,
                "RESTRICTED_BY": EdgeType.RESTRICTED_BY
            }
            
            edge_type = edge_type_map.get(relationship_type_str)
            if not edge_type:
                # Fallback to RELATES_TO
                edge_type = EdgeType.RELATES_TO
            
            # Get node types
            source_node_type = self._get_node_type_from_name(source_node)
            target_node_type = self._get_node_type_from_name(target_node)
            
            if not source_node_type or not target_node_type:
                return False
            
            # Create relationship
            success = self.neo4j.create_relationship(
                source_id=source_id,
                target_id=target_id,
                edge_type=edge_type,
                source_label=source_node_type,
                target_label=target_node_type,
                properties={
                    "confidence": rel_data.get("confidence", 0.8),
                    "evidence_text": rel_data.get("evidence_text", ""),
                    "rationale": rel_data.get("rationale", ""),
                    "inferred": True
                }
            )
            
            return success
            
        except Exception as e:
            logger.warning(f"Error creating inferred relationship: {e}")
            return False
    
    def _get_node_type_from_name(self, node: Dict[str, Any]) -> Optional[NodeType]:
        """Get NodeType enum from node data"""
        # Try to get from node_type field first
        node_type_str = node.get("node_type")
        
        # If not found, try to infer from node labels or properties
        if not node_type_str:
            # Check if node has labels (from Neo4j)
            if "labels" in node:
                labels = node["labels"]
                if labels:
                    node_type_str = labels[0]
        
        if not node_type_str:
            return None
        
        node_type_map = {
            "Party": NodeType.PARTY,
            "Obligation": NodeType.OBLIGATION,
            "ObligationSet": NodeType.OBLIGATION_SET,
            "LegalConcept": NodeType.LEGAL_CONCEPT,
            "EconomicTerm": NodeType.ECONOMIC_TERM,
            "TimingConcept": NodeType.TIMING_CONCEPT,
            "EventConcept": NodeType.EVENT_CONCEPT,
            "ContractualObject": NodeType.CONTRACTUAL_OBJECT,
            "Qualifier": NodeType.QUALIFIER,
            "ContextualConcept": NodeType.CONTEXTUAL_CONCEPT,
            "LegalEntity": NodeType.LEGAL_ENTITY,
            "DefinedTerm": NodeType.DEFINED_TERM,
            "Warranty": NodeType.WARRANTY,
            "Indemnity": NodeType.INDEMNITY,
            "Covenant": NodeType.COVENANT,
            "Term": NodeType.TERM,
            "Clause": NodeType.CLAUSE,
            "Document": NodeType.DOCUMENT
        }
        
        return node_type_map.get(node_type_str)
    
    # Graph refinement methods (merged from GraphRefiner)
    def _refine_nodes(
        self,
        nodes: List[Dict[str, Any]],
        validation_results: Dict[str, Any],
        confidence_threshold: float = 0.85
    ) -> List[Dict[str, Any]]:
        """
        Refine nodes based on validation results.
        
        Args:
            nodes: Extracted nodes
            validation_results: Validation results from OntologyValidator
            confidence_threshold: Minimum confidence to keep
        
        Returns:
            Refined list of nodes
        """
        logger.info("Refining nodes based on validation results")
        
        # Filter by confidence
        high_conf_nodes = [
            n for n in nodes
            if n.get("confidence", 1.0) >= confidence_threshold
        ]
        
        logger.info(f"Refined {len(high_conf_nodes)} nodes (from {len(nodes)} original)")
        return high_conf_nodes
    
    def _refine_relationships(
        self,
        relationships: List[Dict[str, Any]],
        validation_results: Dict[str, Any],
        confidence_threshold: float = 0.85
    ) -> List[Dict[str, Any]]:
        """
        Refine relationships based on validation results.
        
        Args:
            relationships: Extracted relationships
            validation_results: Validation results from OntologyValidator
            confidence_threshold: Minimum confidence to keep
        
        Returns:
            Refined list of relationships
        """
        logger.info("Refining relationships based on validation results")
        
        # Filter by confidence
        high_conf_relationships = [
            r for r in relationships
            if r.get("confidence", 1.0) >= confidence_threshold
        ]
        
        logger.info(f"Refined {len(high_conf_relationships)} relationships (from {len(relationships)} original)")
        return high_conf_relationships

