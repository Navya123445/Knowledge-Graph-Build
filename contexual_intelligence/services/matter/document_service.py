"""
Document Service

Handles document management operations using Neo4j graph database.
Provides CRUD operations for Document nodes.
"""

from typing import List, Optional, Dict, Any
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType, DocumentNode
from datetime import datetime
import logging
import uuid

logger = logging.getLogger(__name__)


class DocumentService:
    """
    Service for managing Document nodes in the Neo4j graph.
    
    Provides operations to create, read, update, and list documents.
    Also handles linking documents to matters.
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        """
        Initialize Document Service.
        
        Args:
            neo4j_client: Optional Neo4jClient instance. If not provided, creates a new one.
        """
        self.neo4j = neo4j_client or Neo4jClient()
    
    def create_document(
        self,
        document_id: str,
        matter_id: Optional[str],
        tenant_id: str,
        title: str,
        document_type: str,
        file_path: Optional[str] = None,
        source_type: str = "pdf",
        version: Optional[str] = None
    ) -> Optional[DocumentNode]:
        """
        Create a new Document node.
        
        Args:
            document_id: Unique document identifier
            matter_id: Optional matter identifier to link to
            tenant_id: Tenant identifier for multi-tenancy
            title: Document title
            document_type: Document type (e.g., "LOI", "SPA", "diligence_memo")
            file_path: Optional file path
            source_type: Source type (e.g., "pdf", "word", "email")
            version: Optional document version
        
        Returns:
            DocumentNode if successful, None otherwise
        """
        try:
            # Check if document already exists
            existing = self.get_document(document_id)
            if existing:
                logger.warning(f"Document {document_id} already exists")
                return existing
            
            # Create DocumentNode properties
            now = datetime.now().isoformat()
            doc_props = {
                "id": str(uuid.uuid4()),
                "document_id": document_id,
                "matter_id": matter_id,
                "tenant_id": tenant_id,
                "title": title,
                "document_type": document_type,
                "version": version,
                "file_path": file_path,
                "source_type": source_type,
                "created_at": now,
                "updated_at": now,
                "metadata": {}
            }
            
            # Create node in Neo4j
            node_id = self.neo4j.create_node(NodeType.DOCUMENT, doc_props)
            
            if node_id:
                logger.info(f"Created document: {document_id}")
                doc_node = DocumentNode(**doc_props)
                
                # Link to matter if matter_id provided
                if matter_id:
                    self._link_to_matter(document_id, matter_id)
                
                return doc_node
            else:
                logger.error(f"Failed to create document: {document_id}")
                return None
                
        except Exception as e:
            logger.error(f"Error creating document {document_id}: {e}")
            return None
    
    def _link_to_matter(self, document_id: str, matter_id: str) -> bool:
        """
        Link a document to a matter.
        
        Args:
            document_id: Document identifier (document_id field)
            matter_id: Matter identifier (matter_id field)
        
        Returns:
            True if successful, False otherwise
        """
        try:
            # Get the node IDs (the "id" property) for both matter and document
            matter_query = "MATCH (m:Matter {matter_id: $matter_id}) RETURN m.id as matter_node_id"
            matter_results = self.neo4j.query(matter_query, {"matter_id": matter_id})
            
            if not matter_results:
                logger.warning(f"Cannot link document: Matter {matter_id} not found")
                return False
            
            doc_query = "MATCH (d:Document {document_id: $document_id}) RETURN d.id as doc_node_id"
            doc_results = self.neo4j.query(doc_query, {"document_id": document_id})
            
            if not doc_results:
                logger.warning(f"Cannot link document: Document {document_id} not found")
                return False
            
            matter_node_id = matter_results[0]["matter_node_id"]
            doc_node_id = doc_results[0]["doc_node_id"]
            
            # Create relationship using node IDs
            success = self.neo4j.create_relationship(
                source_id=matter_node_id,
                target_id=doc_node_id,
                edge_type=EdgeType.MATTER_HAS_DOCUMENT,
                source_label=NodeType.MATTER,
                target_label=NodeType.DOCUMENT
            )
            
            if success:
                logger.debug(f"Linked document {document_id} to matter {matter_id}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error linking document to matter: {e}")
            return False
    
    def get_document(self, document_id: str) -> Optional[DocumentNode]:
        """
        Get a Document node by document_id.
        
        Args:
            document_id: Document identifier
        
        Returns:
            DocumentNode if found, None otherwise
        """
        try:
            query = """
                MATCH (d:Document {document_id: $document_id})
                RETURN d
            """
            
            results = self.neo4j.query(query, {"document_id": document_id})
            
            if results and len(results) > 0:
                doc_data = results[0]["d"]
                # Convert Neo4j node to DocumentNode
                doc_props = dict(doc_data)
                return DocumentNode(**doc_props)
            else:
                logger.debug(f"Document not found: {document_id}")
                return None
                
        except Exception as e:
            logger.error(f"Error getting document {document_id}: {e}")
            return None
    
    def list_documents(
        self,
        matter_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        document_type: Optional[str] = None,
        limit: int = 100
    ) -> List[DocumentNode]:
        """
        List documents with optional filters.
        
        Args:
            matter_id: Optional matter identifier filter
            tenant_id: Optional tenant identifier filter
            document_type: Optional document type filter
            limit: Maximum number of results (default: 100)
        
        Returns:
            List of DocumentNode objects
        """
        try:
            # Build WHERE clause based on filters
            where_clauses = []
            params = {"limit": limit}
            
            if matter_id:
                where_clauses.append("d.matter_id = $matter_id")
                params["matter_id"] = matter_id
            
            if tenant_id:
                where_clauses.append("d.tenant_id = $tenant_id")
                params["tenant_id"] = tenant_id
            
            if document_type:
                where_clauses.append("d.document_type = $document_type")
                params["document_type"] = document_type
            
            where_clause = " AND ".join(where_clauses) if where_clauses else "1=1"
            
            query = f"""
                MATCH (d:Document)
                WHERE {where_clause}
                RETURN d
                ORDER BY d.created_at DESC
                LIMIT $limit
            """
            
            results = self.neo4j.query(query, params)
            
            documents = []
            for result in results:
                doc_data = result["d"]
                doc_props = dict(doc_data)
                documents.append(DocumentNode(**doc_props))
            
            logger.debug(f"Found {len(documents)} documents")
            return documents
            
        except Exception as e:
            logger.error(f"Error listing documents: {e}")
            return []
    
    def update_document(
        self,
        document_id: str,
        updates: Dict[str, Any]
    ) -> Optional[DocumentNode]:
        """
        Update a Document node.
        
        Args:
            document_id: Document identifier
            updates: Dictionary of fields to update
        
        Returns:
            Updated DocumentNode if successful, None otherwise
        """
        try:
            # Get existing document
            existing = self.get_document(document_id)
            if not existing:
                logger.warning(f"Cannot update: Document {document_id} not found")
                return None
            
            # Update fields
            updates["updated_at"] = datetime.now().isoformat()
            
            # Build SET clause for Cypher
            set_clauses = [f"d.{k} = ${k}" for k in updates.keys()]
            set_clause = ", ".join(set_clauses)
            
            query = f"""
                MATCH (d:Document {{document_id: $document_id}})
                SET {set_clause}
                RETURN d
            """
            
            params = {"document_id": document_id, **updates}
            results = self.neo4j.query(query, params)
            
            if results and len(results) > 0:
                doc_data = results[0]["d"]
                doc_props = dict(doc_data)
                logger.info(f"Updated document: {document_id}")
                return DocumentNode(**doc_props)
            else:
                logger.error(f"Failed to update document: {document_id}")
                return None
                
        except Exception as e:
            logger.error(f"Error updating document {document_id}: {e}")
            return None
    
    def delete_document(self, document_id: str) -> bool:
        """
        Delete a Document node and all related nodes.
        
        Args:
            document_id: Document identifier
        
        Returns:
            True if successful, False otherwise
        """
        try:
            query = """
                MATCH (d:Document {document_id: $document_id})
                DETACH DELETE d
                RETURN count(d) as deleted
            """
            
            results = self.neo4j.query(query, {"document_id": document_id})
            
            if results and len(results) > 0 and results[0].get("deleted", 0) > 0:
                logger.info(f"Deleted document: {document_id}")
                return True
            else:
                logger.warning(f"Document not found for deletion: {document_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error deleting document {document_id}: {e}")
            return False

