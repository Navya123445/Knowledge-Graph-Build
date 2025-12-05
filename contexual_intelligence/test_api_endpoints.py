"""
Test script for API endpoints

Tests all FastAPI endpoints using requests library.
"""

import requests
import json
import os
from pathlib import Path
from typing import Optional

# API base URL
BASE_URL = "http://localhost:8000"

# Test data
TEST_MATTER_ID = "test_matter_api_001"
TEST_DOCUMENT_PATH = "test_docs/2.FCSTONE GROUP, INC.,.pdf"


def test_health_check():
    """Test health check endpoint"""
    print("\n" + "="*80)
    print("Testing Health Check")
    print("="*80)
    
    response = requests.get(f"{BASE_URL}/health")
    print(f"Status: {response.status_code}")
    print(f"Response: {response.json()}")
    assert response.status_code == 200
    print("✅ Health check passed")


def test_create_matter():
    """Test create matter endpoint"""
    print("\n" + "="*80)
    print("Testing Create Matter")
    print("="*80)
    
    payload = {
        "matter_id": TEST_MATTER_ID,
        "tenant_id": "test_tenant",
        "name": "Test Matter for API",
        "client_id": "test_client_001"
    }
    
    response = requests.post(f"{BASE_URL}/matters", json=payload)
    print(f"Status: {response.status_code}")
    print(f"Response: {response.json()}")
    
    if response.status_code == 200:
        print("✅ Matter created successfully")
        return response.json()
    else:
        print(f"⚠️  Matter creation returned {response.status_code}")
        return None


def test_upload_document(matter_id: str):
    """Test upload document endpoint"""
    print("\n" + "="*80)
    print("Testing Upload Document")
    print("="*80)
    
    file_path = Path(TEST_DOCUMENT_PATH)
    if not file_path.exists():
        print(f"⚠️  Test file not found: {file_path}")
        return None
    
    with open(file_path, "rb") as f:
        files = {"file": (file_path.name, f, "application/pdf")}
        response = requests.post(
            f"{BASE_URL}/matters/{matter_id}/documents",
            files=files
        )
    
    print(f"Status: {response.status_code}")
    print(f"Response: {response.json()}")
    
    if response.status_code == 200:
        print("✅ Document uploaded successfully")
        return response.json()
    else:
        print(f"⚠️  Document upload returned {response.status_code}")
        return None


def test_get_deal_facts(matter_id: str):
    """Test get deal facts endpoint"""
    print("\n" + "="*80)
    print("Testing Get Deal Facts")
    print("="*80)
    
    response = requests.get(f"{BASE_URL}/matters/{matter_id}/deal_facts")
    print(f"Status: {response.status_code}")
    result = response.json()
    print(f"Decision Atoms Count: {result.get('count', 0)}")
    
    if result.get('decision_atoms'):
        print("Sample Decision Atoms:")
        for atom in result['decision_atoms'][:5]:
            print(f"  - {atom['name']}: {atom['value']}")
    
    if response.status_code == 200:
        print("✅ Deal facts retrieved successfully")
        return result
    else:
        print(f"⚠️  Get deal facts returned {response.status_code}")
        return None


def test_generate_draft(matter_id: str, document_id: Optional[str] = None):
    """Test generate draft endpoint"""
    print("\n" + "="*80)
    print("Testing Generate Draft")
    print("="*80)
    
    payload = {}
    if document_id:
        payload["source_document_id"] = document_id
    
    response = requests.post(
        f"{BASE_URL}/matters/{matter_id}/draft/indemnity",
        json=payload
    )
    print(f"Status: {response.status_code}")
    result = response.json()
    
    print(f"Draft Text Length: {len(result.get('draft_text', ''))}")
    print(f"Decision Atoms Used: {len(result.get('decision_atoms_used', []))}")
    print(f"Policy Violations: {len(result.get('metadata', {}).get('policy_violations', []))}")
    print(f"Precedents Referenced: {len(result.get('metadata', {}).get('precedents_referenced', []))}")
    print(f"Trace ID: {result.get('metadata', {}).get('trace_id', 'N/A')}")
    
    if response.status_code == 200:
        print("✅ Draft generated successfully")
        return result
    else:
        print(f"⚠️  Draft generation returned {response.status_code}")
        return None


