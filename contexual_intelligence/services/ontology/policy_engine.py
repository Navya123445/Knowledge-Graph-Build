"""
Policy Engine Service

Evaluates Decision Atoms against firm policies and playbooks.
Detects violations and provides suggested fixes.
"""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from config.schemas import DecisionAtom
import logging
import re

logger = logging.getLogger(__name__)


@dataclass
class PolicyRule:
    """
    Policy Rule definition.
    
    Defines a policy constraint that Decision Atoms must satisfy.
    """
    # Required fields first
    policy_id: str
    condition_expression: str  # e.g., "cap_percent <= 15"
    # Optional fields with defaults
    tenant_id: str = "default"
    scope: str = "All"  # e.g., "Healthcare", "SaaS", "All"
    action: str = "flag"  # "flag", "block", "warn"
    severity: str = "warning"  # "error", "warning", "info"
    suggested_fix: Optional[str] = None
    description: Optional[str] = None


@dataclass
class PolicyViolation:
    """
    Policy violation result.
    
    Represents a violation of a policy rule by a Decision Atom.
    """
    policy_id: str
    policy_description: str
    decision_atom_name: str
    decision_atom_value: Any
    condition_expression: str
    severity: str
    action: str
    suggested_fix: Optional[str] = None
    message: str = ""


