# Generalized Ontology Enhancements

## Overview

This document describes the comprehensive enhancements made to the `contextual_intelligence` pipeline to create a **generalized, extensible ontology system** that can handle multiple document types dynamically, without hardcoding patterns for specific documents.

The system is inspired by the Zephyr Ontology patterns but designed to be **document-type agnostic** and **extensible through configuration**.

---

## Key Enhancements

### 1. Expanded Node Types (13 → 30+)

Added **17 new node types** to the ontology schema, covering:

- **Term and Concept Nodes:**
  - `DefinedTerm` - Explicitly defined terms with metadata
  - `LegalConcept` - Legal concepts (implicit or explicit)
  - `ContextualConcept` - Contextual concepts (jurisdiction, scope)

- **Economic and Financial Nodes:**
  - `EconomicTerm` - Economic terms (purchase price, adjustments)
  - `FinancialTerm` - Financial calculations

- **Obligation and Performance Nodes:**
  - `Obligation` - Legal obligations (who must do what)
  - `ObligationSet` - Grouped obligations
  - `Covenant` - Covenants and undertakings

- **Party and Entity Nodes:**
  - `LegalEntity` - Legal entities with ownership structure

- **Qualifier and Limitation Nodes:**
  - `Qualifier` - Qualifiers that limit scope
  - `Limitation` - Limitations on obligations/liabilities

- **Temporal Nodes:**
  - `TimingConcept` - Time-related concepts (dates, periods, survival)
  - `EventConcept` - Events (closing, conditions precedent)

- **Contractual Object Nodes:**
  - `ContractualObject` - Contracts, assets, shares
  - `DeliverableObject` - Deliverables and closing items
  - `Asset` - Assets being transferred
  - `Share` - Shares/securities

- **Decision and Policy Nodes:**
  - `Condition` - Conditions precedent/subsequent
  - `ConditionPrecedent` - Conditions that must be satisfied

- **Risk and Liability Nodes:**
  - `Indemnity` - Indemnification provisions
  - `Warranty` - Warranties and representations
  - `RiskAllocation` - Risk allocation mechanisms

- **Structural Nodes:**
  - `Schedule` - Document schedules/appendices

### 2. Expanded Edge Types (18 → 50+)

Added **30+ new edge types** for specialized relationships:

- **Term Relationships:**
  - `DEFINED_IN`, `REFERENCED_IN`, `HAS_SYNONYM`, `BELONGS_TO_DOMAIN`, `ANCHORS`, `TRIGGERS`

- **Economic Relationships:**
  - `INCLUDED_IN`, `CALCULATED_FROM`, `ADJUSTED_BY`, `REFERENCED_IN_SCHEDULE`

- **Obligation Relationships:**
  - `OBLIGATED_TO`, `OBLIGATES`, `PERFORMED_BY`, `BACKED_BY`, `GUARANTEES`, `SURVIVES_UNTIL`, `DUE_AT`

- **Qualifier Relationships:**
  - `QUALIFIES`, `QUALIFIED_BY`, `LIMITS`, `LIMITED_BY`, `RESTRICTED_BY`

- **Temporal Relationships:**
  - `TRIGGERED_BY`, `SET_BY`, `TERMINATES_UPON`

- **Event Relationships:**
  - `REQUIRED_FOR`, `DEPENDS_ON`, `WAIVED_BY`

- **Contractual Object Relationships:**
  - `REQUIRES_CONSENT`, `SUPPLEMENTS`, `INCORPORATES`, `PRODUCED_IN`, `APPLIES_TO`

- **Risk Relationships:**
  - `CAPPED_BY`, `SUBJECT_TO`

- **Ownership Relationships:**
  - `OWNED_BY`, `OPERATES`, `REPRESENTED_BY`

### 3. Template-Based Extraction System

Created `TemplateExtractor` service that enables:

- **Pattern-Based Extraction:** Regex, LLM, rule-based, or hybrid methods
- **Dynamic Node Creation:** Extract nodes based on configurable patterns
- **Relationship Extraction:** Extract relationships between nodes
- **Extensibility:** Add new patterns without code changes

