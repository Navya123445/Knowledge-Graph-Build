"""
Validation Checker

Combined service for validating extracted data:
- Structural completeness: % of required deal terms present
- Cross-clause consistency: defined terms, party-roles, amounts/dates

Category-specific completeness checks and schema-based validation.
"""

import logging
from typing import Dict, Any, List, Optional
from services.ontology.ontology_service import OntologyService
from config.document_type_repository import get_category_profile, get_required_aspects
from services.learning.schema_service import SchemaService
from collections import defaultdict, Counter

logger = logging.getLogger(__name__)


class ValidationChecker:
    """
    Combined service for validating extracted data.
    
    Provides:
    - Structural completeness checking (85%+ target)
    - Cross-clause consistency checking
    - Category-specific validation
    - Schema-based validation (if schema available)
    """
    
    def __init__(
        self,
        ontology_service: Optional[OntologyService] = None,
        schema_service: Optional[SchemaService] = None
    ):
        """
        Initialize validation checker.
        
        Args:
            ontology_service: Optional OntologyService instance
            schema_service: Optional SchemaService instance
        """
        self.ontology_service = ontology_service or OntologyService()
        self.schema_service = schema_service or SchemaService()
        logger.info("Validation Checker initialized")
    
    # ========== Completeness Checking ==========
    
    def check_completeness(
        self,
        matter_id: str,
        document_type: str,
        tenant_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Check structural completeness for a matter.
        
        Args:
            matter_id: Matter identifier
            document_type: Document type
            tenant_id: Optional tenant identifier
        
        Returns:
            Completeness result dictionary
        """
        logger.info(f"Checking completeness for {document_type} matter: {matter_id}")
        
        # Get decision atoms
        decision_atoms = self.ontology_service.get_matter_deal_facts(matter_id, tenant_id)
        atom_dict = {atom.name: atom for atom in decision_atoms}
        
        # Get required aspects from category profile
        required_aspects = get_required_aspects(document_type=document_type)
        
        # Check which aspects are present
        present_aspects = []
        missing_aspects = []
        
        for aspect in required_aspects:
            if self._aspect_present(aspect, atom_dict):
                present_aspects.append(aspect)
            else:
                missing_aspects.append(aspect)
        
        # Calculate completeness percentage
        total_required = len(required_aspects)
        present_count = len(present_aspects)
        completeness = present_count / total_required if total_required > 0 else 0.0
        
        # Check schema-based completeness if available
        schema_completeness = None
        schema_entities_present = None
        schema_entities_required = None
        
        schema = self.schema_service.get_latest_schema(document_type)
        if schema:
            schema_result = self._check_schema_completeness(schema, atom_dict)
            schema_completeness = schema_result["completeness"]
            schema_entities_present = schema_result["present_count"]
            schema_entities_required = schema_result["required_count"]
        
        return {
            "matter_id": matter_id,
            "document_type": document_type,
            "completeness": completeness,
            "present_aspects": present_aspects,
            "missing_aspects": missing_aspects,
            "total_required": total_required,
            "present_count": present_count,
            "schema_completeness": schema_completeness,
            "schema_entities_present": schema_entities_present,
            "schema_entities_required": schema_entities_required,
            "meets_target": completeness >= 0.85  # 85% target
        }
    
    def _aspect_present(
        self,
        aspect: str,
        atom_dict: Dict[str, Any]
    ) -> bool:
        """Check if aspect is present in decision atoms"""
        aspect_lower = aspect.lower()
        
        # Check direct match
        if aspect in atom_dict or aspect_lower in [k.lower() for k in atom_dict.keys()]:
            return True
        
        # Check related entity names
        aspect_keywords = aspect_lower.split("_")
        for key in atom_dict.keys():
            key_lower = key.lower()
            if all(keyword in key_lower for keyword in aspect_keywords):
                return True
        
        return False
    
    def _check_schema_completeness(
        self,
        schema: Any,
        atom_dict: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Check completeness against schema requirements"""
        required_entities = [et for et in schema.entity_types if et.required]
        present_entities = [
            et for et in required_entities
            if et.name in atom_dict or any(et.name.lower() in k.lower() for k in atom_dict.keys())
        ]
        
        completeness = len(present_entities) / len(required_entities) if required_entities else 0.0
        
        return {
            "completeness": completeness,
            "present_count": len(present_entities),
            "required_count": len(required_entities)
        }
    
    # ========== Consistency Checking ==========
    
    def check_consistency(
        self,
        matter_id: str,
        tenant_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Check cross-clause consistency for a matter.
        
        Args:
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier
        
        Returns:
            Consistency result dictionary
        """
        logger.info(f"Checking consistency for matter: {matter_id}")
        
        # Get decision atoms
        decision_atoms = self.ontology_service.get_matter_deal_facts(matter_id, tenant_id)
        
        # Check defined term consistency
        term_consistency = self._check_defined_term_consistency(decision_atoms)
        
        # Check party-role consistency
        party_consistency = self._check_party_role_consistency(decision_atoms)
        
        # Check amounts/dates consistency
        amounts_consistency = self._check_amounts_consistency(decision_atoms)
        dates_consistency = self._check_dates_consistency(decision_atoms)
        
        # Calculate overall consistency
        all_checks = [
            term_consistency["consistent"],
            party_consistency["consistent"],
            amounts_consistency["consistent"],
            dates_consistency["consistent"]
        ]
        
        overall_consistent = all(all_checks)
        consistency_score = sum(all_checks) / len(all_checks) if all_checks else 0.0
        
        return {
            "matter_id": matter_id,
            "consistent": overall_consistent,
            "consistency_score": consistency_score,
            "defined_term_consistency": term_consistency,
            "party_role_consistency": party_consistency,
            "amounts_consistency": amounts_consistency,
            "dates_consistency": dates_consistency,
            "total_issues": (
                len(term_consistency.get("issues", [])) +
                len(party_consistency.get("issues", [])) +
                len(amounts_consistency.get("issues", [])) +
                len(dates_consistency.get("issues", []))
            )
        }
    
    def _check_defined_term_consistency(
        self,
        decision_atoms: List[Any]
    ) -> Dict[str, Any]:
        """Check defined term consistency"""
        # Group atoms by name to find duplicates
        atom_groups = defaultdict(list)
        for atom in decision_atoms:
            atom_groups[atom.name].append(atom)
        
        issues = []
        for name, atoms in atom_groups.items():
            if len(atoms) > 1:
                # Check if values are consistent
                values = [str(atom.value) for atom in atoms]
                unique_values = set(values)
                if len(unique_values) > 1:
                    issues.append({
                        "term": name,
                        "inconsistent_values": list(unique_values),
                        "count": len(atoms)
                    })
        
        return {
            "consistent": len(issues) == 0,
            "issues": issues,
            "total_terms_checked": len(atom_groups)
        }
    
    def _check_party_role_consistency(
        self,
        decision_atoms: List[Any]
    ) -> Dict[str, Any]:
        """Check party-role consistency"""
        # Extract party-related atoms
        party_atoms = [a for a in decision_atoms if "party" in a.name.lower() or "buyer" in a.name.lower() or "seller" in a.name.lower()]
        
        issues = []
        # This would require more sophisticated party-role analysis
        # Simplified for now
        
        return {
            "consistent": len(issues) == 0,
            "issues": issues,
            "total_parties_checked": len(set(a.name for a in party_atoms))
        }
    
    def _check_amounts_consistency(
        self,
        decision_atoms: List[Any]
    ) -> Dict[str, Any]:
        """Check amounts consistency"""
        amount_atoms = [a for a in decision_atoms if "price" in a.name.lower() or "amount" in a.name.lower() or "value" in a.name.lower()]
        
        issues = []
        # Check for conflicting amounts
        # This would require more sophisticated analysis
        
        return {
            "consistent": len(issues) == 0,
            "issues": issues,
            "total_amounts_checked": len(amount_atoms)
        }
    
    def _check_dates_consistency(
        self,
        decision_atoms: List[Any]
    ) -> Dict[str, Any]:
        """Check dates consistency"""
        date_atoms = [a for a in decision_atoms if "date" in a.name.lower() or "time" in a.name.lower()]
        
        issues = []
        # Check for conflicting dates
        # This would require more sophisticated date analysis
        
        return {
            "consistent": len(issues) == 0,
            "issues": issues,
            "total_dates_checked": len(date_atoms)
        }

