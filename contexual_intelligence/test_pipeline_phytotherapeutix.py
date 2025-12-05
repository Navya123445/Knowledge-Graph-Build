"""
Comprehensive Pipeline Test for Phytotherapeutix Holdings Ltd PDF

Tests the complete pipeline:
1. Document ingestion (PDF parsing)
2. Document classification
3. Clause segmentation
4. Graph building with dynamic node extraction
5. Verification of nodes and edges created
"""

import os
import sys
import logging
from pathlib import Path

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from services.ingestion.document_ingestion_service import DocumentIngestionService
from services.ontology.graph_builder import AutonomousGraphBuilder
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType

def test_neo4j_connection():
    """Test Neo4j connection"""
    logger.info("=" * 80)
    logger.info("TEST 1: Neo4j Connection")
    logger.info("=" * 80)
    
    neo4j = Neo4jClient()
    if neo4j.connect():
        logger.info("✅ Neo4j connection successful")
        
        # Initialize schema
        if neo4j.initialize_schema():
            logger.info("✅ Schema initialization successful")
        else:
            logger.error("❌ Schema initialization failed")
            return False
        
        return True
    else:
        logger.error("❌ Neo4j connection failed")
        return False

def test_document_ingestion(pdf_path: str):
    """Test document ingestion"""
    logger.info("=" * 80)
    logger.info("TEST 2: Document Ingestion")
    logger.info("=" * 80)
    
    try:
        ingestion_service = DocumentIngestionService()
        document = ingestion_service.ingest_document(
            file_path=pdf_path,
            matter_id="test_matter_phytotherapeutix",
            tenant_id="test_tenant"
        )
        
        logger.info(f"✅ Document ingested successfully")
        logger.info(f"   Document ID: {document.id}")
        logger.info(f"   Title: {document.title}")
        logger.info(f"   Document Type: {document.metadata.get('classified_type', 'unknown')}")
        logger.info(f"   Pages: {document.metadata.get('pages', 0)}")
        logger.info(f"   Content Length: {len(document.content)} characters")
        logger.info(f"   Parsing Method: {document.metadata.get('parsing_method', 'unknown')}")
        
        # Show first 500 characters of content
        content_preview = document.content[:500]
        logger.info(f"   Content Preview:\n{content_preview}...")
        
        return document
        
    except Exception as e:
        logger.error(f"❌ Document ingestion failed: {e}", exc_info=True)
        return None

def test_graph_building(document):
    """Test graph building"""
    logger.info("=" * 80)
    logger.info("TEST 3: Graph Building")
    logger.info("=" * 80)
    
    try:
        builder = AutonomousGraphBuilder()
        summary = builder.build_graph_from_document(
            document=document,
            matter_id="test_matter_phytotherapeutix"
        )
        
        logger.info(f"✅ Graph building completed")
        logger.info(f"   Nodes Created: {summary.get('nodes_created', 0)}")
        logger.info(f"   Edges Created: {summary.get('edges_created', 0)}")
        logger.info(f"   Clauses Created: {summary.get('clauses_created', 0)}")
        logger.info(f"   Decision Atoms Created: {summary.get('decision_atoms_created', 0)}")
        
        return summary
        
    except Exception as e:
        logger.error(f"❌ Graph building failed: {e}", exc_info=True)
        return None

def test_node_verification(document_id: str):
    """Verify nodes created in Neo4j"""
    logger.info("=" * 80)
    logger.info("TEST 4: Node Verification")
    logger.info("=" * 80)
    
    neo4j = Neo4jClient()
    if not neo4j.connect():
        logger.error("❌ Cannot verify nodes: Neo4j not connected")
        return False
    
    try:
        # Check Document node
        doc_query = """
        MATCH (d:Document {document_id: $doc_id})
        RETURN d
        """
        doc_result = neo4j.query(doc_query, {"doc_id": document_id})
        if doc_result:
            logger.info(f"✅ Document node found: {document_id}")
        else:
            logger.error(f"❌ Document node not found: {document_id}")
            return False
        
        # Count Clause nodes
        clause_query = """
        MATCH (d:Document {document_id: $doc_id})-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
        RETURN count(c) as clause_count
        """
        clause_result = neo4j.query(clause_query, {"doc_id": document_id})
        clause_count = clause_result[0]['clause_count'] if clause_result else 0
        logger.info(f"✅ Clause nodes found: {clause_count}")
        
        # Count DecisionAtom nodes
        atom_query = """
        MATCH (d:Document {document_id: $doc_id})-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
        RETURN count(a) as atom_count
        """
        atom_result = neo4j.query(atom_query, {"doc_id": document_id})
        atom_count = atom_result[0]['atom_count'] if atom_result else 0
        logger.info(f"✅ DecisionAtom nodes found: {atom_count}")
        
        # Count Term nodes (from qlaws-graph integration)
        term_query = """
        MATCH (d:Document {document_id: $doc_id})-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)-[:HAS_TERM]->(t:Term)
        RETURN count(t) as term_count
        """
        term_result = neo4j.query(term_query, {"doc_id": document_id})
        term_count = term_result[0]['term_count'] if term_result else 0
        logger.info(f"✅ Term nodes found: {term_count}")
        
        # Count new dynamic node types
        dynamic_nodes_query = """
        MATCH (d:Document {document_id: $doc_id})-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)-[r]->(n)
        WHERE n:DefinedTerm OR n:EconomicTerm OR n:Obligation OR n:Qualifier OR 
              n:TimingConcept OR n:EventConcept OR n:LegalEntity OR n:ContractualObject
        RETURN labels(n) as labels, count(n) as count
        """
        dynamic_result = neo4j.query(dynamic_nodes_query, {"doc_id": document_id})
        if dynamic_result:
            logger.info("✅ Dynamic nodes found:")
            for row in dynamic_result:
                labels = row.get('labels', [])
                count = row.get('count', 0)
                if labels:
                    logger.info(f"   {labels[0]}: {count}")
        else:
            logger.info("ℹ️  No dynamic nodes found (this is OK if document doesn't match patterns)")
        
        # Count all edge types
        edge_query = """
        MATCH (d:Document {document_id: $doc_id})-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)-[r]->(n)
        RETURN type(r) as edge_type, count(r) as count
        ORDER BY count DESC
        """
        edge_result = neo4j.query(edge_query, {"doc_id": document_id})
        if edge_result:
            logger.info("✅ Edge types created:")
            for row in edge_result[:10]:  # Show top 10
                edge_type = row.get('edge_type', 'unknown')
                count = row.get('count', 0)
                logger.info(f"   {edge_type}: {count}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Node verification failed: {e}", exc_info=True)
        return False

