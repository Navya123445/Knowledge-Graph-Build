"""
Schema-Guided Extractor

Uses learned extraction schema from reference SPAs to guide extraction.
Target: 40-60% improvement vs. generic extraction.

ENHANCED: Now uses LLM with few-shot examples from reference SPAs.
"""

import logging
import re
import json
from typing import Dict, Any, List, Optional, TYPE_CHECKING

# Lazy imports to avoid circular dependencies
if TYPE_CHECKING:
    from contexual_intelligence.services.learning.schema_service import SchemaService, ExtractionSchema, EntityType

from contexual_intelligence.services.extraction.decision_atom_extractor import DecisionAtomExtractor
from contexual_intelligence.services.generation.llm_service import LLMService
from contexual_intelligence.services.learning.reference_document_service import ReferenceDocumentService

logger = logging.getLogger(__name__)


class SchemaGuidedExtractor:
    """
    Schema-guided extractor that uses learned extraction schemas.
    
    Features:
    - Loads learned extraction schema for document type
    - Uses specific patterns learned from reference SPAs
    - Knows exactly what information to look for and where
    - Extracts structured entities with confidence scores
    - Target: 40-60% more complete extraction vs. generic extraction
    """
    
    def __init__(
        self,
        schema_service: Optional['SchemaService'] = None,
        decision_atom_extractor: Optional[DecisionAtomExtractor] = None,
        llm_service: Optional[LLMService] = None,
        reference_document_service: Optional[ReferenceDocumentService] = None
    ):
        """
        Initialize schema-guided extractor.
        
        Args:
            schema_service: Optional SchemaService instance
            decision_atom_extractor: Optional DecisionAtomExtractor instance
            llm_service: Optional LLMService instance for LLM-based extraction
            reference_document_service: Optional ReferenceDocumentService for few-shot examples
        """
        # Lazy import to avoid circular dependencies
        if schema_service is None:
            from contexual_intelligence.services.learning.schema_service import SchemaService
            schema_service = SchemaService()
        self.schema_service = schema_service
        self.decision_atom_extractor = decision_atom_extractor or DecisionAtomExtractor()
        self.llm_service = llm_service or LLMService()
        self.reference_document_service = reference_document_service or ReferenceDocumentService()
        self.current_schema: Optional['ExtractionSchema'] = None
        logger.info("Schema-Guided Extractor initialized (with LLM support)")
    
    def load_schema(
        self,
        document_type: str = "LOI"
    ) -> bool:
        """
        Load extraction schema for document type.
        
        The schema is an LOI extraction schema that maps LOI content → SPA entities.
        It was generated from reference SPAs via backward mapping.
        
        Args:
            document_type: Document type to extract from (default: "LOI")
        
        Returns:
            True if schema loaded successfully
        """
        try:
            # Schema is for extracting from LOI documents (maps LOI → SPA)
            # If document is LOI, use LOI schema; otherwise try to find matching schema
            schema_document_type = "LOI" if document_type.upper() in ["LOI", "LETTER OF INTENT"] else document_type
            
            self.current_schema = self.schema_service.get_latest_schema(schema_document_type)
            if self.current_schema:
                logger.info(f"Loaded extraction schema: {self.current_schema.schema_version} for {document_type} (schema type: {schema_document_type})")
                return True
            else:
                logger.warning(f"No extraction schema found for {document_type}")
                return False
        except Exception as e:
            logger.error(f"Error loading schema: {e}", exc_info=True)
            return False
    
    def extract_with_schema(
        self,
        document_content: str,
        document_type: str = "LOI"
    ) -> Dict[str, Any]:
        """
        Extract entities using schema-guided extraction.
        ENHANCED: Now includes section detection and cross-entity validation.
        
        The schema is an LOI extraction schema that maps LOI content → SPA entities.
        It uses patterns learned from reference SPAs via backward mapping.
        
        Args:
            document_content: Document content to extract from (typically LOI content)
            document_type: Document type (default: "LOI")
        
        Returns:
            Dictionary with extracted entities and metadata
        """
        logger.info(f"Extracting with schema guidance for {document_type}")
        
        # Load schema if not already loaded
        if not self.current_schema or self.current_schema.document_type != document_type:
            if not self.load_schema(document_type):
                logger.warning("Schema not available, falling back to generic extraction")
                return self._fallback_extraction(document_content)
        
        # NEW: Detect document sections
        sections = self._detect_document_sections(document_content)
        logger.debug(f"Detected {len(sections)} document sections")
        
        extracted_entities = {}
        confidence_scores = {}
        evidence_spans = {}
        
        # Extract each entity type from schema
        for entity_type in self.current_schema.entity_types:
            if entity_type.required or self._should_extract_optional(entity_type, document_content):
                result = self._extract_entity_type(
                    entity_type, 
                    document_content,
                    sections=sections  # Pass sections for context
                )
                if result:
                    extracted_entities[entity_type.name] = result["value"]
                    confidence_scores[entity_type.name] = result["confidence"]
                    evidence_spans[entity_type.name] = result.get("evidence", [])
        
        # NEW: Cross-entity validation and enhancement
        extracted_entities, confidence_scores = self._apply_cross_entity_validation(
            extracted_entities,
            confidence_scores,
            document_content,
            sections
        )
        
        # Validate extracted entities
        validation_results = self._validate_extracted_entities(extracted_entities)
        
        return {
            "entities": extracted_entities,
            "confidence_scores": confidence_scores,
            "evidence_spans": evidence_spans,
            "validation_results": validation_results,
            "schema_version": self.current_schema.schema_version,
            "extraction_method": "schema_guided",
            "sections_detected": len(sections)
        }
    
    def _extract_entity_type(
        self,
        entity_type: 'EntityType',
        content: str,
        sections: Optional[List[Dict[str, Any]]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Extract a single entity type using hybrid approach:
        1. Try regex patterns first (fast)
        2. If regex fails or confidence is low, use LLM with few-shot examples
        """
        # Step 1: Try regex patterns first
        regex_result = self._extract_with_regex(entity_type, content, sections)
        
        # If regex found a high-confidence match, use it
        if regex_result and regex_result.get("confidence", 0.0) >= 0.8:
            logger.debug(f"Regex extraction successful for {entity_type.name} (confidence: {regex_result['confidence']:.2f})")
            return regex_result
        
        # Step 2: Use LLM with few-shot examples if regex failed or low confidence
        logger.debug(f"Using LLM extraction for {entity_type.name} (regex confidence: {regex_result.get('confidence', 0.0) if regex_result else 0.0:.2f})")
        llm_result = self._extract_with_llm(entity_type, content, sections)
        
        # Prefer LLM result if available, otherwise fall back to regex
        if llm_result:
            return llm_result
        elif regex_result:
            return regex_result
        
        return None
    
    def _extract_with_regex(
        self,
        entity_type: 'EntityType',
        content: str,
        sections: Optional[List[Dict[str, Any]]] = None
    ) -> Optional[Dict[str, Any]]:
        """Extract using regex patterns (fast but limited)"""
        best_match = None
        best_confidence = 0.0
        best_evidence = []
        
        # Try each extraction pattern
        for pattern in entity_type.extraction_patterns:
            try:
                matches = re.finditer(pattern, content, re.IGNORECASE | re.MULTILINE)
                for match in matches:
                    value = match.group(0) if match.groups() == () else match.group(1)
                    confidence = self._calculate_pattern_confidence(pattern, match, content)
                    
                    if confidence > best_confidence:
                        best_confidence = confidence
                        best_match = value
                        best_evidence.append({
                            "text": match.group(0),
                            "start": match.start(),
                            "end": match.end(),
                            "pattern": pattern
                        })
            except Exception as e:
                logger.warning(f"Error applying pattern {pattern}: {e}")
        
        if best_match:
            # Boost confidence if found in expected section
            if sections and entity_type.spa_section:
                confidence_boost = self._calculate_section_boost(
                    best_evidence[0] if best_evidence else None,
                    entity_type.spa_section,
                    sections
                )
                best_confidence = min(best_confidence + confidence_boost, 0.95)
            
            return {
                "value": self._normalize_value(best_match, entity_type),
                "confidence": best_confidence,
                "evidence": best_evidence,
                "method": "regex"
            }
        
        return None
    
    def _extract_with_llm(
        self,
        entity_type: 'EntityType',
        content: str,
        sections: Optional[List[Dict[str, Any]]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Extract using LLM with schema-guided prompts and few-shot examples.
        This is more accurate than regex and handles variations better.
        """
        try:
            # Get few-shot examples from reference SPAs
            few_shot_examples = self._get_few_shot_examples(entity_type)
            
            # Build LLM prompt (with section context)
            prompt = self._build_llm_extraction_prompt(entity_type, content, few_shot_examples, sections)
            
            system_prompt = """You are an expert legal document extraction system. Extract specific entities from legal documents with high accuracy.

CRITICAL RULES:
1. Return ONLY valid JSON, no explanatory text
2. Extract the EXACT value as it appears in the document
3. If the entity is not found, return null
4. Include confidence score (0.0-1.0) based on how certain you are
5. Include the exact text span where you found the entity
6. Normalize values according to the entity type (e.g., numbers, dates, currencies)
7. Handle variations in formatting (e.g., "EUR 100,000" vs "100,000 EUR")
8. If multiple values are found, return the most relevant one based on context"""
            
            response = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=1000
            )
            
            # Parse LLM response
            result = self._parse_llm_response(response, entity_type)
            
            if result:
                # Boost confidence if found in expected section
                if sections and entity_type.spa_section:
                    confidence_boost = self._calculate_section_boost(
                        result.get("evidence", [{}])[0] if result.get("evidence") else None,
                        entity_type.spa_section,
                        sections
                    )
                    result["confidence"] = min(result["confidence"] + confidence_boost, 0.95)
                
                logger.debug(f"LLM extraction successful for {entity_type.name}: {result.get('value')}")
                return result
            else:
                logger.debug(f"LLM extraction returned no result for {entity_type.name}")
                return None
                
        except Exception as e:
            logger.warning(f"Error in LLM extraction for {entity_type.name}: {e}")
            return None
    
    def _get_few_shot_examples(
        self,
        entity_type: 'EntityType'
    ) -> List[Dict[str, Any]]:
        """
        Get few-shot examples from reference SPAs for this entity type.
        Returns examples showing how this entity appears in real documents.
        """
        examples = []
        
        try:
            # Get reference documents for this document type
            reference_docs = self.reference_document_service.list_documents(
                document_type=self.current_schema.document_type if self.current_schema else "SPA"
            )
            
            # Limit to 3 examples to keep prompt manageable
            for doc_id in reference_docs[:3]:
                try:
                    doc_content = self.reference_document_service.get_document_content(doc_id)
                    if not doc_content:
                        continue
                    
                    # Try to extract this entity from the reference document
                    # This gives us a real example of how it appears
                    for pattern in entity_type.extraction_patterns:
                        match = re.search(pattern, doc_content, re.IGNORECASE)
                        if match:
                            value = match.group(0) if match.groups() == () else match.group(1)
                            # Get context around the match (100 chars before/after)
                            start = max(0, match.start() - 100)
                            end = min(len(doc_content), match.end() + 100)
                            context = doc_content[start:end]
                            
                            examples.append({
                                "entity_name": entity_type.name,
                                "value": value,
                                "context": context,
                                "normalized_value": self._normalize_value(value, entity_type)
                            })
                            break  # Found one example from this doc, move to next
                    
                    if len(examples) >= 3:
                        break  # Got enough examples
                        
                except Exception as e:
                    logger.debug(f"Error getting example from reference doc {doc_id}: {e}")
                    continue
                    
        except Exception as e:
            logger.debug(f"Error getting few-shot examples: {e}")
        
        return examples
    
    def _build_llm_extraction_prompt(
        self,
        entity_type: 'EntityType',
        content: str,
        few_shot_examples: List[Dict[str, Any]],
        sections: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """Build LLM prompt with schema guidance and few-shot examples"""
        
        # Limit content length for prompt
        content_preview = content[:3000] if len(content) > 3000 else content
        
        prompt_parts = [
            f"Extract the '{entity_type.name}' entity from the following legal document.",
            "",
            "ENTITY DEFINITION:",
            f"- Name: {entity_type.name}",
            f"- Required: {'Yes' if entity_type.required else 'No'}",
            f"- Description: {entity_type.description or 'No description'}",
            f"- Expected SPA Section: {entity_type.spa_section or 'Various'}",
            "",
            "VALIDATION RULES:",
        ]
        
        for rule in entity_type.validation_rules:
            rule_desc = f"- Type: {rule.get('type')}"
            if rule.get('type') == 'numeric':
                if 'min' in rule:
                    rule_desc += f", Min: {rule['min']}"
                if 'max' in rule:
                    rule_desc += f", Max: {rule['max']}"
            elif rule.get('type') == 'enum':
                rule_desc += f", Allowed values: {', '.join(rule.get('values', []))}"
            prompt_parts.append(rule_desc)
        
        # Add few-shot examples if available
        if few_shot_examples:
            prompt_parts.extend([
                "",
                "FEW-SHOT EXAMPLES (how this entity appears in similar documents):",
            ])
            for i, example in enumerate(few_shot_examples, 1):
                prompt_parts.extend([
                    f"Example {i}:",
                    f"  Context: ...{example['context']}...",
                    f"  Extracted Value: {example['value']}",
                    f"  Normalized Value: {example['normalized_value']}",
                    ""
                ])
        
        # Add section information if available
        if sections and entity_type.spa_section:
            expected_sections = [s for s in sections if s.get("number") == entity_type.spa_section or 
                               entity_type.spa_section in s.get("number", "")]
            if expected_sections:
                prompt_parts.extend([
                    "",
                    "EXPECTED SECTION:",
                    f"This entity typically appears in section {entity_type.spa_section}",
                    f"Found section: {expected_sections[0].get('title', 'N/A')}",
                    ""
                ])
        
        prompt_parts.extend([
            "",
            "DOCUMENT CONTENT:",
            content_preview,
            "",
            "EXTRACTION INSTRUCTIONS:",
            "1. Find the value for '{entity_type.name}' in the document",
            "2. Look in section {entity_type.spa_section} if available" if entity_type.spa_section else "2. Search the entire document",
            "3. Extract the EXACT value as it appears",
            "4. Normalize it according to the validation rules",
            "5. Provide confidence score (0.0-1.0) - higher if found in expected section",
            "6. Provide the text span where you found it",
            "",
            "Return JSON in this format:",
            json.dumps({
                "value": "<extracted_value>",
                "confidence": 0.95,
                "evidence_span": "<exact_text_from_document>",
                "start_pos": 1234,
                "end_pos": 1250
            }, indent=2)
        ])
        
        return "\n".join(prompt_parts)
    
    def _parse_llm_response(
        self,
        response: str,
        entity_type: 'EntityType'
    ) -> Optional[Dict[str, Any]]:
        """Parse LLM response and extract entity value"""
        try:
            # Try to extract JSON from response
            # LLM might wrap JSON in markdown code blocks
            json_match = re.search(r'\{[^}]+\}', response, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
            else:
                json_str = response.strip()
            
            # Remove markdown code blocks if present
            json_str = re.sub(r'```json\s*', '', json_str)
            json_str = re.sub(r'```\s*', '', json_str)
            
            result = json.loads(json_str)
            
            # Validate and normalize
            value = result.get("value")
            if value is None or value == "null":
                return None
            
            # Normalize value
            normalized_value = self._normalize_value(str(value), entity_type)
            
            # Get evidence span
            evidence_span = result.get("evidence_span", str(value))
            start_pos = result.get("start_pos", 0)
            end_pos = result.get("end_pos", len(evidence_span))
            
            return {
                "value": normalized_value,
                "confidence": float(result.get("confidence", 0.8)),
                "evidence": [{
                    "text": evidence_span,
                    "start": start_pos,
                    "end": end_pos,
                    "pattern": "llm_extraction"
                }],
                "method": "llm"
            }
            
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse LLM response as JSON: {e}")
            logger.debug(f"Response was: {response[:200]}")
            return None
        except Exception as e:
            logger.warning(f"Error parsing LLM response: {e}")
            return None
    
    def _calculate_pattern_confidence(
        self,
        pattern: str,
        match: re.Match,
        content: str
    ) -> float:
        """
        Calculate confidence score for a pattern match.
        Enhanced with context-aware scoring.
        """
        # Base confidence from pattern complexity
        base_confidence = 0.7
        
        # Boost confidence if pattern is more specific (longer, more groups)
        if len(pattern) > 20:
            base_confidence += 0.1
        if '(' in pattern:  # Has capture groups
            base_confidence += 0.05
        
        # Boost confidence if match is near expected keywords
        match_text = match.group(0).lower()
        context_start = max(0, match.start() - 50)
        context_end = min(len(content), match.end() + 50)
        context = content[context_start:context_end].lower()
        
        # Check for relevant keywords near the match
        relevant_keywords = [
            "purchase", "price", "consideration", "amount", "value",
            "buyer", "seller", "party", "entity",
            "indemnity", "cap", "basket", "survival",
            "closing", "date", "effective"
        ]
        
        keyword_matches = sum(1 for kw in relevant_keywords if kw in context)
        if keyword_matches >= 2:
            base_confidence += 0.1
        
        return min(base_confidence, 0.95)
    
    def _normalize_value(
        self,
        value: str,
        entity_type: 'EntityType'
    ) -> Any:
        """Normalize extracted value based on entity type"""
        # Apply validation rules
        for rule in entity_type.validation_rules:
            if rule.get("type") == "numeric":
                try:
                    # Remove currency symbols, commas
                    cleaned = re.sub(r'[^\d.]', '', value)
                    return float(cleaned)
                except:
                    pass
            elif rule.get("type") == "date":
                # Date normalization would go here
                return value
            elif rule.get("type") == "enum":
                # Check if value matches enum values
                enum_values = rule.get("values", [])
                for enum_val in enum_values:
                    if enum_val.lower() in value.lower():
                        return enum_val
                return value
        
        return value
    
    def _should_extract_optional(
        self,
        entity_type: 'EntityType',
        content: str
    ) -> bool:
        """Determine if optional entity should be extracted"""
        # Check if entity name or related terms appear in content
        entity_name_lower = entity_type.name.lower()
        return entity_name_lower in content.lower()
    
    def _validate_extracted_entities(
        self,
        entities: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Validate extracted entities against schema validation rules"""
        validation_results = {
            "passed": [],
            "failed": [],
            "warnings": []
        }
        
        for entity_name, value in entities.items():
            # Find entity type in schema
            entity_type = next(
                (et for et in self.current_schema.entity_types if et.name == entity_name),
                None
            )
            
            if entity_type:
                # Validate against rules
                for rule in entity_type.validation_rules:
                    if not self._validate_rule(value, rule):
                        validation_results["failed"].append({
                            "entity": entity_name,
                            "rule": rule,
                            "value": value
                        })
                    else:
                        validation_results["passed"].append(entity_name)
        
        return validation_results
    
    def _validate_rule(self, value: Any, rule: Dict[str, Any]) -> bool:
        """Validate value against a single rule"""
        rule_type = rule.get("type")
        
        if rule_type == "numeric":
            if not isinstance(value, (int, float)):
                return False
            if "min" in rule and value < rule["min"]:
                return False
            if "max" in rule and value > rule["max"]:
                return False
        
        elif rule_type == "enum":
            enum_values = rule.get("values", [])
            if value not in enum_values:
                return False
        
        elif rule_type == "string":
            if not isinstance(value, str):
                return False
            if "min_length" in rule and len(value) < rule["min_length"]:
                return False
        
        return True
    
    def _detect_document_sections(
        self,
        content: str
    ) -> List[Dict[str, Any]]:
        """
        Detect document sections (e.g., "2.1 Purchase Price", "8.1 Indemnification").
        Returns list of sections with number, title, and content.
        """
        sections = []
        
        # Pattern to match section numbers (e.g., "2.1", "8.1.2", etc.)
        section_pattern = r'(\d+(?:\.\d+)*)\s+([^\n]+?)(?=\n(?:\d+(?:\.\d+)*)\s+|$)'
        
        matches = re.finditer(section_pattern, content, re.MULTILINE | re.IGNORECASE)
        
        for match in matches:
            section_num = match.group(1)
            title = match.group(2).strip()
            
            # Get section content (until next section or end)
            start_pos = match.end()
            next_match = re.search(section_pattern, content[start_pos:], re.MULTILINE)
            if next_match:
                section_content = content[start_pos:start_pos + next_match.start()]
            else:
                section_content = content[start_pos:]
            
            sections.append({
                "number": section_num,
                "title": title,
                "content": section_content.strip(),
                "start_pos": match.start(),
                "end_pos": start_pos + len(section_content)
            })
        
        logger.debug(f"Detected {len(sections)} sections: {[s['number'] for s in sections[:5]]}")
        return sections
    
    def _calculate_section_boost(
        self,
        evidence: Optional[Dict[str, Any]],
        expected_section: str,
        sections: List[Dict[str, Any]]
    ) -> float:
        """
        Calculate confidence boost if entity is found in expected section.
        Returns boost value (0.0 to 0.15).
        """
        if not evidence or not sections:
            return 0.0
        
        evidence_start = evidence.get("start", 0)
        
        # Find which section contains this evidence
        for section in sections:
            if section["start_pos"] <= evidence_start <= section["end_pos"]:
                section_num = section["number"]
                
                # Check if this matches expected section
                if section_num == expected_section or expected_section in section_num:
                    logger.debug(f"Entity found in expected section {expected_section} (actual: {section_num})")
                    return 0.15  # Significant boost
                elif section_num.startswith(expected_section.split(".")[0]):  # Same major section
                    logger.debug(f"Entity found in related section {section_num} (expected: {expected_section})")
                    return 0.05  # Small boost
        
        return 0.0
    
    def _apply_cross_entity_validation(
        self,
        extracted_entities: Dict[str, Any],
        confidence_scores: Dict[str, float],
        content: str,
        sections: List[Dict[str, Any]]
    ) -> tuple[Dict[str, Any], Dict[str, float]]:
        """
        Apply cross-entity validation to improve extraction.
        Uses relationships between entities to find missing ones or boost confidence.
        
        Examples:
        - If PurchasePrice found, look for Currency nearby
        - If Buyer found, look for Seller
        - If IndemnityCap found, look for BasketType and SurvivalPeriod
        """
        enhanced_entities = extracted_entities.copy()
        enhanced_confidence = confidence_scores.copy()
        
        # Relationship rules
        relationship_rules = [
            {
                "trigger": "PurchasePrice",
                "related": ["Currency"],
                "search_radius": 200,  # characters
                "boost": 0.1
            },
            {
                "trigger": "Buyer",
                "related": ["Seller"],
                "search_radius": 500,
                "boost": 0.05
            },
            {
                "trigger": "Seller",
                "related": ["Buyer"],
                "search_radius": 500,
                "boost": 0.05
            },
            {
                "trigger": "IndemnityCap",
                "related": ["BasketType", "SurvivalPeriod"],
                "search_radius": 300,
                "boost": 0.08
            }
        ]
        
        for rule in relationship_rules:
            trigger_entity = rule["trigger"]
            if trigger_entity not in enhanced_entities:
                continue
            
            # Get trigger entity evidence location
            trigger_evidence = None
            # Search for trigger entity value in content
            trigger_value = str(enhanced_entities[trigger_entity])
            trigger_match = re.search(
                re.escape(trigger_value),
                content,
                re.IGNORECASE
            )
            if trigger_match:
                trigger_evidence = {
                    "start": trigger_match.start(),
                    "end": trigger_match.end()
                }
            
            if not trigger_evidence:
                continue
            
            # Look for related entities near the trigger
            for related_entity_name in rule["related"]:
                if related_entity_name in enhanced_entities:
                    # Already found - boost confidence if nearby
                    related_match = re.search(
                        re.escape(str(enhanced_entities[related_entity_name])),
                        content,
                        re.IGNORECASE
                    )
                    if related_match:
                        distance = abs(related_match.start() - trigger_evidence["start"])
                        if distance <= rule["search_radius"]:
                            current_confidence = enhanced_confidence.get(related_entity_name, 0.7)
                            enhanced_confidence[related_entity_name] = min(
                                current_confidence + rule["boost"],
                                0.95
                            )
                            logger.debug(f"Boosted {related_entity_name} confidence (found near {trigger_entity})")
                else:
                    # Not found - try to extract it from nearby context
                    search_start = max(0, trigger_evidence["start"] - rule["search_radius"])
                    search_end = min(len(content), trigger_evidence["end"] + rule["search_radius"])
                    context = content[search_start:search_end]
                    
                    # Find entity type in schema
                    related_entity_type = next(
                        (et for et in self.current_schema.entity_types if et.name == related_entity_name),
                        None
                    )
                    
                    if related_entity_type:
                        # Try to extract from context
                        result = self._extract_entity_type(related_entity_type, context, sections)
                        if result:
                            enhanced_entities[related_entity_name] = result["value"]
                            # Lower confidence since found via cross-validation
                            enhanced_confidence[related_entity_name] = result["confidence"] * 0.8
                            logger.info(f"Found {related_entity_name} via cross-entity validation (near {trigger_entity})")
        
        return enhanced_entities, enhanced_confidence
    
    def _fallback_extraction(
        self,
        document_content: str
    ) -> Dict[str, Any]:
        """
        Fallback to generic extraction if schema unavailable.
        
        Returns empty extraction results - the main extraction pipeline will handle
        extraction using standard methods.
        """
        logger.info("Using fallback generic extraction")
        # Return empty results - main pipeline will handle extraction
        # This prevents errors when schema is not available
        return {
            "entities": {},
            "confidence_scores": {},
            "evidence_spans": {},
            "validation_results": {"passed": [], "failed": [], "warnings": []},
            "schema_version": None,
            "extraction_method": "generic_fallback"
        }

