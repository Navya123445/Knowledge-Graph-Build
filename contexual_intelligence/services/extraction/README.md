# Decision Atom Extraction Service

## Overview

The Decision Atom Extraction service is **DYNAMIC and FLEXIBLE**. It extracts whatever Decision Atoms are present in documents, without requiring all documents to have all Decision Atoms.

## Key Principles

1. **Dynamic Extraction**: Extracts whatever Decision Atoms are present, not just a predefined list
2. **Graceful Handling**: Returns empty lists when no Decision Atoms are found (this is normal)
3. **Never Fails**: Always returns a list (empty or with atoms), never raises exceptions
4. **Flexible Schema**: Allows custom Decision Atom names beyond the predefined TermType enum

## How It Works

### Extraction Process

1. **Clause-Level Extraction**: Extracts Decision Atoms from individual clauses
   - Each clause may have 0, 1, or many Decision Atoms
   - If a clause has no Decision Atoms, returns empty list `[]`
   - This is **normal and expected** - not all clauses contain Decision Atoms

2. **Document-Level Extraction**: Extracts document-wide Decision Atoms (e.g., industry, governing_law)
   - May return 0 atoms if not found
   - This is **normal and expected**

3. **Combined Results**: Returns all Decision Atoms found across all clauses and document-level

### Example Scenarios

**Scenario 1: Document with Many Decision Atoms**
```
LOI Document:
- Contains: cap_percent (15%), basket_type (first_dollar), survival_general_months (24)
- Result: 3 Decision Atoms extracted ✅
```

**Scenario 2: Document with Few Decision Atoms**
```
LOI Document:
- Contains: governing_law (Delaware), industry (Healthcare)
- Result: 2 Decision Atoms extracted ✅
```

**Scenario 3: Document with No Decision Atoms**
```
Document:
- Contains: General legal text, no specific Decision Atoms
- Result: 0 Decision Atoms extracted ✅ (This is normal!)
```

**Scenario 4: Document with Custom Decision Atoms**
```
Document:
- Contains: custom_term (value)
- Result: 1 Decision Atom extracted ✅ (System is flexible)
```

## Error Handling

The system **never fails** on missing Decision Atoms:

- ✅ Returns empty list `[]` if no Decision Atoms found
- ✅ Continues processing if one clause fails
- ✅ Logs warnings but never raises exceptions
- ✅ Graph building continues even with 0 Decision Atoms

## Usage

```python
from services.extraction.decision_atom_extractor import DecisionAtomExtractor
from services.ingestion.clause_segmentation import ClauseSegmentationService

# Initialize
extractor = DecisionAtomExtractor()
clause_service = ClauseSegmentationService()

# Extract clauses
clauses = clause_service.extract_clauses(document_content, document_id)

# Extract Decision Atoms (may return 0 - this is normal!)
decision_atoms = extractor.extract_from_document(
    document_content=document_content,
    clauses=clauses,
    document_id=document_id,
    matter_id=matter_id
)

# Handle results
if len(decision_atoms) == 0:
    print("No Decision Atoms found - this is normal for some documents")
else:
    print(f"Found {len(decision_atoms)} Decision Atoms")
    for atom in decision_atoms:
        print(f"  - {atom.name}: {atom.value}")
```

## Common Decision Atoms

The system looks for these common types, but extracts **ANY** that are found:

- `cap_percent`: Indemnification cap percentage
- `basket_type`: Basket type (first_dollar, deductible, tipping)
- `basket_amount`: Basket threshold amount
- `survival_general_months`: General representations survival period
- `survival_fundamental_months`: Fundamental representations survival period
- `escrow_percent`: Escrow holdback percentage
- `escrow_duration`: Escrow duration in months
- `governing_law`: Governing law jurisdiction
- `industry`: Industry type
- `notice_period`: Notice period for claims
- `de_minimis`: De minimis threshold amount
- `purchase_price`: Purchase price amount
- `deal_size`: Deal size category
- `dispute_resolution`: Dispute resolution method
- `knowledge_qualifier`: Knowledge qualifier type

**Plus any other legal terms found in the document!**

## Notes

- **Not all documents have all Decision Atoms** - this is expected and normal
- **The system is designed to be flexible** - it extracts what's present, not what's required
- **Empty results are not errors** - they indicate the document doesn't contain those specific Decision Atoms
- **Custom Decision Atom names are allowed** - the system is dynamic and can handle new types

