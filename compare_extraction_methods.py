"""
Schema vs Generic Extraction Comparison Script

Compares extraction quality with and without schema-guided extraction.
Runs the same document through both methods and provides side-by-side comparison.

The script automatically detects LOI documents and uses the LOI extraction schema (v1.0)
which was generated from 36 reference SPAs with 16 entity types and 38 relationships.

Usage:
    python compare_extraction_methods.py --document_path test_docs/LOI_document.pdf
    python compare_extraction_methods.py --document_path test_docs/LOI_document.pdf --matter_id test_matter_001
"""

import argparse
import logging
import sys
import os
from pathlib import Path
from typing import Dict, Any, List
from datetime import datetime
import json

# Add project root to path
project_root = Path(__file__).parent
contexual_intelligence_path = project_root / "contexual_intelligence"
sys.path.insert(0, str(contexual_intelligence_path))

# Change to contexual_intelligence directory for imports
original_cwd = os.getcwd()
os.chdir(str(contexual_intelligence_path))

try:
    from contexual_intelligence.services.ingestion.document_ingestion_service import DocumentIngestionService
    from contexual_intelligence.services.ontology.graph_builder import AutonomousGraphBuilder
    from contexual_intelligence.services.ontology.neo4j_client import Neo4jClient
    from contexual_intelligence.services.evaluation.validation_checker import ValidationChecker
    from contexual_intelligence.services.ontology.ontology_service import OntologyService
    from contexual_intelligence.config.ontology_schema import NodeType
    
    # Import CSV export functionality
    import sys as sys_module
    sys_module.path.insert(0, str(project_root))
    from export_graph_to_csv import export_graph_to_reference_format
finally:
    os.chdir(original_cwd)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


def count_nodes_by_type(neo4j_client: Neo4jClient, document_id: str) -> Dict[str, int]:
    """Count nodes by type for a document"""
    node_counts = {}
    
    # Get all node types from schema
    node_types = [
        "DecisionAtom", "Party", "EconomicTerm", "DefinedTerm", "Obligation",
        "ConditionPrecedent", "Clause", "Document", "Matter",
        "CAP", "BASKET", "SURVIVAL_PERIOD", "TimingConcept", "EventConcept",
        "Consideration", "RepresentationsWarranties", "Covenants", "IndemnityLimitations"
    ]
    
    for node_type in node_types:
        query = f"""
        MATCH (n:{node_type})
        WHERE n.document_id = $document_id
        RETURN count(n) as count
        """
        try:
            result = neo4j_client.query(query, {"document_id": document_id})
            if result:
                count = result[0].get("count", 0)
                if count > 0:
                    node_counts[node_type] = count
        except Exception as e:
            logger.debug(f"Error counting {node_type}: {e}")
    
    return node_counts


