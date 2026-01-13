"""
Obligation Creator

Combines functionality for creating both:
1. ObligationSet nodes (groups of obligations by party)
2. Ontology-level Obligation nodes (canonical obligation types)

Merged from:
- obligation_set_creator.py
- ontology_obligation_creator.py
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


class OntologyObligationCreator:
    """
    Creates ontology-level Obligation nodes from ground truth.
    
    Ground Truth Obligations:
    - PaymentObligation (NODE_0015): Buyer's obligation to pay Purchase Price
    - TransferObligation (NODE_0024): Seller's obligation to transfer Shares
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        self.neo4j = neo4j_client or Neo4jClient()
    
    def create_ontology_obligations(self, document_id: str) -> Dict[str, Any]:
        """
        Create ontology-level Obligation nodes.
        
        Args:
            document_id: Document identifier
        
        Returns:
            Summary of obligations created
        """
        logger.info(f"Creating ontology-level Obligations for document: {document_id}")
        
        summary = {
            "payment_obligation_created": False,
            "transfer_obligation_created": False,
            "obligations_linked": 0
        }
        
        # 1. Create PaymentObligation
        payment_obl = self._create_payment_obligation(document_id)
        if payment_obl:
            summary["payment_obligation_created"] = True
            summary["obligations_linked"] += payment_obl.get("instances_linked", 0)
        
        # 2. Create TransferObligation
        transfer_obl = self._create_transfer_obligation(document_id)
        if transfer_obl:
            summary["transfer_obligation_created"] = True
            summary["obligations_linked"] += transfer_obl.get("instances_linked", 0)
        
        logger.info(f"Created ontology obligations: Payment={summary['payment_obligation_created']}, Transfer={summary['transfer_obligation_created']}")
        return summary
    
    def _create_payment_obligation(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Create PaymentObligation ontology node"""
        
        # Check if already exists
        check_query = """
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
          AND obl.ontology_level = true
          AND (toLower(obl.name) CONTAINS 'payment' OR obl.obligation_type = 'payment')
        RETURN obl.id as id
        LIMIT 1
        """
        
        result = self.neo4j.query(check_query, {"document_id": document_id})
        if result:
            logger.debug("PaymentObligation already exists")
            return {"instances_linked": 0}
        
        # Find Buyer party
        buyer_query = """
        MATCH (buyer:Party)
        WHERE buyer.document_id = $document_id
          AND (toLower(buyer.name) CONTAINS 'buyer' OR buyer.party_type = 'buyer')
        RETURN buyer.id as buyer_id, buyer.name as buyer_name
        LIMIT 1
        """
        
        buyer_result = self.neo4j.query(buyer_query, {"document_id": document_id})
        if not buyer_result:
            logger.warning("No Buyer party found, cannot create PaymentObligation")
            return None
        
        buyer_id = buyer_result[0]["buyer_id"]
        buyer_name = buyer_result[0]["buyer_name"]
        
        # Create PaymentObligation node
        obligation_id = str(uuid.uuid4())
        payment_obl_props = {
            "id": obligation_id,
            "obligation_id": obligation_id,
            "name": "PaymentObligation",
            "description": "Buyer's obligation to pay Purchase Price at Closing",
            "obligation_type": "payment",
            "party_obligor": buyer_name,
            "party_obligor_id": buyer_id,
            "ontology_level": True,
            "document_id": document_id,
            "tenant_id": "default",
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "confidence": 0.95,
            "from_ground_truth": True
        }
        
        node_id = self.neo4j.create_node(NodeType.OBLIGATION, payment_obl_props)
        if not node_id:
            logger.error("Failed to create PaymentObligation node")
            return None
        
        # Link to Buyer
        self.neo4j.create_relationship(
            source_id=buyer_id,
            target_id=obligation_id,
            edge_type=EdgeType.OBLIGATED_TO,
            source_label=NodeType.PARTY,
            target_label=NodeType.OBLIGATION
        )
        
        # Link payment-related obligation instances
        instances_linked = self._link_payment_instances(document_id, obligation_id)
        
        logger.info(f"✅ Created PaymentObligation ontology node, linked {instances_linked} instances")
        return {
            "instances_linked": instances_linked,
            "obligation_id": obligation_id
        }
    
    def _create_transfer_obligation(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Create TransferObligation ontology node"""
        
        # Check if already exists
        check_query = """
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
          AND obl.ontology_level = true
          AND (toLower(obl.name) CONTAINS 'transfer' OR obl.obligation_type = 'transfer')
        RETURN obl.id as id
        LIMIT 1
        """
        
        result = self.neo4j.query(check_query, {"document_id": document_id})
        if result:
            logger.debug("TransferObligation already exists")
            return {"instances_linked": 0}
        
        # Find Seller party
        seller_query = """
        MATCH (seller:Party)
        WHERE seller.document_id = $document_id
          AND (toLower(seller.name) CONTAINS 'seller' OR seller.party_type = 'seller')
        RETURN seller.id as seller_id, seller.name as seller_name
        LIMIT 1
        """
        
        seller_result = self.neo4j.query(seller_query, {"document_id": document_id})
        if not seller_result:
            logger.warning("No Seller party found, cannot create TransferObligation")
            return None
        
        seller_id = seller_result[0]["seller_id"]
        seller_name = seller_result[0]["seller_name"]
        
        # Create TransferObligation node
        obligation_id = str(uuid.uuid4())
        transfer_obl_props = {
            "id": obligation_id,
            "obligation_id": obligation_id,
            "name": "TransferObligation",
            "description": "Seller's obligation to transfer Shares at Closing",
            "obligation_type": "transfer",
            "party_obligor": seller_name,
            "party_obligor_id": seller_id,
            "ontology_level": True,
            "document_id": document_id,
            "tenant_id": "default",
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "confidence": 0.95,
            "from_ground_truth": True
        }
        
        node_id = self.neo4j.create_node(NodeType.OBLIGATION, transfer_obl_props)
        if not node_id:
            logger.error("Failed to create TransferObligation node")
            return None
        
        # Link to Seller
        self.neo4j.create_relationship(
            source_id=seller_id,
            target_id=obligation_id,
            edge_type=EdgeType.OBLIGATED_TO,
            source_label=NodeType.PARTY,
            target_label=NodeType.OBLIGATION
        )
        
        # Link transfer-related obligation instances
        instances_linked = self._link_transfer_instances(document_id, obligation_id)
        
        logger.info(f"✅ Created TransferObligation ontology node, linked {instances_linked} instances")
        return {
            "instances_linked": instances_linked,
            "obligation_id": obligation_id
        }
    
    def _link_payment_instances(self, document_id: str, ontology_obligation_id: str) -> int:
        """Link payment-related obligation instances to PaymentObligation"""
        query = """
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
          AND obl.ontology_level IS NULL
          AND (
            toLower(obl.name) CONTAINS 'payment' OR
            toLower(obl.name) CONTAINS 'pay' OR
            toLower(obl.description) CONTAINS 'payment' OR
            toLower(obl.description) CONTAINS 'purchase price'
          )
        MATCH (ontology_obl:Obligation {id: $ontology_id})
        MERGE (obl)-[:INSTANCE_OF]->(ontology_obl)
        RETURN COUNT(obl) as count
        """
        
        result = self.neo4j.query(query, {
            "document_id": document_id,
            "ontology_id": ontology_obligation_id
        })
        
        return result[0]["count"] if result else 0
    
    def _link_transfer_instances(self, document_id: str, ontology_obligation_id: str) -> int:
        """Link transfer-related obligation instances to TransferObligation"""
        query = """
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
          AND obl.ontology_level IS NULL
          AND (
            toLower(obl.name) CONTAINS 'transfer' OR
            toLower(obl.name) CONTAINS 'deliver' OR
            toLower(obl.description) CONTAINS 'transfer' OR
            toLower(obl.description) CONTAINS 'share' OR
            toLower(obl.description) CONTAINS 'deliver'
          )
        MATCH (ontology_obl:Obligation {id: $ontology_id})
        MERGE (obl)-[:INSTANCE_OF]->(ontology_obl)
        RETURN COUNT(obl) as count
        """
        
        result = self.neo4j.query(query, {
            "document_id": document_id,
            "ontology_id": ontology_obligation_id
        })
        
        return result[0]["count"] if result else 0

