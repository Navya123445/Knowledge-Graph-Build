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
from services.extraction.obligation_extractor import ObligationExtractor
from services.extraction.legal_concept_extractor import LegalConceptExtractor
from services.extraction.advanced_node_extractor import AdvancedNodeExtractor
from services.extraction.critical_node_extractor import CriticalNodeExtractor
from services.ontology.ontology_template import OntologyTemplateManager
from services.ingestion.clause_segmentation import ClauseSegmentationService
from services.ontology.hybrid_graph_builder import HybridGraphBuilder
from services.ontology.node_promotion_service import NodePromotionService
from services.ontology.party_relationship_enhancer import PartyRelationshipEnhancer
from services.ontology.obligation_set_creator import ObligationSetCreator
from services.ontology.ontology_obligation_creator import OntologyObligationCreator
from services.generation.embedding_service import EmbeddingService
from config.schemas import Document, Clause, DecisionAtom
from config.ontology_schema import (
    NodeType, EdgeType,
    MatterNode, DocumentNode, ClauseNode, DecisionAtomNode
)
from config.settings import PARALLEL_EXTRACTION, ENABLE_HYBRID_ENHANCEMENT, FAST_MODE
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
        
        # NEW: Obligation and Legal Concept extractors
        self.obligation_extractor = ObligationExtractor()
        self.legal_concept_extractor = LegalConceptExtractor()
        
        # NEW: Advanced node extractor for missing node types
        self.advanced_node_extractor = AdvancedNodeExtractor(neo4j_client=self.neo4j)
        
        # NEW: Critical node extractor for reference ontology matching
        self.critical_node_extractor = CriticalNodeExtractor(neo4j_client=self.neo4j)
        
        # Hybrid graph builder for enhanced extraction
        self.hybrid_builder = None  # Will be initialized when needed
        
        # Node promotion service for promoting DefinedTerms to specific types
        self.node_promotion = NodePromotionService(neo4j_client=self.neo4j)
        
        # Party relationship enhancer for Seller/Buyer relationships
        self.party_enhancer = PartyRelationshipEnhancer(neo4j_client=self.neo4j)
        
        
        # NEW: Ontology-level obligation creator
        self.ontology_obligation_creator = OntologyObligationCreator(neo4j_client=self.neo4j)
        
        # NEW: ObligationSet creator
        self.obligation_set_creator = ObligationSetCreator(neo4j_client=self.neo4j)
        
        # Embedding service for vector search
        try:
            self.embedding_service = EmbeddingService()
            logger.info("Embedding service initialized for vector search")
        except Exception as e:
            logger.warning(f"Could not initialize embedding service: {e}. Vector search will be disabled.")
            self.embedding_service = None
    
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
        logger.info(f"Performance settings: FAST_MODE={FAST_MODE}, ENABLE_HYBRID_ENHANCEMENT={ENABLE_HYBRID_ENHANCEMENT}, PARALLEL_EXTRACTION={PARALLEL_EXTRACTION}")
        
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
            
            # Step 3: Extract clauses (with document type for adaptive extraction)
            logger.info("Extracting clauses from document...")
            document_type = document.metadata.get("classified_type") or document.metadata.get("document_type")
            # Pass document title for better type detection via repository
            clauses = self.clause_segmentation.extract_clauses(
                document_content=document.content,
                document_id=document.id,
                document_type=document_type
            )
            # Update clause segmentation with document title for repository-based detection
            if hasattr(document, 'title') and document.title:
                self.clause_segmentation.set_document_type(document_type=document_type, document_title=document.title)
            
            logger.info(f"Extracted {len(clauses)} clauses")
            
            # Step 4: Create Clause nodes and extract Decision Atoms
            clause_nodes = []
            all_decision_atoms = []
            all_extracted_nodes = []  # NEW: Collect ALL extracted nodes for hybrid enhancement
            clauses_list = []  # Store clauses for hybrid enhancement
            
            # OPTIMIZATION: Collect all nodes and relationships for batch creation
            nodes_to_create = []  # Collect all nodes for batch creation
            relationships_to_create = []  # Collect all relationships for batch creation
            embedding_tasks = []  # Collect embedding generation tasks
            
            for clause in clauses:
                clauses_list.append(clause)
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
                
                # OPTIMIZATION: Collect for batch creation instead of individual creates
                nodes_to_create.append({
                    "node_type": NodeType.CLAUSE,
                    "properties": clause_props,
                    "label": None
                })
                
                clause_nodes.append(clause)
                
                # NEW: Add clause to extracted nodes collection
                all_extracted_nodes.append({
                    "node_type": "Clause",
                    "name": clause.title,
                    "id": clause.id,
                    "clause_id": clause.id,
                    "properties": clause_props
                })
                
                # Collect DOCUMENT_HAS_CLAUSE relationship for batch creation
                relationships_to_create.append({
                    "source_id": document.id,
                    "target_id": clause.id,
                    "edge_type": EdgeType.DOCUMENT_HAS_CLAUSE,
                    "source_label": NodeType.DOCUMENT,
                    "target_label": NodeType.CLAUSE,
                    "properties": {}
                })
                
                # OPTIMIZATION: Collect embedding tasks for batch/parallel processing
                if self.embedding_service:
                    embedding_text = f"{clause.title}\n{clause.content[:2000]}"
                    embedding_tasks.append({
                        "clause_id": clause.id,
                        "text": embedding_text
                    })
                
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
                            
                            # NEW: Add term to extracted nodes collection
                            all_extracted_nodes.append({
                                "node_type": "DefinedTerm",
                                "name": term.get('name', ''),
                                "definition": term.get('definition'),
                                "clause_id": clause.id,
                                "properties": term
                            })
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
                        
                        # NEW: Add dynamic nodes to extracted nodes collection
                        for dyn_node in dynamic_nodes:
                            all_extracted_nodes.append({
                                "node_type": dyn_node.get("node_type", "Concept"),
                                "name": dyn_node.get("extract_name") or dyn_node.get("name") or "Unknown",
                                "id": dyn_node.get("id"),
                                "clause_id": clause.id,
                                "properties": dyn_node
                            })
                        
                        logger.debug(f"Created {created_count} dynamic nodes from clause {clause.id}")
                except Exception as e:
                    # Never fail on dynamic extraction - continue
                    logger.warning(f"Error extracting dynamic nodes from clause {clause.id}, continuing: {e}")
                
                # Decision Atoms will be extracted in Step 5 using two-phase approach
                # (comprehensive extraction, then template-based filtering)
                
                # NEW: Extract Obligations from clause
                logger.debug(f"Extracting Obligations from clause: {clause.id}")
                try:
                    obligations = self.obligation_extractor.extract_from_clause(
                        clause=clause,
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    
                    for obligation in obligations:
                        # OPTIMIZATION: Collect for batch creation
                        nodes_to_create.append({
                            "node_type": NodeType.OBLIGATION,
                            "properties": obligation,
                            "label": None
                        })
                        
                        summary["obligations_created"] = summary.get("obligations_created", 0) + 1
                        
                        # Add to extracted nodes
                        all_extracted_nodes.append({
                            "node_type": "Obligation",
                            "name": obligation.get("name"),
                            "id": obligation.get("id"),
                            "properties": obligation
                        })
                        
                        # Collect relationship for batch creation
                        relationships_to_create.append({
                            "source_id": clause.id,
                            "target_id": obligation.get("id"),
                            "edge_type": EdgeType.RELATES_TO,
                            "source_label": NodeType.CLAUSE,
                            "target_label": NodeType.OBLIGATION,
                            "properties": {}
                        })
                        
                        logger.debug(f"Collected Obligation for batch: {obligation.get('name')[:50]}")
                except Exception as e:
                    logger.warning(f"Error extracting obligations from clause {clause.id}, continuing: {e}")
                
                # NEW: Extract Legal Concepts from clause
                logger.debug(f"Extracting Legal Concepts from clause: {clause.id}")
                try:
                    legal_concepts = self.legal_concept_extractor.extract_from_clause(
                        clause=clause,
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    
                    for concept in legal_concepts:
                        # OPTIMIZATION: Collect for batch creation
                        nodes_to_create.append({
                            "node_type": NodeType.LEGAL_CONCEPT,
                            "properties": concept,
                            "label": None
                        })
                        
                        summary["legal_concepts_created"] = summary.get("legal_concepts_created", 0) + 1
                        
                        # Add to extracted nodes
                        all_extracted_nodes.append({
                            "node_type": "LegalConcept",
                            "name": concept.get("name"),
                            "id": concept.get("id"),
                            "properties": concept
                        })
                        
                        # Collect relationship for batch creation
                        relationships_to_create.append({
                            "source_id": clause.id,
                            "target_id": concept.get("id"),
                            "edge_type": EdgeType.REFERENCED_IN,
                            "source_label": NodeType.CLAUSE,
                            "target_label": NodeType.LEGAL_CONCEPT,
                            "properties": {}
                        })
                        
                        logger.debug(f"Collected LegalConcept for batch: {concept.get('name')}")
                except Exception as e:
                    logger.warning(f"Error extracting legal concepts from clause {clause.id}, continuing: {e}")
            
            # OPTIMIZATION: Batch create all collected nodes and relationships
            if nodes_to_create:
                logger.info(f"Batch creating {len(nodes_to_create)} nodes (clauses, obligations, legal concepts)...")
                batch_created = self.neo4j.batch_create_nodes(nodes_to_create, batch_size=100)
                summary["nodes_created"] += batch_created
                summary["clauses_created"] = len([n for n in nodes_to_create if n["node_type"] == NodeType.CLAUSE])
                logger.info(f"Batch created {batch_created} nodes")
            
            if relationships_to_create:
                logger.info(f"Batch creating {len(relationships_to_create)} relationships...")
                batch_created = self.neo4j.batch_create_relationships(relationships_to_create, batch_size=100)
                summary["edges_created"] += batch_created
                logger.info(f"Batch created {batch_created} relationships")
            
            # OPTIMIZATION: Batch process embeddings (can be parallelized in future)
            if embedding_tasks and self.embedding_service:
                logger.info(f"Generating embeddings for {len(embedding_tasks)} clauses...")
                for task in embedding_tasks:
                    try:
                        embedding = self.embedding_service.generate_embedding(task["text"])
                        self.neo4j.update_clause_embedding(task["clause_id"], embedding)
                        logger.debug(f"Generated embedding for clause: {task['clause_id']}")
                    except Exception as e:
                        logger.warning(f"Failed to generate embedding for clause {task['clause_id']}: {e}")
            
            # Step 5: TWO-PHASE Decision Atom Extraction (comprehensive extraction, then filtering)
            logger.info("Starting TWO-PHASE Decision Atom extraction (comprehensive extraction, then template-based filtering)")
            all_decision_atoms = []
            
            try:
                document_type = document.metadata.get("classified_type") or document.metadata.get("document_type")
                document_title = document.title if hasattr(document, 'title') else None
                
                # Use extract_from_document which implements two-phase approach:
                # Phase 1: Comprehensive extraction (extract everything)
                # Phase 2: Template-based filtering (filter/map based on document type repository)
                # Enable parallel extraction for performance (configurable via PARALLEL_EXTRACTION)
                decision_atoms = self.decision_atom_extractor.extract_from_document(
                    document_content=document.content,
                    clauses=clauses,
                    document_id=document.id,
                    matter_id=matter_id,
                    document_type=document_type,
                    document_title=document_title,
                    parallel=PARALLEL_EXTRACTION  # Use config setting
                )
                
                # Basic policy compliance checking (placeholder - just log for now)
                # TODO: Implement full policy engine in Day 8
                if decision_atoms:
                    self._check_policy_compliance(decision_atoms, matter_id)
                
                # Create DecisionAtom nodes (if any were extracted)
                # It's perfectly normal for a document to have 0 Decision Atoms
                # OPTIMIZATION: Collect Decision Atom nodes and relationships for batch creation
                decision_atom_nodes_to_create = []
                relationships_to_create = []
                
                for atom in decision_atoms:
                    try:
                        # Check for duplicate DecisionAtom before creating
                        existing_atom = self._check_duplicate_decision_atom(atom.atom_id)
                        if existing_atom:
                            logger.debug(f"DecisionAtom {atom.atom_id} already exists, skipping creation")
                            all_decision_atoms.append(atom)
                            continue
                        
                        # OPTIMIZATION: Collect node properties for batch creation instead of individual create
                        atom_props = self._prepare_decision_atom_properties(
                            atom=atom,
                            document_id=document.id,
                            matter_id=matter_id
                        )
                        
                        decision_atom_nodes_to_create.append({
                            "node_type": NodeType.DECISION_ATOM,
                            "properties": atom_props,
                            "label": None
                        })
                        
                        all_decision_atoms.append(atom)
                        summary["decision_atoms_created"] += 1
                        
                        # NEW: Add decision atom to extracted nodes collection
                        all_extracted_nodes.append({
                            "node_type": "DecisionAtom",
                            "name": atom.name,
                            "id": atom.atom_id,
                            "atom_id": atom.atom_id,
                            "value": atom.value,
                            "value_type": atom.value_type,
                            "clause_id": atom.clause_id,
                            "properties": {
                                "name": atom.name,
                                "value": atom.value,
                                "value_type": atom.value_type
                            }
                        })
                        
                        # Collect relationships for batch creation
                        # Create CLAUSE_HAS_DECISION_ATOM edge (only if clause_id exists and is valid)
                        if atom.clause_id and atom.clause_id != "document_level":
                            relationships_to_create.append({
                                "source_id": atom.clause_id,
                                "target_id": atom.atom_id,
                                "edge_type": EdgeType.CLAUSE_HAS_DECISION_ATOM,
                                "source_label": NodeType.CLAUSE,
                                "target_label": NodeType.DECISION_ATOM,
                                "properties": {}
                            })
                        
                        # Create MATTER_HAS_DECISION_ATOM edge
                        if matter_id:
                            relationships_to_create.append({
                                "source_id": matter_id,
                                "target_id": atom.atom_id,
                                "edge_type": EdgeType.MATTER_HAS_DECISION_ATOM,
                                "source_label": NodeType.MATTER,
                                "target_label": NodeType.DECISION_ATOM,
                                "properties": {}
                            })
                        
                        # Create DOCUMENT_HAS_DECISION_ATOM edge
                        relationships_to_create.append({
                            "source_id": document.id,
                            "target_id": atom.atom_id,
                            "edge_type": EdgeType.DOCUMENT_HAS_DECISION_ATOM,
                            "source_label": NodeType.DOCUMENT,
                            "target_label": NodeType.DECISION_ATOM,
                            "properties": {}
                        })
                    except Exception as e:
                        # Never fail on DecisionAtom node creation - continue
                        logger.warning(f"Error creating DecisionAtom node for {atom.atom_id}, continuing: {e}")
                        continue
                
                # OPTIMIZATION: Batch create all Decision Atom nodes first
                if decision_atom_nodes_to_create:
                    logger.info(f"Batch creating {len(decision_atom_nodes_to_create)} Decision Atom nodes...")
                    batch_created = self.neo4j.batch_create_nodes(decision_atom_nodes_to_create, batch_size=100)
                    summary["nodes_created"] += batch_created
                    logger.info(f"Batch created {batch_created} Decision Atom nodes")
                
                # Batch create all relationships (more efficient than individual creates)
                if relationships_to_create:
                    logger.info(f"Batch creating {len(relationships_to_create)} Decision Atom relationships...")
                    batch_created = self.neo4j.batch_create_relationships(relationships_to_create, batch_size=100)
                    summary["edges_created"] += batch_created
                    logger.info(f"Batch created {batch_created} Decision Atom relationships")
                        
            except Exception as e:
                # Never fail on Decision Atom extraction - continue building graph
                logger.warning(f"Error extracting Decision Atoms from document, continuing: {e}")
                decision_atoms = []
            
            # Log summary - note that 0 Decision Atoms is normal and expected for some documents
            logger.info(f"Basic graph building complete: {summary['nodes_created']} nodes, {summary['edges_created']} edges")
            if summary['decision_atoms_created'] == 0:
                logger.info(f"Note: No Decision Atoms extracted - this is normal. Different documents contain different Decision Atoms.")
            
            # NEW: Stage 4.5 - Node Promotion (promote DefinedTerms to Parties, EconomicTerms, etc.)
            # Skip in fast mode to save time (saves ~20-30s with minimal accuracy impact)
            if not FAST_MODE:
                try:
                    logger.info("Starting node promotion stage...")
                    logger.info(f"Calling promote_all_nodes for document_id: {document.id}")
                    promotion_summary = self.node_promotion.promote_all_nodes(
                        document_id=document.id,
                        document_content=document.content
                    )
                    logger.info(f"Node promotion returned: {promotion_summary}")
                    
                    summary["nodes_promoted_to_party"] = promotion_summary.get("promoted_to_party", 0)
                    summary["nodes_promoted_to_economic"] = promotion_summary.get("promoted_to_economic_term", 0)
                    summary["nodes_promoted_to_event"] = promotion_summary.get("promoted_to_event", 0)
                    summary["total_promotions"] = promotion_summary.get("total_promotions", 0)
                    
                    logger.info(f"Node promotion complete: {summary['total_promotions']} promotions " +
                              f"(Party: {summary['nodes_promoted_to_party']}, " +
                              f"Economic: {summary['nodes_promoted_to_economic']}, " +
                              f"Event: {summary['nodes_promoted_to_event']})")
                    
                    # Update extracted nodes collection with promoted nodes
                    if summary['total_promotions'] > 0:
                        # Query newly promoted nodes
                        promoted_query = """
                        MATCH (n)
                        WHERE n.document_id = $document_id 
                          AND n.promoted_from IS NOT NULL
                        RETURN n, labels(n) as node_types
                        """
                        promoted_nodes = self.neo4j.query(promoted_query, {"document_id": document.id})
                        
                        for record in promoted_nodes:
                            node_data = dict(record.get("n", {}))
                            node_types = record.get("node_types", [])
                            all_extracted_nodes.append({
                                "node_type": node_types[0] if node_types else "Unknown",
                                "name": node_data.get("name", "Unknown"),
                                "id": node_data.get("id"),
                                "properties": node_data
                            })
                except Exception as e:
                    logger.warning(f"Node promotion failed (continuing): {e}")
            else:
                logger.info("Skipping node promotion (FAST_MODE enabled)")
                summary["nodes_promoted_to_party"] = 0
                summary["nodes_promoted_to_economic"] = 0
                summary["nodes_promoted_to_event"] = 0
                summary["total_promotions"] = 0
            
            # NEW: Stage 4.6 - Advanced Node Extraction (ContextualConcept, ContractualObject, MetaConcept, Obligation (Ontology), ObligationSet)
            # Skip in fast mode to save time (saves ~60-90s with minimal accuracy impact)
            if not FAST_MODE:
                try:
                    logger.info("Starting advanced node extraction...")
                    
                    # Extract ContextualConcepts (Jurisdiction)
                    contextual_concepts = self.advanced_node_extractor.extract_contextual_concepts(
                        clauses=clauses_list,
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    summary["contextual_concepts_created"] = len(contextual_concepts)
                    
                    # Extract ContractualObjects (Contract, Asset, Share)
                    contractual_objects = self.advanced_node_extractor.extract_contractual_objects(
                        clauses=clauses_list,
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    summary["contractual_objects_created"] = len(contractual_objects)
                    
                    # Create MetaConcepts
                    meta_concepts = self.advanced_node_extractor.create_meta_concepts(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    summary["meta_concepts_created"] = len(meta_concepts)
                    
                    # Extract Obligation (Ontology) nodes
                    obligation_ontology = self.advanced_node_extractor.extract_obligation_ontology_nodes(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    summary["obligation_ontology_created"] = len(obligation_ontology)
                    
                    # Extract ObligationSets
                    obligation_sets = self.advanced_node_extractor.extract_obligation_sets(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    summary["obligation_sets_created"] = len(obligation_sets)
                    
                    logger.info(f"Advanced node extraction complete: " +
                              f"ContextualConcepts={summary['contextual_concepts_created']}, " +
                              f"ContractualObjects={summary['contractual_objects_created']}, " +
                              f"MetaConcepts={summary['meta_concepts_created']}, " +
                              f"ObligationOntology={summary['obligation_ontology_created']}, " +
                              f"ObligationSets={summary['obligation_sets_created']}")
                except Exception as e:
                    logger.warning(f"Advanced node extraction failed (continuing): {e}")
                    import traceback
                    traceback.print_exc()
            else:
                logger.info("Skipping advanced node extraction (FAST_MODE enabled)")
                summary["contextual_concepts_created"] = 0
                summary["contractual_objects_created"] = 0
                summary["meta_concepts_created"] = 0
                summary["obligation_ontology_created"] = 0
                summary["obligation_sets_created"] = 0
            
            # NEW: Stage 4.65 - Critical Node Extraction (extract specific nodes from reference ontology)
            # Skip in fast mode to save time (saves ~10-15s with minimal accuracy impact)
            if not FAST_MODE:
                try:
                    logger.info("Starting critical node extraction...")
                    critical_summary = self.critical_node_extractor.extract_critical_nodes(
                        clauses=clauses_list,
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    summary["critical_nodes_extracted"] = sum(critical_summary.values())
                    
                    logger.info(f"Critical node extraction complete: {summary['critical_nodes_extracted']} nodes")
                except Exception as e:
                    logger.warning(f"Critical node extraction failed (continuing): {e}")
                    import traceback
                    traceback.print_exc()
            else:
                logger.info("Skipping critical node extraction (FAST_MODE enabled)")
                summary["critical_nodes_extracted"] = 0
            
            # NEW: Stage 4.75 - Party Relationship Enhancement (Seller/Buyer specific relationships)
            try:
                if summary.get('nodes_promoted_to_party', 0) > 0:
                    logger.info("Starting party relationship enhancement...")
                    party_rels_summary = self.party_enhancer.enhance_party_relationships(document.id)
                    
                    summary["party_relationships_created"] = party_rels_summary.get("total_created", 0)
                    summary["party_to_obligation"] = party_rels_summary.get("party_to_obligation", 0)
                    summary["party_to_economic"] = party_rels_summary.get("party_to_economic", 0)
                    
                    logger.info(f"Party relationship enhancement complete: {summary['party_relationships_created']} relationships created")
            except Exception as e:
                logger.warning(f"Party relationship enhancement failed (continuing): {e}")
            
            # Note: Relationship creation is handled dynamically by SemanticRelationshipInferencer
            # in the hybrid enhancement stage, which is document-type agnostic and works for
            # all document types (M&A, Venture Capital, Commercial, Employment, etc.)
            
            # NEW: Stage 4.85 - Ontology-Level Obligation Creation (PaymentObligation, TransferObligation)
            # Skip in fast mode to save time (saves ~5-10s with minimal accuracy impact)
            if not FAST_MODE:
                try:
                    if summary.get('obligations_created', 0) > 0:
                        logger.info("Starting ontology-level Obligation creation...")
                        ontology_obl_summary = self.ontology_obligation_creator.create_ontology_obligations(document.id)
                        
                        summary["ontology_obligations_created"] = (
                            (1 if ontology_obl_summary.get("payment_obligation_created") else 0) +
                            (1 if ontology_obl_summary.get("transfer_obligation_created") else 0)
                        )
                        summary["ontology_obligations_linked"] = ontology_obl_summary.get("obligations_linked", 0)
                        
                        logger.info(f"Ontology Obligation creation complete: {summary['ontology_obligations_created']} obligations, " +
                                  f"{summary['ontology_obligations_linked']} instances linked")
                except Exception as e:
                    logger.warning(f"Ontology Obligation creation failed (continuing): {e}")
            else:
                logger.info("Skipping ontology-level Obligation creation (FAST_MODE enabled)")
                summary["ontology_obligations_created"] = 0
                summary["ontology_obligations_linked"] = 0
            
            # NEW: Stage 4.9 - ObligationSet Creation
            # Skip in fast mode to save time (saves ~5-10s with minimal accuracy impact)
            if not FAST_MODE:
                try:
                    if summary.get('obligations_created', 0) > 0:
                        logger.info("Starting ObligationSet creation...")
                        oblset_summary = self.obligation_set_creator.create_obligation_sets(document.id)
                        
                        summary["obligation_sets_created"] = (
                            (1 if oblset_summary.get("seller_obligation_set") else 0) +
                            (1 if oblset_summary.get("buyer_obligation_set") else 0)
                        )
                        summary["obligations_grouped"] = oblset_summary.get("obligations_grouped", 0)
                        
                        logger.info(f"ObligationSet creation complete: {summary['obligation_sets_created']} sets, " +
                                  f"{summary['obligations_grouped']} obligations grouped")
                except Exception as e:
                    logger.warning(f"ObligationSet creation failed (continuing): {e}")
            else:
                logger.info("Skipping ObligationSet creation (FAST_MODE enabled)")
                summary["obligation_sets_created"] = 0
                summary["obligations_grouped"] = 0
            
            # NEW: Stage 5 - Hybrid Enhancement (LLM-based relationship inference and ontology-aware node creation)
            # Skip in fast mode or if disabled via config (saves ~30s with minimal accuracy impact)
            enable_hybrid = ENABLE_HYBRID_ENHANCEMENT and not FAST_MODE
            logger.info(f"Performance config: ENABLE_HYBRID_ENHANCEMENT={ENABLE_HYBRID_ENHANCEMENT}, FAST_MODE={FAST_MODE}, enable_hybrid={enable_hybrid}")
            if enable_hybrid:
                try:
                    logger.info("Starting hybrid enhancement stage...")
                    logger.info(f"Passing {len(all_extracted_nodes)} nodes to hybrid enhancement (Clauses, Terms, Dynamic nodes, DecisionAtoms)")
                    
                    hybrid_summary = self._apply_hybrid_enhancement(
                        document=document,
                        matter_id=matter_id,
                        existing_nodes=all_extracted_nodes,  # Pass ALL extracted nodes, not just DecisionAtoms
                        clauses=clauses_list
                    )
                    
                    # Merge hybrid results into summary
                    summary["hybrid_nodes_created"] = hybrid_summary.get("nodes_created", 0)
                    summary["hybrid_edges_created"] = hybrid_summary.get("edges_created", 0)
                    summary["validation_accuracy"] = hybrid_summary.get("validation_accuracy", 0.0)
                    summary["total_nodes"] = summary["nodes_created"] + summary["hybrid_nodes_created"]
                    summary["total_edges"] = summary["edges_created"] + summary["hybrid_edges_created"]
                    
                    logger.info(f"Hybrid enhancement complete: +{summary['hybrid_nodes_created']} nodes, +{summary['hybrid_edges_created']} relationships")
                    if summary.get("validation_accuracy", 0) > 0:
                        logger.info(f"Validation accuracy: {summary['validation_accuracy']:.2%}")
                except Exception as e:
                    logger.warning(f"Hybrid enhancement failed (continuing with basic graph): {e}")
            else:
                logger.info("Skipping hybrid enhancement (disabled via config or fast mode)")
                summary["hybrid_nodes_created"] = 0
                summary["hybrid_edges_created"] = 0
                summary["total_nodes"] = summary["nodes_created"]
                summary["total_edges"] = summary["edges_created"]
            
            return summary
            
        except Exception as e:
            logger.error(f"Error building graph from document: {e}", exc_info=True)
            return summary
    
    def _prepare_decision_atom_properties(
        self,
        atom: DecisionAtom,
        document_id: str,
        matter_id: Optional[str]
    ) -> Dict[str, Any]:
        """
        Prepare DecisionAtom properties for batch node creation.
        
        Args:
            atom: DecisionAtom object
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Dictionary of node properties
        """
        # Serialize metadata as JSON string for Neo4j storage
        import json
        metadata_str = json.dumps(atom.metadata) if isinstance(atom.metadata, dict) else str(atom.metadata)
        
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
            "document_id": document_id,  # Add document_id for direct querying
            "clause_id": atom.clause_id,
            "tenant_id": atom.tenant_id,
            "created_at": atom.created_at.isoformat() if hasattr(atom.created_at, 'isoformat') else str(atom.created_at),
            "updated_at": atom.updated_at.isoformat() if hasattr(atom.updated_at, 'isoformat') else str(atom.updated_at),
            "metadata": metadata_str  # Store as JSON string
        }
        
        return atom_props
    
    def _create_decision_atom_node(
        self,
        atom: DecisionAtom,
        document_id: str,
        matter_id: Optional[str]
    ) -> Optional[str]:
        """
        Create DecisionAtom node in Neo4j (legacy method - kept for compatibility).
        
        Args:
            atom: DecisionAtom object
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            Node ID if successful, None otherwise
        """
        try:
            atom_props = self._prepare_decision_atom_properties(atom, document_id, matter_id)
            node_id = self.neo4j.create_node(NodeType.DECISION_ATOM, atom_props)
            
            if node_id:
                logger.debug(f"Created DecisionAtom node: {atom.atom_id} ({atom.name} = {atom.value})")
            else:
                logger.warning(f"Failed to create DecisionAtom node: {atom.atom_id} ({atom.name} = {atom.value})")
            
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
        
        IMPROVED: Now filters out malformed terms like "the Buyer shall" and only 
        extracts proper defined terms like "BUYER".
        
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
            # IMPROVED: Only match if term name is primarily capitalized or uppercase
            pattern1 = r'"([A-Z][A-Za-z0-9\s\'\-&]+)"\s+(?:shall\s+)?means?\s+(?:that\s+)?(?:the\s+following:?\s+)?([^\.]{10,})'
            matches1 = re.finditer(pattern1, clause.content, re.IGNORECASE)
            for match in matches1:
                term_name = match.group(1).strip()
                definition = match.group(2).strip() if match.group(2) else None
                
                # FILTER: Only accept if term is proper defined term (not a phrase)
                if self._is_proper_defined_term(term_name) and definition and len(definition) > 20:
                    terms.append({"name": term_name, "definition": definition})
            
            # Pattern 2: ALL_CAPS terms ONLY at start of line (for definitions sections)
            # MUCH MORE RESTRICTIVE: Only match terms that are clearly defined terms
            # Must be at start of line, all caps or title case, 3+ letters, followed by colon
            pattern2 = r'(?:^|\n)([A-Z][A-Z\s\'\-&]{2,45}):\s+([^\n]{20,400})'
            matches2 = re.finditer(pattern2, clause.content, re.MULTILINE)
            for match in matches2:
                term_name = match.group(1).strip()
                definition = match.group(2).strip() if match.group(2) else None
                
                # STRICT FILTER: Must be proper defined term AND have substantial definition
                if (self._is_proper_defined_term(term_name) and 
                    definition and len(definition) > 20 and
                    len(term_name.split()) <= 6):  # Max 6 words for term name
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
    
    def _is_proper_defined_term(self, term_name: str) -> bool:
        """
        Check if a term name is a proper defined term (not a malformed phrase).
        
        Proper defined terms:
        - "BUYER", "SELLERS", "Purchase Price" ✅
        
        Malformed terms to reject:
        - "the Buyer shall", "deliver to the Buyer", "of", "is", "and" ❌
        
        Args:
            term_name: Term name to validate
        
        Returns:
            True if proper defined term, False otherwise
        """
        term_lower = term_name.lower().strip()
        
        # Reject if empty or too long (likely a sentence)
        if not term_name or len(term_name) > 60 or len(term_name) < 2:
            return False
        
        # Reject single-word junk terms (common words, conjunctions, prepositions)
        single_word_rejects = [
            'of', 'in', 'on', 'at', 'to', 'for', 'with', 'from', 'by',
            'is', 'are', 'was', 'were', 'be', 'been', 'being',
            'and', 'or', 'but', 'nor', 'so', 'yet',
            'the', 'a', 'an',
            'shall', 'will', 'must', 'may', 'can', 'should',
            'means', 'including', 'excluding', 'except',
            'that', 'this', 'these', 'those',
            'if', 'as', 'than', 'then', 'when', 'where',
            'provided', 'unless', 'until', 'while',
            'each', 'any', 'all', 'some', 'both',
            'following', 'collectively', 'respectively',
            'such', 'other', 'another', 'certain',
            'facilitating', 'regarding', 'concerning'
        ]
        
        if term_lower in single_word_rejects:
            return False
        
        # Reject if starts with articles, verbs, or prepositions
        reject_prefixes = [
            'the ', 'a ', 'an ', 'and ', 'or ', 'but ',
            'deliver ', 'provide ', 'shall ', 'will ', 'must ',
            'may ', 'can ', 'should ', 'would ', 'could ',
            'to the ', 'from the ', 'by the ', 'with the ',
            'in the ', 'on the ', 'at the ', 'for the ',
            'means ', 'including ', 'except ', 'excluding ',
            'if ', 'as of ', 'as ', 'that ', 'which ',
            'pursuant to ', 'subject to ', 'provided that '
        ]
        
        for prefix in reject_prefixes:
            if term_lower.startswith(prefix):
                return False
        
        # Reject if contains sentence indicators (verbs in middle of phrase)
        reject_phrases = [
            ' shall ', ' will ', ' must ', ' may ', ' can ',
            ' should ', ' would ', ' is ', ' are ', ' was ', ' were ',
            ' has ', ' have ', ' had ', ' does ', ' do ', ' did ',
            ' be instructed ', ' shall be ', ' will be ',
            ' must be ', ' to be ', ' to the '
        ]
        
        for phrase in reject_phrases:
            if phrase in term_lower:
                return False
        
        # Reject if it's mostly lowercase (likely a description, not a defined term)
        word_count = len(term_name.split())
        if word_count > 1:
            # For multi-word terms, check capitalization pattern
            words = term_name.split()
            capitalized_words = sum(1 for w in words if w and w[0].isupper())
            
            # At least 50% of words should be capitalized for multi-word terms
            if capitalized_words < word_count * 0.5:
                return False
        
        # Reject common false positives and stop words
        false_positives = [
            'section', 'article', 'clause', 'paragraph', 'schedule',
            'exhibit', 'annex', 'appendix', 'attachment',
            'as follows', 'as applicable', 'for clarification purposes',
            'in respect of', 'with respect to', 'subject to',
            'but excluding', 'and that includes', 'means in respect of',
            'means each', 'or shall cause', 'provided that',
            'if but only to the extent that'
        ]
        
        if term_lower in false_positives:
            return False
        
        # Reject if term is just a verb or preposition phrase
        if word_count <= 2 and not any(c.isupper() for c in term_name[1:]):  # No capitals after first char
            return False
        
        # Accept if it passes all filters
        return True
    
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
    
    def _apply_hybrid_enhancement(
        self,
        document: Document,
        matter_id: Optional[str],
        existing_nodes: List[Any],
        clauses: List[Clause]
    ) -> Dict[str, Any]:
        """
        Apply hybrid enhancement using LLM-based extraction and validation.
        
        Args:
            document: Document object
            matter_id: Optional matter identifier
            existing_nodes: Already extracted nodes
            clauses: List of extracted clauses
        
        Returns:
            Summary dictionary with hybrid enhancement results
        """
        try:
            # Initialize hybrid builder if not already done
            if not self.hybrid_builder:
                # Try to load reference ontology CSVs if they exist
                import os
                from pathlib import Path
                
                project_root = Path(__file__).parent.parent.parent
                nodes_csv = project_root / "Zephyr_Ontology_Phase1(Nodes).csv"
                edges_csv = project_root / "Zephyr_Ontology_Phase1(Edges).csv"
                
                reference_nodes_csv = str(nodes_csv) if nodes_csv.exists() else None
                reference_edges_csv = str(edges_csv) if edges_csv.exists() else None
                
                self.hybrid_builder = HybridGraphBuilder(
                    llm_service=None,  # Will use default
                    neo4j_client=self.neo4j,
                    reference_nodes_csv=reference_nodes_csv,
                    reference_edges_csv=reference_edges_csv,
                    confidence_threshold=0.85
                )
            
            # Convert existing nodes to dict format
            existing_nodes_dict = []
            for node in existing_nodes:
                node_dict = {}
                
                # Handle different node formats
                if isinstance(node, dict):
                    node_dict = node
                elif hasattr(node, '__dict__'):
                    # Object with attributes
                    if hasattr(node, 'name'):
                        node_dict["name"] = node.name
                    if hasattr(node, 'atom_id'):
                        node_dict["id"] = node.atom_id
                        node_dict["atom_id"] = node.atom_id
                    elif hasattr(node, 'id'):
                        node_dict["id"] = node.id
                    if hasattr(node, 'value'):
                        node_dict["value"] = node.value
                    node_dict["node_type"] = node.__class__.__name__ if not hasattr(node, 'node_type') else getattr(node, 'node_type', "Unknown")
                else:
                    continue
                
                # Ensure we have at least a name and type
                if node_dict.get("name") and node_dict.get("node_type"):
                    existing_nodes_dict.append(node_dict)
            
            # Convert clauses to dict format
            clauses_dict = []
            for clause in clauses:
                clauses_dict.append({
                    "id": clause.id,
                    "title": clause.title,
                    "content": clause.content,
                    "clause_type": clause.clause_type
                })
            
            # Apply hybrid enhancement
            hybrid_summary = self.hybrid_builder.build_graph_with_validation(
                document_id=document.id,
                document_content=document.content,
                existing_nodes=existing_nodes_dict,
                clauses=clauses_dict,
                matter_id=matter_id
            )
            
            return hybrid_summary
            
        except KeyboardInterrupt:
            logger.warning("Hybrid enhancement interrupted by user. Returning partial results.")
            return {
                "nodes_created": 0,
                "edges_created": 0,
                "validation_accuracy": 0.0,
                "error": "interrupted"
            }
        except Exception as e:
            logger.error(f"Error in hybrid enhancement: {e}", exc_info=True)
            logger.warning("Continuing pipeline without hybrid enhancement results.")
            return {
                "nodes_created": 0,
                "edges_created": 0,
                "validation_accuracy": 0.0,
                "error": str(e)
            }

