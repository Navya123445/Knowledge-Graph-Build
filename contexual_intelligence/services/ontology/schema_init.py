"""
Neo4j Schema Initialization Script

Standalone script to initialize Neo4j schema (constraints and indexes).
Can be run independently to set up the database.
"""

from services.ontology.neo4j_client import Neo4jClient
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main():
    """Initialize Neo4j schema."""
    logger.info("Starting Neo4j schema initialization...")
    
    client = Neo4jClient()
    
    if client.initialize_schema():
        logger.info("✅ Schema initialization completed successfully!")
    else:
        logger.error("❌ Schema initialization failed!")
        return 1
    
    client.close()
    return 0


if __name__ == "__main__":
    exit(main())

