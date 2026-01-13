"""
Deterministic ID Service

Generates stable, deterministic identifiers for graph nodes based on content
rather than random UUIDs. This enables safe merging and versioning.

ID Patterns from GOAL:
- Matter:{matter_id}
- Party:{normalized_name_hash}
- PartyRole:{matter_id}:{role}:{party_id}
- Clause:{doc_id}:{clause_path}  # e.g., "6.1(a)"
- DefinitionTerm:{doc_id}:{term_hash}
- Threshold:{matter_id}:{type}:{currency}:{value}:{scope}
"""

import hashlib
import logging
from typing import Optional, Dict, Any
from datetime import datetime
import re

logger = logging.getLogger(__name__)


class DeterministicIDService:
    """
    Service for generating deterministic IDs for graph nodes.
    
    Deterministic IDs enable:
    - Safe merging of Draft Graph → Matter Graph
    - Versioning support
    - Consistent node identification across runs
    - Entity resolution and deduplication
    """
    
    def __init__(self):
        """Initialize deterministic ID service"""
        logger.info("Deterministic ID service initialized")
    
    def generate_matter_id(self, matter_id: str) -> str:
        """
        Generate deterministic ID for Matter node.
        
        Pattern: Matter:{matter_id}
        
        Args:
            matter_id: Matter identifier
        
        Returns:
            Deterministic ID string
        """
        return f"Matter:{matter_id}"
    
    def generate_party_id(self, normalized_name: str) -> str:
        """
        Generate deterministic ID for Party node.
        
        Pattern: Party:{normalized_name_hash}
        
        Args:
            normalized_name: Normalized party name (lowercase, trimmed)
        
        Returns:
            Deterministic ID string
        """
        # Normalize name
        normalized = self._normalize_name(normalized_name)
        
        # Generate hash (first 12 characters of MD5)
        name_hash = hashlib.md5(normalized.encode('utf-8')).hexdigest()[:12]
        
        return f"Party:{name_hash}"
    
    def generate_party_role_id(
        self,
        matter_id: str,
        role: str,
        party_id: str
    ) -> str:
        """
        Generate deterministic ID for PartyRole node.
        
        Pattern: PartyRole:{matter_id}:{role}:{party_id}
        
        Args:
            matter_id: Matter identifier
            role: Party role (e.g., "Buyer", "Seller")
            party_id: Party identifier (from generate_party_id)
        
        Returns:
            Deterministic ID string
        """
        # Normalize role
        normalized_role = self._normalize_role(role)
        
        return f"PartyRole:{matter_id}:{normalized_role}:{party_id}"
    
    def generate_clause_id(self, doc_id: str, clause_path: str) -> str:
        """
        Generate deterministic ID for Clause node.
        
        Pattern: Clause:{doc_id}:{clause_path}
        Example: Clause:doc_123:6.1(a)
        
        Args:
            doc_id: Document identifier
            clause_path: Clause path (e.g., "6.1(a)", "Section 2.3")
        
        Returns:
            Deterministic ID string
        """
        # Normalize clause path (remove extra whitespace, standardize format)
        normalized_path = self._normalize_clause_path(clause_path)
        
        return f"Clause:{doc_id}:{normalized_path}"
    
    def generate_definition_term_id(self, doc_id: str, term: str) -> str:
        """
        Generate deterministic ID for DefinitionTerm node.
        
        Pattern: DefinitionTerm:{doc_id}:{term_hash}
        
        Args:
            doc_id: Document identifier
            term: Term text (will be hashed)
        
        Returns:
            Deterministic ID string
        """
        # Normalize term
        normalized_term = self._normalize_term(term)
        
        # Generate hash
        term_hash = hashlib.md5(normalized_term.encode('utf-8')).hexdigest()[:12]
        
        return f"DefinitionTerm:{doc_id}:{term_hash}"
    
    def generate_threshold_id(
        self,
        matter_id: str,
        threshold_type: str,
        currency: Optional[str],
        value: float,
        scope: Optional[str] = None
    ) -> str:
        """
        Generate deterministic ID for Threshold node.
        
        Pattern: Threshold:{matter_id}:{type}:{currency}:{value}:{scope}
        
        Args:
            matter_id: Matter identifier
            threshold_type: Type of threshold (e.g., "cap", "basket")
            currency: Currency code (e.g., "USD", "EUR")
            value: Threshold value
            scope: Optional scope identifier
        
        Returns:
            Deterministic ID string
        """
        # Normalize components
        normalized_type = threshold_type.lower().strip()
        normalized_currency = (currency or "USD").upper()
        normalized_value = f"{value:.2f}"  # Format to 2 decimal places
        normalized_scope = scope or "default"
        
        return f"Threshold:{matter_id}:{normalized_type}:{normalized_currency}:{normalized_value}:{normalized_scope}"
    
    def generate_document_id(self, doc_id: str) -> str:
        """
        Generate deterministic ID for Document node.
        
        Pattern: Document:{doc_id}
        
        Args:
            doc_id: Document identifier
        
        Returns:
            Deterministic ID string
        """
        return f"Document:{doc_id}"
    
    def generate_decision_atom_id(
        self,
        matter_id: str,
        atom_name: str,
        atom_value: Optional[Any] = None
    ) -> str:
        """
        Generate deterministic ID for DecisionAtom node.
        
        Pattern: DecisionAtom:{matter_id}:{atom_name}:{value_hash}
        
        Args:
            matter_id: Matter identifier
            atom_name: Decision atom name
            atom_value: Optional atom value (for uniqueness)
        
        Returns:
            Deterministic ID string
        """
        # Normalize atom name
        normalized_name = atom_name.lower().strip().replace(" ", "_")
        
        # Include value in hash if provided
        if atom_value is not None:
            value_str = str(atom_value).lower().strip()
            value_hash = hashlib.md5(value_str.encode('utf-8')).hexdigest()[:8]
            return f"DecisionAtom:{matter_id}:{normalized_name}:{value_hash}"
        else:
            return f"DecisionAtom:{matter_id}:{normalized_name}"
    
    def _normalize_name(self, name: str) -> str:
        """Normalize party name for consistent hashing"""
        # Convert to lowercase, remove extra whitespace, remove special chars
        normalized = name.lower().strip()
        normalized = re.sub(r'[^\w\s]', '', normalized)  # Remove special chars
        normalized = re.sub(r'\s+', ' ', normalized)  # Normalize whitespace
        return normalized
    
    def _normalize_role(self, role: str) -> str:
        """Normalize party role for consistent ID generation"""
        # Convert to lowercase, standardize common variations
        normalized = role.lower().strip()
        
        # Standardize common role variations
        role_mapping = {
            "buyer": "buyer",
            "purchaser": "buyer",
            "acquiring_party": "buyer",
            "seller": "seller",
            "vendor": "seller",
            "target": "seller",
            "target_company": "seller"
        }
        
        return role_mapping.get(normalized, normalized)
    
    def _normalize_clause_path(self, path: str) -> str:
        """Normalize clause path for consistent ID generation"""
        # Remove "Section" prefix, normalize whitespace
        normalized = path.strip()
        normalized = re.sub(r'^[Ss]ection\s+', '', normalized)  # Remove "Section" prefix
        normalized = re.sub(r'\s+', '', normalized)  # Remove all whitespace
        return normalized
    
    def _normalize_term(self, term: str) -> str:
        """Normalize term text for consistent hashing"""
        # Convert to lowercase, remove extra whitespace
        normalized = term.lower().strip()
        normalized = re.sub(r'\s+', ' ', normalized)
        return normalized
    
    def parse_id(self, deterministic_id: str) -> Dict[str, Any]:
        """
        Parse a deterministic ID to extract components.
        
        Args:
            deterministic_id: Deterministic ID string
        
        Returns:
            Dictionary with parsed components
        """
        parts = deterministic_id.split(":", 1)
        if len(parts) != 2:
            return {"type": "unknown", "id": deterministic_id}
        
        node_type = parts[0]
        id_part = parts[1]
        
        result = {"type": node_type, "id": id_part}
        
        # Parse specific patterns
        if node_type == "PartyRole":
            role_parts = id_part.split(":", 2)
            if len(role_parts) == 3:
                result["matter_id"] = role_parts[0]
                result["role"] = role_parts[1]
                result["party_id"] = role_parts[2]
        elif node_type == "Clause":
            clause_parts = id_part.split(":", 1)
            if len(clause_parts) == 2:
                result["doc_id"] = clause_parts[0]
                result["clause_path"] = clause_parts[1]
        elif node_type == "Threshold":
            threshold_parts = id_part.split(":")
            if len(threshold_parts) >= 4:
                result["matter_id"] = threshold_parts[0]
                result["type"] = threshold_parts[1]
                result["currency"] = threshold_parts[2]
                result["value"] = threshold_parts[3]
                if len(threshold_parts) > 4:
                    result["scope"] = threshold_parts[4]
        
        return result
    
    def generate_node_id(
        self,
        node_type: Any,
        properties: Dict[str, Any]
    ) -> str:
        """
        Generate deterministic ID for any node type.
        
        Generic method that can handle any node type by using node_type and key properties.
        
        Args:
            node_type: NodeType enum or string node type name
            properties: Node properties dictionary (must include 'id', 'name', 'document_id', or 'matter_id')
        
        Returns:
            Deterministic ID string
        """
        # Get node type string
        if hasattr(node_type, 'value'):
            type_str = node_type.value
        else:
            type_str = str(node_type)
        
        # Try to get unique identifier from properties
        # Priority: id > name+document_id > name+matter_id > name > document_id > matter_id
        if 'id' in properties and properties['id']:
            unique_part = str(properties['id'])
        elif 'name' in properties and properties['name']:
            name = str(properties['name'])
            if 'document_id' in properties and properties['document_id']:
                unique_part = f"{properties['document_id']}:{self._normalize_name(name)}"
            elif 'matter_id' in properties and properties['matter_id']:
                unique_part = f"{properties['matter_id']}:{self._normalize_name(name)}"
            else:
                # Hash the name if no document/matter ID
                name_hash = hashlib.md5(self._normalize_name(name).encode('utf-8')).hexdigest()[:12]
                unique_part = name_hash
        elif 'document_id' in properties and properties['document_id']:
            unique_part = properties['document_id']
        elif 'matter_id' in properties and properties['matter_id']:
            unique_part = properties['matter_id']
        else:
            # Fallback: hash all properties
            props_str = str(sorted(properties.items()))
            unique_part = hashlib.md5(props_str.encode('utf-8')).hexdigest()[:12]
        
        return f"{type_str}:{unique_part}"
    
    def is_deterministic_id(self, node_id: str) -> bool:
        """
        Check if an ID is a deterministic ID (vs. UUID).
        
        Args:
            node_id: ID to check
        
        Returns:
            True if deterministic ID, False otherwise
        """
        # Deterministic IDs have format: Type:value or Type:value:value:...
        # UUIDs have format: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
        return ":" in node_id and not ("-" in node_id and len(node_id) == 36)

