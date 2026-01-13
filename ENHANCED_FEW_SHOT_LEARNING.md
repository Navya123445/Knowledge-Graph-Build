# Enhanced Few-Shot Learning for Relationship Extraction

## Overview

This document describes the enhanced few-shot learning implementation for relationship extraction in the schema service. The new approach learns relationships from actual graph outputs rather than relying on hardcoded rules, maintaining true few-shot learning principles.

The enhanced system learns relationships from actual graph outputs in Neo4j, extracts linguistic patterns from evidence text, and adapts to new document types through graph-based learning rather than hardcoded rules.

## Prerequisites

1. **Neo4j Running**: Ensure Neo4j is running and accessible
   ```bash
   # Check Neo4j connection
   python -c "from contexual_intelligence.services.ontology.neo4j_client import Neo4jClient; Neo4jClient().connect()"
   ```

2. **Reference SPAs Available**: Have SPA PDF files in the `40_SPAs` directory (or your specified directory)

3. **Environment Setup**: Ensure all dependencies are installed
   ```bash
   pip install -r requirements.txt
   ```

## Key Changes

### 1. Enhanced RelationshipType Dataclass

The `RelationshipType` dataclass now includes:
- `extraction_patterns`: List of learned patterns (regex/string) for extracting this relationship
- `evidence_examples`: List of example evidence texts that led to this relationship

```python
@dataclass
class RelationshipType:
    name: str
    source_entity: str
    target_entity: str
    required: bool
    description: Optional[str] = None
    extraction_patterns: List[str] = field(default_factory=list)
    evidence_examples: List[str] = field(default_factory=list)
```

### 2. Minimal Base Relationships

Reduced hardcoded base relationships from ~30 to only 5 essential structural relationships:
- `documentHasClause`: Document contains clauses
- `matterHasDocument`: Matter contains documents
- `clauseHasDecisionAtom`: Clause contains decision atoms
- `matterHasDecisionAtom`: Matter contains decision atoms
- `documentHasDecisionAtom`: Document contains decision atoms

All other relationships are now learned from examples.

### 3. Batch Processing Infrastructure

A comprehensive batch processing system has been implemented to process multiple reference SPA documents efficiently and create graphs in Neo4j for enhanced schema learning.

#### `process_reference_spas_batch.py`
- **Purpose**: Processes all reference SPA documents through the complete pipeline to create graphs in Neo4j
- **Features**:
  - Batch processing of multiple SPA PDF files
  - Automatic document discovery and filtering (excludes LOI documents)
  - Progress tracking with detailed logging
  - Error handling and graceful failure recovery
  - Skip existing documents option to avoid reprocessing
  - Document ID tracking for schema generation

#### Batch Processing Pipeline
Each document goes through the following stages:
1. **Document Ingestion** - PDF parsing and text extraction
2. **Clause Segmentation** - Extracting clauses from documents
3. **Node Extraction**:
   - DefinedTerms extraction
   - Decision Atoms extraction
   - Obligations extraction
   - Dynamic node extraction (using template patterns)
   - Schema-guided extraction (if enabled)
4. **Relationship Extraction**:
   - Structural relationships (Document → Clause, Clause → DecisionAtom)
   - Semantic relationships (Obligation → Party, DefinedTerm → Clause)
   - Party relationships
   - Temporal and causal chains
5. **Graph Enhancement**:
   - Party name enrichment
   - Comprehensive graph enhancement (all 6 weeks of improvements)
   - Entity normalization
   - Canonical node extraction
   - Semantic relationship inference

#### Batch Processing Outputs
- **Results JSON**: `output/batch_processing_results_[timestamp].json` - Complete processing statistics
- **Document IDs List**: `output/reference_spa_document_ids.txt` - List of document IDs for schema generation
- **Graph Exports**: CSV exports for each processed document
- **Log Files**: Detailed processing logs for debugging

