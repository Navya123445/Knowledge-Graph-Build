"""
Script to analyze Neo4j graph connectivity and identify disconnected components.
"""
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root / "contexual_intelligence"))

from services.ontology.neo4j_client import Neo4jClient
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def analyze_graph_connectivity():
    """Analyze the graph structure and identify disconnected components."""
    client = Neo4jClient()
    
    if not client.connect():
        logger.error("Failed to connect to Neo4j")
        return
    
    try:
        print("=" * 80)
        print("GRAPH CONNECTIVITY ANALYSIS")
        print("=" * 80)
        
        # 1. Get all node types and counts
        print("\n1. NODE TYPE DISTRIBUTION:")
        print("-" * 80)
        query = """
        MATCH (n)
        RETURN labels(n)[0] as node_type, count(n) as count
        ORDER BY count DESC
        """
        results = client.query(query)
        for record in results:
            print(f"   {record['node_type']:30} {record['count']:>6} nodes")
        
        # 2. Get all relationship types and counts
        print("\n2. RELATIONSHIP TYPE DISTRIBUTION:")
        print("-" * 80)
        query = """
        MATCH ()-[r]->()
        RETURN type(r) as rel_type, count(r) as count
        ORDER BY count DESC
        """
        results = client.query(query)
        for record in results:
            print(f"   {record['rel_type']:30} {record['count']:>6} relationships")
        
        # 3. Find disconnected components using connected components algorithm
        print("\n3. CONNECTED COMPONENTS ANALYSIS:")
        print("-" * 80)
        query = """
        CALL gds.graph.project(
            'connectivity-graph',
            '*',
            '*'
        )
        YIELD graphName, nodeCount, relationshipCount
        RETURN graphName, nodeCount, relationshipCount
        """
        try:
            results = client.query(query)
            if results:
                print("   Graph projected successfully")
        except Exception as e:
            logger.warning(f"   GDS not available, using alternative method: {e}")
        
        # Alternative: Find components by checking reachability from Matter nodes
        print("\n4. COMPONENT ANALYSIS (from Matter nodes):")
        print("-" * 80)
        query = """
        MATCH (m:Matter)
        WITH m
        CALL {
            WITH m
            MATCH path = (m)-[*..10]-(connected)
            RETURN count(DISTINCT connected) as reachable_nodes
        }
        RETURN m.matter_id as matter_id, m.name as name, reachable_nodes
        ORDER BY reachable_nodes DESC
        """
        results = client.query(query)
        for record in results:
            print(f"   Matter: {record['matter_id']}")
            print(f"   Name: {record['name']}")
            print(f"   Reachable nodes: {record['reachable_nodes']}")
            print()
        
        # 5. Find isolated nodes (nodes with no relationships)
        print("\n5. ISOLATED NODES (no relationships):")
        print("-" * 80)
        query = """
        MATCH (n)
        WHERE NOT (n)--()
        RETURN labels(n)[0] as node_type, count(n) as count
        ORDER BY count DESC
        """
        results = client.query(query)
        isolated_count = 0
        for record in results:
            count = record['count']
            isolated_count += count
            if count > 0:
                print(f"   {record['node_type']:30} {count:>6} isolated nodes")
        if isolated_count == 0:
            print("   ✅ No isolated nodes found")
        
        # 6. Find nodes not connected to Matter
        print("\n6. NODES NOT CONNECTED TO ANY MATTER:")
        print("-" * 80)
        query = """
        MATCH (n)
        WHERE NOT (n)-[*..10]-(:Matter)
        RETURN labels(n)[0] as node_type, count(n) as count
        ORDER BY count DESC
        LIMIT 20
        """
        results = client.query(query)
        disconnected_count = 0
        for record in results:
            count = record['count']
            disconnected_count += count
            if count > 0:
                print(f"   {record['node_type']:30} {count:>6} nodes")
        if disconnected_count == 0:
            print("   ✅ All nodes are connected to Matter nodes")
        
        # 7. Find nodes not connected to Document
        print("\n7. NODES NOT CONNECTED TO ANY DOCUMENT:")
        print("-" * 80)
        query = """
        MATCH (n)
        WHERE NOT (n)-[*..10]-(:Document)
        RETURN labels(n)[0] as node_type, count(n) as count
        ORDER BY count DESC
        LIMIT 20
        """
        results = client.query(query)
        disconnected_count = 0
        for record in results:
            count = record['count']
            disconnected_count += count
            if count > 0:
                print(f"   {record['node_type']:30} {count:>6} nodes")
        if disconnected_count == 0:
            print("   ✅ All nodes are connected to Document nodes")
        
        # 8. Find nodes not connected to Clause
        print("\n8. NODES NOT CONNECTED TO ANY CLAUSE:")
        print("-" * 80)
        query = """
        MATCH (n)
        WHERE NOT (n)-[*..10]-(:Clause)
        AND NOT n:Clause
        AND NOT n:Document
        AND NOT n:Matter
        RETURN labels(n)[0] as node_type, count(n) as count
        ORDER BY count DESC
        LIMIT 20
        """
        results = client.query(query)
        disconnected_count = 0
        for record in results:
            count = record['count']
            disconnected_count += count
            if count > 0:
                print(f"   {record['node_type']:30} {count:>6} nodes")
        if disconnected_count == 0:
            print("   ✅ All ontology nodes are connected to Clause nodes")
        
        # 9. Sample disconnected nodes
        print("\n9. SAMPLE DISCONNECTED ONTOLOGY NODES:")
        print("-" * 80)
        query = """
        MATCH (n)
        WHERE NOT (n)-[*..10]-(:Clause)
        AND NOT n:Clause
        AND NOT n:Document
        AND NOT n:Matter
        AND NOT n:DecisionAtom
        RETURN labels(n)[0] as node_type, n.name as name, n.id as id
        LIMIT 10
        """
        results = client.query(query)
        sample_count = 0
        for record in results:
            sample_count += 1
            print(f"   {record['node_type']:20} | {str(record.get('name', 'N/A'))[:50]:50} | {record.get('id', 'N/A')[:30]}")
        if sample_count == 0:
            print("   ✅ No disconnected ontology nodes found")
        
        # 10. Check relationship patterns for extracted nodes
        print("\n10. RELATIONSHIP PATTERNS FOR EXTRACTED NODES:")
        print("-" * 80)
        query = """
        MATCH (n)-[r]->(m)
        WHERE NOT n:Clause AND NOT n:Document AND NOT n:Matter AND NOT n:DecisionAtom
        AND NOT m:Clause AND NOT m:Document AND NOT m:Matter AND NOT m:DecisionAtom
        RETURN type(r) as rel_type, labels(n)[0] as source_type, labels(m)[0] as target_type, count(r) as count
        ORDER BY count DESC
        LIMIT 15
        """
        results = client.query(query)
        for record in results:
            print(f"   {record['rel_type']:25} | {record['source_type']:20} -> {record['target_type']:20} | {record['count']:>6}")
        
        # 11. Check if extracted nodes have relationships to Clauses
        print("\n11. EXTRACTED NODES -> CLAUSE RELATIONSHIPS:")
        print("-" * 80)
        query = """
        MATCH (n)-[r]->(c:Clause)
        WHERE NOT n:Clause AND NOT n:Document AND NOT n:Matter AND NOT n:DecisionAtom
        RETURN type(r) as rel_type, labels(n)[0] as source_type, count(r) as count
        ORDER BY count DESC
        """
        results = client.query(query)
        total_clause_rels = 0
        for record in results:
            count = record['count']
            total_clause_rels += count
            print(f"   {record['rel_type']:25} | {record['source_type']:20} -> Clause | {count:>6}")
        if total_clause_rels == 0:
            print("   ⚠️  WARNING: No relationships from extracted nodes to Clauses!")
        
        # 12. Check if extracted nodes have relationships to Documents
        print("\n12. EXTRACTED NODES -> DOCUMENT RELATIONSHIPS:")
        print("-" * 80)
        query = """
        MATCH (n)-[r]->(d:Document)
        WHERE NOT n:Clause AND NOT n:Document AND NOT n:Matter AND NOT n:DecisionAtom
        RETURN type(r) as rel_type, labels(n)[0] as source_type, count(r) as count
        ORDER BY count DESC
        """
        results = client.query(query)
        total_doc_rels = 0
        for record in results:
            count = record['count']
            total_doc_rels += count
            print(f"   {record['rel_type']:25} | {record['source_type']:20} -> Document | {count:>6}")
        if total_doc_rels == 0:
            print("   ⚠️  WARNING: No relationships from extracted nodes to Documents!")
        
        print("\n" + "=" * 80)
        print("ANALYSIS COMPLETE")
        print("=" * 80)
        
    finally:
        client.close()


if __name__ == "__main__":
    analyze_graph_connectivity()