def test_get_clause_trace(clause_id: str):
    """Test get clause trace endpoint"""
    print("\n" + "="*80)
    print("Testing Get Clause Trace")
    print("="*80)
    
    response = requests.get(f"{BASE_URL}/clauses/{clause_id}/trace")
    print(f"Status: {response.status_code}")
    
    if response.status_code == 200:
        result = response.json()
        print(f"Trace ID: {result.get('trace_id')}")
        print(f"Decision Atoms Used: {len(result.get('decision_atoms_used', []))}")
        print(f"Policies Evaluated: {len(result.get('policies_evaluated', []))}")
        print(f"Precedents Referenced: {len(result.get('precedents_referenced', []))}")
        print("✅ Clause trace retrieved successfully")
        return result
    elif response.status_code == 404:
        print("⚠️  Clause trace not found (this is expected if clause doesn't exist)")
        return None
    else:
        print(f"⚠️  Get clause trace returned {response.status_code}")
        return None


def test_evaluate_policies():
    """Test evaluate policies endpoint"""
    print("\n" + "="*80)
    print("Testing Evaluate Policies")
    print("="*80)
    
    decision_atoms = [
        {
            "atom_id": "atom_001",
            "name": "cap_percent",
            "value": 20.0,
            "value_type": "float",
            "source_type": "LOI",
            "confidence": 0.95
        },
        {
            "atom_id": "atom_002",
            "name": "escrow_percent",
            "value": 3.0,
            "value_type": "float",
            "source_type": "LOI",
            "confidence": 0.90
        }
    ]
    
    response = requests.post(
        f"{BASE_URL}/policies/evaluate",
        json=decision_atoms,
        params={"industry": "Healthcare"}
    )
    print(f"Status: {response.status_code}")
    result = response.json()
    print(f"Violations Found: {result.get('count', 0)}")
    
    for v in result.get('violations', [])[:3]:
        print(f"  - {v['atom_name']}: {v['message']}")
    
    if response.status_code == 200:
        print("✅ Policy evaluation successful")
        return result
    else:
        print(f"⚠️  Policy evaluation returned {response.status_code}")
        return None


def main():
    """Main test function"""
    print("="*80)
    print("API Endpoints Test")
    print("="*80)
    print(f"\nTesting API at: {BASE_URL}")
    print("Note: API server must be running (python api/main.py)")
    print("="*80)
    
    try:
        # Test 1: Health check
        test_health_check()
        
        # Test 2: Create matter
        matter = test_create_matter()
        if not matter:
            print("\n⚠️  Skipping remaining tests (matter creation failed)")
            return
        
        matter_id = matter.get("matter_id") or TEST_MATTER_ID
        
        # Test 3: Upload document
        doc_result = test_upload_document(matter_id)
        document_id = doc_result.get("document_id") if doc_result else None
        
        # Test 4: Get deal facts
        test_get_deal_facts(matter_id)
        
        # Test 5: Generate draft
        draft_result = test_generate_draft(matter_id, document_id)
        trace_id = draft_result.get("metadata", {}).get("trace_id") if draft_result else None
        
        # Test 6: Get clause trace (if we have a clause_id)
        if trace_id:
            # Try to get trace by trace_id (would need trace endpoint)
            pass
        
        # Test 7: Evaluate policies
        test_evaluate_policies()
        
        print("\n" + "="*80)
        print("✅ All API tests completed!")
        print("="*80)
        
    except requests.exceptions.ConnectionError:
        print("\n❌ Connection error: API server is not running")
        print("Start the server with: python api/main.py")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()

