"""
Autonomous Graph Builder

Builds Matter Graph from documents autonomously.
Creates nodes and edges for Matter, Document, Clause, and DecisionAtom.
"""

from typing import List, Dict, Any, Optional
from services.ontology.neo4j_client import Neo4jClient
from services.matter.matter_service import MatterService
from services.matter.document_service import DocumentService
from services.extraction.decision_atom_extractor import DecisionAtomExtractor
from services.extraction.template_extractor import TemplateExtractor
from services.ontology.ontology_template import OntologyTemplateManager
from services.ingestion.clause_segmentation import ClauseSegmentationService
from config.schemas import Document, Clause, DecisionAtom
from config.ontology_schema import (
    NodeType, EdgeType,
    MatterNode, DocumentNode, ClauseNode, DecisionAtomNode
)
import logging
import uuid
import re
from datetime import datetime
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)


class AutonomousGraphBuilder:
    """
    Autonomous agentic system that builds the knowledge graph from documents.
    
    Key capabilities:
    1. Identifies new nodes (Documents, Clauses, DecisionAtoms)
    2. Extracts Decision Atoms (typed legal terms)
    3. Creates relationships between nodes
    4. Updates graph incrementally
    """
    
    def __init__(
        self,
        neo4j_client: Optional[Neo4jClient] = None,
        matter_service: Optional[MatterService] = None,
        document_service: Optional[DocumentService] = None,
        decision_atom_extractor: Optional[DecisionAtomExtractor] = None,
        clause_segmentation: Optional[ClauseSegmentationService] = None,
        template_extractor: Optional[TemplateExtractor] = None,
        template_manager: Optional[OntologyTemplateManager] = None
    ):
        """
        Initialize Autonomous Graph Builder.
        
        Args:
            neo4j_client: Neo4j client instance
            matter_service: Matter service instance
            document_service: Document service instance
            decision_atom_extractor: Decision Atom extractor instance
            clause_segmentation: Clause segmentation service instance
            template_extractor: Template-based extractor for dynamic node/edge creation
            template_manager: Ontology template manager for document-type-specific patterns
        """
        self.neo4j = neo4j_client or Neo4jClient()
        self.matter_service = matter_service or MatterService(neo4j_client=self.neo4j)
        self.document_service = document_service or DocumentService(neo4j_client=self.neo4j)
        self.decision_atom_extractor = decision_atom_extractor or DecisionAtomExtractor()
        self.clause_segmentation = clause_segmentation or ClauseSegmentationService()
        self.template_extractor = template_extractor or TemplateExtractor()
        self.template_manager = template_manager or OntologyTemplateManager()
    
    def build_graph_from_document(
        self,
        document: Document,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Main entry point: Build graph from a document autonomously.
        
        Process:
        1. Create/update Matter node
        2. Create Document node
        3. Extract and create Clause nodes
        4. Extract Decision Atoms from clauses
        5. Create DecisionAtom nodes
        6. Create relationships (edges)
        
        Args:
            document: Document object to process
            matter_id: Optional matter identifier
        
        Returns:
            Summary dictionary with counts of created nodes and edges
        """
        logger.info(f"Building graph from document: {document.id}")
        
        summary = {
            "nodes_created": 0,
            "edges_created": 0,
            "matter_id": matter_id,
            "document_id": document.id,
            "clauses_created": 0,
            "decision_atoms_created": 0
        }
        
        try:
            # Step 1: Create/update Matter node
            if matter_id:
                matter_node = self.matter_service.get_matter(matter_id)
                if not matter_node:
                    # Create new matter
                    matter_node = self.matter_service.create_matter(
                        matter_id=matter_id,
                        tenant_id=document.tenant_id,
                        name=document.metadata.get("classified_type", "Unknown") + " Matter",
                        client_id=document.metadata.get("client_id")
                    )
                    if matter_node:
                        summary["nodes_created"] += 1
                        logger.info(f"Created Matter node: {matter_id}")
            
            # Step 2: Create Document node (check for duplicates)
            existing_doc = self.document_service.get_document(document.id)
            if existing_doc:
                logger.debug(f"Document {document.id} already exists, skipping creation")
            else:
                doc_node = self.document_service.create_document(
                    document_id=document.id,
                    matter_id=matter_id,
                    tenant_id=document.tenant_id,
                    title=document.title,
                    document_type=document.metadata.get("classified_type", "other"),
                    file_path=document.file_path,
                    source_type=document.source_type.value if hasattr(document.source_type, 'value') else str(document.source_type)
                )
                
                if doc_node:
                    summary["nodes_created"] += 1
                    logger.info(f"Created Document node: {document.id}")
            
            # Entity linking (placeholder - just log for now)
            self._link_entities(document, matter_id)
            
            # Step 3: Extract clauses
            logger.info("Extracting clauses from document...")
            clauses = self.clause_segmentation.extract_clauses(
                document_content=document.content,
                document_id=document.id
            )
            
            logger.info(f"Extracted {len(clauses)} clauses")
            
            # Step 4: Create Clause nodes and extract Decision Atoms
            clause_nodes = []
            all_decision_atoms = []
            
            for clause in clauses:
                # Create Clause node in Neo4j
                clause_props = {
                    "id": clause.id,
                    "clause_id": clause.id,
                    "title": clause.title,
                    "clause_type": clause.clause_type,
                    "content": clause.content[:5000],  # Limit content length
                    "document_id": document.id,
                    "version_number": 1,
                    "status": "draft",
                    "start_page": clause.start_page,
                    "end_page": clause.end_page,
                    "tenant_id": document.tenant_id,
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat(),
                    "metadata": {}
                }
                
                clause_node_id = self.neo4j.create_node(NodeType.CLAUSE, clause_props)
                
                if clause_node_id:
                    clause_nodes.append(clause)
                    summary["nodes_created"] += 1
                    summary["clauses_created"] += 1
                    
                    # Create DOCUMENT_HAS_CLAUSE edge
                    self.neo4j.create_relationship(
                        source_id=document.id,
                        target_id=clause.id,
                        edge_type=EdgeType.DOCUMENT_HAS_CLAUSE,
                        source_label=NodeType.DOCUMENT,
                        target_label=NodeType.CLAUSE
                    )
                    summary["edges_created"] += 1
                    
                    # Extract Terms from clause (qlaws-graph integration)
                    try:
                        terms = self._extract_terms_from_clause(clause)
                        if terms:
                            for term in terms:
                                self.neo4j.add_term_to_clause(
                                    clause_id=clause.id,
                                    term_name=term.get('name', ''),
                                    definition=term.get('definition')
                                )
                                summary["edges_created"] += 1
                            logger.debug(f"Extracted {len(terms)} terms from clause {clause.id}")
                    except Exception as e:
                        # Never fail on term extraction - continue
                        logger.warning(f"Error extracting terms from clause {clause.id}, continuing: {e}")
                    
                    # Dynamic node extraction using template extractor
                    try:
                        dynamic_nodes = self._extract_dynamic_nodes_from_clause(
                            clause=clause,
                            document=document,
                            document_type=document.document_type if hasattr(document, 'document_type') else None
                        )
                        if dynamic_nodes:
                            created_count = self._create_dynamic_nodes(
                                nodes=dynamic_nodes,
                                clause_id=clause.id,
                                document_id=document.id,
                                summary=summary
                            )
                            logger.debug(f"Created {created_count} dynamic nodes from clause {clause.id}")
                    except Exception as e:
                        # Never fail on dynamic extraction - continue
                        logger.warning(f"Error extracting dynamic nodes from clause {clause.id}, continuing: {e}")
                    
                    # Extract Decision Atoms from clause
                    # Note: This may return 0 atoms - that's normal and expected
                    logger.debug(f"Extracting Decision Atoms from clause: {clause.id}")
                    try:
                        decision_atoms = self.decision_atom_extractor.extract_from_clause(
                            clause=clause,
                            document_id=document.id,
                            matter_id=matter_id
                        )
                    except Exception as e:
                        # Never fail on Decision Atom extraction - continue building graph
                        logger.warning(f"Error extracting Decision Atoms from clause {clause.id}, continuing: {e}")
                        decision_atoms = []
                    
                    # Basic policy compliance checking (placeholder - just log for now)
                    # TODO: Implement full policy engine in Day 8
                    if decision_atoms:
                        self._check_policy_compliance(decision_atoms, matter_id)
                    
                    # Create DecisionAtom nodes (if any were extracted)
                    # It's perfectly normal for a clause to have 0 Decision Atoms
                    for atom in decision_atoms:
                        try:
                            # Check for duplicate DecisionAtom before creating
                            existing_atom = self._check_duplicate_decision_atom(atom.atom_id)
                            if existing_atom:
                                logger.debug(f"DecisionAtom {atom.atom_id} already exists, skipping creation")
                                all_decision_atoms.append(atom)
                                continue
                            
                            atom_node_id = self._create_decision_atom_node(
                                atom=atom,
                                document_id=document.id,
                                matter_id=matter_id
                            )
                            
                            if atom_node_id:
                                all_decision_atoms.append(atom)
                                summary["nodes_created"] += 1
                                summary["decision_atoms_created"] += 1
                                
                                # Create CLAUSE_HAS_DECISION_ATOM edge
                                self.neo4j.create_relationship(
                                    source_id=clause.id,
                                    target_id=atom.atom_id,
                                    edge_type=EdgeType.CLAUSE_HAS_DECISION_ATOM,
                                    source_label=NodeType.CLAUSE,
                                    target_label=NodeType.DECISION_ATOM,
                                    properties={
                                        "extraction_confidence": atom.confidence_score
                                    }
                                )
                                summary["edges_created"] += 1
                        except Exception as e:
                            # Never fail on individual atom creation - continue
                            logger.warning(f"Error creating DecisionAtom node for {atom.atom_id}, continuing: {e}")
                            continue
            
            # Log summary - note that 0 Decision Atoms is normal and expected for some documents
            logger.info(f"Graph building complete: {summary['nodes_created']} nodes, {summary['edges_created']} edges")
            if summary['decision_atoms_created'] == 0:
                logger.info(f"Note: No Decision Atoms extracted - this is normal. Different documents contain different Decision Atoms.")
            return summary
            
        except Exception as e:
            logger.error(f"Error building graph from document: {e}", exc_info=True)
            return summary
    
    def _create_decision_atom_node(
        self,
        atom: DecisionAtom,
        document_id: str,
        matter_id: Optional[str]
    ) -> Optional[str]:
        """
        Create DecisionAtom node in Neo4j.
        
        Args:
            atom: DecisionAtom object
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Node ID if successful, None otherwise
        """
        try:
            atom_props = {
                "id": atom.atom_id,
                "atom_id": atom.atom_id,
                "name": atom.name,
                "value": str(atom.value),  # Convert to string for Neo4j
                "value_type": atom.value_type,
                "source_type": atom.source_type,
                "source_ref": atom.source_ref,
                "confidence_score": atom.confidence_score,
                "matter_id": matter_id,
                "clause_id": atom.clause_id,
                "tenant_id": atom.tenant_id,
                "created_at": atom.created_at.isoformat() if hasattr(atom.created_at, 'isoformat') else str(atom.created_at),
                "updated_at": atom.updated_at.isoformat() if hasattr(atom.updated_at, 'isoformat') else str(atom.updated_at),
                "metadata": atom.metadata
            }
            
            node_id = self.neo4j.create_node(NodeType.DECISION_ATOM, atom_props)
            
            if node_id:
                logger.debug(f"Created DecisionAtom node: {atom.name} = {atom.value}")
            
            return node_id
            
        except Exception as e:
            logger.error(f"Error creating DecisionAtom node: {e}")
            return None
    
    def _check_duplicate_clause(self, clause_id: str) -> Optional[Dict[str, Any]]:
        """
        Check if a clause already exists in the graph.
        
        Args:
            clause_id: Clause identifier
        
        Returns:
            Clause node data if exists, None otherwise
        """
        try:
            query = """
            MATCH (c:Clause {clause_id: $clause_id})
            RETURN c
            LIMIT 1
            """
            results = self.neo4j.query(query, {"clause_id": clause_id})
            if results:
                return dict(results[0].get("c", {}))
            return None
        except Exception as e:
            logger.warning(f"Error checking duplicate clause: {e}")
            return None
    
    def _check_duplicate_decision_atom(self, atom_id: str) -> Optional[Dict[str, Any]]:
        """
        Check if a DecisionAtom already exists in the graph.
        
        Args:
            atom_id: DecisionAtom identifier
        
        Returns:
            DecisionAtom node data if exists, None otherwise
        """
        try:
            query = """
            MATCH (a:DecisionAtom {atom_id: $atom_id})
            RETURN a
            LIMIT 1
            """
            results = self.neo4j.query(query, {"atom_id": atom_id})
            if results:
                return dict(results[0].get("a", {}))
            return None
        except Exception as e:
            logger.warning(f"Error checking duplicate DecisionAtom: {e}")
            return None
    
    def _check_policy_compliance(self, decision_atoms: List[DecisionAtom], matter_id: Optional[str]):
        """
        Basic policy compliance checking (placeholder).
        
        This is a placeholder implementation. Full policy engine will be
        implemented in Day 8.
        
        For now, just logs that policy checking would happen here.
        
        Args:
            decision_atoms: List of Decision Atoms to check
            matter_id: Optional matter identifier
        """
        logger.debug(f"Policy compliance check placeholder: Checking {len(decision_atoms)} Decision Atoms")
        # TODO: Implement full policy engine in Day 8
        # For now, just log that this would happen
        for atom in decision_atoms:
            logger.debug(f"  Would check policy compliance for: {atom.name} = {atom.value}")
    
    def _extract_terms_from_clause(self, clause) -> List[Dict[str, Any]]:
        """
        Extract legal terms from a clause.
        
        This method extracts defined terms (e.g., "Confidential Information", 
        "Purchase Price") from clause content. Uses simple pattern matching
        for now, but can be enhanced with LLM-based extraction.
        
        Args:
            clause: Clause object with content
        
        Returns:
            List of term dictionaries with 'name' and optional 'definition'
        """
        terms = []
        
        try:
            # Simple pattern matching for common term definitions
            # Pattern: "Term Name" means... or "Term Name" shall mean...
            import re
            
            # Pattern 1: "Term Name" means/means that/means the following: definition
            pattern1 = r'"([^"]+)"\s+(?:shall\s+)?means?\s+(?:that\s+)?(?:the\s+following:?\s+)?([^\.]+)'
            matches1 = re.finditer(pattern1, clause.content, re.IGNORECASE)
            for match in matches1:
                term_name = match.group(1).strip()
                definition = match.group(2).strip() if match.group(2) else None
                terms.append({"name": term_name, "definition": definition})
            
            # Pattern 2: Term Name: definition
            pattern2 = r'([A-Z][a-zA-Z\s]+):\s+([^\.]+)'
            matches2 = re.finditer(pattern2, clause.content)
            for match in matches2:
                term_name = match.group(1).strip()
                definition = match.group(2).strip() if match.group(2) else None
                # Filter out common false positives
                if len(term_name) > 3 and term_name not in ['Section', 'Article', 'Clause', 'Paragraph']:
                    terms.append({"name": term_name, "definition": definition})
            
            # Remove duplicates
            seen = set()
            unique_terms = []
            for term in terms:
                term_key = term['name'].lower()
                if term_key not in seen:
                    seen.add(term_key)
                    unique_terms.append(term)
            
            return unique_terms
            
        except Exception as e:
            logger.warning(f"Error in term extraction: {e}")
            return []
    
    def _extract_dynamic_nodes_from_clause(
        self,
        clause: Clause,
        document: Document,
        document_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract dynamic nodes from clause using template extractor.
        This enables extensible, document-type-agnostic node extraction.
        
        Args:
            clause: Clause object
            document: Document object
            document_type: Optional document type for template selection
        
        Returns:
            List of extracted node dictionaries
        """
        try:
            # Get template for document type (if available)
            template = None
            if document_type:
                template = self.template_manager.get_template_for_document_type(document_type)
                if template:
                    # Load template patterns into extractor
                    self.template_extractor.load_patterns_from_config({
                        "node_patterns": template.node_patterns,
                        "relationship_patterns": template.relationship_patterns,
                    })
            
            # Extract nodes using template extractor
            page_number = clause.start_page if hasattr(clause, 'start_page') else None
            extracted_nodes = self.template_extractor.extract_nodes(
                text=clause.content,
                clause_id=clause.id,
                page_number=page_number
            )
            
            # Enhance nodes with document context
            for node in extracted_nodes:
                node["document_id"] = document.id
                node["matter_id"] = getattr(document, 'matter_id', None)
                node["tenant_id"] = getattr(document, 'tenant_id', 'default')
            
            return extracted_nodes
            
        except Exception as e:
            logger.warning(f"Error in dynamic node extraction: {e}")
            return []
    
    def _create_dynamic_nodes(
        self,
        nodes: List[Dict[str, Any]],
        clause_id: str,
        document_id: str,
        summary: Dict[str, Any]
    ) -> int:
        """
        Create dynamic nodes in Neo4j graph.
        
        Args:
            nodes: List of extracted node dictionaries
            clause_id: Clause ID for relationship creation
            document_id: Document ID for context
            summary: Summary dictionary to update
        
        Returns:
            Number of nodes created
        """
        created_count = 0
        
        for node_data in nodes:
            try:
                node_type_str = node_data.get("node_type")
                if not node_type_str:
                    continue
                
                # Get NodeType enum value
                try:
                    node_type = NodeType(node_type_str)
                except ValueError:
                    logger.warning(f"Unknown node type: {node_type_str}, skipping")
                    continue
                
                # Prepare node properties
                node_props = {
                    "id": node_data.get("id", str(uuid.uuid4())),
                    "clause_id": clause_id,
                    "document_id": document_id,
                    "tenant_id": node_data.get("tenant_id", "default"),
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat(),
                    "metadata": node_data.get("metadata", {}),
                }
                
                # Add extracted properties
                for key, value in node_data.items():
                    if key not in ["node_type", "pattern_id", "id", "clause_id", "document_id", 
                                   "tenant_id", "created_at", "updated_at", "metadata", "confidence"]:
                        # Clean property names (remove "extract_" prefix)
                        prop_key = key.replace("extract_", "") if key.startswith("extract_") else key
                        node_props[prop_key] = value
                
                # Add evidence text if available
                if "evidence_text" in node_data:
                    node_props["evidence_text"] = node_data["evidence_text"]
                    # Store first/last words for edge properties
                    evidence = node_data["evidence_text"]
                    if len(evidence) > 10:
                        node_props["evidence_text_first_10_words"] = " ".join(evidence.split()[:10])
                        node_props["evidence_text_last_5_words"] = " ".join(evidence.split()[-5:])
                
                # Add page number if available
                if "page_number" in node_data:
                    node_props["page_number"] = node_data["page_number"]
                
                # Create node in Neo4j
                node_id = self.neo4j.create_node(node_type, node_props)
                
                if node_id:
                    created_count += 1
                    summary["nodes_created"] += 1
                    
                    # Create relationship from clause to extracted node
                    # Determine appropriate edge type based on node type
                    edge_type = self._get_edge_type_for_node(node_type)
                    
                    if edge_type:
                        self.neo4j.create_relationship(
                            source_id=clause_id,
                            target_id=node_props["id"],
                            edge_type=edge_type,
                            source_label=NodeType.CLAUSE,
                            target_label=node_type,
                            properties={
                                "extraction_confidence": node_data.get("confidence", 0.7),
                                "clause_reference": clause_id,
                                "evidence_text": node_data.get("evidence_text", "")[:200],
                                "page_number": node_data.get("page_number"),
                            }
                        )
                        summary["edges_created"] += 1
                    
                    logger.debug(f"Created dynamic node: {node_type.value} - {node_props.get('name', node_props.get('id'))}")
                
            except Exception as e:
                logger.warning(f"Error creating dynamic node: {e}")
                continue
        
        return created_count
    
    def _get_edge_type_for_node(self, node_type: NodeType) -> Optional[EdgeType]:
        """
        Get appropriate edge type for connecting a clause to an extracted node.
        
        Args:
            node_type: Node type enum
        
        Returns:
            Appropriate edge type or None
        """
        edge_type_map = {
            NodeType.DEFINED_TERM: EdgeType.DEFINED_IN,
            NodeType.TERM: EdgeType.HAS_TERM,
            NodeType.LEGAL_CONCEPT: EdgeType.REFERENCED_IN,
            NodeType.ECONOMIC_TERM: EdgeType.REFERENCED_IN,
            NodeType.OBLIGATION: EdgeType.RELATES_TO,  # Could be more specific
            NodeType.QUALIFIER: EdgeType.RELATES_TO,
            NodeType.TIMING_CONCEPT: EdgeType.SET_BY,
            NodeType.EVENT_CONCEPT: EdgeType.REFERENCED_IN,
            NodeType.LEGAL_ENTITY: EdgeType.REFERENCED_IN,
            NodeType.CONTRACTUAL_OBJECT: EdgeType.REFERENCED_IN,
        }
        
        return edge_type_map.get(node_type, EdgeType.RELATES_TO)  # Default to RELATES_TO
    
    def _link_entities(self, document: Document, matter_id: Optional[str]):
        """
        Entity linking - link parties and other entities to existing nodes.
        
        This is a placeholder for entity linking functionality.
        Full implementation would:
        1. Extract party names from document
        2. Check if Party nodes exist
        3. Create or link Party nodes
        4. Create PARTY_TO_MATTER relationships
        
        Args:
            document: Document object
            matter_id: Optional matter identifier
        """
        logger.debug(f"Entity linking placeholder: Would link entities from document {document.id}")
        # TODO: Implement full entity linking
        # For now, just log that this would happen
        if matter_id:
            logger.debug(f"  Would link parties to matter {matter_id}")

