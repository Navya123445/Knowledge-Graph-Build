"""
Test script for Policy Engine and Clause Reasoner

Tests policy evaluation and clause dependency detection.
"""

import sys
import os
import logging
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from services.ontology.policy_engine import PolicyEngine, PolicyRule, PolicyViolation
from services.drafting.clause_reasoner import ClauseReasoner
from config.schemas import DecisionAtom
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_policy_engine():
    """Test Policy Engine with sample Decision Atoms."""
    logger.info(f"\n{'='*80}")
    logger.info("Testing Policy Engine")
    logger.info(f"{'='*80}")
    
    # Create Decision Atoms that violate policies
    decision_atoms = [
        DecisionAtom(
            atom_id="atom_001",
            name="cap_percent",
            value=20.0,  # Violates: cap_percent <= 15 for Healthcare
            value_type="float",
            source_type="LOI",
            confidence_score=0.95,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        ),
        DecisionAtom(
            atom_id="atom_002",
            name="survival_general_months",
            value=18,  # Violates: survival_general_months >= 24 for deals > $50M
            value_type="int",
            source_type="LOI",
            confidence_score=0.90,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        ),
        DecisionAtom(
            atom_id="atom_003",
            name="escrow_percent",
            value=3.0,  # Violates: escrow_percent >= 5 for all deals
            value_type="float",
            source_type="LOI",
            confidence_score=0.88,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        ),
        DecisionAtom(
            atom_id="atom_004",
            name="basket_type",
            value="first_dollar",  # Warns: first_dollar is less favorable
            value_type="string",
            source_type="LOI",
            confidence_score=0.92,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        ),
        DecisionAtom(
            atom_id="atom_005",
            name="industry",
            value="Healthcare",
            value_type="string",
            source_type="LOI",
            confidence_score=0.95,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
    ]
    
    # Test Policy Engine
    policy_engine = PolicyEngine()
    
    # Extract industry for scope filtering
    industry = next((atom.value for atom in decision_atoms if atom.name == "industry"), None)
    
    logger.info(f"\nEvaluating {len(decision_atoms)} Decision Atoms against policies...")
    logger.info(f"Industry: {industry}")
    
    violations = policy_engine.evaluate_policy(
        decision_atoms=decision_atoms,
        industry=industry,
        deal_size=60000000  # $60M deal
    )
    
    # Display results
    logger.info(f"\n{'='*80}")
    logger.info(f"Policy Evaluation Results: {len(violations)} violations found")
    logger.info(f"{'='*80}")
    
    if violations:
        for i, violation in enumerate(violations, 1):
            logger.info(f"\nViolation {i}:")
            logger.info(f"  Policy ID: {violation.policy_id}")
            logger.info(f"  Atom: {violation.decision_atom_name} = {violation.decision_atom_value}")
            logger.info(f"  Condition: {violation.condition_expression}")
            logger.info(f"  Severity: {violation.severity}")
            logger.info(f"  Action: {violation.action}")
            logger.info(f"  Message: {violation.message}")
            if violation.suggested_fix:
                logger.info(f"  Suggested Fix: {violation.suggested_fix}")
    else:
        logger.info("✅ No policy violations found!")
    
    return violations


def test_clause_reasoner():
    """Test Clause Reasoner with sample Decision Atoms."""
    logger.info(f"\n{'='*80}")
    logger.info("Testing Clause Reasoner")
    logger.info(f"{'='*80}")
    
    # Create Decision Atoms with dependencies
    decision_atoms = [
        DecisionAtom(
            atom_id="atom_001",
            name="cap_percent",
            value=25.0,  # High cap
            value_type="float",
            source_type="LOI",
            confidence_score=0.95,
            matter_id="test_matter",
            clause_id="clause_001",
            created_at=datetime.now(),
            updated_at=datetime.now()
        ),
        DecisionAtom(
            atom_id="atom_002",
            name="escrow_percent",
            value=3.0,  # Low escrow - inconsistent with high cap
            value_type="float",
            source_type="LOI",
            confidence_score=0.90,
            matter_id="test_matter",
            clause_id="clause_002",
            created_at=datetime.now(),
            updated_at=datetime.now()
        ),
        DecisionAtom(
            atom_id="atom_003",
            name="survival_general_months",
            value=12,  # Short survival - inconsistent with high cap
            value_type="int",
            source_type="LOI",
            confidence_score=0.88,
            matter_id="test_matter",
            clause_id="clause_003",
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
    ]
    
    # Test Clause Reasoner
    clause_reasoner = ClauseReasoner()
    
    logger.info(f"\nDetecting dependencies for {len(decision_atoms)} Decision Atoms...")
    dependencies = clause_reasoner.detect_dependencies(decision_atoms)
    
    logger.info(f"\nDetecting inconsistencies...")
    inconsistencies = clause_reasoner.detect_inconsistencies(decision_atoms)
    
    # Display results
    logger.info(f"\n{'='*80}")
    logger.info(f"Dependency Detection Results: {len(dependencies)} dependencies found")
    logger.info(f"{'='*80}")
    
    for i, dep in enumerate(dependencies, 1):
        logger.info(f"\nDependency {i}:")
        logger.info(f"  {dep['atom1']} ↔ {dep['atom2']}")
        logger.info(f"  Relationship: {dep['relationship']}")
        logger.info(f"  Consistent: {dep['consistent']}")
        logger.info(f"  Values: {dep['atom1']}={dep['atom1_value']}, {dep['atom2']}={dep['atom2_value']}")
    
    logger.info(f"\n{'='*80}")
    logger.info(f"Inconsistency Detection Results: {len(inconsistencies)} inconsistencies found")
    logger.info(f"{'='*80}")
    
    if inconsistencies:
        for i, inc in enumerate(inconsistencies, 1):
            logger.info(f"\nInconsistency {i}:")
            logger.info(f"  Type: {inc['type']}")
            logger.info(f"  Atoms: {inc['atom1']} ↔ {inc['atom2']}")
            logger.info(f"  Message: {inc['message']}")
            logger.info(f"  Severity: {inc['severity']}")
    else:
        logger.info("✅ No inconsistencies found!")
    
    # Test affected clauses
    logger.info(f"\n{'='*80}")
    logger.info("Testing Affected Clauses Detection")
    logger.info(f"{'='*80}")
    
    changed_atom = decision_atoms[0]  # cap_percent
    affected_clauses = clause_reasoner.get_affected_clauses(changed_atom, decision_atoms)
    
    logger.info(f"If {changed_atom.name} changes, affected clauses: {affected_clauses}")
    
    return dependencies, inconsistencies


def test_integration_with_draft_generator():
    """Test policy checking integrated with draft generation."""
    logger.info(f"\n{'='*80}")
    logger.info("Testing Policy Integration with Draft Generator")
    logger.info(f"{'='*80}")
    
    from services.drafting.draft_generator import DraftGenerator
    
    # Create Decision Atoms with violations
    decision_atoms = [
        DecisionAtom(
            atom_id="atom_001",
            name="cap_percent",
            value=20.0,  # Violates policy
            value_type="float",
            source_type="LOI",
            confidence_score=0.95,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        ),
        DecisionAtom(
            atom_id="atom_002",
            name="escrow_percent",
            value=3.0,  # Violates policy
            value_type="float",
            source_type="LOI",
            confidence_score=0.90,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
    ]
    
    # Mock ontology service to return our test atoms
    from unittest.mock import MagicMock
    mock_ontology = MagicMock()
    mock_ontology.get_document_terms.return_value = decision_atoms
    
    draft_generator = DraftGenerator(ontology_service=mock_ontology)
    
    # Evaluate policies first
    policy_engine = PolicyEngine()
    policy_violations = policy_engine.evaluate_policy(decision_atoms)
    
    # Detect inconsistencies
    clause_reasoner = ClauseReasoner()
    inconsistencies = clause_reasoner.detect_inconsistencies(decision_atoms)
    
    # Build prompt (this will include policy violations)
    prompt = draft_generator._build_draft_prompt(
        decision_atoms=decision_atoms,
        matter_id="test_matter",
        policy_violations=policy_violations,
        inconsistencies=inconsistencies
    )
    
    logger.info("\nGenerated prompt includes policy violations:")
    logger.info("-" * 80)
    if "Policy Violations" in prompt:
        logger.info("✅ Policy violations section found in prompt!")
        # Extract policy section
        policy_start = prompt.find("## Policy Violations")
        if policy_start != -1:
            policy_end = prompt.find("##", policy_start + 1)
            if policy_end == -1:
                policy_end = len(prompt)
            logger.info(prompt[policy_start:policy_end])
    else:
        logger.warning("⚠️  Policy violations section not found in prompt")
    
    logger.info("-" * 80)


def main():
    """Main test function"""
    logger.info("="*80)
    logger.info("Policy Engine & Clause Reasoner Test")
    logger.info("="*80)
    
    # Test 1: Policy Engine
    violations = test_policy_engine()
    
    # Test 2: Clause Reasoner
    dependencies, inconsistencies = test_clause_reasoner()
    
    # Test 3: Integration with Draft Generator
    test_integration_with_draft_generator()
    
    # Summary
    logger.info(f"\n{'='*80}")
    logger.info("Test Summary")
    logger.info(f"{'='*80}")
    logger.info(f"✅ Policy violations detected: {len(violations)}")
    logger.info(f"✅ Dependencies detected: {len(dependencies)}")
    logger.info(f"✅ Inconsistencies detected: {len(inconsistencies)}")
    logger.info(f"\n{'='*80}")


if __name__ == "__main__":
    main()

