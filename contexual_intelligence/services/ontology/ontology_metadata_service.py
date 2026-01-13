"""
Ontology Metadata Service

Provides utilities for:
- Dictionary Table generation
- Node ID mapping (NODE_XXXX format)
- Ontology layer classification
- Referential usage counting
- Connected clauses aggregation
- Evidence text formatting
"""

import re
from typing import Dict, List, Optional, Any, Tuple
from collections import defaultdict
from dataclasses import dataclass, field
import logging

from config.ontology_schema import NodeType, EdgeType, ONTOLOGY_SCHEMA

logger = logging.getLogger(__name__)


@dataclass
class OntologyLayerMapping:
    """Mapping of node types to ontology layers"""
    # Core Definition layer
    CORE_DEFINITION = [
        NodeType.DEFINED_TERM,
        NodeType.TERM,
        NodeType.LEGAL_CONCEPT,
    ]
    
    # Qualifier layer
    QUALIFIER = [
        NodeType.QUALIFIER,
    ]
    
    # Economics layer
    ECONOMICS = [
        NodeType.ECONOMIC_TERM,
        NodeType.FINANCIAL_TERM,
    ]
    
    # Structural layer
    STRUCTURAL = [
        NodeType.PARTY,
        NodeType.LEGAL_ENTITY,
        NodeType.OBLIGATION,
        NodeType.OBLIGATION_SET,
        NodeType.COVENANT,
    ]
    
    # Contextual layer
    CONTEXTUAL = [
        NodeType.CONTEXTUAL_CONCEPT,
        NodeType.JURISDICTION,
    ]
    
    # Temporal layer
    TEMPORAL = [
        NodeType.TIMING_CONCEPT,
    ]
    
    # Event Concept layer
    EVENT_CONCEPT = [
        NodeType.EVENT_CONCEPT,
        NodeType.CONDITION,
        NodeType.CONDITION_PRECEDENT,
    ]
    
    # Contractual layer
    CONTRACTUAL = [
        NodeType.CONTRACTUAL_OBJECT,
        NodeType.DELIVERABLE_OBJECT,
        NodeType.ASSET,
        NodeType.SHARE,
    ]
    
    # Legal Concept layer
    LEGAL_CONCEPT = [
        NodeType.LEGAL_CONCEPT,
        NodeType.INDEMNITY,
        NodeType.WARRANTY,
    ]
    
    # Meta layer
    META = [
        NodeType.META_CONCEPT,
    ]


def classify_ontology_layer(node_type: NodeType) -> str:
    """
    Classify a node type into its ontology layer.
    
    Args:
        node_type: NodeType enum value
        
    Returns:
        Ontology layer string (e.g., "Core Definition", "Qualifier", "Economics")
    """
    mapping = OntologyLayerMapping()
    
    if node_type in mapping.CORE_DEFINITION:
        return "Core Definition"
    elif node_type in mapping.QUALIFIER:
        return "Qualifier"
    elif node_type in mapping.ECONOMICS:
        return "Economics"
    elif node_type in mapping.STRUCTURAL:
        return "Structural"
    elif node_type in mapping.CONTEXTUAL:
        return "Contextual"
    elif node_type in mapping.TEMPORAL:
        return "Temporal"
    elif node_type in mapping.EVENT_CONCEPT:
        return "Event Concept"
    elif node_type in mapping.CONTRACTUAL:
        return "Contractual"
    elif node_type in mapping.LEGAL_CONCEPT:
        return "Legal Concept"
    elif node_type in mapping.META:
        return "Meta"
    else:
        return "Other"


def format_evidence_text(text: str) -> Tuple[str, str]:
    """
    Format evidence text into first 10 words and last 5 words.
    
    Args:
        text: Full evidence text
        
    Returns:
        Tuple of (first_10_words, last_5_words)
    """
    if not text or not text.strip():
        return ("", "")
    
    words = text.split()
    
    if len(words) <= 10:
        # If 10 words or less, use all words for first, last 5 for last
        first_10 = " ".join(words)
        last_5 = " ".join(words[-5:]) if len(words) >= 5 else first_10
    else:
        first_10 = " ".join(words[:10])
        last_5 = " ".join(words[-5:])
    
    return (first_10, last_5)


def calculate_referential_usage_count(usage_count: int) -> str:
    """
    Calculate referential usage count classification.
    
    Args:
        usage_count: Number of times node is referenced
        
    Returns:
        Classification string (e.g., "Very High (50+)", "High (30+)")
    """
    if usage_count >= 50:
        return f"Very High ({usage_count}+)"
    elif usage_count >= 30:
        return f"High ({usage_count}+)"
    elif usage_count >= 15:
        return f"Medium ({usage_count}+)"
    elif usage_count >= 5:
        return f"Low ({usage_count}+)"
    else:
        return f"Minimal ({usage_count})"


