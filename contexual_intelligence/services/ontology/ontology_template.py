"""
Ontology Template System

Allows document-type-specific ontology patterns to be defined and loaded dynamically.
This enables the system to adapt to different document types (M&A, commercial, employment, etc.)
without hardcoding patterns.

Templates are JSON/YAML-based and can be:
1. Loaded from files
2. Created programmatically
3. Shared across document types
4. Extended and customized
"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
import json
import yaml
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class OntologyTemplate:
    """
    Template definition for a document type's ontology patterns.
    """
    template_id: str
    name: str
    document_types: List[str]  # e.g., ["M&A", "SPA", "Share Purchase Agreement"]
    description: Optional[str] = None
    
    # Node extraction patterns
    node_patterns: List[Dict[str, Any]] = field(default_factory=list)
    
    # Relationship extraction patterns
    relationship_patterns: List[Dict[str, Any]] = field(default_factory=list)
    
    # Priority rules (which patterns to apply first)
    priority_rules: Dict[str, Any] = field(default_factory=dict)
    
    # Metadata
    version: str = "1.0"
    author: Optional[str] = None
    created_at: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class OntologyTemplateManager:
    """
    Manages ontology templates for different document types.
    """
    
    def __init__(self, templates_dir: Optional[str] = None):
        """
        Initialize template manager.
        
        Args:
            templates_dir: Directory containing template files (JSON/YAML)
        """
        self.templates: Dict[str, OntologyTemplate] = {}
        self.templates_dir = templates_dir or "config/ontology_templates"
        self._load_default_templates()
    
    def _load_default_templates(self):
        """Load default templates (can be extended with file-based loading)"""
        
        # Load universal base template from JSON file
        try:
            from pathlib import Path
            import json
            
            project_root = Path(__file__).parent.parent.parent
            base_template_path = project_root / "config" / "base_ontology_template.json"
            
            if base_template_path.exists():
                with open(base_template_path, 'r', encoding='utf-8') as f:
                    base_data = json.load(f)
                base_template = OntologyTemplate(**base_data)
                self.add_template(base_template)
                logger.info(f"Loaded universal base template from {base_template_path}")
        except Exception as e:
            logger.warning(f"Could not load base template from file: {e}")
        
        # M&A Template (based on reference ontology patterns)
        mna_template = OntologyTemplate(
            template_id="mna_general",
            name="M&A General Template",
            document_types=["M&A", "SPA", "Share Purchase Agreement", "Asset Purchase Agreement"],
            description="General M&A document ontology patterns",
            node_patterns=[
                {
                    "pattern_id": "mna_purchase_price",
                    "node_type": "EconomicTerm",
                    "method": "regex",
                    "pattern": r'\b(purchase\s+price|purchase\s+consideration)\s*[:=]\s*([A-Z]{3})\s*([\d,]+\.?\d*)',
                    "properties": {
                        "extract_name": "PurchasePrice",
                        "extract_currency": 2,
                        "extract_value": 3,
                    }
                },
                {
                    "pattern_id": "mna_working_capital",
                    "node_type": "EconomicTerm",
                    "method": "regex",
                    "pattern": r'\b(working\s+capital)\s*(?:adjustment|calculation)',
                    "properties": {
                        "extract_name": "WorkingCapital",
                    }
                },
                {
                    "pattern_id": "mna_closing_event",
                    "node_type": "EventConcept",
                    "method": "regex",
                    "pattern": r'\b(closing|closing\s+date|closing\s+event)',
                    "properties": {
                        "extract_name": "ClosingEvent",
                        "event_type": "closing",
                    }
                },
            ],
            relationship_patterns=[
                {
                    "pattern_id": "mna_obligated_to_payment",
                    "edge_type": "OBLIGATED_TO",
                    "source_node_type": "Party",
                    "target_node_type": "Obligation",
                    "method": "regex",
                    "pattern": r'\b(buyer|purchaser)\s+shall\s+pay\s+(?:the\s+)?purchase\s+price',
                },
            ],
        )
        self.add_template(mna_template)
        
        # Commercial Contract Template
        commercial_template = OntologyTemplate(
            template_id="commercial_general",
            name="Commercial Contract General Template",
            document_types=["Commercial", "Service Agreement", "Supply Agreement"],
            description="General commercial contract ontology patterns",
            node_patterns=[
                {
                    "pattern_id": "commercial_payment_term",
                    "node_type": "EconomicTerm",
                    "method": "regex",
                    "pattern": r'\b(payment\s+terms?|payment\s+obligation)\s*[:=]\s*([\d,]+\.?\d*)',
                    "properties": {
                        "extract_name": "PaymentTerm",
                        "extract_value": 2,
                    }
                },
            ],
        )
        self.add_template(commercial_template)
    
    def add_template(self, template: OntologyTemplate):
        """Add a template to the manager"""
        self.templates[template.template_id] = template
        logger.info(f"Added template: {template.template_id} for document types: {template.document_types}")
    
    def get_template_for_document_type(self, document_type: Optional[str]) -> Optional[OntologyTemplate]:
        """
        Get template for a specific document type.
        
        Args:
            document_type: Document type (e.g., "M&A", "SPA", "Commercial")
        
        Returns:
            Matching template or None
        """
        # Safety check: return None if document_type is None or empty
        if not document_type:
            return self.templates.get("general", None)
        
        for template in self.templates.values():
            if document_type in template.document_types:
                return template
        
        # Return general template if no specific match
        return self.templates.get("general", None)
    
    def load_template_from_file(self, file_path: str):
        """
        Load template from JSON or YAML file.
        
        Args:
            file_path: Path to template file
        """
        path = Path(file_path)
        if not path.exists():
            logger.error(f"Template file not found: {file_path}")
            return
        
        try:
            with open(path, 'r') as f:
                if path.suffix == '.yaml' or path.suffix == '.yml':
                    data = yaml.safe_load(f)
                else:
                    data = json.load(f)
            
            template = OntologyTemplate(**data)
            self.add_template(template)
            logger.info(f"Loaded template from file: {file_path}")
        except Exception as e:
            logger.error(f"Error loading template from {file_path}: {e}")
    
    def load_templates_from_directory(self, directory: Optional[str] = None):
        """
        Load all templates from a directory.
        
        Args:
            directory: Directory path (uses self.templates_dir if None)
        """
        dir_path = Path(directory or self.templates_dir)
        if not dir_path.exists():
            logger.warning(f"Templates directory not found: {dir_path}")
            return
        
        for file_path in dir_path.glob("*.json"):
            self.load_template_from_file(str(file_path))
        
        for file_path in dir_path.glob("*.yaml"):
            self.load_template_from_file(str(file_path))
        
        for file_path in dir_path.glob("*.yml"):
            self.load_template_from_file(str(file_path))
        
        logger.info(f"Loaded templates from directory: {dir_path}")
    
    def get_all_templates(self) -> Dict[str, OntologyTemplate]:
        """Get all loaded templates"""
        return self.templates
    
    def merge_templates(self, template_ids: List[str]) -> OntologyTemplate:
        """
        Merge multiple templates into one.
        Useful when a document matches multiple document types.
        
        Args:
            template_ids: List of template IDs to merge
        
        Returns:
            Merged template
        """
        merged = OntologyTemplate(
            template_id="merged",
            name="Merged Template",
            document_types=[],
            description="Merged from multiple templates",
        )
        
        for template_id in template_ids:
            if template_id in self.templates:
                template = self.templates[template_id]
                merged.node_patterns.extend(template.node_patterns)
                merged.relationship_patterns.extend(template.relationship_patterns)
                merged.document_types.extend(template.document_types)
        
        # Deduplicate
        merged.document_types = list(set(merged.document_types))
        
        return merged
    
    def export_template(self, template_id: str, file_path: str, format: str = "json"):
        """
        Export a template to a file.
        
        Args:
            template_id: Template ID to export
            file_path: Output file path
            format: Export format ("json" or "yaml")
        """
        if template_id not in self.templates:
            logger.error(f"Template not found: {template_id}")
            return
        
        template = self.templates[template_id]
        data = {
            "template_id": template.template_id,
            "name": template.name,
            "document_types": template.document_types,
            "description": template.description,
            "node_patterns": template.node_patterns,
            "relationship_patterns": template.relationship_patterns,
            "priority_rules": template.priority_rules,
            "version": template.version,
            "author": template.author,
            "created_at": template.created_at,
            "metadata": template.metadata,
        }
        
        try:
            with open(file_path, 'w') as f:
                if format == "yaml":
                    yaml.dump(data, f, default_flow_style=False)
                else:
                    json.dump(data, f, indent=2)
            
            logger.info(f"Exported template {template_id} to {file_path}")
        except Exception as e:
            logger.error(f"Error exporting template: {e}")

