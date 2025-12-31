"""
Neo4j Transaction Log Repair Helper

This script helps diagnose and provides instructions for fixing Neo4j transaction log corruption.
Since the database is completely locked, we need to fix it at the server level.
"""

import os
import sys
from pathlib import Path
import subprocess
import platform

def find_neo4j_installation():
    """Try to find Neo4j installation directory"""
    possible_paths = [
        Path(os.environ.get('NEO4J_HOME', '')),
        Path('C:/Program Files/Neo4j'),
        Path('C:/Program Files (x86)/Neo4j'),
        Path(os.environ.get('LOCALAPPDATA', '')) / 'Neo4j',
        Path(os.environ.get('PROGRAMDATA', '')) / 'Neo4j',
    ]
    
    for path in possible_paths:
        if path and path.exists():
            # Check for Neo4j structure
            if (path / 'bin').exists() or (path / 'data').exists():
                return path
    
    return None

def check_neo4j_service():
    """Check if Neo4j is running as a Windows service"""
    try:
        result = subprocess.run(
            ['sc', 'query', 'neo4j'],
            capture_output=True,
            text=True,
            timeout=5
        )
        if 'RUNNING' in result.stdout:
            return True, 'RUNNING'
        elif 'STOPPED' in result.stdout:
            return True, 'STOPPED'
        else:
            return False, 'NOT_FOUND'
    except:
        return False, 'UNKNOWN'

def get_neo4j_data_directory(neo4j_home):
    """Get Neo4j data directory"""
    if not neo4j_home:
        return None
    
    # Check common locations
    possible_data_dirs = [
        neo4j_home / 'data',
        Path(os.environ.get('NEO4J_DATA', '')),
        Path(os.environ.get('LOCALAPPDATA', '')) / 'Neo4j' / 'data',
    ]
    
    for data_dir in possible_data_dirs:
        if data_dir and data_dir.exists():
            databases_dir = data_dir / 'databases'
            if databases_dir.exists():
                return data_dir
    
    return None

def main():
    print("=" * 80)
    print("NEO4J TRANSACTION LOG REPAIR HELPER")
    print("=" * 80)
    print()
    
    # Check Neo4j installation
    print("[*] Checking Neo4j installation...")
    neo4j_home = find_neo4j_installation()
    if neo4j_home:
        print(f"   [OK] Found Neo4j at: {neo4j_home}")
    else:
        print("   [WARN] Could not find Neo4j installation")
        print("   Please provide NEO4J_HOME environment variable or install path")
    
    # Check service status
    print("\n[*] Checking Neo4j service status...")
    is_service, status = check_neo4j_service()
    if is_service:
        print(f"   Service status: {status}")
        if status == 'RUNNING':
            print("   [WARN] Neo4j service is RUNNING - you need to STOP it first")
    else:
        print("   [WARN] Could not detect Neo4j Windows service")
        print("   Neo4j might be running as a process instead")
    
    # Get data directory
    print("\n[*] Checking Neo4j data directory...")
    data_dir = get_neo4j_data_directory(neo4j_home)
    if data_dir:
        print(f"   [OK] Data directory: {data_dir}")
        
        # Check for transaction log
        databases_dir = data_dir / 'databases'
        if databases_dir.exists():
            neo4j_db_dir = databases_dir / 'neo4j'
            if neo4j_db_dir.exists():
                transaction_dir = neo4j_db_dir / 'transaction'
                if transaction_dir.exists():
                    print(f"   [OK] Transaction log directory: {transaction_dir}")
                    
                    # Count transaction files
                    tx_files = list(transaction_dir.glob('*'))
                    print(f"   [INFO] Transaction log files: {len(tx_files)}")
                    
                    if len(tx_files) > 0:
                        print("\n" + "=" * 80)
                        print("[CRITICAL] REPAIR INSTRUCTIONS")
                        print("=" * 80)
                        print()
                        print("The transaction log is corrupted. To fix it:")
                        print()
                        print("STEP 1: Stop Neo4j")
                        print("   Option A - Windows Service:")
                        print("      sc stop neo4j")
                        print("   Option B - Task Manager:")
                        print("      Open Task Manager → Find 'neo4j' process → End Task")
                        print()
                        print("STEP 2: Backup transaction log (optional but recommended)")
                        print(f"      Copy folder: {transaction_dir}")
                        print(f"      To a backup location")
                        print()
                        print("STEP 3: Delete transaction log files")
                        print(f"      Delete ALL files in: {transaction_dir}")
                        print("      This will reset the transaction log")
                        print()
                        print("STEP 4: Restart Neo4j")
                        print("   Option A - Windows Service:")
                        print("      sc start neo4j")
                        print("   Option B - Command line:")
                        if neo4j_home:
                            print(f"      {neo4j_home / 'bin' / 'neo4j.bat'} start")
                        print()
                        print("STEP 5: Verify repair")
                        print("      python repair_neo4j_database.py")
                        print()
                        print("=" * 80)
                        return
    
    # If we couldn't find the transaction log, provide general instructions
    print("\n" + "=" * 80)
    print("[CRITICAL] REPAIR INSTRUCTIONS (Manual)")
    print("=" * 80)
    print()
    print("Since we couldn't locate the transaction log automatically:")
    print()
    print("1. STOP Neo4j server:")
    print("   - Windows Service: sc stop neo4j")
    print("   - Or Task Manager: End 'neo4j' process")
    print()
    print("2. Find Neo4j data directory:")
    print("   - Usually: %NEO4J_HOME%\\data\\databases\\neo4j\\transaction")
    print("   - Or check Neo4j config: conf/neo4j.conf (look for 'dbms.directories.data')")
    print()
    print("3. BACKUP transaction log folder (optional)")
    print()
    print("4. DELETE all files in the transaction log folder")
    print()
    print("5. START Neo4j server:")
    print("   - Windows Service: sc start neo4j")
    print("   - Or: neo4j start")
    print()
    print("6. Verify:")
    print("   python repair_neo4j_database.py")
    print()
    print("=" * 80)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n[ERROR] Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

