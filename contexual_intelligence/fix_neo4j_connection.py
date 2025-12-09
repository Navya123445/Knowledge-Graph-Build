"""
Neo4j Connection Check Script

This script checks Neo4j connection and can fix common issues:
- Checks container status
- Verifies ports availability
- Stops/restarts container if needed
- Tests Python connection
"""

import subprocess
import sys
import time
import os
from pathlib import Path

def run_command(cmd, shell=True):
    """Run a shell command and return output."""
    try:
        result = subprocess.run(
            cmd,
            shell=shell,
            capture_output=True,
            text=True,
            check=False
        )
        return result.returncode == 0, result.stdout, result.stderr
    except Exception as e:
        return False, "", str(e)

def check_container_status():
    """Check if Neo4j container exists and its status."""
    print("=" * 70)
    print("STEP 1: Checking Neo4j Container Status")
    print("=" * 70)
    
    # Check all containers
    success, output, error = run_command('docker ps -a --filter "name=legal_graph_db" --format "{{.Names}}\t{{.Status}}\t{{.Ports}}"')
    
    if "legal_graph_db" in output:
        print("✓ Container 'legal_graph_db' found")
        print(f"  Status: {output.split()[1] if len(output.split()) > 1 else 'Unknown'}")
        if "Up" in output:
            print("  ✓ Container is RUNNING")
            return True, "running"
        else:
            print("  ✗ Container is NOT running")
            return False, "stopped"
    else:
        print("✗ Container 'legal_graph_db' not found")
        return False, "not_found"

def check_port_availability():
    """Check if ports 7687 and 7474 are available."""
    print("\n" + "=" * 70)
    print("STEP 2: Checking Port Availability")
    print("=" * 70)
    
    # Check port 7687 (Bolt)
    success, output, error = run_command('netstat -ano | findstr :7687')
    if output.strip():
        print("⚠ Port 7687 is in use:")
        print(f"  {output.strip()}")
        return False
    else:
        print("✓ Port 7687 is available")
    
    # Check port 7474 (HTTP)
    success, output, error = run_command('netstat -ano | findstr :7474')
    if output.strip():
        print("⚠ Port 7474 is in use:")
        print(f"  {output.strip()}")
    else:
        print("✓ Port 7474 is available")
    
    return True

def stop_and_remove_container():
    """Stop and remove the Neo4j container."""
    print("\n" + "=" * 70)
    print("STEP 3: Stopping and Removing Container")
    print("=" * 70)
    
    # Navigate to qlaws-graph directory
    qlaws_graph_dir = Path(__file__).parent.parent / "qlaws-graph"
    
    if not qlaws_graph_dir.exists():
        print(f"✗ Directory not found: {qlaws_graph_dir}")
        return False
    
    os.chdir(qlaws_graph_dir)
    print(f"✓ Changed to directory: {qlaws_graph_dir}")
    
    # Stop container
    print("\nStopping container...")
    success, output, error = run_command('docker-compose down')
    if success:
        print("✓ Container stopped")
    else:
        print(f"⚠ Warning: {error}")
    
    # Force remove container
    print("\nRemoving container...")
    success, output, error = run_command('docker rm -f legal_graph_db')
    if success or "No such container" in error:
        print("✓ Container removed")
    else:
        print(f"⚠ Warning: {error}")
    
    return True

def start_neo4j():
    """Start Neo4j container."""
    print("\n" + "=" * 70)
    print("STEP 4: Starting Neo4j Container")
    print("=" * 70)
    
    # Start container
    print("Starting Neo4j...")
    success, output, error = run_command('docker-compose up -d')
    
    if success:
        print("✓ Container started")
        print("\nWaiting for Neo4j to initialize (15 seconds)...")
        time.sleep(15)
        return True
    else:
        print(f"✗ Failed to start container: {error}")
        return False

def verify_neo4j_running():
    """Verify Neo4j is running and ready."""
    print("\n" + "=" * 70)
    print("STEP 5: Verifying Neo4j is Running")
    print("=" * 70)
    
    # Check if container is running
    success, output, error = run_command('docker ps --filter "name=legal_graph_db" --format "{{.Names}}\t{{.Status}}"')
    
    if "legal_graph_db" in output and "Up" in output:
        print("✓ Container is running")
    else:
        print("✗ Container is not running")
        return False
    
    # Check logs for startup messages
    print("\nChecking startup logs...")
    success, output, error = run_command('docker logs legal_graph_db --tail 20')
    
    if "Bolt enabled" in output and "Started" in output:
        print("✓ Neo4j started successfully")
        print("  - Bolt enabled on port 7687")
        print("  - HTTP enabled on port 7474")
        return True
    else:
        print("⚠ Neo4j may still be starting...")
        print("  Last log lines:")
        print(output[-500:] if len(output) > 500 else output)
        return False

def test_connection():
    """Test Neo4j connection using Python."""
    print("\n" + "=" * 70)
    print("STEP 6: Testing Neo4j Connection")
    print("=" * 70)
    
    # Navigate back to contexual_intelligence
    os.chdir(Path(__file__).parent)
    
    # Import and test
    try:
        from services.ontology.neo4j_client import Neo4jClient
        
        client = Neo4jClient()
        if client.test_connection():
            print("✓ Connection test PASSED")
            return True
        else:
            print("✗ Connection test FAILED")
            return False
    except Exception as e:
        print(f"✗ Connection test error: {e}")
        return False

def main():
    """Main diagnostic and fix routine."""
    print("\n" + "=" * 70)
    print("NEO4J CONNECTION DIAGNOSTIC AND FIX")
    print("=" * 70 + "\n")
    
    # Step 1: Check container status
    is_running, status = check_container_status()
    
    if is_running:
        print("\n✓ Neo4j container is already running!")
        if verify_neo4j_running():
            if test_connection():
                print("\n" + "=" * 70)
                print("✓ ALL CHECKS PASSED - Neo4j is ready!")
                print("=" * 70)
                return 0
            else:
                print("\n⚠ Container is running but connection test failed.")
                print("  This may be a configuration issue.")
                return 1
    
    # Step 2: Check ports
    if not check_port_availability():
        print("\n⚠ Port conflict detected. You may need to stop the conflicting process.")
    
    # Step 3: Stop and remove container
    if not stop_and_remove_container():
        print("\n✗ Failed to clean up container")
        return 1
    
    # Step 4: Start Neo4j
    if not start_neo4j():
        print("\n✗ Failed to start Neo4j")
        return 1
    
    # Step 5: Verify it's running
    if not verify_neo4j_running():
        print("\n⚠ Neo4j may need more time to start. Waiting 10 more seconds...")
        time.sleep(10)
        if not verify_neo4j_running():
            print("\n✗ Neo4j failed to start properly")
            print("\nCheck logs with: docker logs legal_graph_db")
            return 1
    
    # Step 6: Test connection
    if test_connection():
        print("\n" + "=" * 70)
        print("✓ SUCCESS - Neo4j is running and accessible!")
        print("=" * 70)
        print("\nYou can now run your tests:")
        print("  python test_any_document.py \"..\\test_docs\\QLaws - Venture Term Sheet (sample).pdf\" test_venture_004")
        return 0
    else:
        print("\n" + "=" * 70)
        print("⚠ WARNING - Container is running but connection test failed")
        print("=" * 70)
        print("\nPossible issues:")
        print("  1. Check .env file has correct NEO4J_URI and credentials")
        print("  2. Wait a few more seconds for Neo4j to fully initialize")
        print("  3. Check logs: docker logs legal_graph_db")
        return 1

if __name__ == "__main__":
    sys.exit(main())