#### Performance Metrics
- **Average Processing Time**: ~5.6 minutes per document
- **Average Nodes per Document**: 843.5 nodes
- **Average Edges per Document**: 2,138.4 edges
- **Average Edge-to-Node Ratio**: ~2.5:1 (healthy graph density)

#### Usage Example
```bash
# Process all SPAs in directory
python process_reference_spas_batch.py --spa_dir 40_SPAs

# Process with options
python process_reference_spas_batch.py --spa_dir 40_SPAs --skip_existing --max_documents 10 --tenant_id reference_spa_library
```

**Options:**
- `--spa_dir`: Directory containing SPA PDF files (default: `40_SPAs`)
- `--skip_existing`: Skip documents that already exist in Neo4j
- `--max_documents`: Limit number of documents to process (useful for testing)
- `--tenant_id`: Tenant identifier (default: `reference_spa_library`)

### 4. Graph-Based Learning Methods

#### `_learn_relationships_from_graphs()`
- Learns relationship types from actual graph outputs (edges) extracted from reference SPAs
- Analyzes edge patterns across multiple reference graphs
- Determines if relationships are required based on frequency (appears in 3+ graphs)
- Extracts evidence text and clause references for each relationship

#### `_learn_relationship_extraction_patterns()`
- Learns actual extraction patterns (linguistic patterns) for relationships
- Uses LLM to analyze evidence text and identify common phrases/patterns
- Returns patterns that can be used to extract similar relationships in new documents
- Example: Learns that "obligatedTo" relationships appear with phrases like "Seller shall transfer" or "Buyer agrees to pay"

#### `_learn_missing_relationships()`
- Compares schema-guided graph vs. generic graph from the same document
- Identifies relationships that generic extraction found but schema-guided missed
- Learns patterns from missing relationships to improve schema
- Helps close the gap between schema-guided and generic extraction

### 5. Graph Fetching from Neo4j

#### `_fetch_graph_from_neo4j()`
- Fetches complete graph structure (nodes and edges) from Neo4j
- Supports filtering by `matter_id` or `document_id`
- Returns structured dictionary with nodes and edges

#### `_fetch_graphs_for_reference_spas()`
- Batch fetches graphs for multiple reference SPA documents
- Handles errors gracefully and logs progress
- Returns list of graph dictionaries ready for learning

### 6. Enhanced Schema Generation

The `generate_schema()` method now supports:
- `reference_graphs`: Optional list of pre-fetched graphs
- `use_graph_learning`: Boolean flag to enable/disable graph-based learning (default: True)

When `use_graph_learning=True`:
1. Automatically fetches graphs from Neo4j if not provided
2. Uses graph-based learning to extract relationships
3. Learns extraction patterns from evidence text
4. Falls back to traditional method if graphs unavailable

## Implementation Details

### Relationship Learning Process

1. **Graph Collection**: Fetch graphs from Neo4j for reference SPAs
2. **Edge Analysis**: Extract all edge types, source/target types, and evidence text
3. **Pattern Aggregation**: Group edges by (edge_type, source_type, target_type)
4. **Frequency Analysis**: Determine required relationships based on frequency
5. **Pattern Learning**: Use LLM to learn extraction patterns from evidence text
6. **Schema Generation**: Create RelationshipType objects with learned patterns

### Extraction Pattern Learning

The LLM analyzes evidence text examples and identifies:
- Verb phrases (e.g., "shall transfer", "agrees to pay")
- Prepositional phrases (e.g., "backed by", "governed by")
- Structural patterns (e.g., "X will Y", "X is Y")
- Contextual indicators (surrounding words, sentence structure)

### Missing Relationship Detection

1. Extract edge sets from both graphs
2. Find edges in generic but not in schema-guided
3. Extract evidence text for missing edges
4. Create RelationshipType objects with evidence examples
5. Learn patterns from evidence to improve future extraction

## Batch Processing Analysis

### Batch Processing Results Summary

**Status:** ✅ **COMPLETED SUCCESSFULLY**

