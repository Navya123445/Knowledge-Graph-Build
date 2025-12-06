# Document Type Repository System

## Overview

The system now uses a centralized document type repository to eliminate hardcoding and make the pipeline document-type aware. This allows the system to automatically detect document types and generate appropriate drafts.

## Architecture

### 1. Document Type Repository (`config/document_type_repository.py`)

Centralized configuration that maps:
- **Input document types** → **Output draft types**
- **Document types** → **Templates**
- **Document types** → **Precedent search types**

### 2. Supported Document Types

#### Immigration Documents
- **Form I-862 (Notice to Appear)** → **Motion to Terminate Removal Proceedings**
- **Client Narrative/Attorney Evaluation** → **Motion to Rescind In Absentia Order**

#### M&A Documents
- **LOI (Letter of Intent)** → **SPA Indemnity Section**
- **SPA (Share Purchase Agreement)** → **SPA Indemnity Section**

#### Venture Capital Documents
- **Term Sheet** → **Investment Terms** (future)

### 3. How It Works

1. **Document Ingestion**: Document is classified and stored with `document_type` and `title`
2. **Document Type Detection**: `get_document_config()` detects type from title/type
3. **Draft Type Selection**: `get_draft_type_for_document()` returns appropriate `DraftType`
4. **Precedent Search**: `get_precedent_search_type()` returns correct search category
5. **Template Selection**: `get_template_name()` returns template identifier
6. **Draft Generation**: `DraftGenerator.generate_draft()` uses detected type

## Adding New Document Types

To add a new document type, edit `config/document_type_repository.py`:

```python
DOCUMENT_TYPE_MAPPINGS["new_type"] = DocumentTypeConfig(
    input_types=["Type Name", "Alternative Name"],
    category=DocumentCategory.OTHER,
    draft_type=DraftType.GENERIC,
    precedent_search_type="category",
    template_name="template_id",
    description="Description of mapping"
)
```

Then add corresponding prompt builder in `DraftGenerator._build_draft_prompt()`.

## Key Changes

### DraftGenerator
- **New Method**: `generate_draft()` - Main method that auto-detects document type
- **Backward Compatible**: `generate_indemnity_draft()` still works (calls `generate_draft()`)
- **Document Type Aware**: Automatically detects and uses correct template

### OntologyService
- **New Method**: `get_document_info()` - Retrieves document title and type

### Test Script
- Updated to use `generate_draft()` instead of `generate_indemnity_draft()`

## Benefits

1. **No Hardcoding**: All document type logic in one repository
2. **Extensible**: Easy to add new document types
3. **Automatic**: System detects type and uses correct template
4. **Maintainable**: Single source of truth for mappings

