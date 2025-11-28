"""
Test script for Document Ingestion Service

Tests ingestion with sample LOI documents from test_docs folder.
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
from config.schemas import Document

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_document_ingestion(file_path: str):
    """
    Test document ingestion for a single PDF.
    
    Args:
        file_path: Path to PDF file
    """
    logger.info(f"\n{'='*80}")
    logger.info(f"Testing ingestion: {os.path.basename(file_path)}")
    logger.info(f"{'='*80}")
    
    try:
        # Initialize services
        ingestion_service = DocumentIngestionService()
        clause_service = ClauseSegmentationService()
        
        # Ingest document
        logger.info("Step 1: Ingesting document...")
        document = ingestion_service.ingest_document(
            file_path=file_path,
            matter_id="test_matter_001",
            tenant_id="test_tenant"
        )
        
        # Display results
        logger.info(f"✅ Document ingested successfully!")
        logger.info(f"   Document ID: {document.id}")
        logger.info(f"   Title: {document.title}")
        logger.info(f"   Classified Type: {document.metadata.get('classified_type', 'unknown')}")
        logger.info(f"   Content Length: {len(document.content)} characters")
        logger.info(f"   Pages: {document.metadata.get('pages', 'unknown')}")
        logger.info(f"   Parsing Method: {document.metadata.get('parsing_method', 'unknown')}")
        
        if document.metadata.get('errors'):
            logger.warning(f"   Errors encountered: {len(document.metadata['errors'])}")
            for error in document.metadata['errors'][:3]:  # Show first 3 errors
                logger.warning(f"     - {error}")
        
        # Extract clauses
        logger.info("\nStep 2: Extracting clauses...")
        clauses = clause_service.extract_clauses(
            document_content=document.content,
            document_id=document.id
        )
        
        logger.info(f"✅ Extracted {len(clauses)} clauses")
        
        # Display clause summary
        clause_types = {}
        for clause in clauses:
            clause_type = clause.clause_type
            clause_types[clause_type] = clause_types.get(clause_type, 0) + 1
        
        logger.info("\nClause Summary:")
        for clause_type, count in sorted(clause_types.items()):
            logger.info(f"   {clause_type}: {count}")
        
        # Show sample clauses
        logger.info("\nSample Clauses:")
        for i, clause in enumerate(clauses[:3], 1):  # Show first 3 clauses
            logger.info(f"\n   Clause {i}:")
            logger.info(f"     ID: {clause.id}")
            logger.info(f"     Type: {clause.clause_type}")
            logger.info(f"     Title: {clause.title[:80]}...")
            logger.info(f"     Content Length: {len(clause.content)} characters")
            logger.info(f"     Pages: {clause.start_page}-{clause.end_page}")
        
        return document, clauses
        
    except FileNotFoundError as e:
        logger.error(f"❌ File not found: {e}")
        return None, None
    except Exception as e:
        logger.error(f"❌ Error ingesting document: {e}", exc_info=True)
        return None, None


def main():
    """Main test function"""
    logger.info("="*80)
    logger.info("Document Ingestion Service Test")
    logger.info("="*80)
    
    # Test files
    test_files = [
        "test_docs/2.FCSTONE GROUP, INC.,.pdf",
        "test_docs/3.Phytotherapeutix Holdings Ltd.pdf",
        "test_docs/5.CAI INTERNATIONAL, INC..pdf"
    ]
    
    results = []
    
    for file_path in test_files:
        full_path = os.path.join(project_root, file_path)
        
        if not os.path.exists(full_path):
            logger.warning(f"⚠️  File not found: {full_path}")
            continue
        
        document, clauses = test_document_ingestion(full_path)
        
        if document:
            results.append({
                "file": os.path.basename(file_path),
                "document": document,
                "clauses": clauses,
                "success": True
            })
        else:
            results.append({
                "file": os.path.basename(file_path),
                "success": False
            })
    
    # Summary
    logger.info(f"\n{'='*80}")
    logger.info("Test Summary")
    logger.info(f"{'='*80}")
    
    successful = sum(1 for r in results if r.get("success", False))
    logger.info(f"Successfully processed: {successful}/{len(results)} documents")
    
    for result in results:
        status = "✅" if result.get("success") else "❌"
        logger.info(f"{status} {result['file']}")
        
        if result.get("success"):
            doc = result["document"]
            clauses = result["clauses"]
            logger.info(f"   Type: {doc.metadata.get('classified_type', 'unknown')}")
            logger.info(f"   Clauses: {len(clauses)}")
    
    logger.info(f"\n{'='*80}")
    logger.info("Test completed!")
    logger.info(f"{'='*80}")


if __name__ == "__main__":
    main()

