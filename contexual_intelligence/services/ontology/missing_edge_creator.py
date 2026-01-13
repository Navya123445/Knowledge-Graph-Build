"""
Missing Edge Creator Service

Creates missing edge types from the Core Ontology:
- GOVERNS / APPLIES_TO
- SATISFIED_BY
- DISCLOSED_IN
- SUPPORTED_BY
- LIMITED_BY
- And other missing edge types
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType

logger = logging.getLogger(__name__)


class MissingEdgeCreator:
    """
    Service for creating missing edge types from the Core Ontology.
    
    Creates:
    - GOVERNS / APPLIES_TO edges
    - SATISFIED_BY edges
    - DISCLOSED_IN edges
    - SUPPORTED_BY edges
    - LIMITED_BY edges
    - And other missing edge types
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        """
        Initialize Missing Edge Creator.
        
        Args:
            neo4j_client: Neo4j client instance
        """
        self.neo4j = neo4j_client or Neo4jClient()
        logger.info("Missing Edge Creator initialized")
    
    def create_governs_edges(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create GOVERNS / APPLIES_TO edges from Clause/Obligation to Subject/PartyRole.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with creation summary
        """
        logger.info(f"Creating GOVERNS/APPLIES_TO edges for document: {document_id}")
        
        summary = {"governs_edges_created": 0, "applies_to_edges_created": 0}
        
        try:
            # Find clauses that govern PartyRoles
            query = """
            MATCH (d:Document {id: $document_id})
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            MATCH (pr:PartyRole)
            WHERE pr.document_id = $document_id OR pr.matter_id = $matter_id
            RETURN c.id as clause_id, pr.role_id as party_role_id, pr.role_name as role_name
            LIMIT 50
            """
            
            results = self.neo4j.query(query, {"document_id": document_id, "matter_id": matter_id})
            
            for result in results:
                clause_id = result["clause_id"]
                party_role_id = result["party_role_id"]
                
                # Create GOVERNS edge: Clause → PartyRole
                self.neo4j.create_relationship(
                    source_id=clause_id,
                    target_id=party_role_id,
                    edge_type=EdgeType.GOVERNS,
                    source_label=NodeType.CLAUSE,
                    target_label=NodeType.PARTY_ROLE,
                    properties={"created_at": datetime.now().isoformat()}
                )
                summary["governs_edges_created"] += 1
                
                # Create APPLIES_TO edge: Clause → PartyRole (alternative direction)
                self.neo4j.create_relationship(
                    source_id=clause_id,
                    target_id=party_role_id,
                    edge_type=EdgeType.APPLIES_TO,
                    source_label=NodeType.CLAUSE,
                    target_label=NodeType.PARTY_ROLE,
                    properties={"created_at": datetime.now().isoformat()}
                )
                summary["applies_to_edges_created"] += 1
            
            logger.info(f"Created {summary['governs_edges_created']} GOVERNS edges, {summary['applies_to_edges_created']} APPLIES_TO edges")
            return summary
            
        except Exception as e:
            logger.error(f"Error creating GOVERNS/APPLIES_TO edges: {e}", exc_info=True)
            return summary
    
    def create_satisfied_by_edges(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create SATISFIED_BY edges: ConditionPrecedent → Evidence/Approval/Event.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with creation summary
        """
        logger.info(f"Creating SATISFIED_BY edges for document: {document_id}")
        
        summary = {"satisfied_by_edges_created": 0}
        
        try:
            # Find ConditionPrecedent nodes and link to Evidence/Approval/Event
            query = """
            MATCH (d:Document {id: $document_id})
            MATCH (cp:ConditionPrecedent)
            WHERE cp.document_id = $document_id OR cp.matter_id = $matter_id
            OPTIONAL MATCH (e:Evidence)
            WHERE e.document_id = $document_id
            OPTIONAL MATCH (ac:ApprovalConsent)
            WHERE ac.document_id = $document_id
            OPTIONAL MATCH (ev:EventConcept)
            WHERE ev.document_id = $document_id
            RETURN cp.id as cp_id, 
                   COLLECT(DISTINCT e.id) as evidence_ids,
                   COLLECT(DISTINCT ac.approval_id) as approval_ids,
                   COLLECT(DISTINCT ev.id) as event_ids
            """
            
            results = self.neo4j.query(query, {"document_id": document_id, "matter_id": matter_id})
            
            for result in results:
                cp_id = result["cp_id"]
                
                # Link to Evidence
                for evidence_id in result.get("evidence_ids", []):
                    if evidence_id:
                        self.neo4j.create_relationship(
                            source_id=cp_id,
                            target_id=evidence_id,
                            edge_type=EdgeType.SATISFIED_BY,
                            source_label=NodeType.CONDITION_PRECEDENT,
                            target_label=NodeType.EVIDENCE,
                            properties={"created_at": datetime.now().isoformat()}
                        )
                        summary["satisfied_by_edges_created"] += 1
                
                # Link to ApprovalConsent
                for approval_id in result.get("approval_ids", []):
                    if approval_id:
                        self.neo4j.create_relationship(
                            source_id=cp_id,
                            target_id=approval_id,
                            edge_type=EdgeType.SATISFIED_BY,
                            source_label=NodeType.CONDITION_PRECEDENT,
                            target_label=NodeType.APPROVAL_CONSENT,
                            properties={"created_at": datetime.now().isoformat()}
                        )
                        summary["satisfied_by_edges_created"] += 1
                
                # Link to EventConcept
                for event_id in result.get("event_ids", []):
                    if event_id:
                        self.neo4j.create_relationship(
                            source_id=cp_id,
                            target_id=event_id,
                            edge_type=EdgeType.SATISFIED_BY,
                            source_label=NodeType.CONDITION_PRECEDENT,
                            target_label=NodeType.EVENT_CONCEPT,
                            properties={"created_at": datetime.now().isoformat()}
                        )
                        summary["satisfied_by_edges_created"] += 1
            
            logger.info(f"Created {summary['satisfied_by_edges_created']} SATISFIED_BY edges")
            return summary
            
        except Exception as e:
            logger.error(f"Error creating SATISFIED_BY edges: {e}", exc_info=True)
            return summary
    
    def create_disclosed_in_edges(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create DISCLOSED_IN edges: Rep/Risk → Schedule/DisclosureItem.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with creation summary
        """
        logger.info(f"Creating DISCLOSED_IN edges for document: {document_id}")
        
        summary = {"disclosed_in_edges_created": 0}
        
        try:
            # Find Warranty/Risk nodes and link to Schedule/DisclosureItem
            query = """
            MATCH (d:Document {id: $document_id})
            OPTIONAL MATCH (w:Warranty)
            WHERE w.document_id = $document_id
            OPTIONAL MATCH (r:Risk)
            WHERE r.document_id = $document_id
            OPTIONAL MATCH (s:Schedule)
            WHERE s.document_id = $document_id
            OPTIONAL MATCH (di:DisclosureItem)
            WHERE di.document_id = $document_id
            RETURN COLLECT(DISTINCT w.id) as warranty_ids,
                   COLLECT(DISTINCT r.risk_id) as risk_ids,
                   COLLECT(DISTINCT s.schedule_id) as schedule_ids,
                   COLLECT(DISTINCT di.disclosure_item_id) as disclosure_item_ids
            """
            
            results = self.neo4j.query(query, {"document_id": document_id, "matter_id": matter_id})
            
            if results:
                result = results[0]
                
                # Link Warranties to Schedules
                for warranty_id in result.get("warranty_ids", []):
                    for schedule_id in result.get("schedule_ids", []):
                        if warranty_id and schedule_id:
                            self.neo4j.create_relationship(
                                source_id=warranty_id,
                                target_id=schedule_id,
                                edge_type=EdgeType.DISCLOSED_IN,
                                source_label=NodeType.WARRANTY,
                                target_label=NodeType.SCHEDULE,
                                properties={"created_at": datetime.now().isoformat()}
                            )
                            summary["disclosed_in_edges_created"] += 1
                
                # Link Risks to DisclosureItems
                for risk_id in result.get("risk_ids", []):
                    for disclosure_item_id in result.get("disclosure_item_ids", []):
                        if risk_id and disclosure_item_id:
                            self.neo4j.create_relationship(
                                source_id=risk_id,
                                target_id=disclosure_item_id,
                                edge_type=EdgeType.DISCLOSED_IN,
                                source_label=NodeType.RISK,
                                target_label=NodeType.DISCLOSURE_ITEM,
                                properties={"created_at": datetime.now().isoformat()}
                            )
                            summary["disclosed_in_edges_created"] += 1
            
            logger.info(f"Created {summary['disclosed_in_edges_created']} DISCLOSED_IN edges")
            return summary
            
        except Exception as e:
            logger.error(f"Error creating DISCLOSED_IN edges: {e}", exc_info=True)
            return summary
    
    def create_supported_by_edges(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create SUPPORTED_BY edges: Fact/Node → Evidence with confidence + extraction method.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with creation summary
        """
        logger.info(f"Creating SUPPORTED_BY edges for document: {document_id}")
        
        summary = {"supported_by_edges_created": 0}
        
        try:
            # Link DecisionAtoms to Evidence
            query = """
            MATCH (d:Document {id: $document_id})
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
            MATCH (e:Evidence)
            WHERE e.document_id = $document_id AND e.source_clause = c.id
            RETURN da.id as da_id, e.id as evidence_id, da.confidence_score as confidence
            """
            
            results = self.neo4j.query(query, {"document_id": document_id, "matter_id": matter_id})
            
            for result in results:
                da_id = result["da_id"]
                evidence_id = result["evidence_id"]
                confidence = result.get("confidence", 0.8)
                
                self.neo4j.create_relationship(
                    source_id=da_id,
                    target_id=evidence_id,
                    edge_type=EdgeType.RELATES_TO,  # Use RELATES_TO as SUPPORTED_BY may not exist
                    source_label=NodeType.DECISION_ATOM,
                    target_label=NodeType.EVIDENCE,
                    properties={
                        "relationship_type": "supported_by",
                        "confidence": confidence,
                        "extraction_method": "llm",
                        "created_at": datetime.now().isoformat()
                    }
                )
                summary["supported_by_edges_created"] += 1
            
            logger.info(f"Created {summary['supported_by_edges_created']} SUPPORTED_BY edges")
            return summary
            
        except Exception as e:
            logger.error(f"Error creating SUPPORTED_BY edges: {e}", exc_info=True)
            return summary
    
    def create_limited_by_edges(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create LIMITED_BY edges: Indemnity/Obligation → Threshold.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with creation summary
        """
        logger.info(f"Creating LIMITED_BY edges for document: {document_id}")
        
        summary = {"limited_by_edges_created": 0}
        
        try:
            # Link Indemnity to Threshold (via CAP/BASKET)
            query = """
            MATCH (d:Document {id: $document_id})
            MATCH (i:Indemnity)
            WHERE i.document_id = $document_id
            OPTIONAL MATCH (t:Threshold)
            WHERE t.document_id = $document_id
            RETURN i.id as indemnity_id, COLLECT(DISTINCT t.threshold_id) as threshold_ids
            """
            
            results = self.neo4j.query(query, {"document_id": document_id, "matter_id": matter_id})
            
            for result in results:
                indemnity_id = result["indemnity_id"]
                
                for threshold_id in result.get("threshold_ids", []):
                    if threshold_id:
                        self.neo4j.create_relationship(
                            source_id=indemnity_id,
                            target_id=threshold_id,
                            edge_type=EdgeType.LIMITED_BY,
                            source_label=NodeType.INDEMNITY,
                            target_label=NodeType.THRESHOLD,
                            properties={"created_at": datetime.now().isoformat()}
                        )
                        summary["limited_by_edges_created"] += 1
            
            logger.info(f"Created {summary['limited_by_edges_created']} LIMITED_BY edges")
            return summary
            
        except Exception as e:
            logger.error(f"Error creating LIMITED_BY edges: {e}", exc_info=True)
            return summary
    
    def create_all_missing_edges(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create all missing edge types for a document.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with complete summary
        """
        logger.info(f"Creating all missing edge types for document: {document_id}")
        
        summary = {}
        
        # Create all edge types
        summary.update(self.create_governs_edges(document_id, matter_id))
        summary.update(self.create_satisfied_by_edges(document_id, matter_id))
        summary.update(self.create_disclosed_in_edges(document_id, matter_id))
        summary.update(self.create_supported_by_edges(document_id, matter_id))
        summary.update(self.create_limited_by_edges(document_id, matter_id))
        
        logger.info(f"Missing edge creation complete: {summary}")
        return summary

