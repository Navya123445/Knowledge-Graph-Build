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
from services.ontology.ontology_metadata_service import (
    DictionaryTableGenerator,
    NodeIDMapper,
    classify_ontology_layer,
    format_evidence_text,
    calculate_referential_usage_count,
    determine_critical_importance,
    is_ontology_node,
    aggregate_connected_clauses
)
from services.ontology.edge_property_inferencer import EdgePropertyInferencer
from config.document_type_repository import get_document_config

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
        
        # Get document type for document-specific patterns
        doc_type_key = None
        doc_title = None
        if document_id:
            doc_query = """
            MATCH (d:Document)
            WHERE d.document_id = $document_id
            RETURN d.title, d.document_type
            LIMIT 1
            """
            doc_result = client.query(doc_query, {"document_id": document_id})
            if doc_result:
                doc_title = doc_result[0].get("title")
                doc_type = doc_result[0].get("document_type", "")
                from config.document_type_repository import detect_document_type
                doc_type_key = detect_document_type(doc_title or "", doc_type)
        
        # Generate Dictionary Table using generator
        dict_generator = DictionaryTableGenerator()
        dict_table_rows = dict_generator.generate_dictionary_table(
            document_type_key=doc_type_key,
            document_title=doc_title
        )
        
        dict_table_file = output_dir / "Dictionary_Table.csv"
        with open(dict_table_file, 'w', newline='', encoding='utf-8') as f:
            if dict_table_rows:
                writer = csv.DictWriter(f, fieldnames=dict_table_rows[0].keys())
                writer.writeheader()
                writer.writerows(dict_table_rows)
        
        logger.info(f"✅ Dictionary Table exported: {dict_table_file} ({len(dict_table_rows)} rows)")
        
        # 2. Export Nodes (matching reference format)
        logger.info("Exporting Nodes...")
        
        # Initialize node ID mapper
        node_id_mapper = NodeIDMapper()
        
        # Build edge where clause for counting (same as will be used for edges export)
        edge_where_clauses = []
        edge_params = {}
        
        if matter_id:
            edge_where_clauses.append("(a.matter_id = $matter_id OR b.matter_id = $matter_id)")
            edge_params["matter_id"] = matter_id
        if document_id:
            edge_where_clauses.append("(a.document_id = $document_id OR b.document_id = $document_id)")
            edge_params["document_id"] = document_id
        
        edge_where_clause = " AND ".join(edge_where_clauses) if edge_where_clauses else "1=1"
        
        # First, get all nodes and calculate referential usage counts
        nodes_query = f"""
        MATCH (n)
        WHERE {where_clause}
        RETURN labels(n)[0] as node_type, n
        ORDER BY labels(n)[0], COALESCE(n.created_at, '')
        """
        nodes_result = client.query(nodes_query, params)
        
        # Calculate referential usage counts
        usage_counts = {}
        
        # Get all edges to count references
        edges_for_counting_query = f"""
        MATCH (a)-[r]->(b)
        WHERE {edge_where_clause}
        RETURN a.id as source_id, b.id as target_id
        """
        edges_for_counting = client.query(edges_for_counting_query, edge_params)
        
        for edge_record in edges_for_counting:
            source_id = edge_record.get("source_id")
            target_id = edge_record.get("target_id")
            if source_id:
                usage_counts[source_id] = usage_counts.get(source_id, 0) + 1
            if target_id:
                usage_counts[target_id] = usage_counts.get(target_id, 0) + 1
        
        # Get connected clauses for each node
        connected_clauses_map = {}
        for node_record in nodes_result:
            node = dict(node_record.get("n", {}))
            node_id = node.get("id")
            if not node_id:
                continue
            
            # Query for connected clauses
            clauses_query = """
            MATCH (n)-[r]-(c:Clause)
            WHERE n.id = $node_id
            RETURN DISTINCT c.clause_id as clause_id
            """
            clauses_result = client.query(clauses_query, {"node_id": node_id})
            clause_ids = [r.get("clause_id") for r in clauses_result if r.get("clause_id")]
            connected_clauses_map[node_id] = clause_ids
        
        # Re-query nodes (need to reset cursor)
        nodes_result = client.query(nodes_query, params)
        
        nodes_rows = []
        for record in nodes_result:
            node_type_str = record.get("node_type", "")
            node = dict(record.get("n", {}))
            
            if not node_type_str:
                continue
            
            try:
                node_type = NodeType(node_type_str)
            except ValueError:
                logger.warning(f"Unknown node type: {node_type_str}, skipping")
                continue
            
            node_id = node.get("id", "")
            usage_count = usage_counts.get(node_id, 0)
            
            # Get evidence text
            evidence_text = (
                node.get("evidence_text", "") or 
                node.get("content", "") or 
                node.get("description", "") or 
                node.get("definition", "") or 
                ""
            )
            evidence_first_10, evidence_last_5 = format_evidence_text(evidence_text)
            
            # Get connected clauses
            connected_clauses = connected_clauses_map.get(node_id, [])
            connected_clauses_str = aggregate_connected_clauses(connected_clauses)
            
            # Determine ontology layer
            ontology_layer = classify_ontology_layer(node_type)
            
            # Determine if ontology node
            is_ont_node = is_ontology_node(node_type, usage_count)
            
            # Determine critical importance
            critical_importance = determine_critical_importance(node_type, usage_count, is_ont_node)
            
            # Get NODE_XXXX formatted ID
            formatted_node_id = node_id_mapper.get_node_id(node_id)
            
            node_row = {
                "Node_ID": formatted_node_id,
                "Node_Label": node.get("name") or node.get("title", ""),
                "Node_Type": node_type_str,
                "Ontology_Layer": ontology_layer,
                "Definition_Source_Clause": node.get("clause_id", "") or (connected_clauses[0] if connected_clauses else ""),
                "Evidence_Text_First_10_Words": evidence_first_10,
                "Evidence_Text_Last_5_Words": evidence_last_5,
                "Page_Number": str(node.get("page_number", "")) if node.get("page_number") else "",
                "Connected_Clauses": connected_clauses_str,
                "Referential_Usage_Count": calculate_referential_usage_count(usage_count),
                "Is_Ontology_Node": "Yes" if is_ont_node else "No",
                "Critical_Importance": critical_importance,
                "Added_In_Phase": node.get("added_in_phase", "Phase 1"),
                "Notes": node.get("notes", "")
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
        # Note: edge_where_clause and edge_params are already defined above
        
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
        
        # Initialize edge property inferencer
        edge_inferencer = EdgePropertyInferencer()
        
        edges_rows = []
        edge_counter = 1
        for record in edges_result:
            edge_type_str = record.get("edge_type", "")
            source_type_str = record.get("source_type", "")
            source_id = record.get("source_id", "")
            source_name = record.get("source_name") or record.get("source_title", "")
            target_type_str = record.get("target_type", "")
            target_id = record.get("target_id", "")
            target_name = record.get("target_name") or record.get("target_title", "")
            edge_props = record.get("edge_props", {})
            clause_ref = record.get("source_clause_id") or record.get("target_clause_id", "")
            
            if not edge_type_str:
                continue
            
            try:
                edge_type = EdgeType(edge_type_str)
                source_node_type = NodeType(source_type_str) if source_type_str else None
                target_node_type = NodeType(target_type_str) if target_type_str else None
            except ValueError:
                logger.warning(f"Unknown edge/node type: {edge_type_str}/{source_type_str}/{target_type_str}")
                source_node_type = None
                target_node_type = None
                edge_type = None
            
            # Extract evidence text from edge properties
            evidence_text = edge_props.get("evidence_text", "") or edge_props.get("context", "")
            evidence_first_10, evidence_last_5 = format_evidence_text(evidence_text)
            
            # Infer edge properties if not already set
            if edge_type:
                inferred_props = edge_inferencer.infer_all_properties(
                    edge_type, source_node_type, target_node_type
                )
                cardinality = edge_props.get("cardinality") or inferred_props.get("cardinality", "1:N")
                temporal_logic = edge_props.get("temporal_logic") or inferred_props.get("temporal_logic", "Static")
                causal_dependency = edge_props.get("causal_dependency") or inferred_props.get("causal_dependency", "None")
            else:
                cardinality = edge_props.get("cardinality", "1:N")
                temporal_logic = edge_props.get("temporal_logic", "Static")
                causal_dependency = edge_props.get("causal_dependency", "None")
            
            # Get formatted node IDs (NODE_XXXX format)
            formatted_source_id = node_id_mapper.get_node_id(source_id) if source_id else source_id
            formatted_target_id = node_id_mapper.get_node_id(target_id) if target_id else target_id
            
            # Generate edge label (human-readable, lowercase with spaces)
            # Convert edge type like "DEFINED_IN" to "defined in"
            edge_label = edge_type_str.lower().replace("_", " ") if edge_type_str else ""
            
            # For some edge types, create more descriptive labels
            edge_label_map = {
                "defined_in": "defined in",
                "referenced_in": "referenced in",
                "restricted_by": "restricted by",
                "governs": "governs agreement",
                "limits": "limits warranty scope",
                "qualifies": "qualifies warranty",
                "applies_to": "applies to asset",
                "has_synonym": "has synonym",
                "belongs_to_domain": "belongs to domain",
                "anchors": "anchors node",
                "triggers": "triggers condition",
                "party_to": "party to agreement",
                "guarantees": "guarantees seller obligations",
                "owned_by": "owned by seller",
                "governed_by": "governed by adjustment principles",
                "included_in": "included in adjustment",
                "obligated_to": "obligated to pay",
                "survives_until": "survives until time period",
                "due_at": "payment due at effective time",
                "set_by": "effective time set by clause",
                "terminates_upon": "covenant terminates upon closing",
                "depends_on": "CP depends on third party consent",
                "requires_consent": "requires third party consent",
                "backed_by": "backed by seller guarantor",
                "triggered_by": "triggered by satisfied CP",
                "relates_to": "breach relates to warranty",
            }
            edge_label = edge_label_map.get(edge_label, edge_label)
            
            edge_row = {
                "Edge_ID": f"EDGE_{edge_counter:04d}",
                "Source_Node": formatted_source_id,
                "Edge_Type": edge_type_str,
                "Target_Node": formatted_target_id,
                "Edge_Label": edge_label,
                "Clause_Reference": clause_ref or "",
                "Evidence_Text_First_10_Words": evidence_first_10,
                "Evidence_Text_Last_5_Words": evidence_last_5,
                "Page_Number": str(edge_props.get("page_number", "")) if edge_props.get("page_number") else "",
                "Edge_Cardinality": cardinality,
                "Temporal_Logic": temporal_logic,
                "Causal_Dependency": causal_dependency,
                "Status": edge_props.get("status", "Phase 1"),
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

