"""
Export Ontology Graph to CSV

Exports the complete ontology graph (nodes, edges, decision atoms, clauses) 
to a single comprehensive CSV file for analysis.
"""

import sys
import csv
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional
import logging

# Get script location and project root
script_dir = Path(__file__).parent
project_root = script_dir / "contexual_intelligence"

# Add contexual_intelligence to path for imports
sys.path.insert(0, str(project_root))

from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType

logger = logging.getLogger(__name__)


def export_graph_to_csv(matter_id: Optional[str] = None, document_id: Optional[str] = None, output_file: Optional[str] = None):
    """
    Export complete ontology graph to CSV.
    
    Args:
        matter_id: Optional matter ID to filter by
        document_id: Optional document ID to filter by
        output_file: Optional output file path (defaults to timestamped file)
    """
    client = Neo4jClient()
    if not client.connect():
        logger.error("Failed to connect to Neo4j")
        return None
    
    try:
        # Query all nodes with their properties
        logger.info("Querying nodes from Neo4j...")
        where_clauses = []
        params = {}
        
        # FIX: Use OR logic when both filters provided to ensure DefinedTerm nodes are included
        # DefinedTerm nodes may have document_id but not matter_id
        if matter_id and document_id:
            where_clause = "(n.matter_id = $matter_id OR n.document_id = $document_id)"
            params["matter_id"] = matter_id
            params["document_id"] = document_id
        elif matter_id:
            where_clause = "n.matter_id = $matter_id"
            params["matter_id"] = matter_id
        elif document_id:
            where_clause = "n.document_id = $document_id"
            params["document_id"] = document_id
        else:
            where_clause = "1=1"
        
        nodes_query = f"""
        MATCH (n)
        WHERE {where_clause}
        RETURN labels(n) as node_types, n
        ORDER BY labels(n)[0], COALESCE(n.created_at, '')
        """
        
        nodes_result = client.query(nodes_query, params)
        
        # Query all edges/relationships
        logger.info("Querying edges from Neo4j...")
        edge_where_clauses = []
        edge_params = {}
        
        # FIX: Use OR logic when both filters provided to ensure edges are included
        if matter_id and document_id:
            edge_where_clause = "((a.matter_id = $matter_id OR b.matter_id = $matter_id) OR (a.document_id = $document_id OR b.document_id = $document_id))"
            edge_params["matter_id"] = matter_id
            edge_params["document_id"] = document_id
        elif matter_id:
            edge_where_clause = "(a.matter_id = $matter_id OR b.matter_id = $matter_id)"
            edge_params["matter_id"] = matter_id
        elif document_id:
            edge_where_clause = "(a.document_id = $document_id OR b.document_id = $document_id)"
            edge_params["document_id"] = document_id
        else:
            edge_where_clause = "1=1"
        
        edges_query = f"""
        MATCH (a)-[r]->(b)
        WHERE {edge_where_clause}
        RETURN 
            type(r) as edge_type,
            labels(a)[0] as source_type,
            COALESCE(a.id, a.matter_id, a.document_id, a.clause_id, a.atom_id, '') as source_id,
            a.matter_id as source_matter_id,
            a.document_id as source_document_id,
            labels(b)[0] as target_type,
            COALESCE(b.id, b.matter_id, b.document_id, b.clause_id, b.atom_id, '') as target_id,
            b.matter_id as target_matter_id,
            b.document_id as target_document_id,
            properties(r) as edge_properties,
            a,
            b
        ORDER BY type(r), labels(a)[0]
        """
        
        edges_result = client.query(edges_query, edge_params)
        
        # Prepare CSV data
        csv_rows = []
        
        # Process nodes
        logger.info(f"Processing {len(nodes_result)} nodes...")
        for record in nodes_result:
            node_types = record.get("node_types", [])
            node = record.get("n", {})
            node_dict = dict(node) if node else {}
            
            node_type = node_types[0] if node_types else "Unknown"
            
            # Extract key identifiers
            node_id = node_dict.get("id") or node_dict.get("matter_id") or node_dict.get("document_id") or \
                     node_dict.get("clause_id") or node_dict.get("atom_id") or "N/A"
            
            # Create row for each node
            row = {
                "Record_Type": "Node",
                "Node_Type": node_type,
                "Node_ID": node_id,
                "Node_Label": node_dict.get("name") or node_dict.get("title") or node_dict.get("atom_id") or node_id,
                "Matter_ID": node_dict.get("matter_id", ""),
                "Document_ID": node_dict.get("document_id", ""),
                "Clause_ID": node_dict.get("clause_id", ""),
                "Atom_ID": node_dict.get("atom_id", ""),
            }
            
            # Add node-specific properties
            if node_type == "Matter":
                row.update({
                    "Name": node_dict.get("name", ""),
                    "Status": node_dict.get("status", ""),
                    "Client_ID": node_dict.get("client_id", ""),
                    "Tenant_ID": node_dict.get("tenant_id", ""),
                })
            elif node_type == "Document":
                row.update({
                    "Title": node_dict.get("title", ""),
                    "Document_Type": node_dict.get("document_type", ""),
                    "Source_Type": node_dict.get("source_type", ""),
                    "File_Path": node_dict.get("file_path", ""),
                })
            elif node_type == "Clause":
                row.update({
                    "Clause_Type": node_dict.get("clause_type", ""),
                    "Title": node_dict.get("title", ""),
                    "Content_Preview": (node_dict.get("content", "") or "")[:200],
                    "Section_Index": node_dict.get("section_index", ""),
                })
            elif node_type == "DecisionAtom":
                row.update({
                    "Atom_Name": node_dict.get("name", ""),
                    "Value": str(node_dict.get("value", "")),
                    "Value_Type": node_dict.get("value_type", ""),
                    "Source_Type": node_dict.get("source_type", ""),
                    "Confidence": node_dict.get("confidence_score", ""),
                    "Context": (node_dict.get("metadata", {}).get("context", "") if isinstance(node_dict.get("metadata"), dict) else "")[:200],
                })
            elif node_type == "Term" or node_type == "DefinedTerm":
                row.update({
                    "Term_Name": node_dict.get("name", ""),
                    "Definition": (node_dict.get("definition", "") or "")[:200],
                })
            
            # Add common properties
            row.update({
                "Created_At": node_dict.get("created_at", ""),
                "Updated_At": node_dict.get("updated_at", ""),
                "Tenant_ID": node_dict.get("tenant_id", ""),
            })
            
            # Add edge info (empty for nodes)
            row.update({
                "Edge_Type": "",
                "Source_Node": "",
                "Target_Node": "",
                "Source_Label": "",
                "Target_Label": "",
                "Edge_Properties": "",
            })
            
            csv_rows.append(row)
        
        # Process edges
        logger.info(f"Processing {len(edges_result)} edges...")
        for record in edges_result:
            edge_type = record.get("edge_type", "")
            source_type = record.get("source_type", "")
            source_id = record.get("source_id", "")
            target_type = record.get("target_type", "")
            target_id = record.get("target_id", "")
            edge_props = record.get("edge_properties", {})
            source_node = dict(record.get("a", {})) if record.get("a") else {}
            target_node = dict(record.get("b", {})) if record.get("b") else {}
            
            # Create row for each edge
            row = {
                "Record_Type": "Edge",
                "Node_Type": "",  # Not applicable for edges
                "Node_ID": "",
                "Node_Label": "",
                "Matter_ID": record.get("source_matter_id") or record.get("target_matter_id") or "",
                "Document_ID": record.get("source_document_id") or record.get("target_document_id") or "",
                "Clause_ID": source_node.get("clause_id") or target_node.get("clause_id") or "",
                "Atom_ID": source_node.get("atom_id") or target_node.get("atom_id") or "",
                "Edge_Type": edge_type,
                "Source_Node": f"{source_type}:{source_id}",
                "Target_Node": f"{target_type}:{target_id}",
                "Edge_Properties": str(edge_props) if edge_props else "",
            }
            
            # Add source node info
            if source_type == "Matter":
                row["Source_Label"] = source_node.get("name", "")
            elif source_type == "Document":
                row["Source_Label"] = source_node.get("title", "")
            elif source_type == "Clause":
                row["Source_Label"] = source_node.get("title", "") or source_node.get("clause_type", "")
            elif source_type == "DecisionAtom":
                row["Source_Label"] = source_node.get("name", "")
            elif source_type == "Term" or source_type == "DefinedTerm":
                row["Source_Label"] = source_node.get("name", "")
            else:
                row["Source_Label"] = source_id
            
            # Add target node info
            if target_type == "Matter":
                row["Target_Label"] = target_node.get("name", "")
            elif target_type == "Document":
                row["Target_Label"] = target_node.get("title", "")
            elif target_type == "Clause":
                row["Target_Label"] = target_node.get("title", "") or target_node.get("clause_type", "")
            elif target_type == "DecisionAtom":
                row["Target_Label"] = target_node.get("name", "")
            elif target_type == "Term" or target_type == "DefinedTerm":
                row["Target_Label"] = target_node.get("name", "")
            else:
                row["Target_Label"] = target_id
            
            # Add edge-specific properties
            row.update({
                "Created_At": "",
                "Updated_At": "",
                "Tenant_ID": source_node.get("tenant_id") or target_node.get("tenant_id") or "",
            })
            
            csv_rows.append(row)
        
        # Determine output file
        if not output_file:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            matter_suffix = f"_{matter_id}" if matter_id else ""
            doc_suffix = f"_{document_id}" if document_id else ""
            output_file = project_root / "output" / f"ontology_graph_export{matter_suffix}{doc_suffix}_{timestamp}.csv"
        else:
            output_file = Path(output_file)
        
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Write CSV
        logger.info(f"Writing {len(csv_rows)} records to CSV...")
        
        # Define all possible columns (comprehensive)
        all_columns = [
            "Record_Type", "Node_Type", "Node_ID", "Node_Label",
            "Matter_ID", "Document_ID", "Clause_ID", "Atom_ID",
            "Name", "Status", "Client_ID", "Tenant_ID",
            "Title", "Document_Type", "Source_Type", "File_Path",
            "Clause_Type", "Content_Preview", "Section_Index",
            "Atom_Name", "Value", "Value_Type", "Confidence", "Context",
            "Term_Name", "Definition",
            "Edge_Type", "Source_Node", "Target_Node", "Source_Label", "Target_Label", "Edge_Properties",
            "Created_At", "Updated_At"
        ]
        
        # Ensure all rows have all columns
        for row in csv_rows:
            for col in all_columns:
                if col not in row:
                    row[col] = ""
        
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=all_columns, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(csv_rows)
        
        logger.info(f"✅ Graph exported to: {output_file}")
        logger.info(f"   - Nodes: {len([r for r in csv_rows if r['Record_Type'] == 'Node'])}")
        logger.info(f"   - Edges: {len([r for r in csv_rows if r['Record_Type'] == 'Edge'])}")
        
        return str(output_file)
        
    except Exception as e:
        logger.error(f"Error exporting graph: {e}", exc_info=True)
        return None
    finally:
        client.close()


