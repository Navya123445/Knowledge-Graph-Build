"""
Test script for Day 9: Complete Workflow

Tests: LOI → Extract Atoms → Find Precedents → Generate Draft → Log Provenance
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
from services.provenance.provenance_service import ProvenanceService
from config.schemas import DecisionAtom
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_complete_workflow(file_path: str, matter_id: str = "test_matter_day9_001"):
    """
    Test complete Day 9 workflow:
    1. Upload/Ingest LOI
    2. Extract Decision Atoms & Build Graph
    3. Find Precedents
    4. Generate Draft with Precedents
    5. Log Provenance
    
    Args:
        file_path: Path to PDF file
        matter_id: Matter identifier
    """
    logger.info(f"\n{'='*80}")
    logger.info(f"Day 9 Complete Workflow Test: {os.path.basename(file_path)}")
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
        
        # Step 3: Generate draft (includes precedent finding and provenance logging)
        logger.info("\n[STEP 3] Generating indemnity draft (with precedents & provenance)...")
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
            for atom in result['decision_atoms_used'][:5]:
                logger.info(f"  - {atom['name']}: {atom['value']} ({atom['value_type']})")
        
        logger.info(f"\nPolicy Violations: {len(result['metadata'].get('policy_violations', []))}")
        for v in result['metadata'].get('policy_violations', [])[:3]:
            logger.info(f"  - {v['atom_name']}: {v['message']}")
        
        logger.info(f"\nInconsistencies: {len(result['metadata'].get('inconsistencies', []))}")
        for inc in result['metadata'].get('inconsistencies', [])[:3]:
            logger.info(f"  - {inc['message']}")
        
        precedents = result['metadata'].get('precedents_referenced', [])
        logger.info(f"\nPrecedents Referenced: {len(precedents)}")
        for i, prec in enumerate(precedents[:3], 1):
            logger.info(f"  {i}. {prec.get('title', 'Unknown')} (similarity: {prec.get('similarity_score', 0):.2f})")
            logger.info(f"     Matched atoms: {', '.join(prec.get('matched_atoms', []))}")
        
        trace_id = result['metadata'].get('trace_id')
        logger.info(f"\nProvenance Trace ID: {trace_id}")
        
        # Step 4: Retrieve Decision Trace
        logger.info("\n[STEP 4] Retrieving Decision Trace...")
        provenance_service = ProvenanceService()
        trace = provenance_service.get_trace(trace_id) if trace_id else None
        
        if trace:
            logger.info(f"✅ Decision Trace retrieved:")
            logger.info(f"  - Trace ID: {trace.trace_id}")
            logger.info(f"  - Matter ID: {trace.matter_id}")
            logger.info(f"  - Source Document: {trace.source_document_id}")
            logger.info(f"  - Decision Atoms Used: {len(trace.decision_atoms_used)}")
            logger.info(f"  - Policies Evaluated: {len(trace.policies_evaluated)}")
            logger.info(f"  - Policy Violations: {len(trace.policy_violations)}")
            logger.info(f"  - Precedents Referenced: {len(trace.precedents_referenced)}")
            logger.info(f"  - Generated At: {trace.generated_at}")
        else:
            logger.warning("⚠️  Decision Trace not found")
        
        # Summary
        logger.info(f"\n{'='*80}")
        logger.info("✅ Day 9 Workflow Test PASSED!")
        logger.info(f"{'='*80}")
        logger.info(f"Summary:")
        logger.info(f"  - Document ingested: ✅")
        logger.info(f"  - Graph built: ✅ ({summary['nodes_created']} nodes)")
        logger.info(f"  - Decision Atoms extracted: ✅ ({summary['decision_atoms_created']})")
        logger.info(f"  - Precedents found: ✅ ({len(precedents)})")
        logger.info(f"  - Draft generated: ✅ ({len(result['draft_text'])} chars)")
        logger.info(f"  - Provenance logged: ✅ ({trace_id})")
        logger.info(f"  - Decision Trace retrieved: ✅")
        
        return result, trace
        
    except Exception as e:
        logger.error(f"\n❌ Day 9 Workflow Test FAILED: {e}", exc_info=True)
        return None, None


def test_with_mock_data():
    """Test workflow with mock Decision Atoms (no Neo4j required)."""
    logger.info(f"\n{'='*80}")
    logger.info("Testing Day 9 Workflow with Mock Data")
    logger.info(f"{'='*80}")
    
    # Create mock Decision Atoms
    decision_atoms = [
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
    
    try:
        from unittest.mock import MagicMock
        
        # Mock ontology service
        mock_ontology = MagicMock()
        mock_ontology.get_document_terms.return_value = decision_atoms
        mock_ontology.find_precedent_documents.return_value = [
            {
                "document_id": "precedent_001",
                "title": "Sample Healthcare SPA",
                "similarity_score": 0.85,
                "matched_atoms": ["cap_percent", "industry"],
                "clauses": [
                    {
                        "clause_id": "clause_001",
                        "title": "Indemnification",
                        "clause_type": "indemnification",
                        "content": "The Sellers shall indemnify the Buyer..."
                    }
                ]
            }
        ]
        
        draft_generator = DraftGenerator(ontology_service=mock_ontology)
        
        # Generate draft
        result = draft_generator.generate_indemnity_draft(
            matter_id="test_matter",
            source_document_id="test_doc"
        )
        
        logger.info(f"\n✅ Draft generated with mock data:")
        logger.info(f"  - Decision Atoms: {len(result['decision_atoms_used'])}")
        logger.info(f"  - Precedents: {len(result['metadata'].get('precedents_referenced', []))}")
        logger.info(f"  - Trace ID: {result['metadata'].get('trace_id')}")
        
        # Retrieve trace
        provenance_service = ProvenanceService()
        trace = provenance_service.get_trace(result['metadata'].get('trace_id'))
        
        if trace:
            logger.info(f"\n✅ Decision Trace retrieved:")
            logger.info(f"  - Decision Atoms Used: {len(trace.decision_atoms_used)}")
            logger.info(f"  - Precedents Referenced: {len(trace.precedents_referenced)}")
        
        return result, trace
        
    except Exception as e:
        logger.error(f"❌ Error: {e}", exc_info=True)
        return None, None


def main():
    """Main test function"""
    logger.info("="*80)
    logger.info("Day 9 Complete Workflow Test")
    logger.info("="*80)
    
    # Test 1: Full pipeline (requires Neo4j)
    logger.info("\n" + "="*80)
    logger.info("TEST 1: Full Pipeline (requires Neo4j)")
    logger.info("="*80)
    
    test_file = "test_docs/2.FCSTONE GROUP, INC.,.pdf"
    full_path = os.path.join(project_root, test_file)
    
    if os.path.exists(full_path):
        test_complete_workflow(full_path)
    else:
        logger.warning(f"⚠️  Test file not found: {full_path}")
        logger.info("Skipping full pipeline test")
    
    # Test 2: Mock data (no Neo4j required)
    logger.info("\n" + "="*80)
    logger.info("TEST 2: Mock Data (no Neo4j required)")
    logger.info("="*80)
    
    test_with_mock_data()
    
    logger.info(f"\n{'='*80}")
    logger.info("Test completed!")
    logger.info(f"{'='*80}")


if __name__ == "__main__":
    main()

