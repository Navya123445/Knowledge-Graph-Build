"""
Full end-to-end test of qlaws-graph integration
Tests actual Neo4j operations
"""

from services.ontology import Neo4jClient, QLawsGraphAdapter
from config.settings import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD
import sys

def test_connection():
    """Test basic connection"""
    print("=" * 60)
    print("TEST 1: Neo4j Connection")
    print("=" * 60)
    try:
        client = Neo4jClient()
        if client.test_connection():
            print("✓ Connected to Neo4j successfully")
            return True
        else:
            print("✗ Connection failed")
            return False
    except Exception as e:
        print(f"✗ Connection error: {e}")
        return False

def test_schema_initialization():
    """Test schema initialization"""
    print("\n" + "=" * 60)
    print("TEST 2: Schema Initialization")
    print("=" * 60)
    try:
        client = Neo4jClient()
        if client.initialize_schema():
            print("✓ Schema initialized successfully")
            return True
        else:
            print("✗ Schema initialization failed")
            return False
    except Exception as e:
        print(f"✗ Schema error: {e}")
        return False

def test_create_document():
    """Test creating a document"""
    print("\n" + "=" * 60)
    print("TEST 3: Create Document (qlaws-graph method)")
    print("=" * 60)
    try:
        client = Neo4jClient()
        doc = client.create_document_with_terms(
            doc_id="TEST-DOC-001",
            title="Test Document",
            client="Test Client"
        )
        if doc:
            print(f"✓ Document created: {doc.get('doc_id', 'N/A')}")
            return True
        else:
            print("✗ Document creation failed")
            return False
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

def test_add_clause_with_terms():
    """Test adding clause with terms"""
    print("\n" + "=" * 60)
    print("TEST 4: Add Clause with Terms")
    print("=" * 60)
    try:
        client = Neo4jClient()
        terms = [
            {"name": "Confidential Information", "definition": "All non-public information"},
            {"name": "Purchase Price", "definition": "The total consideration"}
        ]
        result = client.add_clause_with_terms(
            doc_id="TEST-DOC-001",
            clause_id="TEST-CLAUSE-001",
            text="This clause defines Confidential Information and Purchase Price terms.",
            clause_type="Definitions",
            terms=terms
        )
        if result:
            print(f"✓ Clause added with {len(terms)} terms")
            return True
        else:
            print("✗ Clause addition failed")
            return False
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

def test_get_document_graph():
    """Test retrieving document graph"""
    print("\n" + "=" * 60)
    print("TEST 5: Get Document Graph")
    print("=" * 60)
    try:
        client = Neo4jClient()
        graph = client.get_document_graph("TEST-DOC-001")
        if graph:
            print(f"✓ Retrieved graph with {len(graph)} records")
            # Count clauses and terms
            clauses = sum(1 for r in graph if r.get('c'))
            terms = sum(1 for r in graph if r.get('t'))
            print(f"  - Documents: 1")
            print(f"  - Clauses: {clauses}")
            print(f"  - Terms: {terms}")
            return True
        else:
            print("✗ Graph retrieval failed")
            return False
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

def test_adapter():
    """Test QLawsGraphAdapter"""
    print("\n" + "=" * 60)
    print("TEST 6: QLawsGraphAdapter")
    print("=" * 60)
    try:
        adapter = QLawsGraphAdapter()
        
        # Test get_clauses_for_document
        clauses = adapter.get_clauses_for_document("TEST-DOC-001")
        print(f"✓ Retrieved {len(clauses)} clause(s) via adapter")
        
        # Test get_terms_for_clause
        if clauses:
            terms = adapter.get_terms_for_clause(clauses[0].get('clause_id', 'TEST-CLAUSE-001'))
            print(f"✓ Retrieved {len(terms)} term(s) via adapter")
        
        return True
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

def cleanup_test_data():
    """Clean up test data"""
    print("\n" + "=" * 60)
    print("CLEANUP: Removing Test Data")
    print("=" * 60)
    try:
        client = Neo4jClient()
        query = """
        MATCH (d:Document {doc_id: 'TEST-DOC-001'})
        DETACH DELETE d
        """
        client.query(query)
        print("✓ Test data cleaned up")
    except Exception as e:
        print(f"⚠ Cleanup warning: {e}")

def main():
    """Run all tests"""
    print("\n" + "=" * 60)
    print("FULL QLAWS-GRAPH INTEGRATION TEST")
    print("=" * 60)
    print("\nTesting actual Neo4j operations...\n")
    
    tests = [
        test_connection,
        test_schema_initialization,
        test_create_document,
        test_add_clause_with_terms,
        test_get_document_graph,
        test_adapter,
    ]
    
    results = []
    for test in tests:
        try:
            result = test()
            results.append(result)
        except Exception as e:
            print(f"\n✗ Test {test.__name__} crashed: {e}")
            import traceback
            traceback.print_exc()
            results.append(False)
    
    # Cleanup
    cleanup_test_data()
    
    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    passed = sum(results)
    total = len(results)
    print(f"\nPassed: {passed}/{total}")
    
    if passed == total:
        print("\n✅ ALL TESTS PASSED!")
        print("\n🎉 QLaws-Graph integration is fully working!")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())

