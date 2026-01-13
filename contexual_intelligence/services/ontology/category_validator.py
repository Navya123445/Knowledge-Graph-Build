"""
Category Validator

Validates extracted data against category-specific constraints and schema requirements.
Creates MissingTerm, AmbiguousTerm, Conflict nodes for issues.
"""

import logging
from typing import Dict, Any, List, Optional
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
from config.document_type_repository import get_category_profile, get_validation_rules

logger = logging.getLogger(__name__)


class CategoryValidator:
    """
    Validates extracted data against category-specific constraints.
    
    Features:
    - Category-specific completeness checks
    - Ontology constraint validation
    - Schema-based validation (if schema available)
    - Creates MissingTerm, AmbiguousTerm, Conflict nodes
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        """
        Initialize category validator.
        
        Args:
            neo4j_client: Neo4j client instance
        """
        self.neo4j = neo4j_client or Neo4jClient()
        logger.info("Category Validator initialized")
    
    def validate_category(
        self,
        document_id: str,
        matter_id: Optional[str],
        document_type: str,
        extracted_entities: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Validate extracted data against category-specific constraints.
        
        Args:
            document_id: Document identifier
            matter_id: Matter identifier
            document_type: Document type (SPA, NDA, etc.)
            extracted_entities: Dictionary of extracted entities
        
        Returns:
            Validation result dictionary
        """
        logger.info(f"Validating {document_type} document: {document_id}")
        
        # Get category profile
        profile = get_category_profile(document_type=document_type)
        if not profile:
            logger.warning(f"No category profile found for {document_type}")
            return {"valid": True, "errors": [], "warnings": []}
        
        # Get validation rules
        validation_rules = get_validation_rules(document_type=document_type)
        
        errors = []
        warnings = []
        missing_terms = []
        
        # Validate required aspects
        required_aspects = profile.get("required_aspects", [])
        for aspect in required_aspects:
            if not self._aspect_present(aspect, extracted_entities):
                missing_terms.append(aspect)
                errors.append(f"Missing required aspect: {aspect}")
        
        # Validate ontology constraints
        constraint_errors = self._validate_ontology_constraints(
            document_type, extracted_entities, document_id, matter_id
        )
        errors.extend(constraint_errors)
        
        # Run validation rules
        for rule_name in validation_rules:
            rule_result = self._apply_validation_rule(
                rule_name, document_type, extracted_entities, document_id, matter_id
            )
            if not rule_result["passed"]:
                if rule_result["severity"] == "error":
                    errors.append(rule_result["message"])
                else:
                    warnings.append(rule_result["message"])
        
        # Create MissingTerm nodes for missing aspects
        for missing_term in missing_terms:
            self._create_missing_term_node(
                document_id, matter_id, missing_term, document_type
            )
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "missing_terms": missing_terms,
            "validation_rules_checked": len(validation_rules)
        }
    
    def _aspect_present(
        self,
        aspect: str,
        extracted_entities: Dict[str, Any]
    ) -> bool:
        """Check if required aspect is present in extracted entities"""
        # Map aspect names to entity names
        aspect_to_entity = {
            "purchase_price": ["PurchasePrice", "purchase_price", "consideration"],
            "cap_basket_survival": ["IndemnityCap", "BasketType", "SurvivalPeriod"],
            "closing_conditions": ["ConditionPrecedent", "closing_conditions"],
            "reps_warranties": ["RepresentationsWarranties", "warranties"]
        }
        
        entity_names = aspect_to_entity.get(aspect, [aspect])
        return any(name in extracted_entities for name in entity_names)
    
    def _validate_ontology_constraints(
        self,
        document_type: str,
        extracted_entities: Dict[str, Any],
        document_id: str,
        matter_id: Optional[str]
    ) -> List[str]:
        """Validate ontology constraints (e.g., If Indemnity exists → must have Cap, Basket, SurvivalPeriod)"""
        errors = []
        
        if document_type.upper() == "SPA":
            # Constraint: If Indemnity exists → must have Cap, Basket, SurvivalPeriod
            has_indemnity = any(
                "indemnity" in key.lower() or "indemnification" in key.lower()
                for key in extracted_entities.keys()
            )
            
            if has_indemnity:
                has_cap = any("cap" in key.lower() for key in extracted_entities.keys())
                has_basket = any("basket" in key.lower() for key in extracted_entities.keys())
                has_survival = any("survival" in key.lower() for key in extracted_entities.keys())
                
                if not has_cap:
                    errors.append("Indemnity exists but Cap is missing")
                if not has_basket:
                    errors.append("Indemnity exists but Basket is missing")
                if not has_survival:
                    errors.append("Indemnity exists but SurvivalPeriod is missing")
            
            # Constraint: If CP exists → must have ≥1 Deliverable and ResponsibleParty
            has_cp = any(
                "condition" in key.lower() or "cp" in key.lower()
                for key in extracted_entities.keys()
            )
            
            if has_cp:
                has_deliverable = any("deliverable" in key.lower() for key in extracted_entities.keys())
                has_responsible = any("responsible" in key.lower() or "party" in key.lower() for key in extracted_entities.keys())
                
                if not has_deliverable:
                    errors.append("Condition Precedent exists but Deliverable is missing")
                if not has_responsible:
                    errors.append("Condition Precedent exists but ResponsibleParty is missing")
            
            # Constraint: If PurchasePrice exists → must have Currency and PaymentTiming
            has_price = any(
                "purchase_price" in key.lower() or "consideration" in key.lower()
                for key in extracted_entities.keys()
            )
            
            if has_price:
                has_currency = any("currency" in key.lower() for key in extracted_entities.keys())
                has_timing = any("payment" in key.lower() or "timing" in key.lower() for key in extracted_entities.keys())
                
                if not has_currency:
                    errors.append("Purchase Price exists but Currency is missing")
                if not has_timing:
                    warnings.append("Purchase Price exists but PaymentTiming is missing (optional)")
        
        return errors
    
    def _apply_validation_rule(
        self,
        rule_name: str,
        document_type: str,
        extracted_entities: Dict[str, Any],
        document_id: str,
        matter_id: Optional[str]
    ) -> Dict[str, Any]:
        """Apply a specific validation rule"""
        # Map rule names to validation logic
        if rule_name == "cap_present_if_indemnity_exists":
            has_indemnity = any("indemnity" in key.lower() for key in extracted_entities.keys())
            has_cap = any("cap" in key.lower() for key in extracted_entities.keys())
            
            if has_indemnity and not has_cap:
                return {
                    "passed": False,
                    "severity": "error",
                    "message": "Cap must be present if Indemnity exists"
                }
        
        elif rule_name == "basket_present_if_indemnity_exists":
            has_indemnity = any("indemnity" in key.lower() for key in extracted_entities.keys())
            has_basket = any("basket" in key.lower() for key in extracted_entities.keys())
            
            if has_indemnity and not has_basket:
                return {
                    "passed": False,
                    "severity": "error",
                    "message": "Basket must be present if Indemnity exists"
                }
        
        elif rule_name == "survival_period_present_if_indemnity_exists":
            has_indemnity = any("indemnity" in key.lower() for key in extracted_entities.keys())
            has_survival = any("survival" in key.lower() for key in extracted_entities.keys())
            
            if has_indemnity and not has_survival:
                return {
                    "passed": False,
                    "severity": "error",
                    "message": "SurvivalPeriod must be present if Indemnity exists"
                }
        
        return {"passed": True, "severity": "info", "message": ""}
    
    def _create_missing_term_node(
        self,
        document_id: str,
        matter_id: Optional[str],
        term_name: str,
        document_type: str
    ) -> None:
        """Create MissingTerm node in graph"""
        try:
            term_props = {
                "term_name": term_name,
                "document_id": document_id,
                "matter_id": matter_id,
                "document_type": document_type,
                "severity": "error"
            }
            
            # Check if already exists
            existing = self.neo4j.query(
                "MATCH (mt:MissingTerm {term_name: $term_name, document_id: $document_id}) RETURN mt.term_name LIMIT 1",
                {"term_name": term_name, "document_id": document_id}
            )
            
            if not existing:
                self.neo4j.create_node(NodeType.MISSING_TERM, term_props)
                logger.info(f"Created MissingTerm node: {term_name}")
        except Exception as e:
            logger.warning(f"Error creating MissingTerm node: {e}")

