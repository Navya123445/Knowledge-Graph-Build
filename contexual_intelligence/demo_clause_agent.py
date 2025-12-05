"""
Demo script for ClauseAgent integration

Demonstrates how to use the ClauseAgent service with Neo4j integration.
This shows the complete workflow from matter_id to generated clause.
"""

import sys
import os
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from services.drafting.clause_agent import ClauseAgent
from services.ontology.neo4j_client import Neo4jClient
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def demo_clause_agent():
    """
    Demonstration function showing the ClauseAgent workflow:
    1. Initialize agent with Neo4j connection
    2. Process clause requests (shows both focus areas)
    3. Generate clauses
    4. Display results
    
    The agent currently supports two clause focus areas:
    - Indemnity (clause_type = "indemnity_cap")
    - Reps & Warranties (clause_type = "rep_no_litigation")
    """
    print("=" * 80)
    print("CLAUSE AGENT DEMO - Neo4j Integration")
    print("=" * 80)
    print()
    print("Current Focus Areas:")
    print("  1. Indemnity (clause_type = 'indemnity_cap')")
    print("  2. Reps & Warranties (clause_type = 'rep_no_litigation')")
    print()
    print("=" * 80)
    print()
    
    # Step 1: Initialize Neo4j client
    print("Step 1: Connecting to Neo4j...")
    try:
        neo4j_client = Neo4jClient()
        if not neo4j_client.test_connection():
            print("❌ Failed to connect to Neo4j")
            print("   Make sure Neo4j is running and configured correctly")
            return False
        print("✅ Neo4j connection successful")
        print()
    except Exception as e:
        print(f"❌ Failed to connect to Neo4j: {e}")
        print("   Make sure Neo4j is running and configured correctly")
        return False
    
    # Step 2: Initialize the agent
    print("Step 2: Initializing ClauseAgent...")
    try:
        agent = ClauseAgent(neo4j_client=neo4j_client)
        print("✅ ClauseAgent initialized successfully")
        print()
    except Exception as e:
        print(f"❌ Failed to initialize ClauseAgent: {e}")
        return False
    
    # Demo both clause types
    clause_types = [
        ("indemnity_cap", "Indemnity"),
        ("rep_no_litigation", "Reps & Warranties")
    ]
    
    # Use a test matter_id (replace with actual matter_id from your Neo4j database)
    matter_id = "zephyr_spa_full_test_001"  # Example from test files
    
    for clause_type, focus_area in clause_types:
        print("=" * 80)
        print(f"DEMO: {focus_area.upper()} - {clause_type}")
        print("=" * 80)
        print()
        
        # Step 2: Process a clause request
        print(f"Step 2: Processing {focus_area.lower()} clause request...")
        print(f"  Matter: {matter_id}")
        print(f"  Clause Type: {clause_type}")
        print()
        
        try:
            prompt, metadata = agent.process_clause(matter_id, clause_type)
            
            # Step 3: Generate clause
            print(f"Step 3: Generating {focus_area.lower()} clause...")
            print()
            generated_clause = agent.generate_clause(prompt)
            
            # Step 4: Display results
            print("=" * 80)
            print("METADATA")
            print("=" * 80)
            print(f"  Clause Type: {metadata['clause_type']}")
            print(f"  Decision Atoms Used: {metadata['num_decision_atoms']}")
            print(f"  Precedent Clauses Used: {metadata['num_precedents']}")
            if metadata['used_decision_atoms']:
                print(f"  Sample Atoms: {', '.join(metadata['used_decision_atoms'][:5])}")
            print()
            
            print("=" * 80)
            print("PROMPT (First 500 chars)")
            print("=" * 80)
            print(prompt[:500] + "..." if len(prompt) > 500 else prompt)
            print()
            
            print("=" * 80)
            print("GENERATED CLAUSE")
            print("=" * 80)
            print(generated_clause)
            print()
            print()
            
        except ValueError as e:
            print(f"⚠️  {e}")
            print("   This matter may not exist in Neo4j or has no decision atoms.")
            print("   Try running the full pipeline first to populate the graph.")
            print()
        except Exception as e:
            print(f"❌ Error processing clause: {e}")
            print()
    
    print("=" * 80)
    print("DEMO COMPLETE")
    print("=" * 80)
    print()
    print("Note: To use this in production:")
    print("  1. Ensure Neo4j is running with populated data")
    print("  2. Use actual matter_id from your database")
    print("  3. The agent will automatically retrieve decision atoms and precedents")
    print()


if __name__ == "__main__":
    demo_clause_agent()

