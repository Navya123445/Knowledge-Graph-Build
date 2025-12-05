"""
Demo script for RagClauseAgent RAG workflow

This script demonstrates the RagClauseAgent functionality:
1. Connects to Neo4j using environment configuration
2. Creates ClauseRepository and RagClauseAgent
3. Processes a clause request (gets decision atoms + precedents, builds prompt)
4. Prints the generated prompt and metadata

Usage:
    python clause_agent_demo.py

Make sure you have:
- Neo4j running and accessible
- .env file configured with NEO4J_URI, NEO4J_API_KEY (or NEO4J_USER/NEO4J_PASSWORD)
- A test matter_id in your Neo4j graph
"""

import sys
import os
from typing import Optional

# Add the contexual_intelligence directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from services.ontology.neo4j_client import Neo4jClient
from services.clause_repository import ClauseRepository
from services.drafting.rag_clause_agent import RagClauseAgent
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def create_neo4j_client() -> Optional[Neo4jClient]:
    """
    Create and connect Neo4jClient using configuration from settings.
    
    Returns:
        Neo4jClient instance if successful, None otherwise
    """
    logger.info("Initializing Neo4jClient...")
    
    try:
        # Neo4jClient loads settings from config.settings automatically
        neo4j_client = Neo4jClient()
        
        # Connect to Neo4j
        if neo4j_client.connect():
            logger.info("✅ Successfully connected to Neo4j")
            return neo4j_client
        else:
            logger.error("❌ Failed to connect to Neo4j")
            return None
        
    except Exception as e:
        logger.error(f"❌ Failed to initialize Neo4jClient: {e}")
        return None


def main():
    """
    Main demo function: initialize components and process a clause request.
    """
    print("=" * 80)
    print("RagClauseAgent RAG Demo")
    print("=" * 80)
    print()
    
    # Step 1: Initialize Neo4jClient
    print("Step 1: Connecting to Neo4j...")
    neo4j_client = create_neo4j_client()
    if not neo4j_client:
        print("❌ Failed to connect to Neo4j. Please check your configuration.")
        return
    
    print()
    
    # Step 2: Create ClauseRepository
    print("Step 2: Creating ClauseRepository...")
    repository = ClauseRepository(neo4j_client)
    print("✅ ClauseRepository created")
    print()
    
    # Step 3: Create RagClauseAgent
    print("Step 3: Creating RagClauseAgent...")
    agent = RagClauseAgent(repository)
    print("✅ RagClauseAgent created")
    print()
    
    # Step 4: Process a clause request
    # TODO: Replace with a real matter_id from your Neo4j graph
    test_matter_id = "test_matter_001"  # Change this to a real matter_id
    test_clause_type = "indemnity_cap"  # or "rep_no_litigation"
    
    print(f"Step 4: Processing clause request...")
    print(f"  Matter ID: {test_matter_id}")
    print(f"  Clause Type: {test_clause_type}")
    print()
    
    try:
        prompt, metadata = agent.process_clause(test_matter_id, test_clause_type)
        
        # Step 5: Display results
        print("=" * 80)
        print("RESULTS")
        print("=" * 80)
        print()
        
        print("📋 METADATA:")
        print(f"  Clause Type: {metadata['clause_type']}")
        print(f"  Decision Atoms Found: {metadata['num_decision_atoms']}")
        print(f"  Decision Atom Keys: {metadata['decision_atom_keys']}")
        print(f"  Precedents Found: {metadata['num_precedents']}")
        print(f"  Precedent IDs: {metadata['precedent_ids']}")
        print()
        
        print("📝 GENERATED PROMPT:")
        print("-" * 80)
        print(prompt)
        print("-" * 80)
        print()
        
        print("✅ Demo completed successfully!")
        print()
        print("Next steps:")
        print("  - Use the prompt with an LLM to generate the clause")
        print("  - Review the metadata to verify correct data was retrieved")
        print("  - Adjust matter_id and clause_type as needed")
        
    except Exception as e:
        logger.error(f"Error processing clause: {e}", exc_info=True)
        print(f"❌ Error processing clause: {e}")
        print()
        print("Troubleshooting:")
        print("  - Verify the matter_id exists in Neo4j")
        print("  - Check that decision atoms are connected to the matter")
        print("  - Verify clause_type matches existing clause types in the graph")
        print("  - Review the error message above for details")
    
    finally:
        # Clean up
        print()
        print("Closing Neo4j connection...")
        neo4j_client.close()
        print("✅ Connection closed")


if __name__ == "__main__":
    main()

