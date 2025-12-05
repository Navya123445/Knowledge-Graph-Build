"""
Unit Tests for Matter Service

Tests for MatterService and DocumentService.
Note: These tests require a Neo4j instance to be running.
"""

import unittest
from unittest.mock import Mock, patch, MagicMock
from services.matter.matter_service import MatterService
from services.matter.document_service import DocumentService
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import MatterNode, DocumentNode
import uuid


class TestMatterService(unittest.TestCase):
    """Test cases for MatterService"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.mock_neo4j = Mock(spec=Neo4jClient)
        self.matter_service = MatterService(neo4j_client=self.mock_neo4j)
        self.test_matter_id = "test_matter_001"
        self.test_tenant_id = "test_tenant_001"
    
    def test_create_matter_success(self):
        """Test successful matter creation"""
        # Mock Neo4j responses
        self.mock_neo4j.query.return_value = []  # No existing matter
        self.mock_neo4j.create_node.return_value = "node_id_123"
        
        matter = self.matter_service.create_matter(
            matter_id=self.test_matter_id,
            tenant_id=self.test_tenant_id,
            name="Test Matter",
            client_id="client_001"
        )
        
        self.assertIsNotNone(matter)
        self.assertEqual(matter.matter_id, self.test_matter_id)
        self.assertEqual(matter.name, "Test Matter")
        self.assertEqual(matter.client_id, "client_001")
        self.assertEqual(matter.status, "active")
        self.mock_neo4j.create_node.assert_called_once()
    
    def test_create_matter_already_exists(self):
        """Test creating matter that already exists"""
        # Mock existing matter
        existing_matter_data = {
            "m": {
                "matter_id": self.test_matter_id,
                "tenant_id": self.test_tenant_id,
                "name": "Existing Matter",
                "status": "active",
                "created_at": "2025-01-01T00:00:00",
                "updated_at": "2025-01-01T00:00:00",
                "metadata": {}
            }
        }
        self.mock_neo4j.query.return_value = [existing_matter_data]
        
        matter = self.matter_service.create_matter(
            matter_id=self.test_matter_id,
            tenant_id=self.test_tenant_id,
            name="New Matter"
        )
        
        # Should return existing matter, not create new one
        self.assertIsNotNone(matter)
        self.assertEqual(matter.name, "Existing Matter")
        self.mock_neo4j.create_node.assert_not_called()
    
    def test_get_matter_success(self):
        """Test getting an existing matter"""
        matter_data = {
            "m": {
                "id": "node_id_123",
                "matter_id": self.test_matter_id,
                "tenant_id": self.test_tenant_id,
                "name": "Test Matter",
                "status": "active",
                "created_at": "2025-01-01T00:00:00",
                "updated_at": "2025-01-01T00:00:00",
                "metadata": {}
            }
        }
        self.mock_neo4j.query.return_value = [matter_data]
        
        matter = self.matter_service.get_matter(self.test_matter_id)
        
        self.assertIsNotNone(matter)
        self.assertEqual(matter.matter_id, self.test_matter_id)
        self.assertEqual(matter.name, "Test Matter")
    
    def test_get_matter_not_found(self):
        """Test getting a non-existent matter"""
        self.mock_neo4j.query.return_value = []
        
        matter = self.matter_service.get_matter(self.test_matter_id)
        
        self.assertIsNone(matter)
    
    def test_list_matters_success(self):
        """Test listing matters for a tenant"""
        matters_data = [
            {
                "m": {
                    "id": "node_id_1",
                    "matter_id": "matter_001",
                    "tenant_id": self.test_tenant_id,
                    "name": "Matter 1",
                    "status": "active",
                    "created_at": "2025-01-01T00:00:00",
                    "updated_at": "2025-01-01T00:00:00",
                    "metadata": {}
                }
            },
            {
                "m": {
                    "id": "node_id_2",
                    "matter_id": "matter_002",
                    "tenant_id": self.test_tenant_id,
                    "name": "Matter 2",
                    "status": "active",
                    "created_at": "2025-01-02T00:00:00",
                    "updated_at": "2025-01-02T00:00:00",
                    "metadata": {}
                }
            }
        ]
        self.mock_neo4j.query.return_value = matters_data
        
        matters = self.matter_service.list_matters(self.test_tenant_id)
        
        self.assertEqual(len(matters), 2)
        self.assertEqual(matters[0].matter_id, "matter_001")
        self.assertEqual(matters[1].matter_id, "matter_002")
    
    def test_list_matters_with_status_filter(self):
        """Test listing matters with status filter"""
        matters_data = [
            {
                "m": {
                    "id": "node_id_1",
                    "matter_id": "matter_001",
                    "tenant_id": self.test_tenant_id,
                    "name": "Active Matter",
                    "status": "active",
                    "created_at": "2025-01-01T00:00:00",
                    "updated_at": "2025-01-01T00:00:00",
                    "metadata": {}
                }
            }
        ]
        self.mock_neo4j.query.return_value = matters_data
        
        matters = self.matter_service.list_matters(
            tenant_id=self.test_tenant_id,
            status="active"
        )
        
        self.assertEqual(len(matters), 1)
        self.assertEqual(matters[0].status, "active")
    
    def test_update_matter_success(self):
        """Test updating a matter"""
        # Mock existing matter
        existing_matter_data = {
            "m": {
                "id": "node_id_123",
                "matter_id": self.test_matter_id,
                "tenant_id": self.test_tenant_id,
                "name": "Old Name",
                "status": "active",
                "created_at": "2025-01-01T00:00:00",
                "updated_at": "2025-01-01T00:00:00",
                "metadata": {}
            }
        }
        
        # Mock updated matter
        updated_matter_data = {
            "m": {
                "id": "node_id_123",
                "matter_id": self.test_matter_id,
                "tenant_id": self.test_tenant_id,
                "name": "New Name",
                "status": "closed",
                "created_at": "2025-01-01T00:00:00",
                "updated_at": "2025-01-03T00:00:00",
                "metadata": {}
            }
        }
        
        self.mock_neo4j.query.side_effect = [
            [existing_matter_data],  # get_matter call
            [updated_matter_data]    # update query
        ]
        
        matter = self.matter_service.update_matter(
            self.test_matter_id,
            {"name": "New Name", "status": "closed"}
        )
        
        self.assertIsNotNone(matter)
        self.assertEqual(matter.name, "New Name")
        self.assertEqual(matter.status, "closed")
    
    def test_update_matter_not_found(self):
        """Test updating a non-existent matter"""
        self.mock_neo4j.query.return_value = []
        
        matter = self.matter_service.update_matter(
            self.test_matter_id,
            {"name": "New Name"}
        )
        
        self.assertIsNone(matter)
    
    def test_delete_matter_success(self):
        """Test deleting a matter"""
        self.mock_neo4j.query.return_value = [{"deleted": 1}]
        
        result = self.matter_service.delete_matter(self.test_matter_id)
        
        self.assertTrue(result)
    
    def test_delete_matter_not_found(self):
        """Test deleting a non-existent matter"""
        self.mock_neo4j.query.return_value = [{"deleted": 0}]
        
        result = self.matter_service.delete_matter(self.test_matter_id)
        
        self.assertFalse(result)


class TestDocumentService(unittest.TestCase):
    """Test cases for DocumentService"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.mock_neo4j = Mock(spec=Neo4jClient)
        self.document_service = DocumentService(neo4j_client=self.mock_neo4j)
        self.test_document_id = "test_doc_001"
        self.test_matter_id = "test_matter_001"
        self.test_tenant_id = "test_tenant_001"
    
    def test_create_document_success(self):
        """Test successful document creation"""
        self.mock_neo4j.query.return_value = []  # No existing document
        self.mock_neo4j.create_node.return_value = "node_id_123"
        self.mock_neo4j.query.side_effect = [
            [],  # Check existing
            [{"matter_node_id": "matter_node_123"}]  # Check matter exists
        ]
        self.mock_neo4j.create_relationship.return_value = True
        
        document = self.document_service.create_document(
            document_id=self.test_document_id,
            matter_id=self.test_matter_id,
            tenant_id=self.test_tenant_id,
            title="Test Document",
            document_type="LOI",
            source_type="pdf"
        )
        
        self.assertIsNotNone(document)
        self.assertEqual(document.document_id, self.test_document_id)
        self.assertEqual(document.title, "Test Document")
        self.assertEqual(document.document_type, "LOI")
        self.mock_neo4j.create_node.assert_called_once()
    
    def test_get_document_success(self):
        """Test getting an existing document"""
        doc_data = {
            "d": {
                "id": "node_id_123",
                "document_id": self.test_document_id,
                "matter_id": self.test_matter_id,
                "tenant_id": self.test_tenant_id,
                "title": "Test Document",
                "document_type": "LOI",
                "source_type": "pdf",
                "created_at": "2025-01-01T00:00:00",
                "updated_at": "2025-01-01T00:00:00",
                "metadata": {}
            }
        }
        self.mock_neo4j.query.return_value = [doc_data]
        
        document = self.document_service.get_document(self.test_document_id)
        
        self.assertIsNotNone(document)
        self.assertEqual(document.document_id, self.test_document_id)
        self.assertEqual(document.title, "Test Document")
    
    def test_list_documents_success(self):
        """Test listing documents"""
        docs_data = [
            {
                "d": {
                    "id": "node_id_1",
                    "document_id": "doc_001",
                    "matter_id": self.test_matter_id,
                    "tenant_id": self.test_tenant_id,
                    "title": "Document 1",
                    "document_type": "LOI",
                    "source_type": "pdf",
                    "created_at": "2025-01-01T00:00:00",
                    "updated_at": "2025-01-01T00:00:00",
                    "metadata": {}
                }
            }
        ]
        self.mock_neo4j.query.return_value = docs_data
        
        documents = self.document_service.list_documents(
            matter_id=self.test_matter_id
        )
        
        self.assertEqual(len(documents), 1)
        self.assertEqual(documents[0].document_id, "doc_001")


if __name__ == "__main__":
    unittest.main()

