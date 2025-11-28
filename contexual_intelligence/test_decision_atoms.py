"""
Test script for Decision Atom Extraction

Tests Decision Atom extraction from sample LOI documents.
"""

import sys
import os
import logging
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from services.ingestion.document_ingestion_service import DocumentIngestionService
from services.ingestion.clause_segmentation import ClauseSegmentationService
from services.extraction.decision_atom_extractor import DecisionAtomExtractor
from services.ontology.graph_builder import AutonomousGraphBuilder

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_decision_atom_extraction(file_path: str, matter_id: str = "test_matter_001"):
    """
    Test Decision Atom extraction for a single PDF.
    
    Args:
        file_path: Path to PDF file
        matter_id: Matter identifier
    """
    logger.info(f"\n{'='*80}")
    logger.info(f"Testing Decision Atom Extraction: {os.path.basename(file_path)}")
    logger.info(f"{'='*80}")
    
    try:
        # Step 1: Ingest document
        logger.info("Step 1: Ingesting document...")
        ingestion_service = DocumentIngestionService()
        document = ingestion_service.ingest_document(
            file_path=file_path,
            matter_id=matter_id,
            tenant_id="test_tenant"
        )
        logger.info(f"✅ Document ingested: {document.id}")
        
        # Step 2: Extract clauses
        logger.info("\nStep 2: Extracting clauses...")
        clause_service = ClauseSegmentationService()
        clauses = clause_service.extract_clauses(
            document_content=document.content,
            document_id=document.id
        )
        logger.info(f"✅ Extracted {len(clauses)} clauses")
        
        # Step 3: Extract Decision Atoms
        logger.info("\nStep 3: Extracting Decision Atoms...")
        atom_extractor = DecisionAtomExtractor()
        
        # Extract from clauses - focus on indemnification clauses
        all_atoms = []
        indemnification_clauses = [c for c in clauses if c.clause_type == "indemnification"]
        
        if indemnification_clauses:
            logger.info(f"  Found {len(indemnification_clauses)} indemnification clauses, extracting from first 3...")
            for clause in indemnification_clauses[:3]:
                logger.info(f"  Extracting from clause: {clause.clause_type} - {clause.title[:50]}...")
                logger.info(f"    Clause content preview: {clause.content[:200]}...")
                atoms = atom_extractor.extract_from_clause(
                    clause=clause,
                    document_id=document.id,
                    matter_id=matter_id
                )
                all_atoms.extend(atoms)
                logger.info(f"    Found {len(atoms)} Decision Atoms")
        else:
            logger.info(f"  No indemnification clauses found, trying first 3 clauses...")
            for clause in clauses[:3]:
                logger.info(f"  Extracting from clause: {clause.clause_type} - {clause.title[:50]}...")
                atoms = atom_extractor.extract_from_clause(
                    clause=clause,
                    document_id=document.id,
                    matter_id=matter_id
                )
                all_atoms.extend(atoms)
                logger.info(f"    Found {len(atoms)} Decision Atoms")
        
        # Extract document-level atoms
        logger.info("\n  Extracting document-level Decision Atoms...")
        doc_atoms = atom_extractor._extract_document_level_atoms(
            document_content=document.content,
            document_id=document.id,
            matter_id=matter_id
        )
        all_atoms.extend(doc_atoms)
        logger.info(f"    Found {len(doc_atoms)} document-level Decision Atoms")
        
        # Display results
        logger.info(f"\n✅ Total Decision Atoms extracted: {len(all_atoms)}")
        
        if all_atoms:
            logger.info("\nDecision Atoms Summary:")
            atom_types = {}
            for atom in all_atoms:
                atom_type = atom.name
                atom_types[atom_type] = atom_types.get(atom_type, 0) + 1
            
            for atom_type, count in sorted(atom_types.items()):
                logger.info(f"   {atom_type}: {count}")
            
            logger.info("\nSample Decision Atoms:")
            for i, atom in enumerate(all_atoms[:5], 1):  # Show first 5
                logger.info(f"\n   Atom {i}:")
                logger.info(f"     Name: {atom.name}")
                logger.info(f"     Value: {atom.value} ({atom.value_type})")
                logger.info(f"     Confidence: {atom.confidence_score:.2f}")
                logger.info(f"     Source: {atom.source_type}")
                logger.info(f"     Clause: {atom.clause_id}")
                if atom.metadata.get("context"):
                    logger.info(f"     Context: {atom.metadata['context'][:100]}...")
            
            # Check confidence threshold
            high_confidence = [a for a in all_atoms if a.confidence_score >= 0.7]
            logger.info(f"\n✅ High confidence atoms (>= 0.7): {len(high_confidence)}/{len(all_atoms)}")
        else:
            logger.warning("⚠️  No Decision Atoms extracted")
        
        return document, clauses, all_atoms
        
    except Exception as e:
        logger.error(f"❌ Error: {e}", exc_info=True)
        return None, None, None