def export_graph_to_reference_format(
    matter_id: Optional[str] = None,
    document_id: Optional[str] = None,
    output_dir: Optional[str] = None
) -> Dict[str, str]:
    """
    Export graph in reference format: 3 separate CSV files matching Zephyr reference.
    
    Args:
        matter_id: Optional matter ID to filter by
        document_id: Optional document ID to filter by
        output_dir: Optional output directory (defaults to output folder)
        
    Returns:
        Dictionary with paths to the 3 exported files
    """
    client = Neo4jClient()
    if not client.connect():
        logger.error("Failed to connect to Neo4j")
        return {}
    
    try:
        # Determine output directory
        if not output_dir:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            matter_suffix = f"_{matter_id}" if matter_id else ""
            doc_suffix = f"_{document_id}" if document_id else ""
            output_dir = project_root / "output" / f"ontology_export{matter_suffix}{doc_suffix}_{timestamp}"
        else:
            output_dir = Path(output_dir)
        
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Build where clauses
        where_clauses = []
        params = {}
        
        if matter_id:
            where_clauses.append("n.matter_id = $matter_id")
            params["matter_id"] = matter_id
        if document_id:
            where_clauses.append("n.document_id = $document_id")
            params["document_id"] = document_id
        
        where_clause = " AND ".join(where_clauses) if where_clauses else "1=1"
        
        # 1. Export Dictionary Table (Node Type definitions)
        logger.info("Exporting Dictionary Table...")
        dict_table_rows = []
        
        # Get unique node types from graph
        node_types_query = f"""
        MATCH (n)
        WHERE {where_clause}
        RETURN DISTINCT labels(n)[0] as node_type
        ORDER BY node_type
        """
        node_types_result = client.query(node_types_query, params)
        
        # Dictionary Table structure from reference
        for record in node_types_result:
            node_type = record.get("node_type", "")
            if not node_type:
                continue
            
            # Get allowed properties, edges from ontology schema or edge mappings
            dict_row = {
                "Node_Type": node_type,
                "Allowed_Properties": "",  # Would need to query schema
                "Disallowed_Properties": "",
                "Allowed_Edges_Out": "",
                "Allowed_Edges_In": "",
                "Examples": "",
                "AntiPatterns": ""
            }
            dict_table_rows.append(dict_row)
        
        dict_table_file = output_dir / "Dictionary_Table.csv"
        with open(dict_table_file, 'w', newline='', encoding='utf-8') as f:
            if dict_table_rows:
                writer = csv.DictWriter(f, fieldnames=dict_table_rows[0].keys())
                writer.writeheader()
                writer.writerows(dict_table_rows)
        
        logger.info(f"✅ Dictionary Table exported: {dict_table_file} ({len(dict_table_rows)} rows)")
        
        # 2. Export Nodes (matching reference format)
        logger.info("Exporting Nodes...")
        nodes_query = f"""
        MATCH (n)
        WHERE {where_clause}
        RETURN labels(n)[0] as node_type, n
        ORDER BY labels(n)[0], COALESCE(n.created_at, '')
        """
        nodes_result = client.query(nodes_query, params)
        
        nodes_rows = []
        for record in nodes_result:
            node_type = record.get("node_type", "")
            node = dict(record.get("n", {}))
            
            # Extract evidence text (first 10 words, last 5 words)
            content = node.get("content", "") or node.get("description", "") or node.get("definition", "") or ""
            words = content.split()
            evidence_first_10 = " ".join(words[:10]) if len(words) >= 10 else content[:100]
            evidence_last_5 = " ".join(words[-5:]) if len(words) >= 5 else content[-50:]
            
            node_row = {
                "Node_ID": node.get("id", ""),
                "Node_Label": node.get("name") or node.get("title", ""),
                "Node_Type": node_type,
                "Ontology_Layer": "",  # Would need to determine from node type
                "Definition_Source_Clause": node.get("clause_id", ""),
                "Evidence_Text_First_10_Words": evidence_first_10,
                "Evidence_Text_Last_5_Words": evidence_last_5,
                "Page_Number": node.get("page_number", ""),
                "Connected_Clauses": node.get("clause_id", ""),
                "Referential_Usage_Count": "",
                "Is_Ontology_Node": "Yes" if node.get("ontology_level") else "No",
                "Critical_Importance": node.get("critical_importance", ""),
                "Added_In_Phase": "Phase 1",
                "Notes": ""
            }
            nodes_rows.append(node_row)
        
        nodes_file = output_dir / "Nodes.csv"
        with open(nodes_file, 'w', newline='', encoding='utf-8') as f:
            if nodes_rows:
                writer = csv.DictWriter(f, fieldnames=nodes_rows[0].keys())
                writer.writeheader()
                writer.writerows(nodes_rows)
        
        logger.info(f"✅ Nodes exported: {nodes_file} ({len(nodes_rows)} rows)")
        
        # 3. Export Edges (matching reference format)
        logger.info("Exporting Edges...")
        edge_where_clauses = []
        edge_params = {}
        
        if matter_id:
            edge_where_clauses.append("(a.matter_id = $matter_id OR b.matter_id = $matter_id)")
            edge_params["matter_id"] = matter_id
        if document_id:
            edge_where_clauses.append("(a.document_id = $document_id OR b.document_id = $document_id)")
            edge_params["document_id"] = document_id
        
        edge_where_clause = " AND ".join(edge_where_clauses) if edge_where_clauses else "1=1"
        
        edges_query = f"""
        MATCH (a)-[r]->(b)
        WHERE {edge_where_clause}
        RETURN 
            type(r) as edge_type,
            labels(a)[0] as source_type,
            COALESCE(a.id, a.matter_id, a.document_id, '') as source_id,
            a.name as source_name,
            a.title as source_title,
            labels(b)[0] as target_type,
            COALESCE(b.id, b.matter_id, b.document_id, '') as target_id,
            b.name as target_name,
            b.title as target_title,
            properties(r) as edge_props,
            a.clause_id as source_clause_id,
            b.clause_id as target_clause_id
        ORDER BY type(r)
        """
        
        edges_result = client.query(edges_query, edge_params)
        
        edges_rows = []
        edge_counter = 1
        for record in edges_result:
            edge_type = record.get("edge_type", "")
            source_type = record.get("source_type", "")
            source_id = record.get("source_id", "")
            source_name = record.get("source_name") or record.get("source_title", "")
            target_type = record.get("target_type", "")
            target_id = record.get("target_id", "")
            target_name = record.get("target_name") or record.get("target_title", "")
            edge_props = record.get("edge_props", {})
            clause_ref = record.get("source_clause_id") or record.get("target_clause_id", "")
            
            # Extract evidence text from edge properties or source node
            evidence_text = edge_props.get("evidence_text", "") or edge_props.get("context", "")
            words = evidence_text.split()
            evidence_first_10 = " ".join(words[:10]) if len(words) >= 10 else evidence_text[:100]
            evidence_last_5 = " ".join(words[-5:]) if len(words) >= 5 else evidence_text[-50:]
            
            edge_row = {
                "Edge_ID": f"EDGE_{edge_counter:04d}",
                "Source_Node": f"{source_type}:{source_id}",
                "Edge_Type": edge_type,
                "Target_Node": f"{target_type}:{target_id}",
                "Edge_Label": edge_type.lower().replace("_", " "),
                "Clause_Reference": clause_ref,
                "Evidence_Text_First_10_Words": evidence_first_10,
                "Evidence_Text_Last_5_Words": evidence_last_5,
                "Page_Number": edge_props.get("page_number", ""),
                "Edge_Cardinality": edge_props.get("cardinality", "1:N"),
                "Temporal_Logic": edge_props.get("temporal_logic", "Static"),
                "Causal_Dependency": edge_props.get("causal_dependency", "None"),
                "Status": "Phase 1",
                "Notes": edge_props.get("notes", "")
            }
            edges_rows.append(edge_row)
            edge_counter += 1
        
        edges_file = output_dir / "Edges.csv"
        with open(edges_file, 'w', newline='', encoding='utf-8') as f:
            if edges_rows:
                writer = csv.DictWriter(f, fieldnames=edges_rows[0].keys())
                writer.writeheader()
                writer.writerows(edges_rows)
        
        logger.info(f"✅ Edges exported: {edges_file} ({len(edges_rows)} rows)")
        
        return {
            "dictionary_table": str(dict_table_file),
            "nodes": str(nodes_file),
            "edges": str(edges_file),
            "output_dir": str(output_dir)
        }
        
    except Exception as e:
        logger.error(f"Error exporting graph in reference format: {e}", exc_info=True)
        return {}
    finally:
        client.close()


