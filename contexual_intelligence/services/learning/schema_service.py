"""
Schema Service

Combined service for extraction schema management:
- Schema generation from reference SPAs
- Schema validation against hold-out SPAs
- Schema storage and versioning

Target: 90%+ coverage on hold-out SPAs.
"""

import logging
import json
import re
from typing import Dict, Any, List, Optional
from pathlib import Path
from dataclasses import dataclass, asdict, field
from collections import defaultdict
from contexual_intelligence.services.learning.spa_analysis_service import SPAAnalysisService
from contexual_intelligence.services.learning.reference_document_service import ReferenceDocumentService
from contexual_intelligence.services.generation.llm_service import LLMService
# Lazy import Neo4jClient to avoid circular dependencies
# Neo4jClient will be imported only when needed

logger = logging.getLogger(__name__)


@dataclass
class EntityType:
    """Entity type definition in schema"""
    name: str
    required: bool
    extraction_patterns: List[str]
    validation_rules: List[Dict[str, Any]]
    spa_section: Optional[str] = None
    loi_sources: List[str] = None
    description: Optional[str] = None


@dataclass
class RelationshipType:
    """Relationship type definition in schema"""
    name: str
    source_entity: str
    target_entity: str
    required: bool
    description: Optional[str] = None
    extraction_patterns: List[str] = field(default_factory=list)  # Learned patterns for extracting this relationship
    evidence_examples: List[str] = field(default_factory=list)  # Example evidence texts that led to this relationship


@dataclass
class ExtractionSchema:
    """Complete extraction schema"""
    schema_version: str
    document_type: str
    entity_types: List[EntityType]
    relationships: List[RelationshipType]
    generation_guidance: Dict[str, Any]
    metadata: Dict[str, Any]


