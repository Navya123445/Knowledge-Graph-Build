"""
Ontology Service Module

Handles Matter Graph operations, Decision Atom management, and graph queries.
Includes qlaws-graph integration for Document → Clause → Term relationships.
"""

from .neo4j_client import Neo4jClient
from .graph_builder import AutonomousGraphBuilder
from .qlaws_graph_adapter import QLawsGraphAdapter

# Optional imports (may not exist in all configurations)
try:
    from .ontology_service import OntologyService
except ImportError:
    OntologyService = None

try:
    from .policy_engine import PolicyEngine
except ImportError:
    PolicyEngine = None

__all__ = [
    "Neo4jClient",
    "AutonomousGraphBuilder",
    "QLawsGraphAdapter",
]

# Add optional exports if available
if OntologyService:
    __all__.append("OntologyService")
if PolicyEngine:
    __all__.append("PolicyEngine")

