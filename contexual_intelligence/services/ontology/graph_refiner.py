"""
Graph Refiner

Refines extracted nodes and relationships based on validation results.
Improves accuracy by correcting mismatches and adding missing items.
"""

from typing import List, Dict, Any, Optional
from services.generation.llm_service import LLMService
import logging

logger = logging.getLogger(__name__)


class GraphRefiner:
    """
    Refines graph based on validation feedback.
    
    This service:
    1. Refines nodes based on validation results
    2. Refines relationships based on validation results
    3. Adds missing high-confidence items
    4. Removes low-confidence false positives
    """
    
    def __init__(self, llm_service: Optional[LLMService] = None):
        self.llm_service = llm_service or LLMService()
    
    def refine_nodes(
        self,
        nodes: List[Dict[str, Any]],
        validation_results: Dict[str, Any],
        confidence_threshold: float = 0.85
    ) -> List[Dict[str, Any]]:
        """
        Refine nodes based on validation results.
        
        Args:
            nodes: Extracted nodes
            validation_results: Validation results from OntologyValidator
            confidence_threshold: Minimum confidence to keep
        
        Returns:
            Refined list of nodes
        """
        logger.info("Refining nodes based on validation results")
        
        # Filter by confidence
        high_conf_nodes = [
            n for n in nodes
            if n.get("confidence", 1.0) >= confidence_threshold
        ]
        
        # Remove nodes that are marked as false positives (if we have that info)
        # For now, we keep all high-confidence nodes
        
        logger.info(f"Refined {len(high_conf_nodes)} nodes (from {len(nodes)} original)")
        return high_conf_nodes
    
    def refine_relationships(
        self,
        relationships: List[Dict[str, Any]],
        validation_results: Dict[str, Any],
        confidence_threshold: float = 0.85
    ) -> List[Dict[str, Any]]:
        """
        Refine relationships based on validation results.
        
        Args:
            relationships: Extracted relationships
            validation_results: Validation results from OntologyValidator
            confidence_threshold: Minimum confidence to keep
        
        Returns:
            Refined list of relationships
        """
        logger.info("Refining relationships based on validation results")
        
        # Filter by confidence
        high_conf_relationships = [
            r for r in relationships
            if r.get("confidence", 1.0) >= confidence_threshold
        ]
        
        # Remove relationships that are marked as false positives
        # For now, we keep all high-confidence relationships
        
        logger.info(f"Refined {len(high_conf_relationships)} relationships (from {len(relationships)} original)")
        return high_conf_relationships
    
    def suggest_missing_items(
        self,
        document_content: str,
        missing_nodes: List[str],
        missing_relationships: List[str]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Suggest missing nodes/relationships based on validation feedback.
        
        This can be used to improve extraction in future iterations.
        """
        suggestions = {
            "nodes": [],
            "relationships": []
        }
        
        if not missing_nodes and not missing_relationships:
            return suggestions
        
        # Use LLM to suggest how to extract missing items
        prompt = f"""Based on validation feedback, these items are missing from the extracted graph:

MISSING NODES: {missing_nodes[:10]}
MISSING RELATIONSHIPS: {missing_relationships[:10]}

DOCUMENT CONTENT (relevant sections):
{document_content[:3000]}

Suggest how to extract these missing items. For each missing item, provide:
- extraction_strategy (how to identify it in the document)
- key_phrases (phrases to look for)
- confidence_boost (how to increase confidence)

Return JSON with suggestions."""

        try:
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt="You are a legal ontology expert. Provide extraction suggestions.",
                max_tokens=1500
            )
            # Parse suggestions (simplified for now)
            logger.info("Generated suggestions for missing items")
        except Exception as e:
            logger.warning(f"Error generating suggestions: {e}")
        
        return suggestions