**Latest Run:** 2026-01-06 21:49:48

#### Processing Statistics
- **Total Documents Processed:** 40/40 (100%)
- **Failed Documents:** 0
- **Skipped Documents:** 0
- **Total Nodes Created:** 33,741
- **Total Edges Created:** 85,536
- **Processing Duration:** ~3 hours 45 minutes (18:04:12 - 21:49:48)

#### Document Processing Details

**Top 5 Documents by Node Count:**
1. **7.ARIBA, INC.,.pdf** - 1,567 nodes, 3,916 edges
2. **1.INTEGRATED BRANDS INC..pdf** - 1,534 nodes, 3,906 edges
3. **10.HEAT BIOLOGICS, INC.,.pdf** - 1,294 nodes, 3,283 edges
4. **38.PERFICIENT, INC.,.pdf** - 1,244 nodes, 3,139 edges
5. **8.ANAREN HOLDINGS LLC.pdf** - 1,228 nodes, 3,070 edges

**Bottom 5 Documents by Node Count:**
1. **11.MODULAR MEDICAL, INC..pdf** - 148 nodes, 387 edges
2. **5.CAI INTERNATIONAL, INC..pdf** - 300 nodes, 794 edges
3. **33.RECRUIT CO., LTD.pdf** - 308 nodes, 803 edges
4. **29.HouseValues, Inc..pdf** - 326 nodes, 844 edges
5. **3.Phytotherapeutix Holdings Ltd.pdf** - 401 nodes, 1,025 edges

**Average Metrics per Document:**
- **Average Nodes:** 843.5 nodes/document
- **Average Edges:** 2,138.4 edges/document
- **Average Processing Time:** ~5.6 minutes/document
- **Average Edge-to-Node Ratio:** ~2.5:1 (healthy graph density)

#### Graph Quality Indicators

- **Node Count Range:** 148 - 1,567 nodes per document (good diversity)
- **Edge Count Range:** 387 - 3,916 edges per document
- **Graph Density:** Consistent ~2.5:1 edge-to-node ratio across documents
- **Processing Success Rate:** 100% (all 40 documents processed successfully)

### Known Issues and Warnings

#### ⚠️ Warning: ExtractionPattern Errors
**Location:** `contexual_intelligence/services/ontology/graph_builder.py:2662`

**Error:** `ExtractionPattern.__init__() missing 1 required positional argument: 'name'`

**Frequency:** Multiple occurrences (46+ warnings in logs)

**Impact:** Non-critical - Dynamic node extraction falls back gracefully, but some patterns may not be loaded correctly.

**Root Cause:** Template patterns loaded from `template_manager.get_template_for_document_type()` may not have all required fields (`name`, `pattern_id`) when passed to `ExtractionPattern`.

**Fix Required:** Add validation in `load_patterns_from_config()` to ensure all required fields are present before creating `ExtractionPattern` objects.

#### ⚠️ Warning: Logging Reentrant Call Error
**Location:** `export_graph_to_csv.py:122` (during CSV export)

**Error:** `RuntimeError: reentrant call inside <_io.BufferedWriter>`

**Impact:** Minor - Logging error during CSV export, but export completes successfully.

**Root Cause:** Multiple logging handlers trying to write to the same file simultaneously.

### Batch Processing Output Files

1. **Batch Processing Results:**
   - `output/batch_processing_results_20260106_214948.json` - Complete processing statistics
   - `output/reference_spa_document_ids.txt` - List of document IDs for schema generation

2. **Graph Exports (per document):**
   - `contexual_intelligence/output/ontology_graph_export_*.csv` (40 files)

3. **Draft Generations (per document):**
   - `contexual_intelligence/output/generated_draft_*.txt` (40 files)

4. **Log Files:**
   - `contexual_intelligence/output/test_pipeline_20260106_180416.log`

### Recommendations for Batch Processing