def determine_critical_importance(
    node_type: NodeType,
    usage_count: int,
    is_ontology_node: bool = False
) -> str:
    """
    Determine critical importance level for a node.
    
    Args:
        node_type: NodeType enum value
        usage_count: Number of references
        is_ontology_node: Whether this is an ontology-level node
        
    Returns:
        Importance level: "CRITICAL", "HIGH", "MEDIUM", "LOW"
    """
    # Critical node types
    critical_types = [
        NodeType.DEFINED_TERM,
        NodeType.PARTY,
        NodeType.ECONOMIC_TERM,
        NodeType.OBLIGATION,
        NodeType.LEGAL_ENTITY,
        NodeType.TIMING_CONCEPT,
        NodeType.EVENT_CONCEPT,
    ]
    
    # High importance types
    high_types = [
        NodeType.LEGAL_CONCEPT,
        NodeType.QUALIFIER,
        NodeType.CONTRACTUAL_OBJECT,
        NodeType.CONTEXTUAL_CONCEPT,
        NodeType.OBLIGATION_SET,
    ]
    
    if node_type in critical_types or (is_ontology_node and usage_count >= 20):
        return "CRITICAL"
    elif node_type in high_types or usage_count >= 15:
        return "HIGH"
    elif usage_count >= 5:
        return "MEDIUM"
    else:
        return "LOW"


def is_ontology_node(node_type: NodeType, usage_count: int) -> bool:
    """
    Determine if a node is an ontology-level node.
    
    Args:
        node_type: NodeType enum value
        usage_count: Number of references
        
    Returns:
        True if ontology-level, False if document-level
    """
    # Ontology-level node types
    ontology_types = [
        NodeType.OBLIGATION,
        NodeType.OBLIGATION_SET,
        NodeType.LEGAL_CONCEPT,
        NodeType.ECONOMIC_TERM,
        NodeType.TIMING_CONCEPT,
        NodeType.EVENT_CONCEPT,
        NodeType.QUALIFIER,
        NodeType.CONTEXTUAL_CONCEPT,
    ]
    
    # If it's an ontology type and has significant usage, it's ontology-level
    if node_type in ontology_types:
        return True
    
    # If it's a defined term with high usage, it's ontology-level
    if node_type == NodeType.DEFINED_TERM and usage_count >= 10:
        return True
    
    return False


def aggregate_connected_clauses(clause_ids: List[str]) -> str:
    """
    Aggregate connected clause IDs into pipe-separated string.
    
    Args:
        clause_ids: List of clause IDs
        
    Returns:
        Pipe-separated clause references (e.g., "Clause 1.1 | Clause 2.3")
    """
    if not clause_ids:
        return ""
    
    # Remove duplicates and sort
    unique_clauses = sorted(set(clause_ids))
    
    # Format as "Clause X | Clause Y"
    formatted = " | ".join([f"Clause {cid}" if not cid.startswith("Clause") else cid 
                           for cid in unique_clauses])
    
    return formatted


class NodeIDMapper:
    """
    Maps original node IDs to sequential NODE_XXXX format.
    """
    
    def __init__(self):
        self._mapping: Dict[str, str] = {}
        self._counter = 1
        self._reverse_mapping: Dict[str, str] = {}
    
    def get_node_id(self, original_id: str) -> str:
        """
        Get or create NODE_XXXX ID for an original node ID.
        
        Args:
            original_id: Original node ID
            
        Returns:
            NODE_XXXX formatted ID
        """
        if original_id in self._mapping:
            return self._mapping[original_id]
        
        # Generate new sequential ID
        new_id = f"NODE_{self._counter:04d}"
        self._mapping[original_id] = new_id
        self._reverse_mapping[new_id] = original_id
        self._counter += 1
        
        return new_id
    
    def get_original_id(self, node_id: str) -> Optional[str]:
        """Get original ID from NODE_XXXX ID."""
        return self._reverse_mapping.get(node_id)
    
    def get_all_mappings(self) -> Dict[str, str]:
        """Get all ID mappings."""
        return self._mapping.copy()


