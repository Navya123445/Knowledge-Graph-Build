# Zephyr End-to-End Test Analysis

**Test Date:** 2025-12-05T23:46:55.122120
**Matter ID:** zephyr_e2e_test_001

---

## Test Summary

- **LOI Document:** C:\Users\Admin\Desktop\ontology_multi_tenant\test_docs\LOI - Zephyr.pdf
- **Ground Truth SPA:** C:\Users\Admin\Desktop\ontology_multi_tenant\test_docs\Zephyr - SPA.pdf
- **Generated Draft:** C:\Users\Admin\Desktop\ontology_multi_tenant\contexual_intelligence\output\zephyr_generated_draft_20251206_000215.txt

## Pipeline Stages

### Ingestion

- **status:** success
- **document_id:** doc_8cfe742dd3e6
- **title:** LOI - Zephyr.pdf

### Graph Building

- **nodes_created:** 40
- **edges_created:** 39
- **matter_id:** zephyr_e2e_test_001
- **document_id:** doc_8cfe742dd3e6
- **clauses_created:** 3
- **decision_atoms_created:** 23
- **obligations_created:** 5
- **legal_concepts_created:** 4
- **nodes_promoted_to_party:** 5
- **nodes_promoted_to_economic:** 8
- **nodes_promoted_to_event:** 4
- **total_promotions:** 17
- **contextual_concepts_created:** 0
- **contractual_objects_created:** 0
- **meta_concepts_created:** 3
- **obligation_ontology_created:** 7
- **obligation_sets_created:** 2
- **critical_nodes_extracted:** 2
- **party_relationships_created:** 34
- **party_to_obligation:** 15
- **party_to_economic:** 2
- **spa_relationships_created:** 40
- **obligated_to_created:** 16
- **backed_by_created:** 0
- **survives_until_created:** 0
- **ontology_obligations_created:** 2
- **ontology_obligations_linked:** 0
- **obligations_grouped:** 0
- **hybrid_nodes_created:** 63
- **hybrid_edges_created:** 12
- **validation_accuracy:** 0.0
- **total_nodes:** 103
- **total_edges:** 51

### Draft Generation

- **status:** success
- **draft_length:** 20891
- **atoms_used:** 0

## Decision Atoms Extracted

No Decision Atoms extracted.

## Generated Draft

**Length:** 20891 characters
**Decision Atoms Used:** 0

### Draft Text

```
## Indemnification

### 1. Definitions
For purposes of this Article:
1.1 “Affiliate” has the meaning set forth in the Agreement.
1.2 “Damages” or “Losses” means any and all losses, liabilities, damages, fines, penalties, judgments, awards, settlements, interest, Taxes, fees, costs and expenses (including reasonable attorneys’ fees and expenses and reasonable costs of investigation and enforcement), in each case net of (a) any amounts actually recovered under applicable insurance policies or from any other Person responsible for such Losses, and (b) any Tax benefits actually realized by the Indemnified Party arising from the facts or circumstances giving rise to the Losses in the taxable year such Losses are incurred or the following taxable year; provided, that “Losses” shall not include punitive, exemplary, special, incidental, multiple or consequential damages, lost profits, diminution in value or similar speculative damages, except to the extent (i) actually awarded to a third party in a Third-Party Claim, or (ii) such items are the reasonably foreseeable and direct result of a breach of covenant (and, in each case, not a multiple-based measure of damages).
1.3 “Fundamental Representations” means the representations and warranties set forth in [Organization and Good Standing], [Authorization; Enforceability], [Capitalization], [Title to the Shares], and [Brokers’ Fees].
1.4 “Tax Representations” means the representations and warranties set forth in [Taxes].
1.5 “Indemnified Party” means a Person entitled to indemnification under this Article, and “Indemnifying Party” means a Person obligated to indemnify under this Article.
1.6 “Third-Party Claim” means any claim, action, suit, proceeding, demand or assessment asserted or threatened in writing by a third party against an Indemnified Party.
1.7 “Purchase Price” has the meaning set forth in the Agreement.
1.8 “Pro Rata Percentage” means, with respect to each [Seller], the percentage equal to the quotient of (a) the
... (truncated)
```

## Comparison with Ground Truth

✅ Ground truth SPA available for comparison

- **Key Terms Coverage:** 100.0%
- **Key Terms Found:** indemnification, indemnify, indemnity, cap, basket, survival, representations, warranties, liability, damages

## Neo4j Visualization Queries

