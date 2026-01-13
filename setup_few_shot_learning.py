"""
Few-Shot Learning Setup Script

This script processes reference SPA documents and sets up the few-shot learning system:
1. Uploads reference SPAs to the reference document library
2. Analyzes each SPA for structure and patterns
3. Performs backward mapping (LOI → SPA content)
4. Generates extraction schemas from all reference SPAs
5. Validates schemas against hold-out documents

Usage:
    python setup_few_shot_learning.py --spa_dir test_docs/ --document_type SPA
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import List, Optional

# Add project root to path
project_root = Path(__file__).parent
contexual_intelligence_path = project_root / "contexual_intelligence"
sys.path.insert(0, str(contexual_intelligence_path))

# Change to contexual_intelligence directory for imports
import os
original_cwd = os.getcwd()
os.chdir(str(contexual_intelligence_path))

try:
    # Import using the standard pattern used throughout the codebase
    from services.learning.reference_document_service import ReferenceDocumentService
    from services.learning.spa_analysis_service import SPAAnalysisService
    from services.learning.schema_service import SchemaService
    from services.ingestion.document_ingestion_service import DocumentIngestionService
finally:
    # Restore original directory
    os.chdir(original_cwd)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


def setup_few_shot_learning(
    spa_directory: str = "40_SPAs",
    document_type: str = "LOI",
    holdout_count: int = 4,
    use_graph_learning: bool = True,
    use_existing_document_ids: Optional[List[str]] = None
) -> dict:
    """
    Set up few-shot learning system from reference SPA documents.
    
    This generates an LOI extraction schema that maps LOI content → SPA entities.
    The schema learns from reference SPAs what entities are needed, then uses
    backward mapping to determine where to extract them from LOI documents.
    
    Args:
        spa_directory: Directory containing reference SPA PDF files (for learning)
        document_type: Document type for extraction schema (default: "LOI" - schema extracts from LOI)
        holdout_count: Number of SPAs to hold out for validation (default: 2)
    
    Returns:
        Dictionary with setup results
    """
    logger.info("=" * 80)
    logger.info("FEW-SHOT LEARNING SETUP")
    logger.info("=" * 80)
    
    # Initialize services
    reference_service = ReferenceDocumentService()
    spa_analysis_service = SPAAnalysisService(repository=reference_service)
    schema_service = SchemaService(
        spa_analysis_service=spa_analysis_service,
        repository=reference_service
    )
    ingestion_service = DocumentIngestionService()
    
    spa_dir = Path(spa_directory)
    if not spa_dir.exists():
        raise ValueError(f"Directory not found: {spa_directory}")
    
    # Step 1: Find all SPA PDF files (exclude LOI documents)
    logger.info("\n" + "=" * 80)
    logger.info("STEP 1: Finding Reference SPA Documents")
    logger.info("=" * 80)
    
    all_pdf_files = list(spa_dir.glob("*.pdf"))
    
    # Filter out LOI documents - only include numbered SPAs and actual SPA files
    # Exclude files with "LOI" in the name (case-insensitive)
    spa_files = [
        f for f in all_pdf_files 
        if "loi" not in f.name.lower() and "letter of intent" not in f.name.lower()
    ]
    
    excluded_files = [f for f in all_pdf_files if f not in spa_files]
    
    if not spa_files:
        raise ValueError(f"No SPA PDF files found in {spa_directory} (after filtering out LOI documents)")
    
    logger.info(f"Found {len(spa_files)} SPA PDF files (excluded {len(excluded_files)} LOI/non-SPA files):")
    for spa_file in spa_files:
        logger.info(f"  ✓ {spa_file.name}")
    
    if excluded_files:
        logger.info(f"\nExcluded files (not used for few-shot learning):")
        for excluded_file in excluded_files:
            logger.info(f"  ✗ {excluded_file.name}")
    
    # Step 2: Upload reference SPAs (or use existing document IDs)
    logger.info("\n" + "=" * 80)
    logger.info("STEP 2: Preparing Reference SPA Documents")
    logger.info("=" * 80)
    
    uploaded_docs = []
    
    # If existing document IDs provided, use them directly (skip upload)
    if use_existing_document_ids:
        logger.info(f"Using {len(use_existing_document_ids)} existing document IDs from batch processing")
        logger.info("Skipping document upload - using graphs already in Neo4j")
        uploaded_docs = use_existing_document_ids
    else:
        # Upload documents to reference service
        logger.info("Uploading documents to reference service...")
        for spa_file in spa_files:
            try:
                logger.info(f"Uploading: {spa_file.name}")
            
                # Ingest document first to get document_id
                # For reference documents, we'll use a special matter_id
                matter_id = "reference_spa_library"
                
                # Read file content
                with open(spa_file, 'rb') as f:
                    file_content = f.read()
                
                # Upload to reference document service
                ref_doc = reference_service.upload_reference_document(
                    file_path=str(spa_file),
                    document_type=document_type,
                    metadata={
                        "title": spa_file.stem,
                        "source_file": str(spa_file),
                        "file_size": len(file_content),
                        "uploaded_for": "few_shot_learning"
                    }
                )
                
                uploaded_docs.append(ref_doc.document_id)
                logger.info(f"  ✓ Uploaded as document_id: {ref_doc.document_id}")
                
            except Exception as e:
                logger.error(f"  ✗ Error uploading {spa_file.name}: {e}")
                continue
        
        if not uploaded_docs:
            raise ValueError("No documents were successfully uploaded")
        
        logger.info(f"\n✓ Successfully uploaded {len(uploaded_docs)} reference SPAs")
    
    # Step 3: Analyze each SPA
    logger.info("\n" + "=" * 80)
    logger.info("STEP 3: Analyzing Reference SPAs")
    logger.info("=" * 80)
    
    analyses = []
    mappings = []
    
    for doc_id in uploaded_docs:
        try:
            logger.info(f"\nAnalyzing SPA: {doc_id}")
            
            # Analyze SPA structure
            analysis = spa_analysis_service.analyze_spa(doc_id)
            analyses.append(analysis)
            logger.info(f"  ✓ Analyzed: {len(analysis.sections)} sections, {len(analysis.patterns)} patterns")
            
            # Perform backward mapping
            logger.info(f"  Performing backward mapping (LOI → SPA)...")
            mapping = spa_analysis_service.map_loi_to_spa(doc_id)
            mappings.append(mapping)
            logger.info(f"  ✓ Mapped: {mapping.coverage:.1%} coverage, {len(mapping.mappings)} section mappings")
            
        except Exception as e:
            logger.error(f"  ✗ Error analyzing {doc_id}: {e}", exc_info=True)
            continue
    
    logger.info(f"\n✓ Successfully analyzed {len(analyses)} SPAs")
    
    # Step 4: Generate extraction schema
    logger.info("\n" + "=" * 80)
    logger.info("STEP 4: Generating Extraction Schema")
    logger.info("=" * 80)
    
    # Split into training and holdout sets
    training_docs = uploaded_docs[:-holdout_count] if len(uploaded_docs) > holdout_count else uploaded_docs
    holdout_docs = uploaded_docs[-holdout_count:] if len(uploaded_docs) > holdout_count else []
    
    logger.info(f"Using {len(training_docs)} SPAs for schema generation")
    if holdout_docs:
        logger.info(f"Reserving {len(holdout_docs)} SPAs for validation")
    
    try:
        # Log learning method
        if use_graph_learning:
            logger.info("Using enhanced graph-based few-shot learning")
            logger.info("  (This will fetch graphs from Neo4j and learn relationships from actual graph outputs)")
        else:
            logger.info("Using traditional LLM-based learning (graph learning disabled)")
        
        schema = schema_service.generate_schema(
            reference_spa_ids=training_docs,
            document_type=document_type,
            use_graph_learning=use_graph_learning
        )
        
        # Save schema
        schema_service.save_schema(schema)
        logger.info(f"\n✓ Schema generated and saved:")
        logger.info(f"  - Version: {schema.schema_version}")
        logger.info(f"  - Entity Types: {len(schema.entity_types)}")
        logger.info(f"  - Relationships: {len(schema.relationships)}")
        logger.info(f"  - Storage: {schema_service.storage_path}")
        
    except Exception as e:
        logger.error(f"✗ Error generating schema: {e}", exc_info=True)
        raise
    
    # Step 5: Validate schema against holdout SPAs
    if holdout_docs:
        logger.info("\n" + "=" * 80)
        logger.info("STEP 5: Validating Schema Against Holdout SPAs")
        logger.info("=" * 80)
        
        try:
            validation_result = schema_service.validate_schema(
                schema=schema,
                holdout_spa_ids=holdout_docs
            )
            
            logger.info(f"\n✓ Schema Validation Results:")
            logger.info(f"  - Coverage: {validation_result.get('coverage', 0):.1%}")
            logger.info(f"  - Entity Coverage: {validation_result.get('entity_coverage', 0):.1%}")
            logger.info(f"  - Relationship Coverage: {validation_result.get('relationship_coverage', 0):.1%}")
            
            if validation_result.get('coverage', 0) >= 0.90:
                logger.info("  ✓ Schema meets 90%+ coverage target!")
            else:
                logger.warning(f"  ⚠ Schema coverage ({validation_result.get('coverage', 0):.1%}) below 90% target")
            
        except Exception as e:
            logger.warning(f"✗ Error validating schema: {e}")
            logger.warning("  Continuing despite validation error...")
    
    # Summary
    logger.info("\n" + "=" * 80)
    logger.info("SETUP COMPLETE")
    logger.info("=" * 80)
    logger.info(f"✓ Reference SPAs uploaded: {len(uploaded_docs)}")
    logger.info(f"✓ SPAs analyzed: {len(analyses)}")
    logger.info(f"✓ Backward mappings created: {len(mappings)}")
    logger.info(f"✓ Extraction schema generated: {schema.schema_version}")
    logger.info(f"\nSchema is now available for schema-guided extraction!")
    logger.info(f"To use it, ensure SchemaGuidedExtractor is enabled in graph_builder.py")
    
    return {
        "uploaded_documents": len(uploaded_docs),
        "analyzed_count": len(analyses),
        "mappings_count": len(mappings),
        "schema_version": schema.schema_version,
        "entity_types": len(schema.entity_types),
        "relationships": len(schema.relationships),
        "validation_coverage": validation_result.get('coverage', 0) if holdout_docs else None
    }


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Set up few-shot learning from reference SPA documents"
    )
    parser.add_argument(
        "--spa_dir",
        type=str,
        default="40_SPAs",
        help="Directory containing reference SPA PDF files (default: 40_SPAs)"
    )
    parser.add_argument(
        "--document_type",
        type=str,
        default="LOI",
        help="Document type for extraction schema (default: LOI - schema extracts from LOI documents)"
    )
    parser.add_argument(
        "--holdout",
        type=int,
        default=4,
        help="Number of SPAs to hold out for validation (default: 4)"
    )
    parser.add_argument(
        "--use-graph-learning",
        dest="use_graph_learning",
        action="store_true",
        default=True,
        help="Use graph-based few-shot learning (default: True)"
    )
    parser.add_argument(
        "--no-graph-learning",
        dest="use_graph_learning",
        action="store_false",
        help="Disable graph-based few-shot learning (use traditional method)"
    )
    parser.add_argument(
        "--use-existing-doc-ids",
        type=str,
        default=None,
        help="Path to file with existing document IDs (one per line) from batch processing. If provided, skips document upload and uses graphs already in Neo4j."
    )
    
    args = parser.parse_args()
    
    # Load existing document IDs if provided
    existing_doc_ids = None
    if args.use_existing_doc_ids:
        doc_ids_path = Path(args.use_existing_doc_ids)
        if doc_ids_path.exists():
            with open(doc_ids_path, 'r') as f:
                existing_doc_ids = [line.strip() for line in f if line.strip() and not line.strip().startswith('#')]
            logger.info(f"Loaded {len(existing_doc_ids)} document IDs from {doc_ids_path}")
        else:
            logger.warning(f"Document IDs file not found: {doc_ids_path}")
    
    try:
        results = setup_few_shot_learning(
            spa_directory=args.spa_dir,
            document_type=args.document_type,
            holdout_count=args.holdout,
            use_graph_learning=args.use_graph_learning,
            use_existing_document_ids=existing_doc_ids
        )
        
        logger.info("\n" + "=" * 80)
        logger.info("SUCCESS")
        logger.info("=" * 80)
        logger.info("Few-shot learning setup completed successfully!")
        logger.info(f"Results: {results}")
        
        return 0
        
    except Exception as e:
        logger.error(f"\n✗ Setup failed: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())

