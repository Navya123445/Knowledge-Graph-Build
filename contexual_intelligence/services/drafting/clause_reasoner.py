"""
Clause Reasoner Service

Detects dependencies and inconsistencies between Decision Atoms.
Identifies how changes in one clause affect others.
"""

from typing import List, Dict, Any, Optional, Tuple
from config.schemas import DecisionAtom
import logging

logger = logging.getLogger(__name__)


class ClauseReasoner:
    """
    Reasons about clause dependencies and inconsistencies.
    
    Detects:
    - Dependencies between Decision Atoms (e.g., cap_percent ↔ escrow_percent)
    - Inconsistencies in related terms
    - Missing required terms
    """
    
    def __init__(self):
        """Initialize Clause Reasoner."""
        self.dependencies = self._get_dependency_rules()
    
    def detect_dependencies(self, decision_atoms: List[DecisionAtom]) -> List[Dict[str, Any]]:
        """
        Detect dependencies between Decision Atoms.
        
        Args:
            decision_atoms: List of Decision Atoms to analyze
        
        Returns:
            List of dependency relationships found
        """
        logger.info(f"Detecting dependencies for {len(decision_atoms)} Decision Atoms")
        
        dependencies = []
        atom_dict = {atom.name: atom for atom in decision_atoms}
        
        # Check each dependency rule
        for dep_rule in self.dependencies:
            atom1_name = dep_rule["atom1"]
            atom2_name = dep_rule["atom2"]
            relationship = dep_rule["relationship"]
            
            if atom1_name in atom_dict and atom2_name in atom_dict:
                atom1 = atom_dict[atom1_name]
                atom2 = atom_dict[atom2_name]
                
                # Check if relationship is consistent
                is_consistent = self._check_consistency(atom1, atom2, dep_rule)
                
                dependencies.append({
                    "atom1": atom1_name,
                    "atom2": atom2_name,
                    "relationship": relationship,
                    "consistent": is_consistent,
                    "atom1_value": atom1.value,
                    "atom2_value": atom2.value,
                    "rule": dep_rule
                })
        
        logger.info(f"Found {len(dependencies)} dependency relationships")
        return dependencies
    
    def detect_inconsistencies(self, decision_atoms: List[DecisionAtom]) -> List[Dict[str, Any]]:
        """
        Detect inconsistencies in Decision Atoms.
        
        Args:
            decision_atoms: List of Decision Atoms to analyze
        
        Returns:
            List of inconsistencies found
        """
        logger.info(f"Detecting inconsistencies for {len(decision_atoms)} Decision Atoms")
        
        inconsistencies = []
        dependencies = self.detect_dependencies(decision_atoms)
        
        # Check each dependency for inconsistencies
        for dep in dependencies:
            if not dep["consistent"]:
                inconsistencies.append({
                    "type": "dependency_violation",
                    "atom1": dep["atom1"],
                    "atom2": dep["atom2"],
                    "relationship": dep["relationship"],
                    "atom1_value": dep["atom1_value"],
                    "atom2_value": dep["atom2_value"],
                    "message": self._generate_inconsistency_message(dep),
                    "severity": "warning"
                })
        
        logger.info(f"Found {len(inconsistencies)} inconsistencies")
        return inconsistencies
    
    def _check_consistency(
        self,
        atom1: DecisionAtom,
        atom2: DecisionAtom,
        rule: Dict[str, Any]
    ) -> bool:
        """
        Check if two atoms are consistent with their dependency rule.
        
        Args:
            atom1: First Decision Atom
            atom2: Second Decision Atom
            rule: Dependency rule
        
        Returns:
            True if consistent, False if inconsistent
        """
        try:
            value1 = self._get_numeric_value(atom1)
            value2 = self._get_numeric_value(atom2)
            
            if value1 is None or value2 is None:
                return True  # Can't check consistency for non-numeric values
            
            relationship = rule["relationship"]
            
            if relationship == "inverse":
                # Higher cap_percent should correlate with higher escrow_percent
                # This is a simplified check - in practice, would use more sophisticated rules
                if atom1.name == "cap_percent" and atom2.name == "escrow_percent":
                    # If cap is high (>20%), escrow should also be reasonably high (>5%)
                    if value1 > 20 and value2 < 5:
                        return False
                    # If cap is low (<10%), escrow can be lower
                    return True
            
            elif relationship == "correlated":
                # Higher cap_percent should correlate with longer survival
                if atom1.name == "cap_percent" and atom2.name == "survival_general_months":
                    # If cap is high (>20%), survival should be longer (>18 months)
                    if value1 > 20 and value2 < 18:
                        return False
                    return True
            
            return True  # Default: assume consistent
            
        except Exception as e:
            logger.warning(f"Error checking consistency: {e}")
            return True  # Default to consistent on error
    
    def _get_numeric_value(self, atom: DecisionAtom) -> Optional[float]:
        """Get numeric value from DecisionAtom."""
        try:
            if atom.value_type == "float":
                return float(atom.value)
            elif atom.value_type == "int":
                return float(atom.value)
            return None
        except (ValueError, TypeError):
            return None
    
    def _generate_inconsistency_message(self, dep: Dict[str, Any]) -> str:
        """Generate human-readable inconsistency message."""
        atom1 = dep["atom1"]
        atom2 = dep["atom2"]
        value1 = dep["atom1_value"]
        value2 = dep["atom2_value"]
        relationship = dep["relationship"]
        
        if relationship == "inverse":
            return f"{atom1} = {value1} and {atom2} = {value2} are inconsistent. Higher {atom1} typically requires higher {atom2}."
        elif relationship == "correlated":
            return f"{atom1} = {value1} and {atom2} = {value2} may be inconsistent. Consider adjusting {atom2} based on {atom1}."
        else:
            return f"{atom1} = {value1} and {atom2} = {value2} may be inconsistent."
    
    def _get_dependency_rules(self) -> List[Dict[str, Any]]:
        """
        Get dependency rules between Decision Atoms.
        
        Defines relationships like:
        - cap_percent ↔ escrow_percent (inverse: higher cap needs higher escrow)
        - cap_percent ↔ survival_general_months (correlated: higher cap needs longer survival)
        """
        return [
            {
                "atom1": "cap_percent",
                "atom2": "escrow_percent",
                "relationship": "inverse",
                "description": "Higher indemnification cap typically requires higher escrow holdback"
            },
            {
                "atom1": "cap_percent",
                "atom2": "survival_general_months",
                "relationship": "correlated",
                "description": "Higher indemnification cap typically requires longer survival period"
            },
            {
                "atom1": "basket_type",
                "atom2": "basket_amount",
                "relationship": "dependent",
                "description": "Basket amount is only relevant if basket_type is not 'first_dollar'"
            }
        ]
    
    def get_affected_clauses(
        self,
        changed_atom: DecisionAtom,
        all_atoms: List[DecisionAtom]
    ) -> List[str]:
        """
        Get list of clause IDs that would be affected by changing a Decision Atom.
        
        This is used for "ripple change" detection - when one term changes,
        which clauses need to be updated?
        
        Args:
            changed_atom: The Decision Atom that changed
            all_atoms: All Decision Atoms in the matter
        
        Returns:
            List of clause IDs that should be reviewed/updated
        """
        affected_clauses = []
        
        # Find dependent atoms
        dependencies = self.detect_dependencies(all_atoms)
        
        for dep in dependencies:
            if dep["atom1"] == changed_atom.name or dep["atom2"] == changed_atom.name:
                # This dependency involves the changed atom
                other_atom_name = dep["atom2"] if dep["atom1"] == changed_atom.name else dep["atom1"]
                
                # Find clauses containing the dependent atom
                for atom in all_atoms:
                    if atom.name == other_atom_name and atom.clause_id:
                        if atom.clause_id not in affected_clauses:
                            affected_clauses.append(atom.clause_id)
        
        logger.info(f"Found {len(affected_clauses)} affected clauses for {changed_atom.name}")
        return affected_clauses

