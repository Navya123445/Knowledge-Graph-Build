"""
Missingness Detector

Detects missing critical information based on category profiles and schema requirements.
Enhanced with schema-based validation.
"""

import logging
from typing import Dict, Any, List, Optional
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
from config.document_type_repository import get_category_profile, get_required_aspects
from services.learning.schema_service import SchemaService

logger = logging.getLogger(__name__)


class MissingnessDetector:
    """
    Detects missing critical information.
    
    Features:
    - Category-specific completeness checks
    - Schema-based validation (if schema available)
    - Identifies missing critical information
    - Flags areas needing manual review
    - Generates "Open Items" report
    """
    
    def __init__(
        self,
        neo4j_client: Optional[Neo4jClient] = None,
        schema_service: Optional[SchemaService] = None
    ):
        """
        Initialize missingness detector.
        
        Args:
            neo4j_client: Neo4j client instance
            schema_service: Optional SchemaService for schema-based validation
        """
        self.neo4j = neo4j_client or Neo4jClient()
        self.schema_service = schema_service or SchemaService()
        logger.info("Missingness Detector initialized")
    
    def detect_missingness(
        self,
        document_id: str,
        matter_id: Optional[str],
        document_type: str,
        extracted_entities: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Detect missing critical information.
        
        Args:
            document_id: Document identifier
            matter_id: Matter identifier
            document_type: Document type
            extracted_entities: Dictionary of extracted entities
        
        Returns:
            Missingness report dictionary
        """
        logger.info(f"Detecting missingness for {document_type} document: {document_id}")
        
        missing_items = []
        ambiguous_items = []
        open_items = []
        
        # Check category profile requirements
        required_aspects = get_required_aspects(document_type=document_type)
        for aspect in required_aspects:
            if not self._aspect_present(aspect, extracted_entities):
                missing_items.append({
                    "type": "missing_aspect",
                    "name": aspect,
                    "severity": "error",
                    "description": f"Required aspect '{aspect}' is missing"
                })
        
        # Check schema requirements if available
        schema = self.schema_service.get_latest_schema(document_type)
        if schema:
            schema_missing = self._check_schema_requirements(schema, extracted_entities)
            missing_items.extend(schema_missing)
        
        # Check for ambiguous entities (low confidence)
        ambiguous_items = self._detect_ambiguous_entities(extracted_entities)
        
        # Generate open items report
        open_items = missing_items + ambiguous_items
        
        # Create nodes for missing items
        for item in missing_items:
            self._create_missing_item_node(document_id, matter_id, item)
        
        return {
            "document_id": document_id,
            "matter_id": matter_id,
            "missing_items": missing_items,
            "ambiguous_items": ambiguous_items,
            "open_items": open_items,
            "total_issues": len(open_items),
            "critical_issues": len([i for i in open_items if i.get("severity") == "error"])
        }
    
    def _aspect_present(
        self,
        aspect: str,
        extracted_entities: Dict[str, Any]
    ) -> bool:
        """Check if aspect is present in extracted entities"""
        aspect_lower = aspect.lower()
        
        # Check direct match
        if aspect in extracted_entities or aspect_lower in [k.lower() for k in extracted_entities.keys()]:
            return True
        
        # Check related entity names
        aspect_keywords = aspect_lower.split("_")
        for key in extracted_entities.keys():
            key_lower = key.lower()
            if all(keyword in key_lower for keyword in aspect_keywords):
                return True
        
        return False
    
    def _check_schema_requirements(
        self,
        schema: Any,
        extracted_entities: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Check schema requirements for missing entities"""
        missing = []
        
        for entity_type in schema.entity_types:
            if entity_type.required:
                if entity_type.name not in extracted_entities:
                    missing.append({
                        "type": "missing_entity",
                        "name": entity_type.name,
                        "severity": "error",
                        "description": f"Required entity '{entity_type.name}' is missing",
                        "spa_section": entity_type.spa_section,
                        "loi_sources": entity_type.loi_sources
                    })
        
        return missing
    
    def _detect_ambiguous_entities(
        self,
        extracted_entities: Dict[str, Any],
        confidence_threshold: float = 0.7
    ) -> List[Dict[str, Any]]:
        """Detect ambiguous entities (low confidence)"""
        ambiguous = []
        
        # This would check confidence scores if available
        # For now, simplified check
        for entity_name, value in extracted_entities.items():
            if isinstance(value, str) and len(value.strip()) == 0:
                ambiguous.append({
                    "type": "ambiguous_entity",
                    "name": entity_name,
                    "severity": "warning",
                    "description": f"Entity '{entity_name}' has empty value",
                    "confidence": 0.0
                })
        
        return ambiguous
    
    def _create_missing_item_node(
        self,
        document_id: str,
        matter_id: Optional[str],
        item: Dict[str, Any]
    ) -> None:
        """Create MissingTerm node for missing item"""
        try:
            term_props = {
                "term_name": item["name"],
                "document_id": document_id,
                "matter_id": matter_id,
                "severity": item.get("severity", "error"),
                "description": item.get("description", ""),
                "item_type": item.get("type", "missing_aspect")
            }
            
            # Add schema-specific fields if available
            if "spa_section" in item:
                term_props["spa_section"] = item["spa_section"]
            if "loi_sources" in item:
                term_props["loi_sources"] = item["loi_sources"]
            
            # Check if already exists
            existing = self.neo4j.query(
                "MATCH (mt:MissingTerm {term_name: $term_name, document_id: $document_id}) RETURN mt.term_name LIMIT 1",
                {"term_name": item["name"], "document_id": document_id}
            )
            
            if not existing:
                self.neo4j.create_node(NodeType.MISSING_TERM, term_props)
                logger.info(f"Created MissingTerm node: {item['name']}")
        except Exception as e:
            logger.warning(f"Error creating MissingTerm node: {e}")

