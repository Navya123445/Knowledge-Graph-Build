"""
Universal Node Mapper

Maps extracted text and patterns to universal node types using semantic matching.
This service ensures document-agnostic node creation without hardcoding specific names.
"""

from typing import Dict, Any, List, Optional, Tuple
from config.ontology_schema import NodeType, EdgeType
import logging
import re

logger = logging.getLogger(__name__)


class UniversalNodeMapper:
    """
    Maps extracted entities to universal node types using semantic patterns.
    
    This mapper is document-agnostic and works with any legal document type
    (M&A, NDA, Employment, Commercial, etc.) by using semantic patterns
    rather than hardcoded names like "Seller" or "Buyer".
    """
    
    def __init__(self):
        """Initialize mapper with semantic pattern definitions"""
        
        # Semantic patterns for party classification
        self.party_patterns = {
            "buyer_keywords": ["buyer", "purchaser", "acquirer", "acquiring", "recipient"],
            "seller_keywords": ["seller", "vendor", "target", "transferor", "provider"],
            "disclosing_keywords": ["disclosing", "discloser", "provider"],
            "receiving_keywords": ["receiving", "recipient", "receiver"],
            "employer_keywords": ["employer", "company", "employer company"],
            "employee_keywords": ["employee", "worker", "staff"],
            "client_keywords": ["client", "customer"],
            "service_provider_keywords": ["service provider", "vendor", "supplier", "contractor"]
        }
        
        # Semantic patterns for obligation classification
        self.obligation_patterns = {
            "payment": ["pay", "payment", "compensate", "remunerate", "fee"],
            "delivery": ["deliver", "provide", "supply", "transfer", "convey"],
            "confidentiality": ["confidential", "non-disclosure", "secret", "proprietary"],
            "non-compete": ["non-compete", "non-competition", "not compete"],
            "notification": ["notify", "notice", "inform", "advise"],
            "cooperation": ["cooperate", "assist", "support", "collaborate"]
        }
        
        # Semantic patterns for economic term classification
        self.economic_patterns = {
            "price": ["price", "consideration", "purchase price", "payment"],
            "compensation": ["salary", "wage", "compensation", "remuneration"],
            "fee": ["fee", "charge", "cost"],
            "penalty": ["penalty", "liquidated damages", "fine"],
            "deposit": ["deposit", "down payment", "escrow"],
            "adjustment": ["adjustment", "true-up", "reconciliation"]
        }
        
        # Semantic patterns for timing classification
        self.timing_patterns = {
            "closing": ["closing", "completion", "consummation"],
            "effective": ["effective", "commencement", "start"],
            "expiration": ["expiration", "expiry", "termination", "end"],
            "survival": ["survival", "survive", "continuation"],
            "notice_period": ["notice", "notification period"]
        }
        
        # Semantic patterns for legal concept classification
        self.legal_concept_patterns = {
            "breach": ["breach", "violation", "default"],
            "indemnity": ["indemnify", "indemnification", "hold harmless"],
            "warranty": ["warrant", "warranty", "representation"],
            "covenant": ["covenant", "undertaking", "agreement"],
            "condition": ["condition precedent", "condition subsequent", "condition"]
        }
    
    def map_node_type(self, extracted_data: Dict[str, Any]) -> Tuple[NodeType, Dict[str, Any]]:
        """
        Map extracted data to universal node type and properties.
        
        Args:
            extracted_data: Dictionary with extracted information
        
        Returns:
            Tuple of (NodeType, enhanced_properties)
        """
        node_type_str = extracted_data.get("node_type", "")
        text = extracted_data.get("extract_name", "") or extracted_data.get("name", "")
        description = extracted_data.get("extract_description", "") or extracted_data.get("description", "")
        
        # Start with the provided node type
        try:
            node_type = NodeType(node_type_str)
        except ValueError:
            node_type = NodeType.CONCEPT  # Fallback to generic concept
        
        # Enhance properties based on semantic analysis
        enhanced_props = extracted_data.copy()
        
        # Map party subtypes
        if node_type == NodeType.PARTY:
            party_subtype = self._classify_party(text)
            enhanced_props["party_subtype"] = party_subtype
            enhanced_props["name"] = self._normalize_party_name(text)
        
        # Map obligation subtypes
        elif node_type == NodeType.OBLIGATION:
            obligation_subtype = self._classify_obligation(description)
            enhanced_props["obligation_subtype"] = obligation_subtype
            enhanced_props["description"] = description
        
        # Map economic term subtypes
        elif node_type == NodeType.ECONOMIC_TERM:
            economic_subtype = self._classify_economic_term(text)
            enhanced_props["economic_subtype"] = economic_subtype
            enhanced_props["name"] = self._normalize_economic_term(text)
        
        # Map timing concept subtypes
        elif node_type == NodeType.TIMING_CONCEPT:
            timing_subtype = self._classify_timing_concept(text)
            enhanced_props["timing_subtype"] = timing_subtype
        
        # Map legal concept subtypes
        elif node_type == NodeType.LEGAL_CONCEPT:
            concept_subtype = self._classify_legal_concept(text + " " + description)
            enhanced_props["concept_subtype"] = concept_subtype
        
        # Normalize name field
        if "extract_name" in enhanced_props and "name" not in enhanced_props:
            enhanced_props["name"] = enhanced_props["extract_name"]
        
        return node_type, enhanced_props
    
    def _classify_party(self, text: str) -> str:
        """Classify party type based on semantic patterns"""
        text_lower = text.lower()
        
        for party_type, keywords in self.party_patterns.items():
            if any(keyword in text_lower for keyword in keywords):
                return party_type
        
        return "generic_party"
    
    def _normalize_party_name(self, text: str) -> str:
        """Normalize party name for consistency"""
        # Remove common suffixes/prefixes
        normalized = text.strip()
        normalized = re.sub(r'\s+\(.*?\)', '', normalized)  # Remove parenthetical
        normalized = re.sub(r',.*$', '', normalized)  # Remove trailing comma and text
        return normalized.strip()
    
    def _classify_obligation(self, description: str) -> str:
        """Classify obligation type based on semantic patterns"""
        desc_lower = description.lower()
        
        for obligation_type, keywords in self.obligation_patterns.items():
            if any(keyword in desc_lower for keyword in keywords):
                return obligation_type
        
        return "generic_obligation"
    
    def _classify_economic_term(self, text: str) -> str:
        """Classify economic term type based on semantic patterns"""
        text_lower = text.lower()
        
        for economic_type, keywords in self.economic_patterns.items():
            if any(keyword in text_lower for keyword in keywords):
                return economic_type
        
        return "generic_economic"
    
    def _normalize_economic_term(self, text: str) -> str:
        """Normalize economic term name"""
        # Capitalize first letter of each word
        normalized = ' '.join(word.capitalize() for word in text.split())
        return normalized.strip()
    
    def _classify_timing_concept(self, text: str) -> str:
        """Classify timing concept type based on semantic patterns"""
        text_lower = text.lower()
        
        for timing_type, keywords in self.timing_patterns.items():
            if any(keyword in text_lower for keyword in keywords):
                return timing_type
        
        return "generic_timing"
    
    def _classify_legal_concept(self, text: str) -> str:
        """Classify legal concept type based on semantic patterns"""
        text_lower = text.lower()
        
        for concept_type, keywords in self.legal_concept_patterns.items():
            if any(keyword in text_lower for keyword in keywords):
                return concept_type
        
        return "generic_legal_concept"
    
    def map_relationship_type(self, rel_data: Dict[str, Any]) -> Tuple[EdgeType, Dict[str, Any]]:
        """
        Map relationship data to universal edge type.
        
        Args:
            rel_data: Dictionary with relationship information
        
        Returns:
            Tuple of (EdgeType, enhanced_properties)
        """
        edge_type_str = rel_data.get("edge_type", rel_data.get("relationship_type", ""))
        
        try:
            edge_type = EdgeType(edge_type_str)
        except ValueError:
            edge_type = EdgeType.RELATES_TO  # Fallback to generic relationship
        
        enhanced_props = rel_data.copy()
        return edge_type, enhanced_props
    
    def infer_node_name(self, node_type: NodeType, properties: Dict[str, Any]) -> str:
        """
        Infer a meaningful name for a node based on its type and properties.
        
        Args:
            node_type: Node type
            properties: Node properties
        
        Returns:
            Inferred name
        """
        # Try common name fields first
        if "name" in properties:
            return properties["name"]
        if "extract_name" in properties:
            return properties["extract_name"]
        
        # Infer based on node type
        if node_type == NodeType.PARTY:
            party_subtype = properties.get("party_subtype", "Party")
            return party_subtype.replace("_", " ").title()
        
        elif node_type == NodeType.OBLIGATION:
            obligation_subtype = properties.get("obligation_subtype", "Obligation")
            party = properties.get("extract_party_obligor", "")
            if party:
                return f"{party}_{obligation_subtype}".title()
            return obligation_subtype.replace("_", " ").title() + "Obligation"
        
        elif node_type == NodeType.ECONOMIC_TERM:
            economic_subtype = properties.get("economic_subtype", "economic")
            return economic_subtype.replace("_", " ").title()
        
        elif node_type == NodeType.TIMING_CONCEPT:
            timing_subtype = properties.get("timing_subtype", "timing")
            return timing_subtype.replace("_", " ").title()
        
        elif node_type == NodeType.LEGAL_CONCEPT:
            concept_subtype = properties.get("concept_subtype", "concept")
            return concept_subtype.replace("_", " ").title()
        
        # Fallback
        return f"{node_type.value}_{hash(str(properties)) % 10000}"
    
    def is_duplicate(self, node1: Dict[str, Any], node2: Dict[str, Any]) -> bool:
        """
        Check if two nodes are duplicates based on semantic similarity.
        
        Args:
            node1: First node
            node2: Second node
        
        Returns:
            True if nodes are duplicates
        """
        # Same type required
        if node1.get("node_type") != node2.get("node_type"):
            return False
        
        # Get names
        name1 = node1.get("name", node1.get("extract_name", "")).lower().strip()
        name2 = node2.get("name", node2.get("extract_name", "")).lower().strip()
        
        if not name1 or not name2:
            return False
        
        # Exact match
        if name1 == name2:
            return True
        
        # Fuzzy match (simple Levenshtein-like check)
        if self._similarity_score(name1, name2) > 0.85:
            return True
        
        return False
    
    def _similarity_score(self, str1: str, str2: str) -> float:
        """
        Calculate similarity score between two strings.
        Simple implementation - can be enhanced with better algorithms.
        
        Args:
            str1: First string
            str2: Second string
        
        Returns:
            Similarity score (0.0 to 1.0)
        """
        # Normalize
        str1 = str1.lower().strip()
        str2 = str2.lower().strip()
        
        if str1 == str2:
            return 1.0
        
        # Check if one contains the other
        if str1 in str2 or str2 in str1:
            return 0.9
        
        # Word overlap
        words1 = set(str1.split())
        words2 = set(str2.split())
        
        if not words1 or not words2:
            return 0.0
        
        overlap = len(words1 & words2)
        total = len(words1 | words2)
        
        return overlap / total if total > 0 else 0.0

