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
from services.ontology.ontology_template import OntologyTemplateManager
from services.ingestion.clause_segmentation import ClauseSegmentationService
from services.ontology.hybrid_graph_builder import HybridGraphBuilder
from services.ontology.node_promotion_service import NodePromotionService
from services.ontology.party_relationship_enhancer import PartyRelationshipEnhancer
from services.ontology.obligation_set_creator import ObligationSetCreator
from services.ontology.ontology_obligation_creator import OntologyObligationCreator
from services.ontology.canonical_node_extractor import CanonicalNodeExtractor
from services.generation.embedding_service import EmbeddingService
from config.ontology_schema import (
    NodeType, EdgeType,
    MatterNode, DocumentNode, ClauseNode, DecisionAtomNode
)
from config.settings import PARALLEL_EXTRACTION, ENABLE_HYBRID_ENHANCEMENT, FAST_MODE, EXTRACTION_MAX_WORKERS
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
            "node_count_by_step": {}  # Track node count at each step
        }
        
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
                    document_type=document.document_type if hasattr(document, 'document_type') else None,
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
                                should_create, canonical_name = self._should_create_ontology_node(
                                    node_name=term_name,
                                    node_type=NodeType.DEFINED_TERM,
                                    document_id=document.id,
                                    matter_id=matter_id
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
                                relationships_to_create.append({
                                    "source_id": term_id,
                                    "target_id": clause.id,
                                    "edge_type": EdgeType.DEFINED_IN,
                                    "source_label": NodeType.DEFINED_TERM,
                                    "target_label": NodeType.CLAUSE,
                                    "properties": {}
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
                        dynamic_nodes = self._extract_dynamic_nodes_from_clause_cached(
                            clause=clause,
                            document=document,
                            document_type=document.document_type if hasattr(document, 'document_type') else None
                        )
                        if dynamic_nodes:
                            created_count = self._create_dynamic_nodes(
                                nodes=dynamic_nodes,
                                clause_id=clause.id,
                                document_id=document.id,
                                summary=summary,
                                matter_id=matter_id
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
                            
                            should_create, canonical_name = self._should_create_ontology_node(
                                node_name=obligation_name,
                                node_type=NodeType.OBLIGATION,
                                document_id=document.id,
                                matter_id=matter_id,
                                node_props=obligation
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
                            
                            should_create, canonical_name = self._should_create_ontology_node(
                                node_name=concept_name,
                                node_type=NodeType.LEGAL_CONCEPT,
                                document_id=document.id,
                                matter_id=matter_id,
                                node_props=concept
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
                        should_create, canonical_name = self._should_create_ontology_node(
                            node_name=concept_name,
                            node_type=NodeType.LEGAL_CONCEPT,
                            document_id=document.id,
                            matter_id=matter_id,
                            node_props=concept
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
                is_loi = document_type and "loi" in document_type.lower()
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
        clause_props = {
            "id": clause.id,
            "clause_id": clause.id,
            "title": clause.title,
            "clause_type": clause.clause_type,
            "content": clause.content[:5000],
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
                        matter_id=matter_id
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
                    node_props=obligation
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
                    node_props=concept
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
        node_props: Optional[Dict[str, Any]] = None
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
            # Node doesn't match reference ontology - skip creation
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
        matter_id: Optional[str] = None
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
                    should_create, canonical_name = self._should_create_ontology_node(
                        node_name=original_name,
                        node_type=node_type,
                        document_id=document_id,
                        matter_id=matter_id,
                        node_props=node_props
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
            economic_query = """
            MATCH (et1:EconomicTerm), (et2:EconomicTerm)
            WHERE et1.document_id = $document_id 
              AND et2.document_id = $document_id
              AND et1.name <> et2.name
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

