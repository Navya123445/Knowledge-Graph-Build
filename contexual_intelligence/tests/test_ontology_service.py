"""
Unit tests for Ontology Service

Tests query methods for Decision Atoms, documents, and matter context.
"""

import unittest
from unittest.mock import MagicMock, patch
from services.ontology.ontology_service import OntologyService
from services.ontology.neo4j_client import Neo4jClient
from config.schemas import DecisionAtom
from datetime import datetime


class TestOntologyService(unittest.TestCase):
    """Test cases for OntologyService"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.mock_neo4j_client = MagicMock(spec=Neo4jClient)
        self.ontology_service = OntologyService(neo4j_client=self.mock_neo4j_client)
        self.matter_id = "test_matter_123"
        self.document_id = "test_doc_456"
    
    def test_get_matter_deal_facts_success(self):
        """Test getting Deal Facts for a matter"""
        # Mock Neo4j query result
        mock_results = [
            {
                "a": {
                    "atom_id": "atom_001",
                    "name": "cap_percent",
                    "value": "15.0",
                    "value_type": "float",
                    "source_type": "LOI",
                    "confidence_score": 0.95,
                    "matter_id": self.matter_id,
                    "clause_id": "clause_001",
                    "tenant_id": "default",
                    "created_at": "2024-01-01T00:00:00",
                    "updated_at": "2024-01-01T00:00:00",
                    "metadata": {}
                }
            },
            {
                "a": {
                    "atom_id": "atom_002",
                    "name": "basket_type",
                    "value": "first_dollar",
                    "value_type": "string",
                    "source_type": "LOI",
                    "confidence_score": 0.90,
                    "matter_id": self.matter_id,
                    "clause_id": "clause_001",
                    "tenant_id": "default",
                    "created_at": "2024-01-01T00:00:00",
                    "updated_at": "2024-01-01T00:00:00",
                    "metadata": {}
                }
            }
        ]
        
        self.mock_neo4j_client.query.return_value = mock_results
        
        # Call method
        result = self.ontology_service.get_matter_deal_facts(self.matter_id)
        
        # Assertions
        self.assertEqual(len(result), 2)
        self.assertIsInstance(result[0], DecisionAtom)
        self.assertEqual(result[0].name, "cap_percent")
        self.assertEqual(result[0].value, 15.0)
        self.assertEqual(result[1].name, "basket_type")
        self.assertEqual(result[1].value, "first_dollar")
        
        # Verify query was called correctly
        self.mock_neo4j_client.query.assert_called_once()
        call_args = self.mock_neo4j_client.query.call_args
        self.assertIn("MATCH (m:Matter", call_args[0][0])
        self.assertEqual(call_args[0][1]["matter_id"], self.matter_id)
    
    def test_get_matter_deal_facts_empty(self):
        """Test getting Deal Facts when none exist"""
        self.mock_neo4j_client.query.return_value = []
        
        result = self.ontology_service.get_matter_deal_facts(self.matter_id)
        
        self.assertEqual(len(result), 0)
        self.assertIsInstance(result, list)
    
    def test_get_document_terms_success(self):
        """Test getting Decision Atoms from a document"""
        mock_results = [
            {
                "a": {
                    "atom_id": "atom_001",
                    "name": "governing_law",
                    "value": "Delaware",
                    "value_type": "string",
                    "source_type": "LOI",
                    "confidence_score": 0.95,
                    "matter_id": self.matter_id,
                    "clause_id": "clause_001",
                    "tenant_id": "default",
                    "created_at": "2024-01-01T00:00:00",
                    "updated_at": "2024-01-01T00:00:00",
                    "metadata": {}
                }
            }
        ]
        
        self.mock_neo4j_client.query.return_value = mock_results
        
        result = self.ontology_service.get_document_terms(self.document_id)
        
        self.assertEqual(len(result), 1)
        self.assertIsInstance(result[0], DecisionAtom)
        self.assertEqual(result[0].name, "governing_law")
        self.assertEqual(result[0].value, "Delaware")
    
    def test_find_precedent_documents_success(self):
        """Test finding precedent documents"""
        source_terms = [
            {"name": "cap_percent", "value": 15.0},
            {"name": "basket_type", "value": "first_dollar"}
        ]
        
        mock_results = [
            {
                "d": {
                    "document_id": "doc_001",
                    "title": "Sample SPA",
                    "document_type": "SPA",
                    "matter_id": "matter_001",
                    "created_at": "2024-01-01T00:00:00"
                },
                "similarity_score": 0.8,
                "matches": 2,
                "total_terms": 2
            }
        ]
        
        self.mock_neo4j_client.query.return_value = mock_results
        
        result = self.ontology_service.find_precedent_documents(
            source_terms=source_terms,
            document_type="SPA"
        )
        
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["document_id"], "doc_001")
        self.assertEqual(result[0]["similarity_score"], 0.8)
        self.assertEqual(result[0]["matches"], 2)
    
    def test_find_precedent_documents_empty_terms(self):
        """Test finding precedents with empty source terms"""
        result = self.ontology_service.find_precedent_documents(source_terms=[])
        
        self.assertEqual(len(result), 0)
        self.mock_neo4j_client.query.assert_not_called()
    
    def test_get_matter_context_success(self):
        """Test getting comprehensive matter context"""
        # Mock multiple queries
        matter_result = [{"m": {"matter_id": self.matter_id, "name": "Test Matter"}}]
        docs_result = [
            {"d": {"document_id": "doc_001", "title": "LOI", "document_type": "LOI", "created_at": "2024-01-01"}}
        ]
        clauses_result = [{"clause_count": 5}]
        parties_result = []
        atoms_result = [
            {"a": {
                "atom_id": "atom_001",
                "name": "cap_percent",
                "value": "15.0",
                "value_type": "float",
                "source_type": "LOI",
                "confidence_score": 0.95,
                "matter_id": self.matter_id,
                "clause_id": "clause_001",
                "tenant_id": "default",
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-01T00:00:00",
                "metadata": {}
            }}
        ]
        
        # Set up mock to return different results for different queries
        def query_side_effect(query, params):
            if "MATCH (m:Matter" in query and "MATCH (m)-[:MATTER_HAS_DOCUMENT]" not in query:
                return matter_result
            elif "MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)" in query:
                return docs_result
            elif "COUNT(c)" in query:
                return clauses_result
            elif "PARTY_TO_MATTER" in query:
                return parties_result
            elif "CLAUSE_HAS_DECISION_ATOM" in query:
                return atoms_result
            return []
        
        self.mock_neo4j_client.query.side_effect = query_side_effect
        
        result = self.ontology_service.get_matter_context(self.matter_id)
        
        self.assertIsNotNone(result)
        self.assertEqual(result["matter_id"], self.matter_id)
        self.assertIsNotNone(result["matter"])
        self.assertEqual(len(result["documents"]), 1)
        self.assertEqual(len(result["decision_atoms"]), 1)
        self.assertEqual(result["summary"]["document_count"], 1)
        self.assertEqual(result["summary"]["clause_count"], 5)
        self.assertEqual(result["summary"]["decision_atom_count"], 1)
    
    def test_get_matter_context_error_handling(self):
        """Test error handling in get_matter_context"""
        self.mock_neo4j_client.query.side_effect = Exception("Database error")
        
        result = self.ontology_service.get_matter_context(self.matter_id)
        
        self.assertIsNotNone(result)
        self.assertEqual(result["matter_id"], self.matter_id)
        self.assertIn("error", result)
        self.assertEqual(len(result["documents"]), 0)
        self.assertEqual(len(result["decision_atoms"]), 0)


if __name__ == "__main__":
    unittest.main()

