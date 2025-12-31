"""
Edge Property Inferencer

Infers edge properties:
- Cardinality (1:1, 1:N, N:N)
- Temporal Logic (Static, Causal, Pre-Closing, At Closing, Post-Closing, etc.)
- Causal Dependency (None, Weak, Strong, Conditional, Blocking, Enabling, etc.)
"""

from typing import Dict, Optional, Any
from enum import Enum
import logging

from config.ontology_schema import EdgeType, NodeType

logger = logging.getLogger(__name__)


class CardinalityType(str, Enum):
    """Cardinality types for edges"""
    ONE_TO_ONE = "1:1"
    ONE_TO_MANY = "1:N"
    MANY_TO_ONE = "N:1"
    MANY_TO_MANY = "N:N"


class TemporalLogicType(str, Enum):
    """Temporal logic types for edges"""
    STATIC = "Static"
    CAUSAL = "Causal"
    PRE_CLOSING = "Pre-Closing"
    AT_CLOSING = "At Closing"
    POST_CLOSING = "Post-Closing"
    CONTINUOUS = "Continuous"
    TRIGGERED_AT_CLOSING = "Triggered at Closing"
    OPTIONAL_PRE_CLOSING = "Optional pre-Closing"


class CausalDependencyType(str, Enum):
    """Causal dependency types for edges"""
    NONE = "None"
    WEAK = "Weak"
    STRONG = "Strong"
    CONDITIONAL = "Conditional"
    BLOCKING = "Blocking"
    ENABLING = "Enabling"
    FUNDAMENTAL = "Fundamental"
    LIMITING = "Limiting"
    GOVERNING = "Governing"
    SUPPLEMENTAL = "Supplemental"
    TEMPORAL = "Temporal"
    BINDING = "Binding"
    OPTIONAL = "Optional"


