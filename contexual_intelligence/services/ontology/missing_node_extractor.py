"""
Missing Node Extractor Service

Extracts missing node types from the Core Ontology:
- PartyRole
- Right
- ApprovalConsent
- Threshold
- Risk
- And creates missing edge types
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
import uuid
import re

logger = logging.getLogger(__name__)


class MissingNodeExtractor:
    """
    Service for extracting missing node types from documents.
    
    Extracts:
    - PartyRole nodes (Buyer, Seller, etc.)
    - Right nodes (who may do what)
    - ApprovalConsent nodes (regulatory, third-party, board/shareholder)
    - Threshold nodes (generic threshold concept)
    - Risk nodes (litigation, IP, data, regulatory, tax, termination)
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        """
        Initialize Missing Node Extractor.
        
        Args:
            neo4j_client: Neo4j client instance
        """
        self.neo4j = neo4j_client or Neo4jClient()
        logger.info("Missing Node Extractor initialized")
    
    def extract_party_roles(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Extract PartyRole nodes from document.
        
        Creates PartyRole nodes for Buyer, Seller, Disclosing Party, etc.
        and links them to Party nodes via HAS_ROLE edges.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with extraction summary
        """
        logger.info(f"Extracting PartyRole nodes from document: {document_id}")
        
        summary = {
            "party_roles_created": 0,
            "has_role_edges_created": 0
        }
        
        try:
            # Get parties from document
            query = """
            MATCH (d:Document {id: $document_id})
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
            WHERE da.name IN ['buyer_name', 'seller_name', 'disclosing_party', 'service_provider']
            RETURN DISTINCT da.name as role_type, da.value as party_name
            """
            
            party_data = self.neo4j.query(query, {"document_id": document_id})
            
            # Also check for Party nodes
            party_query = """
            MATCH (p:Party)
            WHERE p.document_id = $document_id OR p.matter_id = $matter_id
            RETURN p.id as party_id, p.name as party_name, p.party_type as party_type
            """
            parties = self.neo4j.query(party_query, {"document_id": document_id, "matter_id": matter_id})
            
            # Map role types
            role_type_map = {
                "buyer_name": "buyer",
                "seller_name": "seller",
                "disclosing_party": "disclosing_party",
                "service_provider": "service_provider"
            }
            
            for party_info in party_data:
                role_type = role_type_map.get(party_info.get("role_type", "").lower(), "party")
                party_name = party_info.get("party_name", "")
                
                if not party_name:
                    continue
                
                # Find matching Party node
                party_id = None
                for party in parties:
                    if party.get("party_name", "").lower() == party_name.lower():
                        party_id = party.get("party_id")
                        break
                
                # Create PartyRole node
                role_id = f"role_{role_type}_{document_id}"
                role_name = role_type.replace("_", " ").title()
                
                role_props = {
                    "id": role_id,
                    "role_id": role_id,
                    "role_name": role_name,
                    "role_type": role_type,
                    "party_id": party_id,
                    "matter_id": matter_id,
                    "document_id": document_id,
                    "tenant_id": "default",
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat()
                }
                
                # Check if exists
                existing = self.neo4j.query(
                    "MATCH (pr:PartyRole {role_id: $role_id}) RETURN pr.role_id LIMIT 1",
                    {"role_id": role_id}
                )
                
                if not existing:
                    self.neo4j.create_node(NodeType.PARTY_ROLE, role_props)
                    summary["party_roles_created"] += 1
                    
                    # Create HAS_ROLE edge from Document/Matter to PartyRole
                    if matter_id:
                        self.neo4j.create_relationship(
                            source_id=matter_id,
                            target_id=role_id,
                            edge_type=EdgeType.HAS_ROLE,
                            source_label=NodeType.MATTER,
                            target_label=NodeType.PARTY_ROLE,
                            properties={}
                        )
                    else:
                        self.neo4j.create_relationship(
                            source_id=document_id,
                            target_id=role_id,
                            edge_type=EdgeType.HAS_ROLE,
                            source_label=NodeType.DOCUMENT,
                            target_label=NodeType.PARTY_ROLE,
                            properties={}
                        )
                    summary["has_role_edges_created"] += 1
                    
                    # Link PartyRole to Party if party_id exists
                    if party_id:
                        self.neo4j.create_relationship(
                            source_id=role_id,
                            target_id=party_id,
                            edge_type=EdgeType.RELATES_TO,
                            source_label=NodeType.PARTY_ROLE,
                            target_label=NodeType.PARTY,
                            properties={"relationship_type": "has_party"}
                        )
            
            logger.info(f"Created {summary['party_roles_created']} PartyRole nodes")
            return summary
            
        except Exception as e:
            logger.error(f"Error extracting PartyRole nodes: {e}", exc_info=True)
            return summary
    
    def extract_rights(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Extract Right nodes from document.
        
        Rights are permissive (who MAY do something), as opposed to Obligations.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with extraction summary
        """
        logger.info(f"Extracting Right nodes from document: {document_id}")
        
        summary = {"rights_created": 0}
        
        try:
            # Search for rights in clauses (keywords: may, entitled, right to, option)
            query = """
            MATCH (d:Document {id: $document_id})
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            WHERE c.content CONTAINS 'may' OR c.content CONTAINS 'entitled' 
               OR c.content CONTAINS 'right to' OR c.content CONTAINS 'option'
            RETURN c.id as clause_id, c.title as title, c.content as content
            LIMIT 20
            """
            
            clauses = self.neo4j.query(query, {"document_id": document_id})
            
            for clause in clauses:
                content = clause.get("content", "")
                title = clause.get("title", "")
                
                # Extract right descriptions using pattern matching
                right_patterns = [
                    r'(?:may|entitled to|right to|option to)\s+([^\.]+)',
                    r'([A-Z][^\.]*?\s+(?:may|entitled|right|option)[^\.]+)'
                ]
                
                for pattern in right_patterns:
                    matches = re.finditer(pattern, content, re.IGNORECASE)
                    for match in matches:
                        right_description = match.group(1).strip()[:500]
                        
                        if len(right_description) < 10:
                            continue
                        
                        # Determine right type
                        right_type = "general"
                        if "terminat" in right_description.lower():
                            right_type = "termination"
                        elif "waiv" in right_description.lower():
                            right_type = "waiver"
                        elif "consent" in right_description.lower() or "approv" in right_description.lower():
                            right_type = "consent"
                        elif "option" in right_description.lower():
                            right_type = "option"
                        
                        right_id = f"right_{uuid.uuid4().hex[:12]}"
                        right_props = {
                            "id": right_id,
                            "right_id": right_id,
                            "description": right_description,
                            "right_type": right_type,
                            "document_id": document_id,
                            "matter_id": matter_id,
                            "tenant_id": "default",
                            "created_at": datetime.now().isoformat(),
                            "updated_at": datetime.now().isoformat()
                        }
                        
                        # Check if exists
                        existing = self.neo4j.query(
                            "MATCH (r:Right {right_id: $right_id}) RETURN r.right_id LIMIT 1",
                            {"right_id": right_id}
                        )
                        
                        if not existing:
                            self.neo4j.create_node(NodeType.RIGHT, right_props)
                            summary["rights_created"] += 1
                            
                            # Link to clause
                            self.neo4j.create_relationship(
                                source_id=clause["clause_id"],
                                target_id=right_id,
                                edge_type=EdgeType.RELATES_TO,
                                source_label=NodeType.CLAUSE,
                                target_label=NodeType.RIGHT,
                                properties={"relationship_type": "contains"}
                            )
            
            logger.info(f"Created {summary['rights_created']} Right nodes")
            return summary
            
        except Exception as e:
            logger.error(f"Error extracting Right nodes: {e}", exc_info=True)
            return summary
    
    def extract_approval_consents(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Extract ApprovalConsent nodes from document.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with extraction summary
        """
        logger.info(f"Extracting ApprovalConsent nodes from document: {document_id}")
        
        summary = {"approvals_created": 0}
        
        try:
            # Search for approvals/consents in clauses
            query = """
            MATCH (d:Document {id: $document_id})
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            WHERE c.content CONTAINS 'approval' OR c.content CONTAINS 'consent'
               OR c.content CONTAINS 'authorization' OR c.content CONTAINS 'permit'
            RETURN c.id as clause_id, c.title as title, c.content as content
            LIMIT 20
            """
            
            clauses = self.neo4j.query(query, {"document_id": document_id})
            
            for clause in clauses:
                content = clause.get("content", "")
                title = clause.get("title", "")
                
                # Determine approval type
                approval_type = "general"
                if "regulatory" in content.lower() or "government" in content.lower():
                    approval_type = "regulatory"
                elif "board" in content.lower():
                    approval_type = "board"
                elif "shareholder" in content.lower():
                    approval_type = "shareholder"
                elif "third" in content.lower() and "party" in content.lower():
                    approval_type = "third_party"
                
                approval_id = f"approval_{uuid.uuid4().hex[:12]}"
                approval_props = {
                    "id": approval_id,
                    "approval_id": approval_id,
                    "description": content[:500],
                    "approval_type": approval_type,
                    "required_for": "Closing",  # Default
                    "document_id": document_id,
                    "matter_id": matter_id,
                    "tenant_id": "default",
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat()
                }
                
                # Check if exists
                existing = self.neo4j.query(
                    "MATCH (ac:ApprovalConsent {approval_id: $approval_id}) RETURN ac.approval_id LIMIT 1",
                    {"approval_id": approval_id}
                )
                
                if not existing:
                    self.neo4j.create_node(NodeType.APPROVAL_CONSENT, approval_props)
                    summary["approvals_created"] += 1
                    
                    # Link to clause
                    self.neo4j.create_relationship(
                        source_id=clause["clause_id"],
                        target_id=approval_id,
                        edge_type=EdgeType.RELATES_TO,
                        source_label=NodeType.CLAUSE,
                        target_label=NodeType.APPROVAL_CONSENT,
                        properties={"relationship_type": "contains"}
                    )
            
            logger.info(f"Created {summary['approvals_created']} ApprovalConsent nodes")
            return summary
            
        except Exception as e:
            logger.error(f"Error extracting ApprovalConsent nodes: {e}", exc_info=True)
            return summary
    
    def extract_thresholds(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Extract Threshold nodes from document.
        
        Thresholds are generic (cap, basket, materiality, time limits).
        CAP and BASKET nodes are specific instances of THRESHOLD.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with extraction summary
        """
        logger.info(f"Extracting Threshold nodes from document: {document_id}")
        
        summary = {"thresholds_created": 0}
        
        try:
            # Get existing CAP and BASKET nodes and create THRESHOLD instances
            query = """
            MATCH (d:Document {id: $document_id})
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            OPTIONAL MATCH (c)-[:RELATES_TO]->(cap:Cap)
            OPTIONAL MATCH (c)-[:RELATES_TO]->(basket:Basket)
            RETURN c.id as clause_id, cap.id as cap_id, basket.id as basket_id,
                   cap.threshold_type as cap_type, basket.threshold_type as basket_type
            """
            
            results = self.neo4j.query(query, {"document_id": document_id})
            
            for result in results:
                # Create THRESHOLD for CAP
                if result.get("cap_id"):
                    threshold_id = f"threshold_{result['cap_id']}"
                    threshold_props = {
                        "id": threshold_id,
                        "threshold_id": threshold_id,
                        "threshold_type": "cap",
                        "value": None,  # Will be linked from CAP
                        "document_id": document_id,
                        "matter_id": matter_id,
                        "tenant_id": "default",
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat()
                    }
                    
                    existing = self.neo4j.query(
                        "MATCH (t:Threshold {threshold_id: $threshold_id}) RETURN t.threshold_id LIMIT 1",
                        {"threshold_id": threshold_id}
                    )
                    
                    if not existing:
                        self.neo4j.create_node(NodeType.THRESHOLD, threshold_props)
                        summary["thresholds_created"] += 1
                        
                        # Link CAP to THRESHOLD
                        self.neo4j.create_relationship(
                            source_id=result["cap_id"],
                            target_id=threshold_id,
                            edge_type=EdgeType.RELATES_TO,
                            source_label=NodeType.CAP,
                            target_label=NodeType.THRESHOLD,
                            properties={"relationship_type": "instance_of"}
                        )
                
                # Create THRESHOLD for BASKET
                if result.get("basket_id"):
                    threshold_id = f"threshold_{result['basket_id']}"
                    threshold_props = {
                        "id": threshold_id,
                        "threshold_id": threshold_id,
                        "threshold_type": "basket",
                        "value": None,
                        "document_id": document_id,
                        "matter_id": matter_id,
                        "tenant_id": "default",
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat()
                    }
                    
                    existing = self.neo4j.query(
                        "MATCH (t:Threshold {threshold_id: $threshold_id}) RETURN t.threshold_id LIMIT 1",
                        {"threshold_id": threshold_id}
                    )
                    
                    if not existing:
                        self.neo4j.create_node(NodeType.THRESHOLD, threshold_props)
                        summary["thresholds_created"] += 1
                        
                        # Link BASKET to THRESHOLD
                        self.neo4j.create_relationship(
                            source_id=result["basket_id"],
                            target_id=threshold_id,
                            edge_type=EdgeType.RELATES_TO,
                            source_label=NodeType.BASKET,
                            target_label=NodeType.THRESHOLD,
                            properties={"relationship_type": "instance_of"}
                        )
            
            logger.info(f"Created {summary['thresholds_created']} Threshold nodes")
            return summary
            
        except Exception as e:
            logger.error(f"Error extracting Threshold nodes: {e}", exc_info=True)
            return summary
    
    def extract_risks(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Extract Risk nodes from document.
        
        Risks are actual risks identified (litigation, IP, data, regulatory, tax, termination).
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with extraction summary
        """
        logger.info(f"Extracting Risk nodes from document: {document_id}")
        
        summary = {"risks_created": 0}
        
        try:
            # Search for risks in clauses (keywords: risk, litigation, claim, dispute, liability)
            query = """
            MATCH (d:Document {id: $document_id})
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            WHERE c.content CONTAINS 'risk' OR c.content CONTAINS 'litigation'
               OR c.content CONTAINS 'claim' OR c.content CONTAINS 'dispute'
               OR c.content CONTAINS 'liability' OR c.content CONTAINS 'breach'
            RETURN c.id as clause_id, c.title as title, c.content as content
            LIMIT 20
            """
            
            clauses = self.neo4j.query(query, {"document_id": document_id})
            
            risk_types = {
                "litigation": ["litigation", "lawsuit", "claim", "dispute", "legal action"],
                "ip": ["intellectual property", "patent", "trademark", "copyright", "ip"],
                "data": ["data breach", "privacy", "gdpr", "data protection"],
                "regulatory": ["regulatory", "compliance", "violation", "regulatory action"],
                "tax": ["tax", "taxation", "irs", "tax liability"],
                "termination": ["termination", "default", "breach"]
            }
            
            for clause in clauses:
                content = clause.get("content", "").lower()
                
                # Determine risk type
                risk_type = "general"
                for rt, keywords in risk_types.items():
                    if any(keyword in content for keyword in keywords):
                        risk_type = rt
                        break
                
                risk_id = f"risk_{uuid.uuid4().hex[:12]}"
                risk_props = {
                    "id": risk_id,
                    "risk_id": risk_id,
                    "description": clause.get("content", "")[:500],
                    "risk_type": risk_type,
                    "document_id": document_id,
                    "matter_id": matter_id,
                    "tenant_id": "default",
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat()
                }
                
                # Check if exists
                existing = self.neo4j.query(
                    "MATCH (r:Risk {risk_id: $risk_id}) RETURN r.risk_id LIMIT 1",
                    {"risk_id": risk_id}
                )
                
                if not existing:
                    self.neo4j.create_node(NodeType.RISK, risk_props)
                    summary["risks_created"] += 1
                    
                    # Link to clause
                    self.neo4j.create_relationship(
                        source_id=clause["clause_id"],
                        target_id=risk_id,
                        edge_type=EdgeType.RELATES_TO,
                        source_label=NodeType.CLAUSE,
                        target_label=NodeType.RISK,
                        properties={"relationship_type": "identifies"}
                    )
            
            logger.info(f"Created {summary['risks_created']} Risk nodes")
            return summary
            
        except Exception as e:
            logger.error(f"Error extracting Risk nodes: {e}", exc_info=True)
            return summary

