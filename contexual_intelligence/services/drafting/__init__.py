"""
Drafting Services Module

Handles generation of legal document drafts from Decision Atoms.
"""

from services.drafting.draft_generator import DraftGenerator, IndemnityDraftTemplate

__all__ = [
    "DraftGenerator",
    "IndemnityDraftTemplate"
]
