"""
Graph Layers Service

Combined service for managing three-layer graph architecture:
- Clause Graph (Library Layer): clause templates with InputsRequired, Dependencies, Negotiability
- Policy Graph (Firm Layer): policy rules written over graph fields

Examples:
- Clause Template: Indemnification clause with required atoms (cap, basket, survival)
- Policy Rule: Indemnity.cap <= 20% of PurchasePrice
"""

import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType

logger = logging.getLogger(__name__)


@dataclass
class ClauseTemplate:
    """Clause template definition"""
    template_id: str
    clause_type: str
    inputs_required: List[str]  # Decision atom names needed
    dependencies: List[str]  # Defined terms, cross-references
    negotiability_metadata: Dict[str, Any]  # mandatory/preferred/fallback
    template_text: Optional[str] = None
    variants: List[str] = None  # Variant template IDs
    description: Optional[str] = None


@dataclass
class PolicyRule:
    """Policy rule definition"""
    rule_id: str
    rule_name: str
    description: str
    rule_expression: str  # e.g., "Indemnity.cap <= 20% of PurchasePrice"
    scope: str  # "tenant", "matter", "global"
    tenant_id: Optional[str] = None
    severity: str = "warning"  # "warning", "error", "info"
    fallback_clause: Optional[str] = None


@dataclass
class PolicyEvaluation:
    """Policy evaluation result"""
    evaluation_id: str
    rule_id: str
    decision_atom_id: Optional[str] = None
    clause_id: Optional[str] = None
    passed: bool = False
    message: Optional[str] = None
    suggested_fallback: Optional[str] = None


