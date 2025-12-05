"""
Provenance Service

Logs and tracks Decision Traces for draft generation and clause creation.
Provides explainability: "Why is this clause here?", "What Decision Atoms were used?"
"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
import json
import logging
import uuid

logger = logging.getLogger(__name__)


@dataclass
class DecisionTrace:
    """
    Decision Trace - Complete provenance for a clause or draft.
    
    Answers: "Why is this clause here?", "What Decision Atoms were used?",
    "What policies were evaluated?", "What precedents were referenced?"
    """
    trace_id: str = field(default_factory=lambda: f"trace_{uuid.uuid4().hex[:12]}")
    matter_id: str = ""
    document_id: Optional[str] = None
    clause_id: Optional[str] = None
    draft_text: Optional[str] = None
    
    # Source information
    source_document_id: Optional[str] = None
    source_document_type: Optional[str] = None
    
    # Decision Atoms used
    decision_atoms_used: List[Dict[str, Any]] = field(default_factory=list)
    
    # Policy information
    policies_evaluated: List[str] = field(default_factory=list)
    policy_violations: List[Dict[str, Any]] = field(default_factory=list)
    
    # Precedent information
    precedents_referenced: List[Dict[str, Any]] = field(default_factory=list)
    
    # Metadata
    generated_at: datetime = field(default_factory=datetime.now)
    generated_by: Optional[str] = None  # User ID or "system"
    tenant_id: str = "default"
    metadata: Dict[str, Any] = field(default_factory=dict)


class ProvenanceService:
    """
    Service for logging and retrieving Decision Traces.
    
    Provides explainability and audit trail for:
    - Draft generation events
    - Clause creation/modification
    - Policy evaluations
    - Precedent usage
    """
    
    def __init__(self, storage_path: Optional[str] = None):
        """
        Initialize Provenance Service.
        
        Args:
            storage_path: Optional path for storing provenance records (defaults to in-memory)
        """
        self.storage_path = storage_path
        self.traces: Dict[str, DecisionTrace] = {}  # In-memory storage for prototype
    
    def log_draft_generation(
        self,
        matter_id: str,
        source_document_id: str,
        draft_text: str,
        decision_atoms: List[Any],
        policies_evaluated: Optional[List[str]] = None,
        policy_violations: Optional[List[Any]] = None,
        precedents_referenced: Optional[List[Dict[str, Any]]] = None,
        generated_by: Optional[str] = None,
        tenant_id: str = "default",
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Log a draft generation event with full Decision Trace.
        
        Args:
            matter_id: Matter identifier
            source_document_id: Source document ID (e.g., LOI)
            draft_text: Generated draft text
            decision_atoms: List of DecisionAtom objects used
            policies_evaluated: Optional list of policy IDs evaluated
            policy_violations: Optional list of PolicyViolation objects
            precedents_referenced: Optional list of precedent documents
            generated_by: Optional user ID
            tenant_id: Tenant identifier
            metadata: Optional additional metadata
        
        Returns:
            Trace ID
        """
        logger.info(f"Logging draft generation for matter: {matter_id}")
        
        # Convert Decision Atoms to serializable format
        atoms_data = [
            {
                "atom_id": atom.atom_id if hasattr(atom, 'atom_id') else str(atom.get('atom_id', '')),
                "name": atom.name if hasattr(atom, 'name') else atom.get('name', ''),
                "value": atom.value if hasattr(atom, 'value') else atom.get('value', ''),
                "value_type": atom.value_type if hasattr(atom, 'value_type') else atom.get('value_type', ''),
                "confidence": atom.confidence_score if hasattr(atom, 'confidence_score') else atom.get('confidence', 0.0)
            }
            for atom in decision_atoms
        ]
        
        # Convert policy violations to serializable format
        violations_data = []
        if policy_violations:
            for v in policy_violations:
                if hasattr(v, 'policy_id'):
                    violations_data.append({
                        "policy_id": v.policy_id,
                        "atom_name": v.decision_atom_name,
                        "severity": v.severity,
                        "message": v.message,
                        "suggested_fix": v.suggested_fix
                    })
                else:
                    violations_data.append(v)
        
        # Create Decision Trace
        trace = DecisionTrace(
            matter_id=matter_id,
            source_document_id=source_document_id,
            draft_text=draft_text,
            decision_atoms_used=atoms_data,
            policies_evaluated=policies_evaluated or [],
            policy_violations=violations_data,
            precedents_referenced=precedents_referenced or [],
            generated_by=generated_by or "system",
            tenant_id=tenant_id,
            metadata=metadata or {}
        )
        
        # Store trace
        self.traces[trace.trace_id] = trace
        
        # Optionally persist to file
        if self.storage_path:
            self._persist_trace(trace)
        
        logger.info(f"✅ Draft generation logged: {trace.trace_id}")
        return trace.trace_id
    
    def get_clause_trace(self, clause_id: str) -> Optional[DecisionTrace]:
        """
        Get Decision Trace for a clause.
        
        Args:
            clause_id: Clause identifier
        
        Returns:
            DecisionTrace object or None if not found
        """
        # Search for trace with matching clause_id
        for trace in self.traces.values():
            if trace.clause_id == clause_id:
                return trace
        
        logger.warning(f"No Decision Trace found for clause: {clause_id}")
        return None
    
    def get_draft_traces(self, matter_id: str) -> List[DecisionTrace]:
        """
        Get all Decision Traces for a matter.
        
        Args:
            matter_id: Matter identifier
        
        Returns:
            List of DecisionTrace objects
        """
        traces = [trace for trace in self.traces.values() if trace.matter_id == matter_id]
        traces.sort(key=lambda t: t.generated_at, reverse=True)
        return traces
    
    def get_trace(self, trace_id: str) -> Optional[DecisionTrace]:
        """
        Get Decision Trace by ID.
        
        Args:
            trace_id: Trace identifier
        
        Returns:
            DecisionTrace object or None if not found
        """
        return self.traces.get(trace_id)
    
    def _persist_trace(self, trace: DecisionTrace):
        """Persist trace to file (for prototype - in production would use database)."""
        try:
            import os
            os.makedirs(self.storage_path, exist_ok=True)
            
            trace_file = os.path.join(self.storage_path, f"{trace.trace_id}.json")
            
            trace_dict = {
                "trace_id": trace.trace_id,
                "matter_id": trace.matter_id,
                "document_id": trace.document_id,
                "clause_id": trace.clause_id,
                "source_document_id": trace.source_document_id,
                "source_document_type": trace.source_document_type,
                "decision_atoms_used": trace.decision_atoms_used,
                "policies_evaluated": trace.policies_evaluated,
                "policy_violations": trace.policy_violations,
                "precedents_referenced": trace.precedents_referenced,
                "generated_at": trace.generated_at.isoformat(),
                "generated_by": trace.generated_by,
                "tenant_id": trace.tenant_id,
                "metadata": trace.metadata
            }
            
            with open(trace_file, 'w') as f:
                json.dump(trace_dict, f, indent=2)
            
            logger.debug(f"Persisted trace to: {trace_file}")
            
        except Exception as e:
            logger.warning(f"Failed to persist trace: {e}")

