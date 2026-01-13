"""
Canonical Node Extractor

Implements canonical concept extraction - creates one node per concept type,
not one node per occurrence. Aligns with reference ontology schema.
"""

import logging
import re
import csv
from pathlib import Path
from typing import Dict, List, Any, Optional, Set
from collections import defaultdict
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType

logger = logging.getLogger(__name__)


class CanonicalNodeExtractor:
    """
    Extracts canonical ontology nodes - one per concept type.
    
    Key principles:
    1. One canonical node per concept (e.g., "PurchasePrice" not every price mention)
    2. Normalize and merge duplicates
    3. Create missing reference nodes
    4. Separate structural nodes (Clauses) from ontology nodes
    """
    
    # Reference canonical nodes from reference ontology CSV (if provided)
    # Note: Importance levels will be loaded from CSV, but we include defaults here
    REFERENCE_CANONICAL_NODES = {
        # DefinedTerms (9) - All CRITICAL or HIGH
        "Business": {"type": NodeType.DEFINED_TERM, "layer": "Core Definition", "importance": "CRITICAL"},
        "EffectiveTime": {"type": NodeType.DEFINED_TERM, "layer": "Core Definition", "importance": "CRITICAL"},
        "BusinessDay": {"type": NodeType.DEFINED_TERM, "layer": "Core Definition", "importance": "CRITICAL"},
        "ApplicableLaw": {"type": NodeType.DEFINED_TERM, "layer": "Core Definition", "importance": "CRITICAL"},
        "Encumbrance": {"type": NodeType.DEFINED_TERM, "layer": "Core Definition", "importance": "HIGH"},
        "DisclosedInformation": {"type": NodeType.DEFINED_TERM, "layer": "Qualifier", "importance": "HIGH"},
        "OrdinaryCourseOfBusiness": {"type": NodeType.DEFINED_TERM, "layer": "Core Definition", "importance": "CRITICAL"},
        "DefinedTerm": {"type": NodeType.META_CONCEPT, "layer": "Meta", "importance": "CRITICAL"},
        
        # EconomicTerms (4) - All CRITICAL
        "PurchasePrice": {"type": NodeType.ECONOMIC_TERM, "layer": "Economics", "importance": "CRITICAL"},
        "AdjustmentPrinciples": {"type": NodeType.ECONOMIC_TERM, "layer": "Economics", "importance": "CRITICAL"},
        "WorkingCapital": {"type": NodeType.ECONOMIC_TERM, "layer": "Economics", "importance": "CRITICAL"},
        "NetDebt": {"type": NodeType.ECONOMIC_TERM, "layer": "Economics", "importance": "CRITICAL"},
        
        # Parties (4) - CRITICAL or HIGH
        "Seller": {"type": NodeType.PARTY, "layer": "Structural", "importance": "CRITICAL"},
        "Buyer": {"type": NodeType.PARTY, "layer": "Structural", "importance": "CRITICAL"},
        "SellersGuarantor": {"type": NodeType.PARTY, "layer": "Structural", "importance": "HIGH"},
        "BuyersGuarantor": {"type": NodeType.PARTY, "layer": "Structural", "importance": "HIGH"},
        
        # LegalConcepts (3) - CRITICAL or HIGH
        "MaterialAdverseEffect": {"type": NodeType.LEGAL_CONCEPT, "layer": "Core Definition", "importance": "HIGH"},
        "ThirdPartyConsent": {"type": NodeType.LEGAL_CONCEPT, "layer": "Legal Concept", "importance": "CRITICAL"},
        "Breach": {"type": NodeType.LEGAL_CONCEPT, "layer": "Legal Concept", "importance": "HIGH"},
        
        # Obligations (2) - All CRITICAL
        "PaymentObligation": {"type": NodeType.OBLIGATION, "layer": "Economics", "importance": "CRITICAL"},
        "TransferObligation": {"type": NodeType.OBLIGATION, "layer": "Structural", "importance": "CRITICAL"},
        
        # ObligationSets (2) - All CRITICAL
        "SellerObligations": {"type": NodeType.OBLIGATION_SET, "layer": "Structural", "importance": "CRITICAL"},
        "BuyerObligations": {"type": NodeType.OBLIGATION_SET, "layer": "Structural", "importance": "CRITICAL"},
        
        # LegalEntity (1) - CRITICAL
        # Note: LegalEntity nodes are dynamically identified from documents, not hardcoded
        
        # Qualifier (1) - HIGH
        "KnowledgeQualifier": {"type": NodeType.QUALIFIER, "layer": "Qualifier", "importance": "HIGH"},
        
        # ContextualConcept (1) - CRITICAL
        "Jurisdiction": {"type": NodeType.CONTEXTUAL_CONCEPT, "layer": "Contextual", "importance": "CRITICAL"},
        
        # TimingConcept (1) - CRITICAL
        "TimePeriod": {"type": NodeType.TIMING_CONCEPT, "layer": "Temporal", "importance": "CRITICAL"},
        
        # EventConcept (1) - CRITICAL
        "ClosingEvent": {"type": NodeType.EVENT_CONCEPT, "layer": "Event Concept", "importance": "CRITICAL"},
        
        # ContractualObjects (4) - All CRITICAL
        "Contract": {"type": NodeType.CONTRACTUAL_OBJECT, "layer": "Contractual", "importance": "CRITICAL"},
        "Asset": {"type": NodeType.CONTRACTUAL_OBJECT, "layer": "Contractual", "importance": "CRITICAL"},
        "Share": {"type": NodeType.CONTRACTUAL_OBJECT, "layer": "Contractual", "importance": "CRITICAL"},
        "ClosingDeliverable": {"type": NodeType.CONTRACTUAL_OBJECT, "layer": "Contractual", "importance": "CRITICAL"},
    }
    
    # Name normalization patterns - maps variations to canonical names
    NAME_NORMALIZATION = {
        # EconomicTerms
        r"purchase\s*price": "PurchasePrice",
        r"working\s*capital": "WorkingCapital",
        r"net\s*debt": "NetDebt",
        r"adjustment\s*principles?": "AdjustmentPrinciples",
        r"enterprise\s*value": "PurchasePrice",  # Often used interchangeably
        
        # DefinedTerms
        r"effective\s*time": "EffectiveTime",
        r"business\s*day": "BusinessDay",
        r"applicable\s*law": "ApplicableLaw",
        r"disclosed\s*information": "DisclosedInformation",
        r"ordinary\s*course\s*of\s*business": "OrdinaryCourseOfBusiness",
        
        # Parties
        r"\bseller\b": "Seller",
        r"\bbuyer\b": "Buyer",
        r"sellers?\s*guarantor": "SellersGuarantor",
        r"buyers?\s*guarantor": "BuyersGuarantor",
        
        # LegalConcepts
        r"material\s*adverse\s*effect": "MaterialAdverseEffect",
        r"third\s*party\s*consent": "ThirdPartyConsent",
        r"\bbreach\b": "Breach",
        
        # LegalEntity - dynamically matched from document content
        
        # Timing
        r"time\s*period": "TimePeriod",
        
        # Events
        r"closing\s*(?:event|date|time)": "ClosingEvent",
    }
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None, reference_ontology_csv: Optional[str] = None):
        self.neo4j = neo4j_client or Neo4jClient()
        self._canonical_cache: Dict[str, str] = {}  # Cache normalized -> canonical mappings
        
        # Track initial reference node count
        initial_count = len(self.REFERENCE_CANONICAL_NODES)
        logger.info(f"📊 Initial reference ontology nodes (hardcoded): {initial_count}")
        
        # Load reference ontology from CSV if provided
        if reference_ontology_csv:
            logger.info(f"📂 Loading reference ontology from provided path: {reference_ontology_csv}")
            if Path(reference_ontology_csv).exists():
                self._load_reference_ontology_from_csv(reference_ontology_csv)
            else:
                logger.warning(f"⚠️ Provided CSV path does not exist: {reference_ontology_csv}")
                logger.info("🔍 Attempting to find CSV in project root...")
                self._try_load_reference_ontology()
        else:
            # Try to find reference ontology CSV in project root
            logger.info("🔍 No CSV path provided, attempting to find in project root...")
            self._try_load_reference_ontology()
        
        # Log final reference node count
        final_count = len(self.REFERENCE_CANONICAL_NODES)
        logger.info(f"✅ Final reference ontology nodes: {final_count} (added {final_count - initial_count} from CSV)")
        
        # Build enhanced normalization map from reference ontology
        self._build_enhanced_normalization_map()
    
    def normalize_node_name(self, name: str, node_type: Optional[NodeType] = None) -> str:
        """
        Normalize node name to canonical form.
        
        Args:
            name: Original node name
            node_type: Optional node type for context
            
        Returns:
            Canonical name
        """
        if not name:
            return name
        
        # Check cache first
        cache_key = f"{node_type.value if node_type else 'unknown'}:{name.lower()}"
        if cache_key in self._canonical_cache:
            return self._canonical_cache[cache_key]
        
        # Normalize whitespace and case
        normalized = re.sub(r'\s+', ' ', name.strip())
        
        # Try pattern matching
        normalized_lower = normalized.lower()
        for pattern, canonical in self.NAME_NORMALIZATION.items():
            if re.search(pattern, normalized_lower, re.IGNORECASE):
                self._canonical_cache[cache_key] = canonical
                return canonical
        
        # If no pattern match, use title case normalization
        # Convert to title case but preserve camelCase
        if normalized and normalized[0].isupper():
            # Already in good format
            canonical = normalized
        else:
            # Convert to title case
            words = normalized.split()
            canonical = ' '.join(word.capitalize() if word.lower() not in ['of', 'the', 'a', 'an', 'and', 'or'] else word.lower() for word in words)
        
        self._canonical_cache[cache_key] = canonical
        return canonical
    
    def merge_duplicate_nodes(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, int]:
        """
        Merge duplicate nodes into canonical nodes.
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            Summary of merge operations
        """
        summary = {
            "merged_definitions": 0,
            "merged_economic_terms": 0,
            "merged_legal_concepts": 0,
            "merged_obligations": 0,
            "total_merged": 0
        }
        
        # Merge by node type
        for node_type in [NodeType.DEFINED_TERM, NodeType.ECONOMIC_TERM, 
                          NodeType.LEGAL_CONCEPT, NodeType.OBLIGATION]:
            merged = self._merge_nodes_by_type(document_id, matter_id, node_type)
            if node_type == NodeType.DEFINED_TERM:
                summary["merged_definitions"] = merged
            elif node_type == NodeType.ECONOMIC_TERM:
                summary["merged_economic_terms"] = merged
            elif node_type == NodeType.LEGAL_CONCEPT:
                summary["merged_legal_concepts"] = merged
            elif node_type == NodeType.OBLIGATION:
                summary["merged_obligations"] = merged
            summary["total_merged"] += merged
        
        return summary
    
    def _merge_nodes_by_type(
        self,
        document_id: str,
        matter_id: Optional[str],
        node_type: NodeType
    ) -> int:
        """Merge duplicate nodes of a specific type"""
        # Query all nodes of this type
        query = f"""
        MATCH (n:{node_type.value})
        WHERE n.document_id = $document_id
        RETURN n.name as name, n.id as id, labels(n)[0] as type
        """
        
        params = {"document_id": document_id}
        if matter_id:
            query = query.replace("WHERE n.document_id = $document_id", 
                                "WHERE n.document_id = $document_id AND n.matter_id = $matter_id")
            params["matter_id"] = matter_id
        
        results = self.neo4j.query(query, params)
        
        # Group by normalized name
        name_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for result in results:
            name = result.get("name", "")
            if name:
                canonical = self.normalize_node_name(name, node_type)
                name_groups[canonical].append({
                    "id": result.get("id"),
                    "name": name,
                    "original_name": name
                })
        
        # Merge duplicates
        merged_count = 0
        for canonical_name, nodes in name_groups.items():
            if len(nodes) > 1:
                # Keep first as canonical, merge others
                canonical_node = nodes[0]
                duplicates = nodes[1:]
                
                logger.info(f"Merging {len(duplicates)} duplicate {node_type.value} nodes into '{canonical_name}'")
                
                for duplicate in duplicates:
                    # Update canonical node name if needed
                    if canonical_node["original_name"] != canonical_name:
                        update_query = f"""
                        MATCH (n:{node_type.value} {{id: $canon_id}})
                        SET n.name = $canonical_name, n.canonical_name = $canonical_name
                        RETURN n
                        """
                        self.neo4j.query(update_query, {
                            "canon_id": canonical_node["id"],
                            "canonical_name": canonical_name
                        })
                    
                    # Merge relationships - simplified approach
                    # For now, just delete duplicates (relationships will need to be recreated)
                    # Full relationship copying would require APOC procedures or more complex logic
                    try:
                        # Delete duplicate node (DETACH DELETE removes relationships)
                        delete_query = f"""
                        MATCH (dup:{node_type.value} {{id: $dup_id}})
                        DETACH DELETE dup
                        RETURN count(*) as deleted
                        """
                        result = self.neo4j.query(delete_query, {"dup_id": duplicate["id"]})
                        if result:
                            logger.debug(f"Merged duplicate {node_type.value} node: {duplicate['name']} -> {canonical_name}")
                            merged_count += 1
                    except Exception as e:
                        logger.warning(f"Error merging duplicate {node_type.value} node: {e}")
        
        return merged_count
    
    def ensure_reference_nodes(
        self,
        document_id: str,
        document_content: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, int]:
        """
        Ensure all reference canonical nodes exist.
        
        Args:
            document_id: Document identifier
            document_content: Full document content for context
            matter_id: Optional matter identifier
            
        Returns:
            Summary of created nodes
        """
        summary = {
            "created_economic_terms": 0,
            "created_parties": 0,
            "created_obligations": 0,
            "created_obligation_sets": 0,
            "created_legal_entities": 0,
            "total_created": 0
        }
        
        # Check which reference nodes exist
        existing_nodes = self._get_existing_canonical_nodes(document_id, matter_id)
        
        # Create missing reference nodes
        for canonical_name, node_info in self.REFERENCE_CANONICAL_NODES.items():
            if canonical_name not in existing_nodes:
                # SKIP LegalEntity nodes that are entity-specific (like "ZephyrEntity")
                if node_info["type"] == NodeType.LEGAL_ENTITY:
                    # Only create generic LegalEntity nodes, not entity-specific ones
                    if canonical_name.endswith("Entity") and not canonical_name == "LegalEntity":
                        logger.debug(f"Skipping entity-specific LegalEntity: {canonical_name}")
                        continue
                
                created = self._create_canonical_node(
                    canonical_name=canonical_name,
                    node_type=node_info["type"],
                    document_id=document_id,
                    document_content=document_content,
                    matter_id=matter_id,
                    layer=node_info.get("layer", "")
                )
                
                if created:
                    if node_info["type"] == NodeType.ECONOMIC_TERM:
                        summary["created_economic_terms"] += 1
                    elif node_info["type"] == NodeType.PARTY:
                        summary["created_parties"] += 1
                    elif node_info["type"] == NodeType.OBLIGATION:
                        summary["created_obligations"] += 1
                    elif node_info["type"] == NodeType.OBLIGATION_SET:
                        summary["created_obligation_sets"] += 1
                    elif node_info["type"] == NodeType.LEGAL_ENTITY:
                        summary["created_legal_entities"] += 1
                    summary["total_created"] += 1
        
        return summary
    
    def _get_existing_canonical_nodes(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Set[str]:
        """Get set of existing canonical node names"""
        existing = set()
        
        for canonical_name, node_info in self.REFERENCE_CANONICAL_NODES.items():
            node_type = node_info["type"]
            # More flexible matching - handle variations like "Purchase Price" vs "PurchasePrice"
            # Add spaces before capitals: "PurchasePrice" -> "Purchase Price"
            spaced_name = re.sub(r'([A-Z])', r' \1', canonical_name).strip()
            canonical_variations = [
                canonical_name,
                canonical_name.replace("_", " "),
                spaced_name,
                canonical_name.lower(),
                spaced_name.lower()
            ]
            
            # Build OR conditions for variations
            conditions = []
            for i, variation in enumerate(canonical_variations):
                var_key = f"var{i}"
                conditions.append(f"toLower(n.name) = toLower(${var_key})")
                conditions.append(f"toLower(n.name) CONTAINS toLower(${var_key})")
            
            query = f"""
            MATCH (n:{node_type.value})
            WHERE n.document_id = $document_id
              AND ({' OR '.join(conditions)})
            RETURN n.name as name
            LIMIT 1
            """
            
            # Add variation parameters
            params = {"document_id": document_id, "canonical_name": canonical_name}
            for i, variation in enumerate(canonical_variations):
                params[f"var{i}"] = variation
            if matter_id:
                query = query.replace("WHERE n.document_id = $document_id",
                                    "WHERE n.document_id = $document_id AND n.matter_id = $matter_id")
                params["matter_id"] = matter_id
            
            result = self.neo4j.query(query, params)
            if result:
                existing.add(canonical_name)
        
        return existing
    
    def _try_load_reference_ontology(self):
        """Try to load reference ontology CSV from project root"""
        try:
            # Try to find project root (go up from current file)
            # File is at: contexual_intelligence/services/ontology/canonical_node_extractor.py
            # Project root is: contexual_intelligence/../ (one level up from contexual_intelligence)
            current_file = Path(__file__)
            # Go up 4 levels: ontology -> services -> contexual_intelligence -> project_root
            project_root = current_file.parent.parent.parent.parent
            
            # Look for reference ontology CSV
            nodes_csv = project_root / "Zephyr_Ontology_Phase1(Nodes).csv"
            if nodes_csv.exists():
                self._load_reference_ontology_from_csv(str(nodes_csv))
                logger.info(f"✅ Loaded reference ontology from {nodes_csv} ({len(self.REFERENCE_CANONICAL_NODES)} nodes)")
            else:
                logger.warning(f"⚠️ Reference ontology CSV not found at {nodes_csv}, using hardcoded reference")
                logger.warning(f"   Searched path: {nodes_csv.absolute()}")
        except Exception as e:
            logger.debug(f"Could not load reference ontology CSV: {e}, using hardcoded reference")
    
    def _load_reference_ontology_from_csv(self, csv_path: str):
        """Load reference ontology nodes from CSV and enhance REFERENCE_CANONICAL_NODES"""
        try:
            logger.info(f"📖 Reading CSV file: {csv_path}")
            loaded_count = 0
            skipped_importance = 0
            skipped_type = 0
            skipped_empty = 0
            added_count = 0
            
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                total_rows = 0
                for row in reader:
                    total_rows += 1
                    node_label = row.get('Node_Label', '').strip()
                    node_type_str = row.get('Node_Type', '').strip()
                    importance = row.get('Critical_Importance', '').strip()
                    
                    if not node_label or not node_type_str:
                        skipped_empty += 1
                        continue
                    
                    # Map CSV node types to NodeType enum
                    node_type = self._map_csv_node_type_to_enum(node_type_str)
                    if not node_type:
                        skipped_type += 1
                        logger.debug(f"Skipped row {total_rows}: Could not map node type '{node_type_str}' to enum")
                        continue
                    
                    # Only include CRITICAL and HIGH importance nodes
                    if importance not in ['CRITICAL', 'HIGH']:
                        skipped_importance += 1
                        continue
                    
                    loaded_count += 1
                    
                    # Add to reference ontology if not already present
                    if node_label not in self.REFERENCE_CANONICAL_NODES:
                        layer = row.get('Ontology_Layer', '').strip()
                        self.REFERENCE_CANONICAL_NODES[node_label] = {
                            "type": node_type,
                            "layer": layer,
                            "importance": importance
                        }
                        added_count += 1
                        logger.debug(f"✅ Added reference node from CSV: {node_label} ({node_type.value}, {importance})")
                    else:
                        logger.debug(f"⏭️ Skipped duplicate reference node: {node_label} (already in hardcoded list)")
            
            logger.info(f"📊 CSV Loading Summary:")
            logger.info(f"   - Total rows processed: {total_rows}")
            logger.info(f"   - Rows with CRITICAL/HIGH importance: {loaded_count}")
            logger.info(f"   - New nodes added: {added_count}")
            logger.info(f"   - Skipped (low importance): {skipped_importance}")
            logger.info(f"   - Skipped (invalid type): {skipped_type}")
            logger.info(f"   - Skipped (empty fields): {skipped_empty}")
            logger.info(f"   - Skipped (already in hardcoded): {loaded_count - added_count}")
            logger.info(f"✅ Enhanced reference ontology: {len(self.REFERENCE_CANONICAL_NODES)} total canonical nodes")
            
            # Log sample of skipped types for debugging
            if skipped_type > 0:
                logger.debug(f"   Sample skipped types (check _map_csv_node_type_to_enum mapping)")
        except FileNotFoundError:
            logger.error(f"❌ CSV file not found: {csv_path}")
            logger.error(f"   Absolute path: {Path(csv_path).absolute()}")
        except Exception as e:
            logger.error(f"❌ Could not load reference ontology from CSV {csv_path}: {e}")
            import traceback
            logger.debug(traceback.format_exc())
    
    def _map_csv_node_type_to_enum(self, csv_type: str) -> Optional[NodeType]:
        """Map CSV node type string to NodeType enum"""
        type_mapping = {
            "DefinedTerm": NodeType.DEFINED_TERM,
            "LegalConcept": NodeType.LEGAL_CONCEPT,
            "EconomicTerm": NodeType.ECONOMIC_TERM,
            "Obligation (Ontology)": NodeType.OBLIGATION,
            "ObligationSet (Ontology)": NodeType.OBLIGATION_SET,
            "Party": NodeType.PARTY,
            "LegalEntity": NodeType.LEGAL_ENTITY,
            "Qualifier": NodeType.QUALIFIER,
            "ContextualConcept": NodeType.CONTEXTUAL_CONCEPT,
            "TimingConcept": NodeType.TIMING_CONCEPT,
            "ContractualObject": NodeType.CONTRACTUAL_OBJECT,
            "EventConcept": NodeType.EVENT_CONCEPT,
            "DeliverableObject": NodeType.DELIVERABLE_OBJECT,
            "MetaConcept": NodeType.META_CONCEPT,
        }
        return type_mapping.get(csv_type)
    
    def _build_enhanced_normalization_map(self):
        """Build enhanced normalization map from reference ontology"""
        # Add variations for each reference node
        for canonical_name, node_info in self.REFERENCE_CANONICAL_NODES.items():
            # Add camelCase variations
            if ' ' in canonical_name:
                # "Purchase Price" -> "PurchasePrice"
                camel_case = ''.join(word.capitalize() for word in canonical_name.split())
                self.NAME_NORMALIZATION[r'\b' + re.escape(canonical_name.lower()) + r'\b'] = canonical_name
                self.NAME_NORMALIZATION[r'\b' + re.escape(camel_case.lower()) + r'\b'] = canonical_name
            
            # Add common variations based on node type
            node_type = node_info.get("type")
            name_lower = canonical_name.lower()
            
            # Party variations
            if node_type == NodeType.PARTY:
                if "seller" in name_lower:
                    # Map seller variations to Seller
                    self.NAME_NORMALIZATION[r"sellers?\s*(?:bank\s*account|knowledge|guarantor|debt)"] = "Seller"
                elif "buyer" in name_lower:
                    # Map buyer variations to Buyer
                    self.NAME_NORMALIZATION[r"buyers?\s*(?:tax\s*dd\s*report|guarantor)"] = "Buyer"
            
            # Economic term variations
            elif node_type == NodeType.ECONOMIC_TERM:
                if "price" in name_lower:
                    self.NAME_NORMALIZATION[r"(?:purchase\s*price|enterprise\s*value|estimated\s*purchase\s*price)"] = "PurchasePrice"
                elif "capital" in name_lower:
                    self.NAME_NORMALIZATION[r"(?:working\s*capital|estimated\s*closing\s*working\s*capital)"] = "WorkingCapital"
                elif "debt" in name_lower:
                    self.NAME_NORMALIZATION[r"(?:net\s*debt|estimated\s*closing\s*net\s*debt)"] = "NetDebt"
            
            # Legal entity variations - dynamically normalize based on document content
            # No hardcoded entity names - normalization patterns are built from reference ontology
        
        logger.debug(f"Built enhanced normalization map with {len(self.NAME_NORMALIZATION)} patterns")
    
    def matches_reference_ontology(self, node_name: str, node_type: Optional[NodeType] = None) -> Optional[str]:
        """
        Check if a node name matches a reference ontology node.
        
        Args:
            node_name: Node name to check
            node_type: Optional node type for filtering
            
        Returns:
            Canonical name if matches reference ontology, None otherwise
        """
        # Normalize the name first
        normalized = self.normalize_node_name(node_name, node_type)
        
        # Check exact match
        if normalized in self.REFERENCE_CANONICAL_NODES:
            ref_info = self.REFERENCE_CANONICAL_NODES[normalized]
            if node_type is None or ref_info["type"] == node_type:
                return normalized
        
        # Check fuzzy match (STRICT - only close matches)
        normalized_lower = normalized.lower().strip()
        normalized_no_spaces = normalized_lower.replace(" ", "").replace("-", "").replace("_", "")
        
        for canonical_name, ref_info in self.REFERENCE_CANONICAL_NODES.items():
            if node_type and ref_info["type"] != node_type:
                continue
            
            canonical_lower = canonical_name.lower().strip()
            canonical_no_spaces = canonical_lower.replace(" ", "").replace("-", "").replace("_", "")
            
            # Exact match (case-insensitive)
            if normalized_lower == canonical_lower:
                return canonical_name
            
            # CamelCase/NoSpace match (e.g., "OrdinaryCourseOfBusiness" == "Ordinary Course Of Business")
            if normalized_no_spaces == canonical_no_spaces:
                return canonical_name
            
            # Very strict word match - all words must match (order can vary)
            normalized_words = set(normalized_lower.split())
            canonical_words = set(canonical_lower.split())
            if normalized_words and canonical_words:
                # Only match if ALL words are present (100% word match, not 70%)
                if normalized_words == canonical_words:
                    return canonical_name
                
                # Allow single word variations (e.g., "Seller" matches "Sellers" or "Seller's")
                if len(normalized_words) == 1 and len(canonical_words) == 1:
                    norm_word = list(normalized_words)[0]
                    canon_word = list(canonical_words)[0]
                    # Remove common suffixes/possessives
                    norm_base = norm_word.rstrip("'s").rstrip("s")
                    canon_base = canon_word.rstrip("'s").rstrip("s")
                    if norm_base == canon_base:
                        return canonical_name
        
        return None
    
    def _create_canonical_node(
        self,
        canonical_name: str,
        node_type: NodeType,
        document_id: str,
        document_content: str,
        matter_id: Optional[str] = None,
        layer: str = ""
    ) -> bool:
        """Create a canonical node if it doesn't exist"""
        try:
            import uuid
            from datetime import datetime
            
            # CRITICAL: For LegalEntity nodes, only create if evidence exists in document
            if node_type == NodeType.LEGAL_ENTITY:
                evidence_text = self._find_evidence(canonical_name, document_content)
                if not evidence_text:
                    logger.debug(f"Skipping {canonical_name} - no evidence in document")
                    return False
                
                # Additional check: For entity-specific names (like "ZephyrEntity"), 
                # verify the entity name actually appears in document
                entity_name = canonical_name.replace("Entity", "").strip()
                if entity_name and entity_name.lower() not in document_content.lower():
                    logger.debug(f"Skipping {canonical_name} - entity name '{entity_name}' not found in document")
                    return False
            
            # Search for evidence in document content
            evidence_text = self._find_evidence(canonical_name, document_content)
            
            # Create node properties based on type
            props = {
                "id": str(uuid.uuid4()),
                "name": canonical_name,
                "canonical_name": canonical_name,
                "document_id": document_id,
                "ontology_layer": layer,
                "is_canonical": True,
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
            }
            
            if matter_id:
                props["matter_id"] = matter_id
            
            if evidence_text:
                props["evidence_text"] = evidence_text[:500]
            
            # Type-specific properties
            if node_type == NodeType.PARTY:
                props["party_id"] = str(uuid.uuid4())
                # Infer party type from name
                name_lower = canonical_name.lower()
                if "seller" in name_lower:
                    props["party_type"] = "seller"
                elif "buyer" in name_lower:
                    props["party_type"] = "buyer"
                elif "guarantor" in name_lower:
                    props["party_type"] = "guarantor"
                else:
                    props["party_type"] = "party"
                props["entity_type"] = "corporation"
            
            elif node_type == NodeType.ECONOMIC_TERM:
                # Economic term specific properties - extract values from document
                value_info = self._extract_economic_value(canonical_name, document_content)
                if "price" in canonical_name.lower():
                    props["value_type"] = "monetary"
                    if value_info.get("value"):
                        props["value"] = value_info["value"]
                        props["currency"] = value_info.get("currency")
                        props["unit"] = value_info.get("currency")
                        props["value_type"] = value_info.get("value_type", "float")
                elif "capital" in canonical_name.lower() or "debt" in canonical_name.lower():
                    props["value_type"] = "adjustment"
                    if value_info.get("formula"):
                        props["formula"] = value_info["formula"]
                        props["value_type"] = "formula"
                elif "adjustment" in canonical_name.lower() or "principles" in canonical_name.lower():
                    props["value_type"] = "methodology"
                    if value_info.get("value"):
                        props["schedule_reference"] = value_info["value"]
            
            elif node_type == NodeType.OBLIGATION:
                props["obligation_id"] = str(uuid.uuid4())
                if "payment" in canonical_name.lower():
                    props["obligation_type"] = "payment"
                elif "transfer" in canonical_name.lower():
                    props["obligation_type"] = "transfer"
            
            elif node_type == NodeType.OBLIGATION_SET:
                props["obligation_set_id"] = str(uuid.uuid4())
            
            elif node_type == NodeType.LEGAL_ENTITY:
                props["entity_id"] = str(uuid.uuid4())
            
            # Create node
            node_id = self.neo4j.create_node(node_type, props)
            if node_id:
                logger.info(f"Created canonical node: {canonical_name} ({node_type.value})")
                return True
            
            return False
            
        except Exception as e:
            logger.warning(f"Error creating canonical node {canonical_name}: {e}")
            return False
    
    def _find_evidence(self, canonical_name: str, document_content: str) -> Optional[str]:
        """Find evidence text for canonical node in document"""
        # Search for variations of the name
        # Add spaces before capitals (e.g., "PurchasePrice" -> "Purchase Price")
        spaced_name = re.sub(r'([A-Z])', r' \1', canonical_name).strip()
        patterns = [
            canonical_name,
            canonical_name.replace("_", " "),
            spaced_name,
        ]
        
        for pattern in patterns:
            # Case-insensitive search
            match = re.search(re.escape(pattern), document_content, re.IGNORECASE)
            if match:
                # Extract context around match
                start = max(0, match.start() - 100)
                end = min(len(document_content), match.end() + 100)
                return document_content[start:end]
        
        return None
    
    def _extract_economic_value(self, term_name: str, document_content: str) -> Dict[str, Any]:
        """
        Extract economic value from document content for canonical EconomicTerm nodes.
        
        Args:
            term_name: Name of the economic term (e.g., "PurchasePrice")
            document_content: Full document content
            
        Returns:
            Dict with value, currency, value_type, formula
        """
        result = {
            "value": None,
            "currency": None,
            "value_type": "string",
            "formula": None
        }
        
        term_lower = term_name.lower()
        
        # PurchasePrice: Look for Enterprise Value
        if "price" in term_lower and "purchase" in term_lower:
            patterns = [
                r'Enterprise\s+Value\s+(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
                r'Enterprise\s+Value\s+(EUR|USD|GBP|CHF)\s+(\d{6,}(?:\.\d{2})?)',
                r'Purchase\s+Price\s+(?:shall\s+be|is|equals?)\s+(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
            ]
            for pattern in patterns:
                match = re.search(pattern, document_content, re.IGNORECASE)
                if match:
                    currency = match.group(1).upper()
                    amount_str = match.group(2).replace(',', '').replace(' ', '')
                    try:
                        amount = float(amount_str)
                        if amount >= 1000000:  # At least 1 million
                            result["value"] = amount
                            result["currency"] = currency
                            result["value_type"] = "float"
                            return result
                    except (ValueError, AttributeError):
                        continue
        
        # WorkingCapital/NetDebt: Look for formula definitions
        elif "capital" in term_lower or "debt" in term_lower:
            formula_patterns = [
                r'positive\s+or\s+negative\s+as\s+at\s+(?:the\s+)?Effective\s+Time\s+calculated\s+per\s+Adjustment\s+Principles',
                r'positive\s+or\s+negative\s+calculated\s+per\s+Adjustment\s+Principles',
            ]
            for pattern in formula_patterns:
                match = re.search(pattern, document_content, re.IGNORECASE)
                if match:
                    result["formula"] = match.group(0)
                    result["value_type"] = "formula"
                    return result
        
        # AdjustmentPrinciples: Look for schedule reference
        elif "adjustment" in term_lower or "principles" in term_lower:
            schedule_match = re.search(r'Adjustment\s+Principles[^.]*Schedule\s+(\d+\.\d+[A-Z]+)', document_content, re.IGNORECASE)
            if schedule_match:
                result["value"] = f"Schedule {schedule_match.group(1)}"
                result["value_type"] = "reference"
        
        return result
    
    def _try_load_reference_ontology(self):
        """Try to load reference ontology CSV from project root"""
        try:
            # Try to find project root (go up from current file)
            # File is at: contexual_intelligence/services/ontology/canonical_node_extractor.py
            # Project root is: contexual_intelligence/../ (one level up from contexual_intelligence)
            current_file = Path(__file__)
            # Go up 4 levels: ontology -> services -> contexual_intelligence -> project_root
            project_root = current_file.parent.parent.parent.parent
            
            # Look for reference ontology CSV
            nodes_csv = project_root / "Zephyr_Ontology_Phase1(Nodes).csv"
            if nodes_csv.exists():
                self._load_reference_ontology_from_csv(str(nodes_csv))
                logger.info(f"✅ Loaded reference ontology from {nodes_csv} ({len(self.REFERENCE_CANONICAL_NODES)} nodes)")
            else:
                logger.warning(f"⚠️ Reference ontology CSV not found at {nodes_csv}, using hardcoded reference")
                logger.warning(f"   Searched path: {nodes_csv.absolute()}")
        except Exception as e:
            logger.debug(f"Could not load reference ontology CSV: {e}, using hardcoded reference")
    
    def _load_reference_ontology_from_csv(self, csv_path: str):
        """Load reference ontology nodes from CSV and enhance REFERENCE_CANONICAL_NODES"""
        try:
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                loaded_count = 0
                for row in reader:
                    node_label = row.get('Node_Label', '').strip()
                    node_type_str = row.get('Node_Type', '').strip()
                    importance = row.get('Critical_Importance', '').strip()
                    
                    if not node_label or not node_type_str:
                        continue
                    
                    # Map CSV node types to NodeType enum
                    node_type = self._map_csv_node_type_to_enum(node_type_str)
                    if not node_type:
                        continue
                    
                    # Only include CRITICAL and HIGH importance nodes
                    if importance not in ['CRITICAL', 'HIGH']:
                        continue
                    
                    # Add to reference ontology if not already present
                    if node_label not in self.REFERENCE_CANONICAL_NODES:
                        layer = row.get('Ontology_Layer', '').strip()
                        self.REFERENCE_CANONICAL_NODES[node_label] = {
                            "type": node_type,
                            "layer": layer,
                            "importance": importance
                        }
                        loaded_count += 1
                        logger.debug(f"Added reference node from CSV: {node_label} ({node_type.value})")
            
            if loaded_count > 0:
                logger.info(f"✅ Enhanced reference ontology with {loaded_count} additional canonical nodes from CSV (total: {len(self.REFERENCE_CANONICAL_NODES)})")
        except Exception as e:
            logger.warning(f"Could not load reference ontology from CSV {csv_path}: {e}")
    
    def _map_csv_node_type_to_enum(self, csv_type: str) -> Optional[NodeType]:
        """Map CSV node type string to NodeType enum"""
        type_mapping = {
            "DefinedTerm": NodeType.DEFINED_TERM,
            "LegalConcept": NodeType.LEGAL_CONCEPT,
            "EconomicTerm": NodeType.ECONOMIC_TERM,
            "Obligation (Ontology)": NodeType.OBLIGATION,
            "ObligationSet (Ontology)": NodeType.OBLIGATION_SET,
            "Party": NodeType.PARTY,
            "LegalEntity": NodeType.LEGAL_ENTITY,
            "Qualifier": NodeType.QUALIFIER,
            "ContextualConcept": NodeType.CONTEXTUAL_CONCEPT,
            "TimingConcept": NodeType.TIMING_CONCEPT,
            "ContractualObject": NodeType.CONTRACTUAL_OBJECT,
            "EventConcept": NodeType.EVENT_CONCEPT,
            "DeliverableObject": NodeType.DELIVERABLE_OBJECT,
            "MetaConcept": NodeType.META_CONCEPT,
        }
        return type_mapping.get(csv_type)
    
    def _build_enhanced_normalization_map(self):
        """Build enhanced normalization map from reference ontology"""
        # Add variations for each reference node
        for canonical_name, node_info in self.REFERENCE_CANONICAL_NODES.items():
            # Add camelCase variations
            if ' ' in canonical_name:
                # "Purchase Price" -> "PurchasePrice"
                camel_case = ''.join(word.capitalize() for word in canonical_name.split())
                self.NAME_NORMALIZATION[r'\b' + re.escape(canonical_name.lower()) + r'\b'] = canonical_name
                self.NAME_NORMALIZATION[r'\b' + re.escape(camel_case.lower()) + r'\b'] = canonical_name
            
            # Add common variations based on node type
            node_type = node_info.get("type")
            name_lower = canonical_name.lower()
            
            # Party variations
            if node_type == NodeType.PARTY:
                if "seller" in name_lower:
                    # Map seller variations to Seller
                    self.NAME_NORMALIZATION[r"sellers?\s*(?:bank\s*account|knowledge|guarantor|debt)"] = "Seller"
                elif "buyer" in name_lower:
                    # Map buyer variations to Buyer
                    self.NAME_NORMALIZATION[r"buyers?\s*(?:tax\s*dd\s*report|guarantor)"] = "Buyer"
            
            # Economic term variations
            elif node_type == NodeType.ECONOMIC_TERM:
                if "price" in name_lower:
                    self.NAME_NORMALIZATION[r"(?:purchase\s*price|enterprise\s*value|estimated\s*purchase\s*price)"] = "PurchasePrice"
                elif "capital" in name_lower:
                    self.NAME_NORMALIZATION[r"(?:working\s*capital|estimated\s*closing\s*working\s*capital)"] = "WorkingCapital"
                elif "debt" in name_lower:
                    self.NAME_NORMALIZATION[r"(?:net\s*debt|estimated\s*closing\s*net\s*debt)"] = "NetDebt"
            
            # Legal entity variations - dynamically normalize based on document content
            # No hardcoded entity names - normalization patterns are built from reference ontology
        
        logger.debug(f"Built enhanced normalization map with {len(self.NAME_NORMALIZATION)} patterns")
    
    def matches_reference_ontology(self, node_name: str, node_type: Optional[NodeType] = None) -> Optional[str]:
        """
        Check if a node name matches a reference ontology node.
        
        Args:
            node_name: Node name to check
            node_type: Optional node type for filtering
            
        Returns:
            Canonical name if matches reference ontology, None otherwise
        """
        # Normalize the name first
        normalized = self.normalize_node_name(node_name, node_type)
        
        # Check exact match
        if normalized in self.REFERENCE_CANONICAL_NODES:
            ref_info = self.REFERENCE_CANONICAL_NODES[normalized]
            if node_type is None or ref_info["type"] == node_type:
                return normalized
        
        # Check fuzzy match (STRICT - only close matches)
        normalized_lower = normalized.lower().strip()
        normalized_no_spaces = normalized_lower.replace(" ", "").replace("-", "").replace("_", "")
        
        for canonical_name, ref_info in self.REFERENCE_CANONICAL_NODES.items():
            if node_type and ref_info["type"] != node_type:
                continue
            
            canonical_lower = canonical_name.lower().strip()
            canonical_no_spaces = canonical_lower.replace(" ", "").replace("-", "").replace("_", "")
            
            # Exact match (case-insensitive)
            if normalized_lower == canonical_lower:
                return canonical_name
            
            # CamelCase/NoSpace match (e.g., "OrdinaryCourseOfBusiness" == "Ordinary Course Of Business")
            if normalized_no_spaces == canonical_no_spaces:
                return canonical_name
            
            # Very strict word match - all words must match (order can vary)
            normalized_words = set(normalized_lower.split())
            canonical_words = set(canonical_lower.split())
            if normalized_words and canonical_words:
                # Only match if ALL words are present (100% word match, not 70%)
                if normalized_words == canonical_words:
                    return canonical_name
                
                # Allow single word variations (e.g., "Seller" matches "Sellers" or "Seller's")
                if len(normalized_words) == 1 and len(canonical_words) == 1:
                    norm_word = list(normalized_words)[0]
                    canon_word = list(canonical_words)[0]
                    # Remove common suffixes/possessives
                    norm_base = norm_word.rstrip("'s").rstrip("s")
                    canon_base = canon_word.rstrip("'s").rstrip("s")
                    if norm_base == canon_base:
                        return canonical_name
        
        return None
    
    def get_node_importance(self, node_name: str, node_type: Optional[NodeType] = None) -> Optional[str]:
        """
        Get importance level for a node from reference ontology (Strategy 3: Importance-Based Filtering).
        
        Args:
            node_name: Node name to check
            node_type: Optional node type for filtering
            
        Returns:
            Importance level (CRITICAL, HIGH, MEDIUM, LOW) or None if not in reference ontology
        """
        canonical_match = self.matches_reference_ontology(node_name, node_type)
        if canonical_match and canonical_match in self.REFERENCE_CANONICAL_NODES:
            return self.REFERENCE_CANONICAL_NODES[canonical_match].get("importance", "MEDIUM")
        return None
    
    def check_node_exists_in_neo4j(
        self, 
        node_name: str, 
        node_type: NodeType, 
        document_id: str,
        matter_id: Optional[str] = None,
        similarity_threshold: float = 0.85
    ) -> Optional[Dict[str, Any]]:
        """
        Check if a similar node already exists in Neo4j (Strategy 4: Aggressive Pre-Creation Deduplication).
        
        Args:
            node_name: Node name to check
            node_type: Node type
            document_id: Document identifier
            matter_id: Optional matter identifier
            similarity_threshold: Similarity threshold (0.0 to 1.0)
            
        Returns:
            Existing node dict if found, None otherwise
        """
        # Normalize name for matching
        normalized_name = self.normalize_node_name(node_name, node_type)
        normalized_lower = normalized_name.lower().strip()
        
        # Build query to find similar nodes
        # Use fuzzy matching with multiple conditions
        query = f"""
        MATCH (n:{node_type.value})
        WHERE n.document_id = $document_id
          AND (
            toLower(n.name) = $normalized_lower
            OR toLower(n.name) CONTAINS $normalized_lower
            OR $normalized_lower CONTAINS toLower(n.name)
            OR toLower(n.canonical_name) = $normalized_lower
            OR toLower(n.canonical_name) CONTAINS $normalized_lower
          )
        RETURN n.id as id, n.name as name, n.canonical_name as canonical_name, labels(n) as labels
        LIMIT 1
        """
        
        params = {
            "document_id": document_id,
            "normalized_lower": normalized_lower
        }
        
        if matter_id:
            query = query.replace(
                "WHERE n.document_id = $document_id",
                "WHERE n.document_id = $document_id AND n.matter_id = $matter_id"
            )
            params["matter_id"] = matter_id
        
        result = self.neo4j.query(query, params)
        
        if result:
            existing_node = result[0]
            existing_name = existing_node.get("name", "")
            
            # Calculate similarity score (Strategy 5: Semantic Similarity)
            similarity = self._calculate_similarity(normalized_lower, existing_name.lower())
            
            if similarity >= similarity_threshold:
                logger.debug(f"Found similar existing node: '{existing_name}' (similarity: {similarity:.2f}) for '{node_name}'")
                return existing_node
        
        return None
    
    def _calculate_similarity(self, str1: str, str2: str) -> float:
        """
        Calculate similarity score between two strings (Strategy 5: Semantic Similarity).
        
        Args:
            str1: First string
            str2: Second string
            
        Returns:
            Similarity score (0.0 to 1.0)
        """
        if not str1 or not str2:
            return 0.0
        
        str1 = str1.lower().strip()
        str2 = str2.lower().strip()
        
        # Exact match
        if str1 == str2:
            return 1.0
        
        # Contains match
        if str1 in str2 or str2 in str1:
            # Calculate containment ratio
            shorter = min(len(str1), len(str2))
            longer = max(len(str1), len(str2))
            if longer > 0:
                return shorter / longer * 0.9  # Slightly less than 1.0 for containment
        
        # Word overlap (Jaccard similarity)
        words1 = set(str1.split())
        words2 = set(str2.split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = len(words1 & words2)
        union = len(words1 | words2)
        
        if union == 0:
            return 0.0
        
        jaccard = intersection / union
        
        # Character-level similarity
        chars1 = set(str1)
        chars2 = set(str2)
        char_intersection = len(chars1 & chars2)
        char_union = len(chars1 | chars2)
        char_similarity = char_intersection / char_union if char_union > 0 else 0.0
        
        # Combine word and character similarity
        combined_similarity = (jaccard * 0.7) + (char_similarity * 0.3)
        
        return combined_similarity
    
    def validate_against_reference_ontology(
        self,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Validate extracted nodes against reference ontology (Strategy 6: Reference Ontology Validation).
        
        Args:
            document_id: Document identifier
            matter_id: Optional matter identifier
            
        Returns:
            Validation summary with match statistics
        """
        summary = {
            "total_extracted": 0,
            "matching_reference": 0,
            "not_matching": 0,
            "missing_reference_nodes": [],
            "extra_nodes": []
        }
        
        # Get all ontology nodes (exclude structural)
        structural_types = [NodeType.CLAUSE, NodeType.DECISION_ATOM, NodeType.DOCUMENT, NodeType.MATTER]
        
        for node_type in NodeType:
            if node_type in structural_types:
                continue
            
            # Use OPTIONAL MATCH to avoid warnings when label doesn't exist in database
            # This is more efficient than checking label existence first
            query = f"""
            OPTIONAL MATCH (n:{node_type.value})
            WHERE n.document_id = $document_id
            WITH n
            WHERE n IS NOT NULL
            RETURN n.name as name, n.id as id, labels(n) as labels
            """
            
            params = {"document_id": document_id}
            if matter_id:
                query = query.replace(
                    "WHERE n.document_id = $document_id",
                    "WHERE n.document_id = $document_id AND n.matter_id = $matter_id"
                )
                params["matter_id"] = matter_id
            
            try:
                results = self.neo4j.query(query, params)
            except Exception as e:
                # If label doesn't exist, Neo4j may still throw an error
                # Log and continue to next node type
                logger.debug(f"Label {node_type.value} not found in database (this is expected for new node types): {e}")
                results = []
            summary["total_extracted"] += len(results)
            
            for result in results:
                node_name = result.get("name", "")
                if node_name:
                    match = self.matches_reference_ontology(node_name, node_type)
                    if match:
                        summary["matching_reference"] += 1
                    else:
                        summary["not_matching"] += 1
                        summary["extra_nodes"].append({
                            "name": node_name,
                            "type": node_type.value
                        })
        
        # Check for missing reference nodes
        existing_canonical = self._get_existing_canonical_nodes(document_id, matter_id)
        for canonical_name in self.REFERENCE_CANONICAL_NODES.keys():
            if canonical_name not in existing_canonical:
                summary["missing_reference_nodes"].append(canonical_name)
        
        match_rate = (summary["matching_reference"] / summary["total_extracted"] * 100) if summary["total_extracted"] > 0 else 0
        
        logger.info(f"Reference ontology validation: {summary['matching_reference']}/{summary['total_extracted']} nodes match ({match_rate:.1f}%)")
        logger.info(f"Missing reference nodes: {len(summary['missing_reference_nodes'])}")
        logger.info(f"Extra nodes (not in reference): {len(summary['extra_nodes'])}")
        
        return summary
    
    def map_node_type_to_reference(self, extracted_type: NodeType) -> NodeType:
        """
        Map extracted node type to reference ontology type (Strategy 7: Node Type Consolidation).
        
        Args:
            extracted_type: Extracted node type
            
        Returns:
            Mapped node type (may be same or consolidated)
        """
        # Type consolidation mapping
        type_mapping = {
            # Keep as-is for reference ontology types
            NodeType.DEFINED_TERM: NodeType.DEFINED_TERM,
            NodeType.LEGAL_CONCEPT: NodeType.LEGAL_CONCEPT,
            NodeType.ECONOMIC_TERM: NodeType.ECONOMIC_TERM,
            NodeType.OBLIGATION: NodeType.OBLIGATION,
            NodeType.OBLIGATION_SET: NodeType.OBLIGATION_SET,
            NodeType.PARTY: NodeType.PARTY,
            NodeType.LEGAL_ENTITY: NodeType.LEGAL_ENTITY,
            NodeType.QUALIFIER: NodeType.QUALIFIER,
            NodeType.CONTEXTUAL_CONCEPT: NodeType.CONTEXTUAL_CONCEPT,
            NodeType.TIMING_CONCEPT: NodeType.TIMING_CONCEPT,
            NodeType.CONTRACTUAL_OBJECT: NodeType.CONTRACTUAL_OBJECT,
            NodeType.EVENT_CONCEPT: NodeType.EVENT_CONCEPT,
            NodeType.DELIVERABLE_OBJECT: NodeType.DELIVERABLE_OBJECT,
            NodeType.META_CONCEPT: NodeType.META_CONCEPT,
            
            # Consolidate similar types
            NodeType.TERM: NodeType.DEFINED_TERM,  # Terms -> DefinedTerm
            NodeType.CONCEPT: NodeType.LEGAL_CONCEPT,  # Generic concepts -> LegalConcept
            NodeType.FINANCIAL_TERM: NodeType.ECONOMIC_TERM,  # Financial -> Economic
            NodeType.COVENANT: NodeType.OBLIGATION,  # Covenants -> Obligations
            NodeType.PERSON: NodeType.PARTY,  # Person -> Party
            NodeType.ORGANIZATION: NodeType.PARTY,  # Organization -> Party
            NodeType.LIMITATION: NodeType.QUALIFIER,  # Limitation -> Qualifier
            NodeType.ASSET: NodeType.CONTRACTUAL_OBJECT,  # Asset -> ContractualObject
            NodeType.SHARE: NodeType.CONTRACTUAL_OBJECT,  # Share -> ContractualObject
        }
        
        return type_mapping.get(extracted_type, extracted_type)