class GraphLayersService:
    """
    Combined service for managing three-layer graph architecture.
    
    Provides:
    - Clause Graph (Library Layer): clause templates management
    - Policy Graph (Firm Layer): policy rules management
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        """
        Initialize Graph Layers Service.
        
        Args:
            neo4j_client: Neo4j client instance
        """
        self.neo4j = neo4j_client or Neo4jClient()
        logger.info("Graph Layers Service initialized")
    
    # ========== Clause Graph (Library Layer) ==========
    
    def create_clause_template(
        self,
        template: ClauseTemplate
    ) -> bool:
        """
        Create a clause template in Clause Graph.
        
        Args:
            template: ClauseTemplate to create
        
        Returns:
            True if created successfully
        """
        logger.info(f"Creating clause template: {template.template_id}")
        
        try:
            # Create ClauseTemplate node
            template_props = {
                "template_id": template.template_id,
                "clause_type": template.clause_type,
                "inputs_required": template.inputs_required,
                "dependencies": template.dependencies,
                "negotiability_metadata": template.negotiability_metadata,
                "template_text": template.template_text,
                "description": template.description
            }
            
            # Check if template already exists
            existing = self.neo4j.query(
                "MATCH (ct:ClauseTemplate {template_id: $template_id}) RETURN ct.template_id LIMIT 1",
                {"template_id": template.template_id}
            )
            
            if existing:
                # Update existing template
                update_query = """
                MATCH (ct:ClauseTemplate {template_id: $template_id})
                SET ct.clause_type = $clause_type,
                    ct.inputs_required = $inputs_required,
                    ct.dependencies = $dependencies,
                    ct.negotiability_metadata = $negotiability_metadata,
                    ct.template_text = $template_text,
                    ct.description = $description
                RETURN ct.template_id
                """
                self.neo4j.query(update_query, template_props)
                logger.info(f"Updated clause template: {template.template_id}")
            else:
                # Create new template
                self.neo4j.create_node(NodeType.CLAUSE_TEMPLATE, template_props)
                logger.info(f"Created clause template: {template.template_id}")
            
            # Create variant relationships
            if template.variants:
                for variant_id in template.variants:
                    self._create_variant_relationship(template.template_id, variant_id)
            
            return True
            
        except Exception as e:
            logger.error(f"Error creating clause template: {e}", exc_info=True)
            return False
    
    def get_template_by_type(
        self,
        clause_type: str,
        matter_attributes: Optional[Dict[str, Any]] = None
    ) -> Optional[ClauseTemplate]:
        """
        Get clause template by type, optionally filtered by matter attributes.
        
        Args:
            clause_type: Type of clause
            matter_attributes: Optional matter attributes for filtering
        
        Returns:
            ClauseTemplate or None
        """
        logger.info(f"Getting clause template for type: {clause_type}")
        
        try:
            query = """
            MATCH (ct:ClauseTemplate {clause_type: $clause_type})
            RETURN ct.template_id as template_id,
                   ct.clause_type as clause_type,
                   ct.inputs_required as inputs_required,
                   ct.dependencies as dependencies,
                   ct.negotiability_metadata as negotiability_metadata,
                   ct.template_text as template_text,
                   ct.description as description
            LIMIT 1
            """
            
            results = self.neo4j.query(query, {"clause_type": clause_type})
            
            if results:
                result = results[0]
                # Get variants
                variants = self._get_variants(result["template_id"])
                
                return ClauseTemplate(
                    template_id=result["template_id"],
                    clause_type=result["clause_type"],
                    inputs_required=result.get("inputs_required", []),
                    dependencies=result.get("dependencies", []),
                    negotiability_metadata=result.get("negotiability_metadata", {}),
                    template_text=result.get("template_text"),
                    variants=variants,
                    description=result.get("description")
                )
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting clause template: {e}", exc_info=True)
            return None
    
    def link_clause_to_template(
        self,
        clause_id: str,
        template_id: str
    ) -> bool:
        """
        Link a clause instance to its template.
        
        Args:
            clause_id: Clause instance ID
            template_id: Template ID
        
        Returns:
            True if linked successfully
        """
        logger.info(f"Linking clause {clause_id} to template {template_id}")
        
        try:
            query = """
            MATCH (c:Clause {clause_id: $clause_id})
            MATCH (ct:ClauseTemplate {template_id: $template_id})
            MERGE (c)-[:INSTANCE_OF]->(ct)
            RETURN c.clause_id
            """
            
            result = self.neo4j.query(query, {
                "clause_id": clause_id,
                "template_id": template_id
            })
            
            return len(result) > 0
            
        except Exception as e:
            logger.error(f"Error linking clause to template: {e}", exc_info=True)
            return False
    
    def get_template_dependencies(
        self,
        template_id: str
    ) -> List[str]:
        """
        Get dependencies for a template.
        
        Args:
            template_id: Template ID
        
        Returns:
            List of dependency template IDs
        """
        try:
            query = """
            MATCH (ct:ClauseTemplate {template_id: $template_id})
            MATCH (ct)-[:TEMPLATE_DEPENDS_ON]->(dep:ClauseTemplate)
            RETURN dep.template_id as template_id
            """
            
            results = self.neo4j.query(query, {"template_id": template_id})
            return [r["template_id"] for r in results]
            
        except Exception as e:
            logger.error(f"Error getting dependencies: {e}", exc_info=True)
            return []
    
    def _get_variants(self, template_id: str) -> List[str]:
        """Get variant template IDs"""
        try:
            query = """
            MATCH (ct:ClauseTemplate {template_id: $template_id})
            MATCH (ct)-[:HAS_VARIANT]->(variant:ClauseTemplate)
            RETURN variant.template_id as template_id
            """
            
            results = self.neo4j.query(query, {"template_id": template_id})
            return [r["template_id"] for r in results]
            
        except Exception as e:
            logger.warning(f"Error getting variants: {e}")
            return []
    
    def _create_variant_relationship(
        self,
        template_id: str,
        variant_id: str
    ) -> bool:
        """Create HAS_VARIANT relationship"""
        try:
            query = """
            MATCH (ct1:ClauseTemplate {template_id: $template_id})
            MATCH (ct2:ClauseTemplate {template_id: $variant_id})
            MERGE (ct1)-[:HAS_VARIANT]->(ct2)
            RETURN ct1.template_id
            """
            
            result = self.neo4j.query(query, {
                "template_id": template_id,
                "variant_id": variant_id
            })
            
            return len(result) > 0
            
        except Exception as e:
            logger.warning(f"Error creating variant relationship: {e}")
            return False
    
    # ========== Policy Graph (Firm Layer) ==========
    
    def create_policy_rule(
        self,
        rule: PolicyRule
    ) -> bool:
        """
        Create a policy rule in Policy Graph.
        
        Args:
            rule: PolicyRule to create
        
        Returns:
            True if created successfully
        """
        logger.info(f"Creating policy rule: {rule.rule_id}")
        
        try:
            rule_props = {
                "id": rule.rule_id,  # Use rule_id as primary id for node
                "rule_id": rule.rule_id,
                "rule_name": rule.rule_name,
                "description": rule.description,
                "rule_expression": rule.rule_expression,
                "scope": rule.scope,
                "tenant_id": rule.tenant_id,
                "severity": rule.severity,
                "fallback_clause": rule.fallback_clause,
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat()
            }
            
            # Check if rule already exists
            existing = self.neo4j.query(
                "MATCH (pr:PolicyRule {rule_id: $rule_id}) RETURN pr.rule_id LIMIT 1",
                {"rule_id": rule.rule_id}
            )
            
            if existing:
                # Update existing rule
                update_query = """
                MATCH (pr:PolicyRule {rule_id: $rule_id})
                SET pr.rule_name = $rule_name,
                    pr.description = $description,
                    pr.rule_expression = $rule_expression,
                    pr.scope = $scope,
                    pr.tenant_id = $tenant_id,
                    pr.severity = $severity,
                    pr.fallback_clause = $fallback_clause
                RETURN pr.rule_id
                """
                self.neo4j.query(update_query, rule_props)
                logger.info(f"Updated policy rule: {rule.rule_id}")
            else:
                # Create new rule
                self.neo4j.create_node(NodeType.POLICY_RULE, rule_props)
                logger.info(f"Created policy rule: {rule.rule_id}")
            
            return True
            
        except Exception as e:
            logger.error(f"Error creating policy rule: {e}", exc_info=True)
            return False
    
    def get_policies_for_tenant(
        self,
        tenant_id: str,
        scope: Optional[str] = None
    ) -> List[PolicyRule]:
        """
        Get policy rules for a tenant.
        
        Args:
            tenant_id: Tenant identifier
            scope: Optional scope filter
        
        Returns:
            List of PolicyRule instances
        """
        logger.info(f"Getting policies for tenant: {tenant_id}")
        
        try:
            if scope:
                query = """
                MATCH (pr:PolicyRule)
                WHERE (pr.tenant_id = $tenant_id OR pr.scope = 'global')
                  AND pr.scope = $scope
                RETURN pr.rule_id as rule_id,
                       pr.rule_name as rule_name,
                       pr.description as description,
                       pr.rule_expression as rule_expression,
                       pr.scope as scope,
                       pr.tenant_id as tenant_id,
                       pr.severity as severity,
                       pr.fallback_clause as fallback_clause
                """
                params = {"tenant_id": tenant_id, "scope": scope}
            else:
                query = """
                MATCH (pr:PolicyRule)
                WHERE pr.tenant_id = $tenant_id OR pr.scope = 'global'
                RETURN pr.rule_id as rule_id,
                       pr.rule_name as rule_name,
                       pr.description as description,
                       pr.rule_expression as rule_expression,
                       pr.scope as scope,
                       pr.tenant_id as tenant_id,
                       pr.severity as severity,
                       pr.fallback_clause as fallback_clause
                """
                params = {"tenant_id": tenant_id}
            
            results = self.neo4j.query(query, params)
            
            rules = []
            for result in results:
                rule = PolicyRule(
                    rule_id=result["rule_id"],
                    rule_name=result["rule_name"],
                    description=result["description"],
                    rule_expression=result["rule_expression"],
                    scope=result["scope"],
                    tenant_id=result.get("tenant_id"),
                    severity=result.get("severity", "warning"),
                    fallback_clause=result.get("fallback_clause")
                )
                rules.append(rule)
            
            return rules
            
        except Exception as e:
            logger.error(f"Error getting policies: {e}", exc_info=True)
            return []
    
    def create_evaluation(
        self,
        evaluation: PolicyEvaluation
    ) -> bool:
        """
        Create policy evaluation result and link to rule.
        
        Args:
            evaluation: PolicyEvaluation to create
        
        Returns:
            True if created successfully
        """
        logger.info(f"Creating policy evaluation: {evaluation.evaluation_id}")
        
        try:
            eval_props = {
                "evaluation_id": evaluation.evaluation_id,
                "rule_id": evaluation.rule_id,
                "decision_atom_id": evaluation.decision_atom_id,
                "clause_id": evaluation.clause_id,
                "passed": evaluation.passed,
                "message": evaluation.message,
                "suggested_fallback": evaluation.suggested_fallback
            }
            
            # Create evaluation node
            self.neo4j.create_node(NodeType.POLICY_EVALUATION, eval_props)
            
            # Link to rule
            if evaluation.decision_atom_id:
                query = """
                MATCH (pe:PolicyEvaluation {evaluation_id: $evaluation_id})
                MATCH (pr:PolicyRule {rule_id: $rule_id})
                MATCH (da:DecisionAtom {atom_id: $decision_atom_id})
                MERGE (da)-[:EVALUATES]->(pr)
                MERGE (pe)-[:RESULTS_IN]->(pr)
                RETURN pe.evaluation_id
                """
                self.neo4j.query(query, {
                    "evaluation_id": evaluation.evaluation_id,
                    "rule_id": evaluation.rule_id,
                    "decision_atom_id": evaluation.decision_atom_id
                })
            
            # Create flag if failed
            if not evaluation.passed:
                self._create_policy_flag(evaluation)
            
            return True
            
        except Exception as e:
            logger.error(f"Error creating evaluation: {e}", exc_info=True)
            return False
    
    def _create_policy_flag(self, evaluation: PolicyEvaluation) -> None:
        """Create policy flag for failed evaluation"""
        try:
            flag_props = {
                "flag_id": f"flag_{evaluation.evaluation_id}",
                "evaluation_id": evaluation.evaluation_id,
                "rule_id": evaluation.rule_id,
                "severity": "warning",
                "message": evaluation.message,
                "suggested_fallback": evaluation.suggested_fallback
            }
            
            self.neo4j.create_node(NodeType.POLICY_FLAG, flag_props)
            
            # Link evaluation to flag
            query = """
            MATCH (pe:PolicyEvaluation {evaluation_id: $evaluation_id})
            MATCH (pf:PolicyFlag {flag_id: $flag_id})
            MERGE (pe)-[:RESULTS_IN]->(pf)
            RETURN pf.flag_id
            """
            self.neo4j.query(query, {
                "evaluation_id": evaluation.evaluation_id,
                "flag_id": flag_props["flag_id"]
            })
            
        except Exception as e:
            logger.warning(f"Error creating policy flag: {e}")

