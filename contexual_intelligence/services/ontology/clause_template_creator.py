"""
Clause Template Creator Service

Automatically creates ClauseTemplate nodes from extracted clauses.
This implements the Clause Graph (Library Layer) by learning templates from documents.
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from services.ontology.neo4j_client import Neo4jClient
from services.ontology.graph_layers_service import GraphLayersService, ClauseTemplate
from config.ontology_schema import NodeType, EdgeType
import uuid

logger = logging.getLogger(__name__)


class ClauseTemplateCreator:
    """
    Service for automatically creating ClauseTemplate nodes from clauses.
    
    Analyzes extracted clauses and creates templates that can be reused
    for KG-first drafting.
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        """
        Initialize Clause Template Creator.
        
        Args:
            neo4j_client: Neo4j client instance
        """
        self.neo4j = neo4j_client or Neo4jClient()
        self.graph_layers_service = GraphLayersService(neo4j_client=self.neo4j)
        logger.info("Clause Template Creator initialized")
    
    def create_templates_from_clauses(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create ClauseTemplate nodes from all clauses in a document.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary with creation summary
        """
        logger.info(f"Creating ClauseTemplate nodes from clauses in document: {document_id}")
        
        summary = {
            "templates_created": 0,
            "templates_updated": 0,
            "templates_by_type": {}
        }
        
        try:
            # Get all clauses from document
            query = """
            MATCH (d:Document {id: $document_id})
            MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
            OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
            RETURN c.id as clause_id,
                   c.clause_type as clause_type,
                   c.title as title,
                   c.content as content,
                   COLLECT(DISTINCT da.name) as decision_atoms
            """
            
            clauses = self.neo4j.query(query, {"document_id": document_id})
            
            for clause in clauses:
                clause_type = clause.get("clause_type", "general")
                if not clause_type or clause_type == "general":
                    continue
                
                # Create or update template
                template_id = f"template_{clause_type}_{document_id}"
                
                # Get required inputs from Decision Atoms
                decision_atoms = clause.get("decision_atoms", [])
                inputs_required = [da for da in decision_atoms if da]
                
                # Extract dependencies (DefinedTerms used in clause)
                dependencies_query = """
                MATCH (c:Clause {id: $clause_id})
                OPTIONAL MATCH (c)-[:DEFINED_IN|REFERENCES]->(dt:DefinedTerm)
                RETURN COLLECT(DISTINCT dt.name) as dependencies
                """
                deps_result = self.neo4j.query(dependencies_query, {"clause_id": clause["clause_id"]})
                dependencies = deps_result[0].get("dependencies", []) if deps_result else []
                
                # Create ClauseTemplate
                template = ClauseTemplate(
                    template_id=template_id,
                    clause_type=clause_type,
                    inputs_required=inputs_required,
                    dependencies=dependencies,
                    negotiability_metadata={
                        "mandatory": True,  # Default
                        "preferred": False,
                        "fallback": None
                    },
                    template_text=clause.get("content", "")[:2000],  # First 2000 chars
                    description=f"Template for {clause_type} clauses extracted from document {document_id}",
                    variants=None
                )
                
                # Check if template exists
                existing = self.graph_layers_service.get_template_by_type(clause_type)
                if existing:
                    # Update existing template
                    self.graph_layers_service.create_clause_template(template)
                    summary["templates_updated"] += 1
                else:
                    # Create new template
                    if self.graph_layers_service.create_clause_template(template):
                        summary["templates_created"] += 1
                
                # Track by type
                if clause_type not in summary["templates_by_type"]:
                    summary["templates_by_type"][clause_type] = 0
                summary["templates_by_type"][clause_type] += 1
            
            logger.info(f"Created {summary['templates_created']} templates, updated {summary['templates_updated']} templates")
            return summary
            
        except Exception as e:
            logger.error(f"Error creating ClauseTemplate nodes: {e}", exc_info=True)
            return summary
    
    def ensure_template_exists(
        self,
        clause_type: str,
        inputs_required: Optional[List[str]] = None,
        dependencies: Optional[List[str]] = None
    ) -> Optional[str]:
        """
        Ensure a ClauseTemplate exists for a given clause type.
        Creates it if it doesn't exist.
        
        Args:
            clause_type: Type of clause
            inputs_required: Optional list of required Decision Atom names
            dependencies: Optional list of DefinedTerm dependencies
        
        Returns:
            Template ID if created/found, None otherwise
        """
        existing = self.graph_layers_service.get_template_by_type(clause_type)
        if existing:
            return existing.template_id
        
        # Create default template
        template_id = f"template_{clause_type}_default"
        template = ClauseTemplate(
            template_id=template_id,
            clause_type=clause_type,
            inputs_required=inputs_required or [],
            dependencies=dependencies or [],
            negotiability_metadata={
                "mandatory": False,
                "preferred": True,
                "fallback": None
            },
            template_text=None,
            description=f"Default template for {clause_type} clauses",
            variants=None
        )
        
        if self.graph_layers_service.create_clause_template(template):
            logger.info(f"Created default template for clause type: {clause_type}")
            return template_id
        
        return None