**Key Features:**
- Default patterns for common legal entities (terms, obligations, qualifiers, etc.)
- Configurable confidence thresholds
- Evidence text extraction (first 10 words, last 5 words)
- Page number tracking
- Deduplication logic

### 4. Ontology Template System

Created `OntologyTemplateManager` that enables:

- **Document-Type-Specific Patterns:** Different patterns for M&A, commercial, employment, etc.
- **Template Loading:** Load templates from JSON/YAML files
- **Template Merging:** Combine multiple templates for complex documents
- **Template Export:** Export templates for sharing and versioning

**Default Templates:**
- M&A General Template (based on Zephyr patterns)
- Commercial Contract General Template

### 5. Enhanced Graph Builder

Enhanced `AutonomousGraphBuilder` to:

- **Use Template Extractor:** Automatically extract dynamic nodes from clauses
- **Create Specialized Nodes:** Create nodes based on extracted patterns
- **Create Relationships:** Automatically create appropriate edges
- **Track Evidence:** Store evidence text, page numbers, clause references

**New Methods:**
- `_extract_dynamic_nodes_from_clause()` - Extract nodes using templates
- `_create_dynamic_nodes()` - Create nodes in Neo4j
- `_get_edge_type_for_node()` - Determine appropriate edge type

### 6. Enhanced Property Extraction

Added support for:

- **Evidence Text:** First 10 words, last 5 words stored on edges
- **Clause References:** Track which clause defined/referenced entities
- **Page Numbers:** Link entities to document pages
- **Usage Counts:** (Framework ready, calculation can be added)

### 7. Updated Neo4j Schema

Enhanced schema initialization with:

- **Constraints:** Unique constraints for all new node types
- **Indexes:** Performance indexes for common queries
- **Evidence Indexes:** Indexes for evidence text searches

---

## Architecture

### Component Flow

```
Document → Graph Builder
    ↓
Clause Segmentation
    ↓
Template Extractor (uses OntologyTemplateManager)
    ↓
Extract Nodes (DefinedTerm, Obligation, EconomicTerm, etc.)
    ↓
Create Nodes in Neo4j
    ↓
Extract Relationships
    ↓
Create Edges in Neo4j
```

### Extensibility Points

1. **Add New Patterns:** Add patterns to `TemplateExtractor` or load from config
2. **Add New Templates:** Create JSON/YAML templates for new document types
3. **Add New Node Types:** Add to `NodeType` enum and create dataclass
4. **Add New Edge Types:** Add to `EdgeType` enum and update schema registry

---

## Usage Examples

### 1. Using Default Patterns

The system automatically uses default patterns when processing documents:

```python
from services.ontology.graph_builder import AutonomousGraphBuilder
from config.schemas import Document

builder = AutonomousGraphBuilder()
document = Document(...)  # Your document

summary = builder.build_graph_from_document(document)
# Automatically extracts: DefinedTerms, Obligations, EconomicTerms, etc.
```

### 2. Adding Custom Patterns

```python
from services.extraction.template_extractor import TemplateExtractor, ExtractionPattern, ExtractionMethod

extractor = TemplateExtractor()

# Add custom pattern
pattern = ExtractionPattern(
    pattern_id="custom_payment_term",
    name="Custom Payment Terms",
    node_type="EconomicTerm",
    method=ExtractionMethod.REGEX,
    pattern=r'\b(payment\s+amount)\s*[:=]\s*\$?([\d,]+\.?\d*)',
    properties={
        "extract_name": "PaymentAmount",
        "extract_value": 2,
    }
)

extractor.add_node_pattern(pattern)
```

### 3. Creating Document-Type Templates

Create a JSON file: `config/ontology_templates/employment_contract.json`

