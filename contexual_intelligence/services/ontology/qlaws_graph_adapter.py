"""
QLaws-Graph Adapter

Adapter to integrate qlaws-graph functionality into contextual_intelligence pipeline.
Provides compatibility layer between qlaws-graph API and contextual_intelligence Neo4j operations.
"""

from typing import List, Dict, Optional, Any
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
import logging

logger = logging.getLogger(__name__)


class QLawsGraphAdapter:
    """
    Adapter to use qlaws-graph operations with contextual_intelligence Neo4j client.
    
    This adapter provides:
    1. Compatibility with qlaws-graph document/clause/term schema
    2. Integration with existing contextual_intelligence graph operations
    3. Bridge between simple qlaws-graph operations and complex Matter Graph operations
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        """
        Initialize QLaws Graph Adapter.
        
        Args:
            neo4j_client: Neo4j client instance (creates new one if not provided)
        """
        self.neo4j = neo4j_client or Neo4jClient()
    
    def create_document(self, doc_id: str, title: str, client: str) -> Optional[Dict[str, Any]]:
        """
        Create document (qlaws-graph compatible).
        
        Args:
            doc_id: Document identifier
            title: Document title
            client: Client name
        
        Returns:
            Document node data if successful, None otherwise
        """
        return self.neo4j.create_document_with_terms(doc_id, title, client)
    
    def add_clause(
        self,
        doc_id: str,
        clause_id: str,
        text: str,
        clause_type: str,
        terms: List[Dict[str, Any]]
    ) -> bool:
        """
        Add clause with terms (qlaws-graph compatible).
        
        Args:
            doc_id: Document identifier
            clause_id: Clause identifier
            text: Clause text
            clause_type: Type of clause
            terms: List of term dictionaries with 'name' and optional 'definition'
        
        Returns:
            True if successful, False otherwise
        """
        return self.neo4j.add_clause_with_terms(doc_id, clause_id, text, clause_type, terms)
    
    def get_document_graph(self, doc_id: str) -> List[Dict[str, Any]]:
        """
        Get document graph (qlaws-graph compatible).
        
        Returns the graph structure: Document -> Clauses -> Terms
        
        Args:
            doc_id: Document identifier
        
        Returns:
            List of records containing document, clause, and term data
        """
        return self.neo4j.get_document_graph(doc_id)
    
    def add_term_to_clause(
        self,
        clause_id: str,
        term_name: str,
        definition: Optional[str] = None
    ) -> bool:
        """
        Add a term to a clause.
        
        Args:
            clause_id: Clause identifier
            term_name: Term name
            definition: Optional term definition
        
        Returns:
            True if successful, False otherwise
        """
        return self.neo4j.add_term_to_clause(clause_id, term_name, definition)
    
    def create_full_document(
        self,
        doc_id: str,
        title: str,
        client: str,
        execution_date: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Create a full document with metadata (qlaws-graph DocumentSchema compatible).
        
        Args:
            doc_id: Document identifier
            title: Document title
            client: Client name
            execution_date: Optional execution date
        
        Returns:
            Document node data if successful, None otherwise
        """
        doc = self.create_document(doc_id, title, client)
        if doc and execution_date:
            # Update document with execution date if provided
            query = """
            MATCH (d:Document {doc_id: $doc_id})
            SET d.execution_date = $execution_date
            RETURN d
            """
            try:
                result = self.neo4j.query(query, {"doc_id": doc_id, "execution_date": execution_date})
                if result:
                    return result[0].get("d")
            except Exception as e:
                logger.warning(f"Could not set execution_date: {e}")
        return doc
    
    def get_clauses_for_document(self, doc_id: str) -> List[Dict[str, Any]]:
        """
        Get all clauses for a document.
        
        Args:
            doc_id: Document identifier
        
        Returns:
            List of clause dictionaries
        """
        query = """
        MATCH (d:Document {doc_id: $doc_id})-[:CONTAINS]->(c:Clause)
        RETURN c
        """
        try:
            results = self.neo4j.query(query, {"doc_id": doc_id})
            return [dict(record.get("c", {})) for record in results if record.get("c")]
        except Exception as e:
            logger.error(f"Error getting clauses for document: {e}")
            return []
    
    def get_terms_for_clause(self, clause_id: str) -> List[Dict[str, Any]]:
        """
        Get all terms for a clause.
        
        Args:
            clause_id: Clause identifier
        
        Returns:
            List of term dictionaries
        """
        query = """
        MATCH (c:Clause {clause_id: $clause_id})-[:HAS_TERM]->(t:Term)
        RETURN t
        """
        try:
            results = self.neo4j.query(query, {"clause_id": clause_id})
            return [dict(record.get("t", {})) for record in results if record.get("t")]
        except Exception as e:
            logger.error(f"Error getting terms for clause: {e}")
            return []

