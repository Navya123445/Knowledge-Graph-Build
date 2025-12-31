"""
Neo4j Client for Matter Graph Operations

Handles connection management, CRUD operations, and schema initialization
for the Neo4j knowledge graph database.
"""

from typing import Dict, Any, List, Optional, Tuple
from neo4j import GraphDatabase, Driver, Session
from config.settings import NEO4J_URI, NEO4J_API_KEY, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE, NEO4J_MAX_CONNECTION_POOL_SIZE
from config.ontology_schema import NodeType, EdgeType
import logging
import time
import json

logger = logging.getLogger(__name__)


class Neo4jClient:
    """
    Neo4j client for Matter Graph operations.
    
    Handles:
    - Connection management with API key authentication
    - Node and relationship creation
    - Cypher query execution
    - Schema initialization (constraints and indexes)
    """
    
    def __init__(
        self,
        uri: Optional[str] = None,
        api_key: Optional[str] = None,
        database: Optional[str] = None
    ):
        """
        Initialize Neo4j client.
        
        Args:
            uri: Neo4j connection URI (defaults to NEO4J_URI from settings)
            api_key: Neo4j API key (defaults to NEO4J_API_KEY from settings)
            database: Database name (defaults to NEO4J_DATABASE from settings)
        """
        self.uri = uri or NEO4J_URI
        self.api_key = api_key or NEO4J_API_KEY
        self.database = database or NEO4J_DATABASE
        self.driver: Optional[Driver] = None
        self._circuit_breaker_open = False  # Circuit breaker for transaction log errors
        self._transaction_log_error_count = 0
        self._max_transaction_errors = 5  # Stop after 5 consecutive errors
        
        if not self.uri:
            logger.warning("NEO4J_URI not set. Neo4j operations will fail until configured.")
        if not self.api_key and not NEO4J_PASSWORD:
            logger.warning("Neither NEO4J_API_KEY nor NEO4J_PASSWORD set. Neo4j operations will fail until configured.")
    
    def connect(self) -> bool:
        """
        Establish connection to Neo4j database.
        
        Supports both API key authentication (for cloud) and basic auth (for local).
        
        Returns:
            True if connection successful, False otherwise
        """
        try:
            if not self.uri:
                logger.error("Cannot connect: NEO4J_URI not configured")
                return False
            
            # Determine authentication method
            username = None
            password = None
            
            # Priority 1: Use USER/PASSWORD from settings (for local qlaws-graph compatibility)
            # This takes priority for local development
            if NEO4J_PASSWORD and NEO4J_PASSWORD != "your-neo4j-api-key":
                username = NEO4J_USER
                password = NEO4J_PASSWORD
            # Priority 2: Use API key if provided and not a placeholder
            elif self.api_key and self.api_key != "your-neo4j-api-key" and self.api_key.strip():
                # Parse API key (format: "username:password" or just password for cloud)
                if ":" in self.api_key:
                    username, password = self.api_key.split(":", 1)
                else:
                    # For Neo4j Aura, API key is just the password
                    username = "neo4j"
                    password = self.api_key
            else:
                logger.error("Cannot connect: Neither NEO4J_API_KEY nor NEO4J_PASSWORD configured properly")
                return False
            
            self.driver = GraphDatabase.driver(
                self.uri,
                auth=(username, password),
                max_connection_pool_size=NEO4J_MAX_CONNECTION_POOL_SIZE
            )
            
            # Verify connectivity
            self.driver.verify_connectivity()
            logger.info(f"Successfully connected to Neo4j database: {self.database}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect to Neo4j: {e}")
            self.driver = None
            return False
    
    def close(self):
        """Close the Neo4j driver connection."""
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")
    
    def test_connection(self) -> bool:
        """
        Test Neo4j connection.
        
        Returns:
            True if connection is working, False otherwise
        """
        try:
            if not self.driver:
                if not self.connect():
                    return False
            
            with self.driver.session(database=self.database) as session:
                result = session.run("RETURN 1 as test")
                result.single()
                logger.info("Neo4j connection test successful")
                return True
                
        except Exception as e:
            logger.error(f"Neo4j connection test failed: {e}")
            return False
    
    def check_transaction_log_health(self) -> Tuple[bool, Optional[str]]:
        """
        Check if Neo4j transaction log is healthy by attempting a simple write.
        
        Returns:
            (is_healthy: bool, error_message: Optional[str])
        """
        if self._circuit_breaker_open:
            return (False, "Circuit breaker is OPEN - Neo4j transaction log is broken. Database needs repair.")
        
        try:
            if not self.driver:
                if not self.connect():
                    return (False, "Cannot connect to Neo4j")
            
            # Try a simple write operation to test transaction log
            with self.driver.session(database=self.database) as session:
                # Create a temporary test node
                result = session.run(
                    "CREATE (t:__HealthCheck__ {timestamp: timestamp(), test: true}) RETURN t",
                    {}
                )
                result.consume()  # Consume the result
                
                # Clean up test node
                session.run("MATCH (t:__HealthCheck__) DELETE t", {})
                
                # Reset error count on success
                self._transaction_log_error_count = 0
                return (True, None)
                
        except Exception as e:
            error_str = str(e)
            is_transaction_error = "TransactionLogError" in error_str or "Could not append transaction" in error_str
            
            if is_transaction_error:
                self._transaction_log_error_count += 1
                
                # Extract transaction IDs from error if available
                import re
                tx_match = re.search(r'Transaction #(\d+)', error_str)
                committed_match = re.search(r'latest committed transaction id when started was (\d+)', error_str)
                
                error_msg = "Neo4j transaction log error detected. "
                if tx_match and committed_match:
                    tx_id = int(tx_match.group(1))
                    committed_id = int(committed_match.group(1))
                    gap = tx_id - committed_id
                    error_msg += f"Transaction gap: {gap} (trying {tx_id}, last committed {committed_id}). "
                
                error_msg += "The database transaction log is stuck or corrupted."
                
                if self._transaction_log_error_count >= self._max_transaction_errors:
                    self._circuit_breaker_open = True
                    error_msg += "\n\n🔴 CIRCUIT BREAKER OPEN - Stopping all write operations."
                    error_msg += "\n\nTo fix this issue:"
                    error_msg += "\n1. Stop Neo4j server"
                    error_msg += "\n2. Check Neo4j logs for transaction log errors"
                    error_msg += "\n3. Check disk space (transaction log may be full)"
                    error_msg += "\n4. Consider resetting the database or restoring from backup"
                    error_msg += "\n5. Restart Neo4j server"
                    error_msg += "\n\nAfter fixing, restart the pipeline."
                
                return (False, error_msg)
            else:
                return (False, f"Neo4j health check failed: {error_str}")
    
    def create_node(
        self,
        node_type: NodeType,
        properties: Dict[str, Any],
        label: Optional[str] = None
    ) -> Optional[str]:
        """
        Create a node in Neo4j using MERGE to prevent duplicates.
        
        Args:
            node_type: NodeType enum value
            properties: Dictionary of node properties
            label: Optional custom label (defaults to node_type value)
        
        Returns:
            Node ID if successful, None otherwise
        """
        # Circuit breaker check
        if self._circuit_breaker_open:
            logger.error("🔴 Cannot create node: Circuit breaker is OPEN - Neo4j transaction log is broken")
            return None
        
        if not self.driver:
            if not self.connect():
                logger.error("Cannot create node: Not connected to Neo4j")
                return None
        
        label = label or node_type.value
        
        # Map node types to their unique property names (based on constraints)
        unique_property_map = {
            "Matter": "matter_id",
            "Document": "document_id",  # Also has doc_id, but document_id is primary
            "Clause": "clause_id",
            "DefinedTerm": "name",
            "LegalConcept": "name",
            "EconomicTerm": "name",
            "Obligation": "obligation_id",
            "ObligationSet": "obligation_set_id",
            "Party": "party_id",
            "LegalEntity": "entity_id",
            "Qualifier": "qualifier_id",
            "TimingConcept": "timing_id",
            "EventConcept": "event_id",
            "ContractualObject": "object_id",  # Use object_id for MERGE (each instance gets unique object_id)
            "DeliverableObject": "deliverable_id",
            "DecisionAtom": "atom_id",
            "Policy": "policy_id",
            "Condition": "condition_id",
            "Indemnity": "indemnity_id",
            "Warranty": "warranty_id",
            "ContextualConcept": "name",  # Assuming name-based uniqueness
            "MetaConcept": "name",
        }
        
        try:
            # Serialize nested dictionaries (like metadata) to JSON strings
            # Neo4j doesn't accept nested dictionaries as property values
            serialized_properties = {}
            for key, value in properties.items():
                if isinstance(value, dict):
                    # Convert dictionary to JSON string
                    serialized_properties[key] = json.dumps(value)
                elif isinstance(value, list):
                    # Check if list contains dictionaries
                    if value and isinstance(value[0], dict):
                        serialized_properties[key] = json.dumps(value)
                    else:
                        serialized_properties[key] = value
                else:
                    serialized_properties[key] = value
            
            # Determine unique property for MERGE
            unique_prop = unique_property_map.get(label, "id")  # Default to "id" if not mapped
            
            # Check if unique property exists in properties
            if unique_prop not in serialized_properties:
                # Fallback: try to find a unique property
                if "name" in serialized_properties:
                    unique_prop = "name"
                elif "id" in serialized_properties:
                    unique_prop = "id"
                else:
                    # If no unique property found, use CREATE (original behavior)
                    logger.warning(f"No unique property found for {label}, using CREATE instead of MERGE")
                    with self.driver.session(database=self.database) as session:
                        props_str = ", ".join([f"{k}: ${k}" for k in serialized_properties.keys()])
                        query = f"CREATE (n:{label} {{{props_str}}}) RETURN n.id as id"
                        result = session.run(query, serialized_properties)
                        record = result.single()
                        if record:
                            node_id = record["id"]
                            logger.debug(f"Created {label} node: {node_id}")
                            return node_id
                        return None
            
            with self.driver.session(database=self.database) as session:
                # Use MERGE to create or get existing node based on unique property
                # ON CREATE sets all properties when node is created
                # ON MATCH updates properties if node already exists
                props_str = ", ".join([f"{k}: ${k}" for k in serialized_properties.keys()])
                query = f"""
                    MERGE (n:{label} {{{unique_prop}: ${unique_prop}}})
                    ON CREATE SET n += {{{props_str}}}
                    ON MATCH SET n += {{{props_str}}}
                    RETURN n.id as id
                """
                
                result = session.run(query, serialized_properties)
                record = result.single()
                
                if record:
                    node_id = record["id"]
                    logger.debug(f"Merged {label} node: {node_id} (unique: {unique_prop}={serialized_properties.get(unique_prop)})")
                    return node_id
                else:
                    logger.warning(f"Failed to merge {label} node: No ID returned")
                    return None
                    
        except Exception as e:
            # Check if it's a constraint violation (node already exists)
            error_str = str(e)
            if "already exists" in error_str.lower() or "constraint" in error_str.lower():
                # Try to get existing node
                try:
                    unique_prop = unique_property_map.get(label, "id")
                    if unique_prop in properties:
                        with self.driver.session(database=self.database) as session:
                            query = f"MATCH (n:{label} {{{unique_prop}: ${unique_prop}}}) RETURN n.id as id"
                            result = session.run(query, {unique_prop: properties[unique_prop]})
                            record = result.single()
                            if record:
                                node_id = record["id"]
                                logger.debug(f"Node {label} already exists: {node_id}")
                                return node_id
                except Exception as e2:
                    logger.debug(f"Could not retrieve existing node: {e2}")
            
            logger.error(f"Error creating {label} node: {e}")
            return None
    
    def create_relationship(
        self,
        source_id: str,
        target_id: str,
        edge_type: EdgeType,
        source_label: NodeType,
        target_label: NodeType,
        properties: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Create a relationship (edge) between two nodes.
        
        Args:
            source_id: Source node ID
            target_id: Target node ID
            edge_type: EdgeType enum value
            source_label: Source node type
            target_label: Target node type
            properties: Optional relationship properties
        
        Returns:
            True if successful, False otherwise
        """
        if not self.driver:
            if not self.connect():
                logger.error("Cannot create relationship: Not connected to Neo4j")
                return False
        
        properties = properties or {}
        
        try:
            # Serialize nested dictionaries to JSON strings
            serialized_properties = {}
            for key, value in properties.items():
                if isinstance(value, dict):
                    serialized_properties[key] = json.dumps(value)
                elif isinstance(value, list) and value and isinstance(value[0], dict):
                    serialized_properties[key] = json.dumps(value)
                else:
                    serialized_properties[key] = value
            
            with self.driver.session(database=self.database) as session:
                # Build Cypher query
                rel_props = ""
                if serialized_properties:
                    rel_props = " {" + ", ".join([f"{k}: ${k}" for k in serialized_properties.keys()]) + "}"
                
                # Use the same unique property mapping as create_node for consistency
                unique_property_map = {
                    "Matter": "matter_id",
                    "Document": "document_id",
                    "Clause": "clause_id",
                    "DefinedTerm": "name",
                    "LegalConcept": "name",
                    "EconomicTerm": "name",
                    "Obligation": "obligation_id",
                    "ObligationSet": "obligation_set_id",
                    "Party": "party_id",
                    "LegalEntity": "entity_id",
                    "Qualifier": "qualifier_id",
                    "TimingConcept": "timing_id",
                    "EventConcept": "event_id",
                    "ContractualObject": "object_id",
                    "DeliverableObject": "deliverable_id",
                    "DecisionAtom": "atom_id",
                    "Policy": "policy_id",
                    "Condition": "condition_id",
                    "Indemnity": "indemnity_id",
                    "Warranty": "warranty_id",
                    "ContextualConcept": "name",
                    "MetaConcept": "name",
                }
                
                # Get unique property for source and target, with fallback to id
                source_unique_prop = unique_property_map.get(source_label.value, "id")
                target_unique_prop = unique_property_map.get(target_label.value, "id")
                
                # Build WHERE clauses that try multiple matching strategies
                # Try unique property first, then id, then other common properties
                source_conditions = [f"a.{source_unique_prop} = $source_id"]
                if source_unique_prop != "id":
                    source_conditions.append("a.id = $source_id")
                # Add specific property checks for common types
                if source_label == NodeType.DECISION_ATOM:
                    source_conditions.append("a.atom_id = $source_id")
                elif source_label == NodeType.CLAUSE:
                    source_conditions.append("a.clause_id = $source_id")
                
                target_conditions = [f"b.{target_unique_prop} = $target_id"]
                if target_unique_prop != "id":
                    target_conditions.append("b.id = $target_id")
                # Add specific property checks for common types
                if target_label == NodeType.DECISION_ATOM:
                    target_conditions.append("b.atom_id = $target_id")
                elif target_label == NodeType.CLAUSE:
                    target_conditions.append("b.clause_id = $target_id")
                
                source_where = " OR ".join(source_conditions)
                target_where = " OR ".join(target_conditions)
                
                query = f"""
                    MATCH (a:{source_label.value})
                    WHERE {source_where}
                    MATCH (b:{target_label.value})
                    WHERE {target_where}
                    CREATE (a)-[r:{edge_type.value}{rel_props}]->(b)
                    RETURN r
                """
                
                params = {
                    "source_id": source_id,
                    "target_id": target_id,
                    **serialized_properties
                }
                
                result = session.run(query, params)
                record = result.single()
                
                if record:
                    logger.debug(f"Created {edge_type.value} relationship: {source_id} -> {target_id}")
                    return True
                else:
                    logger.warning(f"Failed to create relationship: Nodes not found (source: {source_label.value} {source_id}, target: {target_label.value} {target_id})")
                    return False
                    
        except Exception as e:
            logger.error(f"Error creating relationship: {e}")
            return False
    
    def batch_create_relationships(
        self,
        relationships: List[Dict[str, Any]],
        batch_size: int = 100
    ) -> int:
        """
        Batch create multiple relationships in a single transaction using UNWIND.
        More efficient than individual creates for large batches.
        
        Args:
            relationships: List of relationship dictionaries with keys:
                - source_id: Source node ID
                - target_id: Target node ID
                - edge_type: EdgeType enum value
                - source_label: NodeType enum value
                - target_label: NodeType enum value
                - properties: Optional relationship properties dict
            batch_size: Number of relationships to create per batch
        
        Returns:
            Number of relationships successfully created
        """
        if not self.driver:
            if not self.connect():
                logger.error("Cannot batch create relationships: Not connected to Neo4j")
                return 0
        
        if not relationships:
            return 0
        
        created_count = 0
        batch_start = time.time()
        
        # Process in batches
        for i in range(0, len(relationships), batch_size):
            batch = relationships[i:i + batch_size]
            
            try:
                batch_op_start = time.time()
                with self.driver.session(database=self.database) as session:
                    # Prepare batch data
                    batch_data = []
                    for rel in batch:
                        source_id = rel.get("source_id")
                        target_id = rel.get("target_id")
                        edge_type = rel.get("edge_type")
                        source_label = rel.get("source_label")
                        target_label = rel.get("target_label")
                        properties = rel.get("properties", {})
                        
                        if not all([source_id, target_id, edge_type, source_label, target_label]):
                            logger.warning(f"Skipping invalid relationship in batch: {rel}")
                            continue
                        
                        # Serialize properties
                        serialized_properties = {}
                        for key, value in properties.items():
                            if isinstance(value, dict):
                                serialized_properties[key] = json.dumps(value)
                            elif isinstance(value, list) and value and isinstance(value[0], dict):
                                serialized_properties[key] = json.dumps(value)
                            else:
                                serialized_properties[key] = value
                        
                        batch_data.append({
                            "source_id": source_id,
                            "target_id": target_id,
                            "edge_type": edge_type.value if hasattr(edge_type, 'value') else str(edge_type),
                            "source_label": source_label.value if hasattr(source_label, 'value') else str(source_label),
                            "target_label": target_label.value if hasattr(target_label, 'value') else str(target_label),
                            "properties": serialized_properties
                        })
                    
                    if not batch_data:
                        continue
                    
                    # Use UNWIND to process batch efficiently
                    # Note: This is a simplified version - for complex property matching,
                    # we fall back to individual creates if batch fails
                    query = """
                    UNWIND $batch AS rel
                    MATCH (a)
                    WHERE (a.id = rel.source_id OR a.document_id = rel.source_id OR a.clause_id = rel.source_id 
                           OR a.atom_id = rel.source_id OR a.matter_id = rel.source_id)
                      AND labels(a)[0] = rel.source_label
                    MATCH (b)
                    WHERE (b.id = rel.target_id OR b.document_id = rel.target_id OR b.clause_id = rel.target_id 
                           OR b.atom_id = rel.target_id OR b.matter_id = rel.target_id)
                      AND labels(b)[0] = rel.target_label
                    MERGE (a)-[r:` + rel.edge_type + `]->(b)
                    SET r += rel.properties
                    RETURN count(r) as created
                    """
                    
                    # Use transaction to batch create relationships
                    # This provides significant performance improvement over individual creates
                    tx = session.begin_transaction()
                    batch_created = 0
                    
                    for rel_data in batch_data:
                        try:
                            source_label_enum = NodeType(rel_data["source_label"])
                            target_label_enum = NodeType(rel_data["target_label"])
                            
                            # Determine property names for matching
                            source_prop = "document_id" if source_label_enum == NodeType.DOCUMENT else (
                                "clause_id" if source_label_enum == NodeType.CLAUSE else (
                                    "atom_id" if source_label_enum == NodeType.DECISION_ATOM else (
                                        "matter_id" if source_label_enum == NodeType.MATTER else "id"
                                    )
                                )
                            )
                            target_prop = "document_id" if target_label_enum == NodeType.DOCUMENT else (
                                "clause_id" if target_label_enum == NodeType.CLAUSE else (
                                    "atom_id" if target_label_enum == NodeType.DECISION_ATOM else (
                                        "matter_id" if target_label_enum == NodeType.MATTER else "id"
                                    )
                                )
                            )
                            
                            # Build WHERE clauses with fallback to id
                            source_where = f"a.{source_prop} = $source_id_{batch_created} OR a.id = $source_id_{batch_created}"
                            if source_label_enum == NodeType.DECISION_ATOM:
                                source_where = f"(a.{source_prop} = $source_id_{batch_created} OR a.id = $source_id_{batch_created} OR a.atom_id = $source_id_{batch_created})"
                            
                            target_where = f"b.{target_prop} = $target_id_{batch_created} OR b.id = $target_id_{batch_created}"
                            if target_label_enum == NodeType.DECISION_ATOM:
                                target_where = f"(b.{target_prop} = $target_id_{batch_created} OR b.id = $target_id_{batch_created} OR b.atom_id = $target_id_{batch_created})"
                            
                            # Build relationship properties
                            rel_props = ""
                            params = {
                                f"source_id_{batch_created}": rel_data["source_id"],
                                f"target_id_{batch_created}": rel_data["target_id"]
                            }
                            
                            if rel_data["properties"]:
                                prop_strs = []
                                for prop_key, prop_val in rel_data["properties"].items():
                                    param_key = f"prop_{batch_created}_{prop_key}"
                                    params[param_key] = prop_val
                                    prop_strs.append(f"{prop_key}: ${param_key}")
                                rel_props = " {" + ", ".join(prop_strs) + "}"
                            
                            batch_query = f"""
                                MATCH (a:{rel_data["source_label"]})
                                WHERE {source_where}
                                MATCH (b:{rel_data["target_label"]})
                                WHERE {target_where}
                                MERGE (a)-[r:{rel_data["edge_type"]}{rel_props}]->(b)
                            """
                            
                            tx.run(batch_query, params)
                            batch_created += 1
                        except Exception as e:
                            logger.debug(f"Failed to create relationship in batch: {e}")
                            continue
                    
                    tx.commit()
                    created_count += batch_created
                    logger.debug(f"Batch created {batch_created} relationships in transaction")
                    
            except Exception as e:
                logger.warning(f"Error in batch relationship creation (batch {i//batch_size + 1}): {e}")
                # Fall back to individual creation for this batch
                for rel in batch:
                    try:
                        if self.create_relationship(
                            source_id=rel.get("source_id"),
                            target_id=rel.get("target_id"),
                            edge_type=rel.get("edge_type"),
                            source_label=rel.get("source_label"),
                            target_label=rel.get("target_label"),
                            properties=rel.get("properties")
                        ):
                            created_count += 1
                    except Exception as e2:
                        logger.debug(f"Failed to create relationship individually: {e2}")
        
        batch_duration = time.time() - batch_start
        logger.info(f"Batch created {created_count} out of {len(relationships)} relationships in {batch_duration:.2f}s (avg: {batch_duration/max(len(relationships), 1)*1000:.1f}ms per relationship)")
        return created_count
    
    def batch_create_nodes(
        self,
        nodes: List[Dict[str, Any]],
        batch_size: int = 100
    ) -> int:
        """
        Batch create multiple nodes in a single transaction using UNWIND.
        More efficient than individual creates for large batches.
        
        Args:
            nodes: List of node dictionaries with keys:
                - node_type: NodeType enum value
                - properties: Dictionary of node properties
                - label: Optional custom label
            batch_size: Number of nodes to create per batch
        
        Returns:
            Number of nodes successfully created
        """
        # Circuit breaker check
        if self._circuit_breaker_open:
            logger.error("🔴 Cannot batch create nodes: Circuit breaker is OPEN - Neo4j transaction log is broken")
            return 0
        
        if not self.driver:
            if not self.connect():
                logger.error("Cannot batch create nodes: Not connected to Neo4j")
                return 0
        
        if not nodes:
            return 0
        
        created_count = 0
        batch_start = time.time()
        
        # Map node types to their unique property names
        unique_property_map = {
            "Matter": "matter_id",
            "Document": "document_id",
            "Clause": "clause_id",
            "DefinedTerm": "name",
            "LegalConcept": "name",
            "EconomicTerm": "name",
            "Obligation": "obligation_id",
            "ObligationSet": "obligation_set_id",
            "Party": "party_id",
            "LegalEntity": "entity_id",
            "Qualifier": "qualifier_id",
            "TimingConcept": "timing_id",
            "EventConcept": "event_id",
            "ContractualObject": "object_id",
            "DeliverableObject": "deliverable_id",
            "DecisionAtom": "atom_id",
            "Policy": "policy_id",
            "Condition": "condition_id",
            "Indemnity": "indemnity_id",
            "Warranty": "warranty_id",
            "ContextualConcept": "name",
            "MetaConcept": "name",
        }
        
        # Group nodes by label and unique property for efficient batch processing
        nodes_by_label_prop = {}
        for node_data in nodes:
            node_type = node_data.get("node_type")
            if not node_type:
                continue
            label = node_data.get("label") or (node_type.value if hasattr(node_type, 'value') else str(node_type))
            properties = node_data.get("properties", {})
            if not properties:
                continue
            
            # Determine unique property for this node
            unique_prop = unique_property_map.get(label, "id")
            if unique_prop not in properties:
                if "name" in properties:
                    unique_prop = "name"
                elif "id" in properties:
                    unique_prop = "id"
                else:
                    # Skip nodes without unique property - fallback to individual create
                    try:
                        node_id = self.create_node(node_type, properties, label)
                        if node_id:
                            created_count += 1
                    except:
                        pass
                    continue
            
            key = (label, unique_prop)
            if key not in nodes_by_label_prop:
                nodes_by_label_prop[key] = []
            nodes_by_label_prop[key].append(node_data)
        
        # Process each label+unique_prop group in batches using UNWIND
        for (label, unique_prop), label_nodes in nodes_by_label_prop.items():
            for i in range(0, len(label_nodes), batch_size):
                batch = label_nodes[i:i + batch_size]
                
                # Retry logic for transaction log errors
                max_retries = 3
                retry_delay = 1.0  # seconds
                batch_created = 0
                
                for retry in range(max_retries):
                    try:
                        with self.driver.session(database=self.database) as session:
                            # Prepare batch data for UNWIND
                            batch_data = []
                            for node_data in batch:
                                properties = node_data.get("properties", {})
                                
                                # Serialize nested dictionaries
                                serialized_properties = {}
                                for key, value in properties.items():
                                    if isinstance(value, dict):
                                        serialized_properties[key] = json.dumps(value)
                                    elif isinstance(value, list) and value and isinstance(value[0], dict):
                                        serialized_properties[key] = json.dumps(value)
                                    else:
                                        serialized_properties[key] = value
                                
                                batch_data.append(serialized_properties)
                            
                            if not batch_data:
                                break
                            
                            # Use UNWIND for true batch creation (much faster than individual queries)
                            # Get all property keys from first node (assume all nodes in batch have same properties)
                            first_node = batch_data[0]
                            all_props = list(first_node.keys())
                            
                            # Build SET clause dynamically - use apoc.map.setProperties for dynamic properties
                            # Or use a simpler approach: set each property individually
                            set_clauses = []
                            for prop in all_props:
                                if prop != unique_prop:  # Don't set unique prop in SET clause (it's in MERGE)
                                    set_clauses.append(f"n.{prop} = node.{prop}")
                            set_clause = ", ".join(set_clauses) if set_clauses else ""
                            
                            # Use UNWIND with proper property access
                            query = f"""
                            UNWIND $batch AS node
                            MERGE (n:{label} {{{unique_prop}: node.{unique_prop}}})
                            """
                            if set_clause:
                                query += f"""
                            ON CREATE SET {set_clause}
                            ON MATCH SET {set_clause}
                            """
                            query += """
                            RETURN count(n) as created
                            """
                            
                            result = session.run(query, {"batch": batch_data})
                            record = result.single()
                            if record:
                                batch_created = record["created"] or 0
                                created_count += batch_created
                                logger.debug(f"Batch created {batch_created} {label} nodes (batch {i//batch_size + 1})")
                                break  # Success, exit retry loop
                        
                    except Exception as e:
                        error_str = str(e)
                        is_transaction_error = "TransactionLogError" in error_str or "Could not append transaction" in error_str
                        
                        if is_transaction_error:
                            self._transaction_log_error_count += 1
                            
                            # Extract transaction IDs from error if available
                            import re
                            tx_match = re.search(r'Transaction #(\d+)', error_str)
                            committed_match = re.search(r'latest committed transaction id when started was (\d+)', error_str)
                            
                            if tx_match and committed_match:
                                tx_id = int(tx_match.group(1))
                                committed_id = int(committed_match.group(1))
                                gap = tx_id - committed_id
                                logger.error(f"🔴 Transaction log error: Gap of {gap} transactions (trying {tx_id}, last committed {committed_id})")
                            
                            if self._transaction_log_error_count >= self._max_transaction_errors:
                                self._circuit_breaker_open = True
                                logger.error("=" * 80)
                                logger.error("🔴 CIRCUIT BREAKER OPENED - Neo4j transaction log is broken")
                                logger.error("=" * 80)
                                logger.error("Stopping all write operations to prevent further errors.")
                                logger.error("\nTo fix this issue:")
                                logger.error("1. Stop Neo4j server")
                                logger.error("2. Check Neo4j logs for transaction log errors")
                                logger.error("3. Check disk space (transaction log may be full)")
                                logger.error("4. Consider resetting the database or restoring from backup")
                                logger.error("5. Restart Neo4j server")
                                logger.error("=" * 80)
                                return created_count  # Return what we've created so far
                            
                            if retry < max_retries - 1:
                                logger.warning(f"Neo4j transaction log error (attempt {retry + 1}/{max_retries}): {error_str[:200]}")
                                logger.info(f"Retrying batch creation after {retry_delay}s delay...")
                                time.sleep(retry_delay)
                                retry_delay *= 2  # Exponential backoff
                                continue
                            else:
                                # Final retry failed
                                logger.error(f"Error in batch node creation for {label}: {e}")
                                logger.error("⚠️ Neo4j transaction log error - database may need attention. Check Neo4j logs and disk space.")
                                
                                # Don't fallback - circuit breaker will stop further attempts
                                if self._circuit_breaker_open:
                                    return created_count
                                
                                # Fallback to individual creates for this batch (only if circuit breaker not open)
                                logger.warning(f"Falling back to individual creates for {len(batch)} {label} nodes")
                        else:
                            # Non-transaction error
                            logger.error(f"Error in batch node creation for {label}: {e}")
                            # Fallback to individual creates for this batch
                            logger.warning(f"Falling back to individual creates for {len(batch)} {label} nodes")
                            for node_data in batch:
                                try:
                                    node_type = node_data.get("node_type")
                                    properties = node_data.get("properties", {})
                                    if node_type and properties:
                                        # Add retry for individual creates too
                                        for individual_retry in range(2):
                                            try:
                                                node_id = self.create_node(node_type, properties, label)
                                                if node_id:
                                                    created_count += 1
                                                    break
                                            except Exception as e2:
                                                if "TransactionLogError" in str(e2) and individual_retry < 1:
                                                    time.sleep(0.5)
                                                    continue
                                                else:
                                                    logger.warning(f"Failed to create node individually: {e2}")
                                                    break
                                except Exception as e2:
                                    logger.warning(f"Failed to create node individually: {e2}")
                            break  # Exit retry loop
        
        batch_duration = time.time() - batch_start
        logger.info(f"Batch created {created_count} out of {len(nodes)} nodes in {batch_duration:.2f}s (avg: {batch_duration/max(len(nodes), 1)*1000:.1f}ms per node)")
        return created_count
    
    def query(
        self,
        cypher_query: str,
        parameters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Execute a Cypher query and return results.
        
        Args:
            cypher_query: Cypher query string
            parameters: Optional query parameters
        
        Returns:
            List of result records as dictionaries
        """
        if not self.driver:
            if not self.connect():
                logger.error("Cannot execute query: Not connected to Neo4j")
                return []
        
        parameters = parameters or {}
        
        try:
            query_start = time.time()
            with self.driver.session(database=self.database) as session:
                result = session.run(cypher_query, parameters)
                records = []
                
                for record in result:
                    # Convert record to dictionary
                    record_dict = {}
                    for key in record.keys():
                        record_dict[key] = record[key]
                    records.append(record_dict)
                
                query_duration = time.time() - query_start
                # Log slow queries (>0.1s) for performance monitoring
                if query_duration > 0.1:
                    logger.debug(f"Neo4j query took {query_duration:.3f}s, returned {len(records)} records")
                else:
                    logger.debug(f"Query returned {len(records)} records")
                return records
                
        except Exception as e:
            query_duration = time.time() - query_start if 'query_start' in locals() else 0
            logger.error(f"Error executing query after {query_duration:.3f}s: {e}")
            return []
    
    def initialize_schema(self) -> bool:
        """
        Initialize Neo4j schema: create constraints and indexes.
        
        This should be called once when setting up the database.
        
        Returns:
            True if schema initialization successful, False otherwise
        """
        if not self.driver:
            if not self.connect():
                logger.error("Cannot initialize schema: Not connected to Neo4j")
                return False
        
        try:
            with self.driver.session(database=self.database) as session:
                # Create unique constraints
                constraints = [
                    # Core structural nodes
                    "CREATE CONSTRAINT matter_id_unique IF NOT EXISTS FOR (m:Matter) REQUIRE m.matter_id IS UNIQUE",
                    "CREATE CONSTRAINT document_id_unique IF NOT EXISTS FOR (d:Document) REQUIRE d.document_id IS UNIQUE",
                    "CREATE CONSTRAINT clause_id_unique IF NOT EXISTS FOR (c:Clause) REQUIRE c.clause_id IS UNIQUE",
                    "CREATE CONSTRAINT schedule_id_unique IF NOT EXISTS FOR (s:Schedule) REQUIRE s.schedule_id IS UNIQUE",
                    
                    # Term and concept nodes
                    "CREATE CONSTRAINT term_name_unique IF NOT EXISTS FOR (t:Term) REQUIRE t.name IS UNIQUE",
                    "CREATE CONSTRAINT defined_term_name_unique IF NOT EXISTS FOR (dt:DefinedTerm) REQUIRE dt.name IS UNIQUE",
                    "CREATE CONSTRAINT legal_concept_name_unique IF NOT EXISTS FOR (lc:LegalConcept) REQUIRE lc.name IS UNIQUE",
                    
                    # Economic and financial nodes
                    "CREATE CONSTRAINT economic_term_name_unique IF NOT EXISTS FOR (et:EconomicTerm) REQUIRE et.name IS UNIQUE",
                    
                    # Obligation nodes
                    "CREATE CONSTRAINT obligation_id_unique IF NOT EXISTS FOR (o:Obligation) REQUIRE o.obligation_id IS UNIQUE",
                    "CREATE CONSTRAINT obligation_set_id_unique IF NOT EXISTS FOR (os:ObligationSet) REQUIRE os.obligation_set_id IS UNIQUE",
                    "CREATE CONSTRAINT covenant_id_unique IF NOT EXISTS FOR (c:Covenant) REQUIRE c.covenant_id IS UNIQUE",
                    
                    # Party and entity nodes
                    "CREATE CONSTRAINT party_id_unique IF NOT EXISTS FOR (p:Party) REQUIRE p.party_id IS UNIQUE",
                    "CREATE CONSTRAINT legal_entity_id_unique IF NOT EXISTS FOR (le:LegalEntity) REQUIRE le.entity_id IS UNIQUE",
                    
                    # Qualifier nodes
                    "CREATE CONSTRAINT qualifier_id_unique IF NOT EXISTS FOR (q:Qualifier) REQUIRE q.qualifier_id IS UNIQUE",
                    
                    # Temporal nodes
                    "CREATE CONSTRAINT timing_concept_id_unique IF NOT EXISTS FOR (tc:TimingConcept) REQUIRE tc.timing_id IS UNIQUE",
                    "CREATE CONSTRAINT event_concept_id_unique IF NOT EXISTS FOR (ec:EventConcept) REQUIRE ec.event_id IS UNIQUE",
                    
                    # Contractual object nodes
                    "CREATE CONSTRAINT contractual_object_id_unique IF NOT EXISTS FOR (co:ContractualObject) REQUIRE co.object_id IS UNIQUE",
                    "CREATE CONSTRAINT deliverable_object_id_unique IF NOT EXISTS FOR (do:DeliverableObject) REQUIRE do.deliverable_id IS UNIQUE",
                    
                    # Decision and policy nodes
                    "CREATE CONSTRAINT atom_id_unique IF NOT EXISTS FOR (a:DecisionAtom) REQUIRE a.atom_id IS UNIQUE",
                    "CREATE CONSTRAINT policy_id_unique IF NOT EXISTS FOR (p:Policy) REQUIRE p.policy_id IS UNIQUE",
                    "CREATE CONSTRAINT condition_id_unique IF NOT EXISTS FOR (c:Condition) REQUIRE c.condition_id IS UNIQUE",
                    
                    # Risk and liability nodes
                    "CREATE CONSTRAINT indemnity_id_unique IF NOT EXISTS FOR (i:Indemnity) REQUIRE i.indemnity_id IS UNIQUE",
                    "CREATE CONSTRAINT warranty_id_unique IF NOT EXISTS FOR (w:Warranty) REQUIRE w.warranty_id IS UNIQUE",
                ]
                
                # Try to create doc_id constraint separately (may fail if documents use document_id)
                # This is for qlaws-graph compatibility
                try:
                    session.run("CREATE CONSTRAINT document_doc_id_unique IF NOT EXISTS FOR (d:Document) REQUIRE d.doc_id IS UNIQUE")
                    logger.info("Created doc_id constraint for qlaws-graph compatibility")
                except Exception as e:
                    logger.debug(f"Could not create doc_id constraint (may already exist or conflict): {e}")
                
                for constraint in constraints:
                    try:
                        session.run(constraint)
                        logger.info(f"Created constraint: {constraint[:50]}...")
                    except Exception as e:
                        # Constraint might already exist, which is fine
                        logger.debug(f"Constraint creation (may already exist): {e}")
                
                # Create indexes for performance
                indexes = [
                    # Multi-tenancy and general indexes
                    "CREATE INDEX tenant_id_index IF NOT EXISTS FOR (n) ON (n.tenant_id)",
                    "CREATE INDEX matter_id_index IF NOT EXISTS FOR (n) ON (n.matter_id)",
                    "CREATE INDEX document_id_index IF NOT EXISTS FOR (n:Document) ON (n.document_id)",
                    "CREATE INDEX clause_id_index IF NOT EXISTS FOR (n:Clause) ON (n.clause_id)",
                    
                    # Document indexes
                    "CREATE INDEX document_type_index IF NOT EXISTS FOR (n:Document) ON (n.document_type)",
                    "CREATE INDEX document_client_idx IF NOT EXISTS FOR (d:Document) ON (d.client)",
                    
                    # Clause indexes
                    "CREATE INDEX clause_type_index IF NOT EXISTS FOR (n:Clause) ON (n.clause_type)",
                    
                    # Term and concept indexes
                    "CREATE INDEX term_name_idx IF NOT EXISTS FOR (t:Term) ON (t.name)",
                    "CREATE INDEX defined_term_name_idx IF NOT EXISTS FOR (dt:DefinedTerm) ON (dt.name)",
                    "CREATE INDEX legal_concept_name_idx IF NOT EXISTS FOR (lc:LegalConcept) ON (lc.name)",
                    
                    # Economic term indexes
                    "CREATE INDEX economic_term_name_idx IF NOT EXISTS FOR (et:EconomicTerm) ON (et.name)",
                    
                    # Obligation indexes
                    "CREATE INDEX obligation_party_obligor_idx IF NOT EXISTS FOR (o:Obligation) ON (o.party_obligor)",
                    "CREATE INDEX obligation_party_obligee_idx IF NOT EXISTS FOR (o:Obligation) ON (o.party_obligee)",
                    
                    # Party and entity indexes
                    "CREATE INDEX party_name_idx IF NOT EXISTS FOR (p:Party) ON (p.name)",
                    "CREATE INDEX legal_entity_name_idx IF NOT EXISTS FOR (le:LegalEntity) ON (le.name)",
                    
                    # Temporal indexes
                    "CREATE INDEX timing_concept_name_idx IF NOT EXISTS FOR (tc:TimingConcept) ON (tc.name)",
                    "CREATE INDEX event_concept_name_idx IF NOT EXISTS FOR (ec:EventConcept) ON (ec.name)",
                    
                    # DecisionAtom indexes
                    "CREATE INDEX source_type_index IF NOT EXISTS FOR (n:DecisionAtom) ON (n.source_type)",
                    "CREATE INDEX decision_atom_name_idx IF NOT EXISTS FOR (a:DecisionAtom) ON (a.name)",
                    
                    # Evidence and reference indexes (for property extraction)
                    "CREATE INDEX clause_page_number_idx IF NOT EXISTS FOR (c:Clause) ON (c.start_page)",
                    "CREATE INDEX evidence_text_idx IF NOT EXISTS FOR (n) ON (n.evidence_text) WHERE n.evidence_text IS NOT NULL",
                ]
                
                for index in indexes:
                    try:
                        session.run(index)
                        logger.info(f"Created index: {index[:50]}...")
                    except Exception as e:
                        # Index might already exist, which is fine
                        logger.debug(f"Index creation (may already exist): {e}")
                
                # Create vector index for clause embeddings (Neo4j 5.11+)
                # This enables semantic similarity search
                try:
                    from config.settings import EMBEDDING_DIMENSION
                    vector_index_query = f"""
                    CREATE VECTOR INDEX clause_embedding_index IF NOT EXISTS
                    FOR (c:Clause) ON c.embedding
                    OPTIONS {{
                        indexConfig: {{
                            `vector.dimensions`: {EMBEDDING_DIMENSION},
                            `vector.similarity_function`: 'cosine'
                        }}
                    }}
                    """
                    session.run(vector_index_query)
                    logger.info(f"Created vector index for clause embeddings (dimension: {EMBEDDING_DIMENSION})")
                except Exception as e:
                    # Vector index might not be supported in older Neo4j versions
                    logger.warning(f"Could not create vector index (Neo4j 5.11+ required): {e}")
                    logger.info("Vector search will still work but may be slower without index")
                
                logger.info("Neo4j schema initialization completed")
                return True
                
        except Exception as e:
            logger.error(f"Error initializing Neo4j schema: {e}")
            return False
    
    # ============================================================================
    # QLaws-Graph Compatible Methods
    # ============================================================================
    
    def create_document_with_terms(self, doc_id: str, title: str, client: str) -> Optional[Dict[str, Any]]:
        """
        Create a document node (compatible with qlaws-graph schema).
        
        Args:
            doc_id: Document identifier
            title: Document title
            client: Client name
        
        Returns:
            Document node data if successful, None otherwise
        """
        if not self.driver:
            if not self.connect():
                logger.error("Cannot create document: Not connected to Neo4j")
                return None
        
        try:
            query = """
            MERGE (d:Document {doc_id: $doc_id})
            ON CREATE SET d.title = $title, d.client = $client, d.created_at = datetime()
            ON MATCH SET d.updated_at = datetime()
            RETURN d
            """
            with self.driver.session(database=self.database) as session:
                result = session.run(query, doc_id=doc_id, title=title, client=client)
                record = result.single()
                if record:
                    return dict(record["d"])
                return None
        except Exception as e:
            logger.error(f"Error creating document with terms: {e}")
            return None
    
    def add_clause_with_terms(
        self,
        doc_id: str,
        clause_id: str,
        text: str,
        clause_type: str,
        terms: List[Dict[str, Any]]
    ) -> bool:
        """
        Add clause with terms (compatible with qlaws-graph).
        
        Args:
            doc_id: Document identifier
            clause_id: Clause identifier
            text: Clause text
            clause_type: Type of clause
            terms: List of term dictionaries with 'name' and optional 'definition'
        
        Returns:
            True if successful, False otherwise
        """
        if not self.driver:
            if not self.connect():
                logger.error("Cannot add clause: Not connected to Neo4j")
                return False
        
        try:
            # First, ensure document exists (using doc_id as document_id for compatibility)
            query = """
            MERGE (d:Document {doc_id: $doc_id})
            MERGE (c:Clause {clause_id: $clause_id})
            SET c.text = $text, c.type = $clause_type
            MERGE (d)-[:CONTAINS]->(c)
            RETURN d, c
            """
            with self.driver.session(database=self.database) as session:
                session.run(query, doc_id=doc_id, clause_id=clause_id, text=text, clause_type=clause_type)
                
                # Add terms to clause
                for term in terms:
                    term_name = term.get('name')
                    term_definition = term.get('definition')
                    if term_name:
                        self.add_term_to_clause(clause_id, term_name, term_definition)
                
                logger.debug(f"Added clause {clause_id} to document {doc_id} with {len(terms)} terms")
                return True
        except Exception as e:
            logger.error(f"Error adding clause with terms: {e}")
            return False
    
    def add_term_to_clause(self, clause_id: str, term_name: str, definition: Optional[str] = None) -> bool:
        """
        Add a term to a clause.
        
        Args:
            clause_id: Clause identifier
            term_name: Term name
            definition: Optional term definition
        
        Returns:
            True if successful, False otherwise
        """
        if not self.driver:
            if not self.connect():
                logger.error("Cannot add term: Not connected to Neo4j")
                return False
        
        try:
            query = """
            MATCH (c:Clause {clause_id: $clause_id})
            MERGE (t:Term {name: $name})
            ON CREATE SET t.definition = $definition
            ON MATCH SET t.definition = COALESCE($definition, t.definition)
            MERGE (c)-[:HAS_TERM]->(t)
            RETURN c, t
            """
            with self.driver.session(database=self.database) as session:
                result = session.run(query, clause_id=clause_id, name=term_name, definition=definition)
                record = result.single()
                if record:
                    logger.debug(f"Added term '{term_name}' to clause {clause_id}")
                    return True
                return False
        except Exception as e:
            logger.error(f"Error adding term to clause: {e}")
            return False
    
    def get_document_graph(self, doc_id: str) -> List[Dict[str, Any]]:
        """
        Get document graph structure (Document -> Clauses -> Terms).
        
        Compatible with qlaws-graph API.
        
        Args:
            doc_id: Document identifier
        
        Returns:
            List of records containing document, clause, and term data
        """
        if not self.driver:
            if not self.connect():
                logger.error("Cannot get document graph: Not connected to Neo4j")
                return []
        
        try:
            query = """
            MATCH (d:Document {doc_id: $doc_id})
            OPTIONAL MATCH (d)-[:CONTAINS]->(c:Clause)
            OPTIONAL MATCH (c)-[:HAS_TERM]->(t:Term)
            RETURN d, c, t
            """
            with self.driver.session(database=self.database) as session:
                result = session.run(query, doc_id=doc_id)
                records = []
                for record in result:
                    record_dict = {}
                    if record.get("d"):
                        record_dict["d"] = dict(record["d"])
                    if record.get("c"):
                        record_dict["c"] = dict(record["c"])
                    if record.get("t"):
                        record_dict["t"] = dict(record["t"])
                    records.append(record_dict)
                return records
        except Exception as e:
            logger.error(f"Error getting document graph: {e}")
            return []
    
    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
    
    def update_clause_embedding(
        self,
        clause_id: str,
        embedding: List[float]
    ) -> bool:
        """
        Update a clause node with its embedding vector.
        
        Args:
            clause_id: Clause identifier
            embedding: Embedding vector as list of floats
            
        Returns:
            True if successful, False otherwise
        """
        if not self.driver:
            if not self.connect():
                logger.error("Cannot update embedding: Not connected to Neo4j")
                return False
        
        try:
            query = """
            MATCH (c:Clause {clause_id: $clause_id})
            SET c.embedding = $embedding
            RETURN c
            """
            
            with self.driver.session(database=self.database) as session:
                result = session.run(query, {
                    "clause_id": clause_id,
                    "embedding": embedding
                })
                record = result.single()
                if record:
                    logger.debug(f"Updated embedding for clause: {clause_id}")
                    return True
                else:
                    logger.warning(f"Clause not found: {clause_id}")
                    return False
        except Exception as e:
            logger.error(f"Error updating clause embedding: {e}")
            return False

