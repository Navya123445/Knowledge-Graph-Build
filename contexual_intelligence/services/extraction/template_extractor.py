"""
Template-Based Entity Extraction Service

A generalized, extensible extraction service that uses patterns and templates
to dynamically extract nodes and edges from legal documents.

This service is designed to be:
1. Document-type agnostic (works with M&A, commercial, employment, etc.)
2. Extensible through configuration (add new patterns without code changes)
3. Pattern-based (regex, LLM prompts, rule-based)
4. Template-driven (reusable extraction templates)
"""

from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
import re
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class ExtractionMethod(str, Enum):
    """Methods for extracting entities"""
    REGEX = "regex"  # Regular expression pattern matching
    LLM = "llm"  # LLM-based extraction
    RULE_BASED = "rule_based"  # Rule-based logic
    HYBRID = "hybrid"  # Combination of methods
    LLM_REGEX_HYBRID = "llm_regex_hybrid"  # LLM + Regex hybrid approach
    LLM_BASED = "llm_based"  # LLM-based extraction (alias for LLM)


@dataclass
class ExtractionPattern:
    """Pattern definition for extracting entities"""
    pattern_id: str
    name: str
    node_type: str  # NodeType enum value
    method: ExtractionMethod
    pattern: Optional[str] = None  # Regex pattern or LLM prompt
    confidence_threshold: float = 0.7
    properties: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RelationshipPattern:
    """Pattern definition for extracting relationships"""
    pattern_id: str
    name: str
    edge_type: str  # EdgeType enum value
    source_node_type: str
    target_node_type: str
    method: ExtractionMethod
    pattern: Optional[str] = None
    confidence_threshold: float = 0.7
    properties: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