class SchemaService:
    """
    Combined service for extraction schema management.
    
    Provides:
    - Schema generation from reference SPAs
    - Schema validation against hold-out SPAs (90%+ target)
    - Schema storage and versioning
    """
    
    def __init__(
        self,
        spa_analysis_service: Optional[SPAAnalysisService] = None,
        repository: Optional[ReferenceDocumentService] = None,
        storage_path: Optional[str] = None,
        llm_service: Optional[LLMService] = None
    ):
        """
        Initialize schema service.
        
        Args:
            spa_analysis_service: Optional SPA analysis service instance
            repository: Optional reference document repository
            storage_path: Path to storage directory (default: config/extraction_schemas/)
            llm_service: Optional LLMService for learning patterns from SPAs
        """
        self.repository = repository or ReferenceDocumentService()
        self.spa_analysis_service = spa_analysis_service or SPAAnalysisService(self.repository)
        # Initialize LLMService with lower temperature for consistent pattern learning
        self.llm_service = llm_service or LLMService(temperature=0.2)
        # Neo4j client for fetching reference graphs (lazy initialization to avoid circular imports)
        self._neo4j_client = None
        
        # Storage setup
        if storage_path is None:
            project_root = Path(__file__).parent.parent.parent.parent
            storage_path = project_root / "contexual_intelligence" / "config" / "extraction_schemas"
        
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"Schema Service initialized at {self.storage_path} (with LLM pattern learning and graph-based learning)")
    
    @property
    def neo4j_client(self):
        """Lazy initialization of Neo4jClient to avoid circular imports."""
        if self._neo4j_client is None:
            from contexual_intelligence.services.ontology.neo4j_client import Neo4jClient
            self._neo4j_client = Neo4jClient()
        return self._neo4j_client
    
    def _fetch_graphs_for_reference_spas(
        self,
        reference_spa_ids: List[str]
    ) -> List[Dict[str, Any]]:
        """
        Fetch graphs from Neo4j for reference SPA documents.
        
        Args:
            reference_spa_ids: List of SPA document IDs
            
        Returns:
            List of graph dictionaries with 'nodes' and 'edges'
        """
        graphs = []
        
        for spa_id in reference_spa_ids:
            try:
                # Try to fetch graph by document_id first
                graph = self._fetch_graph_from_neo4j(document_id=spa_id)
                if graph:
                    graphs.append(graph)
                    logger.debug(f"Fetched graph for SPA {spa_id}: {len(graph.get('nodes', []))} nodes, {len(graph.get('edges', []))} edges")
                else:
                    logger.warning(f"Could not fetch graph for SPA {spa_id}")
            except Exception as e:
                logger.warning(f"Error fetching graph for SPA {spa_id}: {e}")
                continue
        
        logger.info(f"Fetched {len(graphs)} graphs from {len(reference_spa_ids)} reference SPAs")
        return graphs
    
    # ========== Schema Generation ==========
    
    def generate_schema(
        self,
        reference_spa_ids: List[str],
        document_type: str = "LOI",
        reference_graphs: Optional[List[Dict[str, Any]]] = None,
        use_graph_learning: bool = True
    ) -> ExtractionSchema:
        """
        Generate extraction schema from reference SPAs.
        
        This schema is an LOI extraction schema that maps LOI content → SPA entities.
        It learns from reference SPAs what entities are needed, then uses backward
        mapping to determine where to extract them from LOI documents.
        
        Args:
            reference_spa_ids: List of reference SPA document IDs (used for learning)
            document_type: Document type for extraction (default: "LOI" - the schema extracts from LOI documents)
        
        Returns:
            ExtractionSchema instance (for extracting from LOI documents)
        """
        logger.info(f"Generating schema from {len(reference_spa_ids)} reference SPAs")
        
        # Analyze all SPAs
        all_analyses = []
        all_mappings = []
        
        for spa_id in reference_spa_ids:
            try:
                analysis = self.spa_analysis_service.analyze_spa(spa_id)
                all_analyses.append(analysis)
                
                mapping = self.spa_analysis_service.map_loi_to_spa(spa_id)
                all_mappings.append(mapping)
            except Exception as e:
                logger.warning(f"Error processing SPA {spa_id}: {e}")
        
        # Extract entity types
        entity_types = self._extract_entity_types(all_analyses, all_mappings)
        
        # Extract relationships - enhanced with graph-based learning
        if use_graph_learning:
            # Fetch graphs if not provided
            if reference_graphs is None:
                logger.info("Fetching graphs from Neo4j for reference SPAs...")
                reference_graphs = self._fetch_graphs_for_reference_spas(reference_spa_ids)
            
            if reference_graphs:
                logger.info(f"Using graph-based learning from {len(reference_graphs)} reference graphs")
                relationships = self._extract_relationships_enhanced(all_analyses, reference_graphs)
            else:
                logger.warning("No graphs available, falling back to traditional relationship extraction")
                relationships = self._extract_relationships(all_analyses)
        else:
            # Fallback to traditional method
            relationships = self._extract_relationships(all_analyses)
        
        # Generate guidance
        generation_guidance = self._generate_guidance(all_analyses, all_mappings)
        
        # Schema is for extracting from LOI documents (not SPA documents)
        # The document_type should be "LOI" since this schema tells us how to extract from LOI
        extraction_document_type = "LOI" if document_type.upper() in ["SPA", "LOI", "LETTER OF INTENT"] else document_type
        
        schema = ExtractionSchema(
            schema_version="1.0",
            document_type=extraction_document_type,  # Schema is for LOI extraction
            entity_types=entity_types,
            relationships=relationships,
            generation_guidance=generation_guidance,
            metadata={
                "reference_spa_count": len(reference_spa_ids),
                "analyzed_count": len(all_analyses),
                "generation_date": self._get_timestamp(),
                "purpose": "LOI extraction schema - maps LOI content to SPA entities",
                "learned_from": "reference SPAs via backward mapping",
                "learning_method": "graph-based few-shot learning" if use_graph_learning else "traditional LLM-based learning"
            }
        )
        
        logger.info(f"Schema generated: {len(entity_types)} entity types, {len(relationships)} relationships")
        return schema
    
    def _extract_entity_types(
        self,
        analyses: List[Any],
        mappings: List[Any]
    ) -> List[EntityType]:
        """
        Extract entity types from analyses and mappings.
        ENHANCED: Uses LLM to learn actual patterns from reference SPAs.
        """
        logger.info("Learning entity extraction patterns from reference SPAs using LLM...")
        
        # Use LLM to learn patterns from reference SPAs
        learned_entities = self._learn_entity_patterns_from_spas(analyses)
        
        # Merge with base entity definitions
        entity_types = self._merge_learned_patterns(learned_entities, analyses, mappings)
        
        logger.info(f"Extracted {len(entity_types)} entity types with learned patterns")
        return entity_types
    
    def _learn_entity_patterns_from_spas(
        self,
        analyses: List[Any]
    ) -> Dict[str, Dict[str, Any]]:
        """
        Use LLM to learn actual extraction patterns from reference SPAs.
        This replaces hardcoded patterns with patterns learned from real documents.
        """
        # Define entity types to learn - expanded list for better coverage
        entity_types_to_learn = [
            "PurchasePrice", "Currency", "IndemnityCap", "BasketType", 
            "SurvivalPeriod", "ClosingDate", "Buyer", "Seller",
            # Additional entities for improved coverage
            "EscrowAmount", "WorkingCapital", "Earnout", "RepresentationsWarranties",
            "Covenants", "ConditionsPrecedent", "DisclosureSchedules", "DealStructure"
        ]
        
        learned_entities = {}
        
        # Collect examples from all SPAs
        for entity_name in entity_types_to_learn:
            try:
                patterns = self._learn_patterns_for_entity(entity_name, analyses)
                if patterns:
                    learned_entities[entity_name] = patterns
                    logger.debug(f"Learned {len(patterns.get('extraction_patterns', []))} patterns for {entity_name}")
            except Exception as e:
                logger.warning(f"Error learning patterns for {entity_name}: {e}")
                continue
        
        return learned_entities
    
    def _learn_patterns_for_entity(
        self,
        entity_name: str,
        analyses: List[Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Use LLM to learn extraction patterns for a specific entity from SPA analyses.
        """
        # Collect examples from SPA sections
        # Use more SPAs for learning when available (up to 20 for better coverage)
        max_spas_for_learning = min(20, len(analyses))
        examples = []
        for analysis in analyses[:max_spas_for_learning]:
            for section in analysis.sections:
                # Check if this entity might be in this section
                if self._entity_likely_in_section(entity_name, section):
                    # Extract relevant context
                    context = section.content[:1000]  # First 1000 chars
                    examples.append({
                        "section_number": section.section_number,
                        "section_title": section.title,
                        "context": context
                    })
        
        if not examples:
            return None
        
        # Build LLM prompt to learn patterns
        prompt = self._build_pattern_learning_prompt(entity_name, examples)
        
        system_prompt = """You are an expert at analyzing legal documents to learn extraction patterns.

Your task is to identify:
1. Common phrases/patterns where this entity appears
2. Regex patterns that would match these appearances
3. Expected sections where this entity typically appears
4. Validation rules (numeric ranges, enum values, etc.)

Return ONLY valid JSON with the learned patterns."""
        
        try:
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=2000
                # Temperature is set in LLMService constructor (0.2 for consistent pattern learning)
            )
            
            # Parse response
            patterns = self._parse_pattern_learning_response(response, entity_name)
            return patterns
            
        except Exception as e:
            logger.warning(f"Error learning patterns for {entity_name} via LLM: {e}")
            return None
    
    def _build_pattern_learning_prompt(
        self,
        entity_name: str,
        examples: List[Dict[str, Any]]
    ) -> str:
        """Build prompt for LLM to learn extraction patterns"""
        prompt_parts = [
            f"Analyze the following examples to learn extraction patterns for '{entity_name}' entity.",
            "",
            "EXAMPLES FROM REFERENCE SPAs:",
            ""
        ]
        
        # Use more examples when available (up to 10 for better pattern learning)
        max_examples = min(10, len(examples))
        for i, example in enumerate(examples[:max_examples], 1):
            prompt_parts.extend([
                f"Example {i}:",
                f"Section: {example['section_number']} - {example['section_title']}",
                f"Context: {example['context'][:500]}...",
                ""
            ])
        
        prompt_parts.extend([
            "TASK:",
            "1. Identify common phrases/patterns where '{entity_name}' appears",
            "2. Generate regex patterns that would match these appearances",
            "3. Identify the typical section number where this entity appears",
            "4. Determine validation rules (numeric? enum? date? string?)",
            "",
            "Return JSON in this format:",
            json.dumps({
                "entity_name": entity_name,
                "extraction_patterns": [
                    "pattern1",
                    "pattern2"
                ],
                "spa_section": "2.1",
                "validation_rules": [
                    {"type": "numeric", "min": 0}
                ],
                "common_phrases": [
                    "phrase1",
                    "phrase2"
                ]
            }, indent=2)
        ])
        
        return "\n".join(prompt_parts)
    
    def _parse_pattern_learning_response(
        self,
        response: str,
        entity_name: str
    ) -> Optional[Dict[str, Any]]:
        """Parse LLM response with learned patterns"""
        try:
            # Remove markdown code blocks first
            json_str = re.sub(r'```json\s*', '', response)
            json_str = re.sub(r'```\s*', '', json_str)
            json_str = json_str.strip()
            
            # Try to find JSON object by matching balanced braces
            # Start from the first '{' and find the matching '}'
            start_idx = json_str.find('{')
            if start_idx == -1:
                # No JSON found, try parsing the whole response
                patterns = json.loads(json_str)
            else:
                # Find matching closing brace by counting braces
                brace_count = 0
                end_idx = start_idx
                for i in range(start_idx, len(json_str)):
                    if json_str[i] == '{':
                        brace_count += 1
                    elif json_str[i] == '}':
                        brace_count -= 1
                        if brace_count == 0:
                            end_idx = i + 1
                            break
                
                if brace_count == 0:
                    # Found balanced JSON
                    json_str = json_str[start_idx:end_idx]
                else:
                    # Unbalanced braces, try parsing from first '{' to end
                    json_str = json_str[start_idx:]
            
            # Parse JSON
            patterns = json.loads(json_str)
            
            # Validate structure - accept both "extraction_patterns" and "patterns"
            if "extraction_patterns" in patterns:
                return patterns
            elif "patterns" in patterns:
                # Convert "patterns" to "extraction_patterns" for consistency
                patterns["extraction_patterns"] = patterns.pop("patterns")
                return patterns
            else:
                return None
            
        except Exception as e:
            logger.warning(f"Error parsing pattern learning response: {e}")
            return None
    
    def _entity_likely_in_section(
        self,
        entity_name: str,
        section: Any
    ) -> bool:
        """Check if entity is likely to appear in this section"""
        entity_keywords = {
            "PurchasePrice": ["purchase", "price", "consideration", "amount", "value"],
            "Currency": ["currency", "eur", "usd", "gbp", "chf", "dollar", "euro"],
            "IndemnityCap": ["indemnity", "cap", "limit", "maximum"],
            "BasketType": ["basket", "deductible", "first dollar", "tipping"],
            "SurvivalPeriod": ["survival", "period", "months", "years"],
            "ClosingDate": ["closing", "date", "effective"],
            "Buyer": ["buyer", "purchaser", "acquiring"],
            "Seller": ["seller", "vendor", "selling"],
            # Additional entity keywords
            "EscrowAmount": ["escrow", "holdback", "escrow amount"],
            "WorkingCapital": ["working capital", "net working capital", "nwc"],
            "Earnout": ["earnout", "earn-out", "earn out", "contingent consideration"],
            "RepresentationsWarranties": ["representations", "warranties", "reps and warranties"],
            "Covenants": ["covenants", "interim covenants", "post-closing covenants"],
            "ConditionsPrecedent": ["conditions precedent", "closing conditions", "cp"],
            "DisclosureSchedules": ["disclosure schedule", "schedule", "exhibits"],
            "DealStructure": ["deal structure", "transaction structure", "merger", "acquisition"]
        }
        
        keywords = entity_keywords.get(entity_name, [entity_name.lower()])
        section_text = (section.title + " " + section.content[:500]).lower()
        
        return any(kw in section_text for kw in keywords)
    
    def _merge_learned_patterns(
        self,
        learned_entities: Dict[str, Dict[str, Any]],
        analyses: List[Any],
        mappings: List[Any]
    ) -> List[EntityType]:
        """Merge learned patterns with base entity definitions"""
        # Base entity definitions (fallback if learning fails)
        common_entities = {
            "PurchasePrice": {
                "required": True,
                "spa_section": "2.1",
                "loi_sources": ["purchase_price", "consideration", "enterprise_value"],
                "patterns": [r'\$\d+[,\d]*', r'purchase\s+price[:\s]+([\d,]+)'],
                "validation": [{"type": "numeric", "min": 0}]
            },
            "Currency": {
                "required": True,
                "spa_section": "2.1",
                "loi_sources": ["currency"],
                "patterns": [r'(EUR|USD|GBP|CHF)'],
                "validation": [{"type": "enum", "values": ["EUR", "USD", "GBP", "CHF"]}]
            },
            "IndemnityCap": {
                "required": False,
                "spa_section": "8.1",
                "loi_sources": ["cap_percent"],
                "patterns": [r'(\d+(?:\.\d+)?)\s*%'],
                "validation": [{"type": "numeric", "min": 0, "max": 100}]
            },
            "BasketType": {
                "required": False,
                "spa_section": "8.1",
                "loi_sources": ["basket_type"],
                "patterns": [r'(first\s+dollar|deductible|tipping)'],
                "validation": [{"type": "enum", "values": ["first_dollar", "deductible", "tipping"]}]
            },
            "SurvivalPeriod": {
                "required": False,
                "spa_section": "8.2",
                "loi_sources": ["survival_general_months", "survival_fundamental_months"],
                "patterns": [r'(\d+)\s*(?:months?|years?)'],
                "validation": [{"type": "numeric", "min": 0}]
            },
            "ClosingDate": {
                "required": True,
                "spa_section": "3.1",
                "loi_sources": ["closing_date", "target_closing_date"],
                "patterns": [r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}'],
                "validation": [{"type": "date"}]
            },
            "Buyer": {
                "required": True,
                "spa_section": "1.1",
                "loi_sources": ["buyer"],
                "patterns": [r'([A-Z][a-z]+\s+(?:Inc\.|LLC|Ltd\.|Corp\.))'],
                "validation": [{"type": "string", "min_length": 1}]
            },
            "Seller": {
                "required": True,
                "spa_section": "1.1",
                "loi_sources": ["seller"],
                "patterns": [r'([A-Z][a-z]+\s+(?:Inc\.|LLC|Ltd\.|Corp\.))'],
                "validation": [{"type": "string", "min_length": 1}]
            },
            # Additional entities for improved coverage
            "EscrowAmount": {
                "required": False,
                "spa_section": "2.2",
                "loi_sources": ["escrow_amount", "escrow"],
                "patterns": [r'escrow[:\s]+([\d,]+)', r'\$\s*([\d,]+)\s+escrow'],
                "validation": [{"type": "numeric", "min": 0}]
            },
            "WorkingCapital": {
                "required": False,
                "spa_section": "2.3",
                "loi_sources": ["working_capital", "net_working_capital"],
                "patterns": [r'working\s+capital[:\s]+([\d,]+)', r'net\s+working\s+capital[:\s]+([\d,]+)'],
                "validation": [{"type": "numeric"}]
            },
            "Earnout": {
                "required": False,
                "spa_section": "2.4",
                "loi_sources": ["earnout", "earn_out"],
                "patterns": [r'earn[-\s]?out[:\s]+([\d,]+)', r'contingent\s+consideration[:\s]+([\d,]+)'],
                "validation": [{"type": "numeric", "min": 0}]
            },
            "RepresentationsWarranties": {
                "required": False,
                "spa_section": "4.1",
                "loi_sources": ["representations", "warranties"],
                "patterns": [r'representations?\s+and\s+warranties?', r'reps?\s+and\s+warranties?'],
                "validation": [{"type": "string"}]
            },
            "Covenants": {
                "required": False,
                "spa_section": "5.1",
                "loi_sources": ["covenants"],
                "patterns": [r'covenants?', r'interim\s+covenants?'],
                "validation": [{"type": "string"}]
            },
            "ConditionsPrecedent": {
                "required": False,
                "spa_section": "6.1",
                "loi_sources": ["conditions_precedent", "closing_conditions"],
                "patterns": [r'conditions?\s+precedent', r'closing\s+conditions?'],
                "validation": [{"type": "string"}]
            },
            "DisclosureSchedules": {
                "required": False,
                "spa_section": "4.2",
                "loi_sources": ["disclosure_schedules", "schedules"],
                "patterns": [r'disclosure\s+schedule', r'schedule\s+\d+'],
                "validation": [{"type": "string"}]
            },
            "DealStructure": {
                "required": False,
                "spa_section": "1.2",
                "loi_sources": ["deal_structure", "transaction_structure"],
                "patterns": [r'deal\s+structure', r'transaction\s+structure', r'merger|acquisition|purchase'],
                "validation": [{"type": "enum", "values": ["merger", "acquisition", "purchase", "asset_purchase", "stock_purchase"]}]
            }
        }
        
        # Convert to EntityType objects, merging learned patterns
        entity_types = []
        for name, base_config in common_entities.items():
            # Check if we learned patterns for this entity
            learned = learned_entities.get(name)
            
            if learned:
                # Merge learned patterns with base patterns (avoid duplicates)
                learned_patterns = learned.get("extraction_patterns", [])
                base_patterns = base_config.get("patterns", [])
                # Combine and deduplicate patterns
                all_patterns = list(set(learned_patterns + base_patterns))
                extraction_patterns = all_patterns if all_patterns else base_patterns
                spa_section = learned.get("spa_section") or base_config.get("spa_section")
                # Merge validation rules (learned takes precedence)
                validation_rules = learned.get("validation_rules") or base_config["validation"]
                
                logger.info(f"Using {len(extraction_patterns)} learned patterns for {name} (from {len(analyses)} SPAs)")
            else:
                # Use base config
                extraction_patterns = base_config.get("patterns", [])
                spa_section = base_config.get("spa_section")
                validation_rules = base_config.get("validation", [])
                logger.debug(f"Using base patterns for {name} (no learned patterns)")
            
            entity = EntityType(
                name=name,
                required=base_config.get("required", False),
                extraction_patterns=extraction_patterns,
                validation_rules=validation_rules,
                spa_section=spa_section,
                loi_sources=base_config.get("loi_sources", []),
                description=f"{name} entity extracted from {spa_section or 'various'} sections"
            )
            entity_types.append(entity)
        
        return entity_types
    
    def _extract_relationships_enhanced(
        self,
        analyses: List[Any],
        reference_graphs: List[Dict[str, Any]]
    ) -> List[RelationshipType]:
        """
        Enhanced relationship extraction using graph-based few-shot learning.
        
        This method:
        1. Uses minimal essential base relationships
        2. Learns relationships from actual graph outputs
        3. Learns extraction patterns from evidence text
        4. Identifies missing relationships through comparison
        """
        logger.info("Starting enhanced relationship extraction with graph-based learning...")
        
        # Step 1: Get minimal essential base relationships only
        base_relationships = self._get_minimal_base_relationships()
        
        # Step 2: Learn relationships from reference graphs
        graph_learned_relationships = self._learn_relationships_from_graphs(reference_graphs, analyses)
        
        # Step 3: Learn extraction patterns for relationships
        extraction_patterns = self._learn_relationship_extraction_patterns(reference_graphs)
        
        # Step 4: Merge learned patterns into relationships
        for rel in graph_learned_relationships:
            rel_key = (rel.name, rel.source_entity, rel.target_entity)
            if rel_key in extraction_patterns:
                rel.extraction_patterns = extraction_patterns[rel_key].get("patterns", [])
                rel.evidence_examples = extraction_patterns[rel_key].get("examples", [])
        
        # Combine base and learned relationships
        all_relationships = base_relationships + graph_learned_relationships
        
        # Deduplicate (keep learned over base if conflict)
        seen = {}
        unique_relationships = []
        for rel in all_relationships:
            key = (rel.name, rel.source_entity, rel.target_entity)
            if key not in seen:
                seen[key] = rel
                unique_relationships.append(rel)
            else:
                # If learned version exists, prefer it (has patterns)
                if rel.extraction_patterns:
                    seen[key] = rel
                    # Replace in list
                    idx = unique_relationships.index(seen[key])
                    unique_relationships[idx] = rel
        
        logger.info(f"Enhanced extraction: {len(base_relationships)} base + {len(graph_learned_relationships)} learned = {len(unique_relationships)} total relationships")
        return unique_relationships
    
    def _get_minimal_base_relationships(self) -> List[RelationshipType]:
        """
        Return only minimal essential structural relationships.
        All other relationships should be learned from examples.
        """
        return [
            # Essential document structure relationships only
            RelationshipType(
                name="documentHasClause",
                source_entity="Document",
                target_entity="Clause",
                required=True,
                description="Document contains clauses (essential structure)"
            ),
            RelationshipType(
                name="matterHasDocument",
                source_entity="Matter",
                target_entity="Document",
                required=True,
                description="Matter contains documents (essential structure)"
            ),
            RelationshipType(
                name="clauseHasDecisionAtom",
                source_entity="Clause",
                target_entity="DecisionAtom",
                required=False,
                description="Clause contains decision atoms (essential structure)"
            ),
            RelationshipType(
                name="matterHasDecisionAtom",
                source_entity="Matter",
                target_entity="DecisionAtom",
                required=False,
                description="Matter contains decision atoms (essential structure)"
            ),
            RelationshipType(
                name="documentHasDecisionAtom",
                source_entity="Document",
                target_entity="DecisionAtom",
                required=False,
                description="Document contains decision atoms (essential structure)"
            )
        ]
    
    def _extract_relationships(self, analyses: List[Any]) -> List[RelationshipType]:
        """Extract relationship types from analyses - legacy method for backward compatibility"""
        # Base relationships (always included)
        relationships = [
            # Core document structure relationships
            RelationshipType(
                name="HAS_PARTY",
                source_entity="Matter",
                target_entity="Party",
                required=True,
                description="Matter has parties"
            ),
            RelationshipType(
                name="HAS_CONSIDERATION",
                source_entity="Document",
                target_entity="PurchasePrice",
                required=True,
                description="Document has purchase price"
            ),
            RelationshipType(
                name="HAS_CURRENCY",
                source_entity="PurchasePrice",
                target_entity="Currency",
                required=True,
                description="Purchase price has associated currency"
            ),
            RelationshipType(
                name="REQUIRES_CLOSING",
                source_entity="Document",
                target_entity="ClosingDate",
                required=True,
                description="Document specifies closing date"
            ),
            # Party relationships
            RelationshipType(
                name="HAS_BUYER",
                source_entity="Document",
                target_entity="Buyer",
                required=True,
                description="Document identifies buyer party"
            ),
            RelationshipType(
                name="HAS_SELLER",
                source_entity="Document",
                target_entity="Seller",
                required=True,
                description="Document identifies seller party"
            ),
            RelationshipType(
                name="PARTY_TO_PARTY",
                source_entity="Buyer",
                target_entity="Seller",
                required=True,
                description="Buyer and Seller are parties to the same transaction"
            ),
            # Financial relationships
            RelationshipType(
                name="HAS_ESCROW",
                source_entity="Document",
                target_entity="EscrowAmount",
                required=False,
                description="Document has escrow arrangement"
            ),
            RelationshipType(
                name="HAS_WORKING_CAPITAL",
                source_entity="Document",
                target_entity="WorkingCapital",
                required=False,
                description="Document specifies working capital adjustment"
            ),
            RelationshipType(
                name="ADJUSTS_PRICE",
                source_entity="WorkingCapital",
                target_entity="PurchasePrice",
                required=False,
                description="Working capital adjustment affects purchase price"
            ),
            RelationshipType(
                name="HAS_EARNOUT",
                source_entity="Document",
                target_entity="Earnout",
                required=False,
                description="Document includes earnout provision"
            ),
            RelationshipType(
                name="CONTINGENT_ON",
                source_entity="Earnout",
                target_entity="PurchasePrice",
                required=False,
                description="Earnout is contingent consideration added to purchase price"
            ),
            # Indemnity relationships
            RelationshipType(
                name="HAS_INDEMNITY",
                source_entity="Document",
                target_entity="IndemnityLimitations",
                required=False,
                description="Document has indemnity limitations"
            ),
            RelationshipType(
                name="HAS_CAP",
                source_entity="IndemnityLimitations",
                target_entity="IndemnityCap",
                required=False,
                description="Indemnity has cap"
            ),
            RelationshipType(
                name="HAS_BASKET",
                source_entity="IndemnityLimitations",
                target_entity="BasketType",
                required=False,
                description="Indemnity has basket"
            ),
            RelationshipType(
                name="HAS_SURVIVAL",
                source_entity="IndemnityLimitations",
                target_entity="SurvivalPeriod",
                required=False,
                description="Indemnity has survival period"
            ),
            RelationshipType(
                name="LIMITED_BY_CAP",
                source_entity="IndemnityCap",
                target_entity="PurchasePrice",
                required=False,
                description="Indemnity cap is typically a percentage of purchase price"
            ),
            # Legal structure relationships
            RelationshipType(
                name="HAS_REPRESENTATIONS",
                source_entity="Document",
                target_entity="RepresentationsWarranties",
                required=False,
                description="Document contains representations and warranties"
            ),
            RelationshipType(
                name="HAS_COVENANTS",
                source_entity="Document",
                target_entity="Covenants",
                required=False,
                description="Document contains covenants"
            ),
            RelationshipType(
                name="HAS_CONDITIONS",
                source_entity="Document",
                target_entity="ConditionsPrecedent",
                required=False,
                description="Document specifies conditions precedent"
            ),
            RelationshipType(
                name="HAS_DISCLOSURE_SCHEDULES",
                source_entity="Document",
                target_entity="DisclosureSchedules",
                required=False,
                description="Document references disclosure schedules"
            ),
            RelationshipType(
                name="REFERENCES_SCHEDULES",
                source_entity="RepresentationsWarranties",
                target_entity="DisclosureSchedules",
                required=False,
                description="Representations and warranties reference disclosure schedules"
            ),
            RelationshipType(
                name="DEPENDS_ON",
                source_entity="ConditionsPrecedent",
                target_entity="Document",
                required=False,
                description="Conditions precedent must be satisfied before closing"
            ),
            RelationshipType(
                name="DEFINES_STRUCTURE",
                source_entity="Document",
                target_entity="DealStructure",
                required=False,
                description="Document defines deal structure"
            ),
            # Party-entity relationships
            RelationshipType(
                name="MAKES_REPRESENTATIONS",
                source_entity="Seller",
                target_entity="RepresentationsWarranties",
                required=False,
                description="Seller makes representations and warranties"
            ),
            RelationshipType(
                name="BOUND_BY_COVENANTS",
                source_entity="Buyer",
                target_entity="Covenants",
                required=False,
                description="Buyer is bound by certain covenants"
            ),
            RelationshipType(
                name="RECEIVES",
                source_entity="Seller",
                target_entity="PurchasePrice",
                required=True,
                description="Seller receives purchase price"
            ),
            RelationshipType(
                name="PAYS",
                source_entity="Buyer",
                target_entity="PurchasePrice",
                required=True,
                description="Buyer pays purchase price"
            )
        ]
        
        # Learn additional relationships from SPAs using LLM
        learned_relationships = self._learn_relationships_from_spas(analyses)
        relationships.extend(learned_relationships)
        
        # Deduplicate relationships (keep first occurrence)
        seen = set()
        unique_relationships = []
        for rel in relationships:
            key = (rel.name, rel.source_entity, rel.target_entity)
            if key not in seen:
                seen.add(key)
                unique_relationships.append(rel)
        
        logger.info(f"Extracted {len(unique_relationships)} relationships ({len(learned_relationships)} learned from SPAs)")
        return unique_relationships
    
    def _fetch_graph_from_neo4j(
        self,
        matter_id: Optional[str] = None,
        document_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch graph structure (nodes and edges) from Neo4j for a matter or document.
        
        Args:
            matter_id: Optional matter ID
            document_id: Optional document ID
            
        Returns:
            Dictionary with 'nodes' and 'edges' lists, or None if error
        """
        if not self.neo4j_client.connect():
            logger.warning("Failed to connect to Neo4j for graph fetching")
            return None
        
        try:
            # Build WHERE clause
            where_clauses = []
            params = {}
            
            if matter_id and document_id:
                where_clause = "(n.matter_id = $matter_id OR n.document_id = $document_id)"
                params["matter_id"] = matter_id
                params["document_id"] = document_id
            elif matter_id:
                where_clause = "n.matter_id = $matter_id"
                params["matter_id"] = matter_id
            elif document_id:
                where_clause = "n.document_id = $document_id"
                params["document_id"] = document_id
            else:
                logger.warning("No matter_id or document_id provided for graph fetching")
                return None
            
            # Query nodes
            nodes_query = f"""
            MATCH (n)
            WHERE {where_clause}
            RETURN labels(n) as node_types, n
            """
            nodes_result = self.neo4j_client.query(nodes_query, params)
            
            nodes = []
            for record in nodes_result:
                node_data = dict(record.get("n", {}))
                node_types = record.get("node_types", [])
                node_data["node_type"] = node_types[0] if node_types else "Unknown"
                nodes.append(node_data)
            
            # Query edges - need to handle both source and target nodes
            edge_where_parts = []
            if matter_id and document_id:
                edge_where_parts.append("(a.matter_id = $matter_id OR a.document_id = $document_id)")
                edge_where_parts.append("(b.matter_id = $matter_id OR b.document_id = $document_id)")
            elif matter_id:
                edge_where_parts.append("a.matter_id = $matter_id")
                edge_where_parts.append("b.matter_id = $matter_id")
            elif document_id:
                edge_where_parts.append("a.document_id = $document_id")
                edge_where_parts.append("b.document_id = $document_id")
            
            edge_where_clause = " OR ".join(edge_where_parts) if edge_where_parts else "1=1"
            
            edges_query = f"""
            MATCH (a)-[r]->(b)
            WHERE {edge_where_clause}
            RETURN 
                type(r) as edge_type,
                labels(a)[0] as source_type,
                COALESCE(a.id, a.matter_id, a.document_id, '') as source_id,
                labels(b)[0] as target_type,
                COALESCE(b.id, b.matter_id, b.document_id, '') as target_id,
                properties(r) as edge_props
            """
            edges_result = self.neo4j_client.query(edges_query, params)
            
            edges = []
            for record in edges_result:
                edge_data = {
                    "edge_type": record.get("edge_type", ""),
                    "source_type": record.get("source_type", ""),
                    "source_id": record.get("source_id", ""),
                    "target_type": record.get("target_type", ""),
                    "target_id": record.get("target_id", ""),
                    "properties": dict(record.get("edge_props", {}))
                }
                edges.append(edge_data)
            
            return {
                "nodes": nodes,
                "edges": edges,
                "matter_id": matter_id,
                "document_id": document_id
            }
            
        except Exception as e:
            logger.error(f"Error fetching graph from Neo4j: {e}", exc_info=True)
            return None
    
    def _learn_relationships_from_graphs(
        self,
        reference_graphs: List[Dict[str, Any]],
        analyses: List[Any]
    ) -> List[RelationshipType]:
        """
        Learn relationships from actual graph outputs (edges) extracted from reference SPAs.
        This is true few-shot learning - learning from real examples, not hardcoded rules.
        
        Args:
            reference_graphs: List of graph dictionaries with 'nodes' and 'edges'
            analyses: List of SPA analyses for context
            
        Returns:
            List of learned RelationshipType objects
        """
        logger.info(f"Learning relationships from {len(reference_graphs)} reference graphs...")
        
        # Extract edge patterns from reference graphs
        edge_patterns = defaultdict(list)
        
        for graph in reference_graphs:
            edges = graph.get("edges", [])
            nodes = graph.get("nodes", [])
            
            # Create node type lookup
            node_type_map = {}
            for node in nodes:
                node_id = node.get("id") or node.get("matter_id") or node.get("document_id") or ""
                node_type = node.get("node_type", "Unknown")
                node_type_map[node_id] = node_type
            
            for edge in edges:
                edge_type = edge.get("edge_type", "")
                source_id = edge.get("source_id", "")
                target_id = edge.get("target_id", "")
                source_type = edge.get("source_type", "") or node_type_map.get(source_id, "Unknown")
                target_type = edge.get("target_type", "") or node_type_map.get(target_id, "Unknown")
                
                # Get evidence text from edge properties
                edge_props = edge.get("properties", {})
                evidence_text = edge_props.get("evidence_text", "") or edge_props.get("evidence_text_first_10_words", "")
                clause_ref = edge_props.get("clause_reference", "") or edge_props.get("clause_id", "")
                
                if edge_type and source_type and target_type:
                    key = (edge_type, source_type, target_type)
                    edge_patterns[key].append({
                        "evidence": evidence_text,
                        "clause_ref": clause_ref,
                        "edge_props": edge_props
                    })
        
        # Convert to RelationshipType objects
        relationships = []
        for (edge_type, source, target), examples in edge_patterns.items():
            # Determine if required based on frequency
            is_required = len(examples) >= 3  # Required if appears in 3+ graphs
            
            rel = RelationshipType(
                name=edge_type,
                source_entity=source,
                target_entity=target,
                required=is_required,
                description=f"Learned from {len(examples)} examples in reference graphs",
                extraction_patterns=[],  # Will be filled by extraction pattern learning
                evidence_examples=[ex["evidence"] for ex in examples if ex["evidence"]]
            )
            relationships.append(rel)
        
        logger.info(f"Learned {len(relationships)} relationship types from graphs")
        return relationships
    
    def _learn_relationship_extraction_patterns(
        self,
        reference_graphs: List[Dict[str, Any]]
    ) -> Dict[tuple, Dict[str, Any]]:
        """
        Learn actual extraction patterns for relationships.
        Example: Learn that "obligatedTo" relationships are extracted when
        we see phrases like "Seller shall transfer" or "Buyer agrees to pay"
        
        Args:
            reference_graphs: List of graph dictionaries with edges and evidence
            
        Returns:
            Dictionary mapping (edge_type, source_type, target_type) -> patterns dict
        """
        logger.info("Learning relationship extraction patterns from evidence text...")
        
        # Collect examples: (relationship_type, source_text_context)
        examples_by_relationship = defaultdict(list)
        
        for graph in reference_graphs:
            for edge in graph.get("edges", []):
                edge_type = edge.get("edge_type", "")
                source_type = edge.get("source_type", "")
                target_type = edge.get("target_type", "")
                evidence = edge.get("properties", {}).get("evidence_text", "") or \
                          edge.get("properties", {}).get("evidence_text_first_10_words", "")
                
                if evidence and edge_type:
                    key = (edge_type, source_type, target_type)
                    examples_by_relationship[key].append({
                        "evidence": evidence[:500],  # Context around the relationship
                        "edge_type": edge_type,
                        "source_type": source_type,
                        "target_type": target_type
                    })
        
        # Use LLM to learn extraction patterns from these examples
        learned_patterns = {}
        
        # Process relationships with enough examples (at least 2)
        for rel_key, examples in examples_by_relationship.items():
            if len(examples) < 2:
                continue  # Need at least 2 examples to learn patterns
            
            try:
                patterns = self._llm_learn_extraction_patterns(examples[:10])  # Use up to 10 examples
                if patterns:
                    learned_patterns[rel_key] = patterns
            except Exception as e:
                logger.warning(f"Error learning patterns for {rel_key}: {e}")
                continue
        
        logger.info(f"Learned extraction patterns for {len(learned_patterns)} relationship types")
        return learned_patterns
    
    def _llm_learn_extraction_patterns(
        self,
        examples: List[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """
        Use LLM to learn extraction patterns from relationship examples.
        
        Args:
            examples: List of example dictionaries with evidence text
            
        Returns:
            Dictionary with 'patterns' (list of regex/string patterns) and 'examples' (evidence texts)
        """
        if not examples:
            return None
        
        edge_type = examples[0].get("edge_type", "")
        source_type = examples[0].get("source_type", "")
        target_type = examples[0].get("target_type", "")
        
        # Build prompt
        evidence_texts = [ex["evidence"] for ex in examples if ex.get("evidence")]
        
        prompt = f"""Analyze the following examples of "{edge_type}" relationships between {source_type} and {target_type}.

EXAMPLES:
"""
        for i, evidence in enumerate(evidence_texts[:5], 1):  # Use first 5 examples
            prompt += f"\nExample {i}:\n{evidence}\n"
        
        prompt += """
TASK:
Identify common linguistic patterns that indicate this relationship. Look for:
1. Verb phrases (e.g., "shall transfer", "agrees to pay", "is obligated to")
2. Prepositional phrases (e.g., "backed by", "governed by", "due at")
3. Structural patterns (e.g., "X will Y", "X is Y", "X has Y")
4. Contextual indicators (e.g., surrounding words, sentence structure)

Return JSON with:
{
  "patterns": ["pattern1", "pattern2", ...],  // Regex or string patterns
  "common_phrases": ["phrase1", "phrase2", ...],  // Common phrases that indicate this relationship
  "confidence": 0.0-1.0  // Confidence in learned patterns
}
"""

        system_prompt = """You are an expert at analyzing legal text to identify linguistic patterns that indicate relationships between entities.
Your task is to extract reusable patterns that can be used to identify similar relationships in new documents."""

        try:
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=1500
            )
            
            # Parse JSON response
            patterns_dict = self._parse_pattern_learning_response(response, "relationship")
            if patterns_dict:
                # Handle both "extraction_patterns" and "patterns" keys
                patterns = patterns_dict.get("extraction_patterns", patterns_dict.get("patterns", []))
                return {
                    "patterns": patterns,
                    "examples": evidence_texts,
                    "common_phrases": patterns_dict.get("common_phrases", []),
                    "confidence": patterns_dict.get("confidence", 0.7)
                }
        except Exception as e:
            logger.warning(f"Error learning extraction patterns via LLM: {e}")
        
        return None
    
    def _learn_missing_relationships(
        self,
        schema_graph: Dict[str, Any],
        generic_graph: Dict[str, Any]
    ) -> List[RelationshipType]:
        """
        Learn relationships that generic extraction found but schema-guided missed.
        This helps improve the schema learning process.
        
        Args:
            schema_graph: Graph extracted with schema guidance
            generic_graph: Graph extracted without schema guidance
            
        Returns:
            List of learned RelationshipType objects for missing relationships
        """
        logger.info("Learning missing relationships from graph comparison...")
        
        # Extract edge sets
        schema_edges = set()
        for edge in schema_graph.get("edges", []):
            edge_type = edge.get("edge_type", "")
            source_type = edge.get("source_type", "")
            target_type = edge.get("target_type", "")
            if edge_type and source_type and target_type:
                schema_edges.add((edge_type, source_type, target_type))
        
        generic_edges = set()
        for edge in generic_graph.get("edges", []):
            edge_type = edge.get("edge_type", "")
            source_type = edge.get("source_type", "")
            target_type = edge.get("target_type", "")
            if edge_type and source_type and target_type:
                generic_edges.add((edge_type, source_type, target_type))
        
        missing_edges = generic_edges - schema_edges
        
        if not missing_edges:
            logger.info("No missing relationships found - schema extraction is complete")
            return []
        
        logger.info(f"Found {len(missing_edges)} missing relationships")
        
        # Learn patterns from missing edges
        learned_rels = []
        for edge_type, source_type, target_type in missing_edges:
            # Find the evidence that led to this edge in generic extraction
            evidence = self._find_edge_evidence(generic_graph, edge_type, source_type, target_type)
            
            if evidence:
                rel = RelationshipType(
                    name=edge_type,
                    source_entity=source_type,
                    target_entity=target_type,
                    required=False,
                    description=f"Learned from missing edge analysis (found in generic but not schema extraction)",
                    extraction_patterns=[],
                    evidence_examples=[evidence]
                )
                learned_rels.append(rel)
        
        logger.info(f"Learned {len(learned_rels)} relationships from missing edge analysis")
        return learned_rels
    
    def _find_edge_evidence(
        self,
        graph: Dict[str, Any],
        edge_type: str,
        source_type: str,
        target_type: str
    ) -> Optional[str]:
        """Find evidence text for a specific edge in a graph"""
        for edge in graph.get("edges", []):
            if (edge.get("edge_type") == edge_type and
                edge.get("source_type") == source_type and
                edge.get("target_type") == target_type):
                props = edge.get("properties", {})
                return props.get("evidence_text", "") or props.get("evidence_text_first_10_words", "")
        return None
    
    def _learn_relationships_from_spas(
        self,
        analyses: List[Any],
        max_relationships: int = 10
    ) -> List[RelationshipType]:
        """
        Use LLM to learn additional relationships from reference SPAs.
        
        Args:
            analyses: List of SPA analyses
            max_relationships: Maximum number of additional relationships to learn
        
        Returns:
            List of learned RelationshipType objects
        """
        if not analyses or len(analyses) == 0:
            return []
        
        logger.info("Learning relationship patterns from reference SPAs using LLM...")
        
        # Sample a few SPAs for relationship learning (use up to 5 for efficiency)
        sample_analyses = analyses[:min(5, len(analyses))]
        
        # Build prompt with examples from SPAs
        examples_text = ""
        for i, analysis in enumerate(sample_analyses[:3]):  # Use first 3 for examples
            sections_text = "\n".join([
                f"Section {s.section_number}: {s.title[:100]}"
                for s in analysis.sections[:10]  # First 10 sections
            ])
            examples_text += f"\n\nSPA Example {i+1}:\n{sections_text}\n"
        
        prompt = f"""Analyze the following SPA document sections and identify common relationships between entities.

Entity types available:
- PurchasePrice, Currency, ClosingDate
- Buyer, Seller
- EscrowAmount, WorkingCapital, Earnout
- IndemnityCap, BasketType, SurvivalPeriod
- RepresentationsWarranties, Covenants, ConditionsPrecedent
- DisclosureSchedules, DealStructure

SPA Examples:
{examples_text}

Identify additional relationships that commonly appear in SPAs beyond the basic ones. Focus on:
1. Financial relationships (e.g., WorkingCapital adjusts PurchasePrice)
2. Party relationships (e.g., Seller makes RepresentationsWarranties)
3. Legal structure relationships (e.g., RepresentationsWarranties reference DisclosureSchedules)
4. Conditional relationships (e.g., ConditionsPrecedent must be satisfied before ClosingDate)

For each relationship, provide:
- Relationship name (e.g., ADJUSTS, MAKES, REFERENCES, REQUIRES)
- Source entity
- Target entity
- Whether it's required (true/false)
- Brief description

Return as JSON array with format:
[
  {{
    "name": "RELATIONSHIP_NAME",
    "source_entity": "SourceEntity",
    "target_entity": "TargetEntity",
    "required": false,
    "description": "Brief description"
  }}
]

Limit to {max_relationships} most important relationships."""

        system_prompt = """You are an expert at analyzing legal documents to identify relationships between entities.
Your task is to identify meaningful relationships that help understand how entities in a Stock Purchase Agreement are connected.
Focus on relationships that are commonly present and useful for extraction and validation."""

        try:
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=1500
            )
            
            # Parse JSON response
            learned_rels = self._parse_relationship_learning_response(response)
            
            # Convert to RelationshipType objects
            relationship_types = []
            for rel_dict in learned_rels:
                try:
                    rel = RelationshipType(
                        name=rel_dict.get("name", ""),
                        source_entity=rel_dict.get("source_entity", ""),
                        target_entity=rel_dict.get("target_entity", ""),
                        required=rel_dict.get("required", False),
                        description=rel_dict.get("description", "")
                    )
                    # Validate that entities exist in our schema
                    if rel.name and rel.source_entity and rel.target_entity:
                        relationship_types.append(rel)
                except Exception as e:
                    logger.warning(f"Error parsing learned relationship: {e}")
                    continue
            
            logger.info(f"Learned {len(relationship_types)} additional relationships from SPAs")
            return relationship_types
            
        except Exception as e:
            logger.error(f"LLM failed to learn relationships: {e}", exc_info=True)
            return []
    
    def _parse_relationship_learning_response(self, response: str) -> List[Dict[str, Any]]:
        """Parse LLM response to extract relationship definitions"""
        try:
            # Try to extract JSON from response
            # Look for JSON array pattern
            json_match = re.search(r'\[.*\]', response, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
                return json.loads(json_str)
            
            # Fallback: try parsing entire response
            return json.loads(response)
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse relationship learning response as JSON: {e}")
            logger.debug(f"Response was: {response[:500]}")
            return []
    
    def _generate_guidance(
        self,
        analyses: List[Any],
        mappings: List[Any]
    ) -> Dict[str, Any]:
        """Generate SPA generation guidance"""
        guidance = {
            "section_order": [
                "1. Definitions",
                "2. Purchase and Sale",
                "3. Closing",
                "4. Representations and Warranties",
                "5. Covenants",
                "6. Conditions Precedent",
                "7. Tax Matters",
                "8. Indemnification",
                "9. General Provisions",
                "10. Governing Law"
            ],
            "required_sections": [
                "Definitions",
                "Purchase and Sale",
                "Closing",
                "Representations and Warranties",
                "Indemnification"
            ],
            "standard_language_sections": [
                "General Provisions",
                "Governing Law",
                "Severability",
                "Entire Agreement"
            ],
            "deal_specific_sections": [
                "Purchase Price",
                "Indemnification",
                "Conditions Precedent",
                "Representations and Warranties"
            ]
        }
        
        return guidance
    
    def _get_timestamp(self) -> str:
        """Get current timestamp"""
        from datetime import datetime
        return datetime.now().isoformat()
    
    # ========== Schema Validation ==========
    
    def validate_schema(
        self,
        schema: ExtractionSchema,
        holdout_spa_ids: List[str]
    ) -> Dict[str, Any]:
        """
        Validate schema against hold-out SPAs.
        
        Args:
            schema: ExtractionSchema to validate
            holdout_spa_ids: List of hold-out SPA document IDs
        
        Returns:
            Validation result dictionary
        """
        logger.info(f"Validating schema against {len(holdout_spa_ids)} hold-out SPAs")
        
        results = []
        for spa_id in holdout_spa_ids:
            try:
                result = self._validate_against_spa(schema, spa_id)
                results.append(result)
            except Exception as e:
                logger.warning(f"Error validating against SPA {spa_id}: {e}")
        
        # Aggregate results
        total_entities = sum(r["entities_found"] for r in results)
        total_expected = sum(r["entities_expected"] for r in results)
        entity_coverage = total_entities / total_expected if total_expected > 0 else 0.0
        
        total_relationships = sum(r["relationships_found"] for r in results)
        total_expected_rel = sum(r["relationships_expected"] for r in results)
        relationship_coverage = total_relationships / total_expected_rel if total_expected_rel > 0 else 0.0
        
        # Calculate overall coverage as weighted average
        # Weight entities more heavily (70%) than relationships (30%)
        # If one is missing, use the other
        if total_expected > 0 and total_expected_rel > 0:
            overall_coverage = (entity_coverage * 0.7) + (relationship_coverage * 0.3)
        elif total_expected > 0:
            overall_coverage = entity_coverage
        elif total_expected_rel > 0:
            overall_coverage = relationship_coverage
        else:
            overall_coverage = 0.0
        
        validation_result = {
            "schema_version": schema.schema_version,
            "document_type": schema.document_type,
            "holdout_count": len(holdout_spa_ids),
            "coverage": overall_coverage,  # Overall coverage
            "entity_coverage": entity_coverage,
            "relationship_coverage": relationship_coverage,
            "target_coverage": 0.90,
            "meets_target": overall_coverage >= 0.90,
            "detailed_results": results,
            "summary": {
                "total_entities_found": total_entities,
                "total_entities_expected": total_expected,
                "total_relationships_found": total_relationships,
                "total_relationships_expected": total_expected_rel
            }
        }
        
        logger.info(f"Validation complete: {entity_coverage:.1%} entity coverage, {relationship_coverage:.1%} relationship coverage")
        return validation_result
    
    def _validate_against_spa(
        self,
        schema: ExtractionSchema,
        spa_id: str
    ) -> Dict[str, Any]:
        """Validate schema against a single SPA"""
        # Analyze SPA
        analysis = self.spa_analysis_service.analyze_spa(spa_id)
        
        # Check entity coverage
        entities_found = 0
        entities_expected = len([e for e in schema.entity_types if e.required])
        
        for entity_type in schema.entity_types:
            if self._entity_present_in_spa(entity_type, analysis):
                entities_found += 1
        
        # Check relationship coverage
        relationships_found = 0
        relationships_expected = len([r for r in schema.relationships if r.required])
        
        for relationship in schema.relationships:
            if self._relationship_present_in_spa(relationship, analysis):
                relationships_found += 1
        
        return {
            "spa_id": spa_id,
            "entities_found": entities_found,
            "entities_expected": entities_expected,
            "relationships_found": relationships_found,
            "relationships_expected": relationships_expected,
            "entity_coverage": entities_found / entities_expected if entities_expected > 0 else 0.0,
            "relationship_coverage": relationships_found / relationships_expected if relationships_expected > 0 else 0.0
        }
    
    def _entity_present_in_spa(
        self,
        entity_type: EntityType,
        analysis: Any
    ) -> bool:
        """Check if entity type is present in SPA"""
        entity_name_lower = entity_type.name.lower()
        
        # Check sections for entity mentions
        for section in analysis.sections:
            content_lower = section.content.lower()
            title_lower = section.title.lower()
            
            # Check if entity name appears
            if entity_name_lower in content_lower or entity_name_lower in title_lower:
                return True
            
            # Check extraction patterns
            for pattern in entity_type.extraction_patterns:
                import re
                if re.search(pattern, section.content, re.IGNORECASE):
                    return True
        
        return False
    
    def _relationship_present_in_spa(
        self,
        relationship: RelationshipType,
        analysis: Any
    ) -> bool:
        """
        Check if relationship is present in SPA using multiple detection methods.
        
        Uses:
        1. Proximity detection (entities mentioned near each other)
        2. Pattern-based detection (relationship-specific phrases)
        3. Section-based detection (entities in related sections)
        """
        source_entity = relationship.source_entity.lower()
        target_entity = relationship.target_entity.lower()
        rel_name = relationship.name.lower()
        
        # Relationship-specific patterns
        relationship_patterns = {
            "has_currency": [
                r"purchase\s+price.*?(?:in|of|denominated\s+in).*?(?:usd|dollars|currency)",
                r"\$.*?(?:usd|united\s+states\s+dollars)"
            ],
            "adjusts_price": [
                r"working\s+capital.*?(?:adjust|modify|change).*?purchase\s+price",
                r"purchase\s+price.*?(?:adjusted|modified).*?working\s+capital"
            ],
            "contingent_on": [
                r"earnout.*?(?:contingent|based\s+on|dependent\s+on).*?purchase\s+price",
                r"contingent\s+consideration.*?purchase\s+price"
            ],
            "references_schedules": [
                r"representations.*?warranties.*?(?:schedule|disclosure)",
                r"schedule.*?(?:disclosure|exception).*?representations"
            ],
            "party_to_party": [
                r"(?:buyer|purchaser).*?(?:and|with).*?(?:seller|company)",
                r"(?:seller|company).*?(?:and|with).*?(?:buyer|purchaser)"
            ],
            "makes_representations": [
                r"seller.*?(?:makes|provides|gives).*?(?:representations|warranties)",
                r"representations.*?warranties.*?(?:by|of).*?seller"
            ],
            "bound_by_covenants": [
                r"buyer.*?(?:bound\s+by|subject\s+to|agrees\s+to).*?covenants",
                r"covenants.*?(?:by|of|applicable\s+to).*?buyer"
            ],
            "receives": [
                r"seller.*?(?:receives|shall\s+receive|entitled\s+to).*?(?:purchase\s+price|consideration)",
                r"purchase\s+price.*?(?:paid|payable).*?(?:to|seller)"
            ],
            "pays": [
                r"buyer.*?(?:pays|shall\s+pay|obligated\s+to\s+pay).*?(?:purchase\s+price|consideration)",
                r"purchase\s+price.*?(?:paid|payable).*?(?:by|buyer)"
            ],
            "limited_by_cap": [
                r"indemnity.*?cap.*?(?:of|equal\s+to).*?(?:purchase\s+price|consideration)",
                r"cap.*?(?:percentage|%).*?purchase\s+price"
            ],
            "depends_on": [
                r"conditions\s+precedent.*?(?:must|shall).*?(?:satisfied|met).*?(?:before|prior\s+to).*?closing",
                r"closing.*?(?:subject\s+to|conditioned\s+on).*?conditions\s+precedent"
            ],
            "has_buyer": [
                r"(?:buyer|purchaser).*?(?:defined|identified|named)",
                r"this\s+agreement.*?(?:buyer|purchaser)"
            ],
            "has_seller": [
                r"(?:seller|company).*?(?:defined|identified|named)",
                r"this\s+agreement.*?(?:seller|company)"
            ],
            "has_escrow": [
                r"escrow.*?(?:amount|consideration|funds)",
                r"escrow\s+agent.*?(?:hold|deposit)"
            ],
            "has_working_capital": [
                r"working\s+capital.*?(?:adjustment|target|estimated)",
                r"net\s+working\s+capital"
            ],
            "has_earnout": [
                r"earnout.*?(?:consideration|payment|provision)",
                r"contingent\s+consideration"
            ],
            "has_representations": [
                r"representations.*?warranties",
                r"reps\s+and\s+warranties"
            ],
            "has_covenants": [
                r"covenants.*?(?:of|by|applicable)",
                r"interim\s+covenants"
            ],
            "has_conditions": [
                r"conditions\s+precedent",
                r"closing\s+conditions"
            ],
            "has_disclosure_schedules": [
                r"disclosure\s+schedule",
                r"schedule\s+\d+.*?(?:disclosure|exception)"
            ],
            "has_indemnity": [
                r"indemnity.*?(?:limitations|provisions)",
                r"indemnification"
            ],
            "has_cap": [
                r"indemnity.*?cap",
                r"cap.*?(?:on|of).*?indemnity"
            ],
            "has_basket": [
                r"basket.*?(?:deductible|threshold)",
                r"indemnification\s+basket"
            ],
            "has_survival": [
                r"survival.*?(?:period|provision)",
                r"representations.*?survive"
            ]
        }
        
        # Method 1: Pattern-based detection
        patterns = relationship_patterns.get(rel_name, [])
        for section in analysis.sections:
            content_lower = section.content.lower()
            for pattern in patterns:
                if re.search(pattern, content_lower, re.IGNORECASE):
                    return True
        
        # Method 2: Proximity-based detection (entities within 200 chars)
        for section in analysis.sections:
            content = section.content
            content_lower = content.lower()
            
            # Find positions of source and target entities
            source_positions = []
            target_positions = []
            
            # Check for entity name mentions
            if source_entity in content_lower:
                for match in re.finditer(re.escape(source_entity), content_lower):
                    source_positions.append(match.start())
            
            if target_entity in content_lower:
                for match in re.finditer(re.escape(target_entity), content_lower):
                    target_positions.append(match.start())
            
            # Check proximity (within 200 characters)
            for src_pos in source_positions:
                for tgt_pos in target_positions:
                    if abs(src_pos - tgt_pos) < 200:
                        return True
        
        # Method 3: Section-based detection (entities in related sections)
        # For relationships like "HAS_CAP", check if both entities appear in indemnity-related sections
        if "indemnity" in rel_name or "cap" in rel_name or "basket" in rel_name or "survival" in rel_name:
            indemnity_sections = [
                s for s in analysis.sections
                if "indemnity" in s.title.lower() or "indemnification" in s.title.lower()
            ]
            for section in indemnity_sections:
                content_lower = section.content.lower()
                if source_entity in content_lower and target_entity in content_lower:
                    return True
        
        # Method 4: Simple co-occurrence (fallback)
        source_present = False
        target_present = False
        
        for section in analysis.sections:
            content_lower = section.content.lower()
            
            if source_entity in content_lower:
                source_present = True
            if target_entity in content_lower:
                target_present = True
        
        return source_present and target_present
    
    # ========== Schema Storage ==========
    
    def save_schema(
        self,
        schema: ExtractionSchema,
        filename: Optional[str] = None
    ) -> str:
        """
        Save schema to filesystem.
        
        Args:
            schema: ExtractionSchema to save
            filename: Optional filename (default: auto-generated)
        
        Returns:
            Path to saved schema file
        """
        if filename is None:
            filename = f"{schema.document_type.lower()}_extraction_schema_v{schema.schema_version}.json"
        
        file_path = self.storage_path / filename
        
        # Convert schema to dict
        schema_dict = {
            "schema_version": schema.schema_version,
            "document_type": schema.document_type,
            "entity_types": [
                {
                    "name": et.name,
                    "required": et.required,
                    "extraction_patterns": et.extraction_patterns,
                    "validation_rules": et.validation_rules,
                    "spa_section": et.spa_section,
                    "loi_sources": et.loi_sources,
                    "description": et.description
                }
                for et in schema.entity_types
            ],
            "relationships": [
                {
                    "name": rel.name,
                    "source_entity": rel.source_entity,
                    "target_entity": rel.target_entity,
                    "required": rel.required,
                    "description": rel.description,
                    "extraction_patterns": rel.extraction_patterns if hasattr(rel, 'extraction_patterns') else [],
                    "evidence_examples": rel.evidence_examples if hasattr(rel, 'evidence_examples') else []
                }
                for rel in schema.relationships
            ],
            "generation_guidance": schema.generation_guidance,
            "metadata": schema.metadata
        }
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(schema_dict, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Schema saved to {file_path}")
        return str(file_path)
    
    def load_schema(self, filename: str) -> Optional[ExtractionSchema]:
        """
        Load schema from filesystem.
        
        Args:
            filename: Schema filename
        
        Returns:
            ExtractionSchema or None if not found
        """
        file_path = self.storage_path / filename
        
        if not file_path.exists():
            logger.warning(f"Schema file not found: {file_path}")
            return None
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                schema_dict = json.load(f)
            
            # Reconstruct schema
            entity_types = [
                EntityType(
                    name=et["name"],
                    required=et["required"],
                    extraction_patterns=et["extraction_patterns"],
                    validation_rules=et["validation_rules"],
                    spa_section=et.get("spa_section"),
                    loi_sources=et.get("loi_sources"),
                    description=et.get("description")
                )
                for et in schema_dict["entity_types"]
            ]
            
            relationships = [
                RelationshipType(
                    name=rel["name"],
                    source_entity=rel["source_entity"],
                    target_entity=rel["target_entity"],
                    required=rel["required"],
                    description=rel.get("description"),
                    extraction_patterns=rel.get("extraction_patterns", []),
                    evidence_examples=rel.get("evidence_examples", [])
                )
                for rel in schema_dict["relationships"]
            ]
            
            schema = ExtractionSchema(
                schema_version=schema_dict["schema_version"],
                document_type=schema_dict["document_type"],
                entity_types=entity_types,
                relationships=relationships,
                generation_guidance=schema_dict["generation_guidance"],
                metadata=schema_dict["metadata"]
            )
            
            logger.info(f"Schema loaded from {file_path}")
            return schema
            
        except Exception as e:
            logger.error(f"Error loading schema: {e}")
            return None
    
    def list_schemas(self, document_type: Optional[str] = None) -> List[str]:
        """
        List available schemas.
        
        Args:
            document_type: Optional filter by document type
        
        Returns:
            List of schema filenames
        """
        schemas = []
        for file_path in self.storage_path.glob("*.json"):
            if document_type:
                if document_type.lower() in file_path.stem.lower():
                    schemas.append(file_path.name)
            else:
                schemas.append(file_path.name)
        
        return sorted(schemas)
    
    def get_latest_schema(self, document_type: str = "LOI") -> Optional[ExtractionSchema]:
        """
        Get latest schema for a document type.
        
        Args:
            document_type: Document type
        
        Returns:
            Latest ExtractionSchema or None
        """
        schemas = self.list_schemas(document_type=document_type)
        if not schemas:
            return None
        
        # Sort by version (latest first)
        schemas.sort(reverse=True)
        return self.load_schema(schemas[0])