class EdgePropertyInferencer:
    """
    Infers edge properties based on edge type, source/target node types, and context.
    """
    
    def __init__(self):
        # Edge type to cardinality mapping
        self._cardinality_map: Dict[EdgeType, CardinalityType] = {
            # 1:1 relationships
            EdgeType.DEFINED_IN: CardinalityType.ONE_TO_ONE,
            EdgeType.SET_BY: CardinalityType.ONE_TO_ONE,
            EdgeType.OWNED_BY: CardinalityType.MANY_TO_ONE,
            EdgeType.PARTY_TO: CardinalityType.ONE_TO_ONE,
            EdgeType.GOVERNED_BY: CardinalityType.ONE_TO_ONE,
            EdgeType.CAPPED_BY: CardinalityType.ONE_TO_ONE,
            EdgeType.SUBJECT_TO: CardinalityType.ONE_TO_ONE,
            EdgeType.SURVIVES_UNTIL: CardinalityType.ONE_TO_ONE,
            EdgeType.DUE_AT: CardinalityType.MANY_TO_ONE,
            
            # 1:N relationships
            EdgeType.REFERENCED_IN: CardinalityType.ONE_TO_MANY,
            EdgeType.TRIGGERS: CardinalityType.ONE_TO_MANY,
            EdgeType.OBLIGATED_TO: CardinalityType.ONE_TO_MANY,
            EdgeType.GUARANTEES: CardinalityType.ONE_TO_MANY,
            EdgeType.QUALIFIES: CardinalityType.ONE_TO_MANY,
            EdgeType.LIMITS: CardinalityType.ONE_TO_MANY,
            EdgeType.OBLIGATES: CardinalityType.ONE_TO_MANY,
            EdgeType.ANCHORS: CardinalityType.ONE_TO_MANY,
            EdgeType.APPLIES_TO: CardinalityType.ONE_TO_MANY,
            EdgeType.INCLUDED_IN: CardinalityType.MANY_TO_ONE,
            EdgeType.CALCULATED_FROM: CardinalityType.MANY_TO_ONE,
            EdgeType.ADJUSTED_BY: CardinalityType.MANY_TO_ONE,
            EdgeType.REQUIRED_FOR: CardinalityType.MANY_TO_ONE,
            EdgeType.DEPENDS_ON: CardinalityType.MANY_TO_ONE,
            EdgeType.REQUIRES_CONSENT: CardinalityType.MANY_TO_MANY,
            EdgeType.RELATES_TO: CardinalityType.MANY_TO_MANY,
            EdgeType.HAS_SYNONYM: CardinalityType.MANY_TO_MANY,
            EdgeType.TRIGGERED_BY: CardinalityType.ONE_TO_MANY,
            EdgeType.BACKED_BY: CardinalityType.ONE_TO_ONE,
        }
        
        # Edge type to temporal logic mapping
        self._temporal_logic_map: Dict[EdgeType, TemporalLogicType] = {
            # Static relationships
            EdgeType.DEFINED_IN: TemporalLogicType.STATIC,
            EdgeType.REFERENCED_IN: TemporalLogicType.STATIC,
            EdgeType.HAS_SYNONYM: TemporalLogicType.STATIC,
            EdgeType.BELONGS_TO_DOMAIN: TemporalLogicType.STATIC,
            EdgeType.ANCHORS: TemporalLogicType.STATIC,
            EdgeType.OWNED_BY: TemporalLogicType.STATIC,
            EdgeType.PARTY_TO: TemporalLogicType.STATIC,
            EdgeType.GOVERNED_BY: TemporalLogicType.STATIC,
            EdgeType.INCLUDED_IN: TemporalLogicType.STATIC,
            EdgeType.GUARANTEES: TemporalLogicType.STATIC,
            EdgeType.QUALIFIES: TemporalLogicType.STATIC,
            EdgeType.LIMITS: TemporalLogicType.STATIC,
            EdgeType.APPLIES_TO: TemporalLogicType.STATIC,
            EdgeType.RESTRICTED_BY: TemporalLogicType.STATIC,
            EdgeType.SET_BY: TemporalLogicType.STATIC,
            
            # Causal relationships
            EdgeType.TRIGGERS: TemporalLogicType.CAUSAL,
            EdgeType.TRIGGERED_BY: TemporalLogicType.CAUSAL,
            EdgeType.REQUIRED_FOR: TemporalLogicType.CAUSAL,
            EdgeType.DEPENDS_ON: TemporalLogicType.CAUSAL,
            
            # Pre-Closing relationships
            EdgeType.REQUIRED_FOR: TemporalLogicType.PRE_CLOSING,
            EdgeType.DEPENDS_ON: TemporalLogicType.PRE_CLOSING,
            EdgeType.WAIVED_BY: TemporalLogicType.OPTIONAL_PRE_CLOSING,
            EdgeType.REQUIRES_CONSENT: TemporalLogicType.PRE_CLOSING,
            
            # At Closing relationships
            EdgeType.TRIGGERED_BY: TemporalLogicType.AT_CLOSING,
            EdgeType.DUE_AT: TemporalLogicType.AT_CLOSING,
            
            # Post-Closing relationships
            EdgeType.SURVIVES_UNTIL: TemporalLogicType.POST_CLOSING,
            EdgeType.CAPPED_BY: TemporalLogicType.POST_CLOSING,
            EdgeType.SUBJECT_TO: TemporalLogicType.POST_CLOSING,
            
            # Continuous relationships
            EdgeType.BACKED_BY: TemporalLogicType.CONTINUOUS,
            EdgeType.GUARANTEES: TemporalLogicType.CONTINUOUS,
            EdgeType.OBLIGATED_TO: TemporalLogicType.CONTINUOUS,
            EdgeType.OBLIGATES: TemporalLogicType.CONTINUOUS,
            
            # Triggered at Closing
            EdgeType.OBLIGATED_TO: TemporalLogicType.TRIGGERED_AT_CLOSING,
        }
        
        # Edge type to causal dependency mapping
        self._causal_dependency_map: Dict[EdgeType, CausalDependencyType] = {
            # No dependency
            EdgeType.DEFINED_IN: CausalDependencyType.NONE,
            EdgeType.REFERENCED_IN: CausalDependencyType.NONE,
            EdgeType.HAS_SYNONYM: CausalDependencyType.NONE,
            EdgeType.BELONGS_TO_DOMAIN: CausalDependencyType.NONE,
            EdgeType.ANCHORS: CausalDependencyType.NONE,
            EdgeType.OWNED_BY: CausalDependencyType.NONE,
            EdgeType.PARTY_TO: CausalDependencyType.FUNDAMENTAL,
            
            # Weak dependency
            EdgeType.RESTRICTED_BY: CausalDependencyType.WEAK,
            EdgeType.APPLIES_TO: CausalDependencyType.WEAK,
            
            # Strong dependency
            EdgeType.GOVERNED_BY: CausalDependencyType.STRONG,
            EdgeType.QUALIFIES: CausalDependencyType.STRONG,
            EdgeType.LIMITS: CausalDependencyType.STRONG,
            EdgeType.INCLUDED_IN: CausalDependencyType.STRONG,
            EdgeType.CALCULATED_FROM: CausalDependencyType.STRONG,
            EdgeType.ADJUSTED_BY: CausalDependencyType.STRONG,
            EdgeType.ANCHORS: CausalDependencyType.STRONG,
            EdgeType.TRIGGERS: CausalDependencyType.STRONG,
            
            # Conditional dependency
            EdgeType.GUARANTEES: CausalDependencyType.CONDITIONAL,
            EdgeType.BACKED_BY: CausalDependencyType.CONDITIONAL,
            EdgeType.OBLIGATED_TO: CausalDependencyType.CONDITIONAL,
            EdgeType.OBLIGATES: CausalDependencyType.BINDING,
            
            # Blocking dependency
            EdgeType.REQUIRED_FOR: CausalDependencyType.BLOCKING,
            EdgeType.DEPENDS_ON: CausalDependencyType.BLOCKING,
            EdgeType.REQUIRES_CONSENT: CausalDependencyType.BLOCKING,
            
            # Enabling dependency
            EdgeType.TRIGGERED_BY: CausalDependencyType.ENABLING,
            EdgeType.REQUIRED_FOR: CausalDependencyType.ENABLING,
            
            # Limiting dependency
            EdgeType.CAPPED_BY: CausalDependencyType.LIMITING,
            EdgeType.SUBJECT_TO: CausalDependencyType.LIMITING,
            EdgeType.SURVIVES_UNTIL: CausalDependencyType.TEMPORAL,
            
            # Governing dependency
            EdgeType.GOVERNS: CausalDependencyType.GOVERNING,
            
            # Supplemental dependency
            EdgeType.SUPPLEMENTS: CausalDependencyType.SUPPLEMENTAL,
            
            # Optional dependency
            EdgeType.WAIVED_BY: CausalDependencyType.OPTIONAL,
        }
    
    def infer_cardinality(
        self,
        edge_type: EdgeType,
        source_node_type: Optional[NodeType] = None,
        target_node_type: Optional[NodeType] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Infer cardinality for an edge.
        
        Args:
            edge_type: EdgeType enum value
            source_node_type: Optional source node type
            target_node_type: Optional target node type
            context: Optional context dictionary
            
        Returns:
            Cardinality string (e.g., "1:1", "1:N", "N:N")
        """
        # Check mapping first
        if edge_type in self._cardinality_map:
            return self._cardinality_map[edge_type].value
        
        # Default inference based on edge type patterns
        edge_name = edge_type.value.lower()
        
        if "has" in edge_name or "belongs" in edge_name or "owned" in edge_name:
            return CardinalityType.MANY_TO_ONE.value
        elif "included" in edge_name or "calculated" in edge_name:
            return CardinalityType.MANY_TO_ONE.value
        elif "referenced" in edge_name or "triggers" in edge_name:
            return CardinalityType.ONE_TO_MANY.value
        elif "relates" in edge_name or "requires" in edge_name:
            return CardinalityType.MANY_TO_MANY.value
        else:
            return CardinalityType.ONE_TO_ONE.value
    
    def infer_temporal_logic(
        self,
        edge_type: EdgeType,
        source_node_type: Optional[NodeType] = None,
        target_node_type: Optional[NodeType] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Infer temporal logic for an edge.
        
        Args:
            edge_type: EdgeType enum value
            source_node_type: Optional source node type
            target_node_type: Optional target node type
            context: Optional context dictionary
            
        Returns:
            Temporal logic string (e.g., "Static", "Causal", "Pre-Closing")
        """
        # Check mapping first
        if edge_type in self._temporal_logic_map:
            return self._temporal_logic_map[edge_type].value
        
        # Default inference based on edge type and node types
        edge_name = edge_type.value.lower()
        
        # Check if target is a timing/event concept
        if target_node_type in [NodeType.TIMING_CONCEPT, NodeType.EVENT_CONCEPT]:
            if "survives" in edge_name or "due" in edge_name:
                return TemporalLogicType.POST_CLOSING.value
            elif "triggered" in edge_name:
                return TemporalLogicType.AT_CLOSING.value
            elif "required" in edge_name:
                return TemporalLogicType.PRE_CLOSING.value
        
        # Check if source is a condition precedent
        if source_node_type == NodeType.CONDITION_PRECEDENT:
            return TemporalLogicType.PRE_CLOSING.value
        
        # Check if source is an obligation
        if source_node_type == NodeType.OBLIGATION:
            if "triggered" in edge_name or "due" in edge_name:
                return TemporalLogicType.TRIGGERED_AT_CLOSING.value
            elif "survives" in edge_name:
                return TemporalLogicType.POST_CLOSING.value
            else:
                return TemporalLogicType.CONTINUOUS.value
        
        # Default to Static
        return TemporalLogicType.STATIC.value
    
    def infer_causal_dependency(
        self,
        edge_type: EdgeType,
        source_node_type: Optional[NodeType] = None,
        target_node_type: Optional[NodeType] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Infer causal dependency for an edge.
        
        Args:
            edge_type: EdgeType enum value
            source_node_type: Optional source node type
            target_node_type: Optional target node type
            context: Optional context dictionary
            
        Returns:
            Causal dependency string (e.g., "None", "Strong", "Blocking")
        """
        # Check mapping first
        if edge_type in self._causal_dependency_map:
            return self._causal_dependency_map[edge_type].value
        
        # Default inference based on edge type patterns
        edge_name = edge_type.value.lower()
        
        if "required" in edge_name or "depends" in edge_name or "consent" in edge_name:
            return CausalDependencyType.BLOCKING.value
        elif "triggered" in edge_name or "required_for" in edge_name:
            return CausalDependencyType.ENABLING.value
        elif "governs" in edge_name or "governed" in edge_name:
            return CausalDependencyType.GOVERNING.value
        elif "qualifies" in edge_name or "limits" in edge_name:
            return CausalDependencyType.STRONG.value
        elif "guarantees" in edge_name or "backed" in edge_name:
            return CausalDependencyType.CONDITIONAL.value
        elif "restricted" in edge_name or "applies" in edge_name:
            return CausalDependencyType.WEAK.value
        elif "defined" in edge_name or "referenced" in edge_name:
            return CausalDependencyType.NONE.value
        else:
            return CausalDependencyType.NONE.value
    
    def infer_all_properties(
        self,
        edge_type: EdgeType,
        source_node_type: Optional[NodeType] = None,
        target_node_type: Optional[NodeType] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, str]:
        """
        Infer all edge properties at once.
        
        Args:
            edge_type: EdgeType enum value
            source_node_type: Optional source node type
            target_node_type: Optional target node type
            context: Optional context dictionary
            
        Returns:
            Dictionary with cardinality, temporal_logic, causal_dependency
        """
        return {
            "cardinality": self.infer_cardinality(edge_type, source_node_type, target_node_type, context),
            "temporal_logic": self.infer_temporal_logic(edge_type, source_node_type, target_node_type, context),
            "causal_dependency": self.infer_causal_dependency(edge_type, source_node_type, target_node_type, context)
        }

