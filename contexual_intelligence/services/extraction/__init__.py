"""
Extraction Services Module

Handles extraction of structured data from documents:
- Decision Atom extraction (typed legal terms)
"""

from services.extraction.decision_atom_extractor import DecisionAtomExtractor

__all__ = [
    "DecisionAtomExtractor"
]
