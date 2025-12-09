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

# Add project root to path
project_root = Path(__file__).parent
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
        
        if matter_id:
            where_clauses.append("n.matter_id = $matter_id")
            params["matter_id"] = matter_id
        if document_id:
            where_clauses.append("n.document_id = $document_id")
            params["document_id"] = document_id
        
        where_clause = " AND ".join(where_clauses) if where_clauses else "1=1"
        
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
            elif node_type == "Term":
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
            elif source_type == "Term":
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
            elif target_type == "Term":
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

