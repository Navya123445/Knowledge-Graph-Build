"""
Clause Repository for Neo4j Graph Access

Provides a clean interface for querying decision atoms and precedent clauses
from the Neo4j knowledge graph. This repository layer abstracts the graph
queries and makes it easy to swap implementations if needed.

Designed for the ClauseAgent RAG workflow:
- Get decision atoms (deal facts) for a matter
- Get precedent clauses by type for RAG prompt building
"""

from typing import Dict, Any, List, Optional
from services.ontology.neo4j_client import Neo4jClient
import logging

logger = logging.getLogger(__name__)


class ClauseRepository:
    """
    Repository for accessing clause-related data from Neo4j.
    
    Provides methods to:
    - Get decision atoms for a matter
    - Get precedent clauses by clause type
    
    This is a minimal, focused repository that handles only the data access
    needed for the ClauseAgent RAG workflow.
    """
    
    def __init__(self, neo4j_client: Neo4jClient):
        """
        Initialize the ClauseRepository with a Neo4jClient.
        
        Args:
            neo4j_client: Neo4jClient instance from services.ontology.neo4j_client
        """
        self.neo4j_client = neo4j_client
        logger.info("ClauseRepository initialized with Neo4jClient")
    
    def get_decision_atoms(self, matter_id: str) -> Dict[str, Any]:
        """
        Get all decision atoms (deal facts) for a specific matter.
        
        Decision atoms are the negotiated facts extracted from documents,
        such as cap percentages, basket amounts, governing law, etc.
        
        Query path: Matter → Document → Clause → DecisionAtom
        
        Args:
            matter_id: The matter identifier
            
        Returns:
            Dictionary mapping decision atom names to their values.
            Example: {"cap_percent": 10.0, "basket_type": "deductible", ...}
            
        Note:
            Returns empty dict if no decision atoms found (does not raise).
        """
        logger.info(f"Fetching decision atoms for matter: {matter_id}")
        
        # TODO: VERIFY SCHEMA WITH NAVYA - Confirm the following:
        # - Node labels: "Matter", "Document", "Clause", "DecisionAtom" (exact case sensitivity)
        # - Relationship types: "MATTER_HAS_DOCUMENT", "DOCUMENT_HAS_CLAUSE", "CLAUSE_HAS_DECISION_ATOM"
        # - Property names on DecisionAtom node: "name", "value", "value_type"
        # - Property name on Matter node: "matter_id"
        
        query = """
        MATCH (m:Matter {matter_id: $matter_id})
        MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
        MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
        MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
        RETURN a.name as name, a.value as value, a.value_type as value_type
        ORDER BY a.name
        """
        
        try:
            # Use Neo4jClient.query() which returns List[Dict[str, Any]]
            records = self.neo4j_client.query(query, {"matter_id": matter_id})
            
            # Convert to dictionary: name -> value
            decision_atoms = {}
            for record in records:
                name = record.get("name")
                value = record.get("value")
                if name is not None:
                    decision_atoms[name] = value
            
            logger.info(f"Found {len(decision_atoms)} decision atoms for matter {matter_id}")
            return decision_atoms
                
        except Exception as e:
            logger.error(f"Error fetching decision atoms for matter {matter_id}: {e}", exc_info=True)
            # Return empty dict on error (fail gracefully)
            return {}
    
    def get_precedent_clauses(
        self,
        clause_type: str,
        current_matter_id: Optional[str] = None,
        limit: int = 3
    ) -> List[Dict[str, Any]]:
        """
        Get precedent clauses of a specific type from the graph.
        
        Precedents are example clauses from past transactions that can be
        used as templates or style guides for drafting new clauses.
        
        Args:
            clause_type: The type of clause to search for
                        (e.g., "indemnity_cap", "indemnification", "warranties")
            current_matter_id: Optional matter ID to exclude from results
                             (prevents using clauses from the same transaction as precedents)
            limit: Maximum number of precedent clauses to return (default: 3)
            
        Returns:
            List of precedent clause dictionaries, each containing:
            - clause_id: Unique identifier
            - clause_type: Type of clause
            - text: The actual clause text (from 'content' or 'text' property)
            - title: Clause title (if available)
            - document_id: Source document ID (if available)
            
        Note:
            Returns empty list if no precedents found (does not raise).
        """
        logger.info(f"Fetching precedent clauses of type: {clause_type} (limit: {limit}, exclude matter: {current_matter_id})")
        
        # TODO: VERIFY SCHEMA WITH NAVYA - Confirm the following:
        # - Node label: "Clause" (exact case sensitivity)
        # - Property names on Clause node:
        #   * "clause_id" (unique identifier)
        #   * "clause_type" (type of clause - verify exact values stored in Neo4j)
        #   * "content" OR "text" (clause text - verify which property name is used)
        #   * "title" (optional - clause title)
        #   * "document_id" (optional - source document)
        #   * "matter_id" (optional - source matter, used for exclusion)
        #   * "created_at" (optional - timestamp for ordering, may not exist on all nodes)
        # - Clause type mapping: verify if "indemnity_cap" maps to ["indemnification", "indemnity", "limitations"]
        
        # Map common clause type aliases to Neo4j clause_type values
        # This helps match user-friendly names to actual stored values
        clause_type_mapping = {
            "indemnity_cap": ["indemnification", "indemnity", "limitations"],
            "rep_no_litigation": ["representations", "warranties", "litigation"],
            # Add more mappings as needed
        }
        
        # Get the clause types to search for
        search_types = clause_type_mapping.get(clause_type, [clause_type])
        
        # Query for precedent clauses
        # Note: We check both 'content' and 'text' properties since the schema might use either
        # We exclude clauses from the current matter to avoid using same-transaction clauses as precedents
        # We handle missing created_at gracefully by using COALESCE with a fallback
        
        # Build query with proper matter exclusion using relationships
        # Clause nodes don't have matter_id directly, so we exclude via Document → Matter path
        if current_matter_id:
            # Exclude clauses that belong to the current matter via Document relationship
            query = """
            MATCH (c:Clause)
            WHERE c.clause_type IN $clause_types
              AND NOT EXISTS {
                MATCH (m:Matter {matter_id: $current_matter_id})
                MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
                MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c)
              }
            RETURN c.clause_id as clause_id,
                   c.clause_type as clause_type,
                   COALESCE(c.content, c.text, '') as text,
                   c.title as title,
                   c.document_id as document_id
            ORDER BY COALESCE(c.created_at, '') DESC
            LIMIT $limit
            """
            query_params = {
                "clause_types": search_types,
                "current_matter_id": current_matter_id,
                "limit": limit
            }
        else:
            # No exclusion needed
            query = """
            MATCH (c:Clause)
            WHERE c.clause_type IN $clause_types
            RETURN c.clause_id as clause_id,
                   c.clause_type as clause_type,
                   COALESCE(c.content, c.text, '') as text,
                   c.title as title,
                   c.document_id as document_id
            ORDER BY COALESCE(c.created_at, '') DESC
            LIMIT $limit
            """
            query_params = {
                "clause_types": search_types,
                "limit": limit
            }
        
        try:
            # Use Neo4jClient.query() which returns List[Dict[str, Any]]
            records = self.neo4j_client.query(query, query_params)
            
            precedents = []
            for record in records:
                precedent = {
                    "clause_id": record.get("clause_id", ""),
                    "clause_type": record.get("clause_type", clause_type),
                    "text": record.get("text", ""),
                    "title": record.get("title", ""),
                    "document_id": record.get("document_id")
                }
                precedents.append(precedent)
            
            logger.info(f"Found {len(precedents)} precedent clauses of type: {clause_type}")
            return precedents
                
        except Exception as e:
            logger.error(f"Error fetching precedent clauses: {e}", exc_info=True)
            # Return empty list on error (fail gracefully)
            return []

