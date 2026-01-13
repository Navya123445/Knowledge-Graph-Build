"""
SPA MVP Verification Script

Verifies that all MVP nodes and edges from core_SPA.pdf are present in the graph
created from any SPA document ingestion.

MVP Node Types:
- Matter, Document, Clause, Party, ConditionPrecedent, ApprovalConsent (optional),
  EconomicTerm, IndemnityTerm (optional), RepresentationWarrantyCategory, 
  Covenant (optional), DefinedTerm, DecisionAtom, TimePeriod/SurvivalPeriod, Evidence

MVP Edge Types:
- MATTER_HAS_DOCUMENT, DOCUMENT_HAS_CLAUSE, CLAUSE_HAS_DECISION_ATOM,
  CLAUSE_DEFINES_TERM, TERM_REFERENCED_IN_CLAUSE (optional),
  DOCUMENT_HAS_PARTY/PARTY_TO, CP_REQUIRED_FOR/DOCUMENT_HAS_CP,
  REP_CATEGORY_SURVIVES_UNTIL, ECONOMIC_TERM_CALCULATED_FROM, SUPPORTED_BY
"""

import sys
from pathlib import Path
from typing import Dict, List, Any, Optional
import json
from datetime import datetime

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root / "contexual_intelligence"))

from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# MVP Node Types Mapping (from PDF to actual schema)
MVP_NODE_TYPES = {
    "Matter": NodeType.MATTER,
    "Document": NodeType.DOCUMENT,
    "Clause": NodeType.CLAUSE,
    "Party": NodeType.PARTY,
    "ConditionPrecedent": NodeType.CONDITION_PRECEDENT,
    "ApprovalConsent": NodeType.APPROVAL_CONSENT,  # Optional
    "EconomicTerm": NodeType.ECONOMIC_TERM,
    "IndemnityTerm": NodeType.INDEMNITY,  # Optional - using Indemnity node type
    "RepresentationWarrantyCategory": NodeType.REPRESENTATIONS_WARRANTIES,  # SPA module node
    "Covenant": NodeType.COVENANT,  # Optional
    "DefinedTerm": NodeType.DEFINED_TERM,
    "DecisionAtom": NodeType.DECISION_ATOM,
    "TimePeriod": NodeType.TIMING_CONCEPT,  # Using TimingConcept
    "SurvivalPeriod": NodeType.SURVIVAL_PERIOD,  # SPA module node
    "Evidence": NodeType.EVIDENCE,
}

# Optional node types (not required but nice to have)
OPTIONAL_NODE_TYPES = {
    "ApprovalConsent": NodeType.APPROVAL_CONSENT,
    "IndemnityTerm": NodeType.INDEMNITY,
    "Covenant": NodeType.COVENANT,
}

# MVP Edge Types Mapping (from PDF to actual schema)
MVP_EDGE_TYPES = {
    "MATTER_HAS_DOCUMENT": EdgeType.MATTER_HAS_DOCUMENT,
    "DOCUMENT_HAS_CLAUSE": EdgeType.DOCUMENT_HAS_CLAUSE,
    "CLAUSE_HAS_DECISION_ATOM": EdgeType.CLAUSE_HAS_DECISION_ATOM,
    "CLAUSE_DEFINES_TERM": EdgeType.CLAUSE_DEFINES_TERM,
    "TERM_REFERENCED_IN_CLAUSE": EdgeType.TERM_REFERENCED_IN_CLAUSE,  # Optional
    "DOCUMENT_HAS_PARTY": EdgeType.HAS_PARTY,  # Using HAS_PARTY
    "PARTY_TO": EdgeType.PARTY_TO,
    "CP_REQUIRED_FOR": EdgeType.REQUIRED_FOR,  # ConditionPrecedent → EventConcept
    "DOCUMENT_HAS_CP": None,  # Can be derived from DOCUMENT_HAS_CLAUSE + Clause type
    "REP_CATEGORY_SURVIVES_UNTIL": EdgeType.REP_CATEGORY_SURVIVES_UNTIL,
    "ECONOMIC_TERM_CALCULATED_FROM": EdgeType.CALCULATED_FROM,
    "SUPPORTED_BY": None,  # Can use Evidence nodes with relationships
}

