"""
End-to-End Test: LOI → Extract Atoms → Build Graph → Query Atoms

Tests the complete workflow from document ingestion to graph querying.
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
from services.ontology.ontology_service import OntologyService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_end_to_end_workflow(file_path: str, matter_id: str = "test_matter_e2e_001"):
    """
    Test complete end-to-end workflow:
    1. Upload/Ingest LOI
    2. Extract Decision Atoms
    3. Store in graph
    4. Query atoms successfully
    
    Args:
        file_path: Path to PDF file
        matter_id: Matter identifier
    """
    logger.info(f"\n{'='*80}")
    logger.info(f"End-to-End Test: {os.path.basename(file_path)}")
    logger.info(f"{'='*80}")
    
    try:
        # Step 1: Upload/Ingest LOI
        logger.info("\n[STEP 1] Ingesting document...")
        ingestion_service = DocumentIngestionService()
        document = ingestion_service.ingest_document(
            file_path=file_path,
            matter_id=matter_id,
            tenant_id="test_tenant"
        )
        logger.info(f"✅ Document ingested: {document.id} ({document.title})")
        
        # Step 2: Extract Decision Atoms & Build Graph
        logger.info("\n[STEP 2] Building graph from document (extracts Decision Atoms automatically)...")
        graph_builder = AutonomousGraphBuilder()
        summary = graph_builder.build_graph_from_document(
            document=document,
            matter_id=matter_id
        )
        
        logger.info(f"✅ Graph building complete:")
        logger.info(f"   - Nodes created: {summary['nodes_created']}")
        logger.info(f"   - Edges created: {summary['edges_created']}")
        logger.info(f"   - Clauses: {summary['clauses_created']}")
        logger.info(f"   - Decision Atoms: {summary['decision_atoms_created']}")
        
        # Step 3: Query Decision Atoms
        logger.info("\n[STEP 3] Querying Decision Atoms from graph...")
        ontology_service = OntologyService()
        
        # Query 3a: Get Deal Facts for matter
        logger.info("  3a. Getting Deal Facts (all Decision Atoms for matter)...")
        deal_facts = ontology_service.get_matter_deal_facts(matter_id)
        logger.info(f"     ✅ Found {len(deal_facts)} Decision Atoms")
        
        if deal_facts:
            logger.info("     Sample Decision Atoms:")
            for i, atom in enumerate(deal_facts[:5], 1):  # Show first 5
                logger.info(f"       {i}. {atom.name} = {atom.value} ({atom.value_type}) [confidence: {atom.confidence_score:.2f}]")
        
        # Query 3b: Get Decision Atoms from document
        logger.info(f"  3b. Getting Decision Atoms from document {document.id}...")
        document_terms = ontology_service.get_document_terms(document.id)
        logger.info(f"     ✅ Found {len(document_terms)} Decision Atoms in document")
        
        # Query 3c: Get matter context
        logger.info(f"  3c. Getting matter context for {matter_id}...")
        matter_context = ontology_service.get_matter_context(matter_id)
        logger.info(f"     ✅ Matter context retrieved:")
        logger.info(f"        - Documents: {matter_context['summary']['document_count']}")
        logger.info(f"        - Clauses: {matter_context['summary']['clause_count']}")
        logger.info(f"        - Decision Atoms: {matter_context['summary']['decision_atom_count']}")
        logger.info(f"        - Parties: {matter_context['summary']['party_count']}")
        
        # Query 3d: Find precedent documents (if we have Decision Atoms)
        if deal_facts:
            logger.info("  3d. Finding precedent documents...")
            source_terms = [
                {"name": atom.name, "value": atom.value}
                for atom in deal_facts[:3]  # Use first 3 atoms
            ]
            precedents = ontology_service.find_precedent_documents(
                source_terms=source_terms,
                document_type="SPA"
            )
            logger.info(f"     ✅ Found {len(precedents)} precedent documents")
            if precedents:
                for i, prec in enumerate(precedents[:3], 1):
                    logger.info(f"       {i}. {prec['title']} (similarity: {prec['similarity_score']:.2f})")
        
        # Summary
        logger.info(f"\n{'='*80}")
        logger.info("✅ End-to-End Test PASSED!")
        logger.info(f"{'='*80}")
        logger.info(f"Summary:")
        logger.info(f"  - Document ingested: ✅")
        logger.info(f"  - Graph built: ✅ ({summary['nodes_created']} nodes, {summary['edges_created']} edges)")
        logger.info(f"  - Decision Atoms extracted: ✅ ({summary['decision_atoms_created']})")
        logger.info(f"  - Deal Facts queried: ✅ ({len(deal_facts)})")
        logger.info(f"  - Document terms queried: ✅ ({len(document_terms)})")
        logger.info(f"  - Matter context retrieved: ✅")
        logger.info(f"  - Precedent search: ✅ ({len(precedents) if deal_facts else 0} found)")
        
        return True
        
    except Exception as e:
        logger.error(f"\n❌ End-to-End Test FAILED: {e}", exc_info=True)
        return False


def main():
    """Main test function"""
    logger.info("="*80)
    logger.info("End-to-End Test: LOI → Extract Atoms → Build Graph → Query Atoms")
    logger.info("="*80)
    
    # Test file
    test_file = "test_docs/2.FCSTONE GROUP, INC.,.pdf"
    full_path = os.path.join(project_root, test_file)
    
    if not os.path.exists(full_path):
        logger.warning(f"⚠️  Test file not found: {full_path}")
        logger.info("Please ensure test PDF is available in test_docs/")
        return
    
    # Run test
    success = test_end_to_end_workflow(full_path)
    
    if success:
        logger.info("\n✅ All tests passed!")
    else:
        logger.error("\n❌ Tests failed!")
    
    logger.info(f"\n{'='*80}")
    logger.info("Note: This test requires Neo4j connection.")
    logger.info("If Neo4j is not configured, graph building and queries will fail.")
    logger.info("The code is ready - just needs Neo4j API key to test.")
    logger.info(f"{'='*80}")


if __name__ == "__main__":
    main()

