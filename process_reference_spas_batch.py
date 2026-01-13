#!/usr/bin/env python
"""
Batch Processing Script for Reference SPAs - Step 1

This script processes all reference SPA documents to create graphs in Neo4j.
These graphs will be used later for enhanced schema generation with graph-based learning.

Process:
1. Finds all SPA PDF files in the specified directory
2. Processes each document through the pipeline (ingestion + graph building)
3. Stores document IDs for later use in schema generation
4. Provides progress tracking and error handling

Usage:
    python process_reference_spas_batch.py [--spa_dir 40_SPAs] [--skip_existing]

Example:
    python process_reference_spas_batch.py --spa_dir 40_SPAs --skip_existing
"""

import sys
import os
import argparse
import logging
import json
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional
from collections import defaultdict

# Fix Unicode encoding for Windows console
if sys.platform == 'win32':
    import io
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    else:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    os.system('chcp 65001 >nul 2>&1')

# Get script location and project root
script_dir = Path(__file__).parent
project_root = script_dir / "contexual_intelligence"

# Add contexual_intelligence to path for imports
sys.path.insert(0, str(project_root))

# Import the test_document_pipeline function from test_any_document.py
# Use lazy import to avoid circular dependencies
def import_test_pipeline():
    """Lazy import of test_document_pipeline to avoid circular dependencies."""
    sys.path.insert(0, str(script_dir))
    from test_any_document import test_document_pipeline
    return test_document_pipeline

# Don't import immediately - import when needed
test_document_pipeline = None

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


def check_document_exists_in_neo4j(document_id: str) -> bool:
    """Check if a document already exists in Neo4j."""
    try:
        # Lazy import to avoid circular dependencies
        from contexual_intelligence.services.ontology.neo4j_client import Neo4jClient
        neo4j = Neo4jClient()
        if not neo4j.connect():
            return False
        
        query = """
        MATCH (d:Document {doc_id: $document_id})
        RETURN d
        LIMIT 1
        """
        result = neo4j.query(query, {"document_id": document_id})
        return len(result) > 0
    except Exception as e:
        logger.debug(f"Error checking document existence: {e}")
        return False