def get_extraction_summary(neo4j_client: Neo4jClient, document_id: str, matter_id: str) -> Dict[str, Any]:
    """Get extraction summary for a document"""
    summary = {
        "node_counts": count_nodes_by_type(neo4j_client, document_id),
        "total_nodes": 0,
        "decision_atoms": [],
        "parties": [],
        "economic_terms": [],
        "key_entities": {}
    }
    
    # Get Decision Atoms
    query = """
    MATCH (da:DecisionAtom)
    WHERE da.document_id = $document_id
    RETURN da.name as name, da.value as value, da.confidence_score as confidence
    ORDER BY da.name
    """
    try:
        results = neo4j_client.query(query, {"document_id": document_id})
        summary["decision_atoms"] = [{"name": r["name"], "value": r["value"], "confidence": r.get("confidence", 0.0)} for r in results]
    except Exception as e:
        logger.warning(f"Error getting decision atoms: {e}")
    
    # Get Parties
    query = """
    MATCH (p:Party)
    WHERE p.document_id = $document_id
    RETURN p.name as name, p.party_type as party_type
    """
    try:
        results = neo4j_client.query(query, {"document_id": document_id})
        summary["parties"] = [{"name": r["name"], "type": r.get("party_type", "unknown")} for r in results]
    except Exception as e:
        logger.warning(f"Error getting parties: {e}")
    
    # Get Economic Terms
    query = """
    MATCH (et:EconomicTerm)
    WHERE et.document_id = $document_id
    RETURN et.name as name, et.value as value, et.currency as currency
    """
    try:
        results = neo4j_client.query(query, {"document_id": document_id})
        summary["economic_terms"] = [{"name": r["name"], "value": r.get("value"), "currency": r.get("currency")} for r in results]
    except Exception as e:
        logger.warning(f"Error getting economic terms: {e}")
    
    # Calculate total nodes
    summary["total_nodes"] = sum(summary["node_counts"].values())
    
    # Extract key entities
    summary["key_entities"] = {
        "purchase_price": next((et for et in summary["economic_terms"] if "price" in et["name"].lower()), None),
        "buyer": next((p for p in summary["parties"] if p["type"] == "buyer"), None),
        "seller": next((p for p in summary["parties"] if p["type"] == "seller"), None),
        "closing_date": next((da for da in summary["decision_atoms"] if "closing" in da["name"].lower() and "date" in da["name"].lower()), None)
    }
    
    return summary