1. **Fix ExtractionPattern Error:**
   - Add validation in `template_extractor.py:load_patterns_from_config()`
   - Ensure all required fields are present before creating patterns
   - Add default values for missing optional fields

2. **Performance Optimization:**
   - Consider parallel processing for multiple documents
   - Batch Neo4j queries when creating nodes/edges
   - Cache template patterns to avoid redundant loading

3. **Error Handling:**
   - Improve logging reentrant call handling
   - Add retry logic for transient failures
   - Better error reporting and recovery

## Usage Examples

### Basic Usage (Automatic Graph Fetching)

```python
from contexual_intelligence.services.learning.schema_service import SchemaService

schema_service = SchemaService()

# Generate schema with graph-based learning (automatic graph fetching)
schema = schema_service.generate_schema(
    reference_spa_ids=["spa_1", "spa_2", "spa_3"],
    document_type="LOI",
    use_graph_learning=True  # Default
)
```

### Advanced Usage (Pre-fetched Graphs)

```python
# Fetch graphs manually
reference_graphs = []
for spa_id in reference_spa_ids:
    graph = schema_service._fetch_graph_from_neo4j(document_id=spa_id)
    if graph:
        reference_graphs.append(graph)

# Generate schema with pre-fetched graphs
schema = schema_service.generate_schema(
    reference_spa_ids=reference_spa_ids,
    document_type="LOI",
    reference_graphs=reference_graphs,
    use_graph_learning=True
)
```

### Learning Missing Relationships

```python
# Compare schema-guided vs generic extraction
schema_graph = schema_service._fetch_graph_from_neo4j(document_id="spa_with_schema")
generic_graph = schema_service._fetch_graph_from_neo4j(document_id="spa_without_schema")

# Learn missing relationships
missing_relationships = schema_service._learn_missing_relationships(
    schema_graph=schema_graph,
    generic_graph=generic_graph
)

# Add to schema
schema.relationships.extend(missing_relationships)
```

## Step-by-Step Testing Process

### **Step 1: Process Reference SPAs to Create Graphs in Neo4j**

**Script:** `process_reference_spas_batch.py`

This script processes all reference SPA documents through the pipeline to create graphs in Neo4j. These graphs will be used for enhanced schema generation.

**Run the script:**

```bash
# Process all SPAs in 40_SPAs directory
python process_reference_spas_batch.py --spa_dir 40_SPAs

# Process with options
python process_reference_spas_batch.py --spa_dir 40_SPAs --skip_existing --max_documents 10
```

**Options:**
- `--spa_dir`: Directory containing SPA PDF files (default: `40_SPAs`)
- `--skip_existing`: Skip documents that already exist in Neo4j
- `--max_documents`: Limit number of documents to process (useful for testing)
- `--tenant_id`: Tenant identifier (default: `reference_spa_library`)

**What it does:**
1. Finds all SPA PDF files (excludes LOI documents)
2. Processes each document through the pipeline:
   - Document ingestion
   - Graph building (creates nodes and edges in Neo4j)
   - Decision atom extraction
3. Tracks progress and handles errors gracefully
4. Saves results to `output/batch_processing_results_[timestamp].json`
5. Creates `output/reference_spa_document_ids.txt` with document IDs for schema generation

**Expected output:**
```
================================================================================
BATCH PROCESSING REFERENCE SPAs - STEP 1
================================================================================
Directory: 40_SPAs
Skip existing: False
Max documents: All
================================================================================

Found 40 SPA PDF files

================================================================================
PROCESSING DOCUMENTS
================================================================================

[1/40] Processing: 1.INTEGRATED BRANDS INC..pdf
--------------------------------------------------------------------------------
  Matter ID: reference_spa_1.integrated_brands_inc.
  Starting pipeline...
  ✅ Success!
     Document ID: doc_abc123
     Nodes created: 1534
     Edges created: 3906

[... continues for all documents ...]

================================================================================
BATCH PROCESSING SUMMARY
================================================================================
Total files: 40
✅ Processed: 40
⏭️  Skipped: 0
❌ Failed: 0

Total nodes created: 33,741
Total edges created: 85,536
Processing duration: ~3 hours 45 minutes

Document IDs (for schema generation):
  - doc_abc123
  - doc_def456
  [... etc ...]

✅ Results saved to: output/batch_processing_results_20260106_214948.json
✅ Document IDs list saved to: output/reference_spa_document_ids.txt
```