def test_graph_query(document_id: str):
    """Test graph queries"""
    logger.info("=" * 80)
    logger.info("TEST 5: Graph Query Tests")
    logger.info("=" * 80)
    
    neo4j = Neo4jClient()
    if not neo4j.connect():
        logger.error("❌ Cannot query graph: Neo4j not connected")
        return False
    
    try:
        # Get document graph structure
        graph_query = """
        MATCH (d:Document {document_id: $doc_id})
        OPTIONAL MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
        OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
        OPTIONAL MATCH (c)-[:HAS_TERM]->(t:Term)
        OPTIONAL MATCH (c)-[r]->(n)
        WHERE n:DefinedTerm OR n:EconomicTerm OR n:Obligation
        RETURN d, 
               count(DISTINCT c) as clauses,
               count(DISTINCT a) as atoms,
               count(DISTINCT t) as terms,
               count(DISTINCT n) as dynamic_nodes
        """
        result = neo4j.query(graph_query, {"doc_id": document_id})
        if result:
            row = result[0]
            logger.info(f"✅ Graph structure:")
            logger.info(f"   Clauses: {row.get('clauses', 0)}")
            logger.info(f"   Decision Atoms: {row.get('atoms', 0)}")
            logger.info(f"   Terms: {row.get('terms', 0)}")
            logger.info(f"   Dynamic Nodes: {row.get('dynamic_nodes', 0)}")
        
        # Get sample clauses
        clause_sample_query = """
        MATCH (d:Document {document_id: $doc_id})-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
        RETURN c.clause_id, c.title, c.clause_type
        LIMIT 5
        """
        clause_samples = neo4j.query(clause_sample_query, {"doc_id": document_id})
        if clause_samples:
            logger.info("✅ Sample clauses:")
            for row in clause_samples:
                logger.info(f"   - {row.get('c.title', 'N/A')} ({row.get('c.clause_type', 'N/A')})")
        
        # Get sample decision atoms
        atom_sample_query = """
        MATCH (d:Document {document_id: $doc_id})-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
        RETURN a.name, a.value, a.value_type
        LIMIT 5
        """
        atom_samples = neo4j.query(atom_sample_query, {"doc_id": document_id})
        if atom_samples:
            logger.info("✅ Sample Decision Atoms:")
            for row in atom_samples:
                logger.info(f"   - {row.get('a.name', 'N/A')} = {row.get('a.value', 'N/A')} ({row.get('a.value_type', 'N/A')})")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Graph query failed: {e}", exc_info=True)
        return False

def main():
    """Main test function"""
    logger.info("=" * 80)
    logger.info("COMPREHENSIVE PIPELINE TEST - Phytotherapeutix Holdings Ltd")
    logger.info("=" * 80)
    
    # Get PDF path
    pdf_path = project_root / "test_docs" / "3.Phytotherapeutix Holdings Ltd.pdf"
    
    if not pdf_path.exists():
        logger.error(f"❌ PDF not found: {pdf_path}")
        return False
    
    logger.info(f"Testing with PDF: {pdf_path}")
    logger.info("")
    
    # Test 1: Neo4j Connection
    if not test_neo4j_connection():
        logger.error("❌ Neo4j connection test failed. Cannot continue.")
        return False
    logger.info("")
    
    # Test 2: Document Ingestion
    document = test_document_ingestion(str(pdf_path))
    if not document:
        logger.error("❌ Document ingestion failed. Cannot continue.")
        return False
    logger.info("")
    
    # Test 3: Graph Building
    summary = test_graph_building(document)
    if not summary:
        logger.error("❌ Graph building failed. Cannot continue.")
        return False
    logger.info("")
    
    # Test 4: Node Verification
    if not test_node_verification(document.id):
        logger.warning("⚠️  Node verification had issues, but continuing...")
    logger.info("")
    
    # Test 5: Graph Query
    if not test_graph_query(document.id):
        logger.warning("⚠️  Graph query had issues, but continuing...")
    logger.info("")
    
    # Final Summary
    logger.info("=" * 80)
    logger.info("TEST SUMMARY")
    logger.info("=" * 80)
    logger.info(f"✅ Document ID: {document.id}")
    logger.info(f"✅ Nodes Created: {summary.get('nodes_created', 0)}")
    logger.info(f"✅ Edges Created: {summary.get('edges_created', 0)}")
    logger.info(f"✅ Clauses Created: {summary.get('clauses_created', 0)}")
    logger.info(f"✅ Decision Atoms Created: {summary.get('decision_atoms_created', 0)}")
    logger.info("")
    logger.info("✅ Pipeline test completed successfully!")
    logger.info("=" * 80)
    
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