```json
{
  "template_id": "employment_general",
  "name": "Employment Contract Template",
  "document_types": ["Employment", "Employment Agreement"],
  "description": "Patterns for employment contracts",
  "node_patterns": [
    {
      "pattern_id": "employment_salary",
      "node_type": "EconomicTerm",
      "method": "regex",
      "pattern": "\\b(annual\\s+salary|base\\s+salary)\\s*[:=]\\s*\\$?([\\d,]+\\.?\\d*)",
      "properties": {
        "extract_name": "AnnualSalary",
        "extract_value": 2
      }
    }
  ],
  "relationship_patterns": []
}
```

Load template:

```python
from services.ontology.ontology_template import OntologyTemplateManager

manager = OntologyTemplateManager()
manager.load_template_from_file("config/ontology_templates/employment_contract.json")
```

### 4. Using Templates in Graph Builder

```python
from services.ontology.graph_builder import AutonomousGraphBuilder
from services.ontology.ontology_template import OntologyTemplateManager

# Create template manager and load templates
template_manager = OntologyTemplateManager()
template_manager.load_templates_from_directory("config/ontology_templates")

# Create graph builder with template manager
builder = AutonomousGraphBuilder(template_manager=template_manager)

# Process document - will automatically use appropriate template
summary = builder.build_graph_from_document(document)
```

---

## Configuration Files

### Template Directory Structure

```
config/
  ontology_templates/
    mna_general.json          # M&A template
    commercial_general.json   # Commercial template
    employment_general.json   # Employment template
    ...
```

### Template Format

Templates are JSON or YAML files with:

- `template_id`: Unique identifier
- `name`: Human-readable name
- `document_types`: List of document types this template applies to
- `node_patterns`: List of node extraction patterns
- `relationship_patterns`: List of relationship extraction patterns
- `priority_rules`: (Optional) Rules for pattern priority

---

## Benefits

### 1. **Generalized, Not Hardcoded**
- No Zephyr-specific code
- Works with any document type
- Extensible through configuration

### 2. **Template-Driven**
- Document-type-specific patterns
- Easy to add new document types
- Shareable templates

### 3. **Dynamic Extraction**
- Automatically extracts nodes based on patterns
- Creates relationships dynamically
- Adapts to new document structures

### 4. **Rich Metadata**
- Evidence text tracking
- Page number references
- Clause references
- Usage counts (framework ready)

### 5. **Scalable**
- Handles multiple document types
- Can process thousands of documents
- Efficient Neo4j queries with indexes

---

## Next Steps

### Immediate Enhancements

1. **LLM Integration:** Enhance `_extract_with_llm()` to use actual LLM service
2. **Usage Count Calculation:** Implement usage count tracking for terms
3. **Relationship Classification:** Add logic to classify generic `RELATES_TO` into specific types
4. **Template Validation:** Add validation for template files

### Future Enhancements

1. **Machine Learning:** Train models to identify node types
2. **Pattern Learning:** Learn new patterns from user feedback
3. **Template Marketplace:** Share templates across organizations
4. **Visualization:** Graph visualization for extracted ontology

---

## Testing

To test the enhanced system:

```python
# Test template extractor
from services.extraction.template_extractor import TemplateExtractor

extractor = TemplateExtractor()
nodes = extractor.extract_nodes("The Purchase Price shall be EUR 107,500,000.00")
# Should extract: EconomicTerm node with name="PurchasePrice", value="107500000.00"

# Test graph builder with templates
from services.ontology.graph_builder import AutonomousGraphBuilder
from config.schemas import Document, Clause

builder = AutonomousGraphBuilder()
# Process document - will automatically extract dynamic nodes
```

---

## Summary

The enhanced pipeline now provides:

✅ **30+ node types** (vs. 13 before)  
✅ **50+ edge types** (vs. 18 before)  
✅ **Template-based extraction** (extensible, not hardcoded)  
✅ **Document-type agnostic** (works with M&A, commercial, employment, etc.)  
✅ **Rich metadata** (evidence, references, page numbers)  
✅ **Dynamic relationship creation** (automatic edge type selection)  
✅ **Neo4j schema enhancements** (constraints and indexes for all types)

The system is now **generalized, extensible, and ready to handle diverse legal documents** without requiring code changes for each new document type.

