"""
Clause Agent Service for QLaws

A RAG-style agent that generates legal clauses using:
1. Decision Atoms (deal facts) from Neo4j knowledge graph
2. Precedent clauses from past transactions in Neo4j
3. LLM generation for contextually intelligent clause drafting

This service integrates with the full pipeline:
- Ingestion → Extraction → Ontology → [Clause Agent] → Generation

Current Focus Areas:
- Indemnity (clause_type = "indemnity_cap")
- Reps & Warranties (clause_type = "rep_no_litigation")
"""

from typing import Dict, List, Tuple, Any, Optional
from services.ontology.ontology_service import OntologyService
from services.ontology.neo4j_client import Neo4jClient
from services.generation.llm_service import LLMService
from config.schemas import DecisionAtom
import logging

logger = logging.getLogger(__name__)


class ClauseAgent:
    """
    A RAG-style agent that generates prompts for drafting legal clauses
    based on decision atoms (deal facts) and precedent clauses from Neo4j.
    
    Current Focus Areas:
    - Indemnity (clause_type = "indemnity_cap")
    - Reps & Warranties (clause_type = "rep_no_litigation")
    
    The agent implements a RAG (Retrieval-Augmented Generation) pattern:
    - Retrieval: Gets relevant precedents and deal facts from Neo4j
    - Augmentation: Builds a prompt combining retrieved information
    - Generation: Creates a clause using LLM
    """
    
    def __init__(
        self,
        ontology_service: Optional[OntologyService] = None,
        neo4j_client: Optional[Neo4jClient] = None,
        llm_service: Optional[LLMService] = None
    ):
        """
        Initialize the ClauseAgent by connecting to Neo4j knowledge graph.
        
        Args:
            ontology_service: Optional OntologyService instance for querying Neo4j
            neo4j_client: Optional Neo4jClient instance (used if ontology_service not provided)
            llm_service: Optional LLMService instance for clause generation
        """
        self.ontology_service = ontology_service or OntologyService(neo4j_client)
        self.neo4j = neo4j_client or self.ontology_service.neo4j
        self.llm_service = llm_service or LLMService()
        
        logger.info("ClauseAgent initialized with Neo4j integration")
    
    def _get_decision_atoms(self, matter_id: str) -> Dict[str, Any]:
        """
        Retrieve the decision atoms (deal facts) for a specific matter from Neo4j.
        
        Decision atoms are the negotiated facts about a transaction,
        such as cap percentages, basket amounts, governing law, etc.
        
        Args:
            matter_id: The ID of the matter to look up
            
        Returns:
            Dictionary of decision atoms (e.g., {"cap_percent": 10.0, ...})
            
        Raises:
            ValueError: If the matter_id is not found or no decision atoms exist
        """
        logger.info(f"Retrieving decision atoms for matter: {matter_id}")
        
        try:
            # Use OntologyService to get decision atoms from Neo4j
            decision_atoms = self.ontology_service.get_matter_deal_facts(matter_id)
            
            if not decision_atoms:
                logger.warning(f"No decision atoms found for matter: {matter_id}")
                return {}
            
            # Convert list of DecisionAtom objects to dictionary
            atoms_dict = {}
            for atom in decision_atoms:
                atoms_dict[atom.name] = atom.value
            
            logger.info(f"Retrieved {len(atoms_dict)} decision atoms for matter: {matter_id}")
            return atoms_dict
            
        except Exception as e:
            logger.error(f"Error retrieving decision atoms for matter {matter_id}: {e}", exc_info=True)
            raise ValueError(f"Failed to retrieve decision atoms for matter '{matter_id}': {e}")
    
    def _get_precedent_clauses(
        self,
        clause_type: str,
        current_matter_id: Optional[str] = None,
        limit: int = 2
    ) -> List[Dict[str, Any]]:
        """
        Retrieve precedent clauses matching a specific clause type from Neo4j.
        
        Precedents are example clauses from past transactions that serve
        as templates or style guides for drafting new clauses.
        
        Args:
            clause_type: The type of clause to search for.
                        Currently supported: "indemnity_cap", "rep_no_litigation"
            current_matter_id: Optional matter ID to exclude from precedents (to avoid using current matter)
            limit: Maximum number of precedent clauses to return (default: 2)
            
        Returns:
            List of precedent clause dictionaries, each containing:
            - clause_id: Unique identifier
            - clause_type: Type of clause
            - content: The actual clause text
            - title: Clause title
            - document_id: Source document ID
            - matter_id: Source matter ID
        """
        logger.info(f"Retrieving precedent clauses of type: {clause_type}")
        
        try:
            # Query Neo4j for precedent clauses
            # Map clause_type to common clause_type values in Neo4j
            clause_type_mapping = {
                "indemnity_cap": ["indemnification", "indemnity", "limitations"],
                "rep_no_litigation": ["representations", "warranties", "litigation"]
            }
            
            # Get clause types to search for
            search_types = clause_type_mapping.get(clause_type, [clause_type])
            
            # Build query to find precedent clauses
            if current_matter_id:
                query = """
                MATCH (c:Clause)
                WHERE c.clause_type IN $clause_types
                  AND (c.matter_id IS NULL OR c.matter_id <> $current_matter_id)
                RETURN c.clause_id as clause_id,
                       c.clause_type as clause_type,
                       c.content as content,
                       c.title as title,
                       c.document_id as document_id,
                       c.matter_id as matter_id
                ORDER BY c.created_at DESC
                LIMIT $limit
                """
                params = {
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
                       c.content as content,
                       c.title as title,
                       c.document_id as document_id,
                       c.matter_id as matter_id
                ORDER BY c.created_at DESC
                LIMIT $limit
                """
                params = {
                    "clause_types": search_types,
                    "limit": limit
                }
            
            results = self.neo4j.query(query, params)
            
            precedents = []
            for record in results:
                precedent = {
                    "id": record.get("clause_id", ""),
                    "clause_id": record.get("clause_id", ""),
                    "clause_type": record.get("clause_type", clause_type),
                    "text": record.get("content", ""),
                    "title": record.get("title", ""),
                    "document_id": record.get("document_id"),
                    "matter_id": record.get("matter_id")
                }
                precedents.append(precedent)
            
            logger.info(f"Retrieved {len(precedents)} precedent clauses of type: {clause_type}")
            return precedents
            
        except Exception as e:
            logger.error(f"Error retrieving precedent clauses: {e}", exc_info=True)
            return []
    
    def _build_prompt(
        self, 
        decision_atoms: Dict[str, Any], 
        precedents: List[Dict[str, Any]], 
        clause_type: str
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Build a RAG-style prompt for drafting a legal clause.
        
        This is the "Augmentation" step of RAG - it combines the retrieved
        deal facts and precedent clauses into a structured prompt that can
        be used to generate a new clause.
        
        Args:
            decision_atoms: Dictionary of decision atoms (deal facts)
            precedents: List of precedent clause dictionaries
            clause_type: The type of clause being drafted
            
        Returns:
            Tuple of (prompt_string, metadata_dict):
            - prompt_string: The complete RAG prompt ready for LLM
            - metadata_dict: Tracking information about what was used
        """
        # Format decision atoms as a readable bullet list
        atoms_bullets = []
        for key, value in decision_atoms.items():
            # Format value appropriately
            if isinstance(value, bool):
                value_str = "Yes" if value else "No"
            elif isinstance(value, (int, float)):
                value_str = str(value)
            elif isinstance(value, list):
                value_str = ", ".join(str(v) for v in value)
            else:
                value_str = str(value)
            atoms_bullets.append(f"  • {key}: {value_str}")
        
        atoms_text = "\n".join(atoms_bullets) if atoms_bullets else "  • (No decision atoms available)"
        
        # Format precedent clauses with their IDs for reference
        precedents_text = []
        precedent_ids = []
        for precedent in precedents:
            clause_id = precedent.get("clause_id") or precedent.get("id", "unknown")
            title = precedent.get("title", "")
            text = precedent.get("text", "")
            
            if title:
                precedents_text.append(f"[{clause_id}] {title}\n{text}")
            else:
                precedents_text.append(f"[{clause_id}] {text}")
            
            precedent_ids.append(clause_id)
        
        precedents_formatted = "\n\n".join(precedents_text) if precedents_text else "  (No precedent clauses available)"
        
        # Build the RAG-style prompt template
        # This prompt structure helps the LLM understand context and requirements
        clause_type_display = clause_type.replace('_', ' ').title()
        
        prompt = f"""You are a legal drafting assistant helping to draft a {clause_type_display} clause for a transaction.

DEAL FACTS (Decision Atoms):
{atoms_text}

PRECEDENT CLAUSES:
{precedents_formatted}

INSTRUCTIONS:
Please draft a {clause_type_display} clause that:
1. Incorporates the relevant deal facts from the Decision Atoms above
2. Follows the style and structure of the precedent clauses provided
3. Is tailored to this specific transaction
4. Uses clear, precise legal language
5. Is comprehensive and addresses all relevant legal considerations

DRAFT THE CLAUSE:"""
        
        # Build metadata dictionary to track what was used
        # This is useful for debugging and understanding the generation process
        metadata = {
            "clause_type": clause_type,
            "used_decision_atoms": list(decision_atoms.keys()),
            "num_decision_atoms": len(decision_atoms),
            "used_precedent_ids": precedent_ids,
            "num_precedents": len(precedents)
        }
        
        return prompt, metadata
    
    def process_clause(
        self,
        matter_id: str,
        clause_type: str
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Main public method to process a clause request.
        
        This orchestrates the workflow:
        1. Get decision atoms for the matter from Neo4j
        2. Get relevant precedent clauses from Neo4j
        3. Build the prompt and metadata
        
        Args:
            matter_id: The ID of the matter to process
            clause_type: The type of clause to draft
                       Currently supported: "indemnity_cap" or "rep_no_litigation"
            
        Returns:
            Tuple of (prompt_string, metadata_dict)
        """
        logger.info(f"Processing clause request: matter={matter_id}, clause_type={clause_type}")
        
        # Step 1: Get decision atoms (deal facts) for this matter from Neo4j
        decision_atoms = self._get_decision_atoms(matter_id)
        
        # Step 2: Get relevant precedent clauses from Neo4j
        precedents = self._get_precedent_clauses(clause_type, current_matter_id=matter_id, limit=2)
        
        # Step 3: Build the prompt and metadata
        prompt, metadata = self._build_prompt(decision_atoms, precedents, clause_type)
        
        logger.info(f"Clause processing complete: {len(decision_atoms)} atoms, {len(precedents)} precedents")
        
        return prompt, metadata
    
    def generate_clause(
        self,
        prompt: str,
        max_tokens: int = 2000
    ) -> str:
        """
        Generate a clause using the provided prompt and LLM.
        
        Args:
            prompt: The RAG-style prompt containing deal facts and precedents
            max_tokens: Maximum tokens for generation (default: 2000)
            
        Returns:
            Generated clause text
        """
        logger.info("Generating clause using LLM...")
        
        try:
            generated_text = self.llm_service.generate_text(
                prompt=prompt,
                max_tokens=max_tokens
            )
            
            logger.info(f"Generated clause ({len(generated_text)} characters)")
            return generated_text.strip()
            
        except Exception as e:
            logger.error(f"Error generating clause: {e}", exc_info=True)
            return f"[ERROR] Failed to generate clause: {str(e)}"
    
    def generate_clause_for_matter(
        self,
        matter_id: str,
        clause_type: str,
        max_tokens: int = 2000
    ) -> Dict[str, Any]:
        """
        Complete workflow: Process clause request and generate clause.
        
        This is a convenience method that combines process_clause() and generate_clause().
        
        Args:
            matter_id: The ID of the matter to process
            clause_type: The type of clause to draft
            max_tokens: Maximum tokens for generation (default: 2000)
            
        Returns:
            Dictionary containing:
            - clause_text: Generated clause text
            - prompt: The RAG prompt used
            - metadata: Processing metadata
        """
        logger.info(f"Generating {clause_type} clause for matter: {matter_id}")
        
        # Process clause (get atoms, precedents, build prompt)
        prompt, metadata = self.process_clause(matter_id, clause_type)
        
        # Generate clause using LLM
        clause_text = self.generate_clause(prompt, max_tokens)
        
        return {
            "clause_text": clause_text,
            "prompt": prompt,
            "metadata": metadata,
            "matter_id": matter_id,
            "clause_type": clause_type
        }