def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Export ontology graph to CSV")
    parser.add_argument("--matter-id", help="Filter by matter ID")
    parser.add_argument("--document-id", help="Filter by document ID")
    parser.add_argument("--output", help="Output file path")
    parser.add_argument("--find-zephyr", action="store_true", help="Find latest Zephyr document and export")
    
    args = parser.parse_args()
    
    if args.find_zephyr:
        # Find latest Zephyr document
        client = Neo4jClient()
        if client.connect():
            query = """
            MATCH (d:Document)
            WHERE d.title CONTAINS 'Zephyr' OR d.title CONTAINS 'LOI'
            RETURN d.document_id, d.matter_id, d.title, d.created_at
            ORDER BY d.created_at DESC
            LIMIT 1
            """
            results = client.query(query)
            client.close()
            
            if results:
                doc = results[0]
                args.document_id = doc.get("document_id")
                args.matter_id = doc.get("matter_id")
                logger.info(f"Found Zephyr document: {doc.get('title')}")
                logger.info(f"  Document ID: {args.document_id}")
                logger.info(f"  Matter ID: {args.matter_id}")
            else:
                logger.error("No Zephyr document found in Neo4j")
                return
    
    export_graph_to_csv(
        matter_id=args.matter_id,
        document_id=args.document_id,
        output_file=args.output
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)s | %(message)s')
    main()