class DictionaryTableGenerator:
    """
    Generates Dictionary Table (Node Type Schema) from ontology schema.
    """
    
    def __init__(self):
        self._schema = ONTOLOGY_SCHEMA
    
    def generate_dictionary_table(
        self,
        document_type_key: Optional[str] = None,
        document_title: Optional[str] = None
    ) -> List[Dict[str, str]]:
        """
        Generate Dictionary Table rows from ontology schema.
        
        Args:
            document_type_key: Optional document type key for document-specific patterns
            document_title: Optional document title
            
        Returns:
            List of dictionary table rows
        """
        from config.document_type_repository import get_edge_mappings
        
        rows = []
        
        # Get document-specific edge mappings if available
        edge_mappings = get_edge_mappings(
            document_type_key=document_type_key,
            document_title=document_title
        )
        
        # Get all node types from schema
        node_types = set()
        for node_type in NodeType:
            node_types.add(node_type)
        
        for node_type in sorted(node_types, key=lambda x: x.value):
            # Get allowed properties from schema
            allowed_props = self._get_allowed_properties(node_type)
            disallowed_props = self._get_disallowed_properties(node_type)
            
            # Get allowed edges
            allowed_edges_out, allowed_edges_in = self._get_allowed_edges(
                node_type, edge_mappings
            )
            
            # Get examples (would need to query graph, but for now use defaults)
            examples = self._get_examples(node_type)
            
            # Get antipatterns
            antipatterns = self._get_antipatterns(node_type)
            
            row = {
                "Node_Type": node_type.value,
                "Allowed_Properties": allowed_props,
                "Disallowed_Properties": disallowed_props,
                "Allowed_Edges_Out": allowed_edges_out,
                "Allowed_Edges_In": allowed_edges_in,
                "Examples": examples,
                "AntiPatterns": antipatterns
            }
            
            rows.append(row)
        
        return rows
    
    def _get_allowed_properties(self, node_type: NodeType) -> str:
        """Get allowed properties for a node type from schema."""
        node_class = self._schema["nodes"].get(node_type)
        if not node_class:
            return ""
        
        # Extract fields from dataclass
        import dataclasses
        fields = dataclasses.fields(node_class)
        
        # Filter out base properties
        base_props = {"id", "tenant_id", "created_at", "updated_at", "metadata"}
        
        allowed = []
        for field in fields:
            if field.name not in base_props:
                allowed.append(field.name)
        
        return ",".join(allowed)
    
    def _get_disallowed_properties(self, node_type: NodeType) -> str:
        """Get disallowed properties for a node type."""
        # Based on Dictionary Table CSV reference
        disallowed_map = {
            NodeType.DEFINED_TERM: "synonyms,recursive_references",
            NodeType.LEGAL_CONCEPT: "concrete_values,materialization",
            NodeType.ECONOMIC_TERM: "non_quantitative_values",
            NodeType.OBLIGATION: "voluntary_actions",
            NodeType.OBLIGATION_SET: "non_binding",
            NodeType.PARTY: "non_binding_relationships",
            NodeType.LEGAL_ENTITY: "non_legal_status",
            NodeType.QUALIFIER: "expansion_terms",
            NodeType.CONTEXTUAL_CONCEPT: "absolute_values",
            NodeType.TIMING_CONCEPT: "non_temporal_values",
            NodeType.CONTRACTUAL_OBJECT: "non_binding_terms",
            NodeType.EVENT_CONCEPT: "non_event_terms",
            NodeType.DELIVERABLE_OBJECT: "non_deliverable_terms",
        }
        
        return disallowed_map.get(node_type, "")
    
    def _get_allowed_edges(
        self,
        node_type: NodeType,
        edge_mappings: Optional[Dict[str, Dict[str, List[str]]]] = None
    ) -> Tuple[str, str]:
        """Get allowed outgoing and incoming edges for a node type."""
        if edge_mappings and node_type.value in edge_mappings:
            mappings = edge_mappings[node_type.value]
            outgoing = ",".join(mappings.get("outgoing", []))
            incoming = ",".join(mappings.get("incoming", []))
            return (outgoing, incoming)
        
        # Fallback: get from EdgeType enum based on node type
        # This is a simplified version - full implementation would map all edge types
        outgoing = []
        incoming = []
        
        # Map common edge types based on node type
        if node_type == NodeType.DEFINED_TERM:
            outgoing = ["definedIn", "referencedIn", "triggers", "hasSynonym"]
            incoming = ["belongsToDomain", "referenced"]
        elif node_type == NodeType.LEGAL_CONCEPT:
            outgoing = ["qualifies", "triggeredBy", "relatesTo"]
            incoming = ["implicit_derivation"]
        elif node_type == NodeType.ECONOMIC_TERM:
            outgoing = ["includedIn", "governedBy", "adjustedBy"]
            incoming = ["calculated_from"]
        elif node_type == NodeType.OBLIGATION:
            outgoing = ["obligatedTo", "survivesUntil", "backedBy"]
            incoming = ["performed_by"]
        elif node_type == NodeType.OBLIGATION_SET:
            outgoing = ["backedBy", "guarantees"]
            incoming = ["represented_by"]
        elif node_type == NodeType.PARTY:
            outgoing = ["obligatedTo", "guarantees", "partyTo"]
            incoming = ["represented_by"]
        elif node_type == NodeType.LEGAL_ENTITY:
            outgoing = ["ownedBy", "operates"]
            incoming = ["owned_by"]
        elif node_type == NodeType.QUALIFIER:
            outgoing = ["limits", "qualifies"]
            incoming = ["qualified_by"]
        elif node_type == NodeType.CONTEXTUAL_CONCEPT:
            outgoing = ["appliesTo", "restrictedBy", "governs"]
            incoming = ["applied_by"]
        elif node_type == NodeType.TIMING_CONCEPT:
            outgoing = ["survivesUntil", "triggeredBy", "dueAt"]
            incoming = ["triggered_by"]
        elif node_type == NodeType.CONTRACTUAL_OBJECT:
            outgoing = ["requiresConsent", "supplements", "incorporates"]
            incoming = ["referenced_in"]
        elif node_type == NodeType.EVENT_CONCEPT:
            outgoing = ["triggeredBy", "relatesTo"]
            incoming = ["requiredFor"]
        elif node_type == NodeType.DELIVERABLE_OBJECT:
            outgoing = ["requiresConsent", "triggeredBy"]
            incoming = ["produced_in"]
        
        return (",".join(outgoing), ",".join(incoming))
    
    def _get_examples(self, node_type: NodeType) -> str:
        """Get example node names for a node type."""
        # Based on Dictionary Table CSV reference
        examples_map = {
            NodeType.DEFINED_TERM: "Business,EffectiveTime,BusinessDay",
            NodeType.LEGAL_CONCEPT: "MaterialAdverseEffect,Breach,ThirdPartyConsent",
            NodeType.ECONOMIC_TERM: "PurchasePrice,WorkingCapital,NetDebt",
            NodeType.OBLIGATION: "PaymentObligation,TransferObligation,Warranty",
            NodeType.OBLIGATION_SET: "SellerObligations,BuyerObligations",
            NodeType.PARTY: "Seller,Buyer,SellersGuarantor",
            NodeType.LEGAL_ENTITY: "LegalEntity",  # Generic - actual entity names extracted from documents
            NodeType.QUALIFIER: "KnowledgeQualifier,DisclosedInformation",
            NodeType.CONTEXTUAL_CONCEPT: "Jurisdiction,ApplicableLaw",
            NodeType.TIMING_CONCEPT: "TimePeriod,EffectiveTime,BusinessDay",
            NodeType.CONTRACTUAL_OBJECT: "Contract,Asset,Share",
            NodeType.EVENT_CONCEPT: "ClosingEvent",
            NodeType.DELIVERABLE_OBJECT: "ClosingDeliverable",
        }
        
        return examples_map.get(node_type, "")
    
    def _get_antipatterns(self, node_type: NodeType) -> str:
        """Get antipatterns for a node type."""
        # Based on Dictionary Table CSV reference
        antipatterns_map = {
            NodeType.DEFINED_TERM: "Circular definitions,Self-referential terms",
            NodeType.LEGAL_CONCEPT: "Undefined implications,Circular logic",
            NodeType.ECONOMIC_TERM: "Missing adjustment logic,Unclear methodology",
            NodeType.OBLIGATION: "Vague performance standards,Missing deadlines",
            NodeType.OBLIGATION_SET: "Undefined grouping,Missing backstop",
            NodeType.PARTY: "Circular guarantees,Undefined obligations",
            NodeType.LEGAL_ENTITY: "Entity without ownership,Undefined structure",
            NodeType.QUALIFIER: "Qualifiers that broaden,Conflicting carve-outs",
            NodeType.CONTEXTUAL_CONCEPT: "Undefined context,Missing constraints",
            NodeType.TIMING_CONCEPT: "Overlapping periods,Undefined duration",
            NodeType.CONTRACTUAL_OBJECT: "Undefined terms,Missing consent requirements",
            NodeType.EVENT_CONCEPT: "Missing trigger,Undefined event role",
            NodeType.DELIVERABLE_OBJECT: "Missing handover,Undefined closing requirement",
        }
        
        return antipatterns_map.get(node_type, "")

