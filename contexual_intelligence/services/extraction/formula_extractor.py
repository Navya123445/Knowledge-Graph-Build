"""
Formula Extractor

Extracts purchase price formulas and builds calculation graphs.
Links economic terms with CALCULATED_FROM relationships.

Target: Extract formula structures, not just flat values.
"""

import re
import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from services.generation.llm_service import LLMService
from config.ontology_schema import NodeType, EdgeType

logger = logging.getLogger(__name__)


@dataclass
class ExtractedFormula:
    """Represents an extracted formula"""
    formula_name: str
    formula_expression: str
    components: List[str]  # Component terms (e.g., ["Enterprise Value", "Net Debt", "Working Capital"])
    base_value: Optional[float] = None
    currency: Optional[str] = None
    clause_reference: Optional[str] = None
    evidence_text: str = ""


class FormulaExtractor:
    """
    Extracts purchase price formulas and builds calculation graphs.
    
    Target: Extract formula structures (Enterprise Value + Net Debt + Working Capital adjustments),
    not just flat purchase price values.
    """
    
    def __init__(self, llm_service: Optional[LLMService] = None):
        """
        Initialize formula extractor.
        
        Args:
            llm_service: Optional LLM service for extraction
        """
        self.llm_service = llm_service or LLMService()
    
    def extract_purchase_price_formula(
        self,
        document_content: str,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Tuple[Optional[ExtractedFormula], List[Dict[str, Any]]]:
        """
        Extract purchase price formula structure.
        
        Args:
            document_content: Full document text
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            Tuple of (formula, economic_term_nodes)
            - formula: Extracted formula structure
            - economic_term_nodes: List of economic term nodes for the formula components
        """
        logger.info(f"Extracting purchase price formula from document: {document_id}")
        
        # Find purchase price section (usually Clause 3)
        price_section = self._find_purchase_price_section(document_content)
        
        if not price_section:
            logger.warning("No purchase price section found")
            return None, []
        
        # Extract formula using LLM (most accurate for complex formulas)
        formula = self._extract_formula_with_llm(price_section, document_id, matter_id)
        
        # Also extract using patterns as fallback
        if not formula:
            formula = self._extract_formula_with_patterns(price_section, document_id, matter_id)
        
        # Create economic term nodes for formula components
        economic_term_nodes = []
        if formula:
            economic_term_nodes = self._create_economic_term_nodes(formula, document_id, matter_id)
        
        return formula, economic_term_nodes
    
    def _find_purchase_price_section(self, document_content: str) -> Optional[str]:
        """
        Find the purchase price section in the document.
        
        Args:
            document_content: Full document text
            
        Returns:
            Purchase price section text or None
        """
        # Look for purchase price section (usually Section 3 or "Purchase Price")
        patterns = [
            r'(?:^|\n)\s*(?:3\.|Section\s+3|SECTION\s+3)[:\s]+(?:Purchase\s+Price|Consideration|Purchase\s+and\s+Sale)[^\n]*\n(.*?)(?=\n\s*(?:4\.|Section\s+4|CONDITIONS|$))',
            r'(?:^|\n)\s*(?:Purchase\s+Price|Consideration|Base\s+Price)[^\n]*\n(.*?)(?=\n\s*(?:Adjustment|Payment|Closing|$))',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, document_content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
            if match:
                return match.group(1)
        
        # Fallback: search for price keywords
        price_keywords = ['purchase price', 'base price', 'enterprise value', 'consideration']
        for keyword in price_keywords:
            if keyword in document_content.lower():
                keyword_pos = document_content.lower().find(keyword)
                start = max(0, keyword_pos - 500)
                end = min(len(document_content), keyword_pos + 5000)  # 5k chars
                return document_content[start:end]
        
        return None
    
    def _extract_formula_with_llm(
        self,
        price_section: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> Optional[ExtractedFormula]:
        """
        Extract formula using LLM for accurate structure extraction.
        
        Args:
            price_section: Purchase price section text
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            Extracted formula or None
        """
        try:
            prompt = f"""Extract the purchase price formula structure from this SPA document.

Look for:
- Base purchase price amount and currency
- Formula structure (e.g., "Enterprise Value + Net Debt + Working Capital adjustments")
- Component terms (Enterprise Value, Net Debt, Working Capital, etc.)
- Adjustment mechanisms
- Payment structure

Purchase Price Section:
{price_section[:8000]}

Return JSON with structure:
{{
    "formula_name": "Purchase Price",
    "formula_expression": "Enterprise Value + Net Debt + Working Capital adjustments",
    "components": ["Enterprise Value", "Net Debt", "Working Capital"],
    "base_value": 107500000.00,
    "currency": "EUR",
    "clause_reference": "Clause 3.1",
    "evidence_text": "excerpt from document"
}}

If no formula structure found (only flat value), return:
{{
    "formula_name": "Purchase Price",
    "formula_expression": "Base Purchase Price",
    "components": ["Base Purchase Price"],
    "base_value": <amount>,
    "currency": "<currency>",
    "clause_reference": "<clause>",
    "evidence_text": "<excerpt>"
}}

Return ONLY valid JSON.
"""
            
            response = self.llm_service.generate_text(
                prompt=prompt,
                max_tokens=1000,
                temperature=0.1
            )
            
            # Parse JSON from response
            import json
            json_match = re.search(r'\{[^{}]*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                
                return ExtractedFormula(
                    formula_name=data.get("formula_name", "Purchase Price"),
                    formula_expression=data.get("formula_expression", ""),
                    components=data.get("components", []),
                    base_value=data.get("base_value"),
                    currency=data.get("currency"),
                    clause_reference=data.get("clause_reference"),
                    evidence_text=data.get("evidence_text", "")
                )
        except Exception as e:
            logger.warning(f"LLM formula extraction failed: {e}")
        
        return None
    
    def _extract_formula_with_patterns(
        self,
        price_section: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> Optional[ExtractedFormula]:
        """
        Extract formula using pattern matching.
        
        Args:
            price_section: Purchase price section text
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            Extracted formula or None
        """
        # Pattern 1: "Enterprise Value EUR X plus Net Debt plus Working Capital"
        pattern1 = r'(?:Enterprise\s+Value|Base\s+Price|Purchase\s+Price)\s+([A-Z]{3})\s+([\d,\.]+)\s+(?:plus|and|adjusted\s+by|less)\s+(?:Net\s+Debt|Working\s+Capital|.*?)(?:\s+(?:plus|and|adjusted\s+by|less)\s+(?:Net\s+Debt|Working\s+Capital|.*?))?'
        match1 = re.search(pattern1, price_section, re.IGNORECASE)
        
        if match1:
            currency = match1.group(1)
            base_value_str = match1.group(2).replace(',', '')
            try:
                base_value = float(base_value_str)
            except ValueError:
                base_value = None
            
            # Extract components
            components = ["Enterprise Value"]
            if "net debt" in price_section.lower():
                components.append("Net Debt")
            if "working capital" in price_section.lower():
                components.append("Working Capital")
            
            formula_expr = " + ".join(components)
            
            return ExtractedFormula(
                formula_name="Purchase Price",
                formula_expression=formula_expr,
                components=components,
                base_value=base_value,
                currency=currency,
                clause_reference="Clause 3",
                evidence_text=match1.group(0)
            )
        
        # Pattern 2: Simple flat price
        pattern2 = r'(?:Purchase\s+Price|Base\s+Price|Consideration)\s*(?:of\s+)?(?:is\s+)?(?:EUR|USD|GBP)\s+([\d,\.]+)'
        match2 = re.search(pattern2, price_section, re.IGNORECASE)
        
        if match2:
            currency_match = re.search(r'(EUR|USD|GBP)', price_section, re.IGNORECASE)
            currency = currency_match.group(1) if currency_match else "EUR"
            base_value_str = match2.group(1).replace(',', '')
            try:
                base_value = float(base_value_str)
            except ValueError:
                base_value = None
            
            return ExtractedFormula(
                formula_name="Purchase Price",
                formula_expression="Base Purchase Price",
                components=["Base Purchase Price"],
                base_value=base_value,
                currency=currency,
                clause_reference="Clause 3",
                evidence_text=match2.group(0)
            )
        
        return None
    
    def _create_economic_term_nodes(
        self,
        formula: ExtractedFormula,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """
        Create economic term nodes for formula components.
        
        Args:
            formula: Extracted formula
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            List of economic term node dictionaries
        """
        nodes = []
        
        # Create node for the main formula (Purchase Price)
        nodes.append({
            "id": f"economic_term_{document_id}_purchase_price",
            "name": "PurchasePrice",
            "node_type": NodeType.ECONOMIC_TERM.value,
            "document_id": document_id,
            "matter_id": matter_id,
            "properties": {
                "value": formula.base_value,
                "currency": formula.currency,
                "formula_expression": formula.formula_expression,
                "calculation_methodology": "Formula-based",
                "clause_reference": formula.clause_reference,
                "evidence_text": formula.evidence_text
            }
        })
        
        # Create nodes for each component
        for component in formula.components:
            if component != "Purchase Price" and component != "Base Purchase Price":
                component_id = component.replace(" ", "").lower()
                nodes.append({
                    "id": f"economic_term_{document_id}_{component_id}",
                    "name": component,
                    "node_type": NodeType.ECONOMIC_TERM.value,
                    "document_id": document_id,
                    "matter_id": matter_id,
                    "properties": {
                        "value": None,  # Will be calculated or extracted separately
                        "currency": formula.currency,
                        "calculation_methodology": "Component of Purchase Price formula",
                        "clause_reference": formula.clause_reference
                    }
                })
        
        return nodes
    
    def create_calculation_edges(
        self,
        formula: ExtractedFormula,
        document_id: str
    ) -> List[Dict[str, Any]]:
        """
        Create CALCULATED_FROM edges for formula components.
        
        Args:
            formula: Extracted formula
            document_id: Document identifier
            
        Returns:
            List of edge dictionaries
        """
        edges = []
        
        purchase_price_id = f"economic_term_{document_id}_purchase_price"
        
        # Create edges from Purchase Price to each component
        for component in formula.components:
            if component != "Purchase Price" and component != "Base Purchase Price":
                component_id = component.replace(" ", "").lower()
                component_node_id = f"economic_term_{document_id}_{component_id}"
                
                edges.append({
                    "source_id": purchase_price_id,
                    "target_id": component_node_id,
                    "edge_type": EdgeType.CALCULATED_FROM.value,
                    "properties": {
                        "formula_component": True,
                        "calculation_order": formula.components.index(component)
                    }
                })
        
        return edges
