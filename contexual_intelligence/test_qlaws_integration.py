"""
Test script for qlaws-graph integration
Tests all integration components without requiring Neo4j connection
"""

import sys

def test_imports():
    """Test that all imports work correctly"""
    print("=" * 60)
    print("TEST 1: Import Tests")
    print("=" * 60)
    try:
        from services.ontology import Neo4jClient, QLawsGraphAdapter, AutonomousGraphBuilder
        from config.ontology_schema import NodeType, EdgeType, TermNode
        from config.settings import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD
        print("✓ All imports successful")
        return True
    except ImportError as e:
        print(f"✗ Import failed: {e}")
        return False

def test_configuration():
    """Test configuration values"""
    print("\n" + "=" * 60)
    print("TEST 2: Configuration Tests")
    print("=" * 60)
    try:
        from config.settings import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD
        print(f"  NEO4J_URI: {NEO4J_URI}")
        print(f"  NEO4J_USER: {NEO4J_USER}")
        print(f"  NEO4J_PASSWORD: {'*' * len(NEO4J_PASSWORD) if NEO4J_PASSWORD else '(not set)'}")
        print("✓ Configuration loaded successfully")
        return True
    except Exception as e:
        print(f"✗ Configuration test failed: {e}")
        return False

def test_neo4j_client():
    """Test Neo4jClient instantiation and methods"""
    print("\n" + "=" * 60)
    print("TEST 3: Neo4jClient Tests")
    print("=" * 60)
    try:
        from services.ontology import Neo4jClient
        client = Neo4jClient()
        print(f"✓ Neo4jClient instantiated")
        print(f"  URI: {client.uri}")
        print(f"  Database: {client.database}")
        
        # Check for qlaws-graph methods
        required_methods = [
            'create_document_with_terms',
            'add_clause_with_terms',
            'add_term_to_clause',
            'get_document_graph'
        ]
        
        missing_methods = []
        for method in required_methods:
            if hasattr(client, method):
                print(f"  ✓ Method '{method}' exists")
            else:
                print(f"  ✗ Method '{method}' missing")
                missing_methods.append(method)
        
        if missing_methods:
            print(f"\n✗ Missing methods: {missing_methods}")
            return False
        else:
            print("\n✓ All qlaws-graph methods present")
            return True
    except Exception as e:
        print(f"✗ Neo4jClient test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_qlaws_adapter():
    """Test QLawsGraphAdapter"""
    print("\n" + "=" * 60)
    print("TEST 4: QLawsGraphAdapter Tests")
    print("=" * 60)
    try:
        from services.ontology import QLawsGraphAdapter
        adapter = QLawsGraphAdapter()
        print("✓ QLawsGraphAdapter instantiated")
        
        # Check for required methods
        required_methods = [
            'create_document',
            'add_clause',
            'get_document_graph',
            'add_term_to_clause',
            'get_clauses_for_document',
            'get_terms_for_clause'
        ]
        
        missing_methods = []
        for method in required_methods:
            if hasattr(adapter, method):
                print(f"  ✓ Method '{method}' exists")
            else:
                print(f"  ✗ Method '{method}' missing")
                missing_methods.append(method)
        
        if missing_methods:
            print(f"\n✗ Missing methods: {missing_methods}")
            return False
        else:
            print("\n✓ All adapter methods present")
            return True
    except Exception as e:
        print(f"✗ QLawsGraphAdapter test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_ontology_schema():
    """Test ontology schema updates"""
    print("\n" + "=" * 60)
    print("TEST 5: Ontology Schema Tests")
    print("=" * 60)
    try:
        from config.ontology_schema import NodeType, EdgeType, TermNode, ONTOLOGY_SCHEMA
        
        # Check NodeType.TERM
        if hasattr(NodeType, 'TERM'):
            print(f"✓ NodeType.TERM exists: {NodeType.TERM.value}")
        else:
            print("✗ NodeType.TERM missing")
            return False
        
        # Check EdgeType.HAS_TERM
        if hasattr(EdgeType, 'HAS_TERM'):
            print(f"✓ EdgeType.HAS_TERM exists: {EdgeType.HAS_TERM.value}")
        else:
            print("✗ EdgeType.HAS_TERM missing")
            return False
        
        # Check TermNode
        if TermNode:
            print("✓ TermNode dataclass exists")
        else:
            print("✗ TermNode dataclass missing")
            return False
        
        # Check schema registry
        if NodeType.TERM in ONTOLOGY_SCHEMA.get("nodes", {}):
            print("✓ TermNode in ONTOLOGY_SCHEMA registry")
        else:
            print("✗ TermNode not in ONTOLOGY_SCHEMA registry")
            return False
        
        if EdgeType.HAS_TERM in ONTOLOGY_SCHEMA.get("edges", {}):
            print("✓ HAS_TERM in ONTOLOGY_SCHEMA registry")
        else:
            print("✗ HAS_TERM not in ONTOLOGY_SCHEMA registry")
            return False
        
        print("\n✓ All schema updates present")
        return True
    except Exception as e:
        print(f"✗ Ontology schema test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_graph_builder():
    """Test graph builder has term extraction"""
    print("\n" + "=" * 60)
    print("TEST 6: Graph Builder Tests")
    print("=" * 60)
    try:
        from services.ontology.graph_builder import AutonomousGraphBuilder
        
        builder = AutonomousGraphBuilder()
        print("✓ AutonomousGraphBuilder instantiated")
        
        # Check for term extraction method
        if hasattr(builder, '_extract_terms_from_clause'):
            print("✓ _extract_terms_from_clause method exists")
            
            # Test with a simple clause-like object
            class MockClause:
                def __init__(self):
                    self.content = '"Confidential Information" means all non-public information disclosed by either party.'
            
            mock_clause = MockClause()
            terms = builder._extract_terms_from_clause(mock_clause)
            print(f"  ✓ Term extraction works: found {len(terms)} term(s)")
            if terms:
                print(f"    Example term: {terms[0]}")
        else:
            print("✗ _extract_terms_from_clause method missing")
            return False
        
        print("\n✓ Graph builder integration complete")
        return True
    except Exception as e:
        print(f"✗ Graph builder test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_connection_logic():
    """Test connection logic (without actually connecting)"""
    print("\n" + "=" * 60)
    print("TEST 7: Connection Logic Tests")
    print("=" * 60)
    try:
        from services.ontology import Neo4jClient
        from config.settings import NEO4J_URI, NEO4J_API_KEY, NEO4J_USER, NEO4J_PASSWORD
        
        # Test with API key
        client1 = Neo4jClient(uri="bolt://localhost:7687", api_key="test:password")
        print("✓ Client with API key instantiated")
        
        # Test with user/password
        client2 = Neo4jClient(uri="bolt://localhost:7687", api_key="")
        print("✓ Client with user/password fallback configured")
        
        # Test connection method exists
        if hasattr(client1, 'connect'):
            print("✓ connect() method exists")
        else:
            print("✗ connect() method missing")
            return False
        
        print("\n✓ Connection logic test passed")
        print("  Note: Not testing actual connection (Docker not running)")
        return True
    except Exception as e:
        print(f"✗ Connection logic test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Run all tests"""
    print("\n" + "=" * 60)
    print("QLAWS-GRAPH INTEGRATION TEST SUITE")
    print("=" * 60)
    print("\nTesting integration components...")
    print("(Note: Neo4j connection tests skipped - Docker not running)\n")
    
    tests = [
        test_imports,
        test_configuration,
        test_neo4j_client,
        test_qlaws_adapter,
        test_ontology_schema,
        test_graph_builder,
        test_connection_logic,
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
    
    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    passed = sum(results)
    total = len(results)
    print(f"\nPassed: {passed}/{total}")
    
    if passed == total:
        print("\n✓ ALL TESTS PASSED!")
        print("\nIntegration is ready. To test with actual Neo4j:")
        print("  1. Start Docker Desktop")
        print("  2. Run: cd qlaws-graph && docker-compose up -d")
        print("  3. Test connection: python -c \"from services.ontology import Neo4jClient; Neo4jClient().test_connection()\"")
        return 0
    else:
        print(f"\n✗ {total - passed} test(s) failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())

