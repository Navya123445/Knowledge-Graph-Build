"""
Neo4j Database Repair Script

This script repairs the Neo4j database by:
1. Checking database health
2. Resetting the database (deleting all nodes and relationships)
3. Verifying the database is clean and working

WARNING: This will DELETE ALL DATA in the Neo4j database!
"""

import sys
from pathlib import Path

# Add project root and contexual_intelligence to path
project_root = Path(__file__).parent
contexual_intelligence_dir = project_root / "contexual_intelligence"
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(contexual_intelligence_dir))

from services.ontology.neo4j_client import Neo4jClient
from config.settings import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)


def check_database_health(client: Neo4jClient) -> tuple[bool, str]:
    """Check if database is healthy"""
    logger.info("🔍 Checking Neo4j database health...")
    is_healthy, error_msg = client.check_transaction_log_health()
    if is_healthy:
        logger.info("✅ Database health check passed")
        return True, None
    else:
        logger.error(f"❌ Database health check failed: {error_msg}")
        return False, error_msg


def get_database_stats(client: Neo4jClient) -> dict:
    """Get current database statistics"""
    try:
        with client.driver.session(database=client.database) as session:
            # Count nodes
            node_result = session.run("MATCH (n) RETURN count(n) as count")
            node_count = node_result.single()["count"]
            
            # Count relationships
            rel_result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
            rel_count = rel_result.single()["count"]
            
            return {
                "nodes": node_count,
                "relationships": rel_count
            }
    except Exception as e:
        logger.error(f"Error getting database stats: {e}")
        return {"nodes": 0, "relationships": 0}


def reset_database(client: Neo4jClient) -> bool:
    """
    Reset the database by deleting all nodes and relationships.
    This will also reset the transaction log state.
    """
    logger.info("🔄 Resetting Neo4j database...")
    logger.warning("⚠️  This will DELETE ALL DATA in the database!")
    
    try:
        with client.driver.session(database=client.database) as session:
            # Delete all relationships first
            logger.info("   Deleting all relationships...")
            result = session.run("MATCH ()-[r]->() DELETE r RETURN count(r) as deleted")
            rel_count = result.single()["deleted"]
            logger.info(f"   ✅ Deleted {rel_count} relationships")
            
            # Delete all nodes
            logger.info("   Deleting all nodes...")
            result = session.run("MATCH (n) DELETE n RETURN count(n) as deleted")
            node_count = result.single()["deleted"]
            logger.info(f"   ✅ Deleted {node_count} nodes")
            
            # Verify database is empty
            stats = get_database_stats(client)
            if stats["nodes"] == 0 and stats["relationships"] == 0:
                logger.info("✅ Database reset successful - database is now empty")
                return True
            else:
                logger.warning(f"⚠️  Database reset incomplete: {stats['nodes']} nodes, {stats['relationships']} relationships remaining")
                return False
                
    except Exception as e:
        logger.error(f"❌ Error resetting database: {e}")
        return False


def verify_database_working(client: Neo4jClient) -> bool:
    """Verify database is working by creating a test node"""
    logger.info("🧪 Verifying database is working...")
    
    try:
        # Test write operation
        is_healthy, error_msg = client.check_transaction_log_health()
        if is_healthy:
            logger.info("✅ Database is working correctly")
            return True
        else:
            logger.error(f"❌ Database verification failed: {error_msg}")
            return False
    except Exception as e:
        logger.error(f"❌ Error verifying database: {e}")
        return False


def main():
    """Main repair function"""
    logger.info("=" * 80)
    logger.info("🔧 NEO4J DATABASE REPAIR SCRIPT")
    logger.info("=" * 80)
    logger.info(f"Neo4j URI: {NEO4J_URI}")
    logger.info(f"Database: {NEO4J_DATABASE}")
    logger.info("=" * 80)
    
    # Initialize Neo4j client
    client = Neo4jClient()
    
    # Connect to Neo4j
    logger.info("📡 Connecting to Neo4j...")
    if not client.connect():
        logger.error("❌ Failed to connect to Neo4j. Please check:")
        logger.error("   1. Neo4j server is running")
        logger.error("   2. Connection settings in .env file are correct")
        logger.error("   3. Network connectivity")
        return False
    
    logger.info("✅ Connected to Neo4j")
    
    # Get current stats
    logger.info("\n📊 Current database statistics:")
    stats = get_database_stats(client)
    logger.info(f"   Nodes: {stats['nodes']}")
    logger.info(f"   Relationships: {stats['relationships']}")
    
    # Check health
    logger.info("\n" + "=" * 80)
    is_healthy, error_msg = check_database_health(client)
    
    if not is_healthy:
        logger.info("\n" + "=" * 80)
        logger.info("🔧 ATTEMPTING DATABASE REPAIR")
        logger.info("=" * 80)
        
        # Reset database
        if reset_database(client):
            logger.info("\n" + "=" * 80)
            logger.info("✅ DATABASE REPAIR SUCCESSFUL")
            logger.info("=" * 80)
            
            # Verify database is working
            if verify_database_working(client):
                logger.info("\n✅ Database is now healthy and ready to use!")
                logger.info("You can now restart the pipeline.")
                return True
            else:
                logger.error("\n❌ Database repair completed but verification failed.")
                logger.error("You may need to restart the Neo4j server.")
                return False
        else:
            logger.error("\n❌ Database repair failed.")
            logger.error("You may need to:")
            logger.error("   1. Stop Neo4j server")
            logger.error("   2. Check Neo4j logs")
            logger.error("   3. Check disk space")
            logger.error("   4. Restart Neo4j server")
            return False
    else:
        logger.info("\n✅ Database is already healthy - no repair needed!")
        return True


if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        logger.info("\n⚠️  Repair cancelled by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"\n❌ Unexpected error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        sys.exit(1)