def compare_extraction_methods(
    document_path: str,
    matter_id: str = "comparison_test",
    tenant_id: str = "default"
) -> Dict[str, Any]:
    """
    Compare extraction with and without schema-guided extraction.
    
    Args:
        document_path: Path to document file
        matter_id: Matter ID for test
        tenant_id: Tenant ID
    
    Returns:
        Comparison results dictionary
    """
    logger.info("=" * 80)
    logger.info("EXTRACTION METHODS COMPARISON")
    logger.info("=" * 80)
    
    # Initialize services
    ingestion_service = DocumentIngestionService()
    neo4j = Neo4jClient()
    ontology_service = OntologyService(neo4j_client=neo4j)
    validation_checker = ValidationChecker(ontology_service=ontology_service)
    
    # Ingest document
    logger.info(f"\nIngesting document: {document_path}")
    document = ingestion_service.ingest_document(
        file_path=document_path,
        matter_id=matter_id,
        tenant_id=tenant_id
    )
    logger.info(f"Document ingested: {document.id}")
    
    # Get document type (check multiple possible attributes)
    document_type = getattr(document, 'document_type', None) or getattr(document, 'type', None)
    if hasattr(document, 'metadata') and isinstance(document.metadata, dict):
        document_type = document.metadata.get('document_type') or document_type
    
    # Detect LOI documents from filename or content
    if not document_type:
        doc_path_lower = document_path.lower()
        if 'loi' in doc_path_lower or 'letter of intent' in doc_path_lower:
            document_type = "LOI"
        elif 'spa' in doc_path_lower or 'purchase agreement' in doc_path_lower:
            document_type = "SPA"
        else:
            # Try to detect from content
            if hasattr(document, 'content') and document.content:
                content_lower = document.content[:500].lower()
                if 'letter of intent' in content_lower or 'loi' in content_lower:
                    document_type = "LOI"
                elif 'stock purchase agreement' in content_lower or 'purchase agreement' in content_lower:
                    document_type = "SPA"
    
    # Default to LOI if still not determined (since we're testing LOI documents)
    if not document_type:
        document_type = "LOI"
        logger.info("Document type not detected, defaulting to LOI")
    
    logger.info(f"Detected document type: {document_type}")
    
    results = {
        "document_id": document.id,
        "document_type": document_type,
        "with_schema": {},
        "without_schema": {},
        "comparison": {}
    }
    
    # ========== RUN 1: WITH SCHEMA ==========
    logger.info("\n" + "=" * 80)
    logger.info("RUN 1: EXTRACTION WITH SCHEMA-GUIDED EXTRACTION")
    logger.info("=" * 80)
    
    # Set environment variable for schema-guided extraction
    os.environ['USE_SCHEMA_GUIDED_EXTRACTION'] = 'true'
    
    # Check if schema is available for this document type
    try:
        from contexual_intelligence.services.learning.schema_service import SchemaService
        schema_service = SchemaService()
        latest_schema = schema_service.get_latest_schema(document_type=document_type)
        if latest_schema:
            logger.info(f"✓ Using schema: {latest_schema.schema_version} for {document_type}")
            logger.info(f"  - Entity types: {len(latest_schema.entity_types)}")
            logger.info(f"  - Relationships: {len(latest_schema.relationships)}")
            logger.info(f"  - Schema file: loi_extraction_schema_v{latest_schema.schema_version}.json")
        else:
            logger.warning(f"⚠ No schema found for {document_type}, schema-guided extraction may fall back to generic extraction")
    except Exception as e:
        logger.warning(f"⚠ Could not check schema availability: {e}")
    
    # Create a new matter_id for this run
    matter_id_with_schema = f"{matter_id}_with_schema"
    
    # Build graph with schema
    graph_builder = AutonomousGraphBuilder()
    summary_with_schema = graph_builder.build_graph_from_document(
        document=document,
        matter_id=matter_id_with_schema
    )
    
    # Get extraction summary
    extraction_with_schema = get_extraction_summary(neo4j, document.id, matter_id_with_schema)
    
    # Get completeness metrics
    completeness_with_schema = validation_checker.check_completeness(
        matter_id=matter_id_with_schema,
        document_type=document_type,
        tenant_id=tenant_id
    )
    
    results["with_schema"] = {
        "summary": summary_with_schema,
        "extraction": extraction_with_schema,
        "completeness": completeness_with_schema,
        "nodes_created": summary_with_schema.get("nodes_created", 0),
        "edges_created": summary_with_schema.get("edges_created", 0),
        "decision_atoms_count": len(extraction_with_schema["decision_atoms"]),
        "parties_count": len(extraction_with_schema["parties"]),
        "economic_terms_count": len(extraction_with_schema["economic_terms"]),
        "total_nodes": extraction_with_schema["total_nodes"],
        "completeness_percentage": completeness_with_schema.get("completeness", 0.0) * 100,
        "schema_extraction": summary_with_schema.get("schema_extraction", {}),
        "matter_id": matter_id_with_schema
    }
    
    logger.info(f"\n✓ With Schema Results:")
    logger.info(f"  - Nodes created: {results['with_schema']['nodes_created']}")
    logger.info(f"  - Decision Atoms: {results['with_schema']['decision_atoms_count']}")
    logger.info(f"  - Parties: {results['with_schema']['parties_count']}")
    logger.info(f"  - Economic Terms: {results['with_schema']['economic_terms_count']}")
    logger.info(f"  - Completeness: {results['with_schema']['completeness_percentage']:.1f}%")
    
    # Log schema extraction details if available
    schema_extraction = results['with_schema'].get('schema_extraction', {})
    if schema_extraction:
        logger.info(f"  - Schema-guided entities extracted: {schema_extraction.get('entities_extracted', 0)}")
        logger.info(f"  - Schema-guided nodes created: {schema_extraction.get('nodes_created', 0)}")
        logger.info(f"  - Schema version used: {schema_extraction.get('schema_version', 'unknown')}")
    
    # ========== EXPORT CSV FOR WITH SCHEMA TEST ==========
    logger.info("\n" + "-" * 80)
    logger.info("EXPORTING CSV FILES FOR 'WITH SCHEMA' TEST")
    logger.info("-" * 80)
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir_with_schema = project_root / "output" / f"comparison_with_schema_{timestamp}"
        output_dir_with_schema.mkdir(parents=True, exist_ok=True)
        
        csv_export_result = export_graph_to_reference_format(
            matter_id=matter_id_with_schema,
            document_id=document.id,
            output_dir=str(output_dir_with_schema)
        )
        
        if csv_export_result:
            # Rename files to include "with_schema" label
            nodes_file_with = output_dir_with_schema / "nodes_with_schema.csv"
            edges_file_with = output_dir_with_schema / "edges_with_schema.csv"
            
            # Rename the exported files
            original_nodes = Path(csv_export_result.get("nodes", ""))
            original_edges = Path(csv_export_result.get("edges", ""))
            
            if original_nodes.exists():
                original_nodes.rename(nodes_file_with)
                logger.info(f"✓ Nodes CSV exported: {nodes_file_with}")
            if original_edges.exists():
                original_edges.rename(edges_file_with)
                logger.info(f"✓ Edges CSV exported: {edges_file_with}")
            
            results["with_schema"]["csv_files"] = {
                "nodes": str(nodes_file_with),
                "edges": str(edges_file_with)
            }
        else:
            logger.warning("Failed to export CSV files for 'with schema' test")
    except Exception as e:
        logger.warning(f"Error exporting CSV for 'with schema' test: {e}")
        import traceback
        traceback.print_exc()
    
    # ========== RUN 2: WITHOUT SCHEMA ==========
    logger.info("\n" + "=" * 80)
    logger.info("RUN 2: EXTRACTION WITHOUT SCHEMA (GENERIC EXTRACTION)")
    logger.info("=" * 80)
    
    # Disable schema-guided extraction
    os.environ['USE_SCHEMA_GUIDED_EXTRACTION'] = 'false'
    
    # Create a new matter_id for this run
    matter_id_without_schema = f"{matter_id}_without_schema"
    
    # Rebuild graph builder to pick up the new setting
    graph_builder = AutonomousGraphBuilder()
    summary_without_schema = graph_builder.build_graph_from_document(
        document=document,
        matter_id=matter_id_without_schema
    )
    
    # Get extraction summary
    extraction_without_schema = get_extraction_summary(neo4j, document.id, matter_id_without_schema)
    
    # Get completeness metrics
    completeness_without_schema = validation_checker.check_completeness(
        matter_id=matter_id_without_schema,
        document_type=document_type,
        tenant_id=tenant_id
    )
    
    results["without_schema"] = {
        "summary": summary_without_schema,
        "extraction": extraction_without_schema,
        "completeness": completeness_without_schema,
        "nodes_created": summary_without_schema.get("nodes_created", 0),
        "edges_created": summary_without_schema.get("edges_created", 0),
        "decision_atoms_count": len(extraction_without_schema["decision_atoms"]),
        "parties_count": len(extraction_without_schema["parties"]),
        "economic_terms_count": len(extraction_without_schema["economic_terms"]),
        "total_nodes": extraction_without_schema["total_nodes"],
        "completeness_percentage": completeness_without_schema.get("completeness", 0.0) * 100,
        "matter_id": matter_id_without_schema
    }
    
    logger.info(f"\n✓ Without Schema Results:")
    logger.info(f"  - Nodes created: {results['without_schema']['nodes_created']}")
    logger.info(f"  - Decision Atoms: {results['without_schema']['decision_atoms_count']}")
    logger.info(f"  - Parties: {results['without_schema']['parties_count']}")
    logger.info(f"  - Economic Terms: {results['without_schema']['economic_terms_count']}")
    logger.info(f"  - Completeness: {results['without_schema']['completeness_percentage']:.1f}%")
    
    # ========== EXPORT CSV FOR WITHOUT SCHEMA TEST ==========
    logger.info("\n" + "-" * 80)
    logger.info("EXPORTING CSV FILES FOR 'WITHOUT SCHEMA' TEST")
    logger.info("-" * 80)
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir_without_schema = project_root / "output" / f"comparison_without_schema_{timestamp}"
        output_dir_without_schema.mkdir(parents=True, exist_ok=True)
        
        csv_export_result = export_graph_to_reference_format(
            matter_id=matter_id_without_schema,
            document_id=document.id,
            output_dir=str(output_dir_without_schema)
        )
        
        if csv_export_result:
            # Rename files to include "without_schema" label
            nodes_file_without = output_dir_without_schema / "nodes_without_schema.csv"
            edges_file_without = output_dir_without_schema / "edges_without_schema.csv"
            
            # Rename the exported files
            original_nodes = Path(csv_export_result.get("nodes", ""))
            original_edges = Path(csv_export_result.get("edges", ""))
            
            if original_nodes.exists():
                original_nodes.rename(nodes_file_without)
                logger.info(f"✓ Nodes CSV exported: {nodes_file_without}")
            if original_edges.exists():
                original_edges.rename(edges_file_without)
                logger.info(f"✓ Edges CSV exported: {edges_file_without}")
            
            results["without_schema"]["csv_files"] = {
                "nodes": str(nodes_file_without),
                "edges": str(edges_file_without)
            }
        else:
            logger.warning("Failed to export CSV files for 'without schema' test")
    except Exception as e:
        logger.warning(f"Error exporting CSV for 'without schema' test: {e}")
        import traceback
        traceback.print_exc()
    
    # ========== NEO4J GRAPH VISUALIZATION INFO ==========
    logger.info("\n" + "=" * 80)
    logger.info("NEO4J GRAPH VISUALIZATION")
    logger.info("=" * 80)
    logger.info("\nBoth graphs are now available in Neo4j for separate visualization.")
    logger.info("To view the graphs in Neo4j Browser (http://localhost:7474):")
    
    logger.info(f"\n1. WITH SCHEMA Graph:")
    logger.info(f"   Matter ID: {matter_id_with_schema}")
    logger.info(f"\n   Query to view all nodes:")
    logger.info(f"   MATCH (n) WHERE n.matter_id = '{matter_id_with_schema}'")
    logger.info(f"   RETURN n")
    logger.info(f"\n   Query to view all relationships:")
    logger.info(f"   MATCH (a)-[r]->(b) WHERE a.matter_id = '{matter_id_with_schema}' OR b.matter_id = '{matter_id_with_schema}'")
    logger.info(f"   RETURN a, r, b")
    logger.info(f"\n   Query to view full graph with relationships:")
    logger.info(f"   MATCH path = (a)-[r*]-(b) WHERE a.matter_id = '{matter_id_with_schema}' OR b.matter_id = '{matter_id_with_schema}'")
    logger.info(f"   RETURN path")
    logger.info(f"   LIMIT 500")
    
    logger.info(f"\n2. WITHOUT SCHEMA Graph:")
    logger.info(f"   Matter ID: {matter_id_without_schema}")
    logger.info(f"\n   Query to view all nodes:")
    logger.info(f"   MATCH (n) WHERE n.matter_id = '{matter_id_without_schema}'")
    logger.info(f"   RETURN n")
    logger.info(f"\n   Query to view all relationships:")
    logger.info(f"   MATCH (a)-[r]->(b) WHERE a.matter_id = '{matter_id_without_schema}' OR b.matter_id = '{matter_id_without_schema}'")
    logger.info(f"   RETURN a, r, b")
    logger.info(f"\n   Query to view full graph with relationships:")
    logger.info(f"   MATCH path = (a)-[r*]-(b) WHERE a.matter_id = '{matter_id_without_schema}' OR b.matter_id = '{matter_id_without_schema}'")
    logger.info(f"   RETURN path")
    logger.info(f"   LIMIT 500")
    
    logger.info(f"\n3. Compare both graphs side by side:")
    logger.info(f"   You can run both queries in separate Neo4j Browser tabs to compare the graphs visually.")
    
    # ========== COMPARISON ==========
    logger.info("\n" + "=" * 80)
    logger.info("COMPARISON RESULTS")
    logger.info("=" * 80)
    
    with_schema = results["with_schema"]
    without_schema = results["without_schema"]
    
    # Calculate differences
    node_diff = with_schema["nodes_created"] - without_schema["nodes_created"]
    node_improvement = (node_diff / without_schema["nodes_created"] * 100) if without_schema["nodes_created"] > 0 else 0.0
    
    da_diff = with_schema["decision_atoms_count"] - without_schema["decision_atoms_count"]
    da_improvement = (da_diff / without_schema["decision_atoms_count"] * 100) if without_schema["decision_atoms_count"] > 0 else 0.0
    
    completeness_diff = with_schema["completeness_percentage"] - without_schema["completeness_percentage"]
    completeness_improvement = (completeness_diff / without_schema["completeness_percentage"] * 100) if without_schema["completeness_percentage"] > 0 else 0.0
    
    results["comparison"] = {
        "nodes_created": {
            "with_schema": with_schema["nodes_created"],
            "without_schema": without_schema["nodes_created"],
            "difference": node_diff,
            "improvement_percent": node_improvement
        },
        "decision_atoms": {
            "with_schema": with_schema["decision_atoms_count"],
            "without_schema": without_schema["decision_atoms_count"],
            "difference": da_diff,
            "improvement_percent": da_improvement
        },
        "completeness": {
            "with_schema": with_schema["completeness_percentage"],
            "without_schema": without_schema["completeness_percentage"],
            "difference": completeness_diff,
            "improvement_percent": completeness_improvement
        },
        "parties": {
            "with_schema": with_schema["parties_count"],
            "without_schema": without_schema["parties_count"],
            "difference": with_schema["parties_count"] - without_schema["parties_count"]
        },
        "economic_terms": {
            "with_schema": with_schema["economic_terms_count"],
            "without_schema": without_schema["economic_terms_count"],
            "difference": with_schema["economic_terms_count"] - without_schema["economic_terms_count"]
        }
    }
    
    # Print comparison table
    logger.info("\n" + "-" * 80)
    logger.info("METRIC COMPARISON")
    logger.info("-" * 80)
    logger.info(f"{'Metric':<30} {'Without Schema':<20} {'With Schema':<20} {'Difference':<15} {'Improvement':<15}")
    logger.info("-" * 80)
    logger.info(f"{'Nodes Created':<30} {without_schema['nodes_created']:<20} {with_schema['nodes_created']:<20} {node_diff:+<15} {node_improvement:+.1f}%")
    logger.info(f"{'Decision Atoms':<30} {without_schema['decision_atoms_count']:<20} {with_schema['decision_atoms_count']:<20} {da_diff:+<15} {da_improvement:+.1f}%")
    logger.info(f"{'Parties':<30} {without_schema['parties_count']:<20} {with_schema['parties_count']:<20} {with_schema['parties_count'] - without_schema['parties_count']:+<15}")
    logger.info(f"{'Economic Terms':<30} {without_schema['economic_terms_count']:<20} {with_schema['economic_terms_count']:<20} {with_schema['economic_terms_count'] - without_schema['economic_terms_count']:+<15}")
    logger.info(f"{'Completeness %':<30} {without_schema['completeness_percentage']:.1f}%{'':<15} {with_schema['completeness_percentage']:.1f}%{'':<15} {completeness_diff:+.1f}%{'':<10} {completeness_improvement:+.1f}%")
    logger.info("-" * 80)
    
    # Key entities comparison
    logger.info("\n" + "-" * 80)
    logger.info("KEY ENTITIES COMPARISON")
    logger.info("-" * 80)
    
    key_entities_with = with_schema["extraction"]["key_entities"]
    key_entities_without = without_schema["extraction"]["key_entities"]
    
    logger.info(f"\nPurchase Price:")
    logger.info(f"  Without Schema: {key_entities_without.get('purchase_price', 'Not found')}")
    logger.info(f"  With Schema:    {key_entities_with.get('purchase_price', 'Not found')}")
    
    logger.info(f"\nBuyer:")
    logger.info(f"  Without Schema: {key_entities_without.get('buyer', 'Not found')}")
    logger.info(f"  With Schema:    {key_entities_with.get('buyer', 'Not found')}")
    
    logger.info(f"\nSeller:")
    logger.info(f"  Without Schema: {key_entities_without.get('seller', 'Not found')}")
    logger.info(f"  With Schema:    {key_entities_with.get('seller', 'Not found')}")
    
    logger.info(f"\nClosing Date:")
    logger.info(f"  Without Schema: {key_entities_without.get('closing_date', 'Not found')}")
    logger.info(f"  With Schema:    {key_entities_with.get('closing_date', 'Not found')}")
    
    # Schema Information
    logger.info("\n" + "=" * 80)
    logger.info("SCHEMA INFORMATION")
    logger.info("=" * 80)
    
    try:
        from contexual_intelligence.services.learning.schema_service import SchemaService
        schema_service = SchemaService()
        latest_schema = schema_service.get_latest_schema(document_type=document_type)
        if latest_schema:
            logger.info(f"Schema Used: {latest_schema.schema_version}")
            logger.info(f"Document Type: {latest_schema.document_type}")
            logger.info(f"Entity Types: {len(latest_schema.entity_types)}")
            logger.info(f"Relationships: {len(latest_schema.relationships)}")
            logger.info(f"Reference SPAs: {latest_schema.metadata.get('reference_spa_count', 'unknown')}")
            logger.info(f"Purpose: {latest_schema.metadata.get('purpose', 'unknown')}")
        else:
            logger.warning("No schema was available for this document type")
    except Exception as e:
        logger.warning(f"Could not retrieve schema information: {e}")
    
    # Verdict
    logger.info("\n" + "=" * 80)
    logger.info("VERDICT")
    logger.info("=" * 80)
    
    if completeness_improvement > 0:
        logger.info(f"✓ Schema-guided extraction shows {completeness_improvement:.1f}% improvement in completeness")
        logger.info("  RECOMMENDATION: Use schema-guided extraction")
    elif completeness_improvement < -5:
        logger.warning(f"⚠ Schema-guided extraction shows {abs(completeness_improvement):.1f}% decrease in completeness")
        logger.warning("  RECOMMENDATION: Review schema or disable schema-guided extraction")
    else:
        logger.info("≈ Schema-guided extraction shows similar results to generic extraction")
        logger.info("  RECOMMENDATION: Either method is acceptable, schema may improve with more reference SPAs")
    
    # Save results to file
    output_file = project_root / f"extraction_comparison_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False, default=str)
    
    logger.info(f"\n✓ Detailed results saved to: {output_file}")
    
    # Summary of all generated files
    logger.info("\n" + "=" * 80)
    logger.info("GENERATED FILES SUMMARY")
    logger.info("=" * 80)
    logger.info(f"\n1. Comparison JSON: {output_file}")
    if results["with_schema"].get("csv_files"):
        logger.info(f"\n2. WITH SCHEMA CSV Files:")
        logger.info(f"   - Nodes: {results['with_schema']['csv_files']['nodes']}")
        logger.info(f"   - Edges: {results['with_schema']['csv_files']['edges']}")
    if results["without_schema"].get("csv_files"):
        logger.info(f"\n3. WITHOUT SCHEMA CSV Files:")
        logger.info(f"   - Nodes: {results['without_schema']['csv_files']['nodes']}")
        logger.info(f"   - Edges: {results['without_schema']['csv_files']['edges']}")
    
    return results


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Compare extraction methods with and without schema"
    )
    parser.add_argument(
        "--document_path",
        type=str,
        required=True,
        help="Path to document file to test"
    )
    parser.add_argument(
        "--matter_id",
        type=str,
        default="comparison_test",
        help="Matter ID for test (default: comparison_test)"
    )
    
    args = parser.parse_args()
    
    try:
        results = compare_extraction_methods(
            document_path=args.document_path,
            matter_id=args.matter_id
        )
        
        logger.info("\n" + "=" * 80)
        logger.info("COMPARISON COMPLETE")
        logger.info("=" * 80)
        
        return 0
        
    except Exception as e:
        logger.error(f"\n✗ Comparison failed: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())

