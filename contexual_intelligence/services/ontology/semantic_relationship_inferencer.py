"""
Semantic Relationship Inference Service

Uses LLM to infer semantic relationships between nodes based on document context.
This enables dynamic relationship creation without hardcoding patterns.
"""

from typing import List, Dict, Any, Optional
from services.generation.llm_service import LLMService
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
import logging
import json
import re

logger = logging.getLogger(__name__)


class SemanticRelationshipInferencer:
    """
    Infers semantic relationships between nodes using LLM analysis.
    
    This service:
    1. Analyzes extracted nodes and their context
    2. Infers relationships based on legal semantics
    3. Creates edges that match ontology patterns (survivesUntil, obligatedTo, etc.)
    """
    
    def __init__(self, llm_service: Optional[LLMService] = None, neo4j_client: Optional[Neo4jClient] = None):
        self.llm_service = llm_service or LLMService()
        self.neo4j = neo4j_client or Neo4jClient()
        
        # Universal relationship patterns (document-agnostic, not tied to specific document types)
        self.relationship_examples = {
            "SURVIVES_UNTIL": "Entity survives until a time period or event",
            "OBLIGATED_TO": "Party is obligated to perform an obligation",
            "GOVERNED_BY": "Entity is governed by rules or principles",
            "RESTRICTED_BY": "Concept is restricted by context or qualifier",
            "REQUIRES_CONSENT": "Action requires consent from third party",
            "CAPPED_BY": "Liability or obligation is capped by limit",
            "SUBJECT_TO": "Entity is subject to condition or threshold",
            "QUALIFIED_BY": "Statement is qualified by qualifier or limitation",
            "LIMITED_BY": "Entity is limited by constraint or qualifier",
            "BACKED_BY": "Obligation is backed by guarantor or security",
            "GUARANTEES": "Party guarantees obligations or performance",
            "INCLUDED_IN": "Entity is included in another entity",
            "TRIGGERED_BY": "Event is triggered by condition or action",
            "REQUIRED_FOR": "Entity is required for event or action",
            "DEPENDS_ON": "Entity depends on another entity",
            "WAIVED_BY": "Requirement can be waived by party",
            "TERMINATES_UPON": "Agreement terminates upon event or condition",
            "DUE_AT": "Obligation is due at specific time or event",
            "SET_BY": "Timing or parameter is set by clause or agreement",
            "APPLIES_TO": "Rule or concept applies to entity",
            "SUPPLEMENTS": "Document supplements another document",
            "RELATES_TO": "Entity relates to another entity",
            "PERFORMED_BY": "Obligation is performed by party"
        }
    
    def infer_relationships_for_document(
        self,
        document_id: str,
        document_content: str,
        clauses: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Infer semantic relationships for all nodes in a document.
        
        Args:
            document_id: Document identifier
            document_content: Full document text
            clauses: List of clause dictionaries with extracted nodes
        
        Returns:
            List of inferred relationship dictionaries
        """
        logger.info(f"Inferring semantic relationships for document: {document_id}")
        
        # Get all nodes for this document
        nodes = self._get_document_nodes(document_id)
        
        if not nodes:
            logger.warning(f"No nodes found for document {document_id}")
            return []
        
        # Group nodes by type for better analysis
        nodes_by_type = self._group_nodes_by_type(nodes)
        
        # Infer relationships in batches (to manage token limits)
        all_relationships = []
        
        # Batch 1: Obligation-related relationships
        obligation_rels = self._infer_obligation_relationships(
            nodes_by_type, document_content, clauses
        )
        all_relationships.extend(obligation_rels)
        
        # Batch 2: Economic term relationships
        economic_rels = self._infer_economic_relationships(
            nodes_by_type, document_content, clauses
        )
        all_relationships.extend(economic_rels)
        
        # Batch 3: Temporal relationships
        temporal_rels = self._infer_temporal_relationships(
            nodes_by_type, document_content, clauses
        )
        all_relationships.extend(temporal_rels)
        
        # Batch 4: Risk allocation relationships
        risk_rels = self._infer_risk_allocation_relationships(
            nodes_by_type, document_content, clauses
        )
        all_relationships.extend(risk_rels)
        
        # Batch 5: Qualifier relationships
        qualifier_rels = self._infer_qualifier_relationships(
            nodes_by_type, document_content, clauses
        )
        all_relationships.extend(qualifier_rels)
        
        logger.info(f"Inferred {len(all_relationships)} semantic relationships")
        return all_relationships
    
    def _infer_obligation_relationships(
        self,
        nodes_by_type: Dict[str, List[Dict]],
        document_content: str,
        clauses: List[Dict]
    ) -> List[Dict[str, Any]]:
        """Infer obligation-related relationships using LLM"""
        
        obligations = nodes_by_type.get("Obligation", [])
        parties = nodes_by_type.get("Party", [])
        obligation_sets = nodes_by_type.get("ObligationSet", [])
        
        if not obligations and not obligation_sets:
            return []
        
        prompt = f"""Analyze this legal document and infer obligation-related relationships.

DOCUMENT CONTENT (relevant sections):
{document_content[:4000]}

EXTRACTED NODES:
Obligations: {[n.get('name', n.get('id', 'Unknown')) for n in obligations[:10]]}
Parties: {[n.get('name', n.get('id', 'Unknown')) for n in parties[:10]]}
Obligation Sets: {[n.get('name', n.get('id', 'Unknown')) for n in obligation_sets[:10]]}

IMPORTANT: This is a document-agnostic analysis. Do not assume specific party names like "Seller" or "Buyer".
Use the actual party names found in the document.

Infer these universal relationship types if they exist:
1. OBLIGATED_TO: Party → Obligation (which party must perform which obligation)
2. OBLIGATES: Covenant/Clause → Party (what creates obligation for which party)
3. BACKED_BY: Obligation → Party (which obligation is backed by which guarantor/party)
4. GUARANTEES: Party → ObligationSet (which party guarantees which obligations)
5. PERFORMED_BY: Obligation → Party (who performs the obligation)

For each relationship found, provide:
- source_node_name (exact name from nodes list above - use actual names, not generic terms)
- target_node_name (exact name from nodes list above - use actual names, not generic terms)
- relationship_type (one of: OBLIGATED_TO, OBLIGATES, BACKED_BY, GUARANTEES, PERFORMED_BY)
- confidence (0.0-1.0)
- evidence_text (quote from document, max 100 chars)
- rationale (why this relationship exists, max 50 chars)

Return ONLY valid JSON (no markdown, no explanations):
{{
    "relationships": [
        {{
            "source_node_name": "<actual party name from document>",
            "target_node_name": "<actual obligation name from document>",
            "relationship_type": "OBLIGATED_TO",
            "confidence": 0.95,
            "evidence_text": "quote from document showing relationship",
            "rationale": "brief explanation"
        }}
    ]
}}

If no relationships found, return: {{"relationships": []}}"""

        try:
            system_prompt = """You are a legal ontology expert. Analyze legal documents and infer semantic relationships between entities. Return only valid JSON."""
            
            # Increase max_tokens for GPT-5/o1 models which use tokens for reasoning
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=10000  # Increased from 2000 to handle GPT-5 reasoning tokens
            )
            
            relationships = self._parse_relationship_response(response, "obligation")
            return relationships
            
        except Exception as e:
            logger.warning(f"Error inferring obligation relationships: {e}")
            return []
    
    def _infer_temporal_relationships(
        self,
        nodes_by_type: Dict[str, List[Dict]],
        document_content: str,
        clauses: List[Dict]
    ) -> List[Dict[str, Any]]:
        """Infer temporal relationships (survivesUntil, dueAt, setBy, etc.)"""
        
        obligations = nodes_by_type.get("Obligation", [])
        warranties = nodes_by_type.get("Warranty", [])
        timing_concepts = nodes_by_type.get("TimingConcept", [])
        event_concepts = nodes_by_type.get("EventConcept", [])
        covenants = nodes_by_type.get("Covenant", [])
        
        if not (obligations or warranties or covenants) or not timing_concepts:
            return []
        
        prompt = f"""Analyze temporal relationships in this legal document.

DOCUMENT CONTENT (relevant sections):
{document_content[:4000]}

EXTRACTED NODES:
Obligations: {[n.get('name', n.get('id', 'Unknown')) for n in obligations[:10]]}
Warranties: {[n.get('name', n.get('id', 'Unknown')) for n in warranties[:10]]}
Covenants: {[n.get('name', n.get('id', 'Unknown')) for n in covenants[:10]]}
Timing Concepts: {[n.get('name', n.get('id', 'Unknown')) for n in timing_concepts[:10]]}
Events: {[n.get('name', n.get('id', 'Unknown')) for n in event_concepts[:10]]}

Infer these temporal relationships:
1. SURVIVES_UNTIL: Obligation/Warranty/Covenant → TimingConcept (survival period)
2. DUE_AT: Obligation → TimingConcept (when obligation is due)
3. SET_BY: TimingConcept → Clause (where timing is defined)
4. TRIGGERED_BY: EventConcept → Condition/Event (what triggers event)
5. TERMINATES_UPON: Covenant/Obligation → EventConcept (when it ends)
6. REQUIRED_FOR: ConditionPrecedent → EventConcept (required for event)

For each relationship, provide:
- source_node_name (exact name from nodes list)
- target_node_name (exact name from nodes list)
- relationship_type (one of: SURVIVES_UNTIL, DUE_AT, SET_BY, TRIGGERED_BY, TERMINATES_UPON, REQUIRED_FOR)
- confidence (0.0-1.0)
- evidence_text (quote from document, max 100 chars)
- rationale (max 50 chars)

Return ONLY valid JSON with relationships array."""

        try:
            system_prompt = """You are a legal ontology expert specializing in temporal relationships. Return only valid JSON."""
            
            # Increase max_tokens for GPT-5/o1 models which use tokens for reasoning
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=10000  # Increased from 2000 to handle GPT-5 reasoning tokens
            )
            
            relationships = self._parse_relationship_response(response, "temporal")
            return relationships
            
        except Exception as e:
            logger.warning(f"Error inferring temporal relationships: {e}")
            return []
    
    def _infer_risk_allocation_relationships(
        self,
        nodes_by_type: Dict[str, List[Dict]],
        document_content: str,
        clauses: List[Dict]
    ) -> List[Dict[str, Any]]:
        """Infer risk allocation relationships (cappedBy, subjectTo, etc.)"""
        
        indemnities = nodes_by_type.get("Indemnity", [])
        warranties = nodes_by_type.get("Warranty", [])
        economic_terms = nodes_by_type.get("EconomicTerm", [])
        qualifiers = nodes_by_type.get("Qualifier", [])
        
        if not (indemnities or warranties):
            return []
        
        prompt = f"""Analyze risk allocation relationships in this legal document.

DOCUMENT CONTENT (relevant sections):
{document_content[:4000]}

EXTRACTED NODES:
Indemnities: {[n.get('name', n.get('id', 'Unknown')) for n in indemnities[:10]]}
Warranties: {[n.get('name', n.get('id', 'Unknown')) for n in warranties[:10]]}
Economic Terms: {[n.get('name', n.get('id', 'Unknown')) for n in economic_terms[:10]]}
Qualifiers: {[n.get('name', n.get('id', 'Unknown')) for n in qualifiers[:10]]}

Infer these risk allocation relationships:
1. CAPPED_BY: Indemnity → Cap/EconomicTerm (liability cap)
2. SUBJECT_TO: Indemnity → Basket/EconomicTerm (subject to basket)
3. QUALIFIED_BY: Warranty → Qualifier (qualified by knowledge/disclosure)
4. LIMITED_BY: Warranty → Qualifier/Limitation (limited by qualifier)

For each relationship, provide:
- source_node_name (exact name from nodes list)
- target_node_name (exact name from nodes list)
- relationship_type (one of: CAPPED_BY, SUBJECT_TO, QUALIFIED_BY, LIMITED_BY)
- confidence (0.0-1.0)
- evidence_text (quote from document, max 100 chars)
- rationale (max 50 chars)

Return ONLY valid JSON with relationships array."""

        try:
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt="You are a legal ontology expert. Return only valid JSON.",
                max_tokens=2000
            )
            
            relationships = self._parse_relationship_response(response, "risk")
            return relationships
            
        except Exception as e:
            logger.warning(f"Error inferring risk relationships: {e}")
            return []
    
    def _infer_economic_relationships(
        self,
        nodes_by_type: Dict[str, List[Dict]],
        document_content: str,
        clauses: List[Dict]
    ) -> List[Dict[str, Any]]:
        """Infer economic term relationships (includedIn, governedBy, etc.)"""
        
        economic_terms = nodes_by_type.get("EconomicTerm", [])
        
        if len(economic_terms) < 2:
            return []
        
        prompt = f"""Analyze economic relationships in this legal document.

DOCUMENT CONTENT (relevant sections):
{document_content[:4000]}

EXTRACTED ECONOMIC TERMS:
{[n.get('name', n.get('id', 'Unknown')) for n in economic_terms[:15]]}

Infer these economic relationships:
1. INCLUDED_IN: EconomicTerm → EconomicTerm (e.g., WorkingCapital included in PurchasePrice)
2. GOVERNED_BY: EconomicTerm → EconomicTerm (e.g., PurchasePrice governed by AdjustmentPrinciples)
3. CALCULATED_FROM: EconomicTerm → EconomicTerm (calculation dependency)
4. ADJUSTED_BY: EconomicTerm → EconomicTerm (adjustment relationship)

For each relationship, provide:
- source_node_name (exact name from nodes list)
- target_node_name (exact name from nodes list)
- relationship_type (one of: INCLUDED_IN, GOVERNED_BY, CALCULATED_FROM, ADJUSTED_BY)
- confidence (0.0-1.0)
- evidence_text (quote from document, max 100 chars)
- rationale (max 50 chars)

Return ONLY valid JSON with relationships array."""

        try:
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt="You are a legal ontology expert. Return only valid JSON.",
                max_tokens=2000
            )
            
            relationships = self._parse_relationship_response(response, "economic")
            return relationships
            
        except Exception as e:
            logger.warning(f"Error inferring economic relationships: {e}")
            return []
    
    def _infer_qualifier_relationships(
        self,
        nodes_by_type: Dict[str, List[Dict]],
        document_content: str,
        clauses: List[Dict]
    ) -> List[Dict[str, Any]]:
        """Infer qualifier relationships (qualifies, limits, etc.)"""
        
        qualifiers = nodes_by_type.get("Qualifier", [])
        warranties = nodes_by_type.get("Warranty", [])
        contextual_concepts = nodes_by_type.get("ContextualConcept", [])
        
        if not qualifiers:
            return []
        
        prompt = f"""Analyze qualifier relationships in this legal document.

DOCUMENT CONTENT (relevant sections):
{document_content[:4000]}

EXTRACTED NODES:
Qualifiers: {[n.get('name', n.get('id', 'Unknown')) for n in qualifiers[:10]]}
Warranties: {[n.get('name', n.get('id', 'Unknown')) for n in warranties[:10]]}
Contextual Concepts: {[n.get('name', n.get('id', 'Unknown')) for n in contextual_concepts[:10]]}

Infer these qualifier relationships:
1. QUALIFIES: Qualifier → Warranty/Clause (qualifies scope)
2. LIMITS: Qualifier → Warranty/Clause (limits scope)
3. RESTRICTED_BY: Concept → ContextualConcept (restriction)

For each relationship, provide:
- source_node_name (exact name from nodes list)
- target_node_name (exact name from nodes list)
- relationship_type (one of: QUALIFIES, LIMITS, RESTRICTED_BY)
- confidence (0.0-1.0)
- evidence_text (quote from document, max 100 chars)
- rationale (max 50 chars)

Return ONLY valid JSON with relationships array."""

        try:
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt="You are a legal ontology expert. Return only valid JSON.",
                max_tokens=2000
            )
            
            relationships = self._parse_relationship_response(response, "qualifier")
            return relationships
            
        except Exception as e:
            logger.warning(f"Error inferring qualifier relationships: {e}")
            return []
    
    def _parse_relationship_response(self, response: str, category: str) -> List[Dict[str, Any]]:
        """Parse LLM response into relationship dictionaries"""
        relationships = []
        
        try:
            # Extract JSON from response
            json_match = re.search(r'\{.*"relationships".*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                for rel_data in data.get("relationships", []):
                    relationships.append({
                        "source_node_name": rel_data.get("source_node_name"),
                        "target_node_name": rel_data.get("target_node_name"),
                        "relationship_type": rel_data.get("relationship_type"),
                        "confidence": float(rel_data.get("confidence", 0.8)),
                        "evidence_text": rel_data.get("evidence_text", ""),
                        "rationale": rel_data.get("rationale", ""),
                        "category": category
                    })
        except Exception as e:
            logger.warning(f"Error parsing relationship response: {e}")
            logger.debug(f"Response was: {response[:500]}")
        
        return relationships
    
    def _get_document_nodes(self, document_id: str) -> List[Dict[str, Any]]:
        """Get all nodes for a document from Neo4j"""
        query = """
        MATCH (n)
        WHERE n.document_id = $document_id OR n.doc_id = $document_id
        RETURN n, labels(n) as node_types
        """
        results = self.neo4j.query(query, {"document_id": document_id})
        
        nodes = []
        for record in results:
            node_data = dict(record.get("n", {}))
            node_types = record.get("node_types", [])
            node_data["node_type"] = node_types[0] if node_types else "Unknown"
            # Ensure name field exists
            if "name" not in node_data:
                node_data["name"] = node_data.get("id") or node_data.get("clause_id") or node_data.get("atom_id") or "Unknown"
            nodes.append(node_data)
        
        return nodes
    
    def _group_nodes_by_type(self, nodes: List[Dict]) -> Dict[str, List[Dict]]:
        """Group nodes by their type"""
        grouped = {}
        for node in nodes:
            node_type = node.get("node_type", "Unknown")
            if node_type not in grouped:
                grouped[node_type] = []
            grouped[node_type].append(node)
        return grouped