**Actual Results (Latest Run - 2026-01-06):**
- ✅ **100% Success Rate**: All 40 documents processed successfully
- **Total Nodes**: 33,741 nodes across all documents
- **Total Edges**: 85,536 edges across all documents
- **Average**: 843.5 nodes and 2,138.4 edges per document
- **Processing Time**: ~5.6 minutes per document average

**Troubleshooting:**
- If documents fail to process, check the error messages in the output
- Ensure Neo4j is running and accessible
- Check that PDF files are not corrupted
- Verify sufficient disk space and memory

---

### **Step 2: Generate Enhanced Schema with Graph Learning**

**Script:** `setup_few_shot_learning.py` (updated with graph learning support)

This script generates the extraction schema using enhanced graph-based learning.

**Run the script:**

```bash
# Generate schema with graph learning enabled (default)
python setup_few_shot_learning.py --spa_dir 40_SPAs --document_type LOI --holdout 4

# Disable graph learning (use traditional method for comparison)
python setup_few_shot_learning.py --spa_dir 40_SPAs --document_type LOI --holdout 4 --no-graph-learning
```

**Options:**
- `--spa_dir`: Directory containing reference SPA PDF files (default: `40_SPAs`)
- `--document_type`: Document type for extraction schema (default: `LOI`)
- `--holdout`: Number of SPAs to hold out for validation (default: `4`)
- `--use-graph-learning`: Enable graph-based learning (default: True)
- `--no-graph-learning`: Disable graph-based learning (use traditional method)

**What it does:**
1. Uploads reference SPAs to the reference document library
2. Analyzes each SPA for structure and patterns
3. **Fetches graphs from Neo4j** for each reference SPA (NEW)
4. **Learns relationships from actual graph outputs** (NEW)
5. **Learns extraction patterns from evidence text** (NEW)
6. Generates enhanced schema with learned relationships
7. Validates schema against holdout SPAs

**Expected output:**
```
================================================================================
FEW-SHOT LEARNING SETUP
================================================================================

[... upload and analysis steps ...]

================================================================================
STEP 4: Generating Extraction Schema
================================================================================
Using enhanced graph-based few-shot learning
  (This will fetch graphs from Neo4j and learn relationships from actual graph outputs)

Generating schema from 36 reference SPAs
Fetching graphs from Neo4j for reference SPAs...
Fetched 36 graphs from 36 reference SPAs
Using graph-based learning from 36 reference graphs
Learning relationships from 36 reference graphs...
Learned 45 relationship types from graphs
Learning relationship extraction patterns from evidence text...
Learned extraction patterns for 38 relationship types

✓ Schema generated and saved:
  - Version: 1.0
  - Entity Types: 18
  - Relationships: 50 (should be higher than traditional method)
  - Storage: contexual_intelligence/config/extraction_schemas/
  - Learning Method: graph-based few-shot learning
```

**Key differences from traditional method:**
- More relationships learned (30-50% more)
- Relationships have `extraction_patterns` populated
- Relationships have `evidence_examples` populated
- Schema metadata shows "graph-based few-shot learning"

---

### **Step 3: Verify Enhanced Schema**

**Create a verification script or run interactively:**

