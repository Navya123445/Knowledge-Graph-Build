"""
Autonomous Graph Builder

Builds Matter Graph from documents autonomously.
Creates nodes and edges for Matter, Document, Clause, and DecisionAtom.
"""

from __future__ import annotations  # Enable postponed evaluation of annotations (must be before other imports)

from typing import List, Dict, Any, Optional, Tuple, TYPE_CHECKING
from services.ontology.neo4j_client import Neo4jClient

# Lazy imports to avoid circular dependency (only for type hints)
if TYPE_CHECKING:
    from services.matter.matter_service import MatterService
    from services.matter.document_service import DocumentService
    from config.schemas import Document, Clause, DecisionAtom

# Runtime imports (needed for actual instantiation)
from services.extraction.decision_atom_extractor import DecisionAtomExtractor
from services.extraction.enhanced_loi_extractor import EnhancedLOIExtractor
from services.extraction.template_extractor import TemplateExtractor
from services.extraction.obligation_extractor import ObligationExtractor
from services.extraction.legal_concept_extractor import LegalConceptExtractor
from services.extraction.advanced_node_extractor import AdvancedNodeExtractor
from services.extraction.critical_node_extractor import CriticalNodeExtractor
from services.extraction.spa_module_extractor import SPAModuleExtractor
from services.extraction.schema_guided_extractor import SchemaGuidedExtractor
from services.ontology.ontology_template import OntologyTemplateManager
from services.ingestion.clause_segmentation import ClauseSegmentationService
from services.ontology.hybrid_graph_builder import HybridGraphBuilder
from services.ontology.node_promotion_service import NodePromotionService
# PartyRelationshipEnhancer merged into GraphEnhancementService
from services.ontology.obligation_creator import ObligationSetCreator, OntologyObligationCreator
from services.ontology.canonical_node_extractor import CanonicalNodeExtractor
from services.ontology.edge_property_inferencer import EdgePropertyInferencer
from services.ontology.graph_enhancement_service import GraphEnhancementService
from services.ontology.draft_graph_service import DraftGraphService, DraftGraph
from services.ontology.graph_merge_service import GraphMergeService
from services.ontology.deterministic_id_service import DeterministicIDService
from services.ontology.party_name_enrichment_service import PartyNameEnrichmentService
from services.extraction.enhanced_spa_parser import EnhancedSPAParser
from services.generation.embedding_service import EmbeddingService
from services.ontology.graph_layers_service import GraphLayersService
from services.ontology.policy_engine import PolicyEngine
from config.ontology_schema import (
    NodeType, EdgeType,
    MatterNode, DocumentNode, ClauseNode, DecisionAtomNode
)
from config.settings import PARALLEL_EXTRACTION, ENABLE_HYBRID_ENHANCEMENT, FAST_MODE, EXTRACTION_MAX_WORKERS, USE_SCHEMA_GUIDED_EXTRACTION
from config.document_type_repository import get_extraction_patterns
from services.extraction.template_extractor import ExtractionPattern, RelationshipPattern, ExtractionMethod
import logging
import uuid
import re
from datetime import datetime
from typing import List, Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
import hashlib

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
        
        # Lazy import to avoid circular dependency
        if matter_service is None:
            from services.matter.matter_service import MatterService
            matter_service = MatterService(neo4j_client=self.neo4j)
        if document_service is None:
            from services.matter.document_service import DocumentService
            document_service = DocumentService(neo4j_client=self.neo4j)
        
        self.matter_service = matter_service
        
        # Draft Graph and Merge services for staging workflow
        self.draft_graph_service = DraftGraphService(neo4j_client=self.neo4j)
        self.deterministic_id_service = DeterministicIDService()
        self.graph_merge_service = GraphMergeService(
            neo4j_client=self.neo4j,
            deterministic_id_service=self.deterministic_id_service
        )
        self.document_service = document_service
        self.decision_atom_extractor = decision_atom_extractor or DecisionAtomExtractor()
        self.enhanced_loi_extractor = EnhancedLOIExtractor(
            llm_service=None,  # Will use default
            decision_atom_extractor=self.decision_atom_extractor
        )
        self.clause_segmentation = clause_segmentation or ClauseSegmentationService()
        self.template_extractor = template_extractor or TemplateExtractor()
        self.template_manager = template_manager or OntologyTemplateManager()
        
        # NEW: Obligation and Legal Concept extractors
        self.obligation_extractor = ObligationExtractor()
        self.legal_concept_extractor = LegalConceptExtractor()
        
        # NEW: Advanced node extractor for missing node types
        self.advanced_node_extractor = AdvancedNodeExtractor(neo4j_client=self.neo4j)
        
        # NEW: SPA module extractor for specialized SPA nodes
        self.spa_module_extractor = SPAModuleExtractor()
        
        # NEW: Schema-guided extractor for few-shot learning
        self.schema_guided_extractor = SchemaGuidedExtractor() if USE_SCHEMA_GUIDED_EXTRACTION else None
        if self.schema_guided_extractor:
            logger.info("Schema-guided extraction enabled - will use learned schemas from reference SPAs")
        else:
            logger.info("Schema-guided extraction disabled - using generic extraction only")
        
        # Hybrid graph builder for enhanced extraction
        self.hybrid_builder = None  # Will be initialized when needed
        
        # Node promotion service for promoting DefinedTerms to specific types
        self.node_promotion = NodePromotionService(neo4j_client=self.neo4j)
        
        # PHASE 2.1: Edge property inferencer for semantic edge properties
        self.edge_property_inferencer = EdgePropertyInferencer()
        
        # Graph enhancement service (includes party relationship enhancement)
        # Must be after edge_property_inferencer is initialized
        self.graph_enhancement = GraphEnhancementService(
            neo4j_client=self.neo4j,
            edge_property_inferencer=self.edge_property_inferencer
        )
        
        # NEW: Party name enrichment service (links actual company names to Seller/Buyer roles)
        self.party_name_enrichment = PartyNameEnrichmentService(
            neo4j_client=self.neo4j
        )
        
        # NEW: Ontology-level obligation creator
        self.ontology_obligation_creator = OntologyObligationCreator(neo4j_client=self.neo4j)
        
        # NEW: ObligationSet creator
        self.obligation_set_creator = ObligationSetCreator(neo4j_client=self.neo4j)
        
        # NEW: Canonical node extractor for reference-aligned ontology
        # Try to load reference ontology CSV from project root
        import os
        from pathlib import Path
        project_root = Path(__file__).parent.parent.parent.parent  # Go up 4 levels to project root
        reference_ontology_csv = project_root / "Zephyr_Ontology_Phase1(Nodes).csv"
        reference_csv_path = str(reference_ontology_csv) if reference_ontology_csv.exists() else None
        self.canonical_extractor = CanonicalNodeExtractor(
            neo4j_client=self.neo4j,
            reference_ontology_csv=reference_csv_path
        )
        
        # NEW: Critical node extractor for reference ontology matching
        # Pass canonical_extractor to enable filtering (must be after canonical_extractor is created)
        self.critical_node_extractor = CriticalNodeExtractor(
            neo4j_client=self.neo4j,
            canonical_extractor=self.canonical_extractor
        )
        
        # Embedding service for vector search
        try:
            self.embedding_service = EmbeddingService()
            logger.info("Embedding service initialized for vector search")
        except Exception as e:
            logger.warning(f"Could not initialize embedding service: {e}. Vector search will be disabled.")
            self.embedding_service = None
        
        # Graph Layers Service for ClauseTemplate and PolicyRule management
        self.graph_layers_service = GraphLayersService(neo4j_client=self.neo4j)
        
        # Policy Engine for automatic policy evaluation
        self.policy_engine = PolicyEngine()
        
        # Clause Template Creator for automatic template generation
        try:
            from services.ontology.clause_template_creator import ClauseTemplateCreator
            self.clause_template_creator = ClauseTemplateCreator(neo4j_client=self.neo4j)
        except ImportError:
            logger.warning("ClauseTemplateCreator not available")
            self.clause_template_creator = None
        
        # Missing Node Extractor for PartyRole, Right, ApprovalConsent, Threshold, Risk
        try:
            from services.ontology.missing_node_extractor import MissingNodeExtractor
            self.missing_node_extractor = MissingNodeExtractor(neo4j_client=self.neo4j)
        except ImportError:
            logger.warning("MissingNodeExtractor not available")
            self.missing_node_extractor = None
        
        # Missing Edge Creator for GOVERNS, APPLIES_TO, SATISFIED_BY, DISCLOSED_IN, etc.
        try:
            from services.ontology.missing_edge_creator import MissingEdgeCreator
            self.missing_edge_creator = MissingEdgeCreator(neo4j_client=self.neo4j)
        except ImportError:
            logger.warning("MissingEdgeCreator not available")
            self.missing_edge_creator = None
        
        # Clause Template Creator for automatic template generation
        from services.ontology.clause_template_creator import ClauseTemplateCreator
        self.clause_template_creator = ClauseTemplateCreator(neo4j_client=self.neo4j)
        
        # Missing Node Extractor for PartyRole, Right, ApprovalConsent, Threshold, Risk
        from services.ontology.missing_node_extractor import MissingNodeExtractor
        self.missing_node_extractor = MissingNodeExtractor(neo4j_client=self.neo4j)
        
        # OPTIMIZATION: Extraction cache for similar clauses (keyed by content hash)
        self._extraction_cache = {}
        self._cache_max_size = 1000  # Limit cache size to prevent memory issues
    
    def build_graph_from_document(
        self,
        document: Document,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        # Initialize filtering statistics at the start of each document build
        # Use thread-safe dictionary for parallel processing
        import threading
        if not hasattr(self, '_filtering_stats_lock'):
            self._filtering_stats_lock = threading.Lock()
        with self._filtering_stats_lock:
            self._filtering_stats = {
                'total_candidates': 0,
                'filtered_not_in_reference': 0,
                'filtered_low_importance': 0,
                'filtered_duplicate_existing': 0,
                'passed_filters': 0
            }
        
        # Check Neo4j transaction log health BEFORE starting
        is_healthy, error_msg = self.neo4j.check_transaction_log_health()
        if not is_healthy:
            logger.error("=" * 80)
            logger.error("🔴 NEO4J TRANSACTION LOG ERROR DETECTED")
            logger.error("=" * 80)
            logger.error(error_msg)
            logger.error("=" * 80)
            logger.error("Pipeline cannot continue. Please fix Neo4j database before retrying.")
            return {
                "error": "Neo4j transaction log error",
                "error_message": error_msg,
                "nodes_created": 0,
                "edges_created": 0,
                "decision_atoms": 0
            }
        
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
        
        # CRITICAL: Check FAST_MODE from environment and log explicitly
        import os
        fast_mode_env = os.getenv('FAST_MODE', 'false').lower()
        fast_mode_actual = fast_mode_env == 'true'
        
        logger.info(f"Performance settings: FAST_MODE={fast_mode_actual} (env='{fast_mode_env}'), ENABLE_HYBRID_ENHANCEMENT={ENABLE_HYBRID_ENHANCEMENT}, PARALLEL_EXTRACTION={PARALLEL_EXTRACTION}")
        
        # CRITICAL: Log FAST_MODE status explicitly with source
        if FAST_MODE or fast_mode_actual:
            logger.warning("⚠️  FAST_MODE is ENABLED - Canonical node extraction will be SKIPPED")
            logger.warning("⚠️  This means: No duplicate merging, no reference node creation, instance-level nodes only")
            logger.warning(f"⚠️  FAST_MODE source: env='{fast_mode_env}', config={FAST_MODE}")
            logger.warning("⚠️  To enable canonical extraction, set FAST_MODE=false in .env or environment")
        else:
            logger.info("✅ FAST_MODE is DISABLED - Canonical node extraction will RUN")
            logger.info("✅ This means: Duplicate merging enabled, reference nodes will be created")
        
        summary = {
            "nodes_created": 0,
            "edges_created": 0,
            "matter_id": matter_id,
            "document_id": document.id,
            "clauses_created": 0,
            "decision_atoms_created": 0,
            "node_count_by_step": {},  # Track node count at each step
            "draft_graph_nodes": 0,
            "draft_graph_edges": 0,
            "committed_to_matter_graph": False
        }
        
        # Create Draft Graph for staging (if enabled via feature flag)
        use_draft_graph = os.getenv('USE_DRAFT_GRAPH', 'false').lower() == 'true'
        draft_graph = None
        if use_draft_graph:
            draft_graph = self.draft_graph_service.create_draft_graph(
                document_id=document.id,
                matter_id=matter_id,
                metadata={"source": "graph_builder", "document_title": document.title}
            )
            logger.info(f"Created Draft Graph for document: {document.id} (Draft Graph workflow enabled)")
        else:
            logger.debug("Draft Graph workflow disabled - writing directly to Matter Graph")
        
        # Helper to get current node count
        def get_node_count():
            try:
                query = "MATCH (n) WHERE n.document_id = $document_id RETURN count(n) as count"
                result = self.neo4j.query(query, {"document_id": document.id})
                return result[0]["count"] if result else 0
            except:
                return 0
        
        # Initial node count
        initial_count = get_node_count()
        summary["node_count_by_step"]["initial"] = initial_count
        logger.info(f"📊 STEP 0: Initial node count: {initial_count}")
        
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
            
            # Load document-specific extraction patterns from repository
            document_title = getattr(document, 'title', None) or document.metadata.get('title')
            extraction_patterns = get_extraction_patterns(
                document_title=document_title,
                document_type=document_type
            )
            
            # Store document_title and document_type for use in extraction methods
            self._current_document_title = document_title
            self._current_document_type = document_type
            
            if extraction_patterns:
                logger.info(f"Loading document-specific extraction patterns for {document_type}")
                # Load node patterns
                if "node_patterns" in extraction_patterns:
                    for pattern_dict in extraction_patterns["node_patterns"]:
                        try:
                            pattern = ExtractionPattern(
                                pattern_id=pattern_dict.get("pattern_id", ""),
                                name=pattern_dict.get("name", ""),
                                node_type=pattern_dict.get("node_type", ""),
                                method=ExtractionMethod(pattern_dict.get("method", "regex")),
                                pattern=pattern_dict.get("pattern"),
                                confidence_threshold=pattern_dict.get("confidence_threshold", 0.7),
                                properties=pattern_dict.get("properties", {}),
                                metadata=pattern_dict.get("metadata", {})
                            )
                            self.template_extractor.add_node_pattern(pattern)
                            logger.debug(f"Loaded node pattern: {pattern.pattern_id}")
                        except Exception as e:
                            logger.warning(f"Failed to load node pattern {pattern_dict.get('pattern_id')}: {e}")
                
                # Load relationship patterns
                if "relationship_patterns" in extraction_patterns:
                    for pattern_dict in extraction_patterns["relationship_patterns"]:
                        try:
                            pattern = RelationshipPattern(
                                pattern_id=pattern_dict.get("pattern_id", ""),
                                name=pattern_dict.get("name", ""),
                                edge_type=pattern_dict.get("edge_type", ""),
                                source_node_type=pattern_dict.get("source_node_type", ""),
                                target_node_type=pattern_dict.get("target_node_type", ""),
                                method=ExtractionMethod(pattern_dict.get("method", "regex")),
                                pattern=pattern_dict.get("pattern"),
                                confidence_threshold=pattern_dict.get("confidence_threshold", 0.7),
                                properties=pattern_dict.get("properties", {}),
                                metadata=pattern_dict.get("metadata", {})
                            )
                            self.template_extractor.add_relationship_pattern(pattern)
                            logger.debug(f"Loaded relationship pattern: {pattern.pattern_id}")
                        except Exception as e:
                            logger.warning(f"Failed to load relationship pattern {pattern_dict.get('pattern_id')}: {e}")
            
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
            
            # Track node count after clause extraction
            after_clause_extraction = get_node_count()
            summary["node_count_by_step"]["after_clause_extraction"] = after_clause_extraction
            logger.info(f"📊 STEP 1: After clause extraction: {after_clause_extraction} nodes (+{after_clause_extraction - initial_count})")
            
            # PRIORITIZE: Sort clauses to process definitions section (Clause 1.1) first
            # This ensures all DefinedTerms are extracted before other clauses reference them
            def clause_priority(clause):
                """Prioritize definitions clause (1.1) and numbered clauses"""
                title_lower = (clause.title or "").lower()
                # Check if it's a definitions clause
                if "1.1" in clause.title or "definition" in title_lower or "definitions" in title_lower:
                    return (0, clause.title)  # Highest priority
                # Then prioritize numbered clauses
                if clause.title and clause.title[0].isdigit():
                    return (1, clause.title)
                return (2, clause.title)
            
            clauses = sorted(clauses, key=clause_priority)
            logger.info(f"Prioritized clauses - processing definitions section first")
            
            # Step 3.4: Schema-guided extraction (if enabled and schema available)
            schema_extraction_results = None
            if self.schema_guided_extractor and USE_SCHEMA_GUIDED_EXTRACTION:
                try:
                    logger.info("Running schema-guided extraction...")
                    # Schema is for extracting from LOI documents (maps LOI → SPA entities)
                    # Use document_type if available, otherwise default to "LOI"
                    extraction_document_type = document_type or "LOI"
                    schema_extraction_results = self.schema_guided_extractor.extract_with_schema(
                        document_content=document.content,
                        document_type=extraction_document_type
                    )
                    
                    if schema_extraction_results and schema_extraction_results.get("extraction_method") == "schema_guided":
                        logger.info(f"✓ Schema-guided extraction completed: {len(schema_extraction_results.get('entities', {}))} entities extracted")
                        logger.info(f"  Schema version: {schema_extraction_results.get('schema_version')}")
                        
                        # Create nodes from schema-extracted entities
                        schema_nodes_created = self._create_nodes_from_schema_extraction(
                            schema_results=schema_extraction_results,
                            document_id=document.id,
                            matter_id=matter_id,
                            tenant_id=document.tenant_id,
                            document_type=document_type
                        )
                        summary["schema_extraction"] = {
                            "entities_extracted": len(schema_extraction_results.get('entities', {})),
                            "nodes_created": schema_nodes_created,
                            "schema_version": schema_extraction_results.get('schema_version'),
                            "extraction_method": "schema_guided"
                        }
                        logger.info(f"Created {schema_nodes_created} nodes from schema-guided extraction")
                    else:
                        logger.info("Schema-guided extraction fell back to generic extraction (schema not available)")
                except Exception as e:
                    logger.warning(f"Schema-guided extraction failed (continuing with generic extraction): {e}")
                    import traceback
                    traceback.print_exc()
            
            # Step 3.5: Enhanced document structure extraction (for all document types)
            # Extract all definitions, schedules, warranties, economic terms, conditions
            # Works for both LOI and SPA documents (generic, not hardcoded)
            try:
                logger.info(f"Running enhanced document structure extraction for {document_type or 'unknown'} document...")
                doc_parser = EnhancedSPAParser(document.content, document_type=document_type)
                parsed_data = doc_parser.parse_all()
                
                # Create nodes for all extracted components
                enhanced_nodes_created = self._create_nodes_from_document_parsing(
                    parsed_data=parsed_data,
                    document_id=document.id,
                    matter_id=matter_id,
                    tenant_id=document.tenant_id
                )
                
                summary["enhanced_document_extraction"] = {
                    "definitions_extracted": len(parsed_data.get('definitions', [])),
                    "schedules_extracted": len(parsed_data.get('schedules', [])),
                    "warranties_extracted": len(parsed_data.get('warranties', [])),
                    "economic_terms_extracted": len(parsed_data.get('economic_terms', [])),
                    "conditions_extracted": len(parsed_data.get('conditions', [])),
                    "nodes_created": enhanced_nodes_created,
                    "document_type": parsed_data.get('document_type', document_type)
                }
                logger.info(f"Enhanced document extraction complete: {enhanced_nodes_created} nodes created "
                          f"({parsed_data.get('definitions_extracted', 0)} definitions, "
                          f"{parsed_data.get('schedules_extracted', 0)} schedules, "
                          f"{parsed_data.get('warranties_extracted', 0)} warranties, "
                          f"{parsed_data.get('economic_terms_extracted', 0)} economic terms, "
                          f"{parsed_data.get('conditions_extracted', 0)} conditions)")
            except Exception as e:
                logger.warning(f"Enhanced document extraction failed (continuing): {e}")
                import traceback
                traceback.print_exc()
            
            # Step 4: Create Clause nodes and extract Decision Atoms
            clause_nodes = []
            all_decision_atoms = []
            all_extracted_nodes = []  # NEW: Collect ALL extracted nodes for hybrid enhancement
            clauses_list = []  # Store clauses for hybrid enhancement
            
            # OPTIMIZATION: Collect all nodes and relationships for batch creation
            nodes_to_create = []  # Collect all nodes for batch creation
            relationships_to_create = []  # Collect all relationships for batch creation
            embedding_tasks = []  # Collect embedding generation tasks
            
            # OPTIMIZATION: Calculate dynamic batch size based on document size
            num_clauses = len(clauses)
            batch_size = 100 if num_clauses < 100 else (200 if num_clauses < 200 else 500)
            logger.info(f"Using dynamic batch size: {batch_size} (document has {num_clauses} clauses)")
            
            # OPTIMIZATION: Determine if we should use parallel processing
            # Use parallel for documents with 10+ clauses
            use_parallel = PARALLEL_EXTRACTION and num_clauses >= 10
            max_workers = EXTRACTION_MAX_WORKERS if use_parallel else 1
            
            if use_parallel:
                logger.info(f"Using parallel clause processing ({max_workers} workers) for {num_clauses} clauses")
                # Process clauses in parallel
                clause_results = self._process_clauses_parallel(
                    clauses=clauses,
                    document=document,
                    matter_id=matter_id,
                    document_type=document_type,  # Use document_type from metadata (already extracted above)
                    max_workers=max_workers
                )
                
                # Aggregate results
                for result in clause_results:
                    if result:
                        clause_nodes.append(result.get('clause'))
                        clauses_list.append(result.get('clause'))
                        nodes_to_create.extend(result.get('nodes', []))
                        relationships_to_create.extend(result.get('relationships', []))
                        all_extracted_nodes.extend(result.get('extracted_nodes', []))
                        embedding_tasks.extend(result.get('embedding_tasks', []))
                        # Update summary counts
                        if 'obligations_count' in result:
                            summary["obligations_created"] = summary.get("obligations_created", 0) + result['obligations_count']
                        if 'legal_concepts_count' in result:
                            summary["legal_concepts_created"] = summary.get("legal_concepts_created", 0) + result['legal_concepts_count']
                        # Count DefinedTerms from nodes list
                        defined_term_count = sum(1 for n in result.get('nodes', []) 
                                                if n.get('node_type') == NodeType.DEFINED_TERM)
                        if defined_term_count > 0:
                            summary["defined_terms_created"] = summary.get("defined_terms_created", 0) + defined_term_count
            else:
                # Sequential processing (original behavior for small documents)
                logger.info(f"Using sequential processing for {num_clauses} clauses")
                for clause in clauses:
                    clauses_list.append(clause)
                    # Create Clause node in Neo4j
                    clause_content = clause.content[:5000]  # Limit content length for storage
                    clause_props = {
                        "id": clause.id,
                        "clause_id": clause.id,
                        "title": clause.title,
                        "clause_type": clause.clause_type,
                        "content": clause_content,
                        "description": f"{clause.title}\n\n{clause_content[:2000]}{'...' if len(clause.content) > 2000 else ''}",  # Description with content preview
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
                    # PHASE 2.1: Add semantic edge properties
                    edge_props = self.edge_property_inferencer.infer_all_properties(
                        edge_type=EdgeType.DOCUMENT_HAS_CLAUSE,
                        source_node_type=NodeType.DOCUMENT,
                        target_node_type=NodeType.CLAUSE
                    )
                    relationships_to_create.append({
                        "source_id": document.id,
                        "target_id": clause.id,
                        "edge_type": EdgeType.DOCUMENT_HAS_CLAUSE,
                        "source_label": NodeType.DOCUMENT,
                        "target_label": NodeType.CLAUSE,
                        "properties": edge_props  # Include semantic properties
                    })
                    
                    # OPTIMIZATION: Collect embedding tasks for batch/parallel processing
                    if self.embedding_service:
                        embedding_text = f"{clause.title}\n{clause.content[:2000]}"
                        embedding_tasks.append({
                            "clause_id": clause.id,
                            "text": embedding_text
                        })
                    
                    # OPTIMIZATION: Use cached extraction methods for better performance
                    # Extract DefinedTerms from clause and create nodes in Neo4j
                    try:
                        terms = self._extract_terms_from_clause_cached(clause)
                        logger.debug(f"🔍 Extracted {len(terms) if terms else 0} DefinedTerm candidates from clause {clause.id}")
                        if terms:
                            for term in terms:
                                term_name = term.get('name', '').strip()
                                definition = term.get('definition', '').strip()
                                
                                if not term_name:
                                    logger.debug(f"⏭️ Skipped DefinedTerm - empty name from clause {clause.id}")
                                    continue
                                
                                # Validate name is not just whitespace or too short
                                if len(term_name) < 2:
                                    logger.debug(f"⏭️ Skipped DefinedTerm '{term_name}' - name too short")
                                    continue
                                
                                # Apply filtering before creating DefinedTerm
                                doc_type_1 = document.metadata.get("classified_type") or ""
                                doc_type_2 = document.metadata.get("document_type") or ""
                                # Safe None checks before calling .lower()
                                doc_type_1 = doc_type_1 if doc_type_1 is not None else ""
                                doc_type_2 = doc_type_2 if doc_type_2 is not None else ""
                                document_type = (doc_type_1.lower() if doc_type_1 else "") or (doc_type_2.lower() if doc_type_2 else "")
                                should_create, canonical_name = self._should_create_ontology_node(
                                    node_name=term_name,
                                    node_type=NodeType.DEFINED_TERM,
                                    document_id=document.id,
                                    matter_id=matter_id,
                                    document_type=document_type
                                )
                                
                                if not should_create:
                                    logger.debug(f"⏭️ Skipped DefinedTerm '{term_name}' - filtered by reference ontology")
                                    continue  # Skip this DefinedTerm
                                
                                # Log when node passes filtering (for verification)
                                if should_create:
                                    logger.debug(f"✅ DefinedTerm '{term_name}' -> '{canonical_name}' passed filtering")
                                
                                # Use canonical name if different
                                if canonical_name and canonical_name != term_name:
                                    term_name = canonical_name
                                
                                # Prepare DefinedTerm properties (with ID for relationships)
                                term_id = term.get("id", str(uuid.uuid4()))
                                
                                # PHASE 1.4: Enhanced evidence tracking
                                evidence_text = definition[:500] if definition else ""
                                evidence_first_10, evidence_last_5 = self._format_evidence_text(evidence_text)
                                referential_usage_count = self._count_references_in_document(term_name, document.content)
                                
                                term_props = {
                                    "id": term_id,
                                    "name": term_name,
                                    "definition": definition,
                                    "definition_source_clause": clause.id,
                                    "page_number": clause.start_page if hasattr(clause, 'start_page') and clause.start_page else None,
                                    "evidence_text": evidence_text,
                                    "evidence_text_first_10_words": evidence_first_10,
                                    "evidence_text_last_5_words": evidence_last_5,
                                    "referential_usage_count": referential_usage_count,
                                    "critical_importance": self._classify_importance(term_name, referential_usage_count),
                                    "extraction_method": "explicit",
                                    "document_id": document.id,
                                    "matter_id": matter_id,
                                    "tenant_id": document.tenant_id,
                                    "created_at": datetime.now().isoformat(),
                                    "updated_at": datetime.now().isoformat()
                                }
                                
                                # Add canonical properties if matched reference ontology
                                if canonical_name:
                                    term_props["canonical_name"] = canonical_name
                                    term_props["is_canonical"] = True
                                
                                # OPTIMIZATION: Collect for batch creation instead of creating individually
                                nodes_to_create.append({
                                    "node_type": NodeType.DEFINED_TERM,
                                    "properties": term_props,
                                    "label": None
                                })
                                
                                summary["defined_terms_created"] = summary.get("defined_terms_created", 0) + 1
                                
                                # Add to extracted nodes for tracking
                                all_extracted_nodes.append({
                                    "node_type": "DefinedTerm",
                                    "name": term_name,
                                    "id": term_id,
                                    "properties": term_props
                                })
                                
                                # Collect relationship for batch creation (DEFINED_IN: DefinedTerm -> Clause)
                                # PHASE 2.1: Add semantic edge properties
                                edge_props = self.edge_property_inferencer.infer_all_properties(
                                    edge_type=EdgeType.DEFINED_IN,
                                    source_node_type=NodeType.DEFINED_TERM,
                                    target_node_type=NodeType.CLAUSE
                                )
                                relationships_to_create.append({
                                    "source_id": term_id,
                                    "target_id": clause.id,
                                    "edge_type": EdgeType.DEFINED_IN,
                                    "source_label": NodeType.DEFINED_TERM,
                                    "target_label": NodeType.CLAUSE,
                                    "properties": edge_props  # Include semantic properties
                                })
                                
                                logger.debug(f"✅ Collected DefinedTerm for batch: {term_name[:50]}")
                            if terms:
                                logger.info(f"Extracted {len(terms)} DefinedTerms from clause {clause.id}: {[t.get('name') for t in terms]}")
                            else:
                                logger.debug(f"No DefinedTerms extracted from clause {clause.id}")
                    except Exception as e:
                        # Never fail on term extraction - continue
                        logger.warning(f"Error extracting DefinedTerms from clause {clause.id}, continuing: {e}")
                    
                    # Dynamic node extraction using template extractor (with caching)
                    try:
                        # Get document_type from metadata (not from document.document_type attribute)
                        doc_type_1 = document.metadata.get("classified_type") or ""
                        doc_type_2 = document.metadata.get("document_type") or ""
                        doc_type_1 = doc_type_1 if doc_type_1 is not None else ""
                        doc_type_2 = doc_type_2 if doc_type_2 is not None else ""
                        extraction_doc_type = (doc_type_1.lower() if doc_type_1 else "") or (doc_type_2.lower() if doc_type_2 else "") or None
                        
                        dynamic_nodes = self._extract_dynamic_nodes_from_clause_cached(
                            clause=clause,
                            document=document,
                            document_type=extraction_doc_type
                        )
                        if dynamic_nodes:
                            # Use the same document_type we extracted above (reuse extraction_doc_type)
                            created_count = self._create_dynamic_nodes(
                                nodes=dynamic_nodes,
                                clause_id=clause.id,
                                document_id=document.id,
                                summary=summary,
                                matter_id=matter_id,
                                document_type=extraction_doc_type
                            )
                            
                            # NEW: Add dynamic nodes to extracted nodes collection and create relationships
                            for dyn_node in dynamic_nodes:
                                node_type_str = dyn_node.get("node_type", "Concept")
                                node_name = dyn_node.get("extract_name") or dyn_node.get("name") or "Unknown"
                                node_id = dyn_node.get("id")
                                
                                all_extracted_nodes.append({
                                    "node_type": node_type_str,
                                    "name": node_name,
                                    "id": node_id,
                                    "clause_id": clause.id,
                                    "properties": dyn_node
                                })
                                
                                # Create appropriate relationships based on node type
                                if node_type_str == "Qualifier":
                                    # Create QUALIFIES relationship (Qualifier -> Clause)
                                    relationships_to_create.append({
                                        "source_id": node_name,
                                        "target_id": clause.id,
                                        "edge_type": EdgeType.QUALIFIES,
                                        "source_label": NodeType.QUALIFIER,
                                        "target_label": NodeType.CLAUSE,
                                        "properties": {}
                                    })
                                    summary["qualifiers_created"] = summary.get("qualifiers_created", 0) + 1
                                elif node_type_str == "TimingConcept":
                                    # Create SET_BY relationship (TimingConcept -> Clause)
                                    relationships_to_create.append({
                                        "source_id": node_name,
                                        "target_id": clause.id,
                                        "edge_type": EdgeType.SET_BY,
                                        "source_label": NodeType.TIMING_CONCEPT,
                                        "target_label": NodeType.CLAUSE,
                                        "properties": {}
                                    })
                                    summary["timing_concepts_created"] = summary.get("timing_concepts_created", 0) + 1
                                elif node_type_str == "EconomicTerm":
                                    # Create REFERENCED_IN relationship
                                    relationships_to_create.append({
                                        "source_id": node_name,
                                        "target_id": clause.id,
                                        "edge_type": EdgeType.REFERENCED_IN,
                                        "source_label": NodeType.ECONOMIC_TERM,
                                        "target_label": NodeType.CLAUSE,
                                        "properties": {}
                                    })
                            
                            logger.debug(f"Created {created_count} dynamic nodes from clause {clause.id}")
                    except Exception as e:
                        # Never fail on dynamic extraction - continue
                        logger.warning(f"Error extracting dynamic nodes from clause {clause.id}, continuing: {e}")
                    
                    # Decision Atoms will be extracted in Step 5 using two-phase approach
                    # (comprehensive extraction, then template-based filtering)
                    
                    # NEW: Extract Obligations from clause (with caching)
                    logger.debug(f"Extracting Obligations from clause: {clause.id}")
                    try:
                        obligations = self._extract_obligations_cached(
                            clause=clause,
                            document_id=document.id,
                            matter_id=matter_id
                        )
                        logger.debug(f"🔍 Extracted {len(obligations) if obligations else 0} Obligation candidates from clause {clause.id}")
                        
                        for obligation in obligations:
                            # Apply filtering before adding to batch
                            obligation_name = obligation.get("name", "").strip()
                            if not obligation_name:
                                logger.debug(f"⏭️ Skipped Obligation - empty name from clause {clause.id}")
                                continue  # Skip obligations without names
                            
                            # Validate name is not just whitespace or too short
                            if len(obligation_name) < 2:
                                logger.debug(f"⏭️ Skipped Obligation '{obligation_name}' - name too short")
                                continue
                            
                            doc_type_1 = document.metadata.get("classified_type") or ""
                            doc_type_2 = document.metadata.get("document_type") or ""
                            # Safe None checks before calling .lower()
                            doc_type_1 = doc_type_1 if doc_type_1 is not None else ""
                            doc_type_2 = doc_type_2 if doc_type_2 is not None else ""
                            document_type = (doc_type_1.lower() if doc_type_1 else "") or (doc_type_2.lower() if doc_type_2 else "")
                            should_create, canonical_name = self._should_create_ontology_node(
                                node_name=obligation_name,
                                node_type=NodeType.OBLIGATION,
                                document_id=document.id,
                                matter_id=matter_id,
                                node_props=obligation,
                                document_type=document_type
                            )
                            
                            if not should_create:
                                logger.debug(f"⏭️ Skipped Obligation '{obligation_name}' - filtered by reference ontology")
                                continue  # Skip this obligation
                            
                            # Log when node passes filtering (for verification)
                            if should_create:
                                logger.debug(f"✅ Obligation '{obligation_name}' -> '{canonical_name}' passed filtering")
                            
                            # Update obligation with canonical name
                            if canonical_name and canonical_name != obligation_name:
                                obligation["name"] = canonical_name
                                obligation["canonical_name"] = canonical_name
                                obligation["is_canonical"] = True
                            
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
                    
                    # NEW: Extract Legal Concepts from clause (with caching)
                    logger.debug(f"Extracting Legal Concepts from clause: {clause.id}")
                    try:
                        legal_concepts = self._extract_legal_concepts_cached(
                            clause=clause,
                            document_id=document.id,
                            matter_id=matter_id
                        )
                        logger.debug(f"🔍 Extracted {len(legal_concepts) if legal_concepts else 0} LegalConcept candidates from clause {clause.id}")
                        
                        for concept in legal_concepts:
                            # Apply filtering before adding to batch
                            concept_name = concept.get("name", "").strip()
                            if not concept_name:
                                logger.debug(f"⏭️ Skipped LegalConcept - empty name from clause {clause.id}")
                                continue  # Skip concepts without names
                            
                            # Validate name is not just whitespace or too short
                            if len(concept_name) < 2:
                                logger.debug(f"⏭️ Skipped LegalConcept '{concept_name}' - name too short")
                                continue
                            
                            doc_type_1 = document.metadata.get("classified_type") or ""
                            doc_type_2 = document.metadata.get("document_type") or ""
                            # Safe None checks before calling .lower()
                            doc_type_1 = doc_type_1 if doc_type_1 is not None else ""
                            doc_type_2 = doc_type_2 if doc_type_2 is not None else ""
                            document_type = (doc_type_1.lower() if doc_type_1 else "") or (doc_type_2.lower() if doc_type_2 else "")
                            should_create, canonical_name = self._should_create_ontology_node(
                                node_name=concept_name,
                                node_type=NodeType.LEGAL_CONCEPT,
                                document_id=document.id,
                                matter_id=matter_id,
                                node_props=concept,
                                document_type=document_type
                            )
                            
                            if not should_create:
                                logger.debug(f"⏭️ Skipped LegalConcept '{concept_name}' - filtered by reference ontology")
                                continue  # Skip this legal concept
                            
                            # Log when node passes filtering (for verification)
                            if should_create:
                                logger.debug(f"✅ LegalConcept '{concept_name}' -> '{canonical_name}' passed filtering")
                            
                            # Update concept with canonical name
                            if canonical_name and canonical_name != concept_name:
                                concept["name"] = canonical_name
                                concept["canonical_name"] = canonical_name
                                concept["is_canonical"] = True
                            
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
            
            # ENHANCED: Document-wide LegalConcept extraction (for implicit concepts like MAE)
            # This catches concepts that might be referenced but not explicitly defined
            if not FAST_MODE:
                try:
                    logger.info("Performing document-wide LegalConcept extraction for implicit concepts...")
                    document_concepts = self.legal_concept_extractor.extract_from_document(
                        document_content=document.content,
                        clauses=clauses,
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    
                    # Add document-wide concepts that weren't found in clause-level extraction
                    seen_concept_names = {c.get("name") for c in all_extracted_nodes if c.get("node_type") == "LegalConcept"}
                    for concept in document_concepts:
                        concept_name = concept.get("name", "").strip()
                        if not concept_name or concept_name in seen_concept_names:
                            if not concept_name:
                                logger.debug(f"⏭️ Skipped document-wide LegalConcept - empty name")
                            continue
                        
                        # Validate name is not just whitespace or too short
                        if len(concept_name) < 2:
                            logger.debug(f"⏭️ Skipped document-wide LegalConcept '{concept_name}' - name too short")
                            continue
                        
                        # Apply filtering before adding to batch
                        doc_type_1 = document.metadata.get("classified_type") or ""
                        doc_type_2 = document.metadata.get("document_type") or ""
                        # Safe None checks before calling .lower()
                        doc_type_1 = doc_type_1 if doc_type_1 is not None else ""
                        doc_type_2 = doc_type_2 if doc_type_2 is not None else ""
                        document_type = (doc_type_1.lower() if doc_type_1 else "") or (doc_type_2.lower() if doc_type_2 else "")
                        should_create, canonical_name = self._should_create_ontology_node(
                            node_name=concept_name,
                            node_type=NodeType.LEGAL_CONCEPT,
                            document_id=document.id,
                            matter_id=matter_id,
                            node_props=concept,
                            document_type=document_type
                        )
                        
                        if not should_create:
                            continue  # Skip this document-wide legal concept
                        
                        # Update concept with canonical name
                        if canonical_name and canonical_name != concept_name:
                            concept["name"] = canonical_name
                            concept["canonical_name"] = canonical_name
                            concept["is_canonical"] = True
                            concept_name = canonical_name
                        
                        nodes_to_create.append({
                            "node_type": NodeType.LEGAL_CONCEPT,
                            "properties": concept,
                            "label": None
                        })
                        all_extracted_nodes.append({
                            "node_type": "LegalConcept",
                            "name": concept_name,
                            "id": concept.get("id"),
                            "properties": concept
                        })
                        summary["legal_concepts_created"] = summary.get("legal_concepts_created", 0) + 1
                        logger.debug(f"Added document-wide LegalConcept: {concept_name}")
                    
                    if document_concepts:
                        logger.info(f"Document-wide extraction found {len(document_concepts)} LegalConcepts")
                except Exception as e:
                    logger.warning(f"Document-wide LegalConcept extraction failed (continuing): {e}")
            
            # OPTIMIZATION: Batch create all collected nodes and relationships (using dynamic batch size)
            # CRITICAL: Always log filtering statistics, even if nodes_to_create is empty
            logger.info("=" * 80)
            logger.info("📊 PRE-BATCH FILTERING STATISTICS CHECK")
            logger.info("=" * 80)
            if not hasattr(self, '_filtering_stats'):
                logger.error("❌ CRITICAL: _filtering_stats not initialized! Filtering may not be working!")
                logger.error("❌ Initializing empty stats for debugging...")
                import threading
                if not hasattr(self, '_filtering_stats_lock'):
                    self._filtering_stats_lock = threading.Lock()
                with self._filtering_stats_lock:
                    self._filtering_stats = {
                        'total_candidates': 0,
                        'filtered_not_in_reference': 0,
                        'filtered_low_importance': 0,
                        'filtered_duplicate_existing': 0,
                        'passed_filters': 0
                    }
            
            stats = self._filtering_stats
            total_candidates = stats.get('total_candidates', 0)
            total_filtered = (stats.get('filtered_not_in_reference', 0) + 
                            stats.get('filtered_low_importance', 0) + 
                            stats.get('filtered_duplicate_existing', 0))
            passed = stats.get('passed_filters', 0)
            logger.info(f"   - Total candidates evaluated: {total_candidates}")
            logger.info(f"   - Passed filters: {passed}")
            logger.info(f"   - Filtered (not in reference): {stats.get('filtered_not_in_reference', 0)}")
            logger.info(f"   - Filtered (low importance): {stats.get('filtered_low_importance', 0)}")
            logger.info(f"   - Filtered (duplicate existing): {stats.get('filtered_duplicate_existing', 0)}")
            logger.info(f"   - Total filtered: {total_filtered}")
            logger.info(f"   - Nodes in batch queue: {len(nodes_to_create)}")
            if total_candidates == 0:
                logger.error(f"   ❌ CRITICAL: 0 candidates evaluated but {len(nodes_to_create)} nodes in batch!")
                logger.error(f"   ❌ This means filtering is NOT being called!")
            logger.info("=" * 80)
            
            if nodes_to_create:
                # Count different node types for logging
                clause_count = len([n for n in nodes_to_create if n["node_type"] == NodeType.CLAUSE])
                defined_term_count = len([n for n in nodes_to_create if n["node_type"] == NodeType.DEFINED_TERM])
                obligation_count = len([n for n in nodes_to_create if n["node_type"] == NodeType.OBLIGATION])
                legal_concept_count = len([n for n in nodes_to_create if n["node_type"] == NodeType.LEGAL_CONCEPT])
                
                # Count ontology nodes (non-structural)
                ontology_count = len([n for n in nodes_to_create if n["node_type"] not in [NodeType.CLAUSE, NodeType.DECISION_ATOM, NodeType.DOCUMENT, NodeType.MATTER]])
                
                logger.info(f"📊 Batch creating {len(nodes_to_create)} nodes (after filtering): "
                          f"Clauses={clause_count}, DefinedTerms={defined_term_count}, "
                          f"Obligations={obligation_count}, LegalConcepts={legal_concept_count}, "
                          f"Ontology nodes={ontology_count}")
                
                # Verify statistics match batch size
                ontology_nodes_in_batch = ontology_count
                if total_candidates == 0 and ontology_nodes_in_batch > 0:
                    logger.error(f"   ❌ CRITICAL: {ontology_nodes_in_batch} ontology nodes in batch but 0 candidates evaluated!")
                    logger.error(f"   ❌ This indicates filtering is NOT being applied to most nodes!")
                    logger.error(f"   ❌ CHECK: Are nodes being created through parallel extraction path?")
                elif total_candidates > 0:
                    filter_rate = (total_filtered / total_candidates) * 100 if total_candidates > 0 else 0
                    pass_rate = (passed / total_candidates) * 100 if total_candidates > 0 else 0
                    logger.info(f"   - Filter rate: {filter_rate:.1f}%")
                    logger.info(f"   - Pass rate: {pass_rate:.1f}%")
                    if passed != ontology_nodes_in_batch:
                        logger.warning(f"   ⚠️ Mismatch: {passed} passed filters but {ontology_nodes_in_batch} ontology nodes in batch")
                        logger.warning(f"   ⚠️ Difference: {ontology_nodes_in_batch - passed} nodes may have bypassed filtering")
                        logger.warning(f"   ⚠️ This may indicate some nodes were created without filtering")
                    else:
                        logger.info(f"   ✅ Statistics match: {passed} passed filters = {ontology_nodes_in_batch} ontology nodes in batch")
                
                batch_created = self.neo4j.batch_create_nodes(nodes_to_create, batch_size=batch_size)
                summary["nodes_created"] += batch_created
                summary["clauses_created"] = clause_count
                summary["defined_terms_created"] = summary.get("defined_terms_created", 0) + defined_term_count
                logger.info(f"Batch created {batch_created} nodes")
                
                # Track node count after batch creation
                after_batch_creation = get_node_count()
                summary["node_count_by_step"]["after_batch_creation"] = after_batch_creation
                logger.info(f"📊 STEP 2: After batch node creation: {after_batch_creation} nodes (+{after_batch_creation - after_clause_extraction})")
            
            if relationships_to_create:
                logger.info(f"Batch creating {len(relationships_to_create)} relationships...")
                batch_created = self.neo4j.batch_create_relationships(relationships_to_create, batch_size=batch_size)
                summary["edges_created"] += batch_created
                logger.info(f"Batch created {batch_created} relationships")
            
            # OPTIMIZATION: Batch process embeddings (can be parallelized in future)
            if embedding_tasks and self.embedding_service:
                logger.info(f"Generating embeddings for {len(embedding_tasks)} clauses...")
                for task in embedding_tasks:
                    try:
                        # FIX: Truncate text to prevent token limit errors
                        text = task["text"]
                        MAX_CHARS = 24000  # Safe margin for embedding models (6000 tokens)
                        if len(text) > MAX_CHARS:
                            logger.debug(f"Truncating clause text for embedding ({len(text)} -> {MAX_CHARS} chars)")
                            text = text[:MAX_CHARS]
                        embedding = self.embedding_service.generate_embedding(text)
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
                # EXTRACTION_MAX_WORKERS is already imported at the top of the file
                decision_atoms = self.decision_atom_extractor.extract_from_document(
                    document_content=document.content,
                    clauses=clauses,
                    document_id=document.id,
                    matter_id=matter_id,
                    document_type=document_type,
                    document_title=document_title,
                    parallel=PARALLEL_EXTRACTION,  # Use config setting
                    max_workers=EXTRACTION_MAX_WORKERS  # Pass max_workers for parallel processing
                )
                
                # ENHANCED: For LOI documents, extract additional implicit terms and schedule references
                doc_type_str = (document_type or "").lower() if document_type else ""
                is_loi = doc_type_str and ("loi" in doc_type_str or "letter of intent" in doc_type_str)
                if is_loi:
                    logger.info("Detected LOI document - running enhanced extraction for implicit terms and schedule references")
                    try:
                        # Extract implicit terms (schedule refs, SPA refs, standard terms, etc.)
                        implicit_terms = self.enhanced_loi_extractor.extract_implicit_terms(
                            document_content=document.content,
                            clauses=clauses,
                            document_id=document.id,
                            matter_id=matter_id
                        )
                        
                        # Extract additional Decision Atoms using document_type_repository patterns
                        additional_atoms = self.enhanced_loi_extractor.extract_additional_decision_atoms(
                            clauses=clauses,
                            document_id=document.id,
                            matter_id=matter_id,
                            document_type=document_type,
                            document_title=document_title
                        )
                        
                        # Convert key implicit terms to Decision Atoms (mexico_assets, carve_out, etc.)
                        implicit_term_atoms = self.enhanced_loi_extractor.convert_implicit_terms_to_atoms(
                            implicit_terms=implicit_terms,
                            document_id=document.id,
                            matter_id=matter_id
                        )
                        
                        # Add additional atoms and implicit term atoms to main list
                        if additional_atoms:
                            logger.info(f"Enhanced extraction found {len(additional_atoms)} additional Decision Atoms")
                            decision_atoms.extend(additional_atoms)
                        if implicit_term_atoms:
                            logger.info(f"Converted {len(implicit_term_atoms)} implicit terms to Decision Atoms")
                            decision_atoms.extend(implicit_term_atoms)
                        
                        # Store implicit terms in summary for later use in drafting
                        summary["implicit_terms"] = implicit_terms
                        loi_mapping = self.enhanced_loi_extractor.map_to_spa_clauses(
                            decision_atoms=decision_atoms,
                            implicit_terms=implicit_terms
                        )
                        summary["loi_to_spa_mapping"] = loi_mapping
                        
                        # Store implicit terms and mapping in document metadata for later use in drafting
                        try:
                            # Get existing metadata and merge
                            get_metadata_query = """
                            MATCH (d:Document {document_id: $document_id})
                            RETURN d.metadata as metadata
                            LIMIT 1
                            """
                            result = self.neo4j.query(get_metadata_query, {"document_id": document.id})
                            
                            # Parse existing metadata (could be string or map)
                            existing_metadata = {}
                            if result and result[0].get("metadata"):
                                metadata_val = result[0].get("metadata")
                                if isinstance(metadata_val, str):
                                    import json
                                    try:
                                        existing_metadata = json.loads(metadata_val)
                                    except:
                                        existing_metadata = {}
                                elif isinstance(metadata_val, dict):
                                    existing_metadata = metadata_val
                            
                            # Merge new data
                            existing_metadata["implicit_terms"] = implicit_terms
                            existing_metadata["loi_to_spa_mapping"] = loi_mapping
                            
                            # Store as JSON string (Neo4j handles this better)
                            import json
                            update_query = """
                            MATCH (d:Document {document_id: $document_id})
                            SET d.metadata = $metadata
                            RETURN d.document_id as id
                            """
                            self.neo4j.query(update_query, {
                                "document_id": document.id,
                                "metadata": json.dumps(existing_metadata)
                            })
                            logger.debug(f"Stored {len(implicit_terms)} implicit terms and LOI-to-SPA mapping in document metadata")
                        except Exception as e:
                            logger.warning(f"Could not store implicit terms in document metadata: {e}")
                        
                        logger.info(f"Enhanced LOI extraction complete: {len(implicit_terms)} implicit terms, {len(additional_atoms)} additional atoms")
                    except Exception as e:
                        logger.warning(f"Enhanced LOI extraction failed (continuing with standard extraction): {e}")
                        import traceback
                        traceback.print_exc()
                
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
                            matter_id=matter_id,
                            document=document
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
                    
                    # Track node count after decision atoms
                    after_decision_atoms = get_node_count()
                    summary["node_count_by_step"]["after_decision_atoms"] = after_decision_atoms
                    prev_count = summary["node_count_by_step"].get("after_batch_creation", after_clause_extraction)
                    logger.info(f"📊 STEP 2.5: After decision atoms: {after_decision_atoms} nodes (+{after_decision_atoms - prev_count})")
                
                # Batch create all relationships (more efficient than individual creates)
                if relationships_to_create:
                    logger.info(f"Batch creating {len(relationships_to_create)} Decision Atom relationships...")
                    batch_created = self.neo4j.batch_create_relationships(relationships_to_create, batch_size=100)
                    summary["edges_created"] += batch_created
                    logger.info(f"Batch created {batch_created} Decision Atom relationships")
                
                # AUTOMATIC POLICY EVALUATION: Evaluate DecisionAtoms against policies
                if all_decision_atoms:
                    try:
                        logger.info(f"Evaluating {len(all_decision_atoms)} Decision Atoms against policies...")
                        
                        # Get tenant_id from document
                        tenant_id = document.tenant_id if hasattr(document, 'tenant_id') else "default"
                        
                        # Get industry from DecisionAtoms if available
                        industry = None
                        for atom in all_decision_atoms:
                            if atom.name == "industry" and atom.value:
                                industry = str(atom.value)
                                break
                        
                        # Get deal size from DecisionAtoms if available
                        deal_size = None
                        for atom in all_decision_atoms:
                            if atom.name in ["purchase_price", "deal_size"] and atom.value:
                                try:
                                    deal_size = float(str(atom.value).replace(',', '').replace('$', ''))
                                    break
                                except:
                                    pass
                        
                        # Get policy rules from GraphLayersService
                        policy_rules = self.graph_layers_service.get_policies_for_tenant(tenant_id)
                        
                        # If no policy rules exist, create default PolicyRule nodes
                        if not policy_rules:
                            logger.info("No PolicyRule nodes found, creating default policy rules...")
                            from services.ontology.policy_engine import PolicyRule as PolicyRuleData
                            
                            default_policies = self.policy_engine._get_default_policies()
                            for policy_rule_data in default_policies:
                                # Create PolicyRule node in graph
                                from services.ontology.graph_layers_service import PolicyRule as GraphPolicyRule
                                graph_policy_rule = GraphPolicyRule(
                                    rule_id=policy_rule_data.policy_id,
                                    rule_name=f"Policy {policy_rule_data.policy_id}",
                                    description=policy_rule_data.description or policy_rule_data.condition_expression,
                                    rule_expression=policy_rule_data.condition_expression,
                                    scope=policy_rule_data.scope,
                                    tenant_id=policy_rule_data.tenant_id,
                                    severity=policy_rule_data.severity,
                                    fallback_clause=policy_rule_data.suggested_fix
                                )
                                self.graph_layers_service.create_policy_rule(graph_policy_rule)
                                logger.debug(f"Created PolicyRule node: {policy_rule_data.policy_id}")
                            
                            # Re-fetch policy rules
                            policy_rules = self.graph_layers_service.get_policies_for_tenant(tenant_id)
                        
                        # Evaluate policies
                        violations = self.policy_engine.evaluate_policy(
                            decision_atoms=all_decision_atoms,
                            policy_rules=policy_rules if policy_rules else None,
                            industry=industry,
                            deal_size=deal_size,
                            tenant_id=tenant_id
                        )
                        
                        # Create PolicyEvaluation nodes and edges for violations
                        if violations:
                            logger.warning(f"Found {len(violations)} policy violations")
                            for violation in violations:
                                try:
                                    # Find the DecisionAtom that violated the policy
                                    violating_atom = next(
                                        (a for a in all_decision_atoms if a.name == violation.decision_atom_name),
                                        None
                                    )
                                    
                                    if violating_atom:
                                        # Create PolicyEvaluation node
                                        evaluation_id = f"eval_{violating_atom.atom_id}_{violation.policy_id}"
                                        eval_props = {
                                            "evaluation_id": evaluation_id,
                                            "rule_id": violation.policy_id,
                                            "decision_atom_id": violating_atom.atom_id,
                                            "clause_id": violating_atom.clause_id,
                                            "passed": False,
                                            "message": violation.message,
                                            "suggested_fallback": violation.suggested_fix,
                                            "severity": violation.severity,
                                            "document_id": document.id,
                                            "matter_id": matter_id,
                                            "tenant_id": tenant_id,
                                            "created_at": datetime.now().isoformat(),
                                            "updated_at": datetime.now().isoformat()
                                        }
                                        
                                        self.neo4j.create_node(NodeType.POLICY_EVALUATION, eval_props)
                                        
                                        # Create PolicyDecision node (outcome of evaluation)
                                        decision_id = f"decision_{evaluation_id}"
                                        decision_props = {
                                            "id": decision_id,
                                            "decision_id": decision_id,
                                            "decision_type": "reject" if violation.severity == "error" else "flag",
                                            "rationale": violation.message,
                                            "policy_rule_id": violation.policy_id,
                                            "policy_evaluation_id": evaluation_id,
                                            "decision_maker": "system",
                                            "document_id": document.id,
                                            "matter_id": matter_id,
                                            "tenant_id": tenant_id,
                                            "created_at": datetime.now().isoformat(),
                                            "updated_at": datetime.now().isoformat()
                                        }
                                        self.neo4j.create_node(NodeType.POLICY_DECISION, decision_props)
                                        
                                        # Create EVALUATED_BY edge: DecisionAtom -> PolicyRule
                                        # Find PolicyRule node by rule_id
                                        policy_rule_query = """
                                        MATCH (pr:PolicyRule {rule_id: $rule_id})
                                        RETURN pr.rule_id as rule_id
                                        LIMIT 1
                                        """
                                        policy_rule_result = self.neo4j.query(
                                            policy_rule_query,
                                            {"rule_id": violation.policy_id}
                                        )
                                        
                                        if policy_rule_result:
                                            policy_rule_id = violation.policy_id  # Use rule_id as node identifier
                                            self.neo4j.create_relationship(
                                                source_id=violating_atom.atom_id,
                                                target_id=policy_rule_id,
                                                edge_type=EdgeType.EVALUATED_BY,
                                                source_label=NodeType.DECISION_ATOM,
                                                target_label=NodeType.POLICY_RULE,
                                                properties={"evaluation_id": evaluation_id}
                                            )
                                        
                                        # Create RESULTS_IN edge: PolicyEvaluation -> PolicyDecision
                                        self.neo4j.create_relationship(
                                            source_id=evaluation_id,
                                            target_id=decision_id,
                                            edge_type=EdgeType.RESULTS_IN,
                                            source_label=NodeType.POLICY_EVALUATION,
                                            target_label=NodeType.POLICY_DECISION,
                                            properties={}
                                        )
                                        
                                        # Create RESULTS_IN edge: DecisionAtom -> PolicyEvaluation (for tracking)
                                        self.neo4j.create_relationship(
                                            source_id=violating_atom.atom_id,
                                            target_id=evaluation_id,
                                            edge_type=EdgeType.RESULTS_IN,
                                            source_label=NodeType.DECISION_ATOM,
                                            target_label=NodeType.POLICY_EVALUATION,
                                            properties={}
                                        )
                                        
                                        logger.debug(f"Created PolicyEvaluation and PolicyDecision for violation: {violation.policy_id} on {violation.decision_atom_name}")
                                except Exception as e:
                                    logger.warning(f"Error creating PolicyEvaluation for violation: {e}")
                        else:
                            logger.info("All Decision Atoms passed policy evaluation")
                        
                        summary["policy_evaluations"] = len(violations) if violations else 0
                    except Exception as e:
                        logger.warning(f"Error during automatic policy evaluation: {e}")
                        summary["policy_evaluations"] = 0
                        
            except Exception as e:
                # Never fail on Decision Atom extraction - continue building graph
                logger.warning(f"Error extracting Decision Atoms from document, continuing: {e}")
                decision_atoms = []
            
            # Log summary - note that 0 Decision Atoms is normal and expected for some documents
            logger.info(f"Basic graph building complete: {summary['nodes_created']} nodes, {summary['edges_created']} edges")
            if summary['decision_atoms_created'] == 0:
                logger.info(f"Note: No Decision Atoms extracted - this is normal. Different documents contain different Decision Atoms.")
            
            # Final node count
            final_count = get_node_count()
            summary["node_count_by_step"]["final"] = final_count
            logger.info(f"📊 STEP FINAL: Final node count: {final_count} nodes (total increase: +{final_count - initial_count})")
            
            # FINAL FILTERING STATISTICS SUMMARY (ALWAYS log, even if stats don't exist)
            if not hasattr(self, '_filtering_stats'):
                logger.error("❌ CRITICAL: _filtering_stats not found at end of pipeline!")
                logger.error("❌ This means filtering was NEVER called!")
                self._filtering_stats = {
                    'total_candidates': 0,
                    'filtered_not_in_reference': 0,
                    'filtered_low_importance': 0,
                    'filtered_duplicate_existing': 0,
                    'passed_filters': 0
                }
            
            stats = self._filtering_stats
            total_candidates = stats.get('total_candidates', 0)
            total_filtered = (stats.get('filtered_not_in_reference', 0) + 
                            stats.get('filtered_low_importance', 0) + 
                            stats.get('filtered_duplicate_existing', 0))
            passed = stats.get('passed_filters', 0)
            
            logger.info("")
            logger.info("=" * 80)
            logger.info("📊 FINAL FILTERING STATISTICS SUMMARY")
            logger.info("=" * 80)
            logger.info(f"   Total candidates evaluated: {total_candidates}")
            logger.info(f"   ✅ Passed filters: {passed}")
            logger.info(f"   ⏭️  Filtered (not in reference): {stats.get('filtered_not_in_reference', 0)}")
            logger.info(f"   ⏭️  Filtered (low importance): {stats.get('filtered_low_importance', 0)}")
            logger.info(f"   ⏭️  Filtered (duplicate existing): {stats.get('filtered_duplicate_existing', 0)}")
            logger.info(f"   ⏭️  Total filtered: {total_filtered}")
            if total_candidates > 0:
                filter_rate = (total_filtered / total_candidates) * 100
                pass_rate = (passed / total_candidates) * 100
                logger.info(f"   📈 Filter rate: {filter_rate:.1f}%")
                logger.info(f"   📈 Pass rate: {pass_rate:.1f}%")
                logger.info("")
                if total_candidates < 100:
                    logger.warning(f"   ⚠️  WARNING: Only {total_candidates} candidates evaluated!")
                    logger.warning(f"   ⚠️  Expected hundreds of candidates. Check if extraction is working.")
                elif filter_rate < 50:
                    logger.warning(f"   ⚠️  WARNING: Low filter rate ({filter_rate:.1f}%)!")
                    logger.warning(f"   ⚠️  Most nodes are passing filters. Check if filtering is too lenient.")
                else:
                    logger.info(f"   ✅ Filtering is working: {filter_rate:.1f}% of candidates filtered out")
            else:
                logger.error(f"   ❌ CRITICAL: No candidates were evaluated!")
                logger.error(f"   ❌ Filtering is NOT working - nodes are being created without evaluation!")
            logger.info("=" * 80)
            logger.info("")
            
            # Log step-by-step breakdown
            logger.info(f"📊 Node Count Breakdown by Step:")
            prev = initial_count
            for step, count in summary["node_count_by_step"].items():
                if step != "initial":
                    logger.info(f"   {step}: {count} nodes (+{count - prev})")
                    prev = count
            
            # Log final count after canonical merging (if available)
            if summary.get("final_node_count"):
                logger.info(f"✅ Graph built successfully")
                logger.info(f"    - Final nodes: {summary['final_node_count']} (after merging {summary.get('canonical_merges', 0)} duplicates)")
                logger.info(f"    - Edges created: {summary['edges_created']}")
                logger.info(f"    - Decision Atoms: {summary.get('decision_atoms_created', 0)}")
            else:
                logger.info(f"✅ Graph built successfully")
                logger.info(f"    - Nodes created: {summary['nodes_created']} (basic: {summary.get('nodes_created', 0)}, hybrid: {summary.get('hybrid_nodes_created', 0)})")
                logger.info(f"    - Edges created: {summary['edges_created']}")
                logger.info(f"    - Decision Atoms: {summary.get('decision_atoms_created', 0)}")
            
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
            # OPTIMIZATION: Defer advanced node extraction for very long documents (>50 clauses) to improve initial response time
            # Skip in fast mode to save time (saves ~60-90s with minimal accuracy impact)
            should_defer_advanced = num_clauses > 50 and not FAST_MODE
            if not FAST_MODE and not should_defer_advanced:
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
            elif should_defer_advanced:
                logger.info(f"Deferring advanced node extraction for large document ({num_clauses} clauses) - will run in background")
                summary["contextual_concepts_created"] = 0
                summary["contractual_objects_created"] = 0
                summary["meta_concepts_created"] = 0
                summary["obligation_ontology_created"] = 0
                summary["obligation_sets_created"] = 0
                summary["advanced_extraction_deferred"] = True
            else:
                logger.info("Skipping advanced node extraction (FAST_MODE enabled)")
                summary["contextual_concepts_created"] = 0
                summary["contractual_objects_created"] = 0
                summary["meta_concepts_created"] = 0
                summary["obligation_ontology_created"] = 0
                summary["obligation_sets_created"] = 0
            
            # NEW: Stage 4.6 - SPA Module Node Extraction (extract specialized SPA nodes)
            # Only for LOI/SPA/M&A documents
            try:
                doc_type_str = (document.metadata.get("classified_type") or document.metadata.get("document_type") or "").lower()
                is_spa_doc = any(term in doc_type_str for term in ["loi", "spa", "m&a", "merger", "acquisition", "purchase agreement"])
                
                if is_spa_doc:
                    logger.info("Starting SPA module node extraction...")
                    spa_modules = self.spa_module_extractor.extract_spa_modules(
                        document_content=document.content,
                        document_id=document.id,
                        matter_id=matter_id,
                        clauses=clauses_list
                    )
                    
                    # Create SPA module nodes in Neo4j
                    spa_nodes_created = 0
                    for module in spa_modules:
                        try:
                            node_type = NodeType(module.get("node_type"))
                            node_name = module.get("name", "Unknown")
                            node_props = module.get("properties", {})
                            
                            # Ensure description is set for better Neo4j viewing
                            if "description" not in node_props:
                                if node_type == NodeType.SURVIVAL_PERIOD:
                                    duration = node_props.get("duration_months", node_props.get("duration_value", "unknown"))
                                    unit = node_props.get("duration_unit", "months")
                                    node_props["description"] = f"Survival period of {duration} {unit} for warranties and representations"
                                elif node_type == NodeType.REPRESENTATIONS_WARRANTIES:
                                    node_props["description"] = f"Representation and warranty category: {node_name}"
                                elif node_type == NodeType.CONSIDERATION:
                                    node_props["description"] = f"Purchase price and consideration mechanics: {node_name}"
                                else:
                                    node_props["description"] = f"SPA module node: {node_name}"
                            
                            node_props.update({
                                "document_id": document.id,
                                "matter_id": matter_id,
                                "name": node_name
                            })
                            
                            # Generate deterministic ID
                            node_id = self.deterministic_id_service.generate_node_id(
                                node_type=node_type,
                                properties=node_props
                            )
                            node_props["id"] = node_id
                            
                            # Create node in Neo4j
                            with self.neo4j.driver.session() as session:
                                labels = [node_type.value]
                                query = f"""
                                MERGE (n:{':'.join(labels)} {{id: $id}})
                                SET n += $props
                                RETURN n.id as id
                                """
                                result = session.run(query, {"id": node_id, "props": node_props})
                                if result.single():
                                    spa_nodes_created += 1
                                    logger.debug(f"Created SPA module node: {node_name} ({node_type.value})")
                                    
                                    # Create relationship to Document
                                    rel_query = """
                                    MATCH (d:Document {id: $doc_id})
                                    MATCH (n {id: $node_id})
                                    MERGE (d)-[:DOCUMENT_HAS_NODE]->(n)
                                    """
                                    session.run(rel_query, {"doc_id": document.id, "node_id": node_id})
                                    
                        except Exception as e:
                            logger.warning(f"Error creating SPA module node {module.get('name')}: {e}")
                            continue
                    
                    summary["spa_modules_created"] = spa_nodes_created
                    logger.info(f"SPA module extraction complete: {spa_nodes_created} nodes created")
                else:
                    summary["spa_modules_created"] = 0
                    logger.debug(f"Skipping SPA module extraction (document type: {doc_type_str})")
            except Exception as e:
                logger.warning(f"SPA module extraction failed (continuing): {e}")
                summary["spa_modules_created"] = 0
            
            # NEW: Stage 4.65 - Critical Node Extraction (extract specific nodes from reference ontology)
            # Skip in fast mode to save time (saves ~10-15s with minimal accuracy impact)
            if not FAST_MODE:
                try:
                    logger.info("Starting critical node extraction...")
                    # Get document title and type for pattern loading
                    document_title = getattr(document, 'title', None) or document.metadata.get('title')
                    document_type = document.metadata.get("classified_type") or document.metadata.get("document_type")
                    
                    critical_summary = self.critical_node_extractor.extract_critical_nodes(
                        clauses=clauses_list,
                        document_id=document.id,
                        matter_id=matter_id,
                        document_title=document_title,
                        document_type=document_type
                    )
                    summary["critical_nodes_extracted"] = sum(critical_summary.values())
                    
                    logger.info(f"Critical node extraction complete: {summary['critical_nodes_extracted']} nodes")
                    
                    # Track node count after critical node extraction
                    after_critical = get_node_count()
                    summary["node_count_by_step"]["after_critical_nodes"] = after_critical
                    prev_count = summary["node_count_by_step"].get("after_decision_atoms", summary["node_count_by_step"].get("after_batch_creation", after_clause_extraction))
                    logger.info(f"📊 STEP 3: After critical node extraction: {after_critical} nodes (+{after_critical - prev_count})")
                except Exception as e:
                    logger.warning(f"Critical node extraction failed (continuing): {e}")
                    import traceback
                    traceback.print_exc()
            else:
                logger.info("Skipping critical node extraction (FAST_MODE enabled)")
                summary["critical_nodes_extracted"] = 0
            
            # NEW: Stage 4.7 - Party Name Enrichment (link actual company names to Seller/Buyer roles)
            try:
                if summary.get('nodes_promoted_to_party', 0) > 0:
                    logger.info("Starting party name enrichment...")
                    enrichment_summary = self.party_name_enrichment.enrich_party_names(
                        document_id=document.id,
                        document_content=document.content if hasattr(document, 'content') else None
                    )
                    
                    summary["parties_enriched"] = enrichment_summary.get("parties_enriched", 0)
                    summary["party_names_linked"] = enrichment_summary.get("names_linked", 0)
                    
                    logger.info(f"Party name enrichment complete: {summary['parties_enriched']} parties enriched, {summary['party_names_linked']} names linked")
            except Exception as e:
                logger.warning(f"Party name enrichment failed (continuing): {e}")
            
            # NEW: Stage 4.75 - Party Relationship Enhancement (Seller/Buyer specific relationships)
            try:
                if summary.get('nodes_promoted_to_party', 0) > 0:
                    logger.info("Starting party relationship enhancement...")
                    party_rels_summary = self.graph_enhancement.enhance_party_relationships(document.id)
                    
                    summary["party_relationships_created"] = party_rels_summary.get("total_created", 0)
                    summary["party_to_obligation"] = party_rels_summary.get("party_to_obligation", 0)
                    summary["party_to_economic"] = party_rels_summary.get("party_to_economic", 0)
                    
                    logger.info(f"Party relationship enhancement complete: {summary['party_relationships_created']} relationships created")
            except Exception as e:
                logger.warning(f"Party relationship enhancement failed (continuing): {e}")
            
            # NEW: Stage 4.8 - Comprehensive Relationship Extraction
            # Extract all missing relationships: INCLUDED_IN, CALCULATED_FROM, SURVIVES_UNTIL, etc.
            if not FAST_MODE:
                try:
                    logger.info("Starting comprehensive relationship extraction...")
                    rel_summary = self._extract_comprehensive_relationships(
                        document_id=document.id,
                        matter_id=matter_id,
                        clauses=clauses_list
                    )
                    summary["comprehensive_relationships_created"] = rel_summary.get("total_created", 0)
                    summary["economic_relationships"] = rel_summary.get("economic_relationships", 0)
                    summary["temporal_relationships"] = rel_summary.get("temporal_relationships", 0)
                    summary["qualifier_relationships"] = rel_summary.get("qualifier_relationships", 0)
                    logger.info(f"Comprehensive relationship extraction complete: {summary['comprehensive_relationships_created']} relationships")
                except Exception as e:
                    logger.warning(f"Comprehensive relationship extraction failed (continuing): {e}")
                    import traceback
                    traceback.print_exc()
            else:
                summary["comprehensive_relationships_created"] = 0
            
            # Note: Relationship creation is also handled dynamically by SemanticRelationshipInferencer
            # in the hybrid enhancement stage, which is document-type agnostic and works for
            # all document types (M&A, Venture Capital, Commercial, Employment, etc.)
            
            # NEW: Stage 4.82 - Evidence Node Creation (for extraction provenance)
            try:
                logger.info("Creating Evidence nodes for extraction provenance...")
                evidence_summary = self._create_evidence_nodes(
                    document_id=document.id,
                    matter_id=matter_id,
                    clauses=clauses_list
                )
                summary["evidence_nodes_created"] = evidence_summary.get("created", 0)
                logger.info(f"Evidence node creation complete: {summary['evidence_nodes_created']} nodes")
            except Exception as e:
                logger.warning(f"Evidence node creation failed (continuing): {e}")
                summary["evidence_nodes_created"] = 0
            
            # NEW: Stage 4.83 - ClauseTemplate Creation (Clause Graph)
            if self.clause_template_creator:
                try:
                    logger.info("Creating ClauseTemplate nodes from extracted clauses...")
                    template_summary = self.clause_template_creator.create_templates_from_clauses(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    summary["clause_templates_created"] = template_summary.get("templates_created", 0)
                    summary["clause_templates_updated"] = template_summary.get("templates_updated", 0)
                    logger.info(f"ClauseTemplate creation complete: {summary['clause_templates_created']} created, {summary['clause_templates_updated']} updated")
                except Exception as e:
                    logger.warning(f"ClauseTemplate creation failed (continuing): {e}")
                    summary["clause_templates_created"] = 0
            else:
                summary["clause_templates_created"] = 0
            
            # NEW: Stage 4.84 - Missing Node Types Extraction
            if self.missing_node_extractor:
                try:
                    logger.info("Extracting missing node types (PartyRole, Right, ApprovalConsent, Threshold, Risk)...")
                    missing_nodes_summary = {}
                    
                    # Extract PartyRole nodes
                    party_role_summary = self.missing_node_extractor.extract_party_roles(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    missing_nodes_summary["party_roles"] = party_role_summary.get("party_roles_created", 0)
                    
                    # Extract Right nodes
                    right_summary = self.missing_node_extractor.extract_rights(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    missing_nodes_summary["rights"] = right_summary.get("rights_created", 0)
                    
                    # Extract ApprovalConsent nodes
                    approval_summary = self.missing_node_extractor.extract_approval_consents(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    missing_nodes_summary["approvals"] = approval_summary.get("approvals_created", 0)
                    
                    # Extract Threshold nodes
                    threshold_summary = self.missing_node_extractor.extract_thresholds(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    missing_nodes_summary["thresholds"] = threshold_summary.get("thresholds_created", 0)
                    
                    # Extract Risk nodes
                    risk_summary = self.missing_node_extractor.extract_risks(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    missing_nodes_summary["risks"] = risk_summary.get("risks_created", 0)
                    
                    summary["missing_nodes"] = missing_nodes_summary
                    logger.info(f"Missing node types extraction complete: {missing_nodes_summary}")
                except Exception as e:
                    logger.warning(f"Missing node types extraction failed (continuing): {e}")
                    summary["missing_nodes"] = {}
            else:
                summary["missing_nodes"] = {}
            
            # NEW: Stage 4.85 - Missing Edge Types Creation
            if self.missing_edge_creator:
                try:
                    logger.info("Creating missing edge types (GOVERNS, APPLIES_TO, SATISFIED_BY, DISCLOSED_IN, etc.)...")
                    missing_edges_summary = self.missing_edge_creator.create_all_missing_edges(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    summary["missing_edges"] = missing_edges_summary
                    logger.info(f"Missing edge types creation complete: {missing_edges_summary}")
                except Exception as e:
                    logger.warning(f"Missing edge types creation failed (continuing): {e}")
                    summary["missing_edges"] = {}
            else:
                summary["missing_edges"] = {}
            
            # NEW: Stage 4.86 - Ontology-Level Obligation Creation (PaymentObligation, TransferObligation)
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
            
            # PHASE 2.2: Build temporal and causal chains
            if not FAST_MODE:
                try:
                    logger.info("Building temporal and causal chains...")
                    temporal_summary = self.build_temporal_chains(document.id, matter_id)
                    summary["temporal_chains"] = temporal_summary.get("total_chains", 0)
                    summary["pre_closing_chains"] = temporal_summary.get("pre_closing_chains", 0)
                    summary["at_closing_chains"] = temporal_summary.get("at_closing_chains", 0)
                    summary["post_closing_chains"] = temporal_summary.get("post_closing_chains", 0)
                    summary["covenant_terminations"] = temporal_summary.get("covenant_terminations", 0)
                    logger.info(f"Temporal chains built: {summary['temporal_chains']} chains")
                except Exception as e:
                    logger.warning(f"Temporal chain building failed (continuing): {e}")
            else:
                logger.info("Skipping temporal chain building (FAST_MODE enabled)")
                summary["temporal_chains"] = 0
            
            # PHASE 2.3: Build economic calculation graph
            if not FAST_MODE:
                try:
                    logger.info("Building economic calculation graph...")
                    economic_summary = self.build_economic_calculation_graph(document.id, matter_id)
                    summary["economic_calculation_links"] = economic_summary.get("total_relationships", 0)
                    summary["calculated_from_links"] = economic_summary.get("calculated_from_relationships", 0)
                    summary["purchase_price_links"] = economic_summary.get("included_in_relationships", 0)
                    summary["adjustment_links"] = economic_summary.get("governed_by_relationships", 0)
                    logger.info(f"Economic calculation graph built: {summary['economic_calculation_links']} links "
                              f"(CalculatedFrom: {summary['calculated_from_links']})")
                except Exception as e:
                    logger.warning(f"Economic calculation graph building failed (continuing): {e}")
            else:
                logger.info("Skipping economic calculation graph building (FAST_MODE enabled)")
                summary["economic_calculation_links"] = 0
            
            # COMPREHENSIVE GRAPH ENHANCEMENT: All 6 weeks of improvements
            # This implements all phases from the comprehensive analysis document
            if not FAST_MODE:
                try:
                    logger.info("=" * 80)
                    logger.info("Starting Comprehensive Graph Enhancement (All 6 Weeks of Improvements)")
                    logger.info("=" * 80)
                    
                    # Initialize enhancement service
                    enhancement_service = GraphEnhancementService(
                        neo4j_client=self.neo4j,
                        edge_property_inferencer=self.edge_property_inferencer
                    )
                    
                    # Prepare LOI content and atoms for enhancement
                    loi_content = document.content if hasattr(document, 'content') else None
                    loi_atoms = {}
                    if all_decision_atoms:
                        for atom in all_decision_atoms:
                            loi_atoms[atom.name] = atom.value
                    
                    # Run comprehensive enhancement
                    enhancement_summary = enhancement_service.enhance_graph_comprehensive(
                        document_id=document.id,
                        matter_id=matter_id,
                        loi_content=loi_content,
                        loi_atoms=loi_atoms
                    )
                    
                    # Merge enhancement results into summary
                    summary["graph_enhancement"] = enhancement_summary
                    summary["enhancement_total_improvements"] = enhancement_summary.get("total_improvements", 0)
                    
                    logger.info("=" * 80)
                    logger.info(f"Comprehensive Graph Enhancement Complete: {summary['enhancement_total_improvements']} total improvements")
                    logger.info("=" * 80)
                    
                except Exception as e:
                    logger.warning(f"Comprehensive graph enhancement failed (continuing): {e}")
                    import traceback
                    traceback.print_exc()
            else:
                logger.info("Skipping comprehensive graph enhancement (FAST_MODE enabled)")
                summary["enhancement_total_improvements"] = 0
            
            # NEW: Stage 4.95 - Entity Normalization (merge duplicate entities)
            if not FAST_MODE:
                try:
                    logger.info("Starting entity normalization...")
                    norm_summary = self._normalize_entities(document_id=document.id)
                    summary["entities_normalized"] = norm_summary.get("merged_count", 0)
                    logger.info(f"Entity normalization complete: {norm_summary.get('merged_count', 0)} duplicates merged")
                except Exception as e:
                    logger.warning(f"Entity normalization failed (continuing): {e}")
            else:
                summary["entities_normalized"] = 0
            
            # NEW: Stage 4.96 - Graph Simplification and Organization (merge duplicates, add descriptions)
            if not FAST_MODE:
                try:
                    logger.info("Starting graph simplification and organization...")
                    simplify_summary = self.graph_enhancement.simplify_and_organize_graph(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    summary["graph_simplified"] = simplify_summary
                    summary["duplicates_merged"] = simplify_summary.get("duplicates_merged", 0)
                    summary["descriptions_added"] = simplify_summary.get("descriptions_added", 0)
                    logger.info(f"Graph simplification complete: {summary['duplicates_merged']} duplicates merged, "
                              f"{summary['descriptions_added']} descriptions added")
                except Exception as e:
                    logger.warning(f"Graph simplification failed (continuing): {e}")
                    import traceback
                    traceback.print_exc()
            else:
                summary["graph_simplified"] = {}
                summary["duplicates_merged"] = 0
                summary["descriptions_added"] = 0
            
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
            
            # NEW: Stage 6 - Canonical Node Extraction (merge duplicates, ensure reference nodes)
            # This aligns the graph with reference ontology schema
            if not FAST_MODE:
                try:
                    logger.info("Starting canonical node extraction (merging duplicates, ensuring reference nodes)...")
                    
                    # Step 1: Merge duplicate nodes into canonical nodes
                    merge_summary = self.canonical_extractor.merge_duplicate_nodes(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    summary["canonical_merges"] = merge_summary.get("total_merged", 0)
                    logger.info(f"Merged {summary['canonical_merges']} duplicate nodes into canonical nodes")
                    
                    # Step 2: Ensure all reference canonical nodes exist
                    reference_summary = self.canonical_extractor.ensure_reference_nodes(
                        document_id=document.id,
                        document_content=document.content,
                        matter_id=matter_id
                    )
                    summary["canonical_nodes_created"] = reference_summary.get("total_created", 0)
                    summary["canonical_economic_terms"] = reference_summary.get("created_economic_terms", 0)
                    summary["canonical_parties"] = reference_summary.get("created_parties", 0)
                    summary["canonical_obligations"] = reference_summary.get("created_obligations", 0)
                    summary["canonical_obligation_sets"] = reference_summary.get("created_obligation_sets", 0)
                    summary["canonical_legal_entities"] = reference_summary.get("created_legal_entities", 0)
                    
                    logger.info(f"Canonical node extraction complete: {summary['canonical_nodes_created']} reference nodes ensured " +
                              f"(EconomicTerms: {summary['canonical_economic_terms']}, " +
                              f"Parties: {summary['canonical_parties']}, " +
                              f"Obligations: {summary['canonical_obligations']}, " +
                              f"ObligationSets: {summary['canonical_obligation_sets']}, " +
                              f"LegalEntities: {summary['canonical_legal_entities']})")
                    
                    # STRATEGY 6: Reference Ontology Validation
                    validation_summary = self.canonical_extractor.validate_against_reference_ontology(
                        document_id=document.id,
                        matter_id=matter_id
                    )
                    summary["reference_validation"] = validation_summary
                    match_rate = (validation_summary['matching_reference'] / validation_summary['total_extracted'] * 100) if validation_summary['total_extracted'] > 0 else 0
                    logger.info(f"✅ Reference ontology validation: {validation_summary['matching_reference']}/{validation_summary['total_extracted']} nodes match ({match_rate:.1f}%)")
                    if validation_summary.get('missing_reference_nodes'):
                        logger.info(f"   Missing reference nodes: {len(validation_summary['missing_reference_nodes'])}")
                    if validation_summary.get('extra_nodes'):
                        logger.info(f"   Extra nodes (not in reference): {len(validation_summary['extra_nodes'])}")
                    
                    # Track node count after canonical extraction
                    after_canonical = get_node_count()
                    summary["node_count_by_step"]["after_canonical_extraction"] = after_canonical
                    prev_count = summary["node_count_by_step"].get("after_critical_nodes", summary["node_count_by_step"].get("after_decision_atoms", after_clause_extraction))
                    logger.info(f"📊 STEP 4: After canonical extraction: {after_canonical} nodes (+{after_canonical - prev_count})")
                    
                    # Update total nodes count (canonical nodes are new ontology nodes)
                    summary["total_nodes"] = summary.get("total_nodes", summary["nodes_created"]) + summary["canonical_nodes_created"]
                    
                except Exception as e:
                    logger.warning(f"Canonical node extraction failed (continuing): {e}")
                    import traceback
                    traceback.print_exc()
                    summary["canonical_merges"] = 0
                    summary["canonical_nodes_created"] = 0
            else:
                logger.info("Skipping canonical node extraction (FAST_MODE enabled)")
                summary["canonical_merges"] = 0
                summary["canonical_nodes_created"] = 0
            
            # Step 4.7: Create semantic relationships (qualifies, governs, limits, etc.)
            try:
                from services.ontology.semantic_relationship_inferencer import SemanticRelationshipInferencer
                semantic_inferencer = SemanticRelationshipInferencer(neo4j_client=self.neo4j)
                
                # Get clauses for semantic inference
                clauses_for_inference = []
                for clause in clauses:
                    clauses_for_inference.append({
                        "id": clause.id,
                        "title": clause.title,
                        "content": clause.content,
                        "clause_type": clause.clause_type
                    })
                
                logger.info("Inferring semantic relationships (qualifies, governs, limits, etc.)...")
                semantic_relationships = semantic_inferencer.infer_relationships_for_document(
                    document_id=document.id,
                    document_content=document.content,
                    clauses=clauses_for_inference
                )
                
                # Create semantic relationships in Neo4j
                semantic_edges_created = 0
                for rel in semantic_relationships:
                    try:
                        source_name = rel.get("source_node_name")
                        target_name = rel.get("target_node_name")
                        rel_type_str = rel.get("relationship_type")
                        confidence = rel.get("confidence", 0.8)
                        
                        if not source_name or not target_name or not rel_type_str:
                            continue
                        
                        # Find source and target nodes
                        source_query = """
                        MATCH (n)
                        WHERE n.document_id = $document_id
                          AND (n.name = $name OR n.canonical_name = $name)
                        RETURN n.id as id, labels(n)[0] as node_type
                        LIMIT 1
                        """
                        source_result = self.neo4j.query(source_query, {
                            "document_id": document.id,
                            "name": source_name
                        })
                        target_result = self.neo4j.query(source_query, {
                            "document_id": document.id,
                            "name": target_name
                        })
                        
                        if not source_result or not target_result:
                            continue
                        
                        source_id = source_result[0].get("id")
                        target_id = target_result[0].get("id")
                        source_type = NodeType(source_result[0].get("node_type"))
                        target_type = NodeType(target_result[0].get("node_type"))
                        
                        # Map relationship type to EdgeType
                        edge_type_map = {
                            "QUALIFIES": EdgeType.QUALIFIES,
                            "QUALIFIED_BY": EdgeType.QUALIFIED_BY,
                            "LIMITS": EdgeType.LIMITS,
                            "LIMITED_BY": EdgeType.LIMITED_BY,
                            "GOVERNED_BY": EdgeType.GOVERNED_BY,
                            "GOVERNS": EdgeType.GOVERNED_BY,  # Reverse direction
                            "RESTRICTED_BY": EdgeType.RESTRICTED_BY,
                            "OBLIGATED_TO": EdgeType.OBLIGATED_TO,
                            "BACKED_BY": EdgeType.BACKED_BY,
                            "GUARANTEES": EdgeType.GUARANTEES,
                            "SURVIVES_UNTIL": EdgeType.SURVIVES_UNTIL,
                            "TRIGGERED_BY": EdgeType.TRIGGERED_BY,
                            "SET_BY": EdgeType.SET_BY
                        }
                        
                        edge_type = edge_type_map.get(rel_type_str)
                        if not edge_type:
                            continue
                        
                        # Create relationship
                        rel_props = {
                            "confidence": confidence,
                            "evidence_text": rel.get("evidence_text", "")[:200],
                            "inferred": True
                        }
                        
                        success = self.neo4j.create_relationship(
                            source_id=source_id,
                            target_id=target_id,
                            edge_type=edge_type,
                            source_label=source_type,
                            target_label=target_type,
                            properties=rel_props
                        )
                        
                        if success:
                            semantic_edges_created += 1
                            
                    except Exception as e:
                        logger.debug(f"Error creating semantic relationship: {e}")
                        continue
                
                summary["semantic_edges_created"] = semantic_edges_created
                logger.info(f"Created {semantic_edges_created} semantic relationships")
                
            except Exception as e:
                logger.warning(f"Semantic relationship inference failed (continuing): {e}")
                summary["semantic_edges_created"] = 0
            
            # Calculate ontology vs structural node counts
            # Structural nodes: Clauses, DecisionAtoms, Document, Matter
            # Ontology nodes: Everything else
            try:
                ontology_query = """
                MATCH (n)
                WHERE n.document_id = $document_id
                  AND NOT labels(n)[0] IN ['Clause', 'DecisionAtom', 'Document', 'Matter']
                RETURN count(*) as ontology_count
                """
                ontology_result = self.neo4j.query(ontology_query, {"document_id": document.id})
                summary["ontology_nodes_count"] = ontology_result[0].get("ontology_count", 0) if ontology_result else 0
                
                structural_query = """
                MATCH (n)
                WHERE n.document_id = $document_id
                  AND labels(n)[0] IN ['Clause', 'DecisionAtom', 'Document', 'Matter']
                RETURN count(*) as structural_count
                """
                structural_result = self.neo4j.query(structural_query, {"document_id": document.id})
                summary["structural_nodes_count"] = structural_result[0].get("structural_count", 0) if structural_result else 0
                
                # Calculate final node count AFTER canonical merging (if it ran)
                total_query = """
                MATCH (n)
                WHERE n.document_id = $document_id
                RETURN count(*) as total_count
                """
                total_result = self.neo4j.query(total_query, {"document_id": document.id})
                summary["final_node_count"] = total_result[0].get("total_count", 0) if total_result else summary["nodes_created"]
                
                logger.info(f"Node breakdown: {summary['ontology_nodes_count']} ontology nodes, {summary['structural_nodes_count']} structural nodes")
                if summary.get("canonical_merges", 0) > 0:
                    logger.info(f"✅ Final node count after canonical merging: {summary['final_node_count']} (merged {summary['canonical_merges']} duplicates)")
                else:
                    logger.info(f"Final node count: {summary['final_node_count']}")
            except Exception as e:
                logger.warning(f"Error calculating node breakdown: {e}")
                summary["ontology_nodes_count"] = 0
                summary["structural_nodes_count"] = 0
                summary["final_node_count"] = summary.get("nodes_created", 0)
            
            # Commit Draft Graph to Matter Graph if enabled
            if use_draft_graph and draft_graph:
                try:
                    logger.info("Committing Draft Graph to Matter Graph...")
                    merge_result = self.graph_merge_service.merge_draft_to_matter(
                        draft_graph=draft_graph,
                        min_confidence=0.7,
                        validate=True,
                        create_versions=True
                    )
                    summary["draft_graph_nodes"] = merge_result.get("nodes_created", 0)
                    summary["draft_graph_edges"] = merge_result.get("edges_created", 0)
                    summary["committed_to_matter_graph"] = True
                    logger.info(f"Draft Graph committed: {summary['draft_graph_nodes']} nodes, {summary['draft_graph_edges']} edges")
                except Exception as e:
                    logger.error(f"Error committing Draft Graph: {e}", exc_info=True)
                    summary["draft_graph_error"] = str(e)
            
            return summary
            
        except Exception as e:
            logger.error(f"Error building graph from document: {e}", exc_info=True)
            return summary
    
    def _add_standard_attributes(
        self,
        props: Dict[str, Any],
        document: Optional[Document] = None,
        clause: Optional[Clause] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Add standard attributes to node properties per Core Ontology.
        
        Standard attributes include: jurisdiction, governing_law, effective_date,
        time_period, currency, negotiability, materiality_qualifier, scope, standard,
        confidence, source_pointer, version.
        
        Args:
            props: Node properties dictionary
            document: Optional document for context
            clause: Optional clause for context
            context: Optional context dictionary with additional attributes
        
        Returns:
            Updated properties dictionary with standard attributes
        """
        # Extract standard attributes from context if provided
        if context:
            standard_attrs = [
                "jurisdiction", "governing_law", "effective_date", "time_period",
                "currency", "negotiability", "materiality_qualifier", "scope",
                "standard", "confidence", "source_pointer", "version"
            ]
            for attr in standard_attrs:
                if attr in context and attr not in props:
                    props[attr] = context[attr]
        
        # Extract from document if available
        if document:
            if hasattr(document, 'governing_law') and document.governing_law and "governing_law" not in props:
                props["governing_law"] = document.governing_law
            if hasattr(document, 'jurisdiction') and document.jurisdiction and "jurisdiction" not in props:
                props["jurisdiction"] = document.jurisdiction
            if hasattr(document, 'effective_date') and document.effective_date and "effective_date" not in props:
                props["effective_date"] = document.effective_date
            if hasattr(document, 'currency') and document.currency and "currency" not in props:
                props["currency"] = document.currency
        
        # Extract from clause if available
        if clause:
            if hasattr(clause, 'source_ref') and clause.source_ref and "source_pointer" not in props:
                props["source_pointer"] = clause.source_ref
            if hasattr(clause, 'version_number') and clause.version_number and "version" not in props:
                props["version"] = str(clause.version_number)
            
            # Extract standard attributes from clause content
            if hasattr(clause, 'content') and clause.content:
                clause_attrs = self._extract_standard_attributes_from_text(clause.content)
                for attr, value in clause_attrs.items():
                    if value and attr not in props:
                        props[attr] = value
        
        # Ensure confidence is set if not present
        if "confidence" not in props or props.get("confidence") is None:
            props["confidence"] = props.get("confidence_score", 1.0)
        
        return props
    
    def _extract_standard_attributes_from_text(
        self,
        text: str
    ) -> Dict[str, Any]:
        """
        Extract standard attributes from text using pattern matching.
        
        Extracts: negotiability, materiality_qualifier, scope, standard.
        
        Args:
            text: Text to extract from
        
        Returns:
            Dictionary with extracted attributes
        """
        attrs = {}
        text_lower = text.lower()
        
        # Extract negotiability (mandatory/preferred/fallback)
        if re.search(r'\b(must|shall|required|mandatory)\b', text_lower):
            attrs["negotiability"] = "mandatory"
        elif re.search(r'\b(preferred|should|recommended)\b', text_lower):
            attrs["negotiability"] = "preferred"
        elif re.search(r'\b(may|optional|fallback)\b', text_lower):
            attrs["negotiability"] = "fallback"
        
        # Extract materiality_qualifier (material/MAE/none)
        if re.search(r'\b(material adverse effect|MAE|material adverse)\b', text_lower, re.IGNORECASE):
            attrs["materiality_qualifier"] = "MAE"
        elif re.search(r'\b(material|materially)\b', text_lower):
            attrs["materiality_qualifier"] = "material"
        else:
            attrs["materiality_qualifier"] = "none"
        
        # Extract scope (group/affiliates/subsidiaries)
        if re.search(r'\b(group|affiliated? group)\b', text_lower):
            attrs["scope"] = "group"
        elif re.search(r'\b(affiliate|affiliates)\b', text_lower):
            attrs["scope"] = "affiliates"
        elif re.search(r'\b(subsidiary|subsidiaries)\b', text_lower):
            attrs["scope"] = "subsidiaries"
        
        # Extract standard (commercially reasonable efforts/best efforts/reasonable efforts)
        if re.search(r'\b(commercially reasonable efforts?|CRE)\b', text_lower, re.IGNORECASE):
            attrs["standard"] = "commercially reasonable efforts"
        elif re.search(r'\b(best efforts?)\b', text_lower):
            attrs["standard"] = "best efforts"
        elif re.search(r'\b(reasonable efforts?)\b', text_lower):
            attrs["standard"] = "reasonable efforts"
        
        return attrs
    
    def _prepare_decision_atom_properties(
        self,
        atom: DecisionAtom,
        document_id: str,
        matter_id: Optional[str],
        document: Optional[Document] = None
    ) -> Dict[str, Any]:
        """
        Prepare DecisionAtom properties for batch node creation.
        
        Args:
            atom: DecisionAtom object
            document_id: Document identifier
            matter_id: Optional matter identifier
            document: Optional document for standard attributes
        
        Returns:
            Dictionary of node properties
        """
        # Serialize metadata as JSON string for Neo4j storage
        import json
        metadata_str = json.dumps(atom.metadata) if isinstance(atom.metadata, dict) else str(atom.metadata)
        
        # Format value for description
        value_str = str(atom.value)
        if atom.value_type == "float" and isinstance(atom.value, (int, float)):
            # Format monetary values nicely
            if "price" in atom.name.lower() or "value" in atom.name.lower() or "amount" in atom.name.lower():
                try:
                    value_float = float(atom.value)
                    if value_float >= 1000000:
                        value_str = f"${value_float/1000000:.2f}M" if value_float % 1000000 == 0 else f"${value_float:,.2f}"
                    else:
                        value_str = f"${value_float:,.2f}" if value_float >= 1000 else str(atom.value)
                except (ValueError, TypeError):
                    value_str = str(atom.value)
        
        # Create description with actual value
        description = f"Decision Atom: {atom.name}\nValue: {value_str}\nType: {atom.value_type}"
        if atom.clause_id:
            description += f"\nSource Clause: {atom.clause_id}"
        if atom.source_ref:
            description += f"\nSource Reference: {atom.source_ref}"
        if atom.confidence_score < 1.0:
            description += f"\nConfidence: {atom.confidence_score:.2%}"
        
        atom_props = {
            "id": atom.atom_id,
            "atom_id": atom.atom_id,
            "name": atom.name,
            "value": str(atom.value),  # Convert to string for Neo4j
            "value_type": atom.value_type,
            "source_type": atom.source_type,
            "source_ref": atom.source_ref,
            "confidence_score": atom.confidence_score,
            "description": description,  # Add description with actual value
            "matter_id": matter_id,
            "document_id": document_id,  # Add document_id for direct querying
            "clause_id": atom.clause_id,
            "tenant_id": atom.tenant_id,
            "created_at": atom.created_at.isoformat() if hasattr(atom.created_at, 'isoformat') else str(atom.created_at),
            "updated_at": atom.updated_at.isoformat() if hasattr(atom.updated_at, 'isoformat') else str(atom.updated_at),
            "metadata": metadata_str  # Store as JSON string
        }
        
        # Add standard attributes
        context = {
            "confidence": atom.confidence_score,
            "source_pointer": atom.source_ref or atom.clause_id,
            "version": "1.0"  # Default version
        }
        atom_props = self._add_standard_attributes(atom_props, document=document, context=context)
        
        return atom_props
        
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
        Extract legal terms from a clause using dynamic patterns from repository.
        
        ENHANCED: Now uses patterns from document_type_repository and extracts
        ALL capitalized terms from definitions section (Clause 1.1).
        
        Args:
            clause: Clause object with content
        
        Returns:
            List of term dictionaries with 'name' and optional 'definition'
        """
        terms = []
        
        try:
            import re
            
            # Check if this is a definitions clause (Clause 1.1)
            is_definitions_clause = (
                "1.1" in (clause.title or "") or 
                "definition" in (clause.title or "").lower() or
                "definitions" in (clause.title or "").lower()
            )
            
            # For definitions clause, be more aggressive in extraction
            # Extract ALL capitalized terms, not just strict patterns
            
            # Pattern 1: "Term Name" means/means that/means the following: definition
            # ENHANCED: More flexible for definitions section
            pattern1 = r'"([^"]+)"\s+(?:shall\s+)?(?:have\s+the\s+)?means?\s+(?:that\s+)?(?:the\s+following:?\s+)?([^\.]{10,500})'
            matches1 = re.finditer(pattern1, clause.content, re.IGNORECASE)
            for match in matches1:
                term_name = match.group(1).strip()
                definition = match.group(2).strip() if match.group(2) else None
                
                # For definitions clause, be less strict
                min_def_length = 10 if is_definitions_clause else 20
                
                if (self._is_proper_defined_term(term_name) and 
                    definition and len(definition) >= min_def_length and
                    self._is_valid_extracted_name(term_name)):
                    terms.append({"name": term_name, "definition": definition})
                    logger.debug(f"Extracted DefinedTerm: '{term_name}' from clause {clause.id}")
            
            # Pattern 2: Term Name: definition (colon pattern)
            # ENHANCED: More flexible for definitions section
            pattern2 = r'(?:^|\n)([A-Z][A-Za-z0-9\s\'\-&]{2,60}):\s+([^\n]{10,500})'
            matches2 = re.finditer(pattern2, clause.content, re.MULTILINE)
            for match in matches2:
                term_name = match.group(1).strip()
                definition = match.group(2).strip() if match.group(2) else None
                
                # For definitions clause, be less strict
                min_def_length = 10 if is_definitions_clause else 20
                max_words = 10 if is_definitions_clause else 6
                
                if (self._is_proper_defined_term(term_name) and 
                    definition and len(definition) >= min_def_length and
                    len(term_name.split()) <= max_words and
                    self._is_valid_extracted_name(term_name)):
                    terms.append({"name": term_name, "definition": definition})
                    logger.debug(f"Extracted DefinedTerm (colon pattern): '{term_name}' from clause {clause.id}")
            
            # Pattern 3: For definitions clause, extract ALL capitalized terms
            # ENHANCED: Extract all capitalized terms from definitions section
            if is_definitions_clause:
                # Pattern: Capitalized term followed by definition
                # Match: "Business" means... or Business means... (with or without quotes)
                pattern3 = r'\b([A-Z][A-Za-z0-9\s\'\-&]{2,50})\s+(?:means|shall mean|is defined as|shall have the meaning)\s+([^\.]{10,500})'
                matches3 = re.finditer(pattern3, clause.content, re.IGNORECASE)
                for match in matches3:
                    term_name = match.group(1).strip()
                    definition = match.group(2).strip() if match.group(2) else None
                    
                    # Remove quotes if present
                    if term_name.startswith('"') and term_name.endswith('"'):
                        term_name = term_name[1:-1]
                    
                    # Skip if already extracted
                    if any(t['name'].lower() == term_name.lower() for t in terms):
                        continue
                    
                    if (self._is_proper_defined_term(term_name) and 
                        definition and len(definition) >= 10 and
                        self._is_valid_extracted_name(term_name)):
                        terms.append({"name": term_name, "definition": definition})
                        logger.debug(f"Extracted DefinedTerm (definitions clause): '{term_name}' from clause {clause.id}")
            
            # Pattern 4: Use patterns from repository if available
            if hasattr(self, '_current_document_title') and hasattr(self, '_current_document_type'):
                from config.document_type_repository import get_node_patterns
                defined_term_patterns = get_node_patterns(
                    document_title=self._current_document_title,
                    document_type=self._current_document_type,
                    node_type="DefinedTerm"
                )
                
                for pattern_dict in defined_term_patterns:
                    pattern_str = pattern_dict.get("pattern", "")
                    if not pattern_str:
                        continue
                    
                    try:
                        matches = re.finditer(pattern_str, clause.content, re.IGNORECASE | re.MULTILINE)
                        for match in matches:
                            # Extract name and definition based on pattern properties
                            props = pattern_dict.get("properties", {})
                            extract_name = props.get("extract_name")
                            extract_definition = props.get("extract_definition")
                            
                            if extract_name:
                                if isinstance(extract_name, int) and match.groups():
                                    term_name = match.group(extract_name).strip()
                                else:
                                    term_name = str(extract_name)
                            else:
                                term_name = match.group(0).strip()
                            
                            definition = None
                            if extract_definition and isinstance(extract_definition, int) and len(match.groups()) >= extract_definition:
                                definition = match.group(extract_definition).strip()
                            
                            # Skip if already extracted
                            if any(t['name'].lower() == term_name.lower() for t in terms):
                                continue
                            
                            if (self._is_proper_defined_term(term_name) and 
                                self._is_valid_extracted_name(term_name)):
                                terms.append({"name": term_name, "definition": definition or ""})
                                logger.debug(f"Extracted DefinedTerm (repository pattern): '{term_name}' from clause {clause.id}")
                    except Exception as e:
                        logger.debug(f"Error applying repository pattern {pattern_dict.get('pattern_id')}: {e}")
            
            # Remove duplicates
            seen = set()
            unique_terms = []
            for term in terms:
                term_key = term['name'].lower()
                if term_key not in seen:
                    seen.add(term_key)
                    unique_terms.append(term)
            
            if is_definitions_clause and unique_terms:
                logger.info(f"Extracted {len(unique_terms)} DefinedTerms from definitions clause {clause.id}")
            
            return unique_terms
            
        except Exception as e:
            logger.warning(f"Error in term extraction: {e}")
            import traceback
            traceback.print_exc()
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
    
    def _is_valid_extracted_name(self, name: str) -> bool:
        """
        Validate that an extracted name is not garbled OCR text.
        Similar to template extractor validation but for graph builder.
        
        Args:
            name: Name to validate
        
        Returns:
            True if valid, False if garbled
        """
        if not name or len(name.strip()) < 2:
            return False
        
        name = name.strip()
        
        # Reject if too long
        if len(name) > 100:
            return False
        
        # Reject if contains too many consecutive consonants (OCR garbling)
        if re.search(r'[bcdfghjklmnpqrstvwxyzBCDFGHJKLMNPQRSTVWXYZ]{5,}', name):
            # Allow exceptions for known valid terms
            valid_exceptions = ['Business', 'Purchase', 'Seller', 'Buyer', 'Closing', 'Working', 'Capital']
            if not any(term.lower() in name.lower() for term in valid_exceptions):
                return False
        
        # Reject if contains too many numbers
        if len(re.findall(r'\d', name)) > len(name) * 0.3:
            return False
        
        # Reject if mostly special characters
        special_char_count = len(re.findall(r'[^a-zA-Z0-9\s\-]', name))
        if special_char_count > len(name) * 0.3:
            return False
        
        # Reject common OCR garbage patterns
        if re.search(r'[aeiou]{4,}', name):  # Too many consecutive vowels
            return False
        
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
    
    def _process_clauses_parallel(
        self,
        clauses: List[Clause],
        document: Document,
        matter_id: Optional[str],
        document_type: Optional[str],
        max_workers: int
    ) -> List[Dict[str, Any]]:
        """
        Process multiple clauses in parallel for extraction.
        
        Args:
            clauses: List of clauses to process
            document: Document object
            matter_id: Optional matter ID
            document_type: Optional document type
            max_workers: Number of parallel workers
        
        Returns:
            List of result dictionaries, one per clause
        """
        results = []
        
        def process_single_clause(clause: Clause) -> Optional[Dict[str, Any]]:
            """Process a single clause and return extraction results"""
            try:
                return self._process_single_clause_extractions(
                    clause=clause,
                    document=document,
                    matter_id=matter_id,
                    document_type=document_type
                )
            except Exception as e:
                logger.warning(f"Error processing clause {clause.id} in parallel: {e}")
                return None
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_clause = {executor.submit(process_single_clause, clause): clause for clause in clauses}
            
            for future in as_completed(future_to_clause):
                clause = future_to_clause[future]
                try:
                    result = future.result()
                    if result:
                        results.append(result)
                except Exception as e:
                    logger.warning(f"Error getting result for clause {clause.id}: {e}")
        
        return results
    
    def _process_single_clause_extractions(
        self,
        clause: Clause,
        document: Document,
        matter_id: Optional[str],
        document_type: Optional[str]
    ) -> Dict[str, Any]:
        """
        Process extractions for a single clause (used in parallel processing).
        
        Returns:
            Dictionary with clause, nodes, relationships, extracted_nodes, and counts
        """
        result = {
            "clause": clause,
            "nodes": [],
            "relationships": [],
            "extracted_nodes": [],
            "embedding_tasks": [],
            "obligations_count": 0,
            "legal_concepts_count": 0
        }
        
        # Create clause node properties
        clause_content = clause.content[:5000]  # Limit content length
        clause_props = {
            "id": clause.id,
            "clause_id": clause.id,
            "title": clause.title,
            "clause_type": clause.clause_type,
            "content": clause_content,
            "description": f"{clause.title}\n\n{clause_content[:2000]}{'...' if len(clause.content) > 2000 else ''}",  # Description with content preview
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
        
        # Add standard attributes to clause
        clause_props = self._add_standard_attributes(
            clause_props,
            document=document,
            clause=clause,
            context={"version": "1", "source_pointer": clause.id}
        )
        
        result["nodes"].append({
            "node_type": NodeType.CLAUSE,
            "properties": clause_props,
            "label": None
        })
        
        result["extracted_nodes"].append({
            "node_type": "Clause",
            "name": clause.title,
            "id": clause.id,
            "clause_id": clause.id,
            "properties": clause_props
        })
        
        result["relationships"].append({
            "source_id": document.id,
            "target_id": clause.id,
            "edge_type": EdgeType.DOCUMENT_HAS_CLAUSE,
            "source_label": NodeType.DOCUMENT,
            "target_label": NodeType.CLAUSE,
            "properties": {}
        })
        
        # AUTOMATIC SELECTED_FROM edge creation: Link clause to ClauseTemplate
        try:
            # First, ensure template exists (create if it doesn't)
            if self.clause_template_creator:
                # Get Decision Atoms for this clause to determine inputs_required
                clause_atoms_query = """
                MATCH (c:Clause {id: $clause_id})
                OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
                RETURN COLLECT(DISTINCT da.name) as atom_names
                """
                atoms_result = self.neo4j.query(clause_atoms_query, {"clause_id": clause.id})
                inputs_required = atoms_result[0].get("atom_names", []) if atoms_result else []
                
                # Get dependencies (DefinedTerms)
                deps_query = """
                MATCH (c:Clause {id: $clause_id})
                OPTIONAL MATCH (c)-[:DEFINED_IN|REFERENCES]->(dt:DefinedTerm)
                RETURN COLLECT(DISTINCT dt.name) as dependencies
                """
                deps_result = self.neo4j.query(deps_query, {"clause_id": clause.id})
                dependencies = deps_result[0].get("dependencies", []) if deps_result else []
                
                template_id = self.clause_template_creator.ensure_template_exists(
                    clause_type=clause.clause_type,
                    inputs_required=inputs_required,
                    dependencies=dependencies
                )
            else:
                template_id = None
            
            # Get template (either existing or newly created)
            template = self.graph_layers_service.get_template_by_type(clause.clause_type)
            
            if template:
                # Create SELECTED_FROM edge with selection rationale
                selection_rationale = f"Clause type '{clause.clause_type}' matched template '{template.template_id}'"
                result["relationships"].append({
                    "source_id": clause.id,
                    "target_id": template.template_id,
                    "edge_type": EdgeType.SELECTED_FROM,
                    "source_label": NodeType.CLAUSE,
                    "target_label": NodeType.CLAUSE_TEMPLATE,
                    "properties": {
                        "selection_rationale": selection_rationale,
                        "clause_type": clause.clause_type,
                        "template_id": template.template_id,
                        "created_at": datetime.now().isoformat()
                    }
                })
                logger.debug(f"Created SELECTED_FROM edge: {clause.id} -> {template.template_id}")
        except Exception as e:
            logger.warning(f"Error creating SELECTED_FROM edge for clause {clause.id}: {e}")
        
        # Embedding task
        if self.embedding_service:
            embedding_text = f"{clause.title}\n{clause.content[:2000]}"
            result["embedding_tasks"].append({
                "clause_id": clause.id,
                "text": embedding_text
            })
        
        # Extract Terms (with caching) - Create DefinedTerm nodes
        try:
            terms = self._extract_terms_from_clause_cached(clause)
            logger.debug(f"🔍 [PARALLEL] Extracted {len(terms) if terms else 0} DefinedTerm candidates from clause {clause.id}")
            if terms:
                for term in terms:
                    term_name = term.get('name', '').strip()
                    definition = term.get('definition', '').strip()
                    
                    if not term_name:
                        logger.debug(f"⏭️ Skipped DefinedTerm - empty name in clause {clause.id}")
                        continue
                    
                    # Validate name is not just whitespace or too short
                    if len(term_name) < 2:
                        logger.debug(f"⏭️ Skipped DefinedTerm '{term_name}' (parallel) - name too short")
                        continue
                    
                    # CRITICAL: Apply filtering before creating DefinedTerm
                    should_create, canonical_name = self._should_create_ontology_node(
                        node_name=term_name,
                        node_type=NodeType.DEFINED_TERM,
                        document_id=document.id,
                        matter_id=matter_id,
                        document_type=document_type
                    )
                    
                    if not should_create:
                        logger.debug(f"⏭️ Skipped DefinedTerm '{term_name}' (parallel path) - filtered by reference ontology")
                        continue  # Skip this DefinedTerm
                    
                    # Use canonical name if different
                    if canonical_name and canonical_name != term_name:
                        term_name = canonical_name
                        logger.debug(f"✅ DefinedTerm '{term.get('name')}' -> '{canonical_name}' passed filtering (parallel path)")
                    
                    # Create DefinedTerm node properties
                    term_id = term.get("id", str(uuid.uuid4()))
                    term_props = {
                        "id": term_id,
                        "name": term_name,
                        "definition": definition,
                        "definition_source_clause": clause.id,
                        "page_number": clause.start_page if hasattr(clause, 'start_page') and clause.start_page else None,
                        "evidence_text": definition[:500] if definition else "",
                        "document_id": document.id,
                        "matter_id": matter_id,
                        "tenant_id": document.tenant_id,
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat()
                    }
                    
                    # Add canonical properties if matched reference ontology
                    if canonical_name:
                        term_props["canonical_name"] = canonical_name
                        term_props["is_canonical"] = True
                    
                    # Add to nodes to create
                    result["nodes"].append({
                        "node_type": NodeType.DEFINED_TERM,
                        "properties": term_props,
                        "label": None
                    })
                    
                    # Create DEFINED_IN relationship
                    result["relationships"].append({
                        "source_id": term_name,  # Use name as unique identifier
                        "target_id": clause.id,
                        "edge_type": EdgeType.DEFINED_IN,
                        "source_label": NodeType.DEFINED_TERM,
                        "target_label": NodeType.CLAUSE,
                        "properties": {}
                    })
                    
                    # Add to extracted nodes collection
                    result["extracted_nodes"].append({
                        "node_type": "DefinedTerm",
                        "name": term_name,
                        "definition": definition,
                        "clause_id": clause.id,
                        "properties": term_props
                    })
                
                logger.info(f"Extracted {len(terms)} DefinedTerms from clause {clause.id}: {[t.get('name') for t in terms]}")
            else:
                logger.debug(f"No DefinedTerms extracted from clause {clause.id}")
        except Exception as e:
            logger.warning(f"Error extracting terms from clause {clause.id}: {e}")
        
        # Extract Dynamic Nodes (with caching)
        try:
            dynamic_nodes = self._extract_dynamic_nodes_from_clause_cached(
                clause=clause,
                document=document,
                document_type=document_type
            )
            if dynamic_nodes:
                for dyn_node in dynamic_nodes:
                    result["extracted_nodes"].append({
                        "node_type": dyn_node.get("node_type", "Concept"),
                        "name": dyn_node.get("extract_name") or dyn_node.get("name") or "Unknown",
                        "id": dyn_node.get("id"),
                        "clause_id": clause.id,
                        "properties": dyn_node
                    })
        except Exception as e:
            logger.warning(f"Error extracting dynamic nodes from clause {clause.id}: {e}")
        
        # Extract Obligations (with caching)
        try:
            obligations = self._extract_obligations_cached(
                clause=clause,
                document_id=document.id,
                matter_id=matter_id
            )
            logger.debug(f"🔍 [PARALLEL] Extracted {len(obligations) if obligations else 0} Obligation candidates from clause {clause.id}")
            for obligation in obligations:
                obligation_name = obligation.get("name", "").strip()
                if not obligation_name:
                    logger.debug(f"⏭️ Skipped Obligation - empty name in clause {clause.id}")
                    continue
                
                # Validate name is not just whitespace or too short
                if len(obligation_name) < 2:
                    logger.debug(f"⏭️ Skipped Obligation '{obligation_name}' (parallel) - name too short")
                    continue
                
                # CRITICAL: Apply filtering before creating Obligation
                should_create, canonical_name = self._should_create_ontology_node(
                    node_name=obligation_name,
                    node_type=NodeType.OBLIGATION,
                    document_id=document.id,
                    matter_id=matter_id,
                    node_props=obligation,
                    document_type=document_type
                )
                
                if not should_create:
                    logger.debug(f"⏭️ Skipped Obligation '{obligation_name}' (parallel path) - filtered by reference ontology")
                    continue  # Skip this obligation
                
                # Update obligation with canonical name
                if canonical_name and canonical_name != obligation_name:
                    obligation["name"] = canonical_name
                    obligation["canonical_name"] = canonical_name
                    obligation["is_canonical"] = True
                    logger.debug(f"✅ Obligation '{obligation_name}' -> '{canonical_name}' passed filtering (parallel path)")
                
                result["nodes"].append({
                    "node_type": NodeType.OBLIGATION,
                    "properties": obligation,
                    "label": None
                })
                result["extracted_nodes"].append({
                    "node_type": "Obligation",
                    "name": obligation.get("name"),
                    "id": obligation.get("id"),
                    "properties": obligation
                })
                result["relationships"].append({
                    "source_id": clause.id,
                    "target_id": obligation.get("id"),
                    "edge_type": EdgeType.RELATES_TO,
                    "source_label": NodeType.CLAUSE,
                    "target_label": NodeType.OBLIGATION,
                    "properties": {}
                })
                result["obligations_count"] += 1
        except Exception as e:
            logger.warning(f"Error extracting obligations from clause {clause.id}: {e}")
        
        # Extract Legal Concepts (with caching)
        try:
            legal_concepts = self._extract_legal_concepts_cached(
                clause=clause,
                document_id=document.id,
                matter_id=matter_id
            )
            logger.debug(f"🔍 [PARALLEL] Extracted {len(legal_concepts) if legal_concepts else 0} LegalConcept candidates from clause {clause.id}")
            for concept in legal_concepts:
                concept_name = concept.get("name", "").strip()
                if not concept_name:
                    logger.debug(f"⏭️ Skipped LegalConcept - empty name in clause {clause.id}")
                    continue
                
                # Validate name is not just whitespace or too short
                if len(concept_name) < 2:
                    logger.debug(f"⏭️ Skipped LegalConcept '{concept_name}' (parallel) - name too short")
                    continue
                
                # CRITICAL: Apply filtering before creating LegalConcept
                should_create, canonical_name = self._should_create_ontology_node(
                    node_name=concept_name,
                    node_type=NodeType.LEGAL_CONCEPT,
                    document_id=document.id,
                    matter_id=matter_id,
                    node_props=concept,
                    document_type=document_type
                )
                
                if not should_create:
                    logger.debug(f"⏭️ Skipped LegalConcept '{concept_name}' (parallel path) - filtered by reference ontology")
                    continue  # Skip this legal concept
                
                # Update concept with canonical name
                if canonical_name and canonical_name != concept_name:
                    concept["name"] = canonical_name
                    concept["canonical_name"] = canonical_name
                    concept["is_canonical"] = True
                    logger.debug(f"✅ LegalConcept '{concept_name}' -> '{canonical_name}' passed filtering (parallel path)")
                
                result["nodes"].append({
                    "node_type": NodeType.LEGAL_CONCEPT,
                    "properties": concept,
                    "label": None
                })
                result["extracted_nodes"].append({
                    "node_type": "LegalConcept",
                    "name": concept.get("name"),
                    "id": concept.get("id"),
                    "properties": concept
                })
                result["relationships"].append({
                    "source_id": clause.id,
                    "target_id": concept.get("id"),
                    "edge_type": EdgeType.REFERENCED_IN,
                    "source_label": NodeType.CLAUSE,
                    "target_label": NodeType.LEGAL_CONCEPT,
                    "properties": {}
                })
                result["legal_concepts_count"] += 1
        except Exception as e:
            logger.warning(f"Error extracting legal concepts from clause {clause.id}: {e}")
        
        return result
    
    def _get_cache_key(self, content: str, extraction_type: str) -> str:
        """Generate cache key for clause content"""
        # Use hash of content for cache key
        content_hash = hashlib.md5(content[:1000].encode()).hexdigest()  # Use first 1000 chars
        return f"{extraction_type}:{content_hash}"
    
    def _extract_terms_from_clause_cached(self, clause: Clause) -> List[Dict[str, Any]]:
        """Extract terms with caching"""
        cache_key = self._get_cache_key(clause.content, "terms")
        if cache_key in self._extraction_cache:
            return self._extraction_cache[cache_key]
        
        result = self._extract_terms_from_clause(clause)
        
        # Cache result (with size limit)
        if len(self._extraction_cache) >= self._cache_max_size:
            # Remove oldest entry (simple FIFO)
            oldest_key = next(iter(self._extraction_cache))
            del self._extraction_cache[oldest_key]
        self._extraction_cache[cache_key] = result
        
        return result
    
    def _extract_dynamic_nodes_from_clause_cached(
        self,
        clause: Clause,
        document: Document,
        document_type: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract dynamic nodes with caching"""
        cache_key = self._get_cache_key(clause.content, f"dynamic:{document_type}")
        if cache_key in self._extraction_cache:
            return self._extraction_cache[cache_key]
        
        result = self._extract_dynamic_nodes_from_clause(clause, document, document_type)
        
        # Cache result
        if len(self._extraction_cache) >= self._cache_max_size:
            oldest_key = next(iter(self._extraction_cache))
            del self._extraction_cache[oldest_key]
        self._extraction_cache[cache_key] = result
        
        return result
    
    def _extract_obligations_cached(
        self,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract obligations with caching"""
        cache_key = self._get_cache_key(clause.content, "obligations")
        if cache_key in self._extraction_cache:
            return self._extraction_cache[cache_key]
        
        result = self.obligation_extractor.extract_from_clause(
            clause=clause,
            document_id=document_id,
            matter_id=matter_id
        )
        
        # Cache result
        if len(self._extraction_cache) >= self._cache_max_size:
            oldest_key = next(iter(self._extraction_cache))
            del self._extraction_cache[oldest_key]
        self._extraction_cache[cache_key] = result
        
        return result
    
    def _extract_legal_concepts_cached(
        self,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Extract legal concepts with caching"""
        cache_key = self._get_cache_key(clause.content, "legal_concepts")
        if cache_key in self._extraction_cache:
            return self._extraction_cache[cache_key]
        
        result = self.legal_concept_extractor.extract_from_clause(
            clause=clause,
            document_id=document_id,
            matter_id=matter_id
        )
        
        # Cache result
        if len(self._extraction_cache) >= self._cache_max_size:
            oldest_key = next(iter(self._extraction_cache))
            del self._extraction_cache[oldest_key]
        self._extraction_cache[cache_key] = result
        
        return result
    
    def _should_create_ontology_node(
        self,
        node_name: str,
        node_type: NodeType,
        document_id: str,
        matter_id: Optional[str] = None,
        node_props: Optional[Dict[str, Any]] = None,
        document_type: Optional[str] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        Apply all filtering strategies to determine if an ontology node should be created.
        
        Returns:
            (should_create: bool, canonical_name: Optional[str])
        """
        # Initialize filtering stats if not exists (thread-safe)
        if not hasattr(self, '_filtering_stats'):
            import threading
            if not hasattr(self, '_filtering_stats_lock'):
                self._filtering_stats_lock = threading.Lock()
            with self._filtering_stats_lock:
                if not hasattr(self, '_filtering_stats'):
                    self._filtering_stats = {
                        'total_candidates': 0,
                        'filtered_not_in_reference': 0,
                        'filtered_low_importance': 0,
                        'filtered_duplicate_existing': 0,
                        'passed_filters': 0
                    }
        
        # Structural nodes (Clause, DecisionAtom, Document, Matter) are always created
        structural_node_types = [NodeType.CLAUSE, NodeType.DECISION_ATOM, NodeType.DOCUMENT, NodeType.MATTER]
        if node_type in structural_node_types:
            return (True, node_name)
        
        original_name = node_name.strip()
        if not original_name:
            return (False, None)
        
        # Thread-safe increment
        if hasattr(self, '_filtering_stats_lock'):
            with self._filtering_stats_lock:
                self._filtering_stats['total_candidates'] += 1
        else:
            self._filtering_stats['total_candidates'] += 1
        logger.debug(f"🔍 Evaluating candidate: '{original_name}' ({node_type.value})")
        
        # STRATEGY 7: Node Type Consolidation - Map to reference ontology types
        original_node_type = node_type
        node_type = self.canonical_extractor.map_node_type_to_reference(node_type)
        
        # STRATEGY 1: Reference Ontology Matching (STRICT)
        canonical_match = self.canonical_extractor.matches_reference_ontology(original_name, node_type)
        
        # CRITICAL: Ensure stats exist before updating
        if not hasattr(self, '_filtering_stats'):
            import threading
            if not hasattr(self, '_filtering_stats_lock'):
                self._filtering_stats_lock = threading.Lock()
            with self._filtering_stats_lock:
                if not hasattr(self, '_filtering_stats'):
                    self._filtering_stats = {
                        'total_candidates': 0,
                        'filtered_not_in_reference': 0,
                        'filtered_low_importance': 0,
                        'filtered_duplicate_existing': 0,
                        'passed_filters': 0
                    }
        
        # Increment total candidates (thread-safe)
        stats_lock = getattr(self, '_filtering_stats_lock', None)
        if stats_lock:
            with stats_lock:
                self._filtering_stats['total_candidates'] += 1
        else:
            self._filtering_stats['total_candidates'] += 1
        
        if not canonical_match:
            # For LOI documents, be more lenient - allow nodes that are important for SPA generation
            # Check if this is an LOI document
            doc_type_val = node_props.get('document_type', '') if node_props else ''
            # Safe None check: ensure doc_type_val is not None before calling .lower()
            doc_type_val = doc_type_val if doc_type_val is not None else ''
            doc_type = document_type or (doc_type_val.lower() if doc_type_val else '')
            is_loi = doc_type and ('loi' in doc_type or 'letter of intent' in doc_type)
            
            # For LOI documents, allow certain node types even if not in reference ontology
            # These are important for SPA generation even if not in the reference ontology
            if is_loi:
                # Allow SPA module nodes, economic terms, and legal concepts from LOI
                allowed_types_for_loi = [
                    NodeType.CONSIDERATION, NodeType.REPRESENTATIONS_WARRANTIES,
                    NodeType.COVENANTS, NodeType.INDEMNITY_LIMITATIONS,
                    NodeType.DISCLOSURE_SCHEDULES, NodeType.ESCROW_ARRANGEMENT,
                    NodeType.SURVIVAL_PERIOD, NodeType.DEAL_STRUCTURE,
                    NodeType.EQUITY_INSTRUMENT, NodeType.CAP, NodeType.BASKET,
                    NodeType.ECONOMIC_TERM, NodeType.LEGAL_CONCEPT,
                    NodeType.CONDITION_PRECEDENT, NodeType.OBLIGATION
                ]
                
                if node_type in allowed_types_for_loi:
                    # Allow this node even though it's not in reference ontology
                    logger.debug(f"✅ Allowing LOI node '{original_name}' ({node_type.value}) - important for SPA generation")
                    # Continue to importance check
                else:
                    # Still filter non-essential nodes
                    if stats_lock:
                        with stats_lock:
                            self._filtering_stats['filtered_not_in_reference'] += 1
                    else:
                        self._filtering_stats['filtered_not_in_reference'] += 1
                    logger.info(f"⏭️ Filtered node '{original_name}' ({node_type.value}) - not in reference ontology")
                    return (False, None)
            else:
                # For non-LOI documents, strict filtering
                if stats_lock:
                    with stats_lock:
                        self._filtering_stats['filtered_not_in_reference'] += 1
                else:
                    self._filtering_stats['filtered_not_in_reference'] += 1
                logger.info(f"⏭️ Filtered node '{original_name}' ({node_type.value}) - not in reference ontology")
                return (False, None)
        
        # STRATEGY 3: Importance-Based Filtering
        importance = self.canonical_extractor.get_node_importance(canonical_match, node_type)
        if importance and importance not in ['CRITICAL', 'HIGH']:
            if stats_lock:
                with stats_lock:
                    self._filtering_stats['filtered_low_importance'] += 1
            else:
                self._filtering_stats['filtered_low_importance'] += 1
            logger.info(f"⏭️ Filtered node '{canonical_match}' - importance '{importance}' is not CRITICAL or HIGH")
            return (False, None)
        
        # STRATEGY 4: Aggressive Pre-Creation Deduplication - Check Neo4j before creating
        existing_node = self.canonical_extractor.check_node_exists_in_neo4j(
            node_name=canonical_match,
            node_type=node_type,
            document_id=document_id,
            matter_id=matter_id,
            similarity_threshold=0.85
        )
        
        if existing_node:
            if stats_lock:
                with stats_lock:
                    self._filtering_stats['filtered_duplicate_existing'] += 1
            else:
                self._filtering_stats['filtered_duplicate_existing'] += 1
            logger.info(f"⏭️ Filtered node '{canonical_match}' - similar node already exists: '{existing_node.get('name')}'")
            return (False, None)
        
        # Node passed all filters - should be created
        if stats_lock:
            with stats_lock:
                self._filtering_stats['passed_filters'] += 1
        else:
            self._filtering_stats['passed_filters'] += 1
        logger.debug(f"✅ Node '{original_name}' -> '{canonical_match}' passed all filters (importance: {importance or 'N/A'})")
        return (True, canonical_match)
    
    def _create_dynamic_nodes(
        self,
        nodes: List[Dict[str, Any]],
        clause_id: str,
        document_id: str,
        summary: Dict[str, Any],
        matter_id: Optional[str] = None,
        document_type: Optional[str] = None
    ) -> int:
        """
        Create dynamic nodes from extracted data with comprehensive filtering and logging.
        
        Returns:
            Number of nodes actually created
        """
        # Track node creation statistics
        stats = {
            "total_candidates": len(nodes),
            "skipped_no_name": 0,
            "skipped_not_in_reference": 0,
            "skipped_low_importance": 0,
            "skipped_duplicate_existing": 0,
            "skipped_duplicate_batch": 0,
            "created": 0,
            "by_type": {}
        }
        
        logger.info(f"📊 _create_dynamic_nodes: Processing {len(nodes)} candidate nodes for clause {clause_id}")
        
        created_count = 0
        
        # DEDUPLICATION: Track nodes by type+name to prevent duplicates in this batch
        seen_nodes = {}  # key: (node_type, normalized_name) -> node_data
        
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
                    from services.ontology.ontology_metadata_service import format_evidence_text, classify_ontology_layer
                    node_props["evidence_text"] = node_data["evidence_text"]
                    # Store first/last words in proper format
                    evidence_first_10, evidence_last_5 = format_evidence_text(node_data["evidence_text"])
                    node_props["evidence_text_first_10_words"] = evidence_first_10
                    node_props["evidence_text_last_5_words"] = evidence_last_5
                
                # Add page number if available
                if "page_number" in node_data:
                    node_props["page_number"] = node_data["page_number"]
                
                # Add ontology layer classification
                from services.ontology.ontology_metadata_service import classify_ontology_layer
                node_props["ontology_layer"] = classify_ontology_layer(node_type)
                
                # Add phase tracking
                node_props["added_in_phase"] = node_data.get("added_in_phase", "Phase 1")
                
                # VALIDATION: Ensure node has a name before creation
                if not node_props.get("name"):
                    # Try to generate a name from available properties
                    name_candidates = [
                        node_data.get("extract_name"),
                        node_data.get("name"),
                        node_data.get("description"),
                        node_data.get("party_obligor"),
                        f"{node_type.value}_{node_data.get('pattern_id', 'unknown')}"
                    ]
                    generated_name = next((n for n in name_candidates if n and str(n).strip()), None)
                    
                    if generated_name:
                        node_props["name"] = str(generated_name).strip()[:200]  # Limit length
                        logger.debug(f"Generated name for node: {node_props['name']} (pattern: {node_data.get('pattern_id', 'unknown')})")
                    else:
                        stats["skipped_no_name"] += 1
                        logger.debug(f"⏭️ Skipping node - no name available (pattern: {node_data.get('pattern_id', 'unknown')}, type: {node_type.value})")
                        continue
                
                # STRATEGY 7: Node Type Consolidation - Map to reference ontology types
                original_node_type = node_type
                node_type = self.canonical_extractor.map_node_type_to_reference(node_type)
                if node_type != original_node_type:
                    logger.debug(f"Mapped node type: {original_node_type.value} -> {node_type.value}")
                
                # CRITICAL: Use centralized filtering logic to ensure stats accumulate properly
                # Only apply to ontology nodes (not structural nodes like Clause, DecisionAtom, Document, Matter)
                structural_node_types = [NodeType.CLAUSE, NodeType.DECISION_ATOM, NodeType.DOCUMENT, NodeType.MATTER]
                if node_type not in structural_node_types:
                    original_name = node_props.get("name", "").strip()
                    if not original_name:
                        stats["skipped_no_name"] += 1
                        continue
                    
                    # Use centralized filtering method to ensure stats accumulate
                    # Get document_type from node_props or use passed parameter
                    doc_type_val = node_props.get('document_type', '') if node_props else ''
                    # Safe None check: ensure doc_type_val is not None before calling .lower()
                    doc_type_val = doc_type_val if doc_type_val is not None else ''
                    doc_type = document_type or (doc_type_val.lower() if doc_type_val else '')
                    should_create, canonical_name = self._should_create_ontology_node(
                        node_name=original_name,
                        node_type=node_type,
                        document_id=document_id,
                        matter_id=matter_id,
                        node_props=node_props,
                        document_type=doc_type
                    )
                    
                    if not should_create:
                        # Node was filtered - stats already updated in _should_create_ontology_node
                        # Update local stats for summary
                        if not canonical_name:
                            stats["skipped_not_in_reference"] += 1
                        logger.debug(f"⏭️ Skipping dynamic node '{original_name}' ({node_type.value}) - filtered")
                        continue
                    
                    # Node passed filtering - use canonical name
                    if canonical_name and canonical_name != original_name:
                        node_props["name"] = canonical_name
                        node_props["canonical_name"] = canonical_name
                        node_props["is_canonical"] = True
                        logger.debug(f"✅ Dynamic node '{original_name}' -> '{canonical_name}' passed filtering")
                
                # DEDUPLICATION: Check if we've already seen a similar node in this batch
                node_name = node_props.get("name", "").strip().lower()
                dedup_key = (node_type.value, node_name)
                
                if dedup_key in seen_nodes:
                    # Duplicate detected - skip creation but log it
                    stats["skipped_duplicate_batch"] += 1
                    logger.debug(f"⏭️ Skipping duplicate node in batch: {node_type.value} '{node_props.get('name')}' (already seen)")
                    continue
                
                seen_nodes[dedup_key] = node_data
                
                # Create node in Neo4j
                node_id = self.neo4j.create_node(node_type, node_props)
                
                if node_id:
                    created_count += 1
                    stats["created"] += 1
                    stats["by_type"][node_type.value] = stats["by_type"].get(node_type.value, 0) + 1
                    summary["nodes_created"] += 1
                    logger.debug(f"✅ Created node: {node_props.get('name')} ({node_type.value})")
                    
                    # Create relationship from clause to extracted node
                    # Determine appropriate edge type based on node type
                    edge_type = self._get_edge_type_for_node(node_type)
                    
                    if edge_type:
                        from services.ontology.ontology_metadata_service import format_evidence_text
                        from services.ontology.edge_property_inferencer import EdgePropertyInferencer
                        
                        # Format evidence text
                        evidence_text = node_data.get("evidence_text", "")
                        evidence_first_10, evidence_last_5 = format_evidence_text(evidence_text)
                        
                        # Infer edge properties
                        edge_inferencer = EdgePropertyInferencer()
                        inferred_props = edge_inferencer.infer_all_properties(
                            edge_type, NodeType.CLAUSE, node_type
                        )
                        
                        self.neo4j.create_relationship(
                            source_id=clause_id,
                            target_id=node_props["id"],
                            edge_type=edge_type,
                            source_label=NodeType.CLAUSE,
                            target_label=node_type,
                            properties={
                                "extraction_confidence": node_data.get("confidence", 0.7),
                                "clause_reference": clause_id,
                                "evidence_text": evidence_text[:200] if evidence_text else "",
                                "evidence_text_first_10_words": evidence_first_10,
                                "evidence_text_last_5_words": evidence_last_5,
                                "page_number": node_data.get("page_number"),
                                "cardinality": inferred_props.get("cardinality", "1:N"),
                                "temporal_logic": inferred_props.get("temporal_logic", "Static"),
                                "causal_dependency": inferred_props.get("causal_dependency", "None"),
                                "status": "Phase 1",
                            }
                        )
                        summary["edges_created"] += 1
                    
                    logger.debug(f"Created dynamic node: {node_type.value} - {node_props.get('name', node_props.get('id'))}")
                
            except Exception as e:
                import traceback
                error_details = traceback.format_exc()
                # Only log full traceback if it's a NoneType.lower() error (for debugging)
                if "'NoneType' object has no attribute 'lower'" in str(e):
                    logger.warning(f"Error creating dynamic node (NoneType.lower): {e}")
                    logger.debug(f"Full traceback: {error_details}")
                else:
                    logger.warning(f"Error creating dynamic node: {e}")
                continue
        
        # Log comprehensive statistics
        logger.info(f"📊 _create_dynamic_nodes Summary for clause {clause_id}:")
        logger.info(f"   Total candidates: {stats['total_candidates']}")
        logger.info(f"   ✅ Created: {stats['created']}")
        logger.info(f"   ⏭️ Skipped - no name: {stats['skipped_no_name']}")
        logger.info(f"   ⏭️ Skipped - not in reference: {stats['skipped_not_in_reference']}")
        logger.info(f"   ⏭️ Skipped - low importance: {stats['skipped_low_importance']}")
        logger.info(f"   ⏭️ Skipped - duplicate existing: {stats['skipped_duplicate_existing']}")
        logger.info(f"   ⏭️ Skipped - duplicate in batch: {stats['skipped_duplicate_batch']}")
        
        # CRITICAL: Note that filtering stats are accumulated in _filtering_stats via _should_create_ontology_node
        # The local stats here are for this method's summary only
        if stats['by_type']:
            logger.info(f"   Created by type: {stats['by_type']}")
        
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
    
    def _extract_comprehensive_relationships(
        self,
        document_id: str,
        matter_id: Optional[str],
        clauses: List[Clause]
    ) -> Dict[str, Any]:
        """
        Extract comprehensive relationships between nodes.
        
        Creates relationships:
        - INCLUDED_IN (EconomicTerm -> EconomicTerm)
        - CALCULATED_FROM (EconomicTerm -> EconomicTerm)
        - SURVIVES_UNTIL (Obligation/Warranty -> TimingConcept)
        - DUE_AT (Obligation -> TimingConcept)
        - QUALIFIES (Qualifier -> Warranty/Clause)
        - LIMITS (Qualifier -> Warranty/Clause)
        """
        summary = {
            "total_created": 0,
            "economic_relationships": 0,
            "temporal_relationships": 0,
            "qualifier_relationships": 0
        }
        
        try:
            # 1. Economic Term Relationships (INCLUDED_IN, CALCULATED_FROM)
            # Optimized query to avoid cartesian product by using a single MATCH with WHERE filter
            economic_query = """
            MATCH (et1:EconomicTerm)
            WHERE et1.document_id = $document_id
            WITH et1
            MATCH (et2:EconomicTerm)
            WHERE et2.document_id = $document_id
              AND et1.name <> et2.name
              AND et1.id < et2.id
            RETURN et1.name as source_name, et2.name as target_name, et1.id as source_id, et2.id as target_id
            """
            economic_terms = self.neo4j.query(economic_query, {"document_id": document_id})
            
            # Pattern matching for economic relationships
            for term1 in economic_terms:
                source_name = term1.get("source_name", "").lower()
                target_name = term1.get("target_name", "").lower()
                
                # INCLUDED_IN: WorkingCapital, NetDebt included in PurchasePrice
                if any(x in source_name for x in ["working capital", "net debt", "adjustment"]) and \
                   any(x in target_name for x in ["purchase price", "enterprise value", "price"]):
                    try:
                        self.neo4j.create_relationship(
                            source_id=term1.get("source_id"),
                            target_id=term1.get("target_id"),
                            edge_type=EdgeType.INCLUDED_IN,
                            source_label=NodeType.ECONOMIC_TERM,
                            target_label=NodeType.ECONOMIC_TERM,
                            properties={"inferred": True, "confidence": 0.85}
                        )
                        summary["economic_relationships"] += 1
                        summary["total_created"] += 1
                    except Exception:
                        pass
                
                # CALCULATED_FROM: PurchasePrice calculated from EnterpriseValue + adjustments
                if any(x in source_name for x in ["purchase price", "price"]) and \
                   any(x in target_name for x in ["enterprise value", "working capital", "net debt"]):
                    try:
                        self.neo4j.create_relationship(
                            source_id=term1.get("source_id"),
                            target_id=term1.get("target_id"),
                            edge_type=EdgeType.CALCULATED_FROM,
                            source_label=NodeType.ECONOMIC_TERM,
                            target_label=NodeType.ECONOMIC_TERM,
                            properties={"inferred": True, "confidence": 0.85}
                        )
                        summary["economic_relationships"] += 1
                        summary["total_created"] += 1
                    except Exception:
                        pass
            
            # 2. Temporal Relationships (SURVIVES_UNTIL, DUE_AT)
            temporal_query = """
            MATCH (obl:Obligation)
            WHERE obl.document_id = $document_id
            OPTIONAL MATCH (tc:TimingConcept)
            WHERE tc.document_id = $document_id
            RETURN obl.id as obligation_id, obl.name as obligation_name, 
                   tc.id as timing_id, tc.name as timing_name
            """
            temporal_results = self.neo4j.query(temporal_query, {"document_id": document_id})
            
            for result in temporal_results:
                obl_id = result.get("obligation_id")
                timing_id = result.get("timing_id")
                
                if obl_id and timing_id:
                    # Check clause content for survival language
                    clause_content = "\n".join([c.content for c in clauses])
                    if re.search(r'survive|survival', clause_content, re.IGNORECASE):
                        try:
                            self.neo4j.create_relationship(
                                source_id=obl_id,
                                target_id=timing_id,
                                edge_type=EdgeType.SURVIVES_UNTIL,
                                source_label=NodeType.OBLIGATION,
                                target_label=NodeType.TIMING_CONCEPT,
                                properties={"inferred": True, "confidence": 0.8}
                            )
                            summary["temporal_relationships"] += 1
                            summary["total_created"] += 1
                        except Exception:
                            pass
            
            # 3. Qualifier Relationships (QUALIFIES, LIMITS)
            qualifier_query = """
            MATCH (q:Qualifier)
            WHERE q.document_id = $document_id
            OPTIONAL MATCH (c:Clause)
            WHERE c.document_id = $document_id
            RETURN q.id as qualifier_id, q.name as qualifier_name, 
                   c.id as clause_id, c.title as clause_title
            """
            qualifier_results = self.neo4j.query(qualifier_query, {"document_id": document_id})
            
            for result in qualifier_results:
                qualifier_id = result.get("qualifier_id")
                clause_id = result.get("clause_id")
                
                if qualifier_id and clause_id:
                    # Check if clause contains warranty language
                    clause = next((c for c in clauses if c.id == clause_id), None)
                    if clause and re.search(r'warranty|representation', clause.content, re.IGNORECASE):
                        try:
                            self.neo4j.create_relationship(
                                source_id=qualifier_id,
                                target_id=clause_id,
                                edge_type=EdgeType.QUALIFIES,
                                source_label=NodeType.QUALIFIER,
                                target_label=NodeType.CLAUSE,
                                properties={"inferred": True, "confidence": 0.85}
                            )
                            summary["qualifier_relationships"] += 1
                            summary["total_created"] += 1
                        except Exception:
                            pass
            
        except Exception as e:
            logger.warning(f"Error in comprehensive relationship extraction: {e}")
        
        return summary
    
    def _normalize_entities(self, document_id: str) -> Dict[str, Any]:
        """
        Normalize and merge duplicate entities (e.g., "Seller", "Theeellr S", "rSeell").
        
        Uses fuzzy matching and common patterns to identify duplicates.
        """
        summary = {"merged_count": 0}
        
        try:
            # Get all Party nodes for this document
            party_query = """
            MATCH (p:Party)
            WHERE p.document_id = $document_id
            RETURN p.id as party_id, p.name as party_name
            """
            parties = self.neo4j.query(party_query, {"document_id": document_id})
            
            # Group parties by normalized name
            normalized_groups = {}
            for party in parties:
                name = party.get("party_name", "").strip()
                if not name:
                    continue
                
                # Normalize name (lowercase, remove extra spaces, common OCR errors)
                normalized = name.lower().strip()
                normalized = re.sub(r'\s+', ' ', normalized)  # Remove extra spaces
                normalized = re.sub(r'[^\w\s]', '', normalized)  # Remove punctuation
                
                # Common OCR error patterns
                ocr_corrections = {
                    "theeellr": "seller",
                    "rseell": "seller",
                    "buyer": "buyer",
                    "seler": "seller",
                    "byuer": "buyer"
                }
                
                for error, correct in ocr_corrections.items():
                    if error in normalized:
                        normalized = normalized.replace(error, correct)
                
                # Group by normalized name
                if normalized not in normalized_groups:
                    normalized_groups[normalized] = []
                normalized_groups[normalized].append({
                    "id": party.get("party_id"),
                    "original_name": name
                })
            
            # Merge duplicates (keep first, merge relationships to others)
            for normalized_name, party_list in normalized_groups.items():
                if len(party_list) > 1:
                    # Keep the first party as canonical
                    canonical_party = party_list[0]
                    duplicates = party_list[1:]
                    
                    logger.info(f"Merging {len(duplicates)} duplicate parties into '{canonical_party['original_name']}'")
                    
                    for duplicate in duplicates:
                        # Merge relationships from duplicate to canonical
                        merge_query = """
                        MATCH (dup:Party {id: $dup_id})
                        MATCH (canon:Party {id: $canon_id})
                        WITH dup, canon
                        OPTIONAL MATCH (dup)-[r]->(target)
                        WHERE NOT EXISTS((canon)-[:OBLIGATED_TO|PARTY_TO|BACKED_BY]->(target))
                        CREATE (canon)-[r2:OBLIGATED_TO|PARTY_TO|BACKED_BY {
                            created_by: 'entity_normalization',
                            merged_from: dup.id
                        }]->(target)
                        WITH dup, canon
                        OPTIONAL MATCH (source)-[r]->(dup)
                        WHERE NOT EXISTS((source)-[:OBLIGATED_TO|PARTY_TO|BACKED_BY]->(canon))
                        CREATE (source)-[r2:OBLIGATED_TO|PARTY_TO|BACKED_BY {
                            created_by: 'entity_normalization',
                            merged_from: dup.id
                        }]->(canon)
                        WITH dup
                        DELETE dup
                        RETURN count(*) as merged
                        """
                        try:
                            result = self.neo4j.query(merge_query, {
                                "dup_id": duplicate["id"],
                                "canon_id": canonical_party["id"]
                            })
                            if result:
                                summary["merged_count"] += 1
                        except Exception as e:
                            logger.warning(f"Error merging party {duplicate['original_name']}: {e}")
            
        except Exception as e:
            logger.warning(f"Error in entity normalization: {e}")
        
        return summary
    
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
    
    # ============================================================================
    # PHASE 1.4: Evidence Tracking Utilities
    # ============================================================================
    
    def _format_evidence_text(self, text: str) -> Tuple[str, str]:
        """
        Format evidence text into first 10 words and last 5 words.
        
        Args:
            text: Full evidence text
            
        Returns:
            Tuple of (first_10_words, last_5_words)
        """
        from services.ontology.ontology_metadata_service import format_evidence_text
        return format_evidence_text(text)
    
    def _count_references_in_document(self, node_name: str, document_content: str) -> int:
        """
        Count how many times a node name is referenced in the document.
        
        Args:
            node_name: Name of the node to count references for
            document_content: Full document content
            
        Returns:
            Number of references found
        """
        if not node_name or not document_content:
            return 0
        
        # Create pattern to match the node name (case-insensitive, word boundaries)
        # Handle special characters and quoted terms
        escaped_name = re.escape(node_name)
        
        # Pattern: word boundary, then the name (possibly quoted), then word boundary or punctuation
        patterns = [
            rf'\b{escaped_name}\b',  # Standard word boundary match
            rf'"{escaped_name}"',  # Quoted term
            rf'\({escaped_name}\)',  # Parenthesized term
        ]
        
        count = 0
        for pattern in patterns:
            matches = re.findall(pattern, document_content, re.IGNORECASE)
            count += len(matches)
        
        # Deduplicate by position to avoid double-counting
        all_positions = set()
        for pattern in patterns:
            for match in re.finditer(pattern, document_content, re.IGNORECASE):
                # Use position range to deduplicate overlapping matches
                pos_range = (match.start(), match.end())
                all_positions.add(pos_range)
        
        return len(all_positions)
    
    def _classify_importance(self, node_name: str, usage_count: int) -> str:
        """
        Classify importance level based on usage count and node type.
        
        Args:
            node_name: Name of the node
            usage_count: Number of references
            
        Returns:
            Importance level: "CRITICAL", "HIGH", "MEDIUM", "LOW"
        """
        from services.ontology.ontology_metadata_service import determine_critical_importance
        from config.ontology_schema import NodeType
        
        # Try to infer node type from name (simplified)
        node_type = NodeType.DEFINED_TERM  # Default
        
        # Check for common patterns
        name_lower = node_name.lower()
        if any(term in name_lower for term in ['party', 'seller', 'buyer', 'guarantor']):
            node_type = NodeType.PARTY
        elif any(term in name_lower for term in ['price', 'capital', 'debt', 'value', 'payment']):
            node_type = NodeType.ECONOMIC_TERM
        elif any(term in name_lower for term in ['obligation', 'warranty', 'covenant']):
            node_type = NodeType.OBLIGATION
        elif any(term in name_lower for term in ['concept', 'effect', 'breach']):
            node_type = NodeType.LEGAL_CONCEPT
        
        return determine_critical_importance(node_type, usage_count, is_ontology_node=False)
    
    # ============================================================================
    # PHASE 2.2: Temporal and Causal Chains Builder
    # ============================================================================
    
    def build_temporal_chains(self, document_id: str, matter_id: Optional[str] = None) -> Dict[str, Any]:
        """
        PHASE 2.2: Build temporal and causal relationship chains.
        
        Creates:
        1. Pre-Closing chains: ConditionPrecedent → REQUIRED_FOR → Closing
        2. At-Closing chains: PaymentObligation → DUE_AT → EffectiveTime
        3. Post-Closing chains: Warranty → SURVIVES_UNTIL → SurvivalPeriod
        4. Covenant termination: Covenant → TERMINATES_UPON → Closing
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            Summary of temporal chains created
        """
        logger.info(f"Building temporal and causal chains for document: {document_id}")
        
        summary = {
            "pre_closing_chains": 0,
            "at_closing_chains": 0,
            "post_closing_chains": 0,
            "covenant_terminations": 0,
            "total_chains": 0
        }
        
        try:
            # 1. Pre-Closing chain: ConditionPrecedent → REQUIRED_FOR → Closing
            pre_closing_count = self._build_pre_closing_chains(document_id, matter_id)
            summary["pre_closing_chains"] = pre_closing_count
            
            # 2. At-Closing chain: PaymentObligation → DUE_AT → EffectiveTime
            at_closing_count = self._build_at_closing_chains(document_id, matter_id)
            summary["at_closing_chains"] = at_closing_count
            
            # 3. Post-Closing chain: Warranty → SURVIVES_UNTIL → SurvivalPeriod
            post_closing_count = self._build_post_closing_chains(document_id, matter_id)
            summary["post_closing_chains"] = post_closing_count
            
            # 4. Covenant termination: Covenant → TERMINATES_UPON → Closing
            covenant_count = self._build_covenant_terminations(document_id, matter_id)
            summary["covenant_terminations"] = covenant_count
            
            summary["total_chains"] = (
                pre_closing_count + at_closing_count + 
                post_closing_count + covenant_count
            )
            
            logger.info(f"Temporal chains built: {summary['total_chains']} chains "
                       f"(Pre: {pre_closing_count}, At: {at_closing_count}, "
                       f"Post: {post_closing_count}, Covenants: {covenant_count})")
            
        except Exception as e:
            logger.error(f"Error building temporal chains: {e}", exc_info=True)
        
        return summary
    
    def _build_pre_closing_chains(self, document_id: str, matter_id: Optional[str] = None) -> int:
        """Build Pre-Closing chains: ConditionPrecedent → REQUIRED_FOR → Closing"""
        count = 0
        
        # Find all ConditionPrecedent nodes
        cp_query = """
        MATCH (cp:ConditionPrecedent)
        WHERE cp.document_id = $document_id
        RETURN cp.id as cp_id, cp.name as cp_name, cp.waivable as waivable
        """
        
        cp_results = self.neo4j.query(cp_query, {"document_id": document_id})
        if not cp_results:
            logger.debug("No ConditionPrecedent nodes found for pre-closing chains")
            return 0
        
        # Find or create Closing EventConcept
        closing_query = """
        MATCH (closing:EventConcept)
        WHERE closing.document_id = $document_id
          AND (toLower(closing.name) CONTAINS 'closing' OR closing.event_type = 'closing')
        RETURN closing.id as closing_id, closing.name as closing_name
        LIMIT 1
        """
        
        closing_result = self.neo4j.query(closing_query, {"document_id": document_id})
        
        if not closing_result:
            # Create Closing EventConcept if it doesn't exist
            import uuid
            from datetime import datetime
            closing_id = str(uuid.uuid4())
            closing_props = {
                "id": closing_id,
                "event_id": closing_id,
                "name": "Closing",
                "event_type": "closing",
                "document_id": document_id,
                "tenant_id": "default",
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat()
            }
            if matter_id:
                closing_props["matter_id"] = matter_id
            
            self.neo4j.create_node(NodeType.EVENT_CONCEPT, closing_props)
            closing_id_to_use = closing_id
            logger.debug("Created Closing EventConcept node")
        else:
            closing_id_to_use = closing_result[0]["closing_id"]
        
        # Create REQUIRED_FOR relationships
        for cp in cp_results:
            cp_id = cp["cp_id"]
            # Handle missing waivable property - default to True
            waivable = cp.get("waivable")
            if waivable is None:
                waivable = True
            
            # Check if relationship already exists
            check_query = """
            MATCH (cp:ConditionPrecedent {id: $cp_id})-[r:REQUIRED_FOR]->(closing:EventConcept {id: $closing_id})
            RETURN r
            LIMIT 1
            """
            existing = self.neo4j.query(check_query, {"cp_id": cp_id, "closing_id": closing_id_to_use})
            
            if not existing:
                # Infer edge properties
                edge_props = self.edge_property_inferencer.infer_all_properties(
                    edge_type=EdgeType.REQUIRED_FOR,
                    source_node_type=NodeType.CONDITION_PRECEDENT,
                    target_node_type=NodeType.EVENT_CONCEPT
                )
                edge_props["can_be_waived"] = waivable
                edge_props["temporal_logic"] = "Pre-Closing"
                edge_props["causal_dependency"] = "Blocking"
                
                success = self.neo4j.create_relationship(
                    source_id=cp_id,
                    target_id=closing_id_to_use,
                    edge_type=EdgeType.REQUIRED_FOR,
                    source_label=NodeType.CONDITION_PRECEDENT,
                    target_label=NodeType.EVENT_CONCEPT,
                    properties=edge_props
                )
                
                if success:
                    count += 1
                    logger.debug(f"Created REQUIRED_FOR: {cp.get('cp_name')} → Closing")
        
        return count
    
    def _build_at_closing_chains(self, document_id: str, matter_id: Optional[str] = None) -> int:
        """Build At-Closing chains: PaymentObligation → DUE_AT → EffectiveTime"""
        count = 0
        
        # Find PaymentObligation nodes
        payment_query = """
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
          AND (toLower(obl.name) CONTAINS 'payment' OR toLower(obl.description) CONTAINS 'payment')
        RETURN obl.id as obl_id, obl.name as obl_name
        """
        
        payment_results = self.neo4j.query(payment_query, {"document_id": document_id})
        if not payment_results:
            logger.debug("No PaymentObligation nodes found for at-closing chains")
            return 0
        
        # Find or create EffectiveTime TimingConcept
        effective_time_query = """
        MATCH (et:TimingConcept)
        WHERE et.document_id = $document_id
          AND (toLower(et.name) CONTAINS 'effective' OR toLower(et.name) CONTAINS 'effective time')
        RETURN et.id as et_id, et.name as et_name
        LIMIT 1
        """
        
        et_result = self.neo4j.query(effective_time_query, {"document_id": document_id})
        
        if not et_result:
            # Create EffectiveTime if it doesn't exist
            import uuid
            from datetime import datetime
            et_id = str(uuid.uuid4())
            et_props = {
                "id": et_id,
                "name": "EffectiveTime",
                "timing_type": "effective_time",
                "document_id": document_id,
                "tenant_id": "default",
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat()
            }
            if matter_id:
                et_props["matter_id"] = matter_id
            
            self.neo4j.create_node(NodeType.TIMING_CONCEPT, et_props)
            et_id_to_use = et_id
            logger.debug("Created EffectiveTime TimingConcept node")
        else:
            et_id_to_use = et_result[0]["et_id"]
        
        # Create DUE_AT relationships
        for payment in payment_results:
            obl_id = payment["obl_id"]
            
            # Check if relationship already exists
            check_query = """
            MATCH (obl:Obligation {id: $obl_id})-[r:DUE_AT]->(et:TimingConcept {id: $et_id})
            RETURN r
            LIMIT 1
            """
            existing = self.neo4j.query(check_query, {"obl_id": obl_id, "et_id": et_id_to_use})
            
            if not existing:
                # Infer edge properties
                edge_props = self.edge_property_inferencer.infer_all_properties(
                    edge_type=EdgeType.DUE_AT,
                    source_node_type=NodeType.OBLIGATION,
                    target_node_type=NodeType.TIMING_CONCEPT
                )
                edge_props["temporal_logic"] = "At Effective Time"
                edge_props["causal_dependency"] = "Strict"
                edge_props["precision"] = "exact_time"
                
                success = self.neo4j.create_relationship(
                    source_id=obl_id,
                    target_id=et_id_to_use,
                    edge_type=EdgeType.DUE_AT,
                    source_label=NodeType.OBLIGATION,
                    target_label=NodeType.TIMING_CONCEPT,
                    properties=edge_props
                )
                
                if success:
                    count += 1
                    logger.debug(f"Created DUE_AT: {payment.get('obl_name')} → EffectiveTime")
        
        return count
    
    def _build_post_closing_chains(self, document_id: str, matter_id: Optional[str] = None) -> int:
        """Build Post-Closing chains: Warranty → SURVIVES_UNTIL → SurvivalPeriod"""
        count = 0
        
        # Find Warranty nodes (could be Obligation nodes with warranty type)
        warranty_query = """
        MATCH (w:Obligation)
        WHERE w.document_id = $document_id
          AND (toLower(w.name) CONTAINS 'warranty' OR w.obligation_type = 'warranty')
        RETURN w.id as w_id, w.name as w_name, w.warranty_type as warranty_type
        """
        
        warranty_results = self.neo4j.query(warranty_query, {"document_id": document_id})
        if not warranty_results:
            logger.debug("No Warranty nodes found for post-closing chains")
            return 0
        
        # Find or create WarrantySurvivalPeriod TimingConcept
        survival_query = """
        MATCH (sp:TimingConcept)
        WHERE sp.document_id = $document_id
          AND (toLower(sp.name) CONTAINS 'survival' OR toLower(sp.name) CONTAINS 'warranty survival')
        RETURN sp.id as sp_id, sp.name as sp_name, sp.duration_months as duration
        LIMIT 1
        """
        
        survival_result = self.neo4j.query(survival_query, {"document_id": document_id})
        
        if not survival_result:
            # Try to extract survival period from Decision Atoms
            survival_atom_query = """
            MATCH (da:DecisionAtom)
            WHERE da.document_id = $document_id
              AND (da.name = 'survival_general_months' OR da.name = 'warranty_survival')
            RETURN da.value as duration
            LIMIT 1
            """
            atom_result = self.neo4j.query(survival_atom_query, {"document_id": document_id})
            duration = int(atom_result[0]["duration"]) if atom_result and atom_result[0].get("duration") else 18
            
            # Create WarrantySurvivalPeriod
            import uuid
            from datetime import datetime
            sp_id = str(uuid.uuid4())
            sp_props = {
                "id": sp_id,
                "name": "WarrantySurvivalPeriod",
                "timing_type": "survival_period",
                "duration_months": duration,
                "start_event": "Closing",
                "document_id": document_id,
                "tenant_id": "default",
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat()
            }
            if matter_id:
                sp_props["matter_id"] = matter_id
            
            self.neo4j.create_node(NodeType.TIMING_CONCEPT, sp_props)
            sp_id_to_use = sp_id
            logger.debug(f"Created WarrantySurvivalPeriod TimingConcept node - {duration} months")
        else:
            sp_id_to_use = survival_result[0]["sp_id"]
        
        # Create SURVIVES_UNTIL relationships (skip Fundamental warranties - they have different survival)
        for warranty in warranty_results:
            w_id = warranty["w_id"]
            # Handle missing warranty_type property - default to 'Business'
            warranty_type = warranty.get("warranty_type") or "Business"
            warranty_type = warranty_type.lower()
            
            # Skip Fundamental warranties (they have different survival periods)
            if "fundamental" in warranty_type:
                continue
            
            # Check if relationship already exists
            check_query = """
            MATCH (w:Obligation {id: $w_id})-[r:SURVIVES_UNTIL]->(sp:TimingConcept {id: $sp_id})
            RETURN r
            LIMIT 1
            """
            existing = self.neo4j.query(check_query, {"w_id": w_id, "sp_id": sp_id_to_use})
            
            if not existing:
                # Infer edge properties
                edge_props = self.edge_property_inferencer.infer_all_properties(
                    edge_type=EdgeType.SURVIVES_UNTIL,
                    source_node_type=NodeType.OBLIGATION,
                    target_node_type=NodeType.TIMING_CONCEPT
                )
                edge_props["temporal_logic"] = "Post-Closing"
                edge_props["expires_automatically"] = True
                
                success = self.neo4j.create_relationship(
                    source_id=w_id,
                    target_id=sp_id_to_use,
                    edge_type=EdgeType.SURVIVES_UNTIL,
                    source_label=NodeType.OBLIGATION,
                    target_label=NodeType.TIMING_CONCEPT,
                    properties=edge_props
                )
                
                if success:
                    count += 1
                    logger.debug(f"Created SURVIVES_UNTIL: {warranty.get('w_name')} → WarrantySurvivalPeriod")
        
        # Also create REP_CATEGORY_SURVIVES_UNTIL relationships for RepresentationsWarranties nodes
        rep_warranty_query = """
        MATCH (rw:RepresentationsWarranties)
        WHERE rw.document_id = $document_id
        RETURN rw.id as rw_id, rw.name as rw_name
        """
        rep_warranty_results = self.neo4j.query(rep_warranty_query, {"document_id": document_id})
        
        if not rep_warranty_results:
            logger.debug("No RepresentationsWarranties nodes found for REP_CATEGORY_SURVIVES_UNTIL relationships")
        else:
            logger.debug(f"Found {len(rep_warranty_results)} RepresentationsWarranties nodes")
        
        # Find or create SurvivalPeriod node (SPA module node) - prioritize SurvivalPeriod over TimingConcept
        survival_period_query = """
        MATCH (sp:SurvivalPeriod)
        WHERE sp.document_id = $document_id
        RETURN sp.id as sp_id, sp.name as sp_name, sp.duration_months as duration
        ORDER BY sp.duration_months DESC
        LIMIT 1
        """
        survival_period_result = self.neo4j.query(survival_period_query, {"document_id": document_id})
        
        if not survival_period_result:
            # Try to find TimingConcept with survival period info
            timing_survival_query = """
            MATCH (tc:TimingConcept)
            WHERE tc.document_id = $document_id
              AND (toLower(tc.name) CONTAINS 'survival' OR tc.timing_type = 'survival_period')
            RETURN tc.id as sp_id, tc.name as sp_name, tc.duration_months as duration
            ORDER BY tc.duration_months DESC
            LIMIT 1
            """
            timing_result = self.neo4j.query(timing_survival_query, {"document_id": document_id})
            if timing_result:
                sp_id_for_rep = timing_result[0]["sp_id"]
                sp_label = NodeType.TIMING_CONCEPT
                logger.debug(f"Using TimingConcept for REP_CATEGORY_SURVIVES_UNTIL: {timing_result[0].get('sp_name')}")
            else:
                # Use the WarrantySurvivalPeriod we created above
                sp_id_for_rep = sp_id_to_use
                sp_label = NodeType.TIMING_CONCEPT
                logger.debug("Using created WarrantySurvivalPeriod TimingConcept for REP_CATEGORY_SURVIVES_UNTIL")
        else:
            sp_id_for_rep = survival_period_result[0]["sp_id"]
            sp_label = NodeType.SURVIVAL_PERIOD
            logger.debug(f"Using SurvivalPeriod node for REP_CATEGORY_SURVIVES_UNTIL: {survival_period_result[0].get('sp_name')}")
        
        # Create REP_CATEGORY_SURVIVES_UNTIL relationships
        for rw in rep_warranty_results:
            rw_id = rw["rw_id"]
            rw_name = rw.get("rw_name", "Unknown")
            
            # Check if relationship already exists
            check_rep_query = """
            MATCH (rw:RepresentationsWarranties {id: $rw_id})-[r:REP_CATEGORY_SURVIVES_UNTIL]->(sp)
            WHERE sp.id = $sp_id
            RETURN r
            LIMIT 1
            """
            existing_rep = self.neo4j.query(check_rep_query, {"rw_id": rw_id, "sp_id": sp_id_for_rep})
            
            if not existing_rep:
                edge_props = self.edge_property_inferencer.infer_all_properties(
                    edge_type=EdgeType.REP_CATEGORY_SURVIVES_UNTIL,
                    source_node_type=NodeType.REPRESENTATIONS_WARRANTIES,
                    target_node_type=sp_label
                )
                edge_props["temporal_logic"] = "Post-Closing"
                edge_props["expires_automatically"] = True
                edge_props["description"] = f"Representation warranty category '{rw_name}' survives until survival period expires"
                
                try:
                    success = self.neo4j.create_relationship(
                        source_id=rw_id,
                        target_id=sp_id_for_rep,
                        edge_type=EdgeType.REP_CATEGORY_SURVIVES_UNTIL,
                        source_label=NodeType.REPRESENTATIONS_WARRANTIES,
                        target_label=sp_label,
                        properties=edge_props
                    )
                    if success:
                        count += 1
                        logger.debug(f"Created REP_CATEGORY_SURVIVES_UNTIL: {rw_name} → {sp_label.value}")
                except Exception as e:
                    logger.warning(f"Could not create REP_CATEGORY_SURVIVES_UNTIL relationship for {rw_name}: {e}")
        
        return count
    
    def _create_evidence_nodes(
        self,
        document_id: str,
        matter_id: Optional[str] = None,
        clauses: Optional[List[Any]] = None
    ) -> Dict[str, Any]:
        """
        Create Evidence nodes for extraction provenance.
        
        Evidence nodes track where extracted information came from (clauses, decision atoms, etc.)
        """
        import uuid
        from datetime import datetime
        
        summary = {
            "created": 0,
            "linked_to_clauses": 0,
            "linked_to_decision_atoms": 0
        }
        
        try:
            # Create evidence nodes for each clause (provenance tracking)
            clause_query = """
            MATCH (c:Clause)
            WHERE c.document_id = $document_id
            RETURN c.id as clause_id, c.title as clause_title, c.content as clause_content
            LIMIT 100
            """
            clause_results = self.neo4j.query(clause_query, {"document_id": document_id})
            
            for clause in clause_results:
                clause_id = clause["clause_id"]
                clause_content = clause.get("clause_content", "")[:500]  # First 500 chars
                
                # Check if evidence node already exists for this clause
                check_query = """
                MATCH (e:Evidence)
                WHERE e.document_id = $document_id
                  AND e.source_clause = $clause_id
                RETURN e.id as evidence_id
                LIMIT 1
                """
                existing = self.neo4j.query(check_query, {"document_id": document_id, "clause_id": clause_id})
                
                if not existing:
                    # Create Evidence node
                    evidence_id = str(uuid.uuid4())
                    evidence_props = {
                        "id": evidence_id,
                        "evidence_id": evidence_id,
                        "evidence_type": "term_sheet_line",  # Clause content is like term sheet line
                        "content": clause_content,
                        "source_clause": clause_id,
                        "source_document": document_id,
                        "extraction_method": "llm",
                        "confidence": 0.9,
                        "document_id": document_id,
                        "tenant_id": "default",
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat()
                    }
                    if matter_id:
                        evidence_props["matter_id"] = matter_id
                    
                    node_id = self.neo4j.create_node(NodeType.EVIDENCE, evidence_props)
                    if node_id:
                        summary["created"] += 1
                        summary["linked_to_clauses"] += 1
                        
                        # Create RELATES_TO relationship from clause to evidence (Evidence supports the clause)
                        try:
                            self.neo4j.create_relationship(
                                source_id=clause_id,
                                target_id=evidence_id,
                                edge_type=EdgeType.RELATES_TO,
                                source_label=NodeType.CLAUSE,
                                target_label=NodeType.EVIDENCE,
                                properties={"created_by": "graph_builder", "inferred": False, "relationship_type": "supported_by"}
                            )
                        except Exception as e:
                            logger.debug(f"Could not create RELATES_TO relationship for Evidence: {e}")
            
            # Create evidence nodes for decision atoms
            da_query = """
            MATCH (da:DecisionAtom)
            WHERE da.document_id = $document_id
            RETURN da.id as da_id, da.name as da_name, da.value as da_value
            LIMIT 50
            """
            da_results = self.neo4j.query(da_query, {"document_id": document_id})
            
            for da in da_results[:10]:  # Limit to first 10 to avoid too many nodes
                da_id = da["da_id"]
                da_value = str(da.get("da_value", ""))[:200]
                
                # Check if evidence node already exists
                check_query = """
                MATCH (e:Evidence)
                WHERE e.document_id = $document_id
                  AND e.content = $da_value
                RETURN e.id as evidence_id
                LIMIT 1
                """
                existing = self.neo4j.query(check_query, {"document_id": document_id, "da_value": da_value})
                
                if not existing:
                    evidence_id = str(uuid.uuid4())
                    
                    # Classify evidence type based on source
                    evidence_type = self._classify_evidence_type(
                        source_type="decision_atom",
                        content=da_value,
                        document_id=document_id
                    )
                    
                    evidence_props = {
                        "id": evidence_id,
                        "evidence_id": evidence_id,
                        "evidence_type": evidence_type,
                        "content": da_value,
                        "source_document": document_id,
                        "extraction_method": "llm",
                        "confidence": 0.85,
                        "document_id": document_id,
                        "tenant_id": "default",
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat(),
                        "evidence_span": da_value[:200]  # Store evidence span
                    }
                    
                    # Add standard attributes
                    evidence_props = self._add_standard_attributes(
                        evidence_props,
                        context={"source_pointer": da_id, "confidence": 0.85}
                    )
                    if matter_id:
                        evidence_props["matter_id"] = matter_id
                    
                    node_id = self.neo4j.create_node(NodeType.EVIDENCE, evidence_props)
                    if node_id:
                        summary["created"] += 1
                        summary["linked_to_decision_atoms"] += 1
                        
                        # Create RELATES_TO relationship from decision atom to evidence
                        try:
                            self.neo4j.create_relationship(
                                source_id=da_id,
                                target_id=evidence_id,
                                edge_type=EdgeType.RELATES_TO,
                                source_label=NodeType.DECISION_ATOM,
                                target_label=NodeType.EVIDENCE,
                                properties={"created_by": "graph_builder", "inferred": False, "relationship_type": "supported_by"}
                            )
                        except Exception as e:
                            logger.debug(f"Could not create RELATES_TO relationship for Evidence: {e}")
            
        except Exception as e:
            logger.error(f"Error creating Evidence nodes: {e}", exc_info=True)
        
        return summary
    
    def _classify_evidence_type(
        self,
        source_type: str,
        content: str,
        document_id: str
    ) -> str:
        """
        Classify evidence type based on source and content.
        
        Evidence types: "email", "attachment", "data_room_doc", "term_sheet_line",
        "prior_deal", "user_input", "document_clause", "extracted_value"
        
        Args:
            source_type: Type of source ("clause", "decision_atom", "email", etc.)
            content: Evidence content
            document_id: Document identifier
        
        Returns:
            Evidence type string
        """
        # Check document type from Neo4j
        try:
            doc_query = """
            MATCH (d:Document {id: $document_id})
            RETURN d.document_type as doc_type, d.source_type as source_type
            LIMIT 1
            """
            doc_result = self.neo4j.query(doc_query, {"document_id": document_id})
            
            if doc_result:
                doc_type = doc_result[0].get("doc_type", "").lower()
                source_type_str = doc_result[0].get("source_type", "").lower()
                
                # Classify based on document type
                if "email" in source_type_str or "email" in doc_type:
                    return "email"
                elif "attachment" in source_type_str:
                    return "attachment"
                elif "data room" in content.lower() or "data_room" in doc_type:
                    return "data_room_doc"
                elif "term sheet" in doc_type or "loi" in doc_type:
                    return "term_sheet_line"
                elif "prior" in doc_type or "precedent" in doc_type:
                    return "prior_deal"
        except Exception as e:
            logger.debug(f"Error classifying evidence type: {e}")
        
        # Classify based on source_type parameter
        if source_type == "clause":
            return "document_clause"
        elif source_type == "decision_atom":
            return "extracted_value"
        elif source_type == "email":
            return "email"
        elif source_type == "attachment":
            return "attachment"
        elif source_type == "user":
            return "user_input"
        else:
            # Default classification
            if "email" in content.lower() or "@" in content:
                return "email"
            elif "attachment" in content.lower() or "file" in content.lower():
                return "attachment"
            else:
                return "term_sheet_line"  # Default fallback
    
    def _build_covenant_terminations(self, document_id: str, matter_id: Optional[str] = None) -> int:
        """Build Covenant termination chains: Covenant → TERMINATES_UPON → Closing"""
        count = 0
        
        # Find Covenant nodes
        covenant_query = """
        MATCH (c:Covenant)
        WHERE c.document_id = $document_id
        RETURN c.id as c_id, c.name as c_name
        """
        
        covenant_results = self.neo4j.query(covenant_query, {"document_id": document_id})
        if not covenant_results:
            logger.debug("No Covenant nodes found for termination chains")
            return 0
        
        # Find Closing EventConcept (reuse from pre-closing chains)
        closing_query = """
        MATCH (closing:EventConcept)
        WHERE closing.document_id = $document_id
          AND (toLower(closing.name) CONTAINS 'closing' OR closing.event_type = 'closing')
        RETURN closing.id as closing_id
        LIMIT 1
        """
        
        closing_result = self.neo4j.query(closing_query, {"document_id": document_id})
        if not closing_result:
            logger.debug("No Closing EventConcept found for covenant terminations")
            return 0
        
        closing_id = closing_result[0]["closing_id"]
        
        # Check if TERMINATES_UPON edge type exists, otherwise use a similar one
        # Note: TERMINATES_UPON might not be in EdgeType enum, so we'll use TRIGGERED_BY or create a custom property
        for covenant in covenant_results:
            c_id = covenant["c_id"]
            
            # Check if relationship already exists
            check_query = """
            MATCH (c:Covenant {id: $c_id})-[r]->(closing:EventConcept {id: $closing_id})
            WHERE r.terminates_upon = true OR type(r) = 'TERMINATES_UPON'
            RETURN r
            LIMIT 1
            """
            existing = self.neo4j.query(check_query, {"c_id": c_id, "closing_id": closing_id})
            
            if not existing:
                # Use TERMINATES_UPON edge type if available, otherwise use TRIGGERED_BY with termination property
                try:
                    terminates_edge_type = EdgeType.TERMINATES_UPON
                except AttributeError:
                    terminates_edge_type = EdgeType.TRIGGERED_BY
                
                edge_props = self.edge_property_inferencer.infer_all_properties(
                    edge_type=terminates_edge_type,
                    source_node_type=NodeType.COVENANT,
                    target_node_type=NodeType.EVENT_CONCEPT
                )
                edge_props["terminates_upon"] = True
                edge_props["temporal_logic"] = "At Closing"
                edge_props["causal_dependency"] = "Temporal"
                
                success = self.neo4j.create_relationship(
                    source_id=c_id,
                    target_id=closing_id,
                    edge_type=terminates_edge_type,
                    source_label=NodeType.COVENANT,
                    target_label=NodeType.EVENT_CONCEPT,
                    properties=edge_props
                )
                
                if success:
                    count += 1
                    logger.debug(f"Created TERMINATES_UPON: {covenant.get('c_name')} → Closing")
        
        return count
    
    # ============================================================================
    # PHASE 2.3: Economic Calculation Graph Builder
    # ============================================================================
    
    def build_economic_calculation_graph(self, document_id: str, matter_id: Optional[str] = None) -> Dict[str, Any]:
        """
        PHASE 2.3: Build the economic calculation graph.
        
        Creates relationships between EconomicTerm nodes to represent calculation dependencies:
        - WorkingCapital → INCLUDED_IN → PurchasePrice
        - NetDebt → INCLUDED_IN → PurchasePrice
        - PurchasePrice → GOVERNED_BY → AdjustmentPrinciples
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            Summary of economic relationships created
        """
        logger.info(f"Building economic calculation graph for document: {document_id}")
        
        summary = {
            "economic_terms_created": 0,
            "included_in_relationships": 0,
            "governed_by_relationships": 0,
            "calculated_from_relationships": 0,
            "total_relationships": 0
        }
        
        try:
            # 1. Find or create key EconomicTerm nodes
            purchase_price_node = self._find_or_create_economic_term(
                name="PurchasePrice",
                document_id=document_id,
                matter_id=matter_id,
                properties={"value_type": "monetary", "calculation_methodology": "EnterpriseValue +/- NetDebt +/- WorkingCapital adjustment"}
            )
            if purchase_price_node:
                summary["economic_terms_created"] += 1
            
            working_capital_node = self._find_or_create_economic_term(
                name="WorkingCapital",
                document_id=document_id,
                matter_id=matter_id,
                properties={"value_type": "adjustment", "calculation_methodology": "Estimated - Subject to true-up"}
            )
            if working_capital_node:
                summary["economic_terms_created"] += 1
            
            net_debt_node = self._find_or_create_economic_term(
                name="NetDebt",
                document_id=document_id,
                matter_id=matter_id,
                properties={"value_type": "adjustment", "calculation_methodology": "13-component definition"}
            )
            if net_debt_node:
                summary["economic_terms_created"] += 1
            
            adjustment_principles_node = self._find_or_create_economic_term(
                name="AdjustmentPrinciples",
                document_id=document_id,
                matter_id=matter_id,
                properties={"value_type": "methodology", "schedule_reference": "Schedule 1.1AP", "calculation_methodology": "GAAP-based accounting principles"}
            )
            if adjustment_principles_node:
                summary["economic_terms_created"] += 1
            
            # 2. Create INCLUDED_IN relationships
            if working_capital_node and purchase_price_node:
                if self._create_economic_relationship(
                    source_node=working_capital_node,
                    target_node=purchase_price_node,
                    edge_type=EdgeType.INCLUDED_IN,
                    properties={'calculation_type': 'adjustment', 'direction': '+/-'}
                ):
                    summary["included_in_relationships"] += 1
            
            if net_debt_node and purchase_price_node:
                if self._create_economic_relationship(
                    source_node=net_debt_node,
                    target_node=purchase_price_node,
                    edge_type=EdgeType.INCLUDED_IN,
                    properties={'calculation_type': 'adjustment', 'direction': '+/-'}
                ):
                    summary["included_in_relationships"] += 1
            
            # 3. Create GOVERNED_BY relationship
            if purchase_price_node and adjustment_principles_node:
                if self._create_economic_relationship(
                    source_node=purchase_price_node,
                    target_node=adjustment_principles_node,
                    edge_type=EdgeType.GOVERNED_BY,
                    properties={'causal_dependency': 'Strong'}
                ):
                    summary["governed_by_relationships"] += 1
            
            # 4. Create CALCULATED_FROM relationships (PurchasePrice calculated from EnterpriseValue + adjustments)
            # Find EnterpriseValue node
            enterprise_value_node = self._find_or_create_economic_term(
                name="EnterpriseValue",
                document_id=document_id,
                matter_id=matter_id,
                properties={"value_type": "monetary", "description": "Enterprise value before adjustments"}
            )
            
            # PurchasePrice = EnterpriseValue - NetDebt + WorkingCapital adjustment
            if purchase_price_node and enterprise_value_node:
                if self._create_economic_relationship(
                    source_node=purchase_price_node,
                    target_node=enterprise_value_node,
                    edge_type=EdgeType.CALCULATED_FROM,
                    properties={'calculation_type': 'base_value', 'formula': 'PurchasePrice = EnterpriseValue - NetDebt + WorkingCapital'}
                ):
                    summary["calculated_from_relationships"] = summary.get("calculated_from_relationships", 0) + 1
            
            if purchase_price_node and net_debt_node:
                if self._create_economic_relationship(
                    source_node=purchase_price_node,
                    target_node=net_debt_node,
                    edge_type=EdgeType.CALCULATED_FROM,
                    properties={'calculation_type': 'adjustment', 'formula': 'PurchasePrice = EnterpriseValue - NetDebt + WorkingCapital', 'direction': '-'}
                ):
                    summary["calculated_from_relationships"] = summary.get("calculated_from_relationships", 0) + 1
            
            if purchase_price_node and working_capital_node:
                if self._create_economic_relationship(
                    source_node=purchase_price_node,
                    target_node=working_capital_node,
                    edge_type=EdgeType.CALCULATED_FROM,
                    properties={'calculation_type': 'adjustment', 'formula': 'PurchasePrice = EnterpriseValue - NetDebt + WorkingCapital', 'direction': '+'}
                ):
                    summary["calculated_from_relationships"] = summary.get("calculated_from_relationships", 0) + 1
            
            # Also check for existing EconomicTerm nodes and create CALCULATED_FROM relationships
            existing_economic_query = """
            MATCH (et1:EconomicTerm)
            WHERE et1.document_id = $document_id
            WITH et1
            MATCH (et2:EconomicTerm)
            WHERE et2.document_id = $document_id
              AND et1.id <> et2.id
            RETURN et1.id as source_id, et1.name as source_name, 
                   et2.id as target_id, et2.name as target_name
            """
            existing_terms = self.neo4j.query(existing_economic_query, {"document_id": document_id})
            
            for term_pair in existing_terms:
                source_name = term_pair.get("source_name", "").lower()
                target_name = term_pair.get("target_name", "").lower()
                
                # Check if CALCULATED_FROM relationship should exist
                calculated_patterns = [
                    ("purchase price", ["enterprise value", "enterprisevalue", "ev"]),
                    ("purchase price", ["net debt", "netdebt"]),
                    ("purchase price", ["working capital", "workingcapital", "wc"]),
                    ("estimated purchase price", ["enterprise value", "enterprisevalue"]),
                    ("actual purchase price", ["estimated purchase price", "estimatedpurchaseprice"]),
                ]
                
                for pattern_source, pattern_targets in calculated_patterns:
                    if pattern_source in source_name and any(pt in target_name for pt in pattern_targets):
                        # Check if relationship already exists
                        check_query = """
                        MATCH (et1:EconomicTerm {id: $source_id})-[r:CALCULATED_FROM]->(et2:EconomicTerm {id: $target_id})
                        RETURN r
                        LIMIT 1
                        """
                        existing = self.neo4j.query(check_query, {
                            "source_id": term_pair.get("source_id"),
                            "target_id": term_pair.get("target_id")
                        })
                        
                        if not existing:
                            try:
                                self._create_economic_relationship(
                                    source_node={"id": term_pair.get("source_id"), "name": term_pair.get("source_name")},
                                    target_node={"id": term_pair.get("target_id"), "name": term_pair.get("target_name")},
                                    edge_type=EdgeType.CALCULATED_FROM,
                                    properties={'inferred': True, 'confidence': 0.85, 'calculation_type': 'derived'}
                                )
                                summary["calculated_from_relationships"] = summary.get("calculated_from_relationships", 0) + 1
                            except Exception as e:
                                logger.debug(f"Could not create CALCULATED_FROM relationship: {e}")
            
            summary["total_relationships"] = (
                summary["included_in_relationships"] + 
                summary["governed_by_relationships"] + 
                summary.get("calculated_from_relationships", 0)
            )
            
            logger.info(f"Economic calculation graph built: {summary['total_relationships']} relationships "
                       f"(IncludedIn: {summary['included_in_relationships']}, GovernedBy: {summary['governed_by_relationships']}, "
                       f"CalculatedFrom: {summary.get('calculated_from_relationships', 0)})")
            
        except Exception as e:
            logger.error(f"Error building economic calculation graph: {e}", exc_info=True)
            
        return summary
    
    def _find_or_create_economic_term(
        self,
        name: str,
        document_id: str,
        matter_id: Optional[str] = None,
        properties: Optional[Dict[str, Any]] = None
    ) -> Optional[Dict[str, Any]]:
        """Find or create an EconomicTerm node."""
        # First, try to find existing node
        query = """
        MATCH (et:EconomicTerm)
        WHERE et.document_id = $document_id
          AND toLower(et.name) = toLower($name)
        RETURN et.id as id, et.name as name
        LIMIT 1
        """
        
        result = self.neo4j.query(query, {"document_id": document_id, "name": name})
        
        if result:
            return {"id": result[0]["id"], "name": result[0]["name"]}
        
        # Create new node if not found
        import uuid
        from datetime import datetime
        et_id = str(uuid.uuid4())
        et_props = {
            "id": et_id,
            "name": name,
            "document_id": document_id,
            "tenant_id": "default",
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat()
        }
        
        # Add description if not provided, including actual value if available
        if properties and "description" in properties:
            et_props["description"] = properties["description"]
        else:
            # Try to get actual value from existing node or properties
            actual_value = None
            if properties and "value" in properties:
                actual_value = properties["value"]
            elif properties and "formula" in properties:
                actual_value = properties["formula"]
            
            # Format value for display
            value_display = ""
            if actual_value is not None:
                try:
                    if isinstance(actual_value, (int, float)):
                        if actual_value >= 1000000:
                            value_display = f" (Value: ${actual_value/1000000:.2f}M)" if actual_value % 1000000 == 0 else f" (Value: ${actual_value:,.2f})"
                        elif actual_value >= 1000:
                            value_display = f" (Value: ${actual_value:,.2f})"
                        else:
                            value_display = f" (Value: {actual_value})"
                    else:
                        value_display = f" (Value: {actual_value})"
                except (ValueError, TypeError):
                    value_display = f" (Value: {actual_value})"
            
            # Generate description based on name
            name_lower = name.lower()
            if "purchase price" in name_lower or "price" in name_lower:
                et_props["description"] = f"Purchase price calculation: {name}{value_display}. Typically calculated as Enterprise Value adjusted for Net Debt and Working Capital."
            elif "enterprise value" in name_lower or "ev" in name_lower:
                et_props["description"] = f"Enterprise value: {name}{value_display}. Base valuation before adjustments."
            elif "working capital" in name_lower or "wc" in name_lower:
                et_props["description"] = f"Working capital: {name}{value_display}. Subject to true-up adjustment post-closing."
            elif "net debt" in name_lower:
                et_props["description"] = f"Net debt: {name}{value_display}. Calculated based on 13-component definition."
            elif "adjustment" in name_lower:
                et_props["description"] = f"Price adjustment: {name}{value_display}. Post-closing adjustment mechanism."
            else:
                et_props["description"] = f"Economic term: {name}{value_display}"
        
        if matter_id:
            et_props["matter_id"] = matter_id
        
        if properties:
            et_props.update(properties)
        
        try:
            self.neo4j.create_node(NodeType.ECONOMIC_TERM, et_props)
            logger.debug(f"Created EconomicTerm node: {name}")
            return {"id": et_id, "name": name}
        except Exception as e:
            logger.warning(f"Failed to create EconomicTerm node {name}: {e}")
            return None
    
    def _create_economic_relationship(
        self,
        source_node: Dict[str, Any],
        target_node: Dict[str, Any],
        edge_type: EdgeType,
        properties: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Create an economic relationship between two EconomicTerm nodes."""
        # Check if relationship already exists
        check_query = f"""
        MATCH (s:EconomicTerm {{id: $source_id}})-[r:{edge_type.value}]->(t:EconomicTerm {{id: $target_id}})
        RETURN r
        LIMIT 1
        """
        
        existing = self.neo4j.query(check_query, {
            "source_id": source_node["id"],
            "target_id": target_node["id"]
        })
        
        if existing:
            return False  # Already exists
        
        # Infer edge properties
        edge_props = self.edge_property_inferencer.infer_all_properties(
            edge_type=edge_type,
            source_node_type=NodeType.ECONOMIC_TERM,
            target_node_type=NodeType.ECONOMIC_TERM
        )
        
        if properties:
            edge_props.update(properties)
        
        try:
            success = self.neo4j.create_relationship(
                source_id=source_node["id"],
                target_id=target_node["id"],
                edge_type=edge_type,
                source_label=NodeType.ECONOMIC_TERM,
                target_label=NodeType.ECONOMIC_TERM,
                properties=edge_props
            )
            
            if success:
                logger.debug(f"Created {edge_type.value}: {source_node['name']} → {target_node['name']}")
            
            return success
        except Exception as e:
            logger.warning(f"Failed to create economic relationship: {e}")
            return False
    
    def _create_nodes_from_document_parsing(
        self,
        parsed_data: Dict[str, Any],
        document_id: str,
        matter_id: Optional[str] = None,
        tenant_id: str = "default"
    ) -> int:
        """
        Create graph nodes from enhanced document parsing results (works for LOI, SPA, etc.).
        
        Creates nodes for:
        - Definitions (DefinedTerm)
        - Schedules (Schedule)
        - Warranties (Obligation with warranty_type)
        - Economic Terms (EconomicTerm)
        - Conditions (ConditionPrecedent)
        
        Generic implementation - works with any document type.
        
        Returns:
            Number of nodes created
        """
        nodes_created = 0
        import uuid
        from datetime import datetime
        
        try:
            # 1. Create DefinedTerm nodes for all definitions
            definitions = parsed_data.get('definitions', [])
            for defn in definitions:
                try:
                    # Handle both dataclass instances and dicts
                    if hasattr(defn, 'term'):
                        term_name = defn.term
                        definition_text = defn.definition
                        clause_num = getattr(defn, 'clause_number', '1.1')
                        page_num = getattr(defn, 'page_number', 1)
                        confidence = getattr(defn, 'confidence', 0.9)
                    else:
                        term_name = defn.get('term', '')
                        definition_text = defn.get('definition', '')
                        clause_num = defn.get('clause_number', '1.1')
                        page_num = defn.get('page_number', 1)
                        confidence = defn.get('confidence', 0.9)
                    
                    if not term_name or not definition_text:
                        continue
                    
                    def_id = str(uuid.uuid4())
                    def_props = {
                        "id": def_id,
                        "name": term_name,
                        "definition": definition_text,
                        "document_id": document_id,
                        "tenant_id": tenant_id,
                        "clause_number": clause_num,
                        "page_number": page_num,
                        "confidence": confidence,
                        "source": "enhanced_document_parser",
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat()
                    }
                    if matter_id:
                        def_props["matter_id"] = matter_id
                    
                    # Check if already exists (by name, not schedule_number)
                    existing = self.neo4j.query(
                        "MATCH (dt:DefinedTerm) WHERE dt.document_id = $document_id AND dt.name = $name RETURN dt.id LIMIT 1",
                        {"document_id": document_id, "name": term_name}
                    )
                    if not existing:
                        self.neo4j.create_node(NodeType.DEFINED_TERM, def_props)
                        nodes_created += 1
                        logger.debug(f"Created DefinedTerm: {term_name}")
                except Exception as e:
                    logger.warning(f"Failed to create DefinedTerm node: {e}")
                    import traceback
                    traceback.print_exc()
            
            # 2. Create Schedule nodes
            schedules = parsed_data.get('schedules', [])
            for sched in schedules:
                try:
                    # Handle both dataclass instances and dicts
                    if hasattr(sched, 'schedule_number'):
                        sched_num = sched.schedule_number
                        sched_name = getattr(sched, 'schedule_name', f"Schedule {sched_num}")
                        description = getattr(sched, 'description', '')
                        referenced_in = getattr(sched, 'referenced_in_clause', '')
                    else:
                        sched_num = sched.get('schedule_number', '')
                        sched_name = sched.get('schedule_name', f"Schedule {sched_num}")
                        description = sched.get('description', '')
                        referenced_in = sched.get('referenced_in_clause', '')
                    
                    if not sched_num:
                        continue
                    
                    schedule_name = sched_name if sched_name else f"Schedule {sched_num}"
                    sched_id = str(uuid.uuid4())
                    sched_props = {
                        "id": sched_id,
                        "name": schedule_name,
                        "schedule_type": "General",  # Default type
                        "description": description,
                        "document_id": document_id,
                        "tenant_id": tenant_id,
                        "supplements_clause": referenced_in,
                        "source": "enhanced_document_parser",
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat()
                    }
                    if matter_id:
                        sched_props["matter_id"] = matter_id
                    
                    # Check if already exists (by name, not schedule_number to avoid property warnings)
                    existing = self.neo4j.query(
                        "MATCH (s:Schedule) WHERE s.document_id = $document_id AND s.name = $name RETURN s.id LIMIT 1",
                        {"document_id": document_id, "name": schedule_name}
                    )
                    if not existing:
                        self.neo4j.create_node(NodeType.SCHEDULE, sched_props)
                        nodes_created += 1
                        logger.debug(f"Created Schedule: {schedule_name}")
                except Exception as e:
                    logger.warning(f"Failed to create Schedule node: {e}")
                    import traceback
                    traceback.print_exc()
            
            # 3. Create Obligation nodes for warranties
            warranties = parsed_data.get('warranties', [])
            for warranty in warranties:
                try:
                    # Handle both dataclass instances and dicts
                    if hasattr(warranty, 'warranty_number'):
                        warranty_num = warranty.warranty_number
                        warranty_title = getattr(warranty, 'warranty_title', 'Warranty')
                        warranty_text = getattr(warranty, 'warranty_text', '')
                        qualifiers = getattr(warranty, 'qualifiers', [])
                        survival_period = getattr(warranty, 'survival_period', None)
                    else:
                        warranty_num = warranty.get('warranty_number', '')
                        warranty_title = warranty.get('warranty_title', 'Warranty')
                        warranty_text = warranty.get('warranty_text', '')
                        qualifiers = warranty.get('qualifiers', [])
                        survival_period = warranty.get('survival_period', None)
                    
                    if not warranty_num or not warranty_text:
                        continue
                    
                    # Determine warranty type
                    warranty_num_parts = warranty_num.split('.')
                    if len(warranty_num_parts) > 1:
                        try:
                            num = float(warranty_num_parts[1])
                            if num <= 3:
                                warranty_type = 'Fundamental'
                            elif num >= 15:
                                warranty_type = 'Tax'
                            else:
                                warranty_type = 'Business'
                        except (ValueError, IndexError):
                            warranty_type = 'Business'
                    else:
                        warranty_type = 'Business'
                    
                    obl_id = str(uuid.uuid4())
                    warranty_name = f"{warranty_title} ({warranty_num})" if warranty_title else f"Warranty {warranty_num}"
                    obl_props = {
                        "id": obl_id,
                        "name": warranty_name,
                        "description": warranty_text[:500],  # Limit length
                        "obligation_type": "warranty",
                        "warranty_type": warranty_type,
                        "qualifiers": qualifiers if isinstance(qualifiers, list) else [],
                        "survival_period": survival_period or ('36 months' if warranty_type == 'Fundamental' else '18 months'),
                        "document_id": document_id,
                        "tenant_id": tenant_id,
                        "source": "enhanced_document_parser",
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat()
                    }
                    if matter_id:
                        obl_props["matter_id"] = matter_id
                    
                    # Check if already exists (by name, not warranty_number to avoid property warnings)
                    existing = self.neo4j.query(
                        "MATCH (obl:Obligation) WHERE obl.document_id = $document_id AND obl.name = $name RETURN obl.id LIMIT 1",
                        {"document_id": document_id, "name": warranty_name}
                    )
                    if not existing:
                        self.neo4j.create_node(NodeType.OBLIGATION, obl_props)
                        nodes_created += 1
                        logger.debug(f"Created Warranty: {warranty_name}")
                except Exception as e:
                    logger.warning(f"Failed to create Warranty node: {e}")
                    import traceback
                    traceback.print_exc()
            
            # 4. Create EconomicTerm nodes
            economic_terms = parsed_data.get('economic_terms', [])
            for econ_term in economic_terms:
                try:
                    # Handle both dataclass instances and dicts
                    if hasattr(econ_term, 'name'):
                        term_name = econ_term.name
                        value = getattr(econ_term, 'value', 0.0)
                        currency = getattr(econ_term, 'currency', 'EUR')
                        description = getattr(econ_term, 'description', '')
                    else:
                        term_name = econ_term.get('name', '')
                        value = econ_term.get('value', 0.0)
                        currency = econ_term.get('currency', 'EUR')
                        description = econ_term.get('description', '')
                    
                    if not term_name:
                        continue
                    
                    et_node = self._find_or_create_economic_term(
                        name=term_name,
                        document_id=document_id,
                        matter_id=matter_id,
                        properties={
                            "value": value,
                            "currency": currency,
                            "calculation_methodology": description or "Extracted from document",
                            "is_baseline": False,
                            "is_estimate": False,
                            "source": "enhanced_document_parser"
                        }
                    )
                    if et_node:
                        nodes_created += 1
                        logger.debug(f"Created/Found EconomicTerm: {term_name}")
                except Exception as e:
                    logger.warning(f"Failed to create EconomicTerm node: {e}")
                    import traceback
                    traceback.print_exc()
            
            # 5. Create ConditionPrecedent nodes
            conditions = parsed_data.get('conditions', [])
            for cond in conditions:
                try:
                    # Handle both dataclass instances and dicts
                    if hasattr(cond, 'name'):
                        cond_name = cond.name
                        cond_number = getattr(cond, 'number', '')
                        cond_description = getattr(cond, 'description', '')
                        cond_waivable = getattr(cond, 'waivable', False)
                    else:
                        cond_name = cond.get('name', '')
                        cond_number = cond.get('number', '')
                        cond_description = cond.get('description', '')
                        cond_waivable = cond.get('waivable', False)
                    
                    if not cond_name:
                        continue
                    
                    cond_id = str(uuid.uuid4())
                    cond_props = {
                        "id": cond_id,
                        "name": cond_name,
                        "description": cond_description[:500] if cond_description else '',  # Limit length
                        "waivable": cond_waivable,
                        "blocking_type": "mandatory" if not cond_waivable else "waivable",
                        "document_id": document_id,
                        "tenant_id": tenant_id,
                        "source": "enhanced_document_parser",
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat()
                    }
                    if matter_id:
                        cond_props["matter_id"] = matter_id
                    
                    # Check if already exists (by name, not condition_number to avoid property warnings)
                    existing = self.neo4j.query(
                        "MATCH (cp:ConditionPrecedent) WHERE cp.document_id = $document_id AND cp.name = $name RETURN cp.id LIMIT 1",
                        {"document_id": document_id, "name": cond_name}
                    )
                    if not existing:
                        self.neo4j.create_node(NodeType.CONDITION_PRECEDENT, cond_props)
                        nodes_created += 1
                        logger.debug(f"Created ConditionPrecedent: {cond_name}")
                except Exception as e:
                    logger.warning(f"Failed to create ConditionPrecedent node: {e}")
                    import traceback
                    traceback.print_exc()
            
            logger.info(f"Enhanced document parsing created {nodes_created} nodes total")
            return nodes_created
            
        except Exception as e:
            logger.error(f"Error creating nodes from document parsing: {e}", exc_info=True)
            return 0
    
    def _create_nodes_from_schema_extraction(
        self,
        schema_results: Dict[str, Any],
        document_id: str,
        matter_id: Optional[str] = None,
        tenant_id: str = "default",
        document_type: Optional[str] = None
    ) -> int:
        """
        Create graph nodes from schema-guided extraction results.
        
        Maps schema entities to ontology nodes:
        - PurchasePrice -> EconomicTerm
        - Currency -> EconomicTerm property
        - Buyer/Seller -> Party nodes
        - IndemnityCap, BasketType, SurvivalPeriod -> SPA module nodes
        - ClosingDate -> TimingConcept or EventConcept
        
        Args:
            schema_results: Results from SchemaGuidedExtractor.extract_with_schema()
            document_id: Document ID
            matter_id: Optional matter ID
            tenant_id: Tenant ID
            document_type: Document type
        
        Returns:
            Number of nodes created
        """
        nodes_created = 0
        entities = schema_results.get("entities", {})
        confidence_scores = schema_results.get("confidence_scores", {})
        evidence_spans = schema_results.get("evidence_spans", {})
        
        # Log extracted entities for debugging
        logger.info(f"Schema extraction results: {len(entities)} entities extracted")
        for entity_name, entity_value in entities.items():
            logger.debug(f"  - {entity_name}: {entity_value} (confidence: {confidence_scores.get(entity_name, 'N/A')})")
        
        try:
            # 1. Map PurchasePrice to EconomicTerm
            if "PurchasePrice" in entities and entities["PurchasePrice"]:
                try:
                    purchase_price = entities["PurchasePrice"]
                    currency = entities.get("Currency", "USD")
                    
                    # Normalize purchase price value
                    if isinstance(purchase_price, str):
                        # Remove currency symbols, commas
                        import re
                        cleaned = re.sub(r'[^\d.]', '', purchase_price)
                        try:
                            purchase_price = float(cleaned)
                        except:
                            purchase_price = 0.0
                    
                    if purchase_price and purchase_price > 0:
                        # Check if PurchasePrice already exists (created by generic extraction)
                        existing_price = self.neo4j.query(
                            """
                            MATCH (et:EconomicTerm)
                            WHERE et.document_id = $document_id 
                              AND toLower(et.name) CONTAINS 'purchase' 
                              AND toLower(et.name) CONTAINS 'price'
                            RETURN et.id LIMIT 1
                            """,
                            {"document_id": document_id}
                        )
                        
                        if not existing_price:
                            et_node = self._find_or_create_economic_term(
                                name="Purchase Price",
                                document_id=document_id,
                                matter_id=matter_id,
                                properties={
                                    "value": purchase_price,
                                    "currency": currency,
                                    "value_type": "monetary",
                                    "calculation_methodology": "Extracted via schema-guided extraction",
                                    "is_baseline": True,
                                    "is_estimate": False,
                                    "source": "schema_guided_extraction",
                                    "confidence": confidence_scores.get("PurchasePrice", 0.7)
                                }
                            )
                            if et_node:
                                nodes_created += 1
                                logger.info(f"✓ Created EconomicTerm (PurchasePrice) from schema: {purchase_price} {currency}")
                            else:
                                logger.debug(f"PurchasePrice already exists or could not be created")
                        else:
                            logger.debug(f"PurchasePrice already exists (created by generic extraction), skipping schema creation")
                except Exception as e:
                    logger.warning(f"Error creating EconomicTerm for PurchasePrice: {e}")
            
            # 2. Map Buyer and Seller to Party nodes
            for party_role, party_name in [("Buyer", entities.get("Buyer")), ("Seller", entities.get("Seller"))]:
                if party_name and str(party_name).strip() and str(party_name).strip() not in ["[●]", "●", "N/A", "None"]:
                    try:
                        # Create Party node
                        # Normalize party name for ID generation
                        normalized_name = str(party_name).strip().lower()
                        party_id = self.deterministic_id_service.generate_party_id(normalized_name)
                        party_props = {
                            "id": party_id,
                            "name": str(party_name).strip(),
                            "party_type": party_role.lower(),
                            "document_id": document_id,
                            "tenant_id": tenant_id,
                            "source": "schema_guided_extraction",
                            "confidence": confidence_scores.get(party_role, 0.7),
                            "created_at": datetime.now().isoformat(),
                            "updated_at": datetime.now().isoformat()
                        }
                        if matter_id:
                            party_props["matter_id"] = matter_id
                        
                        # Check if party already exists
                        existing = self.neo4j.query(
                            "MATCH (p:Party) WHERE p.id = $party_id RETURN p.id LIMIT 1",
                            {"party_id": party_id}
                        )
                        if not existing:
                            self.neo4j.create_node(NodeType.PARTY, party_props)
                            nodes_created += 1
                            logger.debug(f"Created Party ({party_role}) from schema: {party_name}")
                    except Exception as e:
                        logger.warning(f"Error creating Party node for {party_role}: {e}")
                        continue
            
            # 3. Map IndemnityCap, BasketType, SurvivalPeriod to SPA module nodes
            if "IndemnityCap" in entities and entities["IndemnityCap"]:
                try:
                    cap_value = entities["IndemnityCap"]
                    if isinstance(cap_value, (int, float)):
                        cap_id = self.deterministic_id_service.generate_node_id(
                            NodeType.CAP,
                            {"name": "Indemnity Cap", "value": cap_value, "document_id": document_id}
                        )
                        cap_props = {
                            "id": cap_id,
                            "name": "Indemnity Cap",
                            "value": cap_value,
                            "value_type": "percentage",
                            "document_id": document_id,
                            "tenant_id": tenant_id,
                            "source": "schema_guided_extraction",
                            "confidence": confidence_scores.get("IndemnityCap", 0.7),
                            "created_at": datetime.now().isoformat(),
                            "updated_at": datetime.now().isoformat()
                        }
                        if matter_id:
                            cap_props["matter_id"] = matter_id
                        
                        existing = self.neo4j.query(
                            "MATCH (c:CAP) WHERE c.id = $cap_id RETURN c.id LIMIT 1",
                            {"cap_id": cap_id}
                        )
                        if not existing:
                            self.neo4j.create_node(NodeType.CAP, cap_props)
                            nodes_created += 1
                            logger.debug(f"Created CAP (IndemnityCap) from schema: {cap_value}")
                except Exception as e:
                    logger.warning(f"Error creating CAP node for IndemnityCap: {e}")
            
            if "BasketType" in entities and entities["BasketType"]:
                try:
                    basket_type = entities["BasketType"]
                    basket_id = self.deterministic_id_service.generate_node_id(
                        NodeType.BASKET,
                        {"name": "Basket", "type": basket_type, "document_id": document_id}
                    )
                    basket_props = {
                        "id": basket_id,
                        "name": "Basket",
                        "basket_type": str(basket_type).lower(),
                        "document_id": document_id,
                        "tenant_id": tenant_id,
                        "source": "schema_guided_extraction",
                        "confidence": confidence_scores.get("BasketType", 0.7),
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat()
                    }
                    if matter_id:
                        basket_props["matter_id"] = matter_id
                    
                    existing = self.neo4j.query(
                        "MATCH (b:BASKET) WHERE b.id = $basket_id RETURN b.id LIMIT 1",
                        {"basket_id": basket_id}
                    )
                    if not existing:
                        self.neo4j.create_node(NodeType.BASKET, basket_props)
                        nodes_created += 1
                        logger.debug(f"Created BASKET (BasketType) from schema: {basket_type}")
                except Exception as e:
                    logger.warning(f"Error creating BASKET node for BasketType: {e}")
            
            if "SurvivalPeriod" in entities and entities["SurvivalPeriod"]:
                try:
                    survival = entities["SurvivalPeriod"]
                    survival_id = self.deterministic_id_service.generate_node_id(
                        NodeType.SURVIVAL_PERIOD,
                        {"name": "Survival Period", "period": str(survival), "document_id": document_id}
                    )
                    survival_props = {
                        "id": survival_id,
                        "name": "Survival Period",
                        "period": str(survival),
                        "document_id": document_id,
                        "tenant_id": tenant_id,
                        "source": "schema_guided_extraction",
                        "confidence": confidence_scores.get("SurvivalPeriod", 0.7),
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat()
                    }
                    if matter_id:
                        survival_props["matter_id"] = matter_id
                    
                    existing = self.neo4j.query(
                        "MATCH (s:SURVIVAL_PERIOD) WHERE s.id = $survival_id RETURN s.id LIMIT 1",
                        {"survival_id": survival_id}
                    )
                    if not existing:
                        self.neo4j.create_node(NodeType.SURVIVAL_PERIOD, survival_props)
                        nodes_created += 1
                        logger.debug(f"Created SURVIVAL_PERIOD from schema: {survival}")
                except Exception as e:
                    logger.warning(f"Error creating SURVIVAL_PERIOD node: {e}")
            
            # 4. Map ClosingDate to TimingConcept
            if "ClosingDate" in entities:
                closing_date = entities["ClosingDate"]
                # Check if value is valid (not None, empty, or placeholder)
                if closing_date and str(closing_date).strip() and str(closing_date).strip() not in ["[●]", "●", "N/A", "None", "null", ""]:
                    try:
                        closing_date_str = str(closing_date).strip()
                        timing_id = self.deterministic_id_service.generate_node_id(
                            NodeType.TIMING_CONCEPT,
                            {"name": "Closing Date", "document_id": document_id, "date_value": closing_date_str}
                        )
                        timing_props = {
                            "id": timing_id,
                            "name": "Closing Date",
                            "date_value": closing_date_str,
                            "concept_type": "closing_date",
                            "document_id": document_id,
                            "tenant_id": tenant_id,
                            "source": "schema_guided_extraction",
                            "confidence": confidence_scores.get("ClosingDate", 0.7),
                            "created_at": datetime.now().isoformat(),
                            "updated_at": datetime.now().isoformat()
                        }
                        if matter_id:
                            timing_props["matter_id"] = matter_id
                        
                        # Add evidence spans if available
                        if "ClosingDate" in evidence_spans:
                            timing_props["evidence_spans"] = evidence_spans["ClosingDate"]
                        
                        existing = self.neo4j.query(
                            "MATCH (t:TimingConcept) WHERE t.id = $timing_id RETURN t.id LIMIT 1",
                            {"timing_id": timing_id}
                        )
                        if not existing:
                            self.neo4j.create_node(NodeType.TIMING_CONCEPT, timing_props)
                            nodes_created += 1
                            logger.info(f"✓ Created TimingConcept (ClosingDate) from schema: {closing_date_str}")
                        else:
                            logger.debug(f"TimingConcept (ClosingDate) already exists: {timing_id}")
                    except Exception as e:
                        logger.warning(f"Error creating TimingConcept for ClosingDate '{closing_date}': {e}")
                else:
                    logger.debug(f"Skipping ClosingDate - invalid value: {closing_date}")
            
            # 5. Map other entities (Covenants, RepresentationsWarranties, etc.)
            # These are extracted but may not need separate nodes if they're already captured
            other_entities = ["Covenants", "RepresentationsWarranties", "ConditionsPrecedent"]
            for entity_name in other_entities:
                if entity_name in entities and entities[entity_name]:
                    logger.debug(f"Schema extracted {entity_name}: {entities[entity_name]} (may be captured by other extraction methods)")
            
            # Summary logging
            logger.info(f"Schema-guided extraction summary:")
            logger.info(f"  - Entities extracted: {len(entities)}")
            logger.info(f"  - Nodes created: {nodes_created}")
            logger.info(f"  - PurchasePrice: {'✓' if 'PurchasePrice' in entities and entities['PurchasePrice'] else '✗'}")
            logger.info(f"  - Buyer: {'✓' if 'Buyer' in entities and entities.get('Buyer') else '✗'}")
            logger.info(f"  - Seller: {'✓' if 'Seller' in entities and entities.get('Seller') else '✗'}")
            logger.info(f"  - ClosingDate: {'✓' if 'ClosingDate' in entities and entities.get('ClosingDate') and str(entities.get('ClosingDate')).strip() not in ['[●]', '●', 'N/A', 'None', 'null', ''] else '✗'}")
            logger.info(f"  - IndemnityCap: {'✓' if 'IndemnityCap' in entities and entities.get('IndemnityCap') else '✗'}")
            logger.info(f"  - BasketType: {'✓' if 'BasketType' in entities and entities.get('BasketType') else '✗'}")
            logger.info(f"  - SurvivalPeriod: {'✓' if 'SurvivalPeriod' in entities and entities.get('SurvivalPeriod') else '✗'}")
            
            return nodes_created
            
        except Exception as e:
            logger.error(f"Error creating nodes from schema extraction: {e}", exc_info=True)
            import traceback
            traceback.print_exc()
            return 0

