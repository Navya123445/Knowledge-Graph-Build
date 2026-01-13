"""
Draft Graph Service

Stores extracted candidates in a temporary Draft Graph before committing to Matter Graph.
Tracks confidence scores, evidence spans, and does NOT write to persistent Matter Graph yet.

This enables:
- Validation before commit
- User review opportunity
- Confidence-based filtering
- Safe rollback
"""

import logging
from typing import Dict, Any, Optional, List, Set
from datetime import datetime
from dataclasses import dataclass, asdict
from collections import defaultdict
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
import json

logger = logging.getLogger(__name__)


@dataclass
class DraftNode:
    """Node in Draft Graph"""
    node_id: str
    node_type: str
    properties: Dict[str, Any]
    confidence: float
    evidence_spans: List[Dict[str, Any]]  # List of {text, start, end, source}
    extraction_method: str
    created_at: str
    metadata: Dict[str, Any]


@dataclass
class DraftEdge:
    """Edge in Draft Graph"""
    source_id: str
    target_id: str
    edge_type: str
    properties: Dict[str, Any]
    confidence: float
    evidence_spans: List[Dict[str, Any]]
    created_at: str
    metadata: Dict[str, Any]


@dataclass
class DraftGraph:
    """Complete Draft Graph structure"""
    document_id: str
    matter_id: Optional[str]
    created_at: str
    nodes: Dict[str, DraftNode]  # node_id -> DraftNode
    edges: List[DraftEdge]
    metadata: Dict[str, Any]
    status: str = "draft"  # "draft", "pending_review", "approved", "rejected", "committed"
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[str] = None
    review_notes: Optional[str] = None