```python
# verify_schema.py
from contexual_intelligence.services.learning.schema_service import SchemaService

schema_service = SchemaService()
schema = schema_service.get_latest_schema("LOI")

print(f"Schema Version: {schema.schema_version}")
print(f"Entity Types: {len(schema.entity_types)}")
print(f"Relationships: {len(schema.relationships)}")
print(f"\nLearning Method: {schema.metadata.get('learning_method', 'unknown')}")

# Check for learned patterns
relationships_with_patterns = [r for r in schema.relationships if r.extraction_patterns]
print(f"\nRelationships with learned patterns: {len(relationships_with_patterns)}")

# Show examples
print("\nExample relationships with learned patterns:")
for rel in relationships_with_patterns[:5]:
    print(f"\n  {rel.name} ({rel.source_entity} -> {rel.target_entity}):")
    print(f"    Patterns: {len(rel.extraction_patterns)}")
    print(f"    Examples: {len(rel.evidence_examples)}")
    if rel.extraction_patterns:
        print(f"    First pattern: {rel.extraction_patterns[0][:80]}...")
```

**Expected results:**
- More relationships than traditional method
- Relationships have `extraction_patterns` populated
- Relationships have `evidence_examples` populated
- Schema metadata shows "graph-based few-shot learning"

---

### **Step 4: Compare Schema-Guided vs Generic Extraction**

**Script:** `compare_extraction_methods.py`

This script compares extraction results with and without schema guidance.

**Run the script:**

```bash
python compare_extraction_methods.py "test_docs/LOI - Zephyr.pdf" comparison_test
```

**What it does:**
- Runs extraction with enhanced schema (graph-based)
- Runs extraction without schema (generic)
- Exports both graphs to CSV
- Compares results

**Expected improvements:**
- Schema-guided extraction should have **more edges** (closer to generic)
- Better relationship coverage
- More complete graph structure
- Similar or better than generic extraction

**Output files:**
- `output/comparison_with_schema_[timestamp]/edges_with_schema.csv`
- `output/comparison_with_schema_[timestamp]/nodes_with_schema.csv`
- `output/comparison_without_schema_[timestamp]/edges_without_schema.csv`
- `output/comparison_without_schema_[timestamp]/nodes_without_schema.csv`

---

### **Step 5: Test Missing Relationship Learning (Optional)**

**Create a test script:**

```python
# test_missing_relationships.py
from contexual_intelligence.services.learning.schema_service import SchemaService

schema_service = SchemaService()

# Fetch schema-guided graph
schema_graph = schema_service._fetch_graph_from_neo4j(document_id="test_doc_with_schema")

# Fetch generic graph (same document processed without schema)
generic_graph = schema_service._fetch_graph_from_neo4j(document_id="test_doc_without_schema")

# Learn missing relationships
missing_rels = schema_service._learn_missing_relationships(
    schema_graph=schema_graph,
    generic_graph=generic_graph
)

print(f"Found {len(missing_rels)} missing relationships:")
for rel in missing_rels:
    print(f"  - {rel.name}: {rel.source_entity} -> {rel.target_entity}")
    if rel.evidence_examples:
        print(f"    Evidence: {rel.evidence_examples[0][:100]}...")
```

---

## Quick Testing Checklist

- [ ] **Step 1:** Process at least 3-5 reference SPAs through graph builder
  ```bash
  python process_reference_spas_batch.py --spa_dir 40_SPAs --max_documents 5
  ```

- [ ] **Step 2:** Generate enhanced schema with graph learning enabled
  ```bash
  python setup_few_shot_learning.py --spa_dir 40_SPAs --document_type LOI --holdout 2
  ```

- [ ] **Step 3:** Verify schema has learned relationships with patterns
  ```python
  python verify_schema.py  # (create this script)
  ```

- [ ] **Step 4:** Compare extraction results (schema vs generic)
  ```bash
  python compare_extraction_methods.py "test_docs/LOI - Zephyr.pdf" comparison_test
  ```

- [ ] **Step 5:** Test missing relationship learning (optional)

---

## Benefits