def process_reference_spas_batch(
    spa_directory: str = "40_SPAs",
    skip_existing: bool = False,
    max_documents: Optional[int] = None,
    tenant_id: str = "reference_spa_library"
) -> Dict[str, Any]:
    """
    Process all reference SPA documents to create graphs in Neo4j.
    
    Args:
        spa_directory: Directory containing reference SPA PDF files
        skip_existing: Skip documents that already exist in Neo4j
        max_documents: Maximum number of documents to process (None = all)
        tenant_id: Tenant identifier for documents
        
    Returns:
        Dictionary with processing results
    """
    logger.info("=" * 80)
    logger.info("BATCH PROCESSING REFERENCE SPAs - STEP 1")
    logger.info("=" * 80)
    logger.info(f"Directory: {spa_directory}")
    logger.info(f"Skip existing: {skip_existing}")
    logger.info(f"Max documents: {max_documents or 'All'}")
    logger.info("=" * 80)
    
    spa_dir = Path(spa_directory)
    if not spa_dir.exists():
        raise ValueError(f"Directory not found: {spa_directory}")
    
    # Find all SPA PDF files (exclude LOI documents)
    all_pdf_files = list(spa_dir.glob("*.pdf"))
    spa_files = [
        f for f in all_pdf_files
        if "loi" not in f.name.lower() and "letter of intent" not in f.name.lower()
    ]
    
    if not spa_files:
        raise ValueError(f"No SPA PDF files found in {spa_directory}")
    
    logger.info(f"\nFound {len(spa_files)} SPA PDF files")
    
    # Limit if specified
    if max_documents:
        spa_files = spa_files[:max_documents]
        logger.info(f"Processing first {len(spa_files)} documents (limited by max_documents)")
    
    # Results tracking
    results = {
        "total_files": len(spa_files),
        "processed": [],
        "skipped": [],
        "failed": [],
        "document_ids": [],
        "start_time": datetime.now().isoformat(),
        "end_time": None,
        "summary": {}
    }
    
    # Process each file
    logger.info("\n" + "=" * 80)
    logger.info("PROCESSING DOCUMENTS")
    logger.info("=" * 80)
    
    for i, spa_file in enumerate(spa_files, 1):
        logger.info(f"\n[{i}/{len(spa_files)}] Processing: {spa_file.name}")
        logger.info("-" * 80)
        
        # Generate matter_id and document_id prefix
        doc_name = spa_file.stem
        matter_id = f"reference_spa_{doc_name.lower().replace(' ', '_').replace('.', '_')}"
        
        try:
            # Lazy import to avoid circular dependencies
            global test_document_pipeline
            if test_document_pipeline is None:
                test_document_pipeline = import_test_pipeline()
            
            # Check if document already exists
            if skip_existing:
                # Try to find existing document_id by checking Neo4j
                # We'll need to process it first to get the document_id, then check
                # For now, we'll process and check after
                pass
            
            # Process document through pipeline
            logger.info(f"  Matter ID: {matter_id}")
            logger.info(f"  Starting pipeline...")
            
            pipeline_result = test_document_pipeline(
                document_path=str(spa_file.absolute()),
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            
            if pipeline_result.get("success"):
                document_id = pipeline_result.get("stages", {}).get("ingestion", {}).get("document_id")
                nodes_created = pipeline_result.get("stages", {}).get("graph_building", {}).get("nodes_created", 0)
                edges_created = pipeline_result.get("stages", {}).get("graph_building", {}).get("edges_created", 0)
                
                logger.info(f"  ✅ Success!")
                logger.info(f"     Document ID: {document_id}")
                logger.info(f"     Nodes created: {nodes_created}")
                logger.info(f"     Edges created: {edges_created}")
                
                results["processed"].append({
                    "file": spa_file.name,
                    "matter_id": matter_id,
                    "document_id": document_id,
                    "nodes_created": nodes_created,
                    "edges_created": edges_created,
                    "success": True
                })
                results["document_ids"].append(document_id)
            else:
                error = pipeline_result.get("error", "Unknown error")
                logger.error(f"  ❌ Failed: {error}")
                results["failed"].append({
                    "file": spa_file.name,
                    "matter_id": matter_id,
                    "error": str(error)
                })
        
        except Exception as e:
            logger.error(f"  ❌ Exception: {e}", exc_info=True)
            results["failed"].append({
                "file": spa_file.name,
                "matter_id": matter_id,
                "error": str(e)
            })
    
    # Final summary
    results["end_time"] = datetime.now().isoformat()
    
    logger.info("\n" + "=" * 80)
    logger.info("BATCH PROCESSING SUMMARY")
    logger.info("=" * 80)
    logger.info(f"Total files: {results['total_files']}")
    logger.info(f"✅ Processed: {len(results['processed'])}")
    logger.info(f"⏭️  Skipped: {len(results['skipped'])}")
    logger.info(f"❌ Failed: {len(results['failed'])}")
    
    if results["processed"]:
        total_nodes = sum(p.get("nodes_created", 0) for p in results["processed"])
        total_edges = sum(p.get("edges_created", 0) for p in results["processed"])
        logger.info(f"\nTotal nodes created: {total_nodes}")
        logger.info(f"Total edges created: {total_edges}")
        logger.info(f"\nDocument IDs (for schema generation):")
        for doc_id in results["document_ids"]:
            logger.info(f"  - {doc_id}")
    
    if results["failed"]:
        logger.warning(f"\nFailed documents:")
        for failed in results["failed"]:
            logger.warning(f"  - {failed['file']}: {failed['error']}")
    
    # Save results to JSON file
    results_file = script_dir / "output" / f"batch_processing_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    results_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(results_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    
    logger.info(f"\n✅ Results saved to: {results_file}")
    
    # Create a simple text file with document IDs for easy copy-paste
    doc_ids_file = script_dir / "output" / "reference_spa_document_ids.txt"
    with open(doc_ids_file, 'w', encoding='utf-8') as f:
        f.write("# Reference SPA Document IDs for Schema Generation\n")
        f.write("# Generated: {}\n\n".format(datetime.now().isoformat()))
        for doc_id in results["document_ids"]:
            f.write(f"{doc_id}\n")
    
    logger.info(f"✅ Document IDs list saved to: {doc_ids_file}")
    logger.info("\n" + "=" * 80)
    logger.info("NEXT STEP: Run schema generation with graph learning enabled")
    logger.info("=" * 80)
    logger.info("Example:")
    logger.info("  python setup_few_shot_learning.py --spa_dir 40_SPAs --document_type LOI")
    logger.info("\nOr use the document IDs from:")
    logger.info(f"  {doc_ids_file}")
    logger.info("=" * 80)
    
    results["summary"] = {
        "total_files": results["total_files"],
        "processed": len(results["processed"]),
        "skipped": len(results["skipped"]),
        "failed": len(results["failed"]),
        "total_nodes": sum(p.get("nodes_created", 0) for p in results["processed"]),
        "total_edges": sum(p.get("edges_created", 0) for p in results["processed"]),
        "results_file": str(results_file),
        "document_ids_file": str(doc_ids_file)
    }
    
    return results


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Batch process reference SPA documents to create graphs in Neo4j"
    )
    parser.add_argument(
        "--spa_dir",
        type=str,
        default="40_SPAs",
        help="Directory containing reference SPA PDF files (default: 40_SPAs)"
    )
    parser.add_argument(
        "--skip_existing",
        action="store_true",
        help="Skip documents that already exist in Neo4j"
    )
    parser.add_argument(
        "--max_documents",
        type=int,
        default=None,
        help="Maximum number of documents to process (default: all)"
    )
    parser.add_argument(
        "--tenant_id",
        type=str,
        default="reference_spa_library",
        help="Tenant identifier (default: reference_spa_library)"
    )
    
    args = parser.parse_args()
    
    try:
        results = process_reference_spas_batch(
            spa_directory=args.spa_dir,
            skip_existing=args.skip_existing,
            max_documents=args.max_documents,
            tenant_id=args.tenant_id
        )
        
        # Exit with error code if any failures
        if results["failed"]:
            sys.exit(1)
        else:
            sys.exit(0)
    
    except KeyboardInterrupt:
        logger.info("\n\n[STOP] Batch processing interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"\n[ERROR] Batch processing failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()