class DraftGraphService:
    """
    Service for managing Draft Graph (staging area before Matter Graph commit).
    
    Draft Graph is stored in-memory and persisted to Neo4j, then can be:
    - Validated
    - Reviewed by user
    - Committed to Matter Graph via GraphMergeService
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        """
        Initialize Draft Graph service.
        
        Args:
            neo4j_client: Neo4j client instance for persistence
        """
        # In-memory storage (for fast access)
        self.draft_graphs: Dict[str, DraftGraph] = {}  # document_id -> DraftGraph
        
        # Neo4j client for persistence
        self.neo4j = neo4j_client or Neo4jClient()
        
        logger.info("Draft Graph service initialized with Neo4j persistence")
    
    def create_draft_graph(
        self,
        document_id: str,
        matter_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> DraftGraph:
        """
        Create a new Draft Graph for a document.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
            metadata: Optional metadata
        
        Returns:
            DraftGraph instance
        """
        draft_graph = DraftGraph(
            document_id=document_id,
            matter_id=matter_id,
            created_at=datetime.now().isoformat(),
            nodes={},
            edges=[],
            metadata=metadata or {},
            status="draft"
        )
        
        self.draft_graphs[document_id] = draft_graph
        
        # Persist to Neo4j
        self._persist_draft_graph(draft_graph)
        
        logger.info(f"Created Draft Graph for document: {document_id}")
        
        return draft_graph
    
    def get_draft_graph(self, document_id: str) -> Optional[DraftGraph]:
        """
        Get Draft Graph for a document.
        
        First checks in-memory cache, then loads from Neo4j if not found.
        
        Args:
            document_id: Document identifier
        
        Returns:
            DraftGraph if exists, None otherwise
        """
        # Check in-memory cache first
        if document_id in self.draft_graphs:
            return self.draft_graphs[document_id]
        
        # Load from Neo4j
        return self._load_draft_graph_from_neo4j(document_id)
    
    def add_node(
        self,
        document_id: str,
        node_id: str,
        node_type: str,
        properties: Dict[str, Any],
        confidence: float,
        evidence_spans: Optional[List[Dict[str, Any]]] = None,
        extraction_method: str = "unknown",
        metadata: Optional[Dict[str, Any]] = None
    ) -> DraftNode:
        """
        Add a node to Draft Graph.
        
        Args:
            document_id: Document identifier
            node_id: Node identifier (deterministic ID)
            node_type: Node type (e.g., "Party", "DecisionAtom")
            properties: Node properties
            confidence: Confidence score (0.0 to 1.0)
            evidence_spans: List of evidence text spans
            extraction_method: Method used for extraction
            metadata: Optional metadata
        
        Returns:
            DraftNode instance
        """
        draft_graph = self.get_draft_graph(document_id)
        if not draft_graph:
            draft_graph = self.create_draft_graph(document_id)
        
        node = DraftNode(
            node_id=node_id,
            node_type=node_type,
            properties=properties,
            confidence=confidence,
            evidence_spans=evidence_spans or [],
            extraction_method=extraction_method,
            created_at=datetime.now().isoformat(),
            metadata=metadata or {}
        )
        
        draft_graph.nodes[node_id] = node
        
        # Persist changes to Neo4j
        self._persist_draft_graph(draft_graph)
        
        logger.debug(f"Added node {node_id} ({node_type}) to Draft Graph (confidence: {confidence:.2f})")
        
        return node
    
    def add_edge(
        self,
        document_id: str,
        source_id: str,
        target_id: str,
        edge_type: str,
        properties: Optional[Dict[str, Any]] = None,
        confidence: float = 1.0,
        evidence_spans: Optional[List[Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> DraftEdge:
        """
        Add an edge to Draft Graph.
        
        Args:
            document_id: Document identifier
            source_id: Source node ID
            target_id: Target node ID
            edge_type: Edge type (e.g., "HAS_CLAUSE", "SUPPORTED_BY")
            properties: Edge properties
            confidence: Confidence score (0.0 to 1.0)
            evidence_spans: List of evidence text spans
            metadata: Optional metadata
        
        Returns:
            DraftEdge instance
        """
        draft_graph = self.get_draft_graph(document_id)
        if not draft_graph:
            draft_graph = self.create_draft_graph(document_id)
        
        # Verify nodes exist
        if source_id not in draft_graph.nodes:
            logger.warning(f"Source node {source_id} not found in Draft Graph")
        if target_id not in draft_graph.nodes:
            logger.warning(f"Target node {target_id} not found in Draft Graph")
        
        edge = DraftEdge(
            source_id=source_id,
            target_id=target_id,
            edge_type=edge_type,
            properties=properties or {},
            confidence=confidence,
            evidence_spans=evidence_spans or [],
            created_at=datetime.now().isoformat(),
            metadata=metadata or {}
        )
        
        draft_graph.edges.append(edge)
        
        # Persist changes to Neo4j
        self._persist_draft_graph(draft_graph)
        
        logger.debug(f"Added edge {source_id} -[{edge_type}]-> {target_id} (confidence: {confidence:.2f})")
        
        return edge
    
    def filter_by_confidence(
        self,
        document_id: str,
        min_confidence: float = 0.7
    ) -> Dict[str, Any]:
        """
        Filter Draft Graph nodes and edges by confidence threshold.
        
        Args:
            document_id: Document identifier
            min_confidence: Minimum confidence threshold
        
        Returns:
            Dictionary with filtered nodes and edges
        """
        draft_graph = self.get_draft_graph(document_id)
        if not draft_graph:
            return {"nodes": {}, "edges": []}
        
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
        
        logger.info(
            f"Filtered Draft Graph: {len(filtered_nodes)}/{len(draft_graph.nodes)} nodes, "
            f"{len(filtered_edges)}/{len(draft_graph.edges)} edges (min confidence: {min_confidence})"
        )
        
        return {
            "nodes": filtered_nodes,
            "edges": filtered_edges,
            "filtered_at": datetime.now().isoformat(),
            "min_confidence": min_confidence
        }
    
    def get_statistics(self, document_id: str) -> Dict[str, Any]:
        """
        Get statistics about Draft Graph.
        
        Args:
            document_id: Document identifier
        
        Returns:
            Dictionary with statistics
        """
        draft_graph = self.get_draft_graph(document_id)
        if not draft_graph:
            return {}
        
        # Count nodes by type
        node_type_counts = defaultdict(int)
        confidence_scores = []
        
        for node in draft_graph.nodes.values():
            node_type_counts[node.node_type] += 1
            confidence_scores.append(node.confidence)
        
        # Count edges by type
        edge_type_counts = defaultdict(int)
        edge_confidences = []
        
        for edge in draft_graph.edges:
            edge_type_counts[edge.edge_type] += 1
            edge_confidences.append(edge.confidence)
        
        stats = {
            "document_id": document_id,
            "matter_id": draft_graph.matter_id,
            "created_at": draft_graph.created_at,
            "total_nodes": len(draft_graph.nodes),
            "total_edges": len(draft_graph.edges),
            "node_types": dict(node_type_counts),
            "edge_types": dict(edge_type_counts),
            "avg_node_confidence": sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0.0,
            "avg_edge_confidence": sum(edge_confidences) / len(edge_confidences) if edge_confidences else 0.0,
            "min_confidence": min(confidence_scores) if confidence_scores else 0.0,
            "max_confidence": max(confidence_scores) if confidence_scores else 0.0
        }
        
        return stats
    
    def clear_draft_graph(self, document_id: str) -> bool:
        """
        Clear Draft Graph for a document (after commit or cancellation).
        
        Args:
            document_id: Document identifier
        
        Returns:
            True if cleared, False if not found
        """
        if document_id in self.draft_graphs:
            del self.draft_graphs[document_id]
            logger.info(f"Cleared Draft Graph for document: {document_id}")
            return True
        else:
            logger.warning(f"Draft Graph not found for document: {document_id}")
            return False
    
    def export_draft_graph(self, document_id: str) -> Dict[str, Any]:
        """
        Export Draft Graph to dictionary format (for commit to Matter Graph).
        
        Args:
            document_id: Document identifier
        
        Returns:
            Dictionary representation of Draft Graph
        """
        draft_graph = self.get_draft_graph(document_id)
        if not draft_graph:
            return {}
        
        return {
            "document_id": draft_graph.document_id,
            "matter_id": draft_graph.matter_id,
            "created_at": draft_graph.created_at,
            "nodes": {node_id: asdict(node) for node_id, node in draft_graph.nodes.items()},
            "edges": [asdict(edge) for edge in draft_graph.edges],
            "metadata": draft_graph.metadata,
            "status": draft_graph.status,
            "reviewed_by": draft_graph.reviewed_by,
            "reviewed_at": draft_graph.reviewed_at,
            "review_notes": draft_graph.review_notes
        }
    
    def _persist_draft_graph(self, draft_graph: DraftGraph) -> bool:
        """
        Persist Draft Graph to Neo4j.
        
        Args:
            draft_graph: DraftGraph to persist
        
        Returns:
            True if persisted successfully
        """
        try:
            # Create or update DraftGraph node
            query = """
            MERGE (dg:DraftGraph {document_id: $document_id})
            SET dg.matter_id = $matter_id,
                dg.created_at = $created_at,
                dg.status = $status,
                dg.reviewed_by = $reviewed_by,
                dg.reviewed_at = $reviewed_at,
                dg.review_notes = $review_notes,
                dg.nodes = $nodes,
                dg.edges = $edges,
                dg.metadata = $metadata,
                dg.updated_at = $updated_at
            RETURN dg.document_id
            """
            
            nodes_json = {node_id: asdict(node) for node_id, node in draft_graph.nodes.items()}
            edges_json = [asdict(edge) for edge in draft_graph.edges]
            
            self.neo4j.query(query, {
                "document_id": draft_graph.document_id,
                "matter_id": draft_graph.matter_id,
                "created_at": draft_graph.created_at,
                "status": draft_graph.status,
                "reviewed_by": draft_graph.reviewed_by,
                "reviewed_at": draft_graph.reviewed_at,
                "review_notes": draft_graph.review_notes,
                "nodes": json.dumps(nodes_json),
                "edges": json.dumps(edges_json),
                "metadata": json.dumps(draft_graph.metadata),
                "updated_at": datetime.now().isoformat()
            })
            
            logger.debug(f"Persisted Draft Graph to Neo4j: {draft_graph.document_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error persisting Draft Graph to Neo4j: {e}", exc_info=True)
            return False
    
    def _load_draft_graph_from_neo4j(self, document_id: str) -> Optional[DraftGraph]:
        """
        Load Draft Graph from Neo4j.
        
        Args:
            document_id: Document identifier
        
        Returns:
            DraftGraph if found, None otherwise
        """
        try:
            query = """
            MATCH (dg:DraftGraph {document_id: $document_id})
            RETURN dg.document_id as document_id,
                   dg.matter_id as matter_id,
                   dg.created_at as created_at,
                   dg.status as status,
                   dg.reviewed_by as reviewed_by,
                   dg.reviewed_at as reviewed_at,
                   dg.review_notes as review_notes,
                   dg.nodes as nodes,
                   dg.edges as edges,
                   dg.metadata as metadata
            LIMIT 1
            """
            
            results = self.neo4j.query(query, {"document_id": document_id})
            
            if not results:
                return None
            
            result = results[0]
            
            # Deserialize nodes and edges
            nodes_dict = json.loads(result.get("nodes", "{}"))
            edges_list = json.loads(result.get("edges", "[]"))
            metadata_dict = json.loads(result.get("metadata", "{}"))
            
            # Reconstruct DraftNode and DraftEdge objects
            nodes = {}
            for node_id, node_data in nodes_dict.items():
                nodes[node_id] = DraftNode(**node_data)
            
            edges = [DraftEdge(**edge_data) for edge_data in edges_list]
            
            draft_graph = DraftGraph(
                document_id=result["document_id"],
                matter_id=result.get("matter_id"),
                created_at=result.get("created_at", datetime.now().isoformat()),
                nodes=nodes,
                edges=edges,
                metadata=metadata_dict,
                status=result.get("status", "draft"),
                reviewed_by=result.get("reviewed_by"),
                reviewed_at=result.get("reviewed_at"),
                review_notes=result.get("review_notes")
            )
            
            # Cache in memory
            self.draft_graphs[document_id] = draft_graph
            
            logger.debug(f"Loaded Draft Graph from Neo4j: {document_id}")
            return draft_graph
            
        except Exception as e:
            logger.error(f"Error loading Draft Graph from Neo4j: {e}", exc_info=True)
            return None
    
    def submit_for_review(
        self,
        document_id: str,
        reviewer_id: Optional[str] = None
    ) -> bool:
        """
        Submit Draft Graph for user review.
        
        Args:
            document_id: Document identifier
            reviewer_id: Optional reviewer identifier
        
        Returns:
            True if submitted successfully
        """
        draft_graph = self.get_draft_graph(document_id)
        if not draft_graph:
            logger.warning(f"Draft Graph not found: {document_id}")
            return False
        
        draft_graph.status = "pending_review"
        if reviewer_id:
            draft_graph.reviewed_by = reviewer_id
            draft_graph.reviewed_at = datetime.now().isoformat()
        
        self._persist_draft_graph(draft_graph)
        logger.info(f"Submitted Draft Graph for review: {document_id}")
        return True
    
    def approve_draft_graph(
        self,
        document_id: str,
        reviewer_id: str,
        review_notes: Optional[str] = None
    ) -> bool:
        """
        Approve Draft Graph for commit to Matter Graph.
        
        Args:
            document_id: Document identifier
            reviewer_id: Reviewer identifier
            review_notes: Optional review notes
        
        Returns:
            True if approved successfully
        """
        draft_graph = self.get_draft_graph(document_id)
        if not draft_graph:
            logger.warning(f"Draft Graph not found: {document_id}")
            return False
        
        draft_graph.status = "approved"
        draft_graph.reviewed_by = reviewer_id
        draft_graph.reviewed_at = datetime.now().isoformat()
        draft_graph.review_notes = review_notes
        
        self._persist_draft_graph(draft_graph)
        logger.info(f"Approved Draft Graph: {document_id}")
        return True
    
    def reject_draft_graph(
        self,
        document_id: str,
        reviewer_id: str,
        review_notes: str
    ) -> bool:
        """
        Reject Draft Graph (requires review notes).
        
        Args:
            document_id: Document identifier
            reviewer_id: Reviewer identifier
            review_notes: Required review notes explaining rejection
        
        Returns:
            True if rejected successfully
        """
        draft_graph = self.get_draft_graph(document_id)
        if not draft_graph:
            logger.warning(f"Draft Graph not found: {document_id}")
            return False
        
        draft_graph.status = "rejected"
        draft_graph.reviewed_by = reviewer_id
        draft_graph.reviewed_at = datetime.now().isoformat()
        draft_graph.review_notes = review_notes
        
        self._persist_draft_graph(draft_graph)
        logger.info(f"Rejected Draft Graph: {document_id}")
        return True
    
    def mark_as_committed(
        self,
        document_id: str
    ) -> bool:
        """
        Mark Draft Graph as committed to Matter Graph.
        
        Args:
            document_id: Document identifier
        
        Returns:
            True if marked successfully
        """
        draft_graph = self.get_draft_graph(document_id)
        if not draft_graph:
            logger.warning(f"Draft Graph not found: {document_id}")
            return False
        
        draft_graph.status = "committed"
        self._persist_draft_graph(draft_graph)
        logger.info(f"Marked Draft Graph as committed: {document_id}")
        return True
    
    def get_pending_reviews(self, tenant_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Get all Draft Graphs pending review.
        
        Args:
            tenant_id: Optional tenant identifier filter
        
        Returns:
            List of Draft Graph summaries
        """
        try:
            if tenant_id:
                query = """
                MATCH (dg:DraftGraph)
                WHERE dg.status = 'pending_review' AND dg.tenant_id = $tenant_id
                RETURN dg.document_id as document_id,
                       dg.matter_id as matter_id,
                       dg.created_at as created_at,
                       dg.status as status
                ORDER BY dg.created_at DESC
                """
                params = {"tenant_id": tenant_id}
            else:
                query = """
                MATCH (dg:DraftGraph)
                WHERE dg.status = 'pending_review'
                RETURN dg.document_id as document_id,
                       dg.matter_id as matter_id,
                       dg.created_at as created_at,
                       dg.status as status
                ORDER BY dg.created_at DESC
                """
                params = {}
            
            results = self.neo4j.query(query, params)
            return [dict(r) for r in results]
            
        except Exception as e:
            logger.error(f"Error getting pending reviews: {e}", exc_info=True)
            return []