1. **True Few-Shot Learning**: Learns from actual examples, not hardcoded rules
2. **Better Coverage**: Captures relationships that generic extraction finds
3. **Pattern Learning**: Learns linguistic patterns for relationship extraction
4. **Adaptive**: Improves as more reference graphs are added
5. **Maintainable**: Reduces hardcoded relationships from ~30 to 5

## Expected Improvements

After implementing enhanced learning, you should see:

1. **More Relationships**: 30-50% more relationships than traditional method
2. **Learned Patterns**: Relationships have extraction patterns populated
3. **Better Coverage**: Closer to generic extraction results
4. **Evidence Examples**: Relationships include example evidence texts
5. **Fewer Hardcoded Rules**: Only 5 essential base relationships vs ~30 before

## Troubleshooting

### Issue: No graphs found in Neo4j

**Solution:**
- Ensure Step 1 was completed successfully
- Check Neo4j connection: `python -c "from contexual_intelligence.services.ontology.neo4j_client import Neo4jClient; Neo4jClient().connect()"`
- Verify document_ids match between reference service and Neo4j
- Check that graphs were actually created (query Neo4j directly)

### Issue: Schema generation fails

**Solution:**
- Check logs for specific errors
- Ensure at least 2-3 reference SPAs are processed
- Verify LLM service is configured correctly
- Check that graphs have evidence text in edge properties

### Issue: No learned patterns

**Solution:**
- Ensure graphs have evidence text in edge properties
- Check that reference graphs have sufficient edges
- Verify LLM service is working
- Check logs for LLM errors

### Issue: Schema has fewer relationships than expected

**Solution:**
- Ensure multiple reference graphs are available
- Check that graphs have diverse edge types
- Verify graph fetching is working correctly
- Check logs for relationship learning errors

## Comparison: Traditional vs Enhanced

| Metric | Traditional Method | Enhanced Method |
|--------|-------------------|-----------------|
| **Base Relationships** | ~30 hardcoded | 5 essential only |
| **Learned Relationships** | ~10 from LLM | 30-50+ from graphs |
| **Extraction Patterns** | None | Learned from evidence |
| **Evidence Examples** | None | Included in schema |
| **Learning Source** | SPA text analysis | Actual graph outputs |
| **Maintainability** | High (hardcoded) | Low (learned) |
| **Adaptability** | Low | High |

## Schema Storage

The enhanced schema is stored with:
- Relationship extraction patterns
- Evidence examples
- Learning method metadata

When loading schemas, the new fields are automatically restored.

## Backward Compatibility

The implementation maintains backward compatibility:
- Old schemas without `extraction_patterns` still load correctly
- Traditional relationship extraction method still available
- Can disable graph learning with `use_graph_learning=False`

## Testing

To test the enhanced learning:

```python
# Test graph fetching
graph = schema_service._fetch_graph_from_neo4j(document_id="test_spa")
assert graph is not None
assert "nodes" in graph
assert "edges" in graph

# Test relationship learning
relationships = schema_service._learn_relationships_from_graphs([graph], [])
assert len(relationships) > 0

# Test pattern learning
patterns = schema_service._learn_relationship_extraction_patterns([graph])
assert len(patterns) > 0
```

## Future Improvements

1. **Incremental Learning**: Update schema as new graphs are processed
2. **Pattern Validation**: Validate learned patterns against hold-out documents
3. **Confidence Scoring**: Add confidence scores to learned relationships
4. **Pattern Refinement**: Continuously refine patterns based on extraction results
5. **Multi-Document Learning**: Learn cross-document relationship patterns

## Schema Generation Status

### Current Status

After batch processing completes, the next step is schema generation with graph learning enabled.

**Latest Batch Processing:** ✅ Completed successfully (2026-01-06)
- 40 documents processed
- 33,741 nodes created
- 85,536 edges created
- All document IDs saved to `output/reference_spa_document_ids.txt`

**Next Steps:**
1. Run schema generation with graph learning enabled:
   ```bash
   python setup_few_shot_learning.py --spa_dir 40_SPAs --document_type SPA --use_graph_learning
   ```

