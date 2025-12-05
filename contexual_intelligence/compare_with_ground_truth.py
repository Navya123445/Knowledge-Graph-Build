"""
Compare extracted nodes/edges with ground truth CSV files
"""

import csv
from services.ontology.neo4j_client import Neo4jClient
from services.ontology.name_normalizer import NameNormalizer
from collections import defaultdict

print("\n" + "="*100)
print("COMPARING EXTRACTED RESULTS WITH GROUND TRUTH")
print("="*100)

# Load ground truth
print("\n[1] Loading ground truth from CSV files...")

ground_truth_nodes = {}
ground_truth_edges = []

# Load nodes CSV
with open('Zephyr_Ontology_Phase1(Nodes).csv', 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        node_id = row['Node_ID']
        node_label = row['Node_Label']
        node_type = row['Node_Type']
        ground_truth_nodes[node_id] = {
            'label': node_label,
            'type': node_type,
            'id': node_id,
            'importance': row.get('Critical_Importance', ''),
            'clause': row.get('Definition_Source_Clause', '')
        }

print(f"  Loaded {len(ground_truth_nodes)} ground truth nodes")

# Load edges CSV
with open('Zephyr_Ontology_Phase1(Edges).csv', 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        edge_id = row['Edge_ID']
        source = row['Source_Node']
        edge_type = row['Edge_Type']
        target = row['Target_Node']
        ground_truth_edges.append({
            'id': edge_id,
            'source': source,
            'type': edge_type,
            'target': target,
            'label': row.get('Edge_Label', '')
        })

print(f"  Loaded {len(ground_truth_edges)} ground truth edges")

# Connect to Neo4j
print("\n[2] Querying Neo4j for extracted nodes...")
client = Neo4jClient()
client.connect()

# Find latest Zephyr document
doc_query = """
MATCH (d:Document)
WHERE d.title CONTAINS 'Zephyr' OR d.matter_id CONTAINS 'zephyr'
RETURN d.id as doc_id, d.document_id, d.title, d.matter_id, d.created_at
ORDER BY d.created_at DESC
LIMIT 1
"""

docs = client.query(doc_query)
if not docs:
    print("  ERROR: No Zephyr document found")
    client.close()
    exit(1)

doc = docs[0]
doc_node_id = doc.get("doc_id")  # This is the UUID
doc_document_id = doc.get("document_id")  # This is doc_xxx (e.g., "doc_30ed018cd80e")
matter_id = doc.get("matter_id", "")

# If document_id is None, query the Document node directly to get it
if not doc_document_id:
    doc_detail_query = """
    MATCH (d:Document)
    WHERE d.id = $doc_node_id
    RETURN d.document_id as document_id, d.matter_id as matter_id
    LIMIT 1
    """
    doc_detail = client.query(doc_detail_query, {"doc_node_id": doc_node_id})
    if doc_detail:
        doc_document_id = doc_detail[0].get("document_id")
        if not matter_id:
            matter_id = doc_detail[0].get("matter_id", "")

# Use document_id (doc_xxx) for querying, not the UUID
# Parties and other nodes use document_id field which matches document.document_id
doc_id = doc_document_id or doc_node_id

print(f"  Document Node ID (UUID): {doc_node_id}")
print(f"  Document ID (doc_xxx): {doc_document_id}")
print(f"  Matter ID: {matter_id}")

# Get all nodes for this document
# Note: Document node has both id (UUID) and document_id (doc_xxx)
# Other nodes use document_id field which matches document.document_id
nodes_query = """
MATCH (n)
WHERE (n.document_id = $doc_id OR n.matter_id = $matter_id)
   AND NOT n:Document
RETURN labels(n)[0] as node_type, n.name, n.id, n.value, n.value_type
ORDER BY node_type, n.name
"""

extracted_nodes = client.query(nodes_query, {"doc_id": doc_id, "matter_id": matter_id})

print(f"  Found {len(extracted_nodes)} extracted nodes")

# Group by type
extracted_by_type = defaultdict(list)
for node in extracted_nodes:
    node_type = node.get("node_type", "Unknown")
    extracted_by_type[node_type].append(node)

# Compare with ground truth
print("\n[3] Comparing with ground truth...")
print("="*100)

# Ground truth node types
gt_node_types = defaultdict(list)
for node_id, node_data in ground_truth_nodes.items():
    node_type = node_data['type']
    gt_node_types[node_type].append(node_data)

print("\nNODE TYPE COMPARISON:")
print("-"*100)

for node_type in sorted(set(list(gt_node_types.keys()) + list(extracted_by_type.keys()))):
    gt_count = len(gt_node_types.get(node_type, []))
    extracted_count = len(extracted_by_type.get(node_type, []))
    
    # Special handling for ontology-level nodes
    if node_type == "Obligation (Ontology)":
        # Query for ontology-level obligations (PaymentObligation, TransferObligation)
        ontology_obl_query = """
        MATCH (obl:Obligation)
        WHERE (obl.document_id = $doc_id OR obl.matter_id = $matter_id)
          AND (
            obl.ontology_level = true
            OR (obl.name IN ['PaymentObligation', 'TransferObligation'] AND obl.ontology_level IS NOT NULL)
          )
        RETURN COUNT(obl) as count
        """
        ontology_obl_result = client.query(ontology_obl_query, {"doc_id": doc_id, "matter_id": matter_id})
        if ontology_obl_result:
            extracted_count = ontology_obl_result[0].get("count", 0)
    elif node_type == "ObligationSet (Ontology)":
        # Query for ontology-level obligation sets
        # Check for exact names: SellerObligations and BuyerObligations
        # Also check by name even if ontology_level not set (will be updated by obligation_set_creator)
        ontology_oblset_query = """
        MATCH (os:ObligationSet)
        WHERE (os.document_id = $doc_id OR os.matter_id = $matter_id)
          AND (
            (os.ontology_level = true)
            OR (os.name = 'SellerObligations')
            OR (os.name = 'BuyerObligations')
          )
        RETURN COUNT(DISTINCT os) as count
        """
        ontology_oblset_result = client.query(ontology_oblset_query, {"doc_id": doc_id, "matter_id": matter_id})
        if ontology_oblset_result:
            extracted_count = ontology_oblset_result[0].get("count", 0)
    
    diff = extracted_count - gt_count
    
    status = "✓" if abs(diff) <= 2 else "⚠" if diff > 0 else "✗"
    print(f"{status} {node_type:30s}: Ground Truth: {gt_count:3d} | Extracted: {extracted_count:3d} | Diff: {diff:+4d}")

# Check for specific critical nodes
print("\n[4] Checking critical nodes from ground truth...")
print("-"*100)

critical_nodes = {
    'PurchasePrice': 'EconomicTerm',
    'WorkingCapital': 'EconomicTerm',
    'NetDebt': 'EconomicTerm',
    'AdjustmentPrinciples': 'EconomicTerm',
    'Seller': 'Party',
    'Buyer': 'Party',
    'ZephyrEntity': 'LegalEntity',
    'Business': 'DefinedTerm',
    'EffectiveTime': 'DefinedTerm',
    'MaterialAdverseEffect': 'LegalConcept'
}

found_critical = {}
normalizer = NameNormalizer()

for node_label, expected_type in critical_nodes.items():
    # Check if node exists in extracted nodes using name normalization
    found = False
    best_match = None
    best_score = 0.0
    
    for node in extracted_by_type.get(expected_type, []):
        extracted_name = node.get("n.name", "")
        if not extracted_name:
            continue
        
        # Use name normalization for fuzzy matching
        is_match, score = normalizer.fuzzy_match(extracted_name, node_label)
        if is_match and score > best_score:
            best_score = score
            best_match = {
                'found': True,
                'name': extracted_name,
                'value': node.get("n.value"),
                'type': expected_type,
                'similarity': score
            }
            found = True
    
    if found and best_match:
        found_critical[node_label] = best_match
    else:
        found_critical[node_label] = {'found': False, 'type': expected_type}

print("\nCritical Nodes Status:")
for node_label, status in found_critical.items():
    if status['found']:
        value = status.get('value', 'N/A')
        print(f"  ✓ {node_label:25s} ({status['type']:15s}): Found as '{status['name']}' = {value}")
    else:
        print(f"  ✗ {node_label:25s} ({status['type']:15s}): NOT FOUND")

# Summary
print("\n" + "="*100)
print("SUMMARY")
print("="*100)

total_gt_nodes = len(ground_truth_nodes)
total_extracted = len(extracted_nodes)
total_gt_edges = len(ground_truth_edges)

# Get extracted edges
edges_query = """
MATCH (n)-[r]->(m)
WHERE (n.document_id = $doc_id OR n.matter_id = $matter_id)
  AND (m.document_id = $doc_id OR m.matter_id = $matter_id)
RETURN type(r) as edge_type, count(*) as count
ORDER BY count DESC
"""

extracted_edges = client.query(edges_query, {"doc_id": doc_id, "matter_id": matter_id})
total_extracted_edges = sum(e.get("count", 0) for e in extracted_edges)

print(f"\nGround Truth:")
print(f"  Nodes: {total_gt_nodes}")
print(f"  Edges: {total_gt_edges}")

print(f"\nExtracted:")
print(f"  Nodes: {total_extracted}")
print(f"  Edges: {total_extracted_edges}")

print(f"\nDifference:")
print(f"  Nodes: {total_extracted - total_gt_nodes:+d} ({((total_extracted/total_gt_nodes - 1)*100):+.1f}%)")
print(f"  Edges: {total_extracted_edges - total_gt_edges:+d} ({((total_extracted_edges/total_gt_edges - 1)*100):+.1f}%)")

critical_found = sum(1 for s in found_critical.values() if s.get('found', False))
critical_total = len(critical_nodes)
print(f"\nCritical Nodes: {critical_found}/{critical_total} found ({critical_found/critical_total*100:.1f}%)")

client.close()
print("\n" + "="*100)