class PolicyEngine:
    """
    Policy Engine for evaluating Decision Atoms against policies.
    
    Checks Decision Atoms against firm playbooks and policies,
    detects violations, and provides suggested fixes.
    """
    
    def __init__(self):
        """Initialize Policy Engine with default policies."""
        self.policies = self._get_default_policies()
    
    def evaluate_policy(
        self,
        decision_atoms: List[DecisionAtom],
        policy_rules: Optional[List[PolicyRule]] = None,
        industry: Optional[str] = None,
        deal_size: Optional[float] = None,
        tenant_id: Optional[str] = None
    ) -> List[PolicyViolation]:
        """
        Evaluate Decision Atoms against policy rules with optional tenant-specific policies.
        
        Args:
            decision_atoms: List of Decision Atoms to evaluate
            policy_rules: Optional list of custom policy rules (defaults to built-in policies)
            industry: Optional industry filter (e.g., "Healthcare")
            deal_size: Optional deal size for size-based policies
            tenant_id: Optional tenant identifier for tenant-specific policies
        
        Returns:
            List of PolicyViolation objects
        """
        logger.info(f"Evaluating {len(decision_atoms)} Decision Atoms against policies (tenant: {tenant_id})")
        
        violations = []
        rules = policy_rules or self.policies
        
        # Filter policies by tenant_id if provided
        if tenant_id:
            rules = [r for r in rules if r.tenant_id == tenant_id or r.tenant_id == "default"]
        
        # Filter policies by scope
        applicable_policies = self._filter_policies_by_scope(rules, industry)
        
        # Create atom lookup for quick access
        atom_dict = {atom.name: atom for atom in decision_atoms}
        
        # Evaluate each policy
        for policy in applicable_policies:
            violations.extend(
                self._evaluate_single_policy(policy, atom_dict, deal_size)
            )
        
        logger.info(f"Found {len(violations)} policy violations")
        return violations
    
    def _evaluate_single_policy(
        self,
        policy: PolicyRule,
        atom_dict: Dict[str, DecisionAtom],
        deal_size: Optional[float]
    ) -> List[PolicyViolation]:
        """
        Evaluate a single policy rule against Decision Atoms.
        
        Args:
            policy: Policy rule to evaluate
            atom_dict: Dictionary of Decision Atoms by name
            deal_size: Optional deal size
        
        Returns:
            List of violations for this policy
        """
        violations = []
        
        # Parse condition expression (e.g., "cap_percent <= 15")
        atom_name, operator, threshold = self._parse_condition(policy.condition_expression)
        
        if not atom_name or atom_name not in atom_dict:
            # Policy references an atom that doesn't exist - skip
            return violations
        
        atom = atom_dict[atom_name]
        atom_value = self._get_atom_value(atom)
        
        if atom_value is None:
            return violations
        
        # Check if condition is satisfied
        is_violated = self._check_condition(atom_value, operator, threshold, deal_size)
        
        if is_violated:
            violation = PolicyViolation(
                policy_id=policy.policy_id,
                policy_description=policy.description or policy.condition_expression,
                decision_atom_name=atom_name,
                decision_atom_value=atom_value,
                condition_expression=policy.condition_expression,
                severity=policy.severity,
                action=policy.action,
                suggested_fix=policy.suggested_fix,
                message=self._generate_violation_message(policy, atom_name, atom_value, threshold)
            )
            violations.append(violation)
            logger.warning(f"Policy violation: {violation.message}")
        
        return violations
    
    def _parse_condition(self, condition: str) -> Tuple[Optional[str], Optional[str], Optional[float]]:
        """
        Parse condition expression.
        
        Examples:
            "cap_percent <= 15" -> ("cap_percent", "<=", 15.0)
            "survival_general_months >= 24" -> ("survival_general_months", ">=", 24.0)
        
        Args:
            condition: Condition expression string
        
        Returns:
            Tuple of (atom_name, operator, threshold)
        """
        # Pattern: atom_name operator threshold
        pattern = r'(\w+)\s*(<=|>=|<|>|==|!=)\s*([\d.]+)'
        match = re.match(pattern, condition.strip())
        
        if match:
            atom_name = match.group(1)
            operator = match.group(2)
            threshold = float(match.group(3))
            return atom_name, operator, threshold
        
        logger.warning(f"Could not parse condition: {condition}")
        return None, None, None
    
    def _get_atom_value(self, atom: DecisionAtom) -> Optional[float]:
        """
        Get numeric value from DecisionAtom with enhanced monetary extraction.
        
        Handles formats like:
        - "EUR 107,500,000.00" → 107500000.0
        - "107.5 million" → 107500000.0
        - "107,500,000" → 107500000.0
        """
        try:
            if atom.value_type == "float":
                return float(atom.value)
            elif atom.value_type == "int":
                return float(atom.value)
            elif atom.value_type == "string":
                # Enhanced: Try to extract monetary value from string
                if isinstance(atom.value, str):
                    value_str = atom.value
                    
                    # Pattern 1: Currency code + number (EUR 107,500,000.00)
                    money_pattern = r'(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)'
                    match = re.search(money_pattern, value_str, re.IGNORECASE)
                    if match:
                        amount_str = match.group(2).replace(',', '')
                        return float(amount_str)
                    
                    # Pattern 2: Million suffix (107.5 million)
                    million_pattern = r'(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(?:million|Million|M\b)'
                    match = re.search(million_pattern, value_str, re.IGNORECASE)
                    if match:
                        amount_str = match.group(1).replace(',', '')
                        return float(amount_str) * 1000000
                    
                    # Pattern 3: Simple number with commas
                    number_match = re.search(r'(\d{1,3}(?:,\d{3})*(?:\.\d+)?)', value_str)
                    if number_match:
                        amount_str = number_match.group(1).replace(',', '')
                        return float(amount_str)
                    
                    # Fallback: Simple number extraction
                    number_match = re.search(r'[\d.]+', value_str)
                    return float(number_match.group()) if number_match else None
            return None
        except (ValueError, TypeError):
            return None
    
    def _check_condition(
        self,
        value: float,
        operator: str,
        threshold: float,
        deal_size: Optional[float]
    ) -> bool:
        """
        Check if condition is violated.
        
        Returns True if condition is violated (i.e., policy is not satisfied).
        
        Args:
            value: Atom value
            operator: Comparison operator
            threshold: Threshold value
            deal_size: Optional deal size for conditional policies
        
        Returns:
            True if violated, False if satisfied
        """
        # Handle deal size conditions (e.g., "for deals > $50M")
        # This is a simplified check - full implementation would parse deal_size from condition
        if deal_size and deal_size < 50000000:  # $50M threshold
            # Skip size-based policies for smaller deals
            return False
        
        if operator == "<=":
            return value > threshold
        elif operator == ">=":
            return value < threshold
        elif operator == "<":
            return value >= threshold
        elif operator == ">":
            return value <= threshold
        elif operator == "==":
            return value != threshold
        elif operator == "!=":
            return value == threshold
        else:
            logger.warning(f"Unknown operator: {operator}")
            return False
    
    def _filter_policies_by_scope(
        self,
        policies: List[PolicyRule],
        industry: Optional[str]
    ) -> List[PolicyRule]:
        """Filter policies by scope (industry, etc.)."""
        if not industry:
            return [p for p in policies if p.scope == "All"]
        
        applicable = []
        for policy in policies:
            if policy.scope == "All" or policy.scope.lower() == industry.lower():
                applicable.append(policy)
        
        return applicable
    
    def _generate_violation_message(
        self,
        policy: PolicyRule,
        atom_name: str,
        atom_value: Any,
        threshold: float
    ) -> str:
        """Generate human-readable violation message."""
        return f"{atom_name} = {atom_value} violates policy: {policy.condition_expression} (threshold: {threshold})"
    
    def _get_default_policies(self) -> List[PolicyRule]:
        """
        Get default hard-coded policies.
        
        These are sample policies for the prototype.
        In production, these would be stored in a database and managed via UI.
        """
        return [
            PolicyRule(
                policy_id="policy_001",
                tenant_id="default",
                scope="Healthcare",
                condition_expression="cap_percent <= 15",
                action="flag",
                severity="warning",
                suggested_fix="Consider reducing cap_percent to 15% or less for Healthcare industry deals",
                description="Healthcare industry deals should have indemnification cap of 15% or less"
            ),
            PolicyRule(
                policy_id="policy_002",
                tenant_id="default",
                scope="All",
                condition_expression="survival_general_months >= 24",
                action="flag",
                severity="warning",
                suggested_fix="Consider increasing survival_general_months to at least 24 months for deals > $50M",
                description="Deals over $50M should have general representations survival of at least 24 months"
            ),
            PolicyRule(
                policy_id="policy_003",
                tenant_id="default",
                scope="All",
                condition_expression="escrow_percent >= 5",
                action="flag",
                severity="warning",
                suggested_fix="Consider increasing escrow_percent to at least 5% for all deals",
                description="All deals should have escrow holdback of at least 5%"
            ),
            PolicyRule(
                policy_id="policy_004",
                tenant_id="default",
                scope="All",
                condition_expression="basket_type == first_dollar",
                action="warn",
                severity="info",
                suggested_fix="Consider using deductible or tipping basket instead of first dollar",
                description="First dollar baskets are less favorable - consider alternatives"
            )
        ]