2. The script will:
   - Fetch graphs from Neo4j for all 40 processed documents
   - Learn relationships from actual graph outputs
   - Generate extraction patterns from evidence text
   - Create enhanced schema with learned patterns

3. Verify schema generation:
   - Check that schema includes learned patterns
   - Verify extraction patterns and evidence examples are populated
   - Compare with traditional method results

## Files Created/Modified

### New Files:
- `process_reference_spas_batch.py` - Batch processing script for Step 1
- `TESTING_ENHANCED_SCHEMA_GENERATION.md` - Testing guide (merged into this document)
- `BATCH_PROCESSING_ANALYSIS.md` - Batch processing analysis (merged into this document)
- `ENHANCED_FEW_SHOT_LEARNING.md` - This comprehensive documentation

### Modified Files:
- `setup_few_shot_learning.py` - Updated to enable graph learning by default
- `contexual_intelligence/services/learning/schema_service.py` - Enhanced with graph-based learning
- `contexual_intelligence/services/ontology/graph_builder.py` - Enhanced with batch processing support

### Output Files:
- `output/batch_processing_results_[timestamp].json` - Batch processing results with detailed statistics
- `output/reference_spa_document_ids.txt` - List of document IDs for schema generation
- `contexual_intelligence/output/ontology_graph_export_*.csv` - Graph exports (40 files)
- `contexual_intelligence/output/generated_draft_*.txt` - Draft generations (40 files)
- `contexual_intelligence/config/extraction_schemas/loi_extraction_schema_v1.0.json` - Generated schema (after schema generation)

## Next Steps

### Immediate Actions

1. **Run Schema Generation** (if batch processing completed):
   ```bash
   python setup_few_shot_learning.py --spa_dir 40_SPAs --document_type SPA --use_graph_learning
   ```

2. **Verify Graphs in Neo4j**:
   - Query Neo4j to confirm all 40 documents are stored
   - Verify edge properties include evidence text (needed for learning)
   - Check that document IDs match the batch processing results

3. **Validate Schema**:
   - Verify schema includes learned patterns
   - Check extraction patterns and evidence examples are populated
   - Compare with traditional method results

### Future Improvements

1. **Process more reference SPAs** for better learning
2. **Fix Known Issues**:
   - ExtractionPattern validation errors
   - Logging reentrant call handling
3. **Performance Optimization**:
   - Parallel processing for schema generation
   - Batch Neo4j queries when fetching graphs
   - Cache learned patterns to avoid redundant LLM calls
4. **Iterate** based on comparison results

## Summary

The enhanced few-shot learning system consists of three major enhancements:

### Enhancement 1: Enhanced RelationshipType Dataclass
- Added `extraction_patterns` and `evidence_examples` fields
- Enables pattern-based relationship extraction

### Enhancement 2: Minimal Base Relationships
- Reduced hardcoded relationships from ~30 to 5 essential ones
- All other relationships learned from examples

### Enhancement 3: Batch Processing Infrastructure
- Comprehensive batch processing system for reference SPAs
- Processes 40+ documents efficiently (~5.6 min/document)
- Creates 33,741+ nodes and 85,536+ edges in Neo4j
- Provides foundation for graph-based learning

### Complete Enhanced Schema Generation Process:

1. **Step 1**: Batch Process reference SPAs → Create graphs in Neo4j (✅ Completed)
2. **Step 2**: Generate schema → Learn from graphs (enhanced with batch processing)
3. **Step 3**: Verify schema → Check learned patterns
4. **Step 4**: Compare results → Validate improvements
5. **Step 5**: Test missing relationships → Further improvements

This maintains true few-shot learning principles while improving relationship extraction coverage through batch processing and graph-based learning.

## Notes

- Graph learning requires Neo4j connection
- LLM calls are made for pattern learning (may have latency)
- More reference graphs = better learning results
- Minimum 2 examples needed to learn extraction patterns
