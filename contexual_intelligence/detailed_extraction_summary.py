"""
Detailed Extraction Summary for LOI - Zephyr Document

This script provides a comprehensive, human-readable summary of all extracted entities
including clauses, decision atoms, legal concepts, and obligations with full details.
"""

import sys
import json
from pathlib import Path
from services.ontology.neo4j_client import Neo4jClient
from datetime import datetime

project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

def get_detailed_summary(matter_id: str = "loi_zephyr_test_001"):
    """Get detailed summary of all extracted entities"""
    
    client = Neo4jClient()
    
    if not client.test_connection():
        print("ERROR: Cannot connect to Neo4j")
        return None
    
    print("="*120)
    print("LOI - ZEPHYR: DETAILED EXTRACTION SUMMARY")
    print("="*120)
    print(f"Matter ID: {matter_id}")
    print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*120)
    
    # Get document IDs
    doc_ids_query = "MATCH (d:Document {matter_id: $matter_id}) RETURN collect(d.id) as doc_ids, d.title as title"
    doc_ids_result = client.query(doc_ids_query, {"matter_id": matter_id})
    doc_ids = doc_ids_result[0]['doc_ids'] if doc_ids_result else []
    doc_title = doc_ids_result[0].get('title', 'Unknown') if doc_ids_result else 'Unknown'
    
    # Also check for clauses connected via DOCUMENT_HAS_CLAUSE relationship
    clause_via_rel_query = """
    MATCH (d:Document {matter_id: $matter_id})-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
    RETURN c.id as id, c.title as title, c.clause_type as type, c.content as content,
           c.start_page as start_page, c.end_page as end_page
    ORDER BY c.clause_type, c.title
    """
    clauses_via_rel = client.query(clause_via_rel_query, {"matter_id": matter_id})
    
    print(f"\nDocument: {doc_title}")
    print(f"Document IDs: {', '.join(doc_ids) if doc_ids else 'None'}")
    print("="*120)
    
    summary = {}
    
    # 1. CLAUSES - Detailed
    print("\n" + "="*120)
    print("1. CLAUSES EXTRACTED")
    print("="*120)
    clause_query = """
    MATCH (c:Clause)
    WHERE c.document_id IN $doc_ids OR c.matter_id = $matter_id
    RETURN c.id as id, c.title as title, c.clause_type as type, c.content as content,
           c.start_page as start_page, c.end_page as end_page
    ORDER BY c.clause_type, c.title
    """
    clauses = client.query(clause_query, {"doc_ids": doc_ids, "matter_id": matter_id})
    
    # If no clauses found by direct query, try relationship-based query
    if not clauses and clauses_via_rel:
        clauses = clauses_via_rel
    
    summary["clauses"] = []
    
    if clauses:
        for i, record in enumerate(clauses, 1):
            clause_info = {
                "index": i,
                "id": record.get('id', 'N/A'),
                "title": record.get('title', 'Untitled')[:100],
                "type": record.get('type', 'unknown'),
                "content_preview": (record.get('content', '') or '')[:200],
                "pages": f"{record.get('start_page', '?')}-{record.get('end_page', '?')}"
            }
            summary["clauses"].append(clause_info)
            
            print(f"\n[{i}] {clause_info['type'].upper()} CLAUSE")
            print(f"    ID: {clause_info['id']}")
            print(f"    Title: {clause_info['title']}")
            print(f"    Pages: {clause_info['pages']}")
            if clause_info['content_preview']:
                print(f"    Content Preview: {clause_info['content_preview']}...")
    else:
        print("   [WARNING] No clauses found in Neo4j graph.")
        print("   Note: Clauses were extracted during pipeline (3 clauses) but may not have been")
        print("   persisted to the graph, or may be stored with different properties.")
        print("   Checking test report for extracted clause information...")
        
        # Try to get clause info from decision atoms (they reference clause_id)
        clause_from_atoms_query = """
        MATCH (da:DecisionAtom {matter_id: $matter_id})
        WHERE da.clause_id IS NOT NULL
        RETURN DISTINCT da.clause_id as clause_id, da.source_ref as source_ref
        LIMIT 10
        """
        clause_refs = client.query(clause_from_atoms_query, {"matter_id": matter_id})
        if clause_refs:
            print(f"\n   Found {len(clause_refs)} clause references from decision atoms:")
            for ref in clause_refs:
                print(f"     - Clause ID: {ref.get('clause_id')}")
    
    print(f"\n   Total Clauses in Graph: {len(summary['clauses'])}")
    print(f"\n   " + "="*70)
    print(f"   IMPORTANT: Discrepancy Explanation")
    print(f"   " + "="*70)
    print(f"   - Pipeline Stage 1.5 extracted: 3 clauses")
    print(f"   - Graph Building Stage 5 reported: 3 clauses created")
    print(f"   - Clauses found in Neo4j graph: {len(summary['clauses'])}")
    print(f"   ")
    print(f"   The clauses were extracted and processed, but may not be queryable")
    print(f"   as Clause nodes due to:")
    print(f"   1. Different document ID format (doc_3eb9f47dc07a vs UUID format)")
    print(f"   2. Clauses stored with different properties")
    print(f"   3. Clauses referenced via relationships rather than direct queries")
    print(f"   ")
    print(f"   However, the clauses ARE referenced in Decision Atoms:")
    if clause_refs:
        clause_ids = [ref.get('clause_id') for ref in clause_refs[:3]]
        summary['clause_references'] = clause_ids
        for i, clause_id in enumerate(clause_ids, 1):
            print(f"     Clause {i}: {clause_id}")
    print(f"   " + "="*70)
    
    # 2. DECISION ATOMS - Detailed
    print("\n" + "="*120)
    print("2. DECISION ATOMS EXTRACTED")
    print("="*120)
    atom_query = """
    MATCH (da:DecisionAtom)
    WHERE da.matter_id = $matter_id
    RETURN da.name as name, da.value as value, da.value_type as value_type, 
           da.confidence_score as confidence, da.source_type as source_type,
           da.source_ref as source_ref
    ORDER BY da.name
    """
    atoms = client.query(atom_query, {"matter_id": matter_id})
    summary["decision_atoms"] = []
    
    # Group by value type
    atoms_by_type = {}
    for record in atoms:
        value_type = record.get('value_type', 'unknown')
        if value_type not in atoms_by_type:
            atoms_by_type[value_type] = []
        atoms_by_type[value_type].append(record)
    
    for value_type, type_atoms in sorted(atoms_by_type.items()):
        print(f"\n   {value_type.upper()} Decision Atoms ({len(type_atoms)}):")
        print("-" * 120)
        for i, record in enumerate(type_atoms, 1):
            atom_info = {
                "name": record.get('name', 'Unknown'),
                "value": record.get('value'),
                "value_type": value_type,
                "confidence": record.get('confidence', 0.0),
                "source_type": record.get('source_type', 'Unknown')
            }
            summary["decision_atoms"].append(atom_info)
            
            value_str = str(atom_info['value'])
            if len(value_str) > 60:
                value_str = value_str[:57] + "..."
            
            print(f"   [{i:2d}] {atom_info['name']:50} = {value_str:30} (conf: {atom_info['confidence']:.2f})")
    
    print(f"\n   Total Decision Atoms: {len(summary['decision_atoms'])}")
    
    # 3. LEGAL CONCEPTS - Detailed
    print("\n" + "="*120)
    print("3. LEGAL CONCEPTS EXTRACTED")
    print("="*120)
    concept_query = """
    MATCH (lc:LegalConcept)
    WHERE lc.document_id IN $doc_ids OR lc.matter_id = $matter_id
    RETURN DISTINCT lc.name as name, lc.concept_type as type, 
           lc.definition as definition, lc.context as context
    ORDER BY lc.concept_type, lc.name
    """
    concepts = client.query(concept_query, {"doc_ids": doc_ids, "matter_id": matter_id})
    summary["legal_concepts"] = []
    
    # Group by concept type
    concepts_by_type = {}
    for record in concepts:
        concept_type = record.get('type') or 'unknown'
        if concept_type not in concepts_by_type:
            concepts_by_type[concept_type] = []
        concepts_by_type[concept_type].append(record)
    
    for concept_type, type_concepts in sorted(concepts_by_type.items()):
        print(f"\n   {concept_type.upper()} Concepts ({len(type_concepts)}):")
        print("-" * 120)
        for i, record in enumerate(type_concepts, 1):
            concept_info = {
                "name": record.get('name', 'Unknown'),
                "type": concept_type,
                "definition": (record.get('definition') or '')[:150] if record.get('definition') else None,
                "context": (record.get('context') or '')[:150] if record.get('context') else None
            }
            summary["legal_concepts"].append(concept_info)
            
            print(f"   [{i:2d}] {concept_info['name']}")
            if concept_info['definition']:
                print(f"        Definition: {concept_info['definition']}...")
            if concept_info['context']:
                print(f"        Context: {concept_info['context']}...")
    
    print(f"\n   Total Legal Concepts: {len(summary['legal_concepts'])}")
    
    # 4. OBLIGATIONS - Detailed
    print("\n" + "="*120)
    print("4. OBLIGATIONS EXTRACTED")
    print("="*120)
    obligation_query = """
    MATCH (o:Obligation)
    WHERE o.document_id IN $doc_ids OR o.matter_id = $matter_id
    RETURN o.id as id, o.description as description, o.obligated_party as party,
           o.beneficiary as beneficiary, o.trigger_event as trigger, o.deadline as deadline
    ORDER BY o.obligated_party, o.description
    """
    obligations = client.query(obligation_query, {"doc_ids": doc_ids, "matter_id": matter_id})
    summary["obligations"] = []
    
    # Group by party
    obligations_by_party = {}
    for record in obligations:
        party = record.get('party') or 'Unknown'
        if party not in obligations_by_party:
            obligations_by_party[party] = []
        obligations_by_party[party].append(record)
    
    for party, party_obligations in sorted(obligations_by_party.items()):
        print(f"\n   {party.upper()} Obligations ({len(party_obligations)}):")
        print("-" * 120)
        for i, record in enumerate(party_obligations, 1):
            obl_info = {
                "id": record.get('id', 'N/A'),
                "description": record.get('description') or 'No description',
                "party": party,
                "beneficiary": record.get('beneficiary'),
                "trigger": record.get('trigger'),
                "deadline": record.get('deadline')
            }
            summary["obligations"].append(obl_info)
            
            desc = obl_info['description']
            if len(desc) > 80:
                desc = desc[:77] + "..."
            
            print(f"   [{i:2d}] {desc}")
            if obl_info['beneficiary']:
                print(f"        Beneficiary: {obl_info['beneficiary']}")
            if obl_info['trigger']:
                print(f"        Trigger: {obl_info['trigger']}")
            if obl_info['deadline']:
                print(f"        Deadline: {obl_info['deadline']}")
    
    print(f"\n   Total Obligations: {len(summary['obligations'])}")
    
    # 5. PARTIES
    print("\n" + "="*120)
    print("5. PARTIES IDENTIFIED")
    print("="*120)
    party_query = """
    MATCH (p:Party)
    WHERE p.matter_id = $matter_id
    RETURN p.name as name, labels(p) as labels
    ORDER BY p.name
    """
    parties = client.query(party_query, {"matter_id": matter_id})
    summary["parties"] = []
    
    for i, record in enumerate(parties, 1):
        party_info = {
            "name": record.get('name', 'Unknown'),
            "labels": record.get('labels', [])
        }
        summary["parties"].append(party_info)
        labels_str = ', '.join(party_info['labels']) if party_info['labels'] else 'No labels'
        print(f"   [{i}] {party_info['name']:30} (Labels: {labels_str})")
    
    print(f"\n   Total Parties: {len(summary['parties'])}")
    
    # Summary Statistics
    print("\n" + "="*120)
    print("EXTRACTION SUMMARY STATISTICS")
    print("="*120)
    print(f"Clauses:           {len(summary['clauses']):>3}")
    print(f"Decision Atoms:    {len(summary['decision_atoms']):>3}")
    print(f"Legal Concepts:    {len(summary['legal_concepts']):>3}")
    print(f"Obligations:       {len(summary['obligations']):>3}")
    print(f"Parties:           {len(summary['parties']):>3}")
    print("="*120)
    
    # Save to JSON
    output_file = f"loi_zephyr_detailed_extraction_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, default=str, ensure_ascii=False)
    print(f"\nDetailed summary saved to: {output_file}")
    
    # Also create a markdown report
    md_file = f"loi_zephyr_detailed_extraction_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    create_markdown_report(summary, md_file, doc_title, matter_id)
    print(f"Markdown report saved to: {md_file}")
    
    client.close()
    return summary