class TemplateExtractor:
    """
    Template-based entity extractor that dynamically extracts nodes and edges
    based on configurable patterns.
    """
    
    def __init__(self):
        """Initialize the template extractor with default patterns"""
        self.node_patterns: Dict[str, ExtractionPattern] = {}
        self.relationship_patterns: Dict[str, RelationshipPattern] = {}
        self._load_default_patterns()
    
    def _load_default_patterns(self):
        """Load default extraction patterns (generalized, not document-specific)"""
        
        # ========================================================================
        # DefinedTerm Patterns
        # ========================================================================
        self.add_node_pattern(ExtractionPattern(
            pattern_id="defined_term_explicit",
            name="Explicitly Defined Terms",
            node_type="DefinedTerm",
            method=ExtractionMethod.REGEX,
            pattern=r'"([^"]+)"\s+(?:means|means that|shall mean)\s+(.*?)(?=\.\s*[A-Z]|\.$|\n\n|$)',
            properties={
                "extract_name": 1,  # First capture group
                "extract_definition": 2,  # Second capture group
            }
        ))
        
        self.add_node_pattern(ExtractionPattern(
            pattern_id="defined_term_colon",
            name="Colon-Defined Terms",
            node_type="DefinedTerm",
            method=ExtractionMethod.REGEX,
            pattern=r'\b([A-Z][a-zA-Z\s]+):\s+(.*?)(?=\.\s*[A-Z]|\.$|\n\n|$)',
            properties={
                "extract_name": 1,
                "extract_definition": 2,
            }
        ))
        
        # ========================================================================
        # EconomicTerm Patterns
        # ========================================================================
        self.add_node_pattern(ExtractionPattern(
            pattern_id="economic_term_currency",
            name="Currency-Based Economic Terms",
            node_type="EconomicTerm",
            method=ExtractionMethod.REGEX,
            pattern=r'\b([A-Z][a-zA-Z\s]+)\s*[:=]\s*([A-Z]{3})\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
            properties={
                "extract_name": 1,
                "extract_currency": 2,
                "extract_value": 3,
            }
        ))
        
        # Enhanced: Enterprise Value pattern
        self.add_node_pattern(ExtractionPattern(
            pattern_id="economic_term_enterprise_value",
            name="Enterprise Value Economic Terms",
            node_type="EconomicTerm",
            method=ExtractionMethod.REGEX,
            pattern=r'Enterprise\s+Value\s+(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
            properties={
                "extract_name": "Purchase Price",
                "extract_currency": 1,
                "extract_value": 2,
            }
        ))
        
        # Enhanced: Purchase Price definition pattern
        self.add_node_pattern(ExtractionPattern(
            pattern_id="economic_term_purchase_price",
            name="Purchase Price Definition",
            node_type="EconomicTerm",
            method=ExtractionMethod.REGEX,
            pattern=r'Purchase\s+Price\s+(?:shall\s+be|is|equals?|of)\s+(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
            properties={
                "extract_name": "Purchase Price",
                "extract_currency": 1,
                "extract_value": 2,
            }
        ))
        
        self.add_node_pattern(ExtractionPattern(
            pattern_id="economic_term_schedule_ref",
            name="Schedule-Referenced Economic Terms",
            node_type="EconomicTerm",
            method=ExtractionMethod.REGEX,
            pattern=r'\b([A-Z][a-zA-Z\s]+)\s+(?:as\s+)?(?:set\s+forth\s+in|defined\s+in|referenced\s+in)\s+(Schedule\s+[\d\.]+[A-Z]?)',
            properties={
                "extract_name": 1,
                "extract_schedule_reference": 2,
            }
        ))
        
        # ========================================================================
        # Obligation Patterns
        # ========================================================================
        self.add_node_pattern(ExtractionPattern(
            pattern_id="obligation_shall",
            name="Shall-Based Obligations",
            node_type="Obligation",
            method=ExtractionMethod.REGEX,
            pattern=r'\b([A-Z][a-zA-Z\s]+)\s+shall\s+(.*?)(?=\.\s*[A-Z]|\.$|\n\n|$)',
            properties={
                "extract_party_obligor": 1,
                "extract_description": 2,
            }
        ))
        
        self.add_node_pattern(ExtractionPattern(
            pattern_id="obligation_must",
            name="Must-Based Obligations",
            node_type="Obligation",
            method=ExtractionMethod.REGEX,
            pattern=r'\b([A-Z][a-zA-Z\s]+)\s+must\s+(.*?)(?=\.\s*[A-Z]|\.$|\n\n|$)',
            properties={
                "extract_party_obligor": 1,
                "extract_description": 2,
            }
        ))
        
        # ========================================================================
        # Qualifier Patterns
        # ========================================================================
        self.add_node_pattern(ExtractionPattern(
            pattern_id="qualifier_knowledge",
            name="Knowledge Qualifiers",
            node_type="Qualifier",
            method=ExtractionMethod.REGEX,
            pattern=r'\b(?:to\s+the\s+)?([A-Z][a-zA-Z\s]+)\'?s?\s+(?:actual\s+)?knowledge',
            properties={
                "extract_name": 1,
                "qualifier_type": "knowledge",
            }
        ))
        
        self.add_node_pattern(ExtractionPattern(
            pattern_id="qualifier_disclosed",
            name="Disclosed Information Qualifiers",
            node_type="Qualifier",
            method=ExtractionMethod.REGEX,
            pattern=r'\b(?:except\s+as\s+)?(?:fairly\s+)?(?:disclosed\s+in|set\s+forth\s+in)\s+(.*?)(?=\.|,|$)',
            properties={
                "extract_name": "DisclosedInformation",
                "qualifier_type": "disclosure",
            }
        ))
        
        # ========================================================================
        # TimingConcept Patterns
        # ========================================================================
        self.add_node_pattern(ExtractionPattern(
            pattern_id="timing_date",
            name="Date-Based Timing Concepts",
            node_type="TimingConcept",
            method=ExtractionMethod.REGEX,
            pattern=r'\b([A-Z][a-zA-Z\s]+)\s+(?:on|at|by)\s+(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}\s+\w+\s+\d{4})',
            properties={
                "extract_name": 1,
                "extract_date": 2,
            }
        ))
        
        self.add_node_pattern(ExtractionPattern(
            pattern_id="timing_survival",
            name="Survival Period Timing",
            node_type="TimingConcept",
            method=ExtractionMethod.REGEX,
            pattern=r'\b(survival\s+period|survive)\s+(?:of\s+)?(\d+)\s+(months?|years?|days?)',
            properties={
                "extract_name": "SurvivalPeriod",
                "extract_duration": 2,
                "extract_unit": 3,
            }
        ))
        
        # ========================================================================
        # EventConcept Patterns
        # ========================================================================
        self.add_node_pattern(ExtractionPattern(
            pattern_id="event_closing",
            name="Closing Events",
            node_type="EventConcept",
            method=ExtractionMethod.REGEX,
            pattern=r'\b(closing|closing\s+date|closing\s+event)',
            properties={
                "extract_name": "ClosingEvent",
                "event_type": "closing",
            }
        ))
        
        # ========================================================================
        # LegalEntity Patterns
        # ========================================================================
        self.add_node_pattern(ExtractionPattern(
            pattern_id="legal_entity_company",
            name="Company/Corporation Entities",
            node_type="LegalEntity",
            method=ExtractionMethod.REGEX,
            pattern=r'\b([A-Z][a-zA-Z\s]+)\s+(?:Inc\.|LLC|Ltd\.|Corporation|Corp\.|Company)',
            properties={
                "extract_name": 1,
                "entity_type": "corporation",
            }
        ))
        
        # ========================================================================
        # Relationship Patterns
        # ========================================================================
        self.add_relationship_pattern(RelationshipPattern(
            pattern_id="obligated_to",
            name="Party Obligated To Obligation",
            edge_type="OBLIGATED_TO",
            source_node_type="Party",
            target_node_type="Obligation",
            method=ExtractionMethod.REGEX,
            pattern=r'\b([A-Z][a-zA-Z\s]+)\s+shall\s+(.*?)(?=\.|$)',
        ))
        
        self.add_relationship_pattern(RelationshipPattern(
            pattern_id="qualified_by",
            name="Warranty Qualified By Qualifier",
            edge_type="QUALIFIED_BY",
            source_node_type="Warranty",
            target_node_type="Qualifier",
            method=ExtractionMethod.REGEX,
            pattern=r'\b(warranty|representation).*?(?:to\s+the\s+)?([A-Z][a-zA-Z\s]+)\'?s?\s+knowledge',
        ))
        
        self.add_relationship_pattern(RelationshipPattern(
            pattern_id="included_in",
            name="Economic Term Included In Another",
            edge_type="INCLUDED_IN",
            source_node_type="EconomicTerm",
            target_node_type="EconomicTerm",
            method=ExtractionMethod.LLM,  # Use LLM for complex relationships
        ))
        
        self.add_relationship_pattern(RelationshipPattern(
            pattern_id="survives_until",
            name="Obligation Survives Until Timing",
            edge_type="SURVIVES_UNTIL",
            source_node_type="Obligation",
            target_node_type="TimingConcept",
            method=ExtractionMethod.REGEX,
            pattern=r'\b(survive|survival).*?(\d+)\s+(months?|years?)',
        ))
    
    def add_node_pattern(self, pattern: ExtractionPattern):
        """Add a node extraction pattern"""
        self.node_patterns[pattern.pattern_id] = pattern
        logger.debug(f"Added node pattern: {pattern.pattern_id}")
    
    def add_relationship_pattern(self, pattern: RelationshipPattern):
        """Add a relationship extraction pattern"""
        self.relationship_patterns[pattern.pattern_id] = pattern
        logger.debug(f"Added relationship pattern: {pattern.pattern_id}")
    
    def extract_nodes(
        self,
        text: str,
        clause_id: Optional[str] = None,
        page_number: Optional[int] = None,
        node_types: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract nodes from text using configured patterns.
        
        Args:
            text: Text to extract from
            clause_id: Optional clause ID for context
            page_number: Optional page number for tracking
            node_types: Optional list of node types to extract (None = all)
        
        Returns:
            List of extracted node dictionaries
        """
        extracted_nodes = []
        
        # Filter patterns by node types if specified
        patterns_to_use = self.node_patterns.values()
        if node_types:
            patterns_to_use = [p for p in patterns_to_use if p.node_type in node_types]
        
        for pattern in patterns_to_use:
            try:
                if pattern.method == ExtractionMethod.REGEX:
                    nodes = self._extract_with_regex(pattern, text, clause_id, page_number)
                    extracted_nodes.extend(nodes)
                elif pattern.method == ExtractionMethod.LLM:
                    nodes = self._extract_with_llm(pattern, text, clause_id, page_number)
                    extracted_nodes.extend(nodes)
                elif pattern.method == ExtractionMethod.RULE_BASED:
                    nodes = self._extract_with_rules(pattern, text, clause_id, page_number)
                    extracted_nodes.extend(nodes)
                elif pattern.method == ExtractionMethod.HYBRID:
                    nodes = self._extract_hybrid(pattern, text, clause_id, page_number)
                    extracted_nodes.extend(nodes)
                elif pattern.method == ExtractionMethod.LLM_REGEX_HYBRID:
                    # LLM + Regex hybrid: try regex first, fallback to LLM if needed
                    nodes = self._extract_hybrid(pattern, text, clause_id, page_number)
                    extracted_nodes.extend(nodes)
                elif pattern.method == ExtractionMethod.LLM_BASED:
                    # Alias for LLM method
                    nodes = self._extract_with_llm(pattern, text, clause_id, page_number)
                    extracted_nodes.extend(nodes)
            except Exception as e:
                logger.warning(f"Error extracting with pattern {pattern.pattern_id}: {e}")
                continue
        
        # Deduplicate nodes (same type and key property)
        return self._deduplicate_nodes(extracted_nodes)
    
    def _is_valid_node_name(self, name: str) -> bool:
        """
        Validate that an extracted node name is not garbled OCR text.
        
        Args:
            name: Node name to validate
        
        Returns:
            True if valid, False if garbled
        """
        if not name or len(name.strip()) < 2:
            return False
        
        name = name.strip()
        
        # Reject if too long (likely a sentence, not a term)
        if len(name) > 100:
            return False
        
        # Reject if contains too many consecutive consonants (OCR garbling)
        # Pattern: 4+ consecutive consonants (excluding common legal terms)
        if re.search(r'[bcdfghjklmnpqrstvwxyzBCDFGHJKLMNPQRSTVWXYZ]{4,}', name):
            # Allow exceptions for known valid terms
            valid_exceptions = ['Business', 'Purchase', 'Seller', 'Buyer', 'Closing', 'Working']
            if not any(term.lower() in name.lower() for term in valid_exceptions):
                return False
        
        # Reject if contains too many numbers (likely not a term name)
        if len(re.findall(r'\d', name)) > len(name) * 0.3:
            return False
        
        # Reject if mostly special characters
        special_char_count = len(re.findall(r'[^a-zA-Z0-9\s\-]', name))
        if special_char_count > len(name) * 0.3:
            return False
        
        # Reject if contains common OCR garbage patterns
        garbage_patterns = [
            r'^[a-z]{1,2}\s+[a-z]{1,2}\s+[a-z]{1,2}$',  # Too many single/double letter words
            r'[aeiou]{4,}',  # Too many consecutive vowels (unlikely in English)
            r'[^aeiouAEIOU]{6,}',  # Too many consecutive consonants
            r'^\s*[^\w\s]+\s*$',  # Only special characters
        ]
        
        for pattern in garbage_patterns:
            if re.match(pattern, name):
                return False
        
        # Reject single-word common words that aren't proper terms
        single_word_rejects = [
            'the', 'and', 'or', 'but', 'for', 'with', 'from', 'to', 'of', 'in', 'on', 'at',
            'is', 'are', 'was', 'were', 'be', 'been', 'being', 'have', 'has', 'had',
            'shall', 'will', 'must', 'may', 'can', 'should', 'would', 'could',
            'this', 'that', 'these', 'those', 'a', 'an',
        ]
        
        if len(name.split()) == 1 and name.lower() in single_word_rejects:
            return False
        
        # Check if name has reasonable word structure
        words = name.split()
        if len(words) > 0:
            # At least one word should be 3+ characters
            if not any(len(word) >= 3 for word in words):
                return False
        
        return True
    
    def _extract_with_regex(
        self,
        pattern: ExtractionPattern,
        text: str,
        clause_id: Optional[str],
        page_number: Optional[int]
    ) -> List[Dict[str, Any]]:
        """Extract nodes using regex pattern with validation"""
        if not pattern.pattern:
            return []
        
        nodes = []
        matches = re.finditer(pattern.pattern, text, re.IGNORECASE | re.DOTALL)
        
        for match in matches:
            node_data = {
                "node_type": pattern.node_type,
                "pattern_id": pattern.pattern_id,
                "confidence": pattern.confidence_threshold,
                "clause_id": clause_id,
                "page_number": page_number,
                "evidence_text": match.group(0)[:200],  # First 200 chars
            }
            
            # Extract properties based on pattern configuration
            for prop_key, prop_value in pattern.properties.items():
                if isinstance(prop_value, int):
                    # Capture group index
                    if prop_value <= len(match.groups()):
                        group_value = match.group(prop_value)
                        # Fix: Handle None values from optional capture groups
                        if group_value is None:
                            logger.debug(f"Capture group {prop_value} returned None for pattern {pattern.pattern_id}")
                            continue
                        extracted_value = group_value.strip() if group_value else None
                        if extracted_value is None:
                            continue
                        # Enhanced: Normalize monetary values
                        if prop_key == "extract_value" and pattern.node_type == "EconomicTerm":
                            extracted_value = self._normalize_monetary_value(extracted_value, node_data.get("extract_currency"))
                        node_data[prop_key] = extracted_value
                elif isinstance(prop_value, str):
                    # Direct value
                    node_data[prop_key] = prop_value
                else:
                    node_data[prop_key] = prop_value
            
            # Get the key property (name) for validation
            key_prop = node_data.get("name") or node_data.get("extract_name") or node_data.get("description")
            
            # FIXED: Generate name if missing (especially for obligation_shall pattern)
            if not key_prop:
                # Try to generate a meaningful name from available properties
                if pattern.pattern_id == "obligation_shall" or pattern.pattern_id == "obligation_must":
                    # For obligations, use party + description or pattern-based name
                    party = node_data.get("extract_party_obligor", "").strip()
                    desc = node_data.get("extract_description", "").strip()
                    if party and desc:
                        # Create name from first few words of description
                        desc_words = desc.split()[:3]  # First 3 words
                        key_prop = f"{party} {pattern.pattern_id.replace('obligation_', '').title()} {''.join(desc_words)}"
                    elif desc:
                        key_prop = f"Obligation: {desc[:50]}"  # First 50 chars of description
                    else:
                        key_prop = f"{pattern.node_type}_{pattern.pattern_id}"
                else:
                    # For other patterns, use pattern-based name
                    key_prop = f"{pattern.node_type}_{pattern.pattern_id}"
                
                # Set the generated name
                node_data["name"] = key_prop
                node_data["extract_name"] = key_prop
            
            # Validate node name - reject garbled text
            if key_prop:
                if not self._is_valid_node_name(key_prop):
                    logger.debug(f"Rejected garbled node name: '{key_prop}' (pattern: {pattern.pattern_id})")
                    continue
                
                node_data["id"] = f"{pattern.node_type}_{hash(key_prop) % 1000000}"
                nodes.append(node_data)
            else:
                # This should not happen now, but keep as fallback
                logger.warning(f"Extracted node without name property (pattern: {pattern.pattern_id})")
        
        return nodes
    
    def _extract_with_llm(
        self,
        pattern: ExtractionPattern,
        text: str,
        clause_id: Optional[str],
        page_number: Optional[int]
    ) -> List[Dict[str, Any]]:
        """Extract nodes using LLM (placeholder for LLM integration)"""
        # TODO: Integrate with LLM service
        logger.warning(f"LLM extraction not yet implemented for pattern {pattern.pattern_id}")
        return []
    
    def _extract_with_rules(
        self,
        pattern: ExtractionPattern,
        text: str,
        clause_id: Optional[str],
        page_number: Optional[int]
    ) -> List[Dict[str, Any]]:
        """Extract nodes using rule-based logic"""
        # TODO: Implement rule-based extraction
        logger.warning(f"Rule-based extraction not yet implemented for pattern {pattern.pattern_id}")
        return []
    
    def _extract_hybrid(
        self,
        pattern: ExtractionPattern,
        text: str,
        clause_id: Optional[str],
        page_number: Optional[int]
    ) -> List[Dict[str, Any]]:
        """Extract nodes using hybrid approach (regex + LLM)"""
        # First try regex
        regex_nodes = self._extract_with_regex(pattern, text, clause_id, page_number)
        # Then enhance with LLM if needed
        # TODO: Implement hybrid extraction
        return regex_nodes
    
    def extract_relationships(
        self,
        text: str,
        source_nodes: List[Dict[str, Any]],
        target_nodes: List[Dict[str, Any]],
        clause_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract relationships between nodes using configured patterns.
        
        Args:
            text: Text to extract from
            source_nodes: List of source nodes
            target_nodes: List of target nodes
            clause_id: Optional clause ID for context
        
        Returns:
            List of extracted relationship dictionaries
        """
        relationships = []
        
        for pattern in self.relationship_patterns.values():
            try:
                if pattern.method == ExtractionMethod.REGEX:
                    rels = self._extract_relationships_with_regex(
                        pattern, text, source_nodes, target_nodes, clause_id
                    )
                    relationships.extend(rels)
                elif pattern.method == ExtractionMethod.LLM:
                    rels = self._extract_relationships_with_llm(
                        pattern, text, source_nodes, target_nodes, clause_id
                    )
                    relationships.extend(rels)
            except Exception as e:
                logger.warning(f"Error extracting relationships with pattern {pattern.pattern_id}: {e}")
                continue
        
        return relationships
    
    def _extract_relationships_with_regex(
        self,
        pattern: RelationshipPattern,
        text: str,
        source_nodes: List[Dict[str, Any]],
        target_nodes: List[Dict[str, Any]],
        clause_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract relationships using regex"""
        relationships = []
        
        # Match pattern in text
        if pattern.pattern:
            matches = re.finditer(pattern.pattern, text, re.IGNORECASE | re.DOTALL)
            for match in matches:
                # Try to match source and target nodes
                for source in source_nodes:
                    if source.get("node_type") == pattern.source_node_type:
                        for target in target_nodes:
                            if target.get("node_type") == pattern.target_node_type:
                                rel = {
                                    "edge_type": pattern.edge_type,
                                    "source_id": source.get("id"),
                                    "target_id": target.get("id"),
                                    "source_node_type": pattern.source_node_type,
                                    "target_node_type": pattern.target_node_type,
                                    "clause_id": clause_id,
                                    "confidence": pattern.confidence_threshold,
                                    "evidence_text": match.group(0)[:200],
                                }
                                relationships.append(rel)
        
        return relationships
    
    def _extract_relationships_with_llm(
        self,
        pattern: RelationshipPattern,
        text: str,
        source_nodes: List[Dict[str, Any]],
        target_nodes: List[Dict[str, Any]],
        clause_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract relationships using LLM (placeholder)"""
        # TODO: Integrate with LLM service
        logger.warning(f"LLM relationship extraction not yet implemented for pattern {pattern.pattern_id}")
        return []
    
    def _deduplicate_nodes(self, nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Deduplicate nodes based on node type and key property"""
        seen = set()
        unique_nodes = []
        
        for node in nodes:
            # Create a key based on node type and name/description
            key_prop = node.get("name") or node.get("extract_name") or node.get("description") or node.get("id")
            if key_prop:
                key = (node.get("node_type"), str(key_prop).lower().strip())
                if key not in seen:
                    seen.add(key)
                    unique_nodes.append(node)
        
        return unique_nodes
    
    def load_patterns_from_config(self, config: Dict[str, Any]):
        """
        Load patterns from configuration dictionary.
        Allows dynamic pattern loading without code changes.
        
        Args:
            config: Configuration dictionary with patterns
        """
        loaded_node_patterns = 0
        loaded_relationship_patterns = 0
        
        # Load node patterns
        if "node_patterns" in config:
            for pattern_data in config["node_patterns"]:
                try:
                    # Validate required fields
                    if not pattern_data.get("pattern_id"):
                        logger.warning(f"Skipping node pattern - missing pattern_id: {pattern_data}")
                        continue
                    if not pattern_data.get("name"):
                        logger.warning(f"Skipping node pattern {pattern_data.get('pattern_id')} - missing name")
                        continue
                    if not pattern_data.get("node_type"):
                        logger.warning(f"Skipping node pattern {pattern_data.get('pattern_id')} - missing node_type")
                        continue
                    
                    # Ensure method is valid
                    method_str = pattern_data.get("method", "regex")
                    try:
                        method = ExtractionMethod(method_str) if isinstance(method_str, str) else method_str
                    except (ValueError, TypeError):
                        method = ExtractionMethod.REGEX
                        logger.warning(f"Invalid method '{method_str}' for pattern {pattern_data.get('pattern_id')}, using REGEX")
                    
                    pattern = ExtractionPattern(
                        pattern_id=pattern_data.get("pattern_id"),
                        name=pattern_data.get("name"),
                        node_type=pattern_data.get("node_type"),
                        method=method,
                        pattern=pattern_data.get("pattern"),
                        confidence_threshold=pattern_data.get("confidence_threshold", 0.7),
                        properties=pattern_data.get("properties", {}),
                        metadata=pattern_data.get("metadata", {})
                    )
                    self.add_node_pattern(pattern)
                    loaded_node_patterns += 1
                except Exception as e:
                    logger.warning(f"Failed to load node pattern {pattern_data.get('pattern_id', 'unknown')}: {e}")
        
        # Load relationship patterns
        if "relationship_patterns" in config:
            for pattern_data in config["relationship_patterns"]:
                try:
                    # Validate required fields
                    if not pattern_data.get("pattern_id"):
                        logger.warning(f"Skipping relationship pattern - missing pattern_id: {pattern_data}")
                        continue
                    if not pattern_data.get("name"):
                        logger.warning(f"Skipping relationship pattern {pattern_data.get('pattern_id')} - missing name")
                        continue
                    if not pattern_data.get("edge_type"):
                        logger.warning(f"Skipping relationship pattern {pattern_data.get('pattern_id')} - missing edge_type")
                        continue
                    
                    # Ensure method is valid
                    method_str = pattern_data.get("method", "regex")
                    try:
                        method = ExtractionMethod(method_str) if isinstance(method_str, str) else method_str
                    except (ValueError, TypeError):
                        method = ExtractionMethod.REGEX
                        logger.warning(f"Invalid method '{method_str}' for pattern {pattern_data.get('pattern_id')}, using REGEX")
                    
                    pattern = RelationshipPattern(
                        pattern_id=pattern_data.get("pattern_id"),
                        name=pattern_data.get("name"),
                        edge_type=pattern_data.get("edge_type"),
                        source_node_type=pattern_data.get("source_node_type", ""),
                        target_node_type=pattern_data.get("target_node_type", ""),
                        method=method,
                        pattern=pattern_data.get("pattern"),
                        confidence_threshold=pattern_data.get("confidence_threshold", 0.7),
                        metadata=pattern_data.get("metadata", {})
                    )
                    self.add_relationship_pattern(pattern)
                    loaded_relationship_patterns += 1
                except Exception as e:
                    logger.warning(f"Failed to load relationship pattern {pattern_data.get('pattern_id', 'unknown')}: {e}")
        
        logger.info(f"Loaded {loaded_node_patterns} node patterns and "
                   f"{loaded_relationship_patterns} relationship patterns from config")
    
    def _normalize_monetary_value(self, value_str: str, currency: Optional[str] = None) -> float:
        """
        Normalize monetary value string to float.
        
        Handles formats like:
        - "107,500,000.00" -> 107500000.0
        - "107.5 million" -> 107500000.0
        - "107500000" -> 107500000.0
        """
        if not value_str:
            return None
        
        try:
            # Remove commas and try direct conversion
            cleaned = value_str.replace(',', '').strip()
            
            # Check for million suffix
            if 'million' in cleaned.lower() or re.search(r'\bM\b', cleaned, re.IGNORECASE):
                # Extract number before million
                number_match = re.search(r'(\d{1,3}(?:,\d{3})*(?:\.\d+)?)', cleaned)
                if number_match:
                    number_str = number_match.group(1).replace(',', '')
                    return float(number_str) * 1000000
            
            # Direct numeric conversion
            return float(cleaned)
        except (ValueError, TypeError):
            return None

