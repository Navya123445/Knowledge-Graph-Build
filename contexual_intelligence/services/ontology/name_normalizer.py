"""
Name Normalization Utility

Normalizes node names for matching with ground truth data.
Handles variations like:
- "PurchasePrice" vs "Purchase Price"
- "WorkingCapital" vs "Working Capital"
- Case variations, pluralization, etc.
"""

import re
from typing import Optional, Tuple
from difflib import SequenceMatcher


class NameNormalizer:
    """Normalizes and matches node names"""
    
    @staticmethod
    def normalize(name: str) -> str:
        """
        Normalize a name for comparison.
        
        Examples:
        - "Purchase Price" -> "purchaseprice"
        - "PurchasePrice" -> "purchaseprice"
        - "Working Capital" -> "workingcapital"
        """
        if not name:
            return ""
        
        # Remove extra whitespace
        normalized = re.sub(r'\s+', ' ', name.strip())
        
        # Remove common prefixes/suffixes
        normalized = re.sub(r'^(the|a|an)\s+', '', normalized, flags=re.IGNORECASE)
        normalized = re.sub(r'\s+(shall|will|must|may|undertakes?)$', '', normalized, flags=re.IGNORECASE)
        
        # Remove all spaces and convert to lowercase
        normalized = re.sub(r'\s+', '', normalized).lower()
        
        # Remove special characters (keep alphanumeric)
        normalized = re.sub(r'[^a-z0-9]', '', normalized)
        
        return normalized
    
    @staticmethod
    def fuzzy_match(name1: str, name2: str, threshold: float = 0.85) -> Tuple[bool, float]:
        """
        Check if two names match using fuzzy matching.
        
        Returns:
            (is_match, similarity_score)
        """
        norm1 = NameNormalizer.normalize(name1)
        norm2 = NameNormalizer.normalize(name2)
        
        if norm1 == norm2:
            return (True, 1.0)
        
        # Calculate similarity
        similarity = SequenceMatcher(None, norm1, norm2).ratio()
        
        return (similarity >= threshold, similarity)
    
    @staticmethod
    def match_ground_truth(extracted_name: str, ground_truth_name: str) -> bool:
        """
        Match extracted node name with ground truth name.
        
        Examples:
        - "Purchase Price" matches "PurchasePrice" -> True
        - "Working Capital" matches "WorkingCapital" -> True
        - "Net Debt" matches "NetDebt" -> True
        """
        return NameNormalizer.fuzzy_match(extracted_name, ground_truth_name)[0]
    
    @staticmethod
    def find_best_match(extracted_name: str, candidate_names: list[str]) -> Optional[Tuple[str, float]]:
        """
        Find best matching name from candidates.
        
        Returns:
            (best_match, similarity_score) or None if no match above threshold
        """
        best_match = None
        best_score = 0.0
        
        for candidate in candidate_names:
            is_match, score = NameNormalizer.fuzzy_match(extracted_name, candidate)
            if score > best_score:
                best_score = score
                best_match = candidate
        
        if best_score >= 0.85:
            return (best_match, best_score)
        
        return None

