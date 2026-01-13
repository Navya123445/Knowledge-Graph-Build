"""
RAG Clause Agent for RAG-Style Clause Drafting

A clean, minimal implementation that:
- Loads decision atoms + precedent clauses from Neo4j via OntologyService
- Builds a RAG-style prompt for one clause type (e.g., indemnity cap, reps & warranties)

This is a refactored implementation designed to be minimal and focused
on the RAG prompt building workflow.

Integration with DraftGenerator:
    This component is designed to be used by DraftGenerator or LLMService:
    
    Example usage in DraftGenerator:
        from services.ontology.ontology_service import OntologyService
        from services.drafting.clause_agent import ClauseAgent
        
        ontology_service = OntologyService(neo4j_client)
        agent = ClauseAgent(ontology_service)
        prompt, metadata = agent.process_clause(matter_id, "indemnity_cap")
        
        # Then use prompt with LLMService
        clause_text = llm_service.generate_text(prompt=prompt)
"""

from typing import Dict, Any, List, Tuple, Optional
from services.ontology.ontology_service import OntologyService
from services.ontology.neo4j_client import Neo4jClient
from services.generation.llm_service import LLMService
import logging

logger = logging.getLogger(__name__)


class ClauseAgent:
    """
    RAG Clause Agent that builds RAG-style prompts for clause drafting.
    
    This agent:
    1. Retrieves decision atoms (deal facts) for a matter
    2. Retrieves precedent clauses by type (excluding current matter)
    3. Builds a formatted prompt combining both
    
    The prompt can then be used with an LLM to generate a new clause.
    
    This is a reusable component that can be integrated into DraftGenerator
    or used standalone for prompt generation.
    """
    
    def __init__(
        self,
        ontology_service: Optional[OntologyService] = None,
        neo4j_client: Optional[Neo4jClient] = None,
        llm_service: Optional[LLMService] = None
    ):
        """
        Initialize the ClauseAgent with an OntologyService.
        
        Args:
            ontology_service: Optional OntologyService instance for accessing Neo4j.
                             If not provided, will create one from neo4j_client.
            neo4j_client: Optional Neo4jClient instance. Required if ontology_service not provided.
            llm_service: Optional LLMService instance for clause generation.
                         If not provided, will create one.
        """
        if ontology_service is None:
            if neo4j_client is None:
                from services.ontology.neo4j_client import Neo4jClient
                neo4j_client = Neo4jClient()
            ontology_service = OntologyService(neo4j_client)
        
        self.ontology_service = ontology_service
        self.llm_service = llm_service or LLMService()
        logger.info("ClauseAgent initialized")
    
    def _build_prompt(
        self,
        decision_atoms: Dict[str, Any],
        precedent_clauses: List[Dict[str, Any]],
        clause_type: str
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Build a RAG-style prompt combining decision atoms and precedent clauses.
        
        This is the core "Augmentation" step of RAG - it formats the retrieved
        information into a structured prompt that can be used for clause generation.
        
        Args:
            decision_atoms: Dictionary of decision atom name -> value
            precedent_clauses: List of precedent clause dictionaries
            clause_type: The type of clause being drafted
            
        Returns:
            Tuple of (prompt_string, metadata_dict):
            - prompt_string: The complete RAG prompt
            - metadata_dict: Metadata about what was used (for debugging/tracking)
        """
        # Format decision atoms as bullet points
        atoms_bullets = []
        for key, value in decision_atoms.items():
            # Format value appropriately based on type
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
        
        # Format precedent clauses with [id] text format
        precedents_text = []
        precedent_ids = []
        for precedent in precedent_clauses:
            clause_id = precedent.get("clause_id", "unknown")
            text = precedent.get("text", "")
            title = precedent.get("title", "")
            
            # Format as [id] text (with optional title)
            if title:
                precedents_text.append(f"[{clause_id}] {title}\n{text}")
            else:
                precedents_text.append(f"[{clause_id}] {text}")
            
            precedent_ids.append(clause_id)
        
        precedents_formatted = "\n\n".join(precedents_text) if precedents_text else "  (No precedent clauses available)"
        
        # Build the RAG prompt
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
        
        # Build metadata for tracking
        metadata = {
            "clause_type": clause_type,
            "decision_atom_keys": list(decision_atoms.keys()),
            "used_decision_atoms": list(decision_atoms.keys()),  # Backward compatibility
            "num_decision_atoms": len(decision_atoms),
            "precedent_ids": precedent_ids,
            "used_precedent_ids": precedent_ids,  # Backward compatibility
            "num_precedents": len(precedent_clauses)
        }
        
        return prompt, metadata
    
    def process_clause(
        self,
        matter_id: str,
        clause_type: str
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Process a clause request: get data from graph and build RAG prompt.
        
        This is the main public method that orchestrates:
        1. Fetching decision atoms for the matter
        2. Fetching precedent clauses by type (excluding current matter)
        3. Building the RAG prompt
        
        Args:
            matter_id: The matter identifier
            clause_type: The type of clause to draft (e.g., "indemnity_cap", "rep_no_litigation")
            
        Returns:
            Tuple of (prompt_string, metadata_dict):
            - prompt_string: The complete RAG prompt ready for LLM
            - metadata_dict: Metadata about what was used
        """
        logger.info(f"Processing clause: matter_id={matter_id}, clause_type={clause_type}")
        
        # Step 1: Get decision atoms from graph
        decision_atoms = self.ontology_service.get_decision_atoms_dict(matter_id)
        
        # Step 2: Get precedent clauses from graph (excluding current matter)
        precedent_clauses = self.ontology_service.get_precedent_clauses(
            clause_type, 
            current_matter_id=matter_id,
            limit=3
        )
        
        # Step 3: Build the prompt
        prompt, metadata = self._build_prompt(decision_atoms, precedent_clauses, clause_type)
        
        logger.info(
            f"Clause processing complete: "
            f"{len(decision_atoms)} decision atoms, "
            f"{len(precedent_clauses)} precedents"
        )
        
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
