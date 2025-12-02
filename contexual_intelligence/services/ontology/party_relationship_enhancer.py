"""
Party Relationship Enhancer

Specialized service for creating proper relationships between Party nodes (Seller/Buyer)
and other key entities in SPAs (Economic Terms, Obligations, Warranties, etc.)
"""

from typing import List, Dict, Any, Optional
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
import logging

logger = logging.getLogger(__name__)


class PartyRelationshipEnhancer:
    """
    Enhances graph with proper Party relationships for SPAs.
    
    Creates critical relationships like:
    - Seller OBLIGATED_TO transfer shares/assets
    - Buyer OBLIGATED_TO pay purchase price
    - Parties PARTY_TO agreement
    - Obligations BACKED_BY guarantors
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        self.neo4j = neo4j_client or Neo4jClient()
    
    def enhance_party_relationships(self, document_id: str) -> Dict[str, Any]:
        """
        Enhance all party relationships for a document.
        
        Args:
            document_id: Document identifier
        
        Returns:
            Summary of relationships created
        """
        logger.info(f"Enhancing party relationships for document: {document_id}")
        
        summary = {
            "party_to_obligation": 0,
            "party_to_economic": 0,
            "party_to_warranty": 0,
            "party_to_covenant": 0,
            "party_to_document": 0,
            "guarantee_relationships": 0,
            "total_created": 0
        }
        
        # Get all party nodes for this document
        parties = self._get_parties(document_id)
        
        if not parties:
            logger.warning(f"No Party nodes found for document {document_id}")
            return summary
        
        logger.info(f"Found {len(parties)} Party nodes: {[p['name'] for p in parties]}")
        
        # Create relationships for each party type
        for party in parties:
            party_name = party.get("name", "").lower()
            party_type = party.get("party_type", "party")
            party_id = party.get("id") or party.get("party_id")
            
            if not party_id:
                continue
            
            # Seller-specific relationships
            if "seller" in party_name or party_type == "seller":
                seller_rels = self._create_seller_relationships(
                    party_id=party_id,
                    party_name=party.get("name"),
                    document_id=document_id
                )
                summary["party_to_obligation"] += seller_rels.get("obligations", 0)
                summary["party_to_warranty"] += seller_rels.get("warranties", 0)
                summary["party_to_covenant"] += seller_rels.get("covenants", 0)
                summary["guarantee_relationships"] += seller_rels.get("guarantees", 0)
            
            # Buyer-specific relationships
            elif "buyer" in party_name or party_type == "buyer":
                buyer_rels = self._create_buyer_relationships(
                    party_id=party_id,
                    party_name=party.get("name"),
                    document_id=document_id
                )
                summary["party_to_obligation"] += buyer_rels.get("obligations", 0)
                summary["party_to_economic"] += buyer_rels.get("economic_terms", 0)
                summary["party_to_warranty"] += buyer_rels.get("warranties", 0)
                summary["party_to_covenant"] += buyer_rels.get("covenants", 0)
                summary["guarantee_relationships"] += buyer_rels.get("guarantees", 0)
            
            # Generic party-to-document relationship
            doc_rel_created = self._create_party_to_document(party_id, document_id)
            if doc_rel_created:
                summary["party_to_document"] += 1
        
        summary["total_created"] = sum([
            summary["party_to_obligation"],
            summary["party_to_economic"],
            summary["party_to_warranty"],
            summary["party_to_covenant"],
            summary["party_to_document"],
            summary["guarantee_relationships"]
        ])
        
        logger.info(f"Party relationship enhancement complete: {summary['total_created']} relationships created")
        return summary
    
    def _get_parties(self, document_id: str) -> List[Dict[str, Any]]:
        """Get all Party nodes for a document"""
        query = """
        MATCH (p:Party)
        WHERE p.document_id = $document_id
        RETURN p.id as id, p.party_id as party_id, p.name as name, 
               p.party_type as party_type, labels(p) as labels
        """
        results = self.neo4j.query(query, {"document_id": document_id})
        return [dict(r) for r in results]
    
    def _create_seller_relationships(
        self,
        party_id: str,
        party_name: str,
        document_id: str
    ) -> Dict[str, int]:
        """Create Seller-specific relationships"""
        summary = {
            "obligations": 0,
            "warranties": 0,
            "covenants": 0,
            "guarantees": 0
        }
        
        # 1. Seller OBLIGATED_TO transfer obligations
        transfer_query = """
        MATCH (seller:Party {id: $party_id})
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
          AND (toLower(obl.name) CONTAINS 'transfer' 
               OR toLower(obl.description) CONTAINS 'transfer'
               OR obl.party_obligor = $party_name)
        AND NOT EXISTS((seller)-[:OBLIGATED_TO]->(obl))
        CREATE (seller)-[r:OBLIGATED_TO {
            created_by: 'party_relationship_enhancer',
            confidence: 0.9,
            inferred: true,
            relationship_type: 'transfer_obligation'
        }]->(obl)
        RETURN COUNT(r) as count
        """
        result = self.neo4j.query(transfer_query, {
            "party_id": party_id,
            "document_id": document_id,
            "party_name": party_name
        })
        summary["obligations"] += result[0]["count"] if result else 0
        
        # 2. Seller provides warranties
        warranty_query = """
        MATCH (seller:Party {id: $party_id})
        MATCH (w:Warranty)
        WHERE w.document_id = $document_id
        AND NOT EXISTS((seller)-[:PROVIDES]->(w))
        CREATE (seller)-[r:PROVIDES {
            created_by: 'party_relationship_enhancer',
            confidence: 0.9,
            inferred: true
        }]->(w)
        RETURN COUNT(r) as count
        """
        result = self.neo4j.query(warranty_query, {
            "party_id": party_id,
            "document_id": document_id
        })
        summary["warranties"] += result[0]["count"] if result else 0
        
        # 3. Seller bound by covenants
        covenant_query = """
        MATCH (seller:Party {id: $party_id})
        MATCH (c:Covenant)
        WHERE c.document_id = $document_id
          AND (toLower(c.description) CONTAINS 'seller' OR c.party_obligor = $party_name)
        AND NOT EXISTS((seller)-[:BOUND_BY]->(c))
        CREATE (seller)-[r:BOUND_BY {
            created_by: 'party_relationship_enhancer',
            confidence: 0.85,
            inferred: true
        }]->(c)
        RETURN COUNT(r) as count
        """
        result = self.neo4j.query(covenant_query, {
            "party_id": party_id,
            "document_id": document_id,
            "party_name": party_name
        })
        summary["covenants"] += result[0]["count"] if result else 0
        
        # 4. Seller obligations BACKED_BY guarantor
        guarantor_query = """
        MATCH (seller:Party {id: $party_id})
        MATCH (guarantor:Party)
        WHERE guarantor.document_id = $document_id
          AND (toLower(guarantor.name) CONTAINS 'seller' AND toLower(guarantor.name) CONTAINS 'guarantor')
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
        AND EXISTS((seller)-[:OBLIGATED_TO]->(obl))
        AND NOT EXISTS((obl)-[:BACKED_BY]->(guarantor))
        CREATE (obl)-[r:BACKED_BY {
            created_by: 'party_relationship_enhancer',
            confidence: 0.9,
            inferred: true
        }]->(guarantor)
        RETURN COUNT(r) as count
        """
        result = self.neo4j.query(guarantor_query, {
            "party_id": party_id,
            "document_id": document_id
        })
        summary["guarantees"] += result[0]["count"] if result else 0
        
        return summary
    
    def _create_buyer_relationships(
        self,
        party_id: str,
        party_name: str,
        document_id: str
    ) -> Dict[str, int]:
        """Create Buyer-specific relationships"""
        summary = {
            "obligations": 0,
            "economic_terms": 0,
            "warranties": 0,
            "covenants": 0,
            "guarantees": 0
        }
        
        # 1. Buyer OBLIGATED_TO pay purchase price
        payment_query = """
        MATCH (buyer:Party {id: $party_id})
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
          AND (toLower(obl.name) CONTAINS 'payment' 
               OR toLower(obl.description) CONTAINS 'pay'
               OR obl.party_obligor = $party_name)
        AND NOT EXISTS((buyer)-[:OBLIGATED_TO]->(obl))
        CREATE (buyer)-[r:OBLIGATED_TO {
            created_by: 'party_relationship_enhancer',
            confidence: 0.9,
            inferred: true,
            relationship_type: 'payment_obligation'
        }]->(obl)
        RETURN COUNT(r) as count
        """
        result = self.neo4j.query(payment_query, {
            "party_id": party_id,
            "document_id": document_id,
            "party_name": party_name
        })
        summary["obligations"] += result[0]["count"] if result else 0
        
        # 2. Buyer obligated to pay Purchase Price (Economic Term)
        purchase_price_query = """
        MATCH (buyer:Party {id: $party_id})
        MATCH (pp:EconomicTerm)
        WHERE pp.document_id = $document_id
          AND (toLower(pp.name) CONTAINS 'purchase price' OR toLower(pp.name) CONTAINS 'price')
        AND NOT EXISTS((buyer)-[:OBLIGATED_TO_PAY]->(pp))
        CREATE (buyer)-[r:OBLIGATED_TO_PAY {
            created_by: 'party_relationship_enhancer',
            confidence: 0.95,
            inferred: true
        }]->(pp)
        RETURN COUNT(r) as count
        """
        result = self.neo4j.query(purchase_price_query, {
            "party_id": party_id,
            "document_id": document_id
        })
        summary["economic_terms"] += result[0]["count"] if result else 0
        
        # 3. Buyer receives warranties
        warranty_query = """
        MATCH (buyer:Party {id: $party_id})
        MATCH (w:Warranty)
        WHERE w.document_id = $document_id
        AND NOT EXISTS((buyer)-[:RECEIVES]->(w))
        CREATE (buyer)-[r:RECEIVES {
            created_by: 'party_relationship_enhancer',
            confidence: 0.9,
            inferred: true
        }]->(w)
        RETURN COUNT(r) as count
        """
        result = self.neo4j.query(warranty_query, {
            "party_id": party_id,
            "document_id": document_id
        })
        summary["warranties"] += result[0]["count"] if result else 0
        
        # 4. Buyer bound by covenants
        covenant_query = """
        MATCH (buyer:Party {id: $party_id})
        MATCH (c:Covenant)
        WHERE c.document_id = $document_id
          AND (toLower(c.description) CONTAINS 'buyer' OR c.party_obligor = $party_name)
        AND NOT EXISTS((buyer)-[:BOUND_BY]->(c))
        CREATE (buyer)-[r:BOUND_BY {
            created_by: 'party_relationship_enhancer',
            confidence: 0.85,
            inferred: true
        }]->(c)
        RETURN COUNT(r) as count
        """
        result = self.neo4j.query(covenant_query, {
            "party_id": party_id,
            "document_id": document_id,
            "party_name": party_name
        })
        summary["covenants"] += result[0]["count"] if result else 0
        
        # 5. Buyer obligations BACKED_BY guarantor
        guarantor_query = """
        MATCH (buyer:Party {id: $party_id})
        MATCH (guarantor:Party)
        WHERE guarantor.document_id = $document_id
          AND (toLower(guarantor.name) CONTAINS 'buyer' AND toLower(guarantor.name) CONTAINS 'guarantor')
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
        AND EXISTS((buyer)-[:OBLIGATED_TO]->(obl))
        AND NOT EXISTS((obl)-[:BACKED_BY]->(guarantor))
        CREATE (obl)-[r:BACKED_BY {
            created_by: 'party_relationship_enhancer',
            confidence: 0.9,
            inferred: true
        }]->(guarantor)
        RETURN COUNT(r) as count
        """
        result = self.neo4j.query(guarantor_query, {
            "party_id": party_id,
            "document_id": document_id
        })
        summary["guarantees"] += result[0]["count"] if result else 0
        
        return summary
    
    def _create_party_to_document(self, party_id: str, document_id: str) -> bool:
        """Create PARTY_TO relationship between Party and Document"""
        query = """
        MATCH (party:Party {id: $party_id})
        MATCH (doc:Document {document_id: $document_id})
        MERGE (party)-[r:PARTY_TO {
            created_by: 'party_relationship_enhancer',
            inferred: true
        }]->(doc)
        RETURN COUNT(r) as count
        """
        result = self.neo4j.query(query, {
            "party_id": party_id,
            "document_id": document_id
        })
        return result[0]["count"] > 0 if result else False