def test_graph_building(file_path: str, matter_id: str = "test_matter_001"):
    """
    Test full graph building from document.
    
    Args:
        file_path: Path to PDF file
        matter_id: Matter identifier
    """
    logger.info(f"\n{'='*80}")
    logger.info(f"Testing Graph Building: {os.path.basename(file_path)}")
    logger.info(f"{'='*80}")
    
    try:
        # Ingest document
        ingestion_service = DocumentIngestionService()
        document = ingestion_service.ingest_document(
            file_path=file_path,
            matter_id=matter_id,
            tenant_id="test_tenant"
        )
        
        # Build graph
        logger.info("Building graph from document...")
        graph_builder = AutonomousGraphBuilder()
        summary = graph_builder.build_graph_from_document(
            document=document,
            matter_id=matter_id
        )
        
        logger.info(f"\n✅ Graph building complete!")
        logger.info(f"   Nodes created: {summary['nodes_created']}")
        logger.info(f"   Edges created: {summary['edges_created']}")
        logger.info(f"   Clauses: {summary['clauses_created']}")
        logger.info(f"   Decision Atoms: {summary['decision_atoms_created']}")
        
        return summary
        
    except Exception as e:
        logger.error(f"❌ Error building graph: {e}", exc_info=True)
        return None


def main():
    """Main test function"""
    logger.info("="*80)
    logger.info("Decision Atom Extraction Test")
    logger.info("="*80)
    
    # Test files
    test_files = [
        "test_docs/2.FCSTONE GROUP, INC.,.pdf",
        "test_docs/3.Phytotherapeutix Holdings Ltd.pdf",
        "test_docs/5.CAI INTERNATIONAL, INC..pdf"
    ]
    
    # Test Decision Atom extraction
    logger.info("\n" + "="*80)
    logger.info("PART 1: Decision Atom Extraction")
    logger.info("="*80)
    
    for file_path in test_files[:1]:  # Test with first file only
        full_path = os.path.join(project_root, file_path)
        
        if not os.path.exists(full_path):
            logger.warning(f"⚠️  File not found: {full_path}")
            continue
        
        document, clauses, atoms = test_decision_atom_extraction(full_path)
        
        if atoms:
            logger.info(f"\n✅ Successfully extracted {len(atoms)} Decision Atoms")
        else:
            logger.warning(f"⚠️  No Decision Atoms extracted")
    
    # Note: Graph building test requires Neo4j connection
    logger.info("\n" + "="*80)
    logger.info("PART 2: Graph Building (requires Neo4j connection)")
    logger.info("="*80)
    logger.info("⚠️  Skipping graph building test (requires Neo4j API key)")
    
    logger.info(f"\n{'='*80}")
    logger.info("Test completed!")
    logger.info(f"{'='*80}")


if __name__ == "__main__":
    main()

