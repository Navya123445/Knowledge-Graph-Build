"""
Simple script to clear all nodes and relationships from Neo4j database.

Usage:
    python clear_neo4j.py

Warning: This will permanently delete ALL data from the Neo4j database!
"""

import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, 'contexual_intelligence')

from services.ontology.neo4j_client import Neo4jClient

def clear_database():
    """Clear all nodes and relationships from Neo4j"""
    print("=" * 60)
    print("CLEARING NEO4J DATABASE")
    print("=" * 60)
    
    # Initialize client
    try:
        client = Neo4jClient()
        if not client.connect():
            print("❌ Failed to connect to Neo4j. Check your configuration.")
            return False
        print("✅ Connected to Neo4j")
    except Exception as e:
        print(f"❌ Error connecting to Neo4j: {e}")
        return False
    
    # Count nodes before deletion
    try:
        count_query = "MATCH (n) RETURN count(n) as total"
        result = client.query(count_query, {})
        if result:
            total_nodes = result[0].get("total", 0)
            print(f"📊 Found {total_nodes} nodes in database")
        else:
            total_nodes = 0
    except Exception as e:
        print(f"⚠️  Could not count nodes: {e}")
        total_nodes = 0
    
    # Confirm deletion
    if total_nodes > 0:
        response = input(f"\n⚠️  WARNING: This will delete {total_nodes} nodes and ALL relationships. Continue? (yes/no): ")
        if response.lower() not in ['yes', 'y']:
            print("❌ Operation cancelled.")
            return False
    
    # Clear all nodes and relationships
    try:
        print("\n🗑️  Deleting all nodes and relationships...")
        delete_query = """
        MATCH (n)
        DETACH DELETE n
        RETURN count(*) as deleted
        """
        
        result = client.query(delete_query, {})
        
        if result:
            deleted_count = result[0].get("deleted", 0)
            print(f"✅ Successfully deleted {deleted_count} nodes and all relationships")
        else:
            print("✅ Database cleared (no nodes found)")
        
        # Verify deletion
        verify_query = "MATCH (n) RETURN count(n) as remaining"
        verify_result = client.query(verify_query, {})
        if verify_result:
            remaining = verify_result[0].get("remaining", 0)
            if remaining == 0:
                print("✅ Verification: Database is now empty")
            else:
                print(f"⚠️  Warning: {remaining} nodes still remain")
        
        print("\n" + "=" * 60)
        print("DATABASE CLEARED SUCCESSFULLY")
        print("=" * 60)
        return True
        
    except Exception as e:
        print(f"❌ Error clearing database: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = clear_database()
    sys.exit(0 if success else 1)

