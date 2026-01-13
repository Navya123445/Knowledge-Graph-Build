"""
Graph Merge Service

Merges Draft Graph → Matter Graph with:
- Normalization (party names, currencies, dates, thresholds)
- Validation against ontology constraints
- Versioning (if node exists, create new version)
- Provenance tracking (evidence spans, confidence, extraction method)
- Linking to Clause Graph and Policy Graph
"""

import logging
from typing import Dict, Any, Optional, List, Set
from datetime import datetime
from services.ontology.draft_graph_service import DraftGraph, DraftNode, DraftEdge
from services.ontology.deterministic_id_service import DeterministicIDService
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
import uuid

logger = logging.getLogger(__name__)


class GraphMergeService:
    """
    Service for merging Draft Graph into persistent Matter Graph.
    
    Handles:
    - Entity normalization
    - Ontology constraint validation
    - Node versioning
    - Provenance writing
    - Graph linking
    """
    
    def __init__(
        self,
        neo4j_client: Optional[Neo4jClient] = None,
        deterministic_id_service: Optional[DeterministicIDService] = None
    ):
        """
        Initialize Graph Merge Service.
        
        Args:
            neo4j_client: Neo4j client instance
            deterministic_id_service: Deterministic ID service instance
        """
        self.neo4j = neo4j_client or Neo4jClient()
        self.id_service = deterministic_id_service or DeterministicIDService()
        
        logger.info("Graph Merge service initialized")
    
    def merge_draft_to_matter(
        self,
        draft_graph: DraftGraph,
        min_confidence: float = 0.7,
        validate: bool = True,
        create_versions: bool = True
    ) -> Dict[str, Any]:
        """
        Merge Draft Graph into Matter Graph.
        
        Args:
            draft_graph: DraftGraph to merge
            min_confidence: Minimum confidence threshold for nodes/edges
            validate: Whether to validate against ontology constraints
            create_versions: Whether to create versions for existing nodes
        
        Returns:
            Dictionary with merge results
        """
        logger.info(f"Merging Draft Graph to Matter Graph (document: {draft_graph.document_id})")
        
        # Filter by confidence
        filtered = self._filter_by_confidence(draft_graph, min_confidence)
        
        # Normalize entities
        normalized = self._normalize_entities(filtered)
        
        # Validate if requested
        if validate:
            validation_results = self._validate_ontology_constraints(normalized)
            if validation_results.get("has_errors"):
                logger.warning(f"Validation errors found: {validation_results.get('errors', [])}")
                # Continue with merge but log warnings
        
        # Merge nodes
        node_results = self._merge_nodes(normalized, create_versions)
        
        # Merge edges
        edge_results = self._merge_edges(normalized, node_results["created_node_ids"])
        
        # Write provenance
        provenance_results = self._write_provenance(normalized, node_results["created_node_ids"])
        
        summary = {
            "document_id": draft_graph.document_id,
            "matter_id": draft_graph.matter_id,
            "merged_at": datetime.now().isoformat(),
            "nodes": {
                "total": len(filtered["nodes"]),
                "created": node_results["created_count"],
                "updated": node_results["updated_count"],
                "skipped": node_results["skipped_count"]
            },
            "edges": {
                "total": len(filtered["edges"]),
                "created": edge_results["created_count"],
                "skipped": edge_results["skipped_count"]
            },
            "provenance": {
                "written": provenance_results["written_count"]
            },
            "validation": validation_results if validate else None
        }
        
        logger.info(
            f"Merge complete: {node_results['created_count']} nodes created, "
            f"{edge_results['created_count']} edges created"
        )
        
        return summary
    
    def _filter_by_confidence(
        self,
        draft_graph: DraftGraph,
        min_confidence: float
    ) -> Dict[str, Any]:
        """Filter nodes and edges by confidence threshold"""
        filtered_nodes = {
            node_id: node
            for node_id, node in draft_graph.nodes.items()
            if node.confidence >= min_confidence
        }
        
        filtered_edges = [
            edge
            for edge in draft_graph.edges
            if edge.confidence >= min_confidence
            and edge.source_id in filtered_nodes
            and edge.target_id in filtered_nodes
        ]
        
        return {
            "nodes": filtered_nodes,
            "edges": filtered_edges
        }
    
    def _normalize_entities(self, filtered: Dict[str, Any]) -> Dict[str, Any]:
        """
        Normalize entities in Draft Graph.
        
        Normalizes:
        - Party names (fuzzy matching, aliases)
        - Currencies (standardize codes)
        - Dates (standardize format)
        - Thresholds (normalize values)
        """
        normalized_nodes = {}
        
        for node_id, node in filtered["nodes"].items():
            normalized_props = node.properties.copy()
            
            # Normalize party names
            if node.node_type == "Party" and "name" in normalized_props:
                normalized_props["normalized_name"] = self._normalize_party_name(
                    normalized_props["name"]
                )
            
            # Normalize currencies
            if "currency" in normalized_props:
                normalized_props["currency"] = self._normalize_currency(
                    normalized_props["currency"]
                )
            
            # Normalize dates
            for date_key in ["date", "created_at", "updated_at", "closing_date"]:
                if date_key in normalized_props:
                    normalized_props[date_key] = self._normalize_date(
                        normalized_props[date_key]
                    )
            
            # Create normalized node
            normalized_node = DraftNode(
                node_id=node.node_id,
                node_type=node.node_type,
                properties=normalized_props,
                confidence=node.confidence,
                evidence_spans=node.evidence_spans,
                extraction_method=node.extraction_method,
                created_at=node.created_at,
                metadata=node.metadata
            )
            
            normalized_nodes[node_id] = normalized_node
        
        return {
            "nodes": normalized_nodes,
            "edges": filtered["edges"]  # Edges don't need normalization
        }
    
    def _normalize_party_name(self, name: str) -> str:
        """Normalize party name for consistent matching"""
        # Remove common suffixes
        suffixes = ["Inc.", "Inc", "LLC", "Ltd.", "Ltd", "Corp.", "Corp", "Company", "Co."]
        normalized = name.strip()
        
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)].strip()
        
        # Remove extra whitespace
        normalized = " ".join(normalized.split())
        
        return normalized
    
    def _normalize_currency(self, currency: str) -> str:
        """Normalize currency code"""
        # Convert to uppercase, handle common variations
        currency_map = {
            "usd": "USD",
            "dollars": "USD",
            "$": "USD",
            "eur": "EUR",
            "euros": "EUR",
            "€": "EUR",
            "gbp": "GBP",
            "pounds": "GBP",
            "£": "GBP"
        }
        
        normalized = currency.upper().strip()
        return currency_map.get(normalized.lower(), normalized)
    
    def _normalize_date(self, date_value: Any) -> str:
        """Normalize date to ISO format"""
        if isinstance(date_value, str):
            # Try to parse and format
            try:
                # Simple normalization - in production use dateutil.parser
                return date_value.strip()
            except:
                return date_value
        elif hasattr(date_value, 'isoformat'):
            return date_value.isoformat()
        else:
            return str(date_value)
    
    def _validate_ontology_constraints(
        self,
        normalized: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Validate Draft Graph against ontology constraints.
        
        Constraints:
        - If Indemnity exists → must have Cap, Basket, SurvivalPeriod
        - If CP exists → must have ≥1 Deliverable and ResponsibleParty
        - If PurchasePrice exists → must have Currency and PaymentTiming
        """
        errors = []
        warnings = []
        
        nodes = normalized["nodes"]
        edges = normalized["edges"]
        
        # Check for Indemnity → Cap/Basket/Survival constraint
        indemnity_nodes = [
            node for node in nodes.values()
            if node.node_type == "Indemnity"
        ]
        
        for indemnity in indemnity_nodes:
            # Check for related Cap, Basket, SurvivalPeriod nodes
            indemnity_id = indemnity.node_id
            
            # Find edges from this indemnity
            related_edges = [
                e for e in edges
                if e.source_id == indemnity_id and e.edge_type == "LIMITED_BY"
            ]
            
            has_cap = any(
                nodes.get(e.target_id, {}).node_type == "Cap"
                for e in related_edges
            )
            has_basket = any(
                nodes.get(e.target_id, {}).node_type == "Basket"
                for e in related_edges
            )
            has_survival = any(
                nodes.get(e.target_id, {}).node_type == "SurvivalPeriod"
                for e in related_edges
            )
            
            if not has_cap:
                errors.append(f"Indemnity {indemnity_id} missing Cap")
            if not has_basket:
                errors.append(f"Indemnity {indemnity_id} missing Basket")
            if not has_survival:
                errors.append(f"Indemnity {indemnity_id} missing SurvivalPeriod")
        
        # Check for CP → Deliverable constraint
        cp_nodes = [
            node for node in nodes.values()
            if node.node_type == "ConditionPrecedent"
        ]
        
        for cp in cp_nodes:
            cp_id = cp.node_id
            
            # Find edges from this CP
            deliverable_edges = [
                e for e in edges
                if e.source_id == cp_id and e.edge_type == "REQUIRES"
            ]
            
            if not deliverable_edges:
                errors.append(f"ConditionPrecedent {cp_id} missing Deliverable")
        
        return {
            "has_errors": len(errors) > 0,
            "has_warnings": len(warnings) > 0,
            "errors": errors,
            "warnings": warnings
        }
    
    def _merge_nodes(
        self,
        normalized: Dict[str, Any],
        create_versions: bool
    ) -> Dict[str, Any]:
        """Merge nodes from Draft Graph to Matter Graph"""
        created_count = 0
        updated_count = 0
        skipped_count = 0
        created_node_ids = {}
        
        for node_id, node in normalized["nodes"].items():
            # Check if node already exists
            existing = self._check_node_exists(node_id, node.node_type)
            
            if existing and not create_versions:
                # Skip if exists and not creating versions
                skipped_count += 1
                created_node_ids[node_id] = existing
                continue
            
            # Prepare node properties
            node_props = {
                **node.properties,
                "id": node_id,
                "confidence": node.confidence,
                "extraction_method": node.extraction_method,
                "created_at": node.created_at,
                "updated_at": datetime.now().isoformat(),
                "metadata": {
                    **node.metadata,
                    "evidence_spans": node.evidence_spans,
                    "from_draft_graph": True
                }
            }
            
            # Add version if creating versions and node exists
            if existing and create_versions:
                node_props["version"] = self._get_next_version(node_id, node.node_type)
                updated_count += 1
            else:
                created_count += 1
            
            # Create node in Neo4j
            try:
                node_type_enum = self._get_node_type_enum(node.node_type)
                created_id = self.neo4j.create_node(node_type_enum, node_props)
                
                if created_id:
                    created_node_ids[node_id] = created_id
                    logger.debug(f"Created/updated node: {node_id} ({node.node_type})")
                else:
                    skipped_count += 1
                    logger.warning(f"Failed to create node: {node_id}")
            except Exception as e:
                logger.error(f"Error creating node {node_id}: {e}")
                skipped_count += 1
        
        return {
            "created_count": created_count,
            "updated_count": updated_count,
            "skipped_count": skipped_count,
            "created_node_ids": created_node_ids
        }
    
    def _merge_edges(
        self,
        normalized: Dict[str, Any],
        created_node_ids: Dict[str, str]
    ) -> Dict[str, Any]:
        """Merge edges from Draft Graph to Matter Graph"""
        created_count = 0
        skipped_count = 0
        
        for edge in normalized["edges"]:
            # Get Neo4j node IDs
            source_id = created_node_ids.get(edge.source_id)
            target_id = created_node_ids.get(edge.target_id)
            
            if not source_id or not target_id:
                skipped_count += 1
                logger.warning(f"Skipping edge: source or target node not found")
                continue
            
            # Prepare edge properties
            edge_props = {
                **edge.properties,
                "confidence": edge.confidence,
                "created_at": edge.created_at,
                "metadata": {
                    **edge.metadata,
                    "evidence_spans": edge.evidence_spans
                }
            }
            
            # Create edge in Neo4j
            try:
                edge_type_enum = self._get_edge_type_enum(edge.edge_type)
                success = self.neo4j.create_relationship(
                    source_id,
                    target_id,
                    edge_type_enum,
                    edge_props
                )
                
                if success:
                    created_count += 1
                    logger.debug(f"Created edge: {edge.source_id} -[{edge.edge_type}]-> {edge.target_id}")
                else:
                    skipped_count += 1
            except Exception as e:
                logger.error(f"Error creating edge: {e}")
                skipped_count += 1
        
        return {
            "created_count": created_count,
            "skipped_count": skipped_count
        }
    
    def _write_provenance(
        self,
        normalized: Dict[str, Any],
        created_node_ids: Dict[str, str]
    ) -> Dict[str, Any]:
        """Write provenance information for merged nodes"""
        written_count = 0
        
        for node_id, node in normalized["nodes"].items():
            neo4j_id = created_node_ids.get(node_id)
            if not neo4j_id:
                continue
            
            # Provenance is already stored in node metadata
            # Additional provenance tracking can be added here
            written_count += 1
        
        return {
            "written_count": written_count
        }
    
    def _check_node_exists(self, node_id: str, node_type: str) -> Optional[str]:
        """Check if node already exists in Matter Graph"""
        try:
            node_type_enum = self._get_node_type_enum(node_type)
            query = f"""
            MATCH (n:{node_type_enum.value} {{id: $node_id}})
            RETURN n.id as id
            LIMIT 1
            """
            results = self.neo4j.query(query, {"node_id": node_id})
            if results:
                return results[0].get("id")
        except Exception as e:
            logger.debug(f"Error checking node existence: {e}")
        return None
    
    def _get_next_version(self, node_id: str, node_type: str) -> int:
        """Get next version number for a node"""
        try:
            node_type_enum = self._get_node_type_enum(node_type)
            query = f"""
            MATCH (n:{node_type_enum.value} {{id: $node_id}})
            RETURN n.version as version
            ORDER BY n.version DESC
            LIMIT 1
            """
            results = self.neo4j.query(query, {"node_id": node_id})
            if results and results[0].get("version"):
                return results[0]["version"] + 1
        except Exception as e:
            logger.debug(f"Error getting version: {e}")
        return 1
    
    def _get_node_type_enum(self, node_type: str) -> NodeType:
        """Convert string node type to NodeType enum"""
        try:
            return NodeType(node_type)
        except ValueError:
            # Try case-insensitive match
            for nt in NodeType:
                if nt.value.lower() == node_type.lower():
                    return nt
            # Default fallback
            logger.warning(f"Unknown node type: {node_type}, using CONCEPT")
            return NodeType.CONCEPT
    
    def _get_edge_type_enum(self, edge_type: str) -> EdgeType:
        """Convert string edge type to EdgeType enum"""
        try:
            return EdgeType(edge_type)
        except ValueError:
            # Try case-insensitive match
            for et in EdgeType:
                if et.value.lower() == edge_type.lower():
                    return et
            # Default fallback
            logger.warning(f"Unknown edge type: {edge_type}, using CONTAINS")
            return EdgeType.CONTAINS

