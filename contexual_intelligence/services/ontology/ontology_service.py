"""
Ontology Service

Provides high-level query methods for the Matter Graph.
Handles queries for Decision Atoms, documents, and matter context.
"""

from typing import List, Dict, Any, Optional
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType, DecisionAtomNode, DocumentNode
from config.schemas import DecisionAtom
from config.settings import RAG_HYBRID_ALPHA
import logging
import re
from datetime import datetime

logger = logging.getLogger(__name__)


class OntologyService:
    """
    High-level service for querying the Matter Graph.
    
    Provides methods to:
    - Get Decision Atoms (Deal Facts) for a matter
    - Get Decision Atoms from a document
    - Find precedent documents based on Decision Atoms
    - Get matter context (documents, parties, etc.)
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        """
        Initialize Ontology Service.
        
        Args:
            neo4j_client: Optional Neo4jClient instance
        """
        self.neo4j = neo4j_client or Neo4jClient()
    
    def get_matter_deal_facts(self, matter_id: str, tenant_id: Optional[str] = None) -> List[DecisionAtom]:
        """
        Get all Decision Atoms (Deal Facts) for a matter with optional tenant isolation.
        
        This returns all Decision Atoms across all documents in the matter.
        Used for the Deal Facts panel in the UI.
        
        Args:
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier for isolation
        
        Returns:
            List of DecisionAtom objects (Pydantic models)
        """
        logger.info(f"Getting Deal Facts for matter: {matter_id} (tenant: {tenant_id})")
        
        try:
            # FIXED: Query with optional tenant_id matching - tenant_id might be None or not set on nodes
            # Try with tenant_id first if provided, then fallback to matter_id only
            decision_atoms = []
            seen_atom_ids = set()
            
            # First attempt: Query with tenant_id if provided
            if tenant_id:
                query = """
                MATCH (a:DecisionAtom {matter_id: $matter_id})
                WHERE a.tenant_id = $tenant_id OR a.tenant_id IS NULL
                RETURN a
                ORDER BY a.name, a.created_at
                """
                params = {"matter_id": matter_id, "tenant_id": tenant_id}
            else:
                query = """
                MATCH (a:DecisionAtom {matter_id: $matter_id})
                RETURN a
                ORDER BY a.name, a.created_at
                """
                params = {"matter_id": matter_id}
            
            results = self.neo4j.query(query, params)
            
            for record in results:
                atom_data = record.get("a", {})
                if atom_data:
                    # Convert Neo4j node to DecisionAtom Pydantic model
                    atom_id = atom_data.get("atom_id") or atom_data.get("id")
                    if atom_id and atom_id not in seen_atom_ids:
                        decision_atom = self._node_to_decision_atom(atom_data)
                        if decision_atom:
                            decision_atoms.append(decision_atom)
                            seen_atom_ids.add(atom_id)
            
            # Fallback: If no results and tenant_id was provided, try without tenant_id filter
            if len(decision_atoms) == 0 and tenant_id:
                logger.debug(f"No Decision Atoms found with tenant_id={tenant_id}, trying without tenant filter...")
                fallback_query = """
                MATCH (a:DecisionAtom {matter_id: $matter_id})
                RETURN a
                ORDER BY a.name, a.created_at
                """
                fallback_params = {"matter_id": matter_id}
                
                fallback_results = self.neo4j.query(fallback_query, fallback_params)
                for record in fallback_results:
                    atom_data = record.get("a", {})
                    if atom_data:
                        atom_id = atom_data.get("atom_id") or atom_data.get("id")
                        if atom_id and atom_id not in seen_atom_ids:
                            decision_atom = self._node_to_decision_atom(atom_data)
                            if decision_atom:
                                decision_atoms.append(decision_atom)
                                seen_atom_ids.add(atom_id)
                                logger.debug(f"Found DecisionAtom via fallback query: {atom_id} ({atom_data.get('name')})")
            
            logger.info(f"Found {len(decision_atoms)} Decision Atoms for matter {matter_id}")
            return decision_atoms
            
        except Exception as e:
            logger.error(f"Error getting Deal Facts for matter {matter_id}: {e}", exc_info=True)
            return []
    
    def get_document_info(self, document_id: str) -> Optional[Dict[str, Any]]:
        """
        Get document information including title and type.
        
        Args:
            document_id: Document identifier
        
        Returns:
            Dictionary with document info or None if not found
        """
        try:
            query = """
            MATCH (d:Document {document_id: $document_id})
            RETURN d.title as title, d.document_type as document_type, 
                   d.id as id, d.matter_id as matter_id
            LIMIT 1
            """
            results = self.neo4j.query(query, {"document_id": document_id})
            if results:
                return dict(results[0])
            return None
        except Exception as e:
            logger.error(f"Error getting document info: {e}", exc_info=True)
            return None
    
    def get_document_terms(self, document_id: str) -> List[DecisionAtom]:
        """
        Get all Decision Atoms from a specific document.
        
        Args:
            document_id: Document identifier
        
        Returns:
            List of DecisionAtom objects from the document
        """
        logger.info(f"Getting Decision Atoms from document: {document_id}")
        
        try:
            # Query: Get all DecisionAtom nodes connected to this document
            # Include both clause-based and direct document relationships
            query = """
            MATCH (d:Document {document_id: $document_id})
            OPTIONAL MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)-[:CLAUSE_HAS_DECISION_ATOM]->(a1:DecisionAtom)
            OPTIONAL MATCH (d)-[:DOCUMENT_HAS_DECISION_ATOM]->(a2:DecisionAtom)
            WITH DISTINCT COALESCE(a1, a2) as a
            WHERE a IS NOT NULL
            RETURN a
            ORDER BY a.name, a.created_at
            """
            
            results = self.neo4j.query(query, {"document_id": document_id})
            
            decision_atoms = []
            target_business_atoms = []
            for record in results:
                atom_data = record.get("a", {})
                if atom_data:
                    decision_atom = self._node_to_decision_atom(atom_data)
                    if decision_atom:
                        decision_atoms.append(decision_atom)
                        # Log target_company and business_name atoms specifically
                        if decision_atom.name.lower() in ["target_company", "business_name"]:
                            target_business_atoms.append(decision_atom)
            
            # Fallback: If no results or missing target_company/business_name, try querying by document_id property
            if len(decision_atoms) == 0 or len(target_business_atoms) == 0:
                logger.debug(f"Trying fallback query for document {document_id}...")
                fallback_query = """
                MATCH (a:DecisionAtom {document_id: $document_id})
                RETURN a
                ORDER BY a.name, a.created_at
                """
                fallback_results = self.neo4j.query(fallback_query, {"document_id": document_id})
                seen_atom_ids = {a.atom_id for a in decision_atoms}
                
                for record in fallback_results:
                    atom_data = record.get("a", {})
                    if atom_data:
                        atom_id = atom_data.get("atom_id") or atom_data.get("id")
                        if atom_id and atom_id not in seen_atom_ids:
                            decision_atom = self._node_to_decision_atom(atom_data)
                            if decision_atom:
                                decision_atoms.append(decision_atom)
                                seen_atom_ids.add(atom_id)
                                if decision_atom.name.lower() in ["target_company", "business_name"]:
                                    target_business_atoms.append(decision_atom)
                                    logger.debug(f"Found DecisionAtom via fallback query: {atom_id} ({decision_atom.name})")
            
            logger.info(f"Found {len(decision_atoms)} Decision Atoms in document {document_id}")
            if target_business_atoms:
                for atom in target_business_atoms:
                    logger.info(f"[DEBUG] Retrieved {atom.name} atom from Neo4j: value='{atom.value}', type={atom.value_type}")
            else:
                logger.warning(f"[DEBUG] ✗ No target_company or business_name atoms found in Neo4j for document {document_id}")
            return decision_atoms
            
        except Exception as e:
            logger.error(f"Error getting Decision Atoms from document {document_id}: {e}", exc_info=True)
            return []
    
    def find_precedent_documents(
        self,
        source_terms: List[Dict[str, Any]],
        document_type: Optional[str] = None,
        tenant_id: str = "default",
        query_text: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Find precedent documents using hybrid search: structured (Decision Atoms) + vector (semantic).
        
        Enhanced matching:
        - cap_percent: within 5% range
        - basket_type: exact match
        - industry: exact match
        - Other numeric atoms: within reasonable range
        - Vector similarity: semantic similarity of clause content
        
        Args:
            source_terms: List of Decision Atoms to match (e.g., [{"name": "cap_percent", "value": 15.0}])
            document_type: Optional document type filter (e.g., "SPA", "LOI")
            tenant_id: Tenant identifier for multi-tenancy
            query_text: Optional text query for vector search (if not provided, uses Decision Atoms)
        
        Returns:
            List of document dictionaries with similarity scores and matched atoms
        """
        logger.info(f"Finding precedent documents for {len(source_terms)} Decision Atoms (hybrid search: structured + vector)")
        
        # Try hybrid search if query_text provided or embeddings available
        if query_text:
            return self._find_precedents_hybrid(source_terms, document_type, tenant_id, query_text)
        else:
            # Fallback to structured-only search
            return self._find_precedents_structured(source_terms, document_type, tenant_id)
    
    def _find_precedents_hybrid(
        self,
        source_terms: List[Dict[str, Any]],
        document_type: Optional[str] = None,
        tenant_id: str = "default",
        query_text: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Hybrid search: combines structured (Decision Atoms) and vector (semantic) search.
        """
        try:
            from services.generation.embedding_service import EmbeddingService
            embedding_service = EmbeddingService()
        except Exception as e:
            logger.warning(f"Could not initialize embedding service for hybrid search: {e}. Falling back to structured search.")
            return self._find_precedents_structured(source_terms, document_type, tenant_id)
        
        # Generate query embedding
        if not query_text:
            # Build query text from Decision Atoms (limit to prevent token overflow)
            query_parts = [f"{term.get('name', '')}: {term.get('value', '')}" for term in source_terms[:30]]  # Limit to 30 terms
            query_text = " ".join(query_parts)
        
        # FIX: Truncate query_text to prevent token limit errors (24,000 chars ≈ 6000 tokens, safe margin)
        MAX_QUERY_CHARS = 24000
        if len(query_text) > MAX_QUERY_CHARS:
            logger.warning(f"Query text too long ({len(query_text)} chars), truncating to {MAX_QUERY_CHARS} chars for embedding")
            query_text = query_text[:MAX_QUERY_CHARS]
        
        try:
            query_embedding = embedding_service.generate_embedding(query_text)
        except Exception as e:
            logger.warning(f"Could not generate query embedding: {e}. Falling back to structured search.")
            return self._find_precedents_structured(source_terms, document_type, tenant_id)
        
        # Build hybrid query: vector similarity + structured matching
        conditions = []
        params = {
            "tenant_id": tenant_id,
            "source_terms": source_terms,
            "query_embedding": query_embedding
        }
        
        if document_type:
            conditions.append("d.document_type = $document_type")
            params["document_type"] = document_type
        
        where_clause = " AND ".join(conditions) if conditions else ""
        if where_clause:
            where_clause = "WHERE " + where_clause
        
        # Hybrid query: vector similarity + Decision Atom matching
        # Note: Neo4j vector similarity uses db.index.vector.queryNodes() in 5.11+
        # For compatibility, we'll do vector similarity in Python after fetching
        query = f"""
        MATCH (d:Document)
        MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
        WHERE c.embedding IS NOT NULL
        {where_clause.replace("WHERE", "AND") if where_clause else ""}
        OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
        WITH d, c, COLLECT(DISTINCT a) as atoms
        RETURN d, c, atoms
        LIMIT 50
        """
        
        results = self.neo4j.query(query, params)
        
        # Calculate hybrid scores
        document_scores = {}  # document_id -> {structured_score, vector_score, combined_score, ...}
        
        for record in results:
            doc_data = record.get("d", {})
            clause_data = record.get("c", {})
            atoms = record.get("atoms", [])
            
            if not doc_data or not clause_data:
                continue
            
            doc_id = doc_data.get("document_id")
            clause_embedding = clause_data.get("embedding")
            
            if not clause_embedding:
                continue
            
            # Calculate vector similarity
            try:
                vector_similarity = self._cosine_similarity(query_embedding, clause_embedding)
            except:
                vector_similarity = 0.0
            
            # Calculate structured similarity (Decision Atom matching)
            structured_score = 0.0
            matched_atoms = []
            value_matches = 0
            
            for term in source_terms:
                term_name = term.get("name")
                term_value = term.get("value")
                
                for atom in atoms:
                    if atom.get("name") == term_name:
                        atom_value = atom.get("value")
                        atom_value_type = atom.get("value_type", "")
                        
                        is_match = self._check_atom_value_match(term_name, term_value, atom_value, atom_value_type)
                        if is_match:
                            matched_atoms.append(term_name)
                            value_matches += 1
                            break
            
            if source_terms:
                structured_score = float(value_matches) / float(len(source_terms))
            
            # Combine scores: RAG_HYBRID_ALPHA = weight for vector, (1-alpha) = weight for structured
            alpha = RAG_HYBRID_ALPHA
            combined_score = (alpha * vector_similarity) + ((1 - alpha) * structured_score)
            
            # Aggregate by document (take best clause score per document)
            if doc_id not in document_scores or combined_score > document_scores[doc_id]["combined_score"]:
                document_scores[doc_id] = {
                    "document_id": doc_id,
                    "title": doc_data.get("title"),
                    "document_type": doc_data.get("document_type"),
                    "matter_id": doc_data.get("matter_id"),
                    "structured_score": structured_score,
                    "vector_score": vector_similarity,
                    "combined_score": combined_score,
                    "matched_atoms": matched_atoms,
                    "created_at": doc_data.get("created_at")
                }
        
        # Convert to list and sort by combined score
        precedent_docs = list(document_scores.values())
        precedent_docs.sort(key=lambda x: x["combined_score"], reverse=True)
        precedent_docs = precedent_docs[:10]  # Top 10
        
        # Get clauses for each document
        for doc in precedent_docs:
            doc["clauses"] = self._get_document_clauses(doc["document_id"])
            doc["similarity_score"] = doc["combined_score"]  # For backward compatibility
            doc["matches"] = len(doc["matched_atoms"])
            doc["total_terms"] = len(source_terms)
        
        logger.info(f"Found {len(precedent_docs)} precedent documents (hybrid search)")
        return precedent_docs
    
    def _find_precedents_structured(
        self,
        source_terms: List[Dict[str, Any]],
        document_type: Optional[str] = None,
        tenant_id: str = "default"
    ) -> List[Dict[str, Any]]:
        """
        Structured search only (original implementation).
        """
        logger.info(f"Using structured search only for {len(source_terms)} Decision Atoms")
        
        try:
            if not source_terms:
                logger.warning("No source terms provided for precedent search")
                return []
            
            # Build enhanced matching query
            conditions = []
            params = {
                "tenant_id": tenant_id,
                "source_terms": source_terms
            }
            
            if document_type:
                conditions.append("d.document_type = $document_type")
                params["document_type"] = document_type
            
            where_clause = " AND ".join(conditions) if conditions else ""
            if where_clause:
                where_clause = "WHERE " + where_clause
            
            query = f"""
            MATCH (d:Document)
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
            {where_clause}
            WITH d, COLLECT(DISTINCT a) as atoms
            WITH d, atoms,
                 SIZE([term IN $source_terms WHERE 
                       ANY(atom IN atoms WHERE atom.name = term.name)]) as matches,
                 SIZE($source_terms) as total_terms
            WHERE matches > 0
            RETURN d, atoms, matches, total_terms
            ORDER BY matches DESC
            LIMIT 20
            """
            
            results = self.neo4j.query(query, params)
            
            precedent_docs = []
            for record in results:
                doc_data = record.get("d", {})
                atoms = record.get("atoms", [])
                matches = record.get("matches", 0)
                total_terms = record.get("total_terms", 0)
                
                if not doc_data:
                    continue
                
                # Calculate enhanced similarity with value-based matching
                matched_atoms = []
                value_matches = 0
                
                for term in source_terms:
                    term_name = term.get("name")
                    term_value = term.get("value")
                    
                    for atom in atoms:
                        if atom.get("name") == term_name:
                            atom_value = atom.get("value")
                            atom_value_type = atom.get("value_type", "")
                            
                            is_match = self._check_atom_value_match(term_name, term_value, atom_value, atom_value_type)
                            if is_match:
                                matched_atoms.append(term_name)
                                value_matches += 1
                                break
                
                similarity_score = float(value_matches) / float(total_terms) if total_terms > 0 else 0.0
                
                if value_matches > 0:
                    clauses = self._get_document_clauses(doc_data.get("document_id"))
                    
                    precedent_docs.append({
                        "document_id": doc_data.get("document_id"),
                        "title": doc_data.get("title"),
                        "document_type": doc_data.get("document_type"),
                        "matter_id": doc_data.get("matter_id"),
                        "similarity_score": similarity_score,
                        "matches": value_matches,
                        "total_terms": int(total_terms),
                        "matched_atoms": matched_atoms,
                        "clauses": clauses,
                        "created_at": doc_data.get("created_at")
                    })
            
            precedent_docs.sort(key=lambda x: x["similarity_score"], reverse=True)
            precedent_docs = precedent_docs[:10]
            
            logger.info(f"Found {len(precedent_docs)} precedent documents (structured search)")
            return precedent_docs
            
        except Exception as e:
            logger.error(f"Error finding precedent documents: {e}", exc_info=True)
            return []
    
    def _check_atom_value_match(
        self,
        term_name: str,
        term_value: Any,
        atom_value: Any,
        atom_value_type: str
    ) -> bool:
        """Check if atom value matches term value based on type."""
        if term_name == "cap_percent" and atom_value_type == "float":
            try:
                val = float(atom_value)
                term_val = float(term_value)
                return abs(val - term_val) <= 5.0
            except:
                return False
        
        elif term_name == "escrow_percent" and atom_value_type == "float":
            try:
                val = float(atom_value)
                term_val = float(term_value)
                return abs(val - term_val) <= 3.0
            except:
                return False
        
        elif term_name == "survival_general_months" and atom_value_type == "int":
            try:
                val = int(atom_value)
                term_val = int(term_value)
                return abs(val - term_val) <= 6
            except:
                return False
        
        elif term_name in ["basket_type", "industry"] and atom_value_type == "string":
            return str(atom_value) == str(term_value)
        
        elif atom_value_type in ["float", "int"]:
            try:
                val = float(atom_value)
                term_val = float(term_value)
                return abs(val - term_val) <= term_val * 0.1
            except:
                return False
        
        return False
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        try:
            import numpy as np
            vec1_array = np.array(vec1)
            vec2_array = np.array(vec2)
            dot_product = np.dot(vec1_array, vec2_array)
            norm1 = np.linalg.norm(vec1_array)
            norm2 = np.linalg.norm(vec2_array)
            if norm1 == 0 or norm2 == 0:
                return 0.0
            return float(dot_product / (norm1 * norm2))
        except ImportError:
            # Fallback without numpy
            dot_product = sum(a * b for a, b in zip(vec1, vec2))
            norm1 = sum(a * a for a in vec1) ** 0.5
            norm2 = sum(b * b for b in vec2) ** 0.5
            if norm1 == 0 or norm2 == 0:
                return 0.0
            return float(dot_product / (norm1 * norm2))
        
        try:
            if not source_terms:
                logger.warning("No source terms provided for precedent search")
                return []
            
            # Build enhanced matching query
            # Match Decision Atoms with intelligent value comparison
            conditions = []
            params = {
                "tenant_id": tenant_id,
                "source_terms": source_terms
            }
            
            if document_type:
                conditions.append("d.document_type = $document_type")
                params["document_type"] = document_type
            
            where_clause = " AND ".join(conditions) if conditions else ""
            if where_clause:
                where_clause = "WHERE " + where_clause
            
            # Enhanced query with value-based matching
            # Simplified approach: match atom names first, then filter by value similarity in Python
            # This is more reliable than complex Cypher queries
            query = f"""
            MATCH (d:Document)
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
            {where_clause}
            WITH d, COLLECT(DISTINCT a) as atoms
            WITH d, atoms,
                 SIZE([term IN $source_terms WHERE 
                       ANY(atom IN atoms WHERE atom.name = term.name)]) as matches,
                 SIZE($source_terms) as total_terms
            WHERE matches > 0
            RETURN d, atoms, matches, total_terms
            ORDER BY matches DESC
            LIMIT 20
            """
            
            results = self.neo4j.query(query, params)
            
            precedent_docs = []
            for record in results:
                doc_data = record.get("d", {})
                atoms = record.get("atoms", [])
                matches = record.get("matches", 0)
                total_terms = record.get("total_terms", 0)
                
                if not doc_data:
                    continue
                
                # Calculate enhanced similarity with value-based matching
                matched_atoms = []
                value_matches = 0
                
                for term in source_terms:
                    term_name = term.get("name")
                    term_value = term.get("value")
                    
                    # Find matching atom
                    for atom in atoms:
                        if atom.get("name") == term_name:
                            atom_value = atom.get("value")
                            atom_value_type = atom.get("value_type", "")
                            
                            # Check value similarity based on type
                            is_match = False
                            
                            if term_name == "cap_percent" and atom_value_type == "float":
                                # Within 5% range
                                try:
                                    val = float(atom_value)
                                    term_val = float(term_value)
                                    is_match = abs(val - term_val) <= 5.0
                                except:
                                    is_match = False
                            
                            elif term_name == "escrow_percent" and atom_value_type == "float":
                                # Within 3% range
                                try:
                                    val = float(atom_value)
                                    term_val = float(term_value)
                                    is_match = abs(val - term_val) <= 3.0
                                except:
                                    is_match = False
                            
                            elif term_name == "survival_general_months" and atom_value_type == "int":
                                # Within 6 months
                                try:
                                    val = int(atom_value)
                                    term_val = int(term_value)
                                    is_match = abs(val - term_val) <= 6
                                except:
                                    is_match = False
                            
                            elif term_name in ["basket_type", "industry"] and atom_value_type == "string":
                                # Exact match
                                is_match = str(atom_value) == str(term_value)
                            
                            elif atom_value_type in ["float", "int"]:
                                # Within 10% range for other numeric values
                                try:
                                    val = float(atom_value)
                                    term_val = float(term_value)
                                    is_match = abs(val - term_val) <= term_val * 0.1
                                except:
                                    is_match = False
                            
                            if is_match:
                                matched_atoms.append(term_name)
                                value_matches += 1
                                break
                
                # Calculate similarity score
                similarity_score = float(value_matches) / float(total_terms) if total_terms > 0 else 0.0
                
                # Only include if we have value matches (not just name matches)
                if value_matches > 0:
                    # Get clauses from this document for precedent context
                    clauses = self._get_document_clauses(doc_data.get("document_id"))
                    
                    precedent_docs.append({
                        "document_id": doc_data.get("document_id"),
                        "title": doc_data.get("title"),
                        "document_type": doc_data.get("document_type"),
                        "matter_id": doc_data.get("matter_id"),
                        "similarity_score": similarity_score,
                        "matches": value_matches,
                        "total_terms": int(total_terms),
                        "matched_atoms": matched_atoms,
                        "clauses": clauses,  # Include clauses for precedent context
                        "created_at": doc_data.get("created_at")
                    })
            
            # Sort by similarity score and limit
            precedent_docs.sort(key=lambda x: x["similarity_score"], reverse=True)
            precedent_docs = precedent_docs[:10]  # Top 10
            
            logger.info(f"Found {len(precedent_docs)} precedent documents")
            return precedent_docs
            
        except Exception as e:
            logger.error(f"Error finding precedent documents: {e}", exc_info=True)
            return []
    
    def _get_document_clauses(self, document_id: str) -> List[Dict[str, Any]]:
        """
        Get clauses from a document for precedent context.
        
        Args:
            document_id: Document identifier
        
        Returns:
            List of clause dictionaries
        """
        try:
            query = """
            MATCH (d:Document {document_id: $document_id})
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            WHERE c.clause_type IN ['indemnification', 'limitations', 'survival', 'escrow']
            RETURN c
            ORDER BY c.created_at
            LIMIT 5
            """
            
            results = self.neo4j.query(query, {"document_id": document_id})
            
            clauses = []
            for record in results:
                clause_data = record.get("c", {})
                if clause_data:
                    clauses.append({
                        "clause_id": clause_data.get("clause_id"),
                        "title": clause_data.get("title"),
                        "clause_type": clause_data.get("clause_type"),
                        "content": clause_data.get("content", "")[:500]  # First 500 chars
                    })
            
            return clauses
            
        except Exception as e:
            logger.warning(f"Error getting clauses for document {document_id}: {e}")
            return []
    
    def get_matter_context(self, matter_id: str) -> Dict[str, Any]:
        """
        Get comprehensive context for a matter.
        
        Returns:
            Dictionary with:
            - matter: Matter details
            - documents: List of documents
            - decision_atoms: List of Decision Atoms
            - parties: List of parties (if available)
            - summary: Summary statistics
        """
        logger.info(f"Getting matter context for: {matter_id}")
        
        try:
            context = {
                "matter_id": matter_id,
                "matter": None,
                "documents": [],
                "decision_atoms": [],
                "parties": [],
                "summary": {
                    "document_count": 0,
                    "clause_count": 0,
                    "decision_atom_count": 0,
                    "party_count": 0
                }
            }
            
            # Get matter details
            matter_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            RETURN m
            """
            matter_results = self.neo4j.query(matter_query, {"matter_id": matter_id})
            if matter_results:
                context["matter"] = dict(matter_results[0].get("m", {}))
            
            # Get documents
            docs_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            RETURN d
            ORDER BY d.created_at DESC
            """
            docs_results = self.neo4j.query(docs_query, {"matter_id": matter_id})
            for record in docs_results:
                doc_data = record.get("d", {})
                if doc_data:
                    context["documents"].append({
                        "document_id": doc_data.get("document_id"),
                        "title": doc_data.get("title"),
                        "document_type": doc_data.get("document_type"),
                        "created_at": doc_data.get("created_at")
                    })
            context["summary"]["document_count"] = len(context["documents"])
            
            # Get Decision Atoms
            context["decision_atoms"] = self.get_matter_deal_facts(matter_id)
            context["summary"]["decision_atom_count"] = len(context["decision_atoms"])
            
            # Get clauses count
            clauses_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            RETURN COUNT(c) as clause_count
            """
            clauses_results = self.neo4j.query(clauses_query, {"matter_id": matter_id})
            if clauses_results:
                context["summary"]["clause_count"] = clauses_results[0].get("clause_count", 0)
            
            # Get parties (if available)
            parties_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:PARTY_TO_MATTER]->(p:Party)
            RETURN p
            """
            parties_results = self.neo4j.query(parties_query, {"matter_id": matter_id})
            for record in parties_results:
                party_data = record.get("p", {})
                if party_data:
                    context["parties"].append({
                        "party_id": party_data.get("party_id"),
                        "name": party_data.get("name"),
                        "party_type": party_data.get("party_type")
                    })
            context["summary"]["party_count"] = len(context["parties"])
            
            logger.info(f"Matter context retrieved: {context['summary']}")
            return context
            
        except Exception as e:
            logger.error(f"Error getting matter context for {matter_id}: {e}", exc_info=True)
            return {
                "matter_id": matter_id,
                "error": str(e),
                "documents": [],
                "decision_atoms": [],
                "summary": {}
            }
    
    def _node_to_decision_atom(self, node_data: Dict[str, Any]) -> Optional[DecisionAtom]:
        """
        Convert Neo4j node data to DecisionAtom Pydantic model.
        
        Args:
            node_data: Dictionary with node properties from Neo4j
        
        Returns:
            DecisionAtom object or None if conversion fails
        """
        try:
            # Parse value based on value_type with enhanced monetary extraction
            value = node_data.get("value")
            value_type = node_data.get("value_type", "string")
            
            # Convert value to appropriate type
            if value_type == "float":
                if isinstance(value, str):
                    # Try direct conversion first (for plain number strings like "103650423.5")
                    try:
                        # Remove commas and try direct float conversion
                        clean_value = value.replace(',', '').strip()
                        value = float(clean_value)
                    except (ValueError, AttributeError):
                        # If direct conversion fails, try enhanced monetary extraction
                        value = self._extract_monetary_value(value)
                else:
                    value = float(value) if value else None
            elif value_type == "int":
                if isinstance(value, str):
                    # Handle float strings like '30.0' - convert to float first, then int
                    try:
                        value = int(float(value))
                    except (ValueError, TypeError):
                        value = None
                elif value is not None:
                    try:
                        value = int(value)
                    except (ValueError, TypeError):
                        value = None
                else:
                    value = None
            elif value_type == "boolean":
                value = str(value).lower() in ["true", "1", "yes"]
            # else: keep as string
            
            # Parse dates
            created_at = node_data.get("created_at")
            updated_at = node_data.get("updated_at")
            
            if isinstance(created_at, str):
                try:
                    created_at = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                except:
                    created_at = datetime.now()
            elif not created_at:
                created_at = datetime.now()
            
            if isinstance(updated_at, str):
                try:
                    updated_at = datetime.fromisoformat(updated_at.replace('Z', '+00:00'))
                except:
                    updated_at = datetime.now()
            elif not updated_at:
                updated_at = datetime.now()
            
            # Parse metadata - handle both dict and JSON string
            metadata = node_data.get("metadata", {})
            if isinstance(metadata, str):
                try:
                    import json
                    metadata = json.loads(metadata)
                except (json.JSONDecodeError, TypeError):
                    logger.warning(f"Failed to parse metadata as JSON, using empty dict: {metadata[:100] if len(str(metadata)) > 100 else metadata}")
                    metadata = {}
            elif not isinstance(metadata, dict):
                metadata = {}
            
            decision_atom = DecisionAtom(
                atom_id=node_data.get("atom_id") or node_data.get("id"),
                name=node_data.get("name"),
                value=value,
                value_type=value_type,
                source_type=node_data.get("source_type", "unknown"),
                source_ref=node_data.get("source_ref"),
                confidence_score=float(node_data.get("confidence_score", 0.0)),
                matter_id=node_data.get("matter_id"),
                clause_id=node_data.get("clause_id"),
                tenant_id=node_data.get("tenant_id", "default"),
                created_at=created_at,
                updated_at=updated_at,
                metadata=metadata
            )
            
            return decision_atom
        except Exception as e:
            logger.warning(f"Error converting node to DecisionAtom: {e}")
            return None
    
    def _extract_monetary_value(self, value_str: str) -> Optional[float]:
        """
        Extract monetary value from string with enhanced pattern matching.
        
        Handles formats like:
        - "EUR 107,500,000.00" → 107500000.0
        - "Enterprise Value EUR 107,500,000" → 107500000.0
        - "107.5 million" → 107500000.0
        - "107,500,000" → 107500000.0
        """
        if not value_str or not isinstance(value_str, str):
            return None
        
        try:
            # Pattern 1: Currency code + number (EUR 107,500,000.00)
            money_pattern = r'(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)'
            match = re.search(money_pattern, value_str, re.IGNORECASE)
            if match:
                amount_str = match.group(2).replace(',', '')
                return float(amount_str)
            
            # Pattern 2: Enterprise Value format
            enterprise_pattern = r'Enterprise\s+Value\s+(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)'
            match = re.search(enterprise_pattern, value_str, re.IGNORECASE)
            if match:
                amount_str = match.group(2).replace(',', '')
                return float(amount_str)
            
            # Pattern 3: Million suffix (107.5 million)
            million_pattern = r'(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(?:million|Million|M\b)'
            match = re.search(million_pattern, value_str, re.IGNORECASE)
            if match:
                amount_str = match.group(1).replace(',', '')
                return float(amount_str) * 1000000
            
            # Pattern 4: Simple number with commas
            number_match = re.search(r'(\d{1,3}(?:,\d{3})*(?:\.\d+)?)', value_str)
            if number_match:
                amount_str = number_match.group(1).replace(',', '')
                return float(amount_str)
            
            # Fallback: Simple number extraction
            number_match = re.search(r'[\d.]+', value_str)
            return float(number_match.group()) if number_match else None
        except (ValueError, TypeError):
            return None
    
    def get_decision_atoms_dict(self, matter_id: str) -> Dict[str, Any]:
        """
        Get all decision atoms (deal facts) for a specific matter as a simple dictionary.
        
        This is a convenience method that returns decision atoms in a simple name->value format,
        useful for RAG prompt building. For structured access, use get_matter_deal_facts() instead.
        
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
        logger.info(f"Fetching decision atoms (dict format) for matter: {matter_id}")
        
        query = """
        MATCH (m:Matter {matter_id: $matter_id})
        MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
        MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
        MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
        RETURN a.name as name, a.value as value, a.value_type as value_type
        ORDER BY a.name
        """
        
        try:
            records = self.neo4j.query(query, {"matter_id": matter_id})
            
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
        
        # Map common clause type aliases to Neo4j clause_type values
        clause_type_mapping = {
            "indemnity_cap": ["indemnification", "indemnity", "limitations"],
            "rep_no_litigation": ["representations", "warranties", "litigation"],
            # Add more mappings as needed
        }
        
        # Get the clause types to search for
        search_types = clause_type_mapping.get(clause_type, [clause_type])
        
        # Build query with proper matter exclusion using relationships
        if current_matter_id:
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
            records = self.neo4j.query(query, query_params)
            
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
            return []
    
    def get_deal_summary(self, matter_id: str, tenant_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Get deal summary read model for a matter.
        
        Returns: Parties, subject, key economics, key dates.
        Powers: Deal Summary View
        
        Args:
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier
        
        Returns:
            Dictionary with deal summary information
        """
        logger.info(f"Getting deal summary for matter: {matter_id}")
        
        try:
            # Get parties
            parties_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_PARTY]->(p:Party)
            RETURN p.name as name, p.role as role, p.party_type as party_type
            ORDER BY p.role, p.name
            """
            parties = self.neo4j.query(parties_query, {"matter_id": matter_id})
            
            # Get key economics (purchase price, currency, etc.)
            economics_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_DECISION_ATOM]->(a:DecisionAtom)
            WHERE a.name IN ['purchase_price', 'currency', 'enterprise_value', 'consideration']
            RETURN a.name as name, a.value as value, a.value_type as value_type
            """
            economics = self.neo4j.query(economics_query, {"matter_id": matter_id})
            
            # Get key dates
            dates_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_DECISION_ATOM]->(a:DecisionAtom)
            WHERE a.name IN ['closing_date', 'signing_date', 'effective_date', 'target_closing_date']
            RETURN a.name as name, a.value as value
            """
            dates = self.neo4j.query(dates_query, {"matter_id": matter_id})
            
            # Get subject (from matter or documents)
            subject_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            OPTIONAL MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            RETURN m.subject as subject, m.description as description,
                   COLLECT(DISTINCT d.title) as document_titles
            LIMIT 1
            """
            subject_result = self.neo4j.query(subject_query, {"matter_id": matter_id})
            subject_data = subject_result[0] if subject_result else {}
            
            return {
                "matter_id": matter_id,
                "parties": [dict(p) for p in parties],
                "subject": subject_data.get("subject") or subject_data.get("description", ""),
                "document_titles": subject_data.get("document_titles", []),
                "key_economics": {e["name"]: e["value"] for e in economics},
                "key_dates": {d["name"]: d["value"] for d in dates}
            }
        except Exception as e:
            logger.error(f"Error getting deal summary: {e}", exc_info=True)
            return {
                "matter_id": matter_id,
                "parties": [],
                "subject": "",
                "document_titles": [],
                "key_economics": {},
                "key_dates": {}
            }
    
    def get_indemnity_terms(self, matter_id: str, tenant_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Get indemnity terms read model for a matter.
        
        Returns: Cap, basket, survival, scope, exclusions.
        Includes evidence and provenance.
        
        Args:
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier
        
        Returns:
            Dictionary with indemnity terms
        """
        logger.info(f"Getting indemnity terms for matter: {matter_id}")
        
        try:
            # Get indemnity-related decision atoms
            query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_DECISION_ATOM]->(a:DecisionAtom)
            WHERE a.name IN ['cap_percent', 'basket_type', 'basket_amount', 
                            'survival_general_months', 'survival_fundamental_months',
                            'indemnity_scope', 'indemnity_exclusions']
            RETURN a.name as name, a.value as value, a.value_type as value_type,
                   a.confidence_score as confidence, a.source_ref as source_ref
            """
            atoms = self.neo4j.query(query, {"matter_id": matter_id})
            
            # Get evidence spans
            evidence_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_DECISION_ATOM]->(a:DecisionAtom)
            MATCH (a)-[:SUPPORTED_BY]->(e:Evidence)
            WHERE a.name IN ['cap_percent', 'basket_type', 'basket_amount', 
                            'survival_general_months', 'survival_fundamental_months']
            RETURN a.name as atom_name, e.text as evidence_text, e.start as start, e.end as end
            """
            evidence = self.neo4j.query(evidence_query, {"matter_id": matter_id})
            
            terms = {atom["name"]: atom["value"] for atom in atoms}
            evidence_map = defaultdict(list)
            for ev in evidence:
                evidence_map[ev["atom_name"]].append({
                    "text": ev.get("evidence_text", ""),
                    "start": ev.get("start"),
                    "end": ev.get("end")
                })
            
            return {
                "matter_id": matter_id,
                "cap_percent": terms.get("cap_percent"),
                "basket_type": terms.get("basket_type"),
                "basket_amount": terms.get("basket_amount"),
                "survival_general_months": terms.get("survival_general_months"),
                "survival_fundamental_months": terms.get("survival_fundamental_months"),
                "scope": terms.get("indemnity_scope"),
                "exclusions": terms.get("indemnity_exclusions"),
                "evidence": dict(evidence_map),
                "confidence_scores": {atom["name"]: atom.get("confidence", 0.0) for atom in atoms}
            }
        except Exception as e:
            logger.error(f"Error getting indemnity terms: {e}", exc_info=True)
            return {
                "matter_id": matter_id,
                "cap_percent": None,
                "basket_type": None,
                "basket_amount": None,
                "survival_general_months": None,
                "survival_fundamental_months": None,
                "scope": None,
                "exclusions": None,
                "evidence": {},
                "confidence_scores": {}
            }
    
    def get_conditions_precedent(self, matter_id: str, tenant_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Get conditions precedent read model for a matter.
        
        Returns: All CPs with deliverables and responsible parties.
        Includes dependencies and timing.
        
        Args:
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier
        
        Returns:
            List of condition precedent dictionaries
        """
        logger.info(f"Getting conditions precedent for matter: {matter_id}")
        
        try:
            # Get ConditionPrecedent nodes with full relationships
            query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
            WHERE a.name CONTAINS 'condition_precedent' OR a.name CONTAINS 'cp_'
            WITH DISTINCT a, c, d
            OPTIONAL MATCH (cp:ConditionPrecedent)
            WHERE cp.document_id = d.id AND cp.name = a.name
            OPTIONAL MATCH (cp)-[:REQUIRES]->(deliverable:DeliverableObject)
            OPTIONAL MATCH (cp)-[:REQUIRES]->(approval:ApprovalConsent)
            OPTIONAL MATCH (cp)-[:DEPENDS_ON]->(party:PartyRole)
            OPTIONAL MATCH (cp)-[:REQUIRED_FOR]->(event:EventConcept)
            OPTIONAL MATCH (cp)-[:SATISFIED_BY]->(evidence:Evidence)
            RETURN DISTINCT 
                   a.name as name, 
                   a.value as value, 
                   a.value_type as value_type,
                   a.clause_id as clause_id, 
                   a.source_ref as source_ref,
                   cp.id as cp_node_id,
                   cp.name as cp_name,
                   cp.description as cp_description,
                   cp.waivable as waivable,
                   COLLECT(DISTINCT deliverable.id) as deliverable_ids,
                   COLLECT(DISTINCT deliverable.name) as deliverable_names,
                   COLLECT(DISTINCT approval.id) as approval_ids,
                   COLLECT(DISTINCT approval.description) as approval_descriptions,
                   COLLECT(DISTINCT party.role_id) as party_role_ids,
                   COLLECT(DISTINCT party.role_name) as responsible_parties,
                   COLLECT(DISTINCT event.id) as event_ids,
                   COLLECT(DISTINCT event.name) as event_names,
                   COLLECT(DISTINCT evidence.id) as evidence_ids
            """
            results = self.neo4j.query(query, {"matter_id": matter_id})
            
            # Also get CP nodes directly if they exist
            cp_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (cp:ConditionPrecedent)
            WHERE cp.document_id = d.id OR cp.matter_id = $matter_id
            OPTIONAL MATCH (cp)-[:REQUIRES]->(deliverable:DeliverableObject)
            OPTIONAL MATCH (cp)-[:REQUIRES]->(approval:ApprovalConsent)
            OPTIONAL MATCH (cp)-[:DEPENDS_ON]->(party:PartyRole)
            OPTIONAL MATCH (cp)-[:REQUIRED_FOR]->(event:EventConcept)
            OPTIONAL MATCH (cp)-[:SATISFIED_BY]->(evidence:Evidence)
            RETURN DISTINCT 
                   cp.id as cp_node_id,
                   cp.name as cp_name,
                   cp.description as cp_description,
                   cp.waivable as waivable,
                   COLLECT(DISTINCT deliverable.id) as deliverable_ids,
                   COLLECT(DISTINCT deliverable.name) as deliverable_names,
                   COLLECT(DISTINCT deliverable.delivery_requirements) as delivery_requirements,
                   COLLECT(DISTINCT approval.id) as approval_ids,
                   COLLECT(DISTINCT approval.description) as approval_descriptions,
                   COLLECT(DISTINCT approval.approval_type) as approval_types,
                   COLLECT(DISTINCT party.role_id) as party_role_ids,
                   COLLECT(DISTINCT party.role_name) as responsible_parties,
                   COLLECT(DISTINCT event.id) as event_ids,
                   COLLECT(DISTINCT event.name) as event_names,
                   COLLECT(DISTINCT event.event_date) as event_dates,
                   COLLECT(DISTINCT evidence.id) as evidence_ids,
                   COLLECT(DISTINCT evidence.evidence_type) as evidence_types
            """
            cp_results = self.neo4j.query(cp_query, {"matter_id": matter_id})
            
            # Merge results from both queries
            cp_dict = {}
            
            # Process DecisionAtom results
            for result in results:
                cp_name = result.get("cp_name") or result.get("name", "")
                if not cp_name:
                    continue
                
                cp_id = cp_name.replace("condition_precedent_", "").replace("cp_", "").lower()
                
                if cp_id not in cp_dict:
                    cp_dict[cp_id] = {
                        "cp_id": cp_id,
                        "name": cp_name,
                        "description": result.get("cp_description") or result.get("value"),
                        "waivable": result.get("waivable", False),
                        "clause_id": result.get("clause_id"),
                        "source_ref": result.get("source_ref"),
                        "deliverables": [],
                        "responsible_party": None,
                        "responsible_parties": [],
                        "dependencies": [],
                        "timing": None,
                        "required_for": None
                    }
                
                # Add deliverables
                deliverable_names = [n for n in (result.get("deliverable_names") or []) if n]
                deliverable_ids = [id for id in (result.get("deliverable_ids") or []) if id]
                for idx, name in enumerate(deliverable_names):
                    if name not in [d.get("name") for d in cp_dict[cp_id]["deliverables"]]:
                        cp_dict[cp_id]["deliverables"].append({
                            "deliverable_id": deliverable_ids[idx] if idx < len(deliverable_ids) else None,
                            "name": name
                        })
                
                # Add responsible parties
                responsible_parties = [p for p in (result.get("responsible_parties") or []) if p]
                for party in responsible_parties:
                    if party not in cp_dict[cp_id]["responsible_parties"]:
                        cp_dict[cp_id]["responsible_parties"].append(party)
                
                # Set primary responsible party (first one)
                if not cp_dict[cp_id]["responsible_party"] and responsible_parties:
                    cp_dict[cp_id]["responsible_party"] = responsible_parties[0]
            
            # Process ConditionPrecedent node results (more complete)
            for result in cp_results:
                cp_name = result.get("cp_name", "")
                if not cp_name:
                    continue
                
                cp_id = cp_name.replace("condition_precedent_", "").replace("cp_", "").lower()
                
                if cp_id not in cp_dict:
                    cp_dict[cp_id] = {
                        "cp_id": cp_id,
                        "name": cp_name,
                        "description": result.get("cp_description"),
                        "waivable": result.get("waivable", False),
                        "clause_id": None,
                        "source_ref": None,
                        "deliverables": [],
                        "responsible_party": None,
                        "responsible_parties": [],
                        "dependencies": [],
                        "timing": None,
                        "required_for": None
                    }
                
                # Add deliverables with full details
                deliverable_names = [n for n in (result.get("deliverable_names") or []) if n]
                deliverable_ids = [id for id in (result.get("deliverable_ids") or []) if id]
                delivery_requirements = [r for r in (result.get("delivery_requirements") or []) if r]
                
                for idx, name in enumerate(deliverable_names):
                    if name not in [d.get("name") for d in cp_dict[cp_id]["deliverables"]]:
                        cp_dict[cp_id]["deliverables"].append({
                            "deliverable_id": deliverable_ids[idx] if idx < len(deliverable_ids) else None,
                            "name": name,
                            "delivery_requirements": delivery_requirements[idx] if idx < len(delivery_requirements) else None
                        })
                
                # Add approvals as dependencies
                approval_descriptions = [d for d in (result.get("approval_descriptions") or []) if d]
                approval_ids = [id for id in (result.get("approval_ids") or []) if id]
                approval_types = [t for t in (result.get("approval_types") or []) if t]
                
                for idx, desc in enumerate(approval_descriptions):
                    approval_dep = {
                        "approval_id": approval_ids[idx] if idx < len(approval_ids) else None,
                        "description": desc,
                        "approval_type": approval_types[idx] if idx < len(approval_types) else None,
                        "dependency_type": "approval"
                    }
                    if approval_dep not in cp_dict[cp_id]["dependencies"]:
                        cp_dict[cp_id]["dependencies"].append(approval_dep)
                
                # Add responsible parties
                responsible_parties = [p for p in (result.get("responsible_parties") or []) if p]
                for party in responsible_parties:
                    if party not in cp_dict[cp_id]["responsible_parties"]:
                        cp_dict[cp_id]["responsible_parties"].append(party)
                
                # Set primary responsible party (first one)
                if not cp_dict[cp_id]["responsible_party"] and responsible_parties:
                    cp_dict[cp_id]["responsible_party"] = responsible_parties[0]
                
                # Add timing information
                event_names = [n for n in (result.get("event_names") or []) if n]
                event_dates = [d for d in (result.get("event_dates") or []) if d]
                if event_names:
                    cp_dict[cp_id]["required_for"] = event_names[0]
                    if event_dates and event_dates[0]:
                        cp_dict[cp_id]["timing"] = {
                            "event_name": event_names[0],
                            "event_date": event_dates[0]
                        }
            
            return list(cp_dict.values())
        except Exception as e:
            logger.error(f"Error getting conditions precedent: {e}", exc_info=True)
            return []
    
    def get_definitions_index(self, matter_id: str, tenant_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Get definitions index read model for a matter.
        
        Returns: All defined terms with definitions and usage tracking.
        Includes cross-references.
        
        Args:
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier
        
        Returns:
            Dictionary with definitions index
        """
        logger.info(f"Getting definitions index for matter: {matter_id}")
        
        try:
            # Get defined terms
            query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            MATCH (c)-[:CLAUSE_HAS_DEFINED_TERM]->(dt:DefinedTerm)
            RETURN dt.term as term, dt.definition as definition,
                   dt.clause_id as clause_id, dt.document_id as document_id,
                   COLLECT(DISTINCT dt.usage_count) as usage_counts
            ORDER BY dt.term
            """
            terms = self.neo4j.query(query, {"matter_id": matter_id})
            
            # Get cross-references
            refs_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            MATCH (c)-[:REFERENCES]->(dt:DefinedTerm)
            RETURN dt.term as term, c.clause_id as referencing_clause
            """
            refs = self.neo4j.query(refs_query, {"matter_id": matter_id})
            
            # Build index
            definitions = {}
            for term in terms:
                term_name = term["term"]
                definitions[term_name] = {
                    "definition": term.get("definition", ""),
                    "clause_id": term.get("clause_id"),
                    "document_id": term.get("document_id"),
                    "usage_count": sum(term.get("usage_counts", [0])),
                    "referenced_by": []
                }
            
            # Add cross-references
            for ref in refs:
                term_name = ref["term"]
                if term_name in definitions:
                    definitions[term_name]["referenced_by"].append(ref.get("referencing_clause"))
            
            return {
                "matter_id": matter_id,
                "definitions": definitions,
                "total_terms": len(definitions)
            }
        except Exception as e:
            logger.error(f"Error getting definitions index: {e}", exc_info=True)
            return {
                "matter_id": matter_id,
                "definitions": {},
                "total_terms": 0
            }
    
    def get_missingness_and_flags(self, matter_id: str, tenant_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Get missingness and flags read model for a matter.
        
        Returns: Missing terms, ambiguous terms, conflicts, policy violations.
        Powers: Open Items report.
        
        Args:
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier
        
        Returns:
            Dictionary with missingness and flags
        """
        logger.info(f"Getting missingness and flags for matter: {matter_id}")
        
        try:
            # Get missing terms
            missing_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            MATCH (c)-[:HAS_MISSING_TERM]->(mt:MissingTerm)
            RETURN mt.term_name as term_name, mt.required_aspect as required_aspect,
                   mt.severity as severity, mt.clause_id as clause_id
            """
            missing = self.neo4j.query(missing_query, {"matter_id": matter_id})
            
            # Get ambiguous terms
            ambiguous_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            MATCH (c)-[:HAS_AMBIGUOUS_TERM]->(at:AmbiguousTerm)
            RETURN at.term_name as term_name, at.ambiguity_type as ambiguity_type,
                   at.confidence as confidence, at.clause_id as clause_id
            """
            ambiguous = self.neo4j.query(ambiguous_query, {"matter_id": matter_id})
            
            # Get conflicts
            conflict_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            MATCH (c)-[:HAS_CONFLICT]->(conf:Conflict)
            RETURN conf.conflict_type as conflict_type, conf.description as description,
                   conf.severity as severity, conf.clause_id as clause_id
            """
            conflicts = self.neo4j.query(conflict_query, {"matter_id": matter_id})
            
            # Get policy violations
            violation_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (d)-[:DOCUMENT_HAS_DECISION_ATOM]->(a:DecisionAtom)
            MATCH (a)-[:VIOLATES]->(pr:PolicyRule)
            RETURN pr.rule_name as rule_name, pr.description as description,
                   a.name as atom_name, a.value as atom_value
            """
            violations = self.neo4j.query(violation_query, {"matter_id": matter_id})
            
            return {
                "matter_id": matter_id,
                "missing_terms": [dict(m) for m in missing],
                "ambiguous_terms": [dict(a) for a in ambiguous],
                "conflicts": [dict(c) for c in conflicts],
                "policy_violations": [dict(v) for v in violations],
                "total_issues": len(missing) + len(ambiguous) + len(conflicts) + len(violations)
            }
        except Exception as e:
            logger.error(f"Error getting missingness and flags: {e}", exc_info=True)
            return {
                "matter_id": matter_id,
                "missing_terms": [],
                "ambiguous_terms": [],
                "conflicts": [],
                "policy_violations": [],
                "total_issues": 0
            }
    
    def get_knowledge_graph(self, matter_id: str, tenant_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Get full knowledge graph (nodes and edges) for a matter.
        
        Returns graph structure suitable for visualization in the UI context map.
        
        Args:
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier for isolation
        
        Returns:
            Dictionary with:
            - nodes: List of graph nodes with id, type, label, attributes, etc.
            - edges: List of graph edges with source, target, relationship, style
        """
        logger.info(f"Getting knowledge graph for matter: {matter_id} (tenant: {tenant_id})")
        
        try:
            nodes = []
            edges = []
            node_id_map = {}  # Map Neo4j internal IDs to UI node IDs
            
            # Query all nodes in the matter
            nodes_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            OPTIONAL MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            OPTIONAL MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
            OPTIONAL MATCH (d)-[:DOCUMENT_HAS_PARTY]->(p:Party)
            OPTIONAL MATCH (c)-[:CLAUSE_DEFINES_TERM]->(dt:DefinedTerm)
            OPTIONAL MATCH (cp:ConditionPrecedent)-[:CP_REQUIRED_FOR]->(c)
            OPTIONAL MATCH (et:EconomicTerm)-[:ECONOMIC_TERM_CALCULATED_FROM]->(da)
            OPTIONAL MATCH (rw:RepresentationWarrantyCategory)-[:REP_CATEGORY_SURVIVES_UNTIL]->(sp:SurvivalPeriod)
            OPTIONAL MATCH (ev:Evidence)-[:SUPPORTED_BY]->(da)
            WITH m, d, c, da, p, dt, cp, et, rw, sp, ev
            WHERE (tenant_id IS NULL OR m.tenant_id = $tenant_id OR m.tenant_id IS NULL)
            RETURN 
                COALESCE(m.id, '') as matter_id,
                COALESCE(d.document_id, '') as doc_id,
                COALESCE(c.clause_id, '') as clause_id,
                COALESCE(da.atom_id, '') as atom_id,
                COALESCE(p.party_id, '') as party_id,
                COALESCE(dt.term_id, '') as term_id,
                COALESCE(cp.cp_id, '') as cp_id,
                COALESCE(et.term_id, '') as et_id,
                COALESCE(rw.category_id, '') as rw_id,
                COALESCE(sp.period_id, '') as sp_id,
                COALESCE(ev.evidence_id, '') as ev_id,
                m, d, c, da, p, dt, cp, et, rw, sp, ev
            """
            
            params = {"matter_id": matter_id}
            if tenant_id:
                params["tenant_id"] = tenant_id
            
            results = self.neo4j.query(nodes_query, params)
            
            # Process nodes
            for record in results:
                # Matter node
                if record.get("m"):
                    matter_data = dict(record["m"])
                    node_id = f"matter-{matter_data.get('matter_id', matter_id)}"
                    if node_id not in node_id_map:
                        nodes.append({
                            "id": node_id,
                            "type": "matter",
                            "label": matter_data.get("name", "Matter"),
                            "sublabel": matter_data.get("matter_id", ""),
                            "source": "Matter",
                            "attributes": {
                                "Status": matter_data.get("status", ""),
                                "Matter ID": matter_data.get("matter_id", "")
                            },
                            "verified": True
                        })
                        node_id_map[node_id] = True
                
                # Document nodes
                if record.get("d") and record.get("doc_id"):
                    doc_data = dict(record["d"])
                    node_id = f"doc-{record['doc_id']}"
                    if node_id not in node_id_map:
                        nodes.append({
                            "id": node_id,
                            "type": "document",
                            "label": doc_data.get("title", "Document"),
                            "sublabel": doc_data.get("document_type", ""),
                            "source": f"Uploaded {doc_data.get('created_at', '')}",
                            "attributes": {
                                "Type": doc_data.get("document_type", ""),
                                "Status": "Processed"
                            },
                            "verified": True
                        })
                        node_id_map[node_id] = True
                
                # Clause nodes
                if record.get("c") and record.get("clause_id"):
                    clause_data = dict(record["c"])
                    node_id = f"clause-{record['clause_id']}"
                    if node_id not in node_id_map:
                        nodes.append({
                            "id": node_id,
                            "type": "clause",
                            "label": clause_data.get("title", "Clause"),
                            "sublabel": clause_data.get("section", ""),
                            "source": "Extracted from document",
                            "attributes": {
                                "Section": clause_data.get("section", ""),
                                "Type": clause_data.get("clause_type", "")
                            },
                            "verified": True,
                            "confidence": "high" if clause_data.get("confidence_score", 0) > 0.8 else "medium"
                        })
                        node_id_map[node_id] = True
                
                # Decision Atom nodes
                if record.get("da") and record.get("atom_id"):
                    atom_data = dict(record["da"])
                    node_id = f"atom-{record['atom_id']}"
                    if node_id not in node_id_map:
                        nodes.append({
                            "id": node_id,
                            "type": "decisionAtom",
                            "label": f"{atom_data.get('name', 'Decision')} = {atom_data.get('value', '')}",
                            "sublabel": "Decision Atom",
                            "source": atom_data.get("source_type", "Extracted"),
                            "attributes": {
                                "Name": atom_data.get("name", ""),
                                "Value": str(atom_data.get("value", "")),
                                "Type": atom_data.get("value_type", "")
                            },
                            "verified": True,
                            "confidence": "high" if atom_data.get("confidence_score", 0) > 0.8 else "medium"
                        })
                        node_id_map[node_id] = True
                
                # Party nodes
                if record.get("p") and record.get("party_id"):
                    party_data = dict(record["p"])
                    node_id = f"party-{record['party_id']}"
                    if node_id not in node_id_map:
                        nodes.append({
                            "id": node_id,
                            "type": "party",
                            "label": party_data.get("name", "Party"),
                            "sublabel": party_data.get("party_type", ""),
                            "source": "Extracted from document",
                            "attributes": {
                                "Type": party_data.get("party_type", ""),
                                "Role": party_data.get("role", "")
                            },
                            "verified": True
                        })
                        node_id_map[node_id] = True
                
                # Defined Term nodes
                if record.get("dt") and record.get("term_id"):
                    term_data = dict(record["dt"])
                    node_id = f"term-{record['term_id']}"
                    if node_id not in node_id_map:
                        nodes.append({
                            "id": node_id,
                            "type": "definedTerm",
                            "label": term_data.get("name", "Term"),
                            "sublabel": "Defined Term",
                            "source": "Extracted from document",
                            "attributes": {
                                "Definition": term_data.get("definition", "")[:100] if term_data.get("definition") else ""
                            },
                            "verified": True
                        })
                        node_id_map[node_id] = True
                
                # Condition Precedent nodes
                if record.get("cp") and record.get("cp_id"):
                    cp_data = dict(record["cp"])
                    node_id = f"cp-{record['cp_id']}"
                    if node_id not in node_id_map:
                        nodes.append({
                            "id": node_id,
                            "type": "conditionPrecedent",
                            "label": cp_data.get("name", "Condition Precedent"),
                            "sublabel": "CP",
                            "source": "Extracted from document",
                            "attributes": {},
                            "verified": True
                        })
                        node_id_map[node_id] = True
                
                # Economic Term nodes
                if record.get("et") and record.get("et_id"):
                    et_data = dict(record["et"])
                    node_id = f"et-{record['et_id']}"
                    if node_id not in node_id_map:
                        nodes.append({
                            "id": node_id,
                            "type": "economicTerm",
                            "label": et_data.get("name", "Economic Term"),
                            "sublabel": "Economic",
                            "source": "Extracted from document",
                            "attributes": {
                                "Value": str(et_data.get("value", ""))
                            },
                            "verified": True
                        })
                        node_id_map[node_id] = True
                
                # Survival Period nodes
                if record.get("sp") and record.get("sp_id"):
                    sp_data = dict(record["sp"])
                    node_id = f"sp-{record['sp_id']}"
                    if node_id not in node_id_map:
                        nodes.append({
                            "id": node_id,
                            "type": "survivalPeriod",
                            "label": f"Survival: {sp_data.get('duration', '')}",
                            "sublabel": "Survival Period",
                            "source": "Extracted from document",
                            "attributes": {
                                "Duration": sp_data.get("duration", "")
                            },
                            "verified": True
                        })
                        node_id_map[node_id] = True
                
                # Evidence nodes
                if record.get("ev") and record.get("ev_id"):
                    ev_data = dict(record["ev"])
                    node_id = f"ev-{record['ev_id']}"
                    if node_id not in node_id_map:
                        nodes.append({
                            "id": node_id,
                            "type": "evidence",
                            "label": ev_data.get("evidence_type", "Evidence"),
                            "sublabel": "Evidence",
                            "source": "Extracted from document",
                            "attributes": {},
                            "verified": True
                        })
                        node_id_map[node_id] = True
            
            # Query all relationships
            edges_query = """
            MATCH (m:Matter {matter_id: $matter_id})
            OPTIONAL MATCH (m)-[r1:MATTER_HAS_DOCUMENT]->(d:Document)
            OPTIONAL MATCH (d)-[r2:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            OPTIONAL MATCH (c)-[r3:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
            OPTIONAL MATCH (d)-[r4:DOCUMENT_HAS_PARTY]->(p:Party)
            OPTIONAL MATCH (c)-[r5:CLAUSE_DEFINES_TERM]->(dt:DefinedTerm)
            OPTIONAL MATCH (cp:ConditionPrecedent)-[r6:CP_REQUIRED_FOR]->(c)
            OPTIONAL MATCH (et:EconomicTerm)-[r7:ECONOMIC_TERM_CALCULATED_FROM]->(da)
            OPTIONAL MATCH (rw:RepresentationWarrantyCategory)-[r8:REP_CATEGORY_SURVIVES_UNTIL]->(sp:SurvivalPeriod)
            OPTIONAL MATCH (ev:Evidence)-[r9:SUPPORTED_BY]->(da)
            WITH m, d, c, da, p, dt, cp, et, rw, sp, ev,
                 r1, r2, r3, r4, r5, r6, r7, r8, r9
            WHERE (tenant_id IS NULL OR m.tenant_id = $tenant_id OR m.tenant_id IS NULL)
            RETURN 
                COALESCE(m.matter_id, '') as matter_id,
                COALESCE(d.document_id, '') as doc_id,
                COALESCE(c.clause_id, '') as clause_id,
                COALESCE(da.atom_id, '') as atom_id,
                COALESCE(p.party_id, '') as party_id,
                COALESCE(dt.term_id, '') as term_id,
                COALESCE(cp.cp_id, '') as cp_id,
                COALESCE(et.term_id, '') as et_id,
                COALESCE(rw.category_id, '') as rw_id,
                COALESCE(sp.period_id, '') as sp_id,
                COALESCE(ev.evidence_id, '') as ev_id,
                r1, r2, r3, r4, r5, r6, r7, r8, r9
            """
            
            edge_results = self.neo4j.query(edges_query, params)
            edge_id_counter = 0
            
            for record in edge_results:
                matter_id_val = record.get("matter_id", "")
                
                # MATTER_HAS_DOCUMENT
                if record.get("r1") and record.get("doc_id"):
                    edges.append({
                        "id": f"e{edge_id_counter}",
                        "source": f"matter-{matter_id_val}",
                        "target": f"doc-{record['doc_id']}",
                        "relationship": "MATTER_HAS_DOCUMENT",
                        "style": "explicit"
                    })
                    edge_id_counter += 1
                
                # DOCUMENT_HAS_CLAUSE
                if record.get("r2") and record.get("doc_id") and record.get("clause_id"):
                    edges.append({
                        "id": f"e{edge_id_counter}",
                        "source": f"doc-{record['doc_id']}",
                        "target": f"clause-{record['clause_id']}",
                        "relationship": "DOCUMENT_HAS_CLAUSE",
                        "style": "explicit"
                    })
                    edge_id_counter += 1
                
                # CLAUSE_HAS_DECISION_ATOM
                if record.get("r3") and record.get("clause_id") and record.get("atom_id"):
                    edges.append({
                        "id": f"e{edge_id_counter}",
                        "source": f"clause-{record['clause_id']}",
                        "target": f"atom-{record['atom_id']}",
                        "relationship": "CLAUSE_HAS_DECISION_ATOM",
                        "style": "explicit"
                    })
                    edge_id_counter += 1
                
                # DOCUMENT_HAS_PARTY
                if record.get("r4") and record.get("doc_id") and record.get("party_id"):
                    edges.append({
                        "id": f"e{edge_id_counter}",
                        "source": f"doc-{record['doc_id']}",
                        "target": f"party-{record['party_id']}",
                        "relationship": "DOCUMENT_HAS_PARTY",
                        "style": "explicit"
                    })
                    edge_id_counter += 1
                
                # CLAUSE_DEFINES_TERM
                if record.get("r5") and record.get("clause_id") and record.get("term_id"):
                    edges.append({
                        "id": f"e{edge_id_counter}",
                        "source": f"clause-{record['clause_id']}",
                        "target": f"term-{record['term_id']}",
                        "relationship": "CLAUSE_DEFINES_TERM",
                        "style": "explicit"
                    })
                    edge_id_counter += 1
                
                # CP_REQUIRED_FOR
                if record.get("r6") and record.get("cp_id") and record.get("clause_id"):
                    edges.append({
                        "id": f"e{edge_id_counter}",
                        "source": f"cp-{record['cp_id']}",
                        "target": f"clause-{record['clause_id']}",
                        "relationship": "CP_REQUIRED_FOR",
                        "style": "explicit"
                    })
                    edge_id_counter += 1
                
                # ECONOMIC_TERM_CALCULATED_FROM
                if record.get("r7") and record.get("et_id") and record.get("atom_id"):
                    edges.append({
                        "id": f"e{edge_id_counter}",
                        "source": f"et-{record['et_id']}",
                        "target": f"atom-{record['atom_id']}",
                        "relationship": "ECONOMIC_TERM_CALCULATED_FROM",
                        "style": "explicit"
                    })
                    edge_id_counter += 1
                
                # REP_CATEGORY_SURVIVES_UNTIL
                if record.get("r8") and record.get("rw_id") and record.get("sp_id"):
                    edges.append({
                        "id": f"e{edge_id_counter}",
                        "source": f"rw-{record['rw_id']}",
                        "target": f"sp-{record['sp_id']}",
                        "relationship": "REP_CATEGORY_SURVIVES_UNTIL",
                        "style": "explicit"
                    })
                    edge_id_counter += 1
                
                # SUPPORTED_BY
                if record.get("r9") and record.get("ev_id") and record.get("atom_id"):
                    edges.append({
                        "id": f"e{edge_id_counter}",
                        "source": f"ev-{record['ev_id']}",
                        "target": f"atom-{record['atom_id']}",
                        "relationship": "SUPPORTED_BY",
                        "style": "explicit"
                    })
                    edge_id_counter += 1
            
            logger.info(f"Knowledge graph retrieved: {len(nodes)} nodes, {len(edges)} edges")
            
            return {
                "nodes": nodes,
                "edges": edges,
                "matter_id": matter_id,
                "summary": {
                    "node_count": len(nodes),
                    "edge_count": len(edges)
                }
            }
            
        except Exception as e:
            logger.error(f"Error getting knowledge graph: {e}", exc_info=True)
            return {
                "nodes": [],
                "edges": [],
                "matter_id": matter_id,
                "summary": {
                    "node_count": 0,
                    "edge_count": 0
                }
            }

