"""
SPA Module Node Extractor

Extracts specialized SPA module nodes from documents:
- Consideration (purchase price mechanics)
- RepresentationsWarranties (rep categories)
- Covenants (ongoing obligations)
- IndemnityLimitations (cap, basket, survival)
- DisclosureSchedules (schedule mappings)
- EscrowArrangement (escrow holdback)
- SurvivalPeriod (survival periods)
- DealStructure (share vs asset deal)
- EquityInstrument (equity instruments)
- Cap (indemnity cap)
- Basket (indemnity basket)
"""

import logging
from typing import List, Dict, Any, Optional
from services.generation.llm_service import LLMService
from config.ontology_schema import NodeType, EdgeType

logger = logging.getLogger(__name__)


class SPAModuleExtractor:
    """
    Extracts SPA module nodes from legal documents.
    
    These are specialized nodes for Stock Purchase Agreements that provide
    structured representation of key SPA components.
    """
    
    def __init__(self, llm_service: Optional[LLMService] = None):
        """
        Initialize SPA Module Extractor.
        
        Args:
            llm_service: Optional LLM service for extraction
        """
        self.llm_service = llm_service or LLMService()
    
    def extract_spa_modules(
        self,
        document_content: str,
        document_id: str,
        matter_id: Optional[str] = None,
        clauses: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract SPA module nodes from document.
        
        Args:
            document_content: Full document text
            document_id: Document identifier
            matter_id: Optional matter identifier
            clauses: Optional list of extracted clauses
        
        Returns:
            List of SPA module node dictionaries
        """
        logger.info(f"Extracting SPA module nodes from document: {document_id}")
        
        extracted_nodes = []
        
        # Extract each SPA module type
        extracted_nodes.extend(self._extract_consideration(document_content, document_id, matter_id))
        extracted_nodes.extend(self._extract_representations_warranties(document_content, document_id, matter_id))
        extracted_nodes.extend(self._extract_covenants(document_content, document_id, matter_id))
        extracted_nodes.extend(self._extract_indemnity_limitations(document_content, document_id, matter_id))
        extracted_nodes.extend(self._extract_disclosure_schedules(document_content, document_id, matter_id))
        extracted_nodes.extend(self._extract_escrow_arrangement(document_content, document_id, matter_id))
        extracted_nodes.extend(self._extract_survival_period(document_content, document_id, matter_id))
        extracted_nodes.extend(self._extract_deal_structure(document_content, document_id, matter_id))
        extracted_nodes.extend(self._extract_equity_instrument(document_content, document_id, matter_id))
        extracted_nodes.extend(self._extract_cap(document_content, document_id, matter_id))
        extracted_nodes.extend(self._extract_basket(document_content, document_id, matter_id))
        
        logger.info(f"Extracted {len(extracted_nodes)} SPA module nodes")
        return extracted_nodes
    
    def _extract_consideration(
        self,
        content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract Consideration nodes (purchase price mechanics)"""
        # Check if document mentions purchase price or consideration
        price_keywords = ['purchase price', 'consideration', 'base price', 'purchase amount', 'transaction value']
        if not any(keyword in content.lower() for keyword in price_keywords):
            return []
        
        try:
            prompt = f"""Extract purchase price/consideration information from this legal document.

Document excerpt:
{content[:5000]}

Extract:
1. Base purchase price amount and currency
2. Adjustment mechanisms (working capital, net debt, etc.)
3. Payment structure (cash, stock, earnout, etc.)
4. Escrow/holdback amounts

Return JSON with structure:
{{
    "base_price": "amount and currency",
    "adjustment_mechanism": "description",
    "payment_structure": "description",
    "escrow_amount": "amount if applicable"
}}

If no consideration information found, return {{}}.
"""
            response = self.llm_service.generate_text(prompt, temperature=0.1)
            
            # Try to parse JSON from response
            import json
            import re
            json_match = re.search(r'\{[^{}]*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                if data and data.get("base_price"):
                    return [{
                        "id": f"consideration_{document_id}",
                        "name": "Consideration",
                        "node_type": NodeType.CONSIDERATION.value,
                        "document_id": document_id,
                        "matter_id": matter_id,
                        "properties": {
                            "base_price": data.get("base_price", ""),
                            "adjustment_mechanism": data.get("adjustment_mechanism", ""),
                            "payment_structure": data.get("payment_structure", ""),
                            "escrow_amount": data.get("escrow_amount", "")
                        }
                    }]
        except Exception as e:
            logger.debug(f"Error extracting Consideration (may not be present): {e}")
        
        # Return basic node if price keywords found but extraction failed
        return [{
            "id": f"consideration_{document_id}",
            "name": "Consideration",
            "node_type": NodeType.CONSIDERATION.value,
            "document_id": document_id,
            "matter_id": matter_id,
            "properties": {}
        }]
    
    def _extract_representations_warranties(
        self,
        content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract RepresentationsWarranties nodes"""
        # Look for representations and warranties sections
        if any(keyword in content.lower() for keyword in ['representation', 'warranty', 'rep']):
            return [{
                "id": f"rep_warr_{document_id}",
                "name": "Representations and Warranties",
                "node_type": NodeType.REPRESENTATIONS_WARRANTIES.value,
                "document_id": document_id,
                "matter_id": matter_id,
                "properties": {
                    "categories": "Standard business, tax, and fundamental warranties"
                }
            }]
        return []
    
    def _extract_covenants(
        self,
        content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract Covenants nodes"""
        if 'covenant' in content.lower():
            return [{
                "id": f"covenants_{document_id}",
                "name": "Covenants",
                "node_type": NodeType.COVENANTS.value,
                "document_id": document_id,
                "matter_id": matter_id,
                "properties": {}
            }]
        return []
    
    def _extract_indemnity_limitations(
        self,
        content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract IndemnityLimitations nodes"""
        if any(keyword in content.lower() for keyword in ['indemnity', 'indemnification', 'indemnify']):
            return [{
                "id": f"indemnity_lim_{document_id}",
                "name": "Indemnity Limitations",
                "node_type": NodeType.INDEMNITY_LIMITATIONS.value,
                "document_id": document_id,
                "matter_id": matter_id,
                "properties": {}
            }]
        return []
    
    def _extract_disclosure_schedules(
        self,
        content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract DisclosureSchedules nodes"""
        if 'disclosure schedule' in content.lower() or 'disclosure' in content.lower():
            return [{
                "id": f"disclosure_sched_{document_id}",
                "name": "Disclosure Schedules",
                "node_type": NodeType.DISCLOSURE_SCHEDULES.value,
                "document_id": document_id,
                "matter_id": matter_id,
                "properties": {}
            }]
        return []
    
    def _extract_escrow_arrangement(
        self,
        content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract EscrowArrangement nodes"""
        if 'escrow' in content.lower():
            return [{
                "id": f"escrow_{document_id}",
                "name": "Escrow Arrangement",
                "node_type": NodeType.ESCROW_ARRANGEMENT.value,
                "document_id": document_id,
                "matter_id": matter_id,
                "properties": {}
            }]
        return []
    
    def _extract_survival_period(
        self,
        content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract SurvivalPeriod nodes with actual duration values using LLM + regex"""
        import re
        from datetime import datetime
        
        survival_periods = []
        found_durations = set()
        
        # First, try LLM-based extraction for better accuracy
        try:
            llm_prompt = f"""Extract all warranty survival periods from this SPA document. Look for:
- Survival periods for warranties (e.g., "18 months", "2 years")
- Survival periods for representations
- Survival periods for indemnities
- Any time periods mentioned in relation to warranty survival

Document excerpt (focus on warranty/indemnity sections):
{content[:8000] if len(content) > 8000 else content}

Return a JSON array with objects containing:
- duration_value: number
- duration_unit: "months", "years", or "days"
- description: brief description of what this survival period applies to
- clause_reference: clause number if mentioned

Example: [{{"duration_value": 18, "duration_unit": "months", "description": "General warranties survive for 18 months", "clause_reference": "Clause 12"}}]
"""
            
            llm_response = self.llm_service.generate_text(
                prompt=llm_prompt,
                max_tokens=500,
                temperature=0.1
            )
            
            # Try to parse LLM response
            import json
            try:
                # Extract JSON from response
                json_match = re.search(r'\[.*\]', llm_response, re.DOTALL)
                if json_match:
                    llm_periods = json.loads(json_match.group(0))
                    for period in llm_periods:
                        duration_value = period.get("duration_value")
                        duration_unit = period.get("duration_unit", "months").lower()
                        description = period.get("description", "Warranty survival period")
                        
                        if duration_value:
                            # Normalize to months
                            if 'year' in duration_unit:
                                duration_months = int(duration_value) * 12
                            elif 'day' in duration_unit:
                                duration_months = int(duration_value) / 30.0
                            else:
                                duration_months = int(duration_value)
                            
                            duration_key = f"{duration_months}_months"
                            if duration_key not in found_durations:
                                found_durations.add(duration_key)
                                survival_periods.append({
                                    "id": f"survival_{document_id}_{len(survival_periods)}",
                                    "name": f"Survival Period ({duration_value} {duration_unit})",
                                    "node_type": NodeType.SURVIVAL_PERIOD.value,
                                    "document_id": document_id,
                                    "matter_id": matter_id,
                                    "properties": {
                                        "duration_value": int(duration_value),
                                        "duration_unit": duration_unit,
                                        "duration_months": int(duration_months),
                                        "type": "warranty_survival",
                                        "description": description,
                                        "clause_reference": period.get("clause_reference"),
                                        "created_at": datetime.now().isoformat(),
                                        "updated_at": datetime.now().isoformat()
                                    }
                                })
            except (json.JSONDecodeError, KeyError, ValueError) as e:
                logger.debug(f"Could not parse LLM response for survival periods: {e}")
        except Exception as e:
            logger.debug(f"LLM extraction failed for survival periods, falling back to regex: {e}")
        
        # Fallback to regex patterns if LLM didn't find anything
        if not survival_periods:
            patterns = [
                r'survival\s+period\s+(?:of\s+)?(\d+)\s+(months?|years?|days?)',
                r'(\d+)\s+(months?|years?|days?)\s+survival',
                r'warranties?\s+survive\s+(?:for\s+)?(\d+)\s+(months?|years?|days?)',
                r'(\d+)\s+(months?|years?|days?)\s+from\s+closing',
                r'survive\s+(?:for\s+)?(\d+)\s+(months?|years?|days?)',
                r'(\d+)\s+(months?|years?|days?)\s+after\s+closing',
            ]
            
            for pattern in patterns:
                matches = re.finditer(pattern, content, re.IGNORECASE)
                for match in matches:
                    duration_value = int(match.group(1))
                    duration_unit = match.group(2).lower()
                    
                    # Normalize to months
                    if 'year' in duration_unit:
                        duration_months = duration_value * 12
                    elif 'day' in duration_unit:
                        duration_months = duration_value / 30.0
                    else:
                        duration_months = duration_value
                    
                    # Avoid duplicates
                    duration_key = f"{duration_months}_months"
                    if duration_key not in found_durations:
                        found_durations.add(duration_key)
                        survival_periods.append({
                            "id": f"survival_{document_id}_{len(survival_periods)}",
                            "name": f"Survival Period ({duration_value} {duration_unit})",
                            "node_type": NodeType.SURVIVAL_PERIOD.value,
                            "document_id": document_id,
                            "matter_id": matter_id,
                            "properties": {
                                "duration_value": duration_value,
                                "duration_unit": duration_unit,
                                "duration_months": int(duration_months),
                                "type": "warranty_survival",
                                "description": f"Warranty survival period of {duration_value} {duration_unit}",
                                "created_at": datetime.now().isoformat(),
                                "updated_at": datetime.now().isoformat()
                            }
                        })
        
        # If still no survival periods found but survival is mentioned, create a default one
        if not survival_periods and ('survival' in content.lower() or 'survive' in content.lower()):
            survival_periods.append({
                "id": f"survival_{document_id}",
                "name": "Survival Period",
                "node_type": NodeType.SURVIVAL_PERIOD.value,
                "document_id": document_id,
                "matter_id": matter_id,
                "properties": {
                    "duration_months": 18,  # Default 18 months
                    "type": "warranty_survival",
                    "description": "Warranty survival period (default)",
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat()
                }
            })
        
        return survival_periods
    
    def _extract_deal_structure(
        self,
        content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract DealStructure nodes"""
        # Determine if share deal or asset deal
        deal_type = "share" if 'share' in content.lower() and 'purchase' in content.lower() else "asset"
        return [{
            "id": f"deal_structure_{document_id}",
            "name": f"Deal Structure ({deal_type})",
            "node_type": NodeType.DEAL_STRUCTURE.value,
            "document_id": document_id,
            "matter_id": matter_id,
            "properties": {
                "deal_type": deal_type
            }
        }]
    
    def _extract_equity_instrument(
        self,
        content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract EquityInstrument nodes"""
        if any(keyword in content.lower() for keyword in ['share', 'stock', 'equity', 'security']):
            return [{
                "id": f"equity_{document_id}",
                "name": "Equity Instrument",
                "node_type": NodeType.EQUITY_INSTRUMENT.value,
                "document_id": document_id,
                "matter_id": matter_id,
                "properties": {}
            }]
        return []
    
    def _extract_cap(
        self,
        content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract Cap nodes (indemnity cap)"""
        if 'cap' in content.lower() and ('indemnity' in content.lower() or 'liability' in content.lower()):
            return [{
                "id": f"cap_{document_id}",
                "name": "Indemnity Cap",
                "node_type": NodeType.CAP.value,
                "document_id": document_id,
                "matter_id": matter_id,
                "properties": {}
            }]
        return []
    
    def _extract_basket(
        self,
        content: str,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract Basket nodes (indemnity basket)"""
        if 'basket' in content.lower() and ('indemnity' in content.lower() or 'liability' in content.lower()):
            return [{
                "id": f"basket_{document_id}",
                "name": "Indemnity Basket",
                "node_type": NodeType.BASKET.value,
                "document_id": document_id,
                "matter_id": matter_id,
                "properties": {}
            }]
        return []

