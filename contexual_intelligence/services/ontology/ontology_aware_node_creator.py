"""
Ontology-Aware Node Creator

Uses LLM to create missing ontology nodes based on document analysis.
This ensures the graph matches curated ontology structures.
"""

from typing import List, Dict, Any, Optional
from services.generation.llm_service import LLMService
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType
import logging
import json
import re

logger = logging.getLogger(__name__)


class OntologyAwareNodeCreator:
    """
    Creates ontology-aligned nodes using LLM analysis.
    
    This service:
    1. Analyzes document to identify missing ontology nodes
    2. Creates nodes that match curated ontology patterns
    3. Ensures nodes have correct properties and relationships
    """
    
    def __init__(self, llm_service: Optional[LLMService] = None, neo4j_client: Optional[Neo4jClient] = None):
        self.llm_service = llm_service or LLMService()
        self.neo4j = neo4j_client or Neo4jClient()
        
        # Universal ontology patterns (document-agnostic, not specific to any document type)
        # These are examples to guide the LLM, not hardcoded requirements
        self.ontology_patterns = {
            "Party": "Any parties to the agreement (individuals, companies, entities)",
            "Obligation": "Obligations that parties must perform",
            "ObligationSet": "Grouped or related obligations",
            "LegalConcept": "Legal concepts like breach, default, force majeure",
            "EconomicTerm": "Financial or economic terms (prices, fees, payments)",
            "TimingConcept": "Time-related concepts (dates, periods, deadlines)",
            "EventConcept": "Events that trigger actions or obligations",
            "ContractualObject": "Objects referenced in contract (assets, contracts, deliverables)",
            "Qualifier": "Qualifiers that limit scope (knowledge, materiality, disclosure)",
            "ContextualConcept": "Context that governs or restricts (jurisdiction, law)",
            "LegalEntity": "Legal entities mentioned in the document"
        }
    
    def create_missing_ontology_nodes(
        self,
        document_id: str,
        document_content: str,
        existing_nodes: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Analyze document and create missing ontology nodes.
        
        Args:
            document_id: Document identifier
            document_content: Full document text
            existing_nodes: Already extracted nodes
        
        Returns:
            List of newly created node dictionaries
        """
        logger.info(f"Creating missing ontology nodes for document: {document_id}")
        
        # Get existing node names
        existing_node_names = {n.get("name", n.get("id", "")) for n in existing_nodes if n.get("name") or n.get("id")}
        
        prompt = f"""Analyze this legal document and identify ontology nodes that should exist but may be missing.

DOCUMENT CONTENT:
{document_content[:6000]}

EXISTING NODES (already extracted):
{json.dumps([{"name": n.get("name", n.get("id", "Unknown")), "type": n.get("node_type", "Unknown")} for n in existing_nodes[:30]], indent=2)}

Based on universal legal ontology patterns, identify and create missing nodes. Look for:

1. PARTIES: Any parties to the agreement (use their actual names from the document)
2. OBLIGATIONS: Any obligations mentioned (describe them generically, not with specific names)
3. OBLIGATION SETS: Groups of related obligations (if explicitly grouped in document)
4. LEGAL CONCEPTS: Legal concepts like breach, default, termination, force majeure
5. ECONOMIC TERMS: Financial terms like payments, fees, prices, adjustments (use actual names from document)
6. TIMING CONCEPTS: Time-related concepts like periods, deadlines, dates
7. EVENTS: Events like closing, effective date, termination (use actual names from document)
8. CONTRACTUAL OBJECTS: Objects like contracts, assets, deliverables mentioned
9. QUALIFIERS: Qualifiers like knowledge, materiality, disclosure limitations
10. CONTEXTUAL CONCEPTS: Jurisdiction, governing law, regulatory context
11. LEGAL ENTITIES: Target entities or companies mentioned

IMPORTANT GUIDELINES:
- Use ACTUAL names from the document, not generic placeholders like "Seller" or "Buyer"
- Only create nodes that are EXPLICITLY mentioned in the document
- Do not invent nodes that don't exist in the text
- Use descriptive names based on document language
- For parties, use their legal names or defined term names

For each missing node, provide:
- node_type (one of: Party, Obligation, ObligationSet, LegalConcept, EconomicTerm, TimingConcept, EventConcept, ContractualObject, Qualifier, ContextualConcept, LegalEntity)
- name (use actual name from document, not generic names)
- properties (relevant properties)
- evidence_text (quote from document, max 150 chars)
- confidence (0.0-1.0)

Return ONLY valid JSON (no markdown, no explanations):
{{
    "nodes": [
        {{
            "node_type": "Party",
            "name": "<actual party name from document>",
            "properties": {{
                "party_type": "party role",
                "entity_type": "individual/corporation/etc"
            }},
            "evidence_text": "quote showing this party exists",
            "confidence": 0.95
        }}
    ]
}}

If no missing nodes found, return: {{"nodes": []}}"""

        try:
            system_prompt = """You are a legal ontology expert. Analyze documents and identify missing ontology nodes that should exist based on legal patterns. Only create nodes that are explicitly mentioned in the document. Return only valid JSON."""
            
            # Increase max_tokens significantly for GPT-5/o1 models which use tokens for reasoning
            # Need at least 10000-15000 tokens: reasoning (6000-9000) + content (4000-6000)
            # But reduce for faster processing - use 8000 instead of 15000
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=8000  # Reduced from 15000 to speed up processing
            )
            
            new_nodes = self._parse_node_response(response)
            
            # Filter out nodes that already exist
            filtered_nodes = [
                n for n in new_nodes 
                if n.get("name") and n.get("name") not in existing_node_names
            ]
            
            logger.info(f"Created {len(filtered_nodes)} new ontology nodes")
            return filtered_nodes
            
        except KeyboardInterrupt:
            logger.warning("LLM call interrupted by user. Returning empty nodes list.")
            return []
        except Exception as e:
            logger.warning(f"Error creating ontology nodes: {e}. Continuing without new nodes.")
            logger.debug(f"Error details: {type(e).__name__}: {str(e)}")
            return []
    
    def _parse_node_response(self, response: str) -> List[Dict[str, Any]]:
        """
        Parse LLM response into node dictionaries with enhanced value extraction.
        
        For EconomicTerm nodes, extracts monetary values from evidence_text.
        """
        nodes = []
        
        try:
            # Extract JSON from response
            json_match = re.search(r'\{.*"nodes".*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                for node_data in data.get("nodes", []):
                    node = {
                        "node_type": node_data.get("node_type"),
                        "name": node_data.get("name"),
                        "properties": node_data.get("properties", {}),
                        "evidence_text": node_data.get("evidence_text", ""),
                        "confidence": float(node_data.get("confidence", 0.8))
                    }
                    
                    # Enhanced: Extract monetary values for EconomicTerm nodes
                    if node["node_type"] == "EconomicTerm" and node["evidence_text"]:
                        monetary_value = self._extract_monetary_value(node["evidence_text"])
                        if monetary_value:
                            node["properties"]["value"] = monetary_value["value"]
                            if monetary_value.get("currency"):
                                node["properties"]["currency"] = monetary_value["currency"]
                                node["properties"]["unit"] = monetary_value["currency"]
                            node["properties"]["value_type"] = "float"
                            logger.debug(f"Extracted monetary value for {node['name']}: {monetary_value['value']}")
                    
                    nodes.append(node)
        except Exception as e:
            logger.warning(f"Error parsing node response: {e}")
            logger.debug(f"Response was: {response[:500]}")
        
        return nodes
    
    def _extract_monetary_value(self, text: str) -> Optional[Dict[str, Any]]:
        """
        Extract monetary value from text.
        
        Returns: Dict with value (float) and currency (str) or None
        """
        if not text:
            return None
        
        try:
            # Pattern 1: Currency code + number (EUR 107,500,000.00)
            money_pattern = r'(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)'
            match = re.search(money_pattern, text, re.IGNORECASE)
            if match:
                currency = match.group(1).upper()
                amount_str = match.group(2).replace(',', '')
                amount = float(amount_str)
                if amount >= 1000000:  # At least 1 million
                    return {"value": amount, "currency": currency}
            
            # Pattern 2: Enterprise Value format
            enterprise_pattern = r'Enterprise\s+Value\s+(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)'
            match = re.search(enterprise_pattern, text, re.IGNORECASE)
            if match:
                currency = match.group(1).upper()
                amount_str = match.group(2).replace(',', '')
                amount = float(amount_str)
                if amount >= 1000000:
                    return {"value": amount, "currency": currency}
            
            # Pattern 3: Million suffix (107.5 million)
            million_pattern = r'(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*(?:million|Million|M\b)'
            match = re.search(million_pattern, text, re.IGNORECASE)
            if match:
                amount_str = match.group(1).replace(',', '')
                amount = float(amount_str) * 1000000
                return {"value": amount, "currency": None}
            
            # Pattern 4: Simple large number with commas
            large_number = r'(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)'
            match = re.search(large_number, text)
            if match:
                amount_str = match.group(1).replace(',', '')
                amount = float(amount_str)
                if amount >= 1000000:
                    return {"value": amount, "currency": None}
        except (ValueError, TypeError):
            pass
        
        return None

