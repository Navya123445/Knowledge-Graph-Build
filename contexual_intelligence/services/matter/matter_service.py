"""
Matter Service

Handles matter management operations using Neo4j graph database.
Provides CRUD operations for Matter nodes.
"""

from typing import List, Optional, Dict, Any
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, MatterNode
from datetime import datetime
import logging
import uuid

logger = logging.getLogger(__name__)


class MatterService:
    """
    Service for managing Matter nodes in the Neo4j graph.
    
    Provides operations to create, read, update, and list matters.
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        """
        Initialize Matter Service.
        
        Args:
            neo4j_client: Optional Neo4jClient instance. If not provided, creates a new one.
        """
        self.neo4j = neo4j_client or Neo4jClient()
    
    def create_matter(
        self,
        matter_id: str,
        tenant_id: str,
        name: str,
        client_id: Optional[str] = None,
        status: str = "active",
        description: Optional[str] = None,
        created_by: Optional[str] = None
    ) -> Optional[MatterNode]:
        """
        Create a new Matter node.
        
        Args:
            matter_id: Unique matter identifier
            tenant_id: Tenant identifier for multi-tenancy
            name: Matter name/title
            client_id: Optional client identifier
            status: Matter status (default: "active")
            description: Optional matter description
        
        Returns:
            MatterNode if successful, None otherwise
        """
        try:
            # Check if matter already exists
            existing = self.get_matter(matter_id)
            if existing:
                logger.warning(f"Matter {matter_id} already exists")
                return existing
            
            # Create MatterNode properties
            now = datetime.now().isoformat()
            matter_props = {
                "id": str(uuid.uuid4()),
                "matter_id": matter_id,
                "tenant_id": tenant_id,
                "name": name,
                "client_id": client_id,
                "status": status,
                "description": description,
                "created_at": now,
                "updated_at": now,
                "created_by": created_by,  # Track creator
                "metadata": {}
            }
            
            # Create node in Neo4j
            node_id = self.neo4j.create_node(NodeType.MATTER, matter_props)
            
            if node_id:
                logger.info(f"Created matter: {matter_id}")
                return MatterNode(**matter_props)
            else:
                logger.error(f"Failed to create matter: {matter_id}")
                return None
                
        except Exception as e:
            logger.error(f"Error creating matter {matter_id}: {e}")
            return None
    
    def get_matter(self, matter_id: str, tenant_id: Optional[str] = None) -> Optional[MatterNode]:
        """
        Get a Matter node by matter_id with optional tenant isolation.
        
        Args:
            matter_id: Matter identifier
            tenant_id: Optional tenant identifier for isolation (if provided, enforces tenant filter)
        
        Returns:
            MatterNode if found, None otherwise
        """
        try:
            if tenant_id:
                # Enforce tenant isolation
                query = """
                    MATCH (m:Matter {matter_id: $matter_id, tenant_id: $tenant_id})
                    RETURN m
                """
                params = {"matter_id": matter_id, "tenant_id": tenant_id}
            else:
                # No tenant filter (for backward compatibility)
                query = """
                    MATCH (m:Matter {matter_id: $matter_id})
                    RETURN m
                """
                params = {"matter_id": matter_id}
            
            results = self.neo4j.query(query, params)
            
            if results and len(results) > 0:
                matter_data = results[0]["m"]
                # Convert Neo4j node to MatterNode
                matter_props = dict(matter_data)
                return MatterNode(**matter_props)
            else:
                logger.debug(f"Matter not found: {matter_id} (tenant: {tenant_id})")
                return None
                
        except Exception as e:
            logger.error(f"Error getting matter {matter_id}: {e}")
            return None
    
    def list_matters(
        self,
        tenant_id: str,
        status: Optional[str] = None,
        limit: int = 100
    ) -> List[MatterNode]:
        """
        List all matters for a tenant.
        
        Args:
            tenant_id: Tenant identifier
            status: Optional status filter
            limit: Maximum number of results (default: 100)
        
        Returns:
            List of MatterNode objects
        """
        try:
            if status:
                query = """
                    MATCH (m:Matter {tenant_id: $tenant_id, status: $status})
                    RETURN m
                    ORDER BY m.created_at DESC
                    LIMIT $limit
                """
                params = {"tenant_id": tenant_id, "status": status, "limit": limit}
            else:
                query = """
                    MATCH (m:Matter {tenant_id: $tenant_id})
                    RETURN m
                    ORDER BY m.created_at DESC
                    LIMIT $limit
                """
                params = {"tenant_id": tenant_id, "limit": limit}
            
            results = self.neo4j.query(query, params)
            
            matters = []
            for result in results:
                matter_data = result["m"]
                matter_props = dict(matter_data)
                matters.append(MatterNode(**matter_props))
            
            logger.debug(f"Found {len(matters)} matters for tenant {tenant_id}")
            return matters
            
        except Exception as e:
            logger.error(f"Error listing matters for tenant {tenant_id}: {e}")
            return []
    
    def update_matter(
        self,
        matter_id: str,
        updates: Dict[str, Any]
    ) -> Optional[MatterNode]:
        """
        Update a Matter node.
        
        Args:
            matter_id: Matter identifier
            updates: Dictionary of fields to update
        
        Returns:
            Updated MatterNode if successful, None otherwise
        """
        try:
            # Get existing matter
            existing = self.get_matter(matter_id)
            if not existing:
                logger.warning(f"Cannot update: Matter {matter_id} not found")
                return None
            
            # Update fields
            updates["updated_at"] = datetime.now().isoformat()
            
            # Build SET clause for Cypher
            set_clauses = [f"m.{k} = ${k}" for k in updates.keys()]
            set_clause = ", ".join(set_clauses)
            
            query = f"""
                MATCH (m:Matter {{matter_id: $matter_id}})
                SET {set_clause}
                RETURN m
            """
            
            params = {"matter_id": matter_id, **updates}
            results = self.neo4j.query(query, params)
            
            if results and len(results) > 0:
                matter_data = results[0]["m"]
                matter_props = dict(matter_data)
                logger.info(f"Updated matter: {matter_id}")
                return MatterNode(**matter_props)
            else:
                logger.error(f"Failed to update matter: {matter_id}")
                return None
                
        except Exception as e:
            logger.error(f"Error updating matter {matter_id}: {e}")
            return None
    
    def delete_matter(self, matter_id: str) -> bool:
        """
        Delete a Matter node and all related nodes.
        
        Args:
            matter_id: Matter identifier
        
        Returns:
            True if successful, False otherwise
        """
        try:
            query = """
                MATCH (m:Matter {matter_id: $matter_id})
                DETACH DELETE m
                RETURN count(m) as deleted
            """
            
            results = self.neo4j.query(query, {"matter_id": matter_id})
            
            if results and len(results) > 0 and results[0].get("deleted", 0) > 0:
                logger.info(f"Deleted matter: {matter_id}")
                return True
            else:
                logger.warning(f"Matter not found for deletion: {matter_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error deleting matter {matter_id}: {e}")
            return False

