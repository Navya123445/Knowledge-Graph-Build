"""
Ripple Change Service

Handles cascade updates when Decision Atoms change.
When a Decision Atom is updated, this service:
1. Detects which clauses are affected
2. Regenerates those clauses automatically
3. Updates the graph with new clause versions
4. Checks for cross-clause consistency
"""

from typing import List, Dict, Any, Optional
from services.ontology.ontology_service import OntologyService
from services.ontology.neo4j_client import Neo4jClient
from services.drafting.clause_reasoner import ClauseReasoner
from services.drafting.clause_agent import ClauseAgent
from services.drafting.draft_generator import DraftGenerator
from services.clause_repository import ClauseRepository
from config.schemas import DecisionAtom
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class RippleChangeService:
    """
    Service for handling ripple changes when Decision Atoms are updated.
    
    Implements the complete workflow:
    1. Update Decision Atom in graph
    2. Detect affected clauses
    3. Regenerate affected clauses
    4. Update graph with new clause versions
    5. Check consistency
    """
    
    def __init__(
        self,
        ontology_service: Optional[OntologyService] = None,
        neo4j_client: Optional[Neo4jClient] = None,
        clause_reasoner: Optional[ClauseReasoner] = None,
        clause_agent: Optional[ClauseAgent] = None,
        draft_generator: Optional[DraftGenerator] = None
    ):
        """
        Initialize Ripple Change Service.
        
        Args:
            ontology_service: Optional OntologyService instance
            neo4j_client: Optional Neo4jClient instance
            clause_reasoner: Optional ClauseReasoner instance
            clause_agent: Optional ClauseAgent instance
            draft_generator: Optional DraftGenerator instance
        """
        self.ontology_service = ontology_service or OntologyService(neo4j_client)
        self.neo4j = neo4j_client or self.ontology_service.neo4j
        self.clause_reasoner = clause_reasoner or ClauseReasoner()
        self.clause_agent = clause_agent or ClauseAgent(neo4j_client=neo4j_client)
        self.draft_generator = draft_generator or DraftGenerator()
        logger.info("RippleChangeService initialized")
    
    def update_decision_atom_with_cascade(
        self,
        matter_id: str,
        atom_id: str,
        new_value: Any,
        tenant_id: Optional[str] = None,
        user_id: Optional[str] = None,
        auto_regenerate: bool = True
    ) -> Dict[str, Any]:
        """
        Update a Decision Atom and trigger cascade regeneration of affected clauses.
        
        This is the main entry point for ripple change workflow.
        
        Args:
            matter_id: Matter identifier
            atom_id: Decision Atom identifier
            new_value: New value for the Decision Atom
            tenant_id: Optional tenant identifier
            user_id: Optional user identifier for provenance
            auto_regenerate: Whether to automatically regenerate affected clauses (default: True)
        
        Returns:
            Dictionary containing:
            - updated_atom: Updated Decision Atom info
            - affected_clauses: List of affected clause IDs
            - regenerated_clauses: List of regenerated clauses (if auto_regenerate=True)
            - consistency_check: Consistency check results
            - metadata: Processing metadata
        """
        logger.info(f"Updating Decision Atom {atom_id} with cascade for matter {matter_id}")
        
        try:
            # Step 1: Get current Decision Atom
            all_atoms = self.ontology_service.get_matter_deal_facts(matter_id, tenant_id=tenant_id)
            changed_atom = None
            for atom in all_atoms:
                if atom.atom_id == atom_id:
                    changed_atom = atom
                    break
            
            if not changed_atom:
                raise ValueError(f"Decision Atom {atom_id} not found in matter {matter_id}")
            
            old_value = changed_atom.value
            logger.info(f"Decision Atom {atom_id}: {changed_atom.name} = {old_value} → {new_value}")
            
            # Step 2: Update Decision Atom in graph
            updated_atom = self._update_decision_atom_in_graph(
                atom_id=atom_id,
                new_value=new_value,
                tenant_id=tenant_id
            )
            
            # Step 3: Get updated Decision Atoms list
            updated_atoms = self.ontology_service.get_matter_deal_facts(matter_id, tenant_id=tenant_id)
            
            # Update the changed atom in the list
            for i, atom in enumerate(updated_atoms):
                if atom.atom_id == atom_id:
                    # Create updated atom with new value
                    updated_atom_obj = DecisionAtom(
                        atom_id=atom.atom_id,
                        name=atom.name,
                        value=new_value,
                        value_type=atom.value_type,
                        source_type=atom.source_type,
                        confidence_score=atom.confidence_score,
                        matter_id=atom.matter_id,
                        clause_id=atom.clause_id,
                        tenant_id=atom.tenant_id,
                        created_at=atom.created_at,
                        updated_at=datetime.now(),
                        source_ref=atom.source_ref,
                        metadata=atom.metadata
                    )
                    updated_atoms[i] = updated_atom_obj
                    changed_atom = updated_atom_obj
                    break
            
            # Step 4: Detect affected clauses
            affected_clause_ids = self.clause_reasoner.get_affected_clauses(
                changed_atom=changed_atom,
                all_atoms=updated_atoms
            )
            
            logger.info(f"Found {len(affected_clause_ids)} affected clauses")
            
            # Step 5: Regenerate affected clauses (if auto_regenerate=True)
            regenerated_clauses = []
            if auto_regenerate and affected_clause_ids:
                regenerated_clauses = self._regenerate_affected_clauses(
                    matter_id=matter_id,
                    affected_clause_ids=affected_clause_ids,
                    updated_atoms=updated_atoms,
                    tenant_id=tenant_id,
                    user_id=user_id
                )
            
            # Step 6: Check consistency after changes
            consistency_check = self._check_consistency_after_changes(
                matter_id=matter_id,
                updated_atoms=updated_atoms,
                tenant_id=tenant_id
            )
            
            # Step 7: Build result
            result = {
                "updated_atom": {
                    "atom_id": atom_id,
                    "name": changed_atom.name,
                    "old_value": old_value,
                    "new_value": new_value,
                    "value_type": changed_atom.value_type
                },
                "affected_clauses": [
                    {
                        "clause_id": clause_id,
                        "regenerated": clause_id in [c["clause_id"] for c in regenerated_clauses]
                    }
                    for clause_id in affected_clause_ids
                ],
                "regenerated_clauses": regenerated_clauses,
                "consistency_check": consistency_check,
                "metadata": {
                    "matter_id": matter_id,
                    "atom_id": atom_id,
                    "auto_regenerate": auto_regenerate,
                    "affected_count": len(affected_clause_ids),
                    "regenerated_count": len(regenerated_clauses),
                    "timestamp": datetime.now().isoformat(),
                    "user_id": user_id
                }
            }
            
            logger.info(f"✅ Ripple change complete: {len(affected_clause_ids)} affected, {len(regenerated_clauses)} regenerated")
            return result
            
        except Exception as e:
            logger.error(f"Error in ripple change workflow: {e}", exc_info=True)
            raise
    
    def _update_decision_atom_in_graph(
        self,
        atom_id: str,
        new_value: Any,
        tenant_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Update Decision Atom value in Neo4j graph.
        
        Args:
            atom_id: Decision Atom identifier
            new_value: New value
            tenant_id: Optional tenant identifier
        
        Returns:
            Updated atom data
        """
        logger.info(f"Updating Decision Atom {atom_id} in graph")
        
        query = """
        MATCH (a:DecisionAtom {atom_id: $atom_id})
        SET a.value = $new_value,
            a.updated_at = datetime()
        RETURN a.atom_id as atom_id,
               a.name as name,
               a.value as value,
               a.value_type as value_type
        """
        
        params = {
            "atom_id": atom_id,
            "new_value": str(new_value)  # Neo4j stores as string
        }
        
        if tenant_id:
            query = """
            MATCH (a:DecisionAtom {atom_id: $atom_id, tenant_id: $tenant_id})
            SET a.value = $new_value,
                a.updated_at = datetime()
            RETURN a.atom_id as atom_id,
                   a.name as name,
                   a.value as value,
                   a.value_type as value_type
            """
            params["tenant_id"] = tenant_id
        
        try:
            results = self.neo4j.query(query, params)
            if results:
                return dict(results[0])
            else:
                raise ValueError(f"Decision Atom {atom_id} not found in graph")
        except Exception as e:
            logger.error(f"Error updating Decision Atom in graph: {e}", exc_info=True)
            raise
    
    def _regenerate_affected_clauses(
        self,
        matter_id: str,
        affected_clause_ids: List[str],
        updated_atoms: List[DecisionAtom],
        tenant_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Regenerate affected clauses using ClauseAgent.
        
        Args:
            matter_id: Matter identifier
            affected_clause_ids: List of clause IDs to regenerate
            updated_atoms: Updated Decision Atoms list
            tenant_id: Optional tenant identifier
            user_id: Optional user identifier
        
        Returns:
            List of regenerated clause dictionaries
        """
        logger.info(f"Regenerating {len(affected_clause_ids)} affected clauses")
        
        regenerated = []
        
        # Get clause types for each affected clause
        clause_type_map = self._get_clause_types_for_clauses(affected_clause_ids)
        
        for clause_id in affected_clause_ids:
            try:
                clause_type = clause_type_map.get(clause_id, "indemnity_cap")  # Default
                
                logger.info(f"Regenerating clause {clause_id} (type: {clause_type})")
                
                # Regenerate using ClauseAgent
                result = self.clause_agent.generate_clause_for_matter(
                    matter_id=matter_id,
                    clause_type=clause_type,
                    max_tokens=2000
                )
                
                # Update clause in graph
                self._update_clause_in_graph(
                    clause_id=clause_id,
                    new_content=result["clause_text"],
                    tenant_id=tenant_id,
                    user_id=user_id
                )
                
                regenerated.append({
                    "clause_id": clause_id,
                    "clause_type": clause_type,
                    "clause_text": result["clause_text"],
                    "metadata": result["metadata"],
                    "regenerated_at": datetime.now().isoformat()
                })
                
                logger.info(f"✅ Regenerated clause {clause_id}")
                
            except Exception as e:
                logger.error(f"Error regenerating clause {clause_id}: {e}", exc_info=True)
                regenerated.append({
                    "clause_id": clause_id,
                    "error": str(e),
                    "regenerated": False
                })
        
        return regenerated
    
    def _get_clause_types_for_clauses(self, clause_ids: List[str]) -> Dict[str, str]:
        """
        Get clause types for given clause IDs from graph.
        
        Args:
            clause_ids: List of clause IDs
        
        Returns:
            Dictionary mapping clause_id to clause_type
        """
        if not clause_ids:
            return {}
        
        query = """
        MATCH (c:Clause)
        WHERE c.clause_id IN $clause_ids
        RETURN c.clause_id as clause_id, c.clause_type as clause_type
        """
        
        try:
            results = self.neo4j.query(query, {"clause_ids": clause_ids})
            return {r["clause_id"]: r.get("clause_type", "indemnity_cap") for r in results}
        except Exception as e:
            logger.warning(f"Error getting clause types: {e}")
            return {}
    
    def _update_clause_in_graph(
        self,
        clause_id: str,
        new_content: str,
        tenant_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> None:
        """
        Update clause content in Neo4j graph with new version.
        
        Args:
            clause_id: Clause identifier
            new_content: New clause content
            tenant_id: Optional tenant identifier
            user_id: Optional user identifier
        """
        logger.info(f"Updating clause {clause_id} in graph")
        
        query = """
        MATCH (c:Clause {clause_id: $clause_id})
        SET c.content = $new_content,
            c.updated_at = datetime(),
            c.version_number = COALESCE(c.version_number, 0) + 1,
            c.regenerated_by = $user_id,
            c.regenerated_at = datetime()
        RETURN c.clause_id as clause_id
        """
        
        params = {
            "clause_id": clause_id,
            "new_content": new_content[:5000],  # Limit content length
            "user_id": user_id or "system"
        }
        
        if tenant_id:
            query = """
            MATCH (c:Clause {clause_id: $clause_id, tenant_id: $tenant_id})
            SET c.content = $new_content,
                c.updated_at = datetime(),
                c.version_number = COALESCE(c.version_number, 0) + 1,
                c.regenerated_by = $user_id,
                c.regenerated_at = datetime()
            RETURN c.clause_id as clause_id
            """
            params["tenant_id"] = tenant_id
        
        try:
            self.neo4j.query(query, params)
            logger.info(f"✅ Updated clause {clause_id} in graph")
        except Exception as e:
            logger.error(f"Error updating clause in graph: {e}", exc_info=True)
            raise
    
    def _check_consistency_after_changes(
        self,
        matter_id: str,
        updated_atoms: List[DecisionAtom],
        tenant_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Check cross-clause consistency after ripple changes.
        
        Args:
            matter_id: Matter identifier
            updated_atoms: Updated Decision Atoms list
            tenant_id: Optional tenant identifier
        
        Returns:
            Consistency check results
        """
        logger.info("Checking consistency after ripple changes")
        
        try:
            # Detect dependencies and inconsistencies
            dependencies = self.clause_reasoner.detect_dependencies(updated_atoms)
            inconsistencies = self.clause_reasoner.detect_inconsistencies(updated_atoms)
            
            return {
                "consistent": len(inconsistencies) == 0,
                "dependencies_checked": len(dependencies),
                "inconsistencies_found": len(inconsistencies),
                "inconsistencies": inconsistencies,
                "dependencies": dependencies
            }
        except Exception as e:
            logger.error(f"Error checking consistency: {e}", exc_info=True)
            return {
                "consistent": False,
                "error": str(e),
                "dependencies_checked": 0,
                "inconsistencies_found": 0
            }
    
    def get_impact_analysis(
        self,
        matter_id: str,
        atom_name: str,
        new_value: Any,
        tenant_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Analyze impact of changing a Decision Atom without actually updating it.
        
        Useful for previewing what would happen before making the change.
        
        Args:
            matter_id: Matter identifier
            atom_name: Name of Decision Atom to change
            new_value: Proposed new value
            tenant_id: Optional tenant identifier
        
        Returns:
            Impact analysis dictionary
        """
        logger.info(f"Analyzing impact of changing {atom_name} to {new_value}")
        
        try:
            # Get current Decision Atoms
            current_atoms = self.ontology_service.get_matter_deal_facts(matter_id, tenant_id=tenant_id)
            
            # Find the atom to change
            changed_atom = None
            for atom in current_atoms:
                if atom.name == atom_name:
                    changed_atom = atom
                    break
            
            if not changed_atom:
                raise ValueError(f"Decision Atom {atom_name} not found in matter {matter_id}")
            
            # Create hypothetical updated atom
            from copy import deepcopy
            updated_atoms = deepcopy(current_atoms)
            for i, atom in enumerate(updated_atoms):
                if atom.name == atom_name:
                    updated_atom = DecisionAtom(
                        atom_id=atom.atom_id,
                        name=atom.name,
                        value=new_value,
                        value_type=atom.value_type,
                        source_type=atom.source_type,
                        confidence_score=atom.confidence_score,
                        matter_id=atom.matter_id,
                        clause_id=atom.clause_id,
                        tenant_id=atom.tenant_id,
                        created_at=atom.created_at,
                        updated_at=datetime.now(),
                        source_ref=atom.source_ref,
                        metadata=atom.metadata
                    )
                    updated_atoms[i] = updated_atom
                    changed_atom = updated_atom
                    break
            
            # Detect affected clauses
            affected_clause_ids = self.clause_reasoner.get_affected_clauses(
                changed_atom=changed_atom,
                all_atoms=updated_atoms
            )
            
            # Check for inconsistencies
            inconsistencies = self.clause_reasoner.detect_inconsistencies(updated_atoms)
            
            return {
                "atom_name": atom_name,
                "old_value": changed_atom.value if changed_atom else None,
                "new_value": new_value,
                "affected_clauses_count": len(affected_clause_ids),
                "affected_clause_ids": affected_clause_ids,
                "would_have_inconsistencies": len(inconsistencies) > 0,
                "inconsistencies": inconsistencies,
                "preview": True
            }
            
        except Exception as e:
            logger.error(f"Error in impact analysis: {e}", exc_info=True)
            raise

