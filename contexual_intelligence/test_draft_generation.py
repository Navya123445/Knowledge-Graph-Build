"""
Test script for Draft Generation

Tests generating SPA indemnity drafts from LOI Decision Atoms.
"""

import sys
import os
import logging
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from services.ingestion.document_ingestion_service import DocumentIngestionService
from services.ontology.graph_builder import AutonomousGraphBuilder
from services.drafting.draft_generator import DraftGenerator

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_draft_generation(file_path: str, matter_id: str = "test_matter_draft_001"):
    """
    Test draft generation workflow:
    1. Ingest LOI
    2. Extract Decision Atoms & Build Graph
    3. Generate indemnity draft
    
    Args:
        file_path: Path to PDF file
        matter_id: Matter identifier
    """
    logger.info(f"\n{'='*80}")
    logger.info(f"Testing Draft Generation: {os.path.basename(file_path)}")
    logger.info(f"{'='*80}")
    
    try:
        # Step 1: Ingest document
        logger.info("\n[STEP 1] Ingesting document...")
        ingestion_service = DocumentIngestionService()
        document = ingestion_service.ingest_document(
            file_path=file_path,
            matter_id=matter_id,
            tenant_id="test_tenant"
        )
        logger.info(f"✅ Document ingested: {document.id}")
        
        # Step 2: Build graph (extracts Decision Atoms)
        logger.info("\n[STEP 2] Building graph (extracts Decision Atoms)...")
        graph_builder = AutonomousGraphBuilder()
        summary = graph_builder.build_graph_from_document(
            document=document,
            matter_id=matter_id
        )
        logger.info(f"✅ Graph built: {summary['decision_atoms_created']} Decision Atoms extracted")
        
        # Step 3: Generate draft
        logger.info("\n[STEP 3] Generating indemnity draft...")
        draft_generator = DraftGenerator()
        result = draft_generator.generate_indemnity_draft(
            matter_id=matter_id,
            source_document_id=document.id
        )
        
        # Display results
        logger.info(f"\n{'='*80}")
        logger.info("DRAFT GENERATION RESULTS")
        logger.info(f"{'='*80}")
        
        logger.info(f"\nDecision Atoms Used: {len(result['decision_atoms_used'])}")
        if result['decision_atoms_used']:
            logger.info("Decision Atoms:")
            for atom in result['decision_atoms_used']:
                logger.info(f"  - {atom['name']}: {atom['value']} ({atom['value_type']})")
        else:
            logger.info("  (No Decision Atoms found - draft generated with standard terms)")
        
        logger.info(f"\nDraft Text ({len(result['draft_text'])} characters):")
        logger.info("-" * 80)
        logger.info(result['draft_text'])
        logger.info("-" * 80)
        
        logger.info(f"\nMetadata:")
        logger.info(f"  - Matter ID: {result['metadata']['matter_id']}")
        logger.info(f"  - Source Document: {result['metadata'].get('source_document_id', 'N/A')}")
        logger.info(f"  - Generated At: {result['metadata']['generated_at']}")
        logger.info(f"  - Decision Atom Count: {result['metadata']['decision_atom_count']}")
        
        # Check draft quality
        logger.info(f"\n{'='*80}")
        logger.info("DRAFT QUALITY CHECK")
        logger.info(f"{'='*80}")
        
        draft_lower = result['draft_text'].lower()
        checks = {
            "Contains 'indemnif'": "indemnif" in draft_lower,
            "Contains 'survival'": "survival" in draft_lower,
            "Contains 'escrow'": "escrow" in draft_lower,
            "Contains section headings": "##" in result['draft_text'] or "###" in result['draft_text'],
            "Reasonable length": len(result['draft_text']) > 500
        }
        
        for check, passed in checks.items():
            status = "✅" if passed else "⚠️"
            logger.info(f"  {status} {check}: {passed}")
        
        all_passed = all(checks.values())
        if all_passed:
            logger.info(f"\n✅ Draft generation test PASSED!")
        else:
            logger.warning(f"\n⚠️  Draft generation test completed with warnings")
        
        return result
        
    except Exception as e:
        logger.error(f"\n❌ Draft generation test FAILED: {e}", exc_info=True)
        return None


def test_draft_with_mock_atoms():
    """
    Test draft generation with mock Decision Atoms (for testing without full pipeline).
    """
    logger.info(f"\n{'='*80}")
    logger.info("Testing Draft Generation with Mock Decision Atoms")
    logger.info(f"{'='*80}")
    
    from config.schemas import DecisionAtom
    from datetime import datetime
    
    # Create mock Decision Atoms
    mock_atoms = [
        DecisionAtom(
            atom_id="atom_001",
            name="cap_percent",
            value=15.0,
            value_type="float",
            source_type="LOI",
            confidence_score=0.95,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        ),
        DecisionAtom(
            atom_id="atom_002",
            name="basket_type",
            value="first_dollar",
            value_type="string",
            source_type="LOI",
            confidence_score=0.90,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        ),
        DecisionAtom(
            atom_id="atom_003",
            name="survival_general_months",
            value=24,
            value_type="int",
            source_type="LOI",
            confidence_score=0.88,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        ),
        DecisionAtom(
            atom_id="atom_004",
            name="escrow_percent",
            value=8.0,
            value_type="float",
            source_type="LOI",
            confidence_score=0.92,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        ),
        DecisionAtom(
            atom_id="atom_005",
            name="governing_law",
            value="Delaware",
            value_type="string",
            source_type="LOI",
            confidence_score=0.95,
            matter_id="test_matter",
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
    ]
    
    try:
        draft_generator = DraftGenerator()
        
        # Build prompt directly with mock atoms
        prompt = draft_generator._build_draft_prompt(mock_atoms, "test_matter")
        
        logger.info("Generated prompt (first 500 chars):")
        logger.info("-" * 80)
        logger.info(prompt[:500] + "...")
        logger.info("-" * 80)
        
        # Generate draft
        logger.info("\nGenerating draft with mock Decision Atoms...")
        draft_text = draft_generator.llm_service.generate_text(
            prompt=prompt,
            system_prompt=draft_generator._get_system_prompt(),
            max_tokens=3000
        )
        
        logger.info(f"\n✅ Draft generated ({len(draft_text)} characters):")
        logger.info("-" * 80)
        logger.info(draft_text)
        logger.info("-" * 80)
        
        return draft_text
        
    except Exception as e:
        logger.error(f"❌ Error: {e}", exc_info=True)
        return None


def main():
    """Main test function"""
    logger.info("="*80)
    logger.info("Draft Generation Test")
    logger.info("="*80)
    
    # Test 1: Full pipeline (requires Neo4j)
    logger.info("\n" + "="*80)
    logger.info("TEST 1: Full Pipeline (requires Neo4j)")
    logger.info("="*80)
    
    test_file = "test_docs/2.FCSTONE GROUP, INC.,.pdf"
    full_path = os.path.join(project_root, test_file)
    
    if os.path.exists(full_path):
        test_draft_generation(full_path)
    else:
        logger.warning(f"⚠️  Test file not found: {full_path}")
        logger.info("Skipping full pipeline test")
    
    # Test 2: Mock Decision Atoms (no Neo4j required)
    logger.info("\n" + "="*80)
    logger.info("TEST 2: Mock Decision Atoms (no Neo4j required)")
    logger.info("="*80)
    
    test_draft_with_mock_atoms()
    
    logger.info(f"\n{'='*80}")
    logger.info("Test completed!")
    logger.info(f"{'='*80}")


if __name__ == "__main__":
    main()