# Optional edge types
OPTIONAL_EDGE_TYPES = {
    "TERM_REFERENCED_IN_CLAUSE": EdgeType.TERM_REFERENCED_IN_CLAUSE,
    "DOCUMENT_HAS_CP": None,  # Derived relationship
    "SUPPORTED_BY": None,  # Can be represented via Evidence nodes
}


def verify_mvp_nodes(
    neo4j_client: Neo4jClient,
    document_id: Optional[str] = None,
    matter_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Verify that all MVP node types are present in the graph.
    
    Args:
        neo4j_client: Neo4j client instance
        document_id: Optional document ID to filter by
        matter_id: Optional matter ID to filter by
    
    Returns:
        Dictionary with verification results
    """
    results = {
        "required_nodes": {},
        "optional_nodes": {},
        "missing_required": [],
        "total_required": len([n for n in MVP_NODE_TYPES.keys() if n not in OPTIONAL_NODE_TYPES]),
        "total_optional": len(OPTIONAL_NODE_TYPES),
        "found_required": 0,
        "found_optional": 0,
    }
    
    # Build WHERE clause for filtering
    where_clauses = []
    params = {}
    if document_id:
        where_clauses.append("n.document_id = $document_id")
        params["document_id"] = document_id
    if matter_id:
        where_clauses.append("n.matter_id = $matter_id")
        params["matter_id"] = matter_id
    
    where_clause = " AND ".join(where_clauses) if where_clauses else "1=1"
    
    # Check required nodes
    for mvp_name, node_type in MVP_NODE_TYPES.items():
        if mvp_name in OPTIONAL_NODE_TYPES:
            continue  # Skip optional nodes for required check
        
        # Special handling for Clause nodes - check both matter_id and document_id
        if mvp_name == "Clause":
            # Clauses may only have document_id, not matter_id
            if document_id:
                query = f"""
                MATCH (n:{node_type.value})
                WHERE n.document_id = $document_id
                RETURN count(n) as count
                """
            elif matter_id:
                # Check clauses via document relationship
                query = f"""
                MATCH (d:Document)-[:DOCUMENT_HAS_CLAUSE]->(n:{node_type.value})
                WHERE d.matter_id = $matter_id
                RETURN count(n) as count
                """
            else:
                query = f"""
                MATCH (n:{node_type.value})
                RETURN count(n) as count
                """
        else:
            query = f"""
            MATCH (n:{node_type.value})
            WHERE {where_clause}
            RETURN count(n) as count
            """
        
        try:
            query_result = neo4j_client.query(query, params)
            count = query_result[0]["count"] if query_result else 0
            
            results["required_nodes"][mvp_name] = {
                "node_type": node_type.value,
                "count": count,
                "present": count > 0
            }
            
            if count > 0:
                results["found_required"] += 1
            else:
                results["missing_required"].append(mvp_name)
        except Exception as e:
            logger.warning(f"Error checking {mvp_name} ({node_type.value}): {e}")
            results["required_nodes"][mvp_name] = {
                "node_type": node_type.value,
                "count": 0,
                "present": False,
                "error": str(e)
            }
            results["missing_required"].append(mvp_name)
    
    # Check optional nodes
    for mvp_name, node_type in OPTIONAL_NODE_TYPES.items():
        query = f"""
        MATCH (n:{node_type.value})
        WHERE {where_clause}
        RETURN count(n) as count
        """
        
        try:
            query_result = neo4j_client.query(query, params)
            count = query_result[0]["count"] if query_result else 0
            
            results["optional_nodes"][mvp_name] = {
                "node_type": node_type.value,
                "count": count,
                "present": count > 0
            }
            
            if count > 0:
                results["found_optional"] += 1
        except Exception as e:
            logger.warning(f"Error checking optional {mvp_name} ({node_type.value}): {e}")
            results["optional_nodes"][mvp_name] = {
                "node_type": node_type.value,
                "count": 0,
                "present": False,
                "error": str(e)
            }
    
    return results


def verify_mvp_edges(
    neo4j_client: Neo4jClient,
    document_id: Optional[str] = None,
    matter_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Verify that all MVP edge types are present in the graph.
    
    Args:
        neo4j_client: Neo4j client instance
        document_id: Optional document ID to filter by
        matter_id: Optional matter ID to filter by
    
    Returns:
        Dictionary with verification results
    """
    results = {
        "required_edges": {},
        "optional_edges": {},
        "missing_required": [],
        "total_required": len([e for e in MVP_EDGE_TYPES.keys() if e not in OPTIONAL_EDGE_TYPES]),
        "total_optional": len(OPTIONAL_EDGE_TYPES),
        "found_required": 0,
        "found_optional": 0,
    }
    
    # Build WHERE clause for filtering
    where_clauses = []
    params = {}
    if document_id:
        where_clauses.append("(a.document_id = $document_id OR b.document_id = $document_id)")
        params["document_id"] = document_id
    if matter_id:
        where_clauses.append("(a.matter_id = $matter_id OR b.matter_id = $matter_id)")
        params["matter_id"] = matter_id
    
    where_clause = " AND ".join(where_clauses) if where_clauses else "1=1"
    
    # Check required edges
    for mvp_name, edge_type in MVP_EDGE_TYPES.items():
        if mvp_name in OPTIONAL_EDGE_TYPES:
            continue  # Skip optional edges for required check
        
        if edge_type is None:
            # Handle derived relationships
            if mvp_name == "DOCUMENT_HAS_CP":
                # Check if Document has Clause with ConditionPrecedent type
                doc_where_parts = []
                if document_id:
                    doc_where_parts.append("d.document_id = $document_id")
                if matter_id:
                    doc_where_parts.append("d.matter_id = $matter_id")
                doc_where = " AND ".join(doc_where_parts) if doc_where_parts else "1=1"
                query = f"""
                MATCH (d:Document)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
                WHERE c.type = 'ConditionPrecedent' AND {doc_where}
                RETURN count(*) as count
                """
            elif mvp_name == "SUPPORTED_BY":
                # Check if nodes have Evidence relationships
                node_where_parts = []
                if document_id:
                    node_where_parts.append("n.document_id = $document_id")
                if matter_id:
                    node_where_parts.append("n.matter_id = $matter_id")
                node_where = " AND ".join(node_where_parts) if node_where_parts else "1=1"
                query = f"""
                MATCH (n)-[r]->(e:Evidence)
                WHERE {node_where}
                RETURN count(r) as count
                """
            else:
                continue
        else:
            query = f"""
            MATCH (a)-[r:{edge_type.value}]->(b)
            WHERE {where_clause}
            RETURN count(r) as count
            """
        
        try:
            query_result = neo4j_client.query(query, params)
            count = query_result[0]["count"] if query_result else 0
            
            results["required_edges"][mvp_name] = {
                "edge_type": edge_type.value if edge_type else "derived",
                "count": count,
                "present": count > 0
            }
            
            if count > 0:
                results["found_required"] += 1
            else:
                results["missing_required"].append(mvp_name)
        except Exception as e:
            logger.warning(f"Error checking {mvp_name}: {e}")
            results["required_edges"][mvp_name] = {
                "edge_type": edge_type.value if edge_type else "derived",
                "count": 0,
                "present": False,
                "error": str(e)
            }
            results["missing_required"].append(mvp_name)
    
    # Check optional edges
    for mvp_name, edge_type in OPTIONAL_EDGE_TYPES.items():
        if edge_type is None:
            continue  # Skip derived optional edges
        
        query = f"""
        MATCH (a)-[r:{edge_type.value}]->(b)
        WHERE {where_clause}
        RETURN count(r) as count
        """
        
        try:
            query_result = neo4j_client.query(query, params)
            count = query_result[0]["count"] if query_result else 0
            
            results["optional_edges"][mvp_name] = {
                "edge_type": edge_type.value,
                "count": count,
                "present": count > 0
            }
            
            if count > 0:
                results["found_optional"] += 1
        except Exception as e:
            logger.warning(f"Error checking optional {mvp_name}: {e}")
            results["optional_edges"][mvp_name] = {
                "edge_type": edge_type.value,
                "count": 0,
                "present": False,
                "error": str(e)
            }
    
    return results


def get_graph_summary(
    neo4j_client: Neo4jClient,
    document_id: Optional[str] = None,
    matter_id: Optional[str] = None
) -> Dict[str, Any]:
    """Get overall graph summary statistics."""
    where_clauses = []
    params = {}
    if document_id:
        where_clauses.append("n.document_id = $document_id")
        params["document_id"] = document_id
    if matter_id:
        where_clauses.append("n.matter_id = $matter_id")
        params["matter_id"] = matter_id
    
    where_clause = " AND ".join(where_clauses) if where_clauses else "1=1"
    
    # Total nodes
    node_query = f"""
    MATCH (n)
    WHERE {where_clause}
    RETURN count(n) as total_nodes
    """
    
    # Total edges
    edge_where_clauses = []
    if document_id:
        edge_where_clauses.append("(a.document_id = $document_id OR b.document_id = $document_id)")
    if matter_id:
        edge_where_clauses.append("(a.matter_id = $matter_id OR b.matter_id = $matter_id)")
    edge_where_clause = " AND ".join(edge_where_clauses) if edge_where_clauses else "1=1"
    
    edge_query = f"""
    MATCH (a)-[r]->(b)
    WHERE {edge_where_clause}
    RETURN count(r) as total_edges
    """
    
    try:
        node_result = neo4j_client.query(node_query, params)
        edge_result = neo4j_client.query(edge_query, params)
        
        return {
            "total_nodes": node_result[0]["total_nodes"] if node_result else 0,
            "total_edges": edge_result[0]["total_edges"] if edge_result else 0,
        }
    except Exception as e:
        logger.error(f"Error getting graph summary: {e}")
        return {"total_nodes": 0, "total_edges": 0, "error": str(e)}


def print_verification_report(
    node_results: Dict[str, Any],
    edge_results: Dict[str, Any],
    graph_summary: Dict[str, Any],
    document_id: Optional[str] = None,
    matter_id: Optional[str] = None
):
    """Print a formatted verification report."""
    print("=" * 80)
    print("SPA MVP VERIFICATION REPORT")
    print("=" * 80)
    
    if document_id:
        print(f"\nDocument ID: {document_id}")
    if matter_id:
        print(f"Matter ID: {matter_id}")
    
    print(f"\nGraph Summary:")
    print(f"  Total Nodes: {graph_summary.get('total_nodes', 0)}")
    print(f"  Total Edges: {graph_summary.get('total_edges', 0)}")
    
    print("\n" + "=" * 80)
    print("REQUIRED NODE TYPES")
    print("=" * 80)
    
    required_present = node_results["found_required"]
    required_total = node_results["total_required"]
    print(f"\nFound: {required_present}/{required_total} required node types")
    
    for mvp_name, details in node_results["required_nodes"].items():
        status = "[OK]" if details["present"] else "[MISSING]"
        print(f"  {status} {mvp_name:30} ({details['node_type']:30}) Count: {details['count']:>6}")
        if "error" in details:
            print(f"      ⚠️  Error: {details['error']}")
    
    if node_results["missing_required"]:
        print(f"\n[WARNING] Missing Required Node Types: {', '.join(node_results['missing_required'])}")
    
    if node_results["optional_nodes"]:
        print("\n" + "=" * 80)
        print("OPTIONAL NODE TYPES")
        print("=" * 80)
        optional_present = node_results["found_optional"]
        optional_total = node_results["total_optional"]
        print(f"\nFound: {optional_present}/{optional_total} optional node types")
        
        for mvp_name, details in node_results["optional_nodes"].items():
            status = "[OK]" if details["present"] else "[--]"
            print(f"  {status} {mvp_name:30} ({details['node_type']:30}) Count: {details['count']:>6}")
    
    print("\n" + "=" * 80)
    print("REQUIRED EDGE TYPES")
    print("=" * 80)
    
    required_present = edge_results["found_required"]
    required_total = edge_results["total_required"]
    print(f"\nFound: {required_present}/{required_total} required edge types")
    
    for mvp_name, details in edge_results["required_edges"].items():
        status = "[OK]" if details["present"] else "[MISSING]"
        edge_type_str = details.get("edge_type", "derived")
        print(f"  {status} {mvp_name:35} ({edge_type_str:30}) Count: {details['count']:>6}")
        if "error" in details:
            print(f"      ⚠️  Error: {details['error']}")
    
    if edge_results["missing_required"]:
        print(f"\n[WARNING] Missing Required Edge Types: {', '.join(edge_results['missing_required'])}")
    
    if edge_results["optional_edges"]:
        print("\n" + "=" * 80)
        print("OPTIONAL EDGE TYPES")
        print("=" * 80)
        optional_present = edge_results["found_optional"]
        optional_total = edge_results["total_optional"]
        print(f"\nFound: {optional_present}/{optional_total} optional edge types")
        
        for mvp_name, details in edge_results["optional_edges"].items():
            status = "[OK]" if details["present"] else "[--]"
            print(f"  {status} {mvp_name:35} ({details['edge_type']:30}) Count: {details['count']:>6}")
    
    # Overall status
    print("\n" + "=" * 80)
    print("OVERALL STATUS")
    print("=" * 80)
    
    node_compliance = (required_present / required_total * 100) if required_total > 0 else 0
    edge_compliance = (required_present / required_total * 100) if required_total > 0 else 0
    
    print(f"\nNode Compliance: {node_compliance:.1f}% ({required_present}/{required_total})")
    print(f"Edge Compliance: {edge_compliance:.1f}% ({edge_results['found_required']}/{edge_results['total_required']})")
    
    if node_compliance == 100 and edge_compliance == 100:
        print("\n[SUCCESS] MVP COMPLIANCE: FULLY COMPLIANT")
    elif node_compliance >= 80 and edge_compliance >= 80:
        print("\n[WARNING] MVP COMPLIANCE: MOSTLY COMPLIANT")
    else:
        print("\n[ERROR] MVP COMPLIANCE: NOT COMPLIANT")
    
    print("\n" + "=" * 80)


def generate_mvp_visualization_query(
    document_id: Optional[str] = None,
    matter_id: Optional[str] = None
) -> str:
    """
    Generate a single, simple Cypher query to visualize ONLY MVP nodes and edges.
    This query filters the graph to show only MVP components from core_SPA.pdf.
    
    Args:
        document_id: Optional document ID to filter by
        matter_id: Optional matter ID to filter by (recommended)
        
    Returns:
        Cypher query string ready to use in Neo4j Browser
    """
    # Build filter condition
    filter_condition = ""
    param_comment = ""
    
    if matter_id:
        filter_condition = f"m.matter_id = '{matter_id}'"
        param_comment = f"// Matter ID: {matter_id}"
    elif document_id:
        filter_condition = f"d.document_id = '{document_id}'"
        param_comment = f"// Document ID: {document_id}"
    else:
        filter_condition = "1=1"
        param_comment = "// No filter - shows all MVP nodes and edges"
    
    # Get MVP node labels from actual schema mappings (ensures consistency)
    mvp_node_labels = []
    for mvp_name, node_type in MVP_NODE_TYPES.items():
        label = node_type.value  # Get the actual Neo4j label
        if label not in mvp_node_labels:
            mvp_node_labels.append(label)
    # Also include optional nodes
    for mvp_name, node_type in OPTIONAL_NODE_TYPES.items():
        label = node_type.value
        if label not in mvp_node_labels:
            mvp_node_labels.append(label)
    
    # Get MVP edge types from actual schema mappings (ensures consistency)
    mvp_edge_types = []
    for mvp_name, edge_type in MVP_EDGE_TYPES.items():
        if edge_type is not None:
            edge_label = edge_type.value  # Get the actual Neo4j relationship type
            if edge_label not in mvp_edge_types:
                mvp_edge_types.append(edge_label)
    # Also include optional edges
    for mvp_name, edge_type in OPTIONAL_EDGE_TYPES.items():
        if edge_type is not None:
            edge_label = edge_type.value
            if edge_label not in mvp_edge_types:
                mvp_edge_types.append(edge_label)
    # Add RELATES_TO for Evidence relationships (SUPPORTED_BY)
    if 'RELATES_TO' not in mvp_edge_types:
        mvp_edge_types.append('RELATES_TO')
    
    # Format lists for Cypher query
    node_labels_str = "['" + "', '".join(sorted(mvp_node_labels)) + "']"
    edge_types_str = "['" + "', '".join(sorted(mvp_edge_types)) + "']"
    node_types_comment = ', '.join(sorted(mvp_node_labels))
    edge_types_comment = ', '.join(sorted(mvp_edge_types))
    
    query = f"""// ============================================================================
// SPA MVP GRAPH VISUALIZATION QUERY
// ============================================================================
// This query shows ONLY MVP nodes and edges from core_SPA.pdf
// {param_comment}
//
// MVP Node Types: {node_types_comment}
// MVP Edge Types: {edge_types_comment}
// ============================================================================

MATCH (m:Matter)
WHERE {filter_condition}
MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
WITH m, d

// Get all MVP nodes (from core_SPA.pdf)
// Match nodes by matter_id OR document_id (FIXED: use d.document_id instead of d.id)
MATCH (n)
WHERE (n.matter_id = m.matter_id OR n.document_id = d.document_id)
  AND labels(n)[0] IN {node_labels_str}

// Also explicitly match Clause nodes via DOCUMENT_HAS_CLAUSE relationship (more reliable)
OPTIONAL MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
WHERE c.document_id = d.document_id

WITH m, d, collect(DISTINCT n) as nodes, collect(DISTINCT c) as clauses
UNWIND (nodes + clauses) as n
WITH m, d, n
WHERE n IS NOT NULL

// Get all MVP relationships (from core_SPA.pdf)
OPTIONAL MATCH (n)-[r]->(target)
WHERE (target.matter_id = m.matter_id OR target.document_id = d.document_id)
  AND labels(target)[0] IN {node_labels_str}
  AND type(r) IN {edge_types_str}
  AND (type(r) <> 'RELATES_TO' OR r.relationship_type = 'supported_by')

RETURN n, r, target
LIMIT 2000
"""
    
    return query


def generate_neo4j_queries(
    document_id: Optional[str] = None,
    matter_id: Optional[str] = None
) -> str:
    """Generate Neo4j queries for visualizing the MVP graph."""
    queries = []
    
    # Build WHERE clause
    where_clauses = []
    params_str = ""
    if document_id:
        where_clauses.append("n.document_id = $document_id")
        params_str = f"// Parameters: {{document_id: '{document_id}'}}"
    if matter_id:
        where_clauses.append("n.matter_id = $matter_id")
        if params_str:
            params_str = f"// Parameters: {{matter_id: '{matter_id}'}}"
        else:
            params_str = f"// Parameters: {{matter_id: '{matter_id}'}}"
    
    where_clause = " AND ".join(where_clauses) if where_clauses else ""
    
    queries.append("// ============================================================================")
    queries.append("// SPA MVP GRAPH VISUALIZATION QUERIES")
    queries.append("// ============================================================================")
    queries.append("")
    queries.append("// 1. View complete MVP graph structure")
    queries.append("// Shows all MVP nodes and their relationships")
    queries.append("")
    
    if where_clause:
        query1 = f"""
MATCH path = (m:Matter)-[:MATTER_HAS_DOCUMENT]->(d:Document)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
WHERE {where_clause}
WITH path, m, d, c
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
OPTIONAL MATCH (d)-[:HAS_PARTY|PARTY_TO]-(p:Party)
OPTIONAL MATCH (c)-[:CLAUSE_DEFINES_TERM]->(dt:DefinedTerm)
OPTIONAL MATCH (cp:ConditionPrecedent)-[:REQUIRED_FOR]->(e:EventConcept)
WHERE {where_clause.replace('n.', 'cp.')}
RETURN path, m, d, c, da, p, dt, cp, e
LIMIT 500
"""
    else:
        query1 = """
MATCH path = (m:Matter)-[:MATTER_HAS_DOCUMENT]->(d:Document)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
OPTIONAL MATCH (d)-[:HAS_PARTY|PARTY_TO]-(p:Party)
OPTIONAL MATCH (c)-[:CLAUSE_DEFINES_TERM]->(dt:DefinedTerm)
OPTIONAL MATCH (cp:ConditionPrecedent)-[:REQUIRED_FOR]->(e:EventConcept)
RETURN path, m, d, c, da, p, dt, cp, e
LIMIT 500
"""
    
    queries.append(query1.strip())
    queries.append("")
    queries.append("// 2. View MVP node types and counts")
    queries.append("")
    
    query2 = f"""
MATCH (n)
WHERE {where_clause if where_clause else "1=1"}
AND labels(n)[0] IN ['Matter', 'Document', 'Clause', 'Party', 'ConditionPrecedent', 
                      'ApprovalConsent', 'EconomicTerm', 'Indemnity', 'RepresentationsWarranties',
                      'Covenant', 'DefinedTerm', 'DecisionAtom', 'TimingConcept', 'SurvivalPeriod', 'Evidence']
RETURN labels(n)[0] as node_type, count(n) as count
ORDER BY count DESC
"""
    
    queries.append(query2.strip())
    queries.append("")
    queries.append("// 3. View MVP edge types and counts")
    queries.append("")
    
    edge_where = where_clause.replace("n.", "a.") if where_clause else ""
    if edge_where:
        edge_where = f"({edge_where} OR {edge_where.replace('a.', 'b.')})"
    
    query3 = f"""
MATCH (a)-[r]->(b)
WHERE {edge_where if edge_where else "1=1"}
AND type(r) IN ['MATTER_HAS_DOCUMENT', 'DOCUMENT_HAS_CLAUSE', 'CLAUSE_HAS_DECISION_ATOM',
                'CLAUSE_DEFINES_TERM', 'TERM_REFERENCED_IN_CLAUSE', 'HAS_PARTY', 'PARTY_TO',
                'REQUIRED_FOR', 'REP_CATEGORY_SURVIVES_UNTIL', 'CALCULATED_FROM']
RETURN type(r) as edge_type, count(r) as count
ORDER BY count DESC
"""
    
    queries.append(query3.strip())
    queries.append("")
    queries.append("// 4. View Evidence relationships (SUPPORTED_BY)")
    queries.append("")
    
    query4 = f"""
MATCH (n)-[r]->(e:Evidence)
WHERE {where_clause if where_clause else "1=1"}
RETURN labels(n)[0] as source_type, type(r) as relationship_type, count(r) as count
ORDER BY count DESC
"""
    
    queries.append(query4.strip())
    queries.append("")
    queries.append("// 5. View Economic Terms and calculations")
    queries.append("")
    
    query5 = f"""
MATCH (et1:EconomicTerm)-[:CALCULATED_FROM]->(et2:EconomicTerm)
WHERE {where_clause.replace('n.', 'et1.') if where_clause else "1=1"}
RETURN et1.name as calculated_term, et2.name as from_term, et1.value as value
LIMIT 50
"""
    
    queries.append(query5.strip())
    queries.append("")
    queries.append("// 6. View Representation Warranty Categories and survival periods")
    queries.append("")
    
    query6 = f"""
MATCH (rw:RepresentationsWarranties)-[:REP_CATEGORY_SURVIVES_UNTIL]->(sp:SurvivalPeriod)
WHERE {where_clause.replace('n.', 'rw.') if where_clause else "1=1"}
RETURN rw.name as rep_category, sp.duration_months as survival_months, sp.type as survival_type
LIMIT 50
"""
    
    queries.append(query6.strip())
    queries.append("")
    queries.append("// 7. View Condition Precedents and their requirements")
    queries.append("")
    
    query7 = f"""
MATCH (cp:ConditionPrecedent)-[:REQUIRED_FOR]->(e:EventConcept)
WHERE {where_clause.replace('n.', 'cp.') if where_clause else "1=1"}
RETURN cp.name as condition, e.name as required_for_event, cp.status as status
LIMIT 50
"""
    
    queries.append(query7.strip())
    queries.append("")
    
    return "\n".join(queries)


def main():
    """Main function to run MVP verification."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Verify SPA MVP nodes and edges in Neo4j graph"
    )
    parser.add_argument(
        "--document_id",
        type=str,
        help="Document ID to verify (optional, verifies all documents if not provided)"
    )
    parser.add_argument(
        "--matter_id",
        type=str,
        help="Matter ID to verify (optional)"
    )
    parser.add_argument(
        "--output",
        type=str,
        help="Output file for JSON results (optional)"
    )
    parser.add_argument(
        "--queries",
        type=str,
        help="Output file for Neo4j visualization queries (optional)"
    )
    
    args = parser.parse_args()
    
    # Connect to Neo4j
    client = Neo4jClient()
    if not client.connect():
        logger.error("Failed to connect to Neo4j")
        return 1
    
    try:
        # Get graph summary
        graph_summary = get_graph_summary(client, args.document_id, args.matter_id)
        
        # Verify nodes
        logger.info("Verifying MVP node types...")
        node_results = verify_mvp_nodes(client, args.document_id, args.matter_id)
        
        # Verify edges
        logger.info("Verifying MVP edge types...")
        edge_results = verify_mvp_edges(client, args.document_id, args.matter_id)
        
        # Print report
        print_verification_report(node_results, edge_results, graph_summary, args.document_id, args.matter_id)
        
        # Generate and display MVP visualization query
        print("\n" + "=" * 80)
        print("📊 MVP VISUALIZATION QUERY")
        print("=" * 80)
        print("\n[INFO] Copy the query below into Neo4j Browser to visualize ONLY MVP nodes and edges:")
        print("\n" + "-" * 80)
        mvp_query = generate_mvp_visualization_query(args.document_id, args.matter_id)
        print(mvp_query)
        print("-" * 80)
        
        # Save MVP query to file if requested
        if args.queries:
            with open(args.queries, 'w') as f:
                f.write(mvp_query)
            print(f"\n[OK] MVP visualization query saved to: {args.queries}")
        
        # Also generate detailed queries if requested
        if args.queries:
            detailed_queries = generate_neo4j_queries(args.document_id, args.matter_id)
            detailed_file = args.queries.replace('.cypher', '_detailed.cypher') if args.queries.endswith('.cypher') else args.queries + '_detailed'
            with open(detailed_file, 'w') as f:
                f.write(detailed_queries)
            print(f"[OK] Detailed Neo4j queries saved to: {detailed_file}")
        
        # Save JSON results
        if args.output:
            results = {
                "timestamp": datetime.now().isoformat(),
                "document_id": args.document_id,
                "matter_id": args.matter_id,
                "graph_summary": graph_summary,
                "node_results": node_results,
                "edge_results": edge_results,
            }
            with open(args.output, 'w') as f:
                json.dump(results, f, indent=2)
            print(f"[OK] Verification results saved to: {args.output}")
        
        return 0
        
    except Exception as e:
        logger.error(f"Error during verification: {e}", exc_info=True)
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())