Use these queries in Neo4j Browser (http://localhost:7474) to visualize the graph:

### Query 1: Complete Matter Graph

**Description:** View entire matter with all documents, clauses, and Decision Atoms

```cypher
MATCH (m:Matter {matter_id: "zephyr_e2e_test_001", tenant_id: "test_tenant"})
OPTIONAL MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
OPTIONAL MATCH (c:Clause {document_id: d.document_id})
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN m, d, c, a
LIMIT 200
```

### Query 2: Decision Atoms Overview

**Description:** View all Decision Atoms extracted from LOI

```cypher
MATCH (m:Matter {matter_id: "zephyr_e2e_test_001", tenant_id: "test_tenant"})
MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
MATCH (c:Clause {document_id: d.document_id})
MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN a.name as name, a.value as value, a.value_type as value_type, a.confidence_score as confidence
ORDER BY a.name
```

### Query 3: Document and Clauses Structure

**Description:** View document structure with clauses

```cypher
MATCH (m:Matter {matter_id: "zephyr_e2e_test_001", tenant_id: "test_tenant"})
MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
MATCH (c:Clause {document_id: d.document_id})
RETURN d.title as document, c.clause_type as clause_type, c.title as clause_title, 
       COUNT { (c)-[:CLAUSE_HAS_DECISION_ATOM]->() } as atoms_count
ORDER BY document, clause_type
```

### Query 4: Decision Atoms by Type

**Description:** Group Decision Atoms by value type

```cypher
MATCH (m:Matter {matter_id: "zephyr_e2e_test_001", tenant_id: "test_tenant"})
MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
MATCH (c:Clause {document_id: d.document_id})
MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN a.value_type as type, count(*) as count, 
       collect(DISTINCT a.name)[0..5] as sample_names
ORDER BY count DESC
```

### Query 5: Clause to Decision Atom Relationships

**Description:** View which clauses contain which Decision Atoms

```cypher
MATCH (m:Matter {matter_id: "zephyr_e2e_test_001", tenant_id: "test_tenant"})
MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
MATCH (c:Clause {document_id: d.document_id})
MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN c.title as clause, c.clause_type as type, 
       collect({name: a.name, value: a.value}) as decision_atoms
ORDER BY clause
```

### Query 6: Graph Statistics

**Description:** Get counts of all node types in the graph

```cypher
MATCH (m:Matter {matter_id: "zephyr_e2e_test_001", tenant_id: "test_tenant"})
OPTIONAL MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
OPTIONAL MATCH (c:Clause {document_id: d.document_id})
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN 
  count(DISTINCT m) as matters,
  count(DISTINCT d) as documents,
  count(DISTINCT c) as clauses,
  count(DISTINCT a) as decision_atoms
```

### Query 7: Direct Decision Atoms Query (Alternative)

**Description:** Query Decision Atoms directly via clause_id property (simpler approach)

```cypher
MATCH (c:Clause {document_id: "doc_8cfe742dd3e6"})
MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN a.name as name, a.value as value, a.value_type as value_type, 
       a.confidence_score as confidence, c.title as clause_title
ORDER BY a.name
```

### Query 8: All Clauses with Decision Atom Counts

**Description:** View all clauses and count their Decision Atoms

```cypher
MATCH (c:Clause {document_id: "doc_8cfe742dd3e6"})
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN c.title as clause_title, c.clause_type as clause_type,
       count(a) as decision_atom_count,
       collect(a.name)[0..10] as sample_atoms
ORDER BY decision_atom_count DESC
```

## Complete Test Results (JSON)

```json
{
  "test_timestamp": "2025-12-05T23:46:55.122120",
  "matter_id": "zephyr_e2e_test_001",
  "tenant_id": "test_tenant",
  "stages": {
    "ingestion": {
      "status": "success",
      "document_id": "doc_8cfe742dd3e6",
      "title": "LOI - Zephyr.pdf"
    },
    "graph_building": {
      "nodes_created": 40,
      "edges_created": 39,
      "matter_id": "zephyr_e2e_test_001",
      "document_id": "doc_8cfe742dd3e6",
      "clauses_created": 3,
      "decision_atoms_created": 23,
      "obligations_created": 5,
      "legal_concepts_created": 4,
      "nodes_promoted_to_party": 5,
      "nodes_promoted_to_economic": 8,
      "nodes_promoted_to_event": 4,
      "total_promotions": 17,
      "contextual_concepts_created": 0,
      "contractual_objects_created": 0,
      "meta_concepts_created": 3,
      "obligation_ontology_created": 7,
      "obligation_sets_created": 2,
      "critical_nodes_extracted": 2,
      "party_relationships_created": 34,
      "party_to_obligation": 15,
      "party_to_economic": 2,
      "spa_relationships_created": 40,
      "obligated_to_created": 16,
      "backed_by_created": 0,
      "survives_until_created": 0,
      "ontology_obligations_created": 2,
      "ontology_obligations_linked": 0,
      "obligations_grouped": 0,
      "hybrid_nodes_created": 63,
      "hybrid_edges_created": 12,
      "validation_accuracy": 0.0,
      "total_nodes": 103,
      "total_edges": 51,
      "decision_atoms_list": []
    },
    "draft_generation": {
      "status": "success",
      "draft_length": 20891,
      "atoms_used": 0
    }
  },
  "decision_atoms": [],
  "draft_generated": {
    "draft_text": "## Indemnification\n\n### 1. Definitions\nFor purposes of this Article:\n1.1 \u201cAffiliate\u201d has the meaning set forth in the Agreement.\n1.2 \u201cDamages\u201d or \u201cLosses\u201d means any and all losses, liabilities, damages, fines, penalties, judgments, awards, settlements, interest, Taxes, fees, costs and expenses (including reasonable attorneys\u2019 fees and expenses and reasonable costs of investigation and enforcement), in each case net of (a) any amounts actually recovered under applicable insurance policies or from... (truncated)",
    "decision_atoms_used": [],
    "metadata": {
      "matter_id": "zephyr_e2e_test_001",
      "source_document_id": "doc_8cfe742dd3e6",
      "generated_at": "2025-12-06T00:02:15.683739",
      "decision_atom_count": 0,
      "draft_type": "indemnity_section",
      "trace_id": "trace_6d64625bc017",
      "policy_violations": [],
      "inconsistencies": [],
      "precedents_referenced": []
    }
  },
  "comparison": {
    "ground_truth_available": true,
    "comparison_method": "text_analysis",
    "findings": [],
    "ground_truth_path": "C:\\Users\\Admin\\Desktop\\ontology_multi_tenant\\test_docs\\Zephyr - SPA.pdf",
    "key_terms_found": [
      "indemnification",
      "indemnify",
      "indemnity",
      "cap",
      "basket",
      "survival",
      "representations",
      "warranties",
      "liability",
      "damages"
    ],
    "key_terms_coverage": 100.0
  },
  "neo4j_queries": [
    {
      "name": "Complete Matter Graph",
      "description": "View entire matter with all documents, clauses, and Decision Atoms",
      "query": "\nMATCH (m:Matter {matter_id: \"zephyr_e2e_test_001\", tenant_id: \"test_tenant\"})\nOPTIONAL MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)\nOPTIONAL MATCH (c:Clause {document_id: d.document_id})\nOPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)\nRETURN m, d, c, a\nLIMIT 200\n"
    },
    {
      "name": "Decision Atoms Overview",
      "description": "View all Decision Atoms extracted from LOI",
      "query": "\nMATCH (m:Matter {matter_id: \"zephyr_e2e_test_001\", tenant_id: \"test_tenant\"})\nMATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)\nMATCH (c:Clause {document_id: d.document_id})\nMATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)\nRETURN a.name as name, a.value as value, a.value_type as value_type, a.confidence_score as confidence\nORDER BY a.name\n"
    },
    {
      "name": "Document and Clauses Structure",
      "description": "View document structure with clauses",
      "query": "\nMATCH (m:Matter {matter_id: \"zephyr_e2e_test_001\", tenant_id: \"test_tenant\"})\nMATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)\nMATCH (c:Clause {document_id: d.document_id})\nRETURN d.title as document, c.clause_type as clause_type, c.title as clause_title, \n       COUNT { (c)-[:CLAUSE_HAS_DECISION_ATOM]->() } as atoms_count\nORDER BY document, clause_type\n"
    },
    {
      "name": "Decision Atoms by Type",
      "description": "Group Decision Atoms by value type",
      "query": "\nMATCH (m:Matter {matter_id: \"zephyr_e2e_test_001\", tenant_id: \"test_tenant\"})\nMATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)\nMATCH (c:Clause {document_id: d.document_id})\nMATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)\nRETURN a.value_type as type, count(*) as count, \n       collect(DISTINCT a.name)[0..5] as sample_names\nORDER BY count DESC\n"
    },
    {
      "name": "Clause to Decision Atom Relationships",
      "description": "View which clauses contain which Decision Atoms",
      "query": "\nMATCH (m:Matter {matter_id: \"zephyr_e2e_test_001\", tenant_id: \"test_tenant\"})\nMATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)\nMATCH (c:Clause {document_id: d.document_id})\nMATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)\nRETURN c.title as clause, c.clause_type as type, \n       collect({name: a.name, value: a.value}) as decision_atoms\nORDER BY clause\n"
    },
    {
      "name": "Graph Statistics",
      "description": "Get counts of all node types in the graph",
      "query": "\nMATCH (m:Matter {matter_id: \"zephyr_e2e_test_001\", tenant_id: \"test_tenant\"})\nOPTIONAL MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)\nOPTIONAL MATCH (c:Clause {document_id: d.document_id})\nOPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)\nRETURN \n  count(DISTINCT m) as matters,\n  count(DISTINCT d) as documents,\n  count(DISTINCT c) as clauses,\n  count(DISTINCT a) as decision_atoms\n"
    }
  ]
}
```
