"""
Find Neo4j Data Directory Path

This script queries Neo4j to find the data directory path.
"""

import sys
from pathlib import Path

project_root = Path(__file__).parent
contexual_intelligence_dir = project_root / "contexual_intelligence"
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(contexual_intelligence_dir))

from neo4j import GraphDatabase
from config.settings import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE

def find_neo4j_data_path():
    """Query Neo4j to find the data directory path"""
    print("=" * 80)
    print("FINDING NEO4J DATA DIRECTORY PATH")
    print("=" * 80)
    print()
    print(f"Connecting to Neo4j at: {NEO4J_URI}")
    print()
    
    try:
        driver = GraphDatabase.driver(
            NEO4J_URI,
            auth=(NEO4J_USER, NEO4J_PASSWORD)
        )
        
        with driver.session(database=NEO4J_DATABASE) as session:
            # Query Neo4j configuration for data directory
            print("[*] Querying Neo4j configuration...")
            result = session.run("""
                CALL dbms.listConfig() 
                YIELD name, value 
                WHERE name CONTAINS 'data' OR name CONTAINS 'directory'
                RETURN name, value
                ORDER BY name
            """)
            
            configs = {}
            for record in result:
                configs[record["name"]] = record["value"]
            
            # Look for the data directory
            data_dir = None
            if "dbms.directories.data" in configs:
                data_dir = configs["dbms.directories.data"]
                print(f"[OK] Found data directory: {data_dir}")
            else:
                print("[WARN] Could not find dbms.directories.data in config")
                print("Available config keys:")
                for key in sorted(configs.keys()):
                    print(f"   {key}: {configs[key]}")
            
            if data_dir:
                # Construct transaction log path
                transaction_path = Path(data_dir) / "databases" / "neo4j" / "transaction"
                print()
                print("=" * 80)
                print("NEO4J PATHS")
                print("=" * 80)
                print(f"Data Directory: {data_dir}")
                print(f"Transaction Log: {transaction_path}")
                print()
                
                if transaction_path.exists():
                    print(f"[OK] Transaction log directory exists")
                    tx_files = list(transaction_path.glob("*"))
                    print(f"[INFO] Found {len(tx_files)} files in transaction log")
                    print()
                    print("=" * 80)
                    print("USE THIS PATH IN THE REPAIR SCRIPT:")
                    print("=" * 80)
                    print(f"{data_dir}")
                    print("=" * 80)
                else:
                    print(f"[WARN] Transaction log directory does not exist: {transaction_path}")
                    print("The path might be different. Check the data directory above.")
            
            driver.close()
            return data_dir
            
    except Exception as e:
        print(f"[ERROR] Could not query Neo4j: {e}")
        print()
        print("Neo4j might not be running or accessible.")
        print("Please provide the path manually or start Neo4j first.")
        return None

if __name__ == "__main__":
    find_neo4j_data_path()

