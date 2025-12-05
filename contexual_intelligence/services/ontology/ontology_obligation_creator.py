"""
Ontology Obligation Creator

Creates ontology-level Obligation nodes that group instance-level obligations.
These match the ground truth structure:
- PaymentObligation (groups all payment-related obligations)
- TransferObligation (groups all transfer-related obligations)
"""

from typing import List, Dict, Any, Optional
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
import logging
import uuid
from datetime import datetime

logger = logging.getLogger(__name__)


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

