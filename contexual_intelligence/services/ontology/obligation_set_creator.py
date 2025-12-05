"""
Obligation Set Creator

Groups obligations into ObligationSets:
- Seller Obligations
- Buyer Obligations  
- Guarantor Obligations

Links to backing guarantors.
"""

from typing import List, Dict, Any, Optional
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
import logging
import uuid
from datetime import datetime

logger = logging.getLogger(__name__)


class ObligationSetCreator:
    """
    Creates ObligationSet nodes that group related obligations.
    
    Critical for SPAs to show:
    - All Seller obligations backed by Seller's Guarantor
    - All Buyer obligations backed by Buyer's Guarantor
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        self.neo4j = neo4j_client or Neo4jClient()
    
    def create_obligation_sets(self, document_id: str) -> Dict[str, Any]:
        """
        Create ObligationSet nodes for a document.
        
        Args:
            document_id: Document identifier
        
        Returns:
            Summary of ObligationSets created
        """
        logger.info(f"Creating ObligationSets for document: {document_id}")
        
        summary = {
            "seller_obligation_set": False,
            "buyer_obligation_set": False,
            "obligations_grouped": 0,
            "guarantee_links": 0
        }
        
        # 1. Create Seller ObligationSet
        seller_set = self._create_seller_obligation_set(document_id)
        if seller_set:
            summary["seller_obligation_set"] = True
            summary["obligations_grouped"] += seller_set.get("obligations_count", 0)
            summary["guarantee_links"] += 1 if seller_set.get("guarantor_linked") else 0
        
        # 2. Create Buyer ObligationSet
        buyer_set = self._create_buyer_obligation_set(document_id)
        if buyer_set:
            summary["buyer_obligation_set"] = True
            summary["obligations_grouped"] += buyer_set.get("obligations_count", 0)
            summary["guarantee_links"] += 1 if buyer_set.get("guarantor_linked") else 0
        
        logger.info(f"Created obligation sets: Seller={summary['seller_obligation_set']}, Buyer={summary['buyer_obligation_set']}")
        return summary
    
    def _create_seller_obligation_set(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Create Seller ObligationSet"""
        
        # Check if Seller exists
        seller_query = """
        MATCH (seller:Party)
        WHERE seller.document_id = $document_id
          AND (toLower(seller.name) CONTAINS 'seller' OR seller.party_type = 'seller')
        RETURN seller.id as seller_id, seller.name as seller_name
        LIMIT 1
        """
        
        seller_result = self.neo4j.query(seller_query, {"document_id": document_id})
        if not seller_result:
            logger.debug("No Seller party found, skipping Seller ObligationSet")
            return None
        
        seller_id = seller_result[0]["seller_id"]
        seller_name = seller_result[0]["seller_name"]
        
        # Create ObligationSet node
        obligation_set_id = f"oblset_{uuid.uuid4().hex[:12]}"
        
        # Check if already exists (ground truth name: "SellerObligations")
        check_query = """
        MATCH (os:ObligationSet)
        WHERE os.document_id = $document_id
          AND (os.name = 'Seller Obligations' OR os.name = 'SellerObligations')
        RETURN os.id as id, os.ontology_level as ontology_level
        LIMIT 1
        """
        
        check_result = self.neo4j.query(check_query, {"document_id": document_id})
        if check_result:
            # Update existing node to ensure ontology_level is set
            existing_id = check_result[0]["id"]
            existing_ont_level = check_result[0].get("ontology_level")
            if existing_ont_level is None or existing_ont_level is False:
                update_query = """
                MATCH (os:ObligationSet {id: $set_id})
                SET os.ontology_level = true,
                    os.from_ground_truth = true,
                    os.name = 'SellerObligations'
                RETURN os.id as id
                """
                self.neo4j.query(update_query, {"set_id": existing_id})
                logger.debug("Updated existing Seller ObligationSet to set ontology_level = true")
            return {"obligations_count": 0, "guarantor_linked": False}
        
        create_set_query = """
        MERGE (os:ObligationSet {obligation_set_id: $set_id})
        ON CREATE SET
            os.id = $set_id,
            os.name = 'SellerObligations',
            os.description = 'All obligations of the Seller under this Agreement',
            os.party_obligor = $seller_name,
            os.document_id = $document_id,
            os.ontology_level = true,
            os.from_ground_truth = true,
            os.created_at = $timestamp,
            os.updated_at = $timestamp,
            os.tenant_id = 'default'
        ON MATCH SET
            os.updated_at = $timestamp,
            os.ontology_level = true,
            os.from_ground_truth = true,
            os.name = 'SellerObligations'
        RETURN os.id as id
        """
        
        # Link Seller obligations to the set
        link_obligations_query = """
        MATCH (os:ObligationSet)
        WHERE os.id = $set_id OR os.obligation_set_id = $set_id
        MATCH (seller:Party {id: $seller_id})
        MATCH (seller)-[:OBLIGATED_TO]->(obl:Obligation)
        CREATE (os)-[r:INCLUDES {
            created_by: 'obligation_set_creator',
            inferred: true
        }]->(obl)
        RETURN COUNT(r) as count
        """
        
        link_result = self.neo4j.query(link_obligations_query, {
            "set_id": obligation_set_id,
            "seller_id": seller_id
        })
        
        obligations_count = link_result[0]["count"] if link_result else 0
        
        # Link to Seller's Guarantor if exists
        guarantor_linked = False
        guarantor_query = """
        MATCH (os:ObligationSet {id: $set_id})
        MATCH (guarantor:Party)
        WHERE guarantor.document_id = $document_id
          AND toLower(guarantor.name) CONTAINS 'seller'
          AND toLower(guarantor.name) CONTAINS 'guarantor'
        CREATE (os)-[r:BACKED_BY {
            created_by: 'obligation_set_creator',
            confidence: 0.95,
            inferred: true
        }]->(guarantor)
        RETURN COUNT(r) as count
        """
        
        guarantor_result = self.neo4j.query(guarantor_query, {
            "set_id": obligation_set_id,
            "document_id": document_id
        })
        
        if guarantor_result and guarantor_result[0]["count"] > 0:
            guarantor_linked = True
        
        logger.info(f"Created Seller ObligationSet with {obligations_count} obligations, guarantor_linked={guarantor_linked}")
        
        return {
            "set_id": obligation_set_id,
            "obligations_count": obligations_count,
            "guarantor_linked": guarantor_linked
        }
    
    def _create_buyer_obligation_set(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Create Buyer ObligationSet"""
        
        # Check if Buyer exists
        buyer_query = """
        MATCH (buyer:Party)
        WHERE buyer.document_id = $document_id
          AND (toLower(buyer.name) CONTAINS 'buyer' OR buyer.party_type = 'buyer')
        RETURN buyer.id as buyer_id, buyer.name as buyer_name
        LIMIT 1
        """
        
        buyer_result = self.neo4j.query(buyer_query, {"document_id": document_id})
        if not buyer_result:
            logger.debug("No Buyer party found, skipping Buyer ObligationSet")
            return None
        
        buyer_id = buyer_result[0]["buyer_id"]
        buyer_name = buyer_result[0]["buyer_name"]
        
        # Create ObligationSet node
        obligation_set_id = f"oblset_{uuid.uuid4().hex[:12]}"
        
        # Check if already exists (ground truth name: "BuyerObligations")
        check_query = """
        MATCH (os:ObligationSet)
        WHERE os.document_id = $document_id
          AND (os.name = 'Buyer Obligations' OR os.name = 'BuyerObligations')
        RETURN os.id as id, os.ontology_level as ontology_level
        LIMIT 1
        """
        
        check_result = self.neo4j.query(check_query, {"document_id": document_id})
        if check_result:
            # Update existing node to ensure ontology_level is set
            existing_id = check_result[0]["id"]
            existing_ont_level = check_result[0].get("ontology_level")
            if existing_ont_level is None or existing_ont_level is False:
                update_query = """
                MATCH (os:ObligationSet {id: $set_id})
                SET os.ontology_level = true,
                    os.from_ground_truth = true,
                    os.name = 'BuyerObligations'
                RETURN os.id as id
                """
                self.neo4j.query(update_query, {"set_id": existing_id})
                logger.debug("Updated existing Buyer ObligationSet to set ontology_level = true")
            return {"obligations_count": 0, "guarantor_linked": False}
        
        create_set_query = """
        MERGE (os:ObligationSet {obligation_set_id: $set_id})
        ON CREATE SET
            os.id = $set_id,
            os.name = 'BuyerObligations',
            os.description = 'All obligations of the Buyer under this Agreement',
            os.party_obligor = $buyer_name,
            os.document_id = $document_id,
            os.ontology_level = true,
            os.from_ground_truth = true,
            os.created_at = $timestamp,
            os.updated_at = $timestamp,
            os.tenant_id = 'default'
        ON MATCH SET
            os.updated_at = $timestamp,
            os.ontology_level = true,
            os.from_ground_truth = true,
            os.name = 'BuyerObligations'
        RETURN os.id as id
        """
        
        set_result = self.neo4j.query(create_set_query, {
            "set_id": obligation_set_id,
            "buyer_name": buyer_name,
            "document_id": document_id,
            "timestamp": datetime.now().isoformat()
        })
        
        if not set_result:
            logger.warning("Failed to create Buyer ObligationSet")
            return None
        
        # Link Buyer obligations to the set
        link_obligations_query = """
        MATCH (os:ObligationSet)
        WHERE os.id = $set_id OR os.obligation_set_id = $set_id
        MATCH (buyer:Party {id: $buyer_id})
        MATCH (buyer)-[:OBLIGATED_TO]->(obl:Obligation)
        CREATE (os)-[r:INCLUDES {
            created_by: 'obligation_set_creator',
            inferred: true
        }]->(obl)
        RETURN COUNT(r) as count
        """
        
        link_result = self.neo4j.query(link_obligations_query, {
            "set_id": obligation_set_id,
            "buyer_id": buyer_id
        })
        
        obligations_count = link_result[0]["count"] if link_result else 0
        
        # Link to Buyer's Guarantor if exists
        guarantor_linked = False
        guarantor_query = """
        MATCH (os:ObligationSet {id: $set_id})
        MATCH (guarantor:Party)
        WHERE guarantor.document_id = $document_id
          AND toLower(guarantor.name) CONTAINS 'buyer'
          AND toLower(guarantor.name) CONTAINS 'guarantor'
        CREATE (os)-[r:BACKED_BY {
            created_by: 'obligation_set_creator',
            confidence: 0.95,
            inferred: true
        }]->(guarantor)
        RETURN COUNT(r) as count
        """
        
        guarantor_result = self.neo4j.query(guarantor_query, {
            "set_id": obligation_set_id,
            "document_id": document_id
        })
        
        if guarantor_result and guarantor_result[0]["count"] > 0:
            guarantor_linked = True
        
        logger.info(f"Created Buyer ObligationSet with {obligations_count} obligations, guarantor_linked={guarantor_linked}")
        
        return {
            "set_id": obligation_set_id,
            "obligations_count": obligations_count,
            "guarantor_linked": guarantor_linked
        }