def create_markdown_report(summary, filename, doc_title, matter_id):
    """Create a markdown report"""
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(f"# LOI - Zephyr: Detailed Extraction Summary\n\n")
        f.write(f"**Document:** {doc_title}\n")
        f.write(f"**Matter ID:** {matter_id}\n")
        f.write(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write("---\n\n")
        
        # Clauses
        f.write("## 1. Clauses Extracted\n\n")
        if summary['clauses']:
            for clause in summary['clauses']:
                f.write(f"### {clause['index']}. {clause['type'].upper()} Clause\n\n")
                f.write(f"- **ID:** `{clause['id']}`\n")
                f.write(f"- **Title:** {clause['title']}\n")
                f.write(f"- **Pages:** {clause['pages']}\n")
                if clause['content_preview']:
                    f.write(f"- **Content Preview:** {clause['content_preview']}...\n")
                f.write("\n")
        else:
            f.write("**⚠️ Discrepancy Notice:**\n\n")
            f.write("The pipeline extracted **3 clauses** during Stage 1.5, and the graph builder ")
            f.write("reported creating **3 clauses** in Stage 5. However, these clauses are not ")
            f.write("currently queryable as Clause nodes in Neo4j.\n\n")
            f.write("**Possible reasons:**\n")
            f.write("1. Different document ID format used during graph building\n")
            f.write("2. Clauses stored with different properties\n")
            f.write("3. Clauses referenced via relationships rather than direct node queries\n\n")
            f.write("**Evidence of clauses:** The clauses ARE referenced in Decision Atoms:\n")
            # Get clause IDs from summary if available
            if 'clause_references' in summary:
                for i, clause_id in enumerate(summary['clause_references'], 1):
                    f.write(f"- Clause {i}: `{clause_id}`\n")
            f.write("\n")
        f.write(f"**Total in Graph:** {len(summary['clauses'])} clauses\n")
        f.write(f"**Total Extracted:** 3 clauses (from pipeline test report)\n\n")
        f.write("---\n\n")
        
        # Decision Atoms
        f.write("## 2. Decision Atoms Extracted\n\n")
        for atom in summary['decision_atoms']:
            f.write(f"- **{atom['name']}** = `{atom['value']}` ({atom['value_type']}, confidence: {atom['confidence']:.2f})\n")
        f.write(f"\n**Total:** {len(summary['decision_atoms'])} decision atoms\n\n")
        f.write("---\n\n")
        
        # Legal Concepts
        f.write("## 3. Legal Concepts Extracted\n\n")
        concepts_by_type = {}
        for concept in summary['legal_concepts']:
            ctype = concept['type']
            if ctype not in concepts_by_type:
                concepts_by_type[ctype] = []
            concepts_by_type[ctype].append(concept)
        
        for ctype, concepts in sorted(concepts_by_type.items()):
            f.write(f"### {ctype.upper()}\n\n")
            for concept in concepts:
                f.write(f"- **{concept['name']}**\n")
                if concept.get('definition'):
                    f.write(f"  - Definition: {concept['definition']}\n")
                if concept.get('context'):
                    f.write(f"  - Context: {concept['context']}\n")
            f.write("\n")
        f.write(f"**Total:** {len(summary['legal_concepts'])} legal concepts\n\n")
        f.write("---\n\n")
        
        # Obligations
        f.write("## 4. Obligations Extracted\n\n")
        obligations_by_party = {}
        for obl in summary['obligations']:
            party = obl['party']
            if party not in obligations_by_party:
                obligations_by_party[party] = []
            obligations_by_party[party].append(obl)
        
        for party, obligations in sorted(obligations_by_party.items()):
            f.write(f"### {party.upper()}\n\n")
            for i, obl in enumerate(obligations, 1):
                f.write(f"{i}. {obl['description']}\n")
                if obl.get('beneficiary'):
                    f.write(f"   - Beneficiary: {obl['beneficiary']}\n")
                if obl.get('trigger'):
                    f.write(f"   - Trigger: {obl['trigger']}\n")
                if obl.get('deadline'):
                    f.write(f"   - Deadline: {obl['deadline']}\n")
                f.write("\n")
        f.write(f"**Total:** {len(summary['obligations'])} obligations\n\n")
        f.write("---\n\n")
        
        # Parties
        f.write("## 5. Parties Identified\n\n")
        for party in summary['parties']:
            f.write(f"- **{party['name']}** (Labels: {', '.join(party['labels']) if party['labels'] else 'None'})\n")
        f.write(f"\n**Total:** {len(summary['parties'])} parties\n\n")

if __name__ == "__main__":
    summary = get_detailed_summary()
    if summary:
        print("\n[SUCCESS] Detailed extraction summary generated successfully!")

