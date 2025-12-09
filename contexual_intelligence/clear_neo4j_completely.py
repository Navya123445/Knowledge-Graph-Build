"""
Clear Neo4j Database Script

Clears the Neo4j database completely or selectively by matter_id.

Usage:
    python clear_neo4j_completely.py              # Clear entire database
    python clear_neo4j_completely.py <matter_id>  # Clear specific matter data
"""

import sys
from services.ontology.neo4j_client import Neo4jClient

def clear_all():
    """Clear entire Neo4j database"""
    print("\n" + "="*100)
    print("CLEARING NEO4J DATABASE COMPLETELY")
    print("="*100)
    
    client = Neo4jClient()
    client.connect()
    
    # Clear everything
    print("\n[Step 1] Deleting all nodes and relationships...")
    print("-"*100)
    
    clear_query = """
    MATCH (n)
    DETACH DELETE n
    """
    
    try:
        result = client.query(clear_query)
        print("✓ All nodes and relationships deleted")
    except Exception as e:
        print(f"✗ Error during cleanup: {e}")
        client.close()
        return False
    
    # Verify database is empty
    print("\n[Step 2] Verifying database is empty...")
    print("-"*100)
    
    count_query = """
    MATCH (n)
    RETURN count(n) as total_nodes
    """
    
    try:
        result = client.query(count_query)
        node_count = result[0]["total_nodes"] if result else 0
        print(f"✓ Database cleared: {node_count} nodes remaining")
        
        if node_count > 0:
            print(f"⚠️  Warning: {node_count} nodes still exist")
        else:
            print("✅ Database is completely empty")
    except Exception as e:
        print(f"✗ Error verifying: {e}")
        client.close()
        return False
    
    client.close()
    print("\n" + "="*100)
    print("DATABASE CLEARED")
    print("="*100)
    return True

def clear_matter(matter_id: str):
    """Clear specific matter data from Neo4j"""
    print("\n" + "="*100)
    print(f"CLEARING MATTER DATA: {matter_id}")
    print("="*100)
    
    client = Neo4jClient()
    client.connect()
    
    # Check if matter exists
    print(f"\n[Step 1] Checking if matter '{matter_id}' exists...")
    print("-"*100)
    
    check_query = """
    MATCH (m:Matter {matter_id: $matter_id})
    RETURN m.matter_id as matter_id, m.name as name
    """
    
    try:
        result = client.query(check_query, {"matter_id": matter_id})
        if not result:
            print(f"✗ Matter '{matter_id}' not found in database")
            client.close()
            return False
        matter_name = result[0].get("name", matter_id)
        print(f"✓ Found matter: {matter_name}")
    except Exception as e:
        print(f"✗ Error checking matter: {e}")
        client.close()
        return False
    
    # Count nodes before deletion
    count_before_query = """
    MATCH (m:Matter {matter_id: $matter_id})
    OPTIONAL MATCH (m)-[*]-(related)
    RETURN count(DISTINCT related) + count(DISTINCT m) as total_nodes
    """
    
    try:
        result = client.query(count_before_query, {"matter_id": matter_id})
        count_before = result[0]["total_nodes"] if result else 0
        print(f"\n[Step 2] Found {count_before} nodes related to matter '{matter_id}'")
    except Exception as e:
        print(f"⚠️  Warning: Could not count nodes: {e}")
        count_before = 0
    
    # Delete matter and all related nodes
    print(f"\n[Step 3] Deleting matter '{matter_id}' and all related data...")
    print("-"*100)
    
    delete_query = """
    MATCH (m:Matter {matter_id: $matter_id})
    OPTIONAL MATCH (m)-[*]-(related)
    DETACH DELETE m, related
    """
    
    try:
        result = client.query(delete_query, {"matter_id": matter_id})
        print(f"✓ Matter '{matter_id}' and related data deleted")
    except Exception as e:
        print(f"✗ Error during deletion: {e}")
        client.close()
        return False
    
    # Verify deletion
    print(f"\n[Step 4] Verifying deletion...")
    print("-"*100)
    
    verify_query = """
    MATCH (m:Matter {matter_id: $matter_id})
    RETURN count(m) as remaining
    """
    
    try:
        result = client.query(verify_query, {"matter_id": matter_id})
        remaining = result[0]["remaining"] if result else 0
        
        if remaining == 0:
            print(f"✅ Matter '{matter_id}' successfully deleted")
            print(f"   ({count_before} nodes removed)")
        else:
            print(f"⚠️  Warning: {remaining} matter node(s) still exist")
    except Exception as e:
        print(f"✗ Error verifying: {e}")
        client.close()
        return False
    
    client.close()
    print("\n" + "="*100)
    print(f"MATTER '{matter_id}' CLEARED")
    print("="*100)
    return True

def main():
    """Main function"""
    if len(sys.argv) > 1:
        matter_id = sys.argv[1]
        success = clear_matter(matter_id)
        sys.exit(0 if success else 1)
    else:
        print("\n⚠️  WARNING: This will delete ALL data in Neo4j!")
        response = input("Are you sure you want to continue? (yes/no): ")
        if response.lower() in ['yes', 'y']:
            success = clear_all()
            sys.exit(0 if success else 1)
        else:
            print("Operation cancelled.")
            sys.exit(0)

if __name__ == "__main__":
    main()

