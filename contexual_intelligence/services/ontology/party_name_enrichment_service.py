"""
Party Name Enrichment Service

Enriches Party nodes (Seller, Buyer) with actual company names extracted from documents.
Uses LLM to understand the relationship between party roles and actual entity names.
"""

import logging
import json
import re
import datetime
from typing import Dict, Any, Optional, List
from services.generation.llm_service import LLMService
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType

logger = logging.getLogger(__name__)


class PartyNameEnrichmentService:
    """
    Enriches Party nodes with actual company names by analyzing document content
    and matching entity names to party roles (Seller, Buyer, etc.).
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None, llm_service: Optional[LLMService] = None):
        self.neo4j = neo4j_client or Neo4jClient()
        self.llm_service = llm_service or LLMService()
    
    def enrich_party_names(
        self,
        document_id: str,
        document_content: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Enrich Party nodes with actual company names from the document.
        
        Args:
            document_id: Document ID
            document_content: Optional document content (if not provided, will fetch from graph)
        
        Returns:
            Summary of enrichment operations
        """
        summary = {
            "parties_enriched": 0,
            "names_linked": 0,
            "relationships_created": 0,
            "errors": []
        }
        
        try:
            # Get document content if not provided
            if not document_content:
                document_content = self._get_document_content(document_id)
            
            if not document_content:
                logger.warning(f"No document content found for {document_id}")
                return summary
            
            # Get existing Party nodes for this document
            parties = self._get_party_nodes(document_id)
            
            if not parties:
                logger.info(f"No Party nodes found for document {document_id}")
                return summary
            
            # Use LLM to analyze party names and roles
            party_mappings = self._analyze_party_names_with_llm(document_content, parties)
            
            # Enrich Party nodes with actual names
            for party in parties:
                party_id = party.get("id") or party.get("party_id")
                party_name = party.get("name", "")
                party_type = party.get("party_type", "")
                
                # Find matching actual name from LLM analysis
                actual_name = self._find_actual_name_for_party(
                    party_name=party_name,
                    party_type=party_type,
                    party_mappings=party_mappings
                )
                
                if actual_name:
                    # Update Party node with actual name
                    updated = self._update_party_with_actual_name(
                        party_id=party_id,
                        actual_name=actual_name,
                        document_id=document_id
                    )
                    
                    if updated:
                        summary["parties_enriched"] += 1
                        logger.info(f"Enriched Party '{party_name}' with actual name: '{actual_name}'")
                    
                    # Link to LegalEntity node if it exists
                    linked = self._link_party_to_legal_entity(
                        party_id=party_id,
                        actual_name=actual_name,
                        document_id=document_id
                    )
                    
                    if linked:
                        summary["names_linked"] += 1
                        summary["relationships_created"] += 1
                else:
                    logger.debug(f"No actual name found for Party '{party_name}'")
            
            logger.info(f"Party name enrichment complete: {summary['parties_enriched']} parties enriched, {summary['names_linked']} names linked")
            
        except Exception as e:
            logger.error(f"Error enriching party names: {e}", exc_info=True)
            summary["errors"].append(str(e))
        
        return summary
    
    def _get_document_content(self, document_id: str) -> Optional[str]:
        """Get document content from graph."""
        query = """
        MATCH (d:Document)
        WHERE d.document_id = $document_id OR d.id = $document_id
        OPTIONAL MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
        RETURN d.title as title, 
               COLLECT(c.content) as clause_contents
        LIMIT 1
        """
        
        result = self.neo4j.query(query, {"document_id": document_id})
        
        if result:
            clause_contents = result[0].get("clause_contents", [])
            # Combine first 10 clauses (or all if less than 10)
            content = " ".join([str(c) for c in clause_contents[:10] if c])
            return content
        
        return None
    
    def _get_party_nodes(self, document_id: str) -> List[Dict[str, Any]]:
        """Get all Party nodes for a document."""
        query = """
        MATCH (p:Party)
        WHERE p.document_id = $document_id
        RETURN p.id as id, p.party_id as party_id, p.name as name, 
               p.party_type as party_type, p.entity_type as entity_type,
               p.actual_name as actual_name, p.company_name as company_name
        """
        
        result = self.neo4j.query(query, {"document_id": document_id})
        return [dict(r) for r in result]
    
    def _analyze_party_names_with_llm(
        self,
        document_content: str,
        parties: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Use LLM to analyze document and map actual company names to party roles.
        
        Returns:
            Dictionary mapping party roles to actual names
        """
        # Build context about existing parties
        party_context = "\n".join([
            f"- {p.get('name')} (role: {p.get('party_type', 'unknown')})"
            for p in parties
        ])
        
        # Limit content length
        content_preview = document_content[:8000]
        
        prompt = f"""Analyze this legal document and identify the ACTUAL COMPANY NAMES for each party role.

DOCUMENT CONTENT:
{content_preview}

EXISTING PARTY ROLES IN GRAPH:
{party_context}

INSTRUCTIONS:
1. Identify the ACTUAL COMPANY NAME (not just "Seller" or "Buyer") for each party role
2. For Seller: Find the company name that is selling/transferring assets or shares
3. For Buyer: Find the company name that is buying/acquiring assets or shares
4. For Target Companies: Identify companies whose shares are being sold (e.g., "CompanyA HoldCo and CompanyB NewCo")
5. For Business: Identify the business name (e.g., "Business Entities" or the actual business name)
6. Understand relationships:
   - "The Seller, through its subsidiaries, owns and operates the Business ('[Business Name]')"
   - "All issued and outstanding shares in [CompanyA] and [CompanyB]"
   - These indicate: Seller owns the Business, and is selling shares in target companies

EXAMPLES:
- If document says "Seller: ABC Corp" → Seller actual name is "ABC Corp"
- If document says "The Seller, through its subsidiaries, owns and operates the Business ('[Business Name]')" → Seller's business is "[Business Name]"
- If document says "shares in [CompanyA] and [CompanyB]" → Target companies are "[CompanyA]" and "[CompanyB]"

Return JSON format:
{{
  "seller": {{
    "actual_name": "Actual Company Name or null if not found",
    "business_name": "Business name if different (e.g., '[Business Name] Entities')",
    "confidence": 0.95,
    "evidence": "Quote from document"
  }},
  "buyer": {{
    "actual_name": "Actual Company Name or null if not found",
    "confidence": 0.95,
    "evidence": "Quote from document"
  }},
  "target_companies": [
    {{
      "name": "Company Name (e.g., '[Company] HoldCo')",
      "confidence": 0.95,
      "evidence": "Quote from document"
    }}
  ],
  "business": {{
    "name": "Business Name (e.g., '[Business Name] Entities')",
    "confidence": 0.95,
    "evidence": "Quote from document"
  }}
}}

Return ONLY the JSON object, no other text."""

        system_prompt = "You are a legal document analysis expert. Extract actual company names and map them to party roles. Return only valid JSON."

        try:
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=2000
            )
            
            # Parse JSON response
            json_str = response.strip()
            json_str = re.sub(r'```json\s*', '', json_str)
            json_str = re.sub(r'```\s*$', '', json_str)
            
            start = json_str.find('{')
            end = json_str.rfind('}') + 1
            if start >= 0 and end > start:
                json_str = json_str[start:end]
            
            mappings = json.loads(json_str)
            logger.info(f"LLM analysis extracted party mappings: {list(mappings.keys())}")
            return mappings
            
        except Exception as e:
            logger.error(f"Error analyzing party names with LLM: {e}", exc_info=True)
            return {}
    
    def _find_actual_name_for_party(
        self,
        party_name: str,
        party_type: str,
        party_mappings: Dict[str, Any]
    ) -> Optional[str]:
        """Find actual name for a party based on role."""
        party_name_lower = party_name.lower()
        party_type_lower = party_type.lower() if party_type else ""
        
        # Check seller
        if "seller" in party_name_lower or party_type_lower == "seller":
            seller_info = party_mappings.get("seller", {})
            return seller_info.get("actual_name") or seller_info.get("business_name")
        
        # Check buyer
        if "buyer" in party_name_lower or party_type_lower == "buyer":
            buyer_info = party_mappings.get("buyer", {})
            return buyer_info.get("actual_name")
        
        # Check target companies
        if "target" in party_name_lower or party_type_lower == "target":
            target_companies = party_mappings.get("target_companies", [])
            if target_companies:
                # Join multiple target companies
                names = [tc.get("name") for tc in target_companies if tc.get("name")]
                return " and ".join(names) if names else None
        
        # Check business
        if "business" in party_name_lower:
            business_info = party_mappings.get("business", {})
            return business_info.get("name")
        
        return None
    
    def _update_party_with_actual_name(
        self,
        party_id: str,
        actual_name: str,
        document_id: str
    ) -> bool:
        """Update Party node with actual company name."""
        query = """
        MATCH (p:Party)
        WHERE (p.id = $party_id OR p.party_id = $party_id)
          AND p.document_id = $document_id
        SET p.actual_name = $actual_name,
            p.company_name = $actual_name,
            p.enriched = true,
            p.enriched_at = datetime()
        RETURN p.id as id
        """
        
        try:
            result = self.neo4j.query(query, {
                "party_id": party_id,
                "document_id": document_id,
                "actual_name": actual_name
            })
            
            return len(result) > 0
        except Exception as e:
            logger.error(f"Error updating Party node: {e}", exc_info=True)
            return False
    
    def _link_party_to_legal_entity(
        self,
        party_id: str,
        actual_name: str,
        document_id: str
    ) -> bool:
        """
        Link Party node to LegalEntity node if it exists.
        Creates relationship: Party-[:IS_ENTITY]->LegalEntity
        """
        # Normalize name for matching (remove common suffixes, case-insensitive)
        normalized_name = self._normalize_entity_name(actual_name)
        
        # Find matching LegalEntity nodes
        query = """
        MATCH (le:LegalEntity)
        WHERE le.document_id = $document_id
          AND (
            toLower(le.name) = toLower($actual_name)
            OR toLower(le.name) CONTAINS toLower($normalized_name)
            OR toLower($normalized_name) CONTAINS toLower(le.name)
            OR le.name CONTAINS $normalized_name
          )
        RETURN le.id as id, le.name as name
        LIMIT 1
        """
        
        try:
            result = self.neo4j.query(query, {
                "document_id": document_id,
                "actual_name": actual_name,
                "normalized_name": normalized_name
            })
            
            if result:
                legal_entity_id = result[0].get("id")
                legal_entity_name = result[0].get("name")
                
                # Create relationship
                rel_query = """
                MATCH (p:Party), (le:LegalEntity)
                WHERE (p.id = $party_id OR p.party_id = $party_id)
                  AND le.id = $legal_entity_id
                  AND p.document_id = $document_id
                MERGE (p)-[r:IS_ENTITY]->(le)
                SET r.created_at = datetime()
                RETURN r
                """
                
                rel_result = self.neo4j.query(rel_query, {
                    "party_id": party_id,
                    "legal_entity_id": legal_entity_id,
                    "document_id": document_id
                })
                
                if rel_result:
                    logger.info(f"Linked Party to LegalEntity: '{actual_name}' -> '{legal_entity_name}'")
                    return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error linking Party to LegalEntity: {e}", exc_info=True)
            return False
    
    def _normalize_entity_name(self, name: str) -> str:
        """Normalize entity name for matching (remove common suffixes, etc.)."""
        if not name:
            return ""
        
        # Remove common suffixes
        normalized = name.strip()
        suffixes = [" Inc.", " Inc", " LLC", " L.L.C.", " Corp.", " Corp", " Ltd.", " Ltd", " LP", " L.P."]
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)].strip()
        
        return normalized


# Import regex for JSON parsing
import re

