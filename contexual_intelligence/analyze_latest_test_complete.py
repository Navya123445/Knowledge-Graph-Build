"""
Complete analysis of the latest Zephyr SPA test results
"""

from services.ontology.neo4j_client import Neo4jClient
from datetime import datetime
import json

client = Neo4jClient()
client.connect()

print("\n" + "="*100)
print("COMPLETE ANALYSIS - LATEST ZEPHYR SPA TEST RESULTS")
print("="*100)
print(f"Analysis Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

try:
    # Find latest document
    doc_query = """
    MATCH (d:Document)
    WHERE d.matter_id CONTAINS 'zephyr' OR d.title CONTAINS 'Zephyr'
    RETURN d.id as document_id, d.title, d.matter_id, d.created_at
    ORDER BY d.created_at DESC
    LIMIT 1
    """
    
    doc_result = client.query(doc_query)
    
    if not doc_result:
        print("[ERROR] No document found in database")
        client.close()
        exit(1)
    
    doc_id = doc_result[0].get("document_id") or doc_result[0].get("d.id")
    matter_id = doc_result[0].get("d.matter_id", "unknown")
    title = doc_result[0].get("d.title", "Unknown")
    created_at = doc_result[0].get("d.created_at", "Unknown")
    
    print(f"[DOCUMENT INFORMATION]")
    print(f"   Document ID: {doc_id}")
    print(f"   Matter ID: {matter_id}")
    print(f"   Title: {title}")
    print(f"   Created: {created_at}\n")
    
    # Overall statistics
    stats_query = """
    MATCH (n)
    WHERE n.document_id = $doc_id OR n.matter_id = $matter_id
    RETURN labels(n)[0] as node_type, count(*) as count
    ORDER BY count DESC
    """
    
    stats = client.query(stats_query, {"doc_id": doc_id, "matter_id": matter_id})
    total_nodes = sum(r["count"] for r in stats)
    
    rel_query = """
    MATCH (n)-[r]->(m)
    WHERE (n.document_id = $doc_id OR n.matter_id = $matter_id)
       AND (m.document_id = $doc_id OR m.matter_id = $matter_id)
    RETURN count(*) as total
    """
    
    rel_result = client.query(rel_query, {"doc_id": doc_id, "matter_id": matter_id})
    total_rels = rel_result[0]["total"] if rel_result else 0
    
    print("="*100)
    print("OVERALL STATISTICS")
    print("="*100)
    print(f"Total Nodes: {total_nodes}")
    print(f"Total Relationships: {total_rels}\n")
    
    print("Node Type Breakdown:")
    for stat in stats:
        node_type = stat.get("node_type", "Unknown")
        count = stat.get("count", 0)
        percentage = (count / total_nodes * 100) if total_nodes > 0 else 0
        print(f"  {node_type:30s}: {count:4d} ({percentage:5.1f}%)")
    
    # Economic Terms Analysis
    print("\n" + "="*100)
    print("ECONOMIC TERMS (DECISION ATOMS) - DETAILED ANALYSIS")
    print("="*100)
    
    et_query = """
    MATCH (et:EconomicTerm)
    WHERE et.document_id = $doc_id OR et.matter_id = $matter_id
    RETURN et.name, et.value, et.value_type, et.currency, et.unit, et.definition
    ORDER BY 
      CASE 
        WHEN toLower(et.name) CONTAINS 'purchase' AND toLower(et.name) CONTAINS 'price' THEN 1
        WHEN toLower(et.name) CONTAINS 'working capital' THEN 2
        WHEN toLower(et.name) CONTAINS 'net debt' THEN 3
        WHEN toLower(et.name) CONTAINS 'adjustment' THEN 4
        ELSE 5
      END,
      et.name
    """
    
    economic_terms = client.query(et_query, {"doc_id": doc_id, "matter_id": matter_id})
    
    total_terms = len(economic_terms)
    with_values = [t for t in economic_terms if t.get("et.value") is not None]
    without_values = [t for t in economic_terms if t.get("et.value") is None]
    
    print(f"\nTotal Economic Terms Found: {total_terms}")
    print(f"✓ Terms WITH extracted values: {len(with_values)}")
    print(f"✗ Terms WITHOUT values: {len(without_values)}")
    
    # Critical decision atoms
    critical_names = ['purchase price', 'working capital', 'net debt', 'adjustment principle']
    critical_terms = []
    for term in economic_terms:
        name_lower = term.get("et.name", "").lower()
        if any(cn in name_lower for cn in critical_names):
            critical_terms.append(term)
    
    critical_with_values = [t for t in critical_terms if t.get("et.value") is not None]
    
    print(f"⭐ Critical decision atoms: {len(critical_terms)}")
    print(f"   - With values: {len(critical_with_values)}")
    
    if critical_terms:
        print("\n" + "-"*100)
        print("CRITICAL DECISION ATOMS - DETAILED")
        print("-"*100)
        
        for i, term in enumerate(critical_terms, 1):
            name = term.get("et.name", "N/A")
            value = term.get("et.value")
            value_type = term.get("et.value_type")
            currency = term.get("et.currency")
            unit = term.get("et.unit")
            
            if value is not None:
                value_str = str(value)
                if currency:
                    value_str = f"{currency} {value_str}"
                if unit and unit != currency:
                    value_str += f" ({unit})"
                print(f"{i}. {name}")
                print(f"   [OK] Value: {value_str}")
                print(f"   Type: {value_type}")
            else:
                print(f"{i}. {name}")
                print(f"   [MISSING] Value: None")
                print(f"   Type: {value_type or 'None'}")
            print()
    
    # All Economic Terms
    if economic_terms:
        print("\n" + "-"*100)
        print("ALL ECONOMIC TERMS - COMPLETE LIST")
        print("-"*100)
        
        for i, term in enumerate(economic_terms, 1):
            name = term.get("et.name", "N/A")
            value = term.get("et.value")
            value_type = term.get("et.value_type")
            currency = term.get("et.currency")
            
            is_critical = any(cn in name.lower() for cn in critical_names)
            marker = "[*]" if is_critical else "   "
            
            if value is not None:
                value_str = str(value)
                if currency:
                    value_str = f"{currency} {value_str}"
                print(f"{marker} {i:3d}. {name:50s} = {value_str[:50]:50s} [{value_type}]")
            else:
                print(f"{marker} {i:3d}. {name:50s} = None{'':45s} [{value_type or 'None'}]")
    
    # Decision Atoms Analysis
    print("\n" + "="*100)
    print("DECISION ATOMS (LLM-EXTRACTED) - ANALYSIS")
    print("="*100)
    
    da_query = """
    MATCH (da:DecisionAtom)
    WHERE da.document_id = $doc_id OR da.matter_id = $matter_id
    RETURN da.name, da.value, da.value_type, da.confidence_score
    ORDER BY da.name
    """
    
    decision_atoms = client.query(da_query, {"doc_id": doc_id, "matter_id": matter_id})
    
    da_total = len(decision_atoms)
    da_with_values = [da for da in decision_atoms if da.get("da.value") is not None]
    
    print(f"\nTotal Decision Atoms: {da_total}")
    print(f"With Values: {len(da_with_values)} ({len(da_with_values)/da_total*100:.1f}%)" if da_total > 0 else "With Values: 0")
    print(f"Without Values: {da_total - len(da_with_values)}")
    
    if decision_atoms:
        print("\nDecision Atoms List:")
        for i, da in enumerate(decision_atoms[:20], 1):  # First 20
            name = da.get("da.name", "N/A")
            value = da.get("da.value")
            value_type = da.get("da.value_type")
            confidence = da.get("da.confidence_score", 0)
            
            if value is not None:
                print(f"  {i:3d}. {name:30s} = {str(value)[:30]:30s} [{value_type}] (conf: {confidence:.2f})")
            else:
                print(f"  {i:3d}. {name:30s} = None{'':25s} [{value_type or 'None'}] (conf: {confidence:.2f})")
        
        if len(decision_atoms) > 20:
            print(f"  ... and {len(decision_atoms) - 20} more")
    
    # Summary
    print("\n" + "="*100)
    print("SUMMARY")
    print("="*100)
    print(f"Total Nodes: {total_nodes}")
    print(f"Total Relationships: {total_rels}")
    print(f"Economic Terms (Decision Atoms): {total_terms}")
    print(f"  - With values: {len(with_values)} ({len(with_values)/total_terms*100:.1f}%)" if total_terms > 0 else "  - With values: 0")
    print(f"  - Without values: {len(without_values)}")
    print(f"Critical Decision Atoms: {len(critical_terms)}")
    print(f"  - With values: {len(critical_with_values)} ({len(critical_with_values)/len(critical_terms)*100:.1f}%)" if critical_terms else "  - With values: 0")
    print(f"Decision Atoms (LLM): {da_total}")
    print(f"  - With values: {len(da_with_values)} ({len(da_with_values)/da_total*100:.1f}%)" if da_total > 0 else "  - With values: 0")
    
    # Save detailed results
    results = {
        "analysis_date": datetime.now().isoformat(),
        "document_id": doc_id,
        "matter_id": matter_id,
        "statistics": {
            "total_nodes": total_nodes,
            "total_relationships": total_rels,
            "economic_terms_total": total_terms,
            "economic_terms_with_values": len(with_values),
            "value_extraction_rate": len(with_values)/total_terms*100 if total_terms > 0 else 0,
            "critical_atoms_found": len(critical_terms),
            "critical_atoms_with_values": len(critical_with_values),
            "critical_value_rate": len(critical_with_values)/len(critical_terms)*100 if critical_terms else 0,
            "decision_atoms_total": da_total,
            "decision_atoms_with_values": len(da_with_values),
            "decision_atoms_value_rate": len(da_with_values)/da_total*100 if da_total > 0 else 0
        },
        "economic_terms": [
            {
                "name": t.get("et.name"),
                "value": t.get("et.value"),
                "value_type": t.get("et.value_type"),
                "currency": t.get("et.currency"),
                "unit": t.get("et.unit")
            }
            for t in economic_terms
        ],
        "critical_decision_atoms": [
            {
                "name": t.get("et.name"),
                "value": t.get("et.value"),
                "value_type": t.get("et.value_type"),
                "currency": t.get("et.currency"),
                "unit": t.get("et.unit")
            }
            for t in critical_terms
        ],
        "decision_atoms": [
            {
                "name": da.get("da.name"),
                "value": da.get("da.value"),
                "value_type": da.get("da.value_type"),
                "confidence": da.get("da.confidence_score")
            }
            for da in decision_atoms
        ]
    }
    
    output_file = f"latest_test_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, default=str)
    
    print(f"\n[INFO] Detailed results saved to: {output_file}")
    
except Exception as e:
    print(f"[ERROR] Error analyzing test results: {e}")
    import traceback
    traceback.print_exc()
finally:
    client.close()

