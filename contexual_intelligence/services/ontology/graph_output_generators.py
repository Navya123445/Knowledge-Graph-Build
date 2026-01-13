"""
Graph Output Generators

Generates structured graph outputs:
- Obligation Matrix
- Risk Register
- Policy Compliance Report
- Clause Dependency Map
"""

import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
from services.ontology.neo4j_client import Neo4jClient
from services.ontology.ontology_service import OntologyService
from config.ontology_schema import NodeType, EdgeType

logger = logging.getLogger(__name__)


class GraphOutputGenerators:
    """
    Generates structured graph outputs for analysis and reporting.
    """
    
    def __init__(
        self,
        neo4j_client: Optional[Neo4jClient] = None,
        ontology_service: Optional[OntologyService] = None
    ):
        """
        Initialize graph output generators.
        
        Args:
            neo4j_client: Optional Neo4j client
            ontology_service: Optional ontology service
        """
        self.neo4j = neo4j_client or Neo4jClient()
        self.ontology_service = ontology_service or OntologyService()
    
    def generate_obligation_matrix(
        self,
        matter_id: str,
        tenant_id: str = "default"
    ) -> Dict[str, Any]:
        """
        Generate Obligation Matrix showing all obligations by party.
        
        Structure:
        {
            "parties": ["Seller", "Buyer", ...],
            "obligations": [
                {
                    "obligation_id": "...",
                    "description": "...",
                    "party": "Seller",
                    "obligee": "Buyer",
                    "deadline": "...",
                    "status": "pending|completed|overdue",
                    "clause_reference": "..."
                }
            ],
            "summary": {
                "total_obligations": 10,
                "by_party": {"Seller": 5, "Buyer": 5},
                "by_status": {"pending": 8, "completed": 2}
            }
        }
        
        Args:
            matter_id: Matter identifier
            tenant_id: Tenant identifier
            
        Returns:
            Obligation matrix dictionary
        """
        logger.info(f"Generating obligation matrix for matter: {matter_id}")
        
        try:
            self.neo4j.connect()
            
            # Query all obligations for this matter
            query = """
            MATCH (m:Matter {matter_id: $matter_id, tenant_id: $tenant_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (o:Obligation)
            WHERE o.matter_id = $matter_id OR o.document_id = d.document_id
            OPTIONAL MATCH (p:Party)-[:OBLIGATED_TO]->(o)
            OPTIONAL MATCH (o)-[:DUE_AT]->(t:TimingConcept)
            OPTIONAL MATCH (c:Clause)-[:OBLIGATES]->(o)
            RETURN o, 
                   collect(DISTINCT p.name) as parties,
                   collect(DISTINCT t.name) as deadlines,
                   collect(DISTINCT c.title) as clause_references
            """
            
            results = self.neo4j.execute_query(
                query,
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            
            obligations = []
            parties_set = set()
            
            for record in results:
                obligation = record.get('o', {})
                obligation_id = obligation.get('obligation_id') or obligation.get('id')
                description = obligation.get('description', '')
                party_obligor = obligation.get('party_obligor', '')
                party_obligee = obligation.get('party_obligee', '')
                
                parties = record.get('parties', [])
                deadlines = record.get('deadlines', [])
                clause_refs = record.get('clause_references', [])
                
                if parties:
                    parties_set.update(parties)
                    party = parties[0] if parties else party_obligor
                else:
                    party = party_obligor
                
                deadline = deadlines[0] if deadlines else None
                clause_ref = clause_refs[0] if clause_refs else None
                
                # Determine status (simplified - would need actual date comparison)
                status = "pending"
                if deadline:
                    # TODO: Compare with current date
                    pass
                
                obligations.append({
                    "obligation_id": obligation_id,
                    "description": description,
                    "party": party,
                    "obligee": party_obligee or "Other Party",
                    "deadline": deadline,
                    "status": status,
                    "clause_reference": clause_ref
                })
            
            # Generate summary
            by_party = {}
            by_status = {}
            
            for obl in obligations:
                party = obl.get('party', 'Unknown')
                by_party[party] = by_party.get(party, 0) + 1
                
                status = obl.get('status', 'pending')
                by_status[status] = by_status.get(status, 0) + 1
            
            return {
                "parties": sorted(list(parties_set)),
                "obligations": obligations,
                "summary": {
                    "total_obligations": len(obligations),
                    "by_party": by_party,
                    "by_status": by_status
                },
                "generated_at": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"Error generating obligation matrix: {e}")
            return {
                "parties": [],
                "obligations": [],
                "summary": {
                    "total_obligations": 0,
                    "by_party": {},
                    "by_status": {}
                },
                "error": str(e)
            }
    
    def generate_risk_register(
        self,
        matter_id: str,
        tenant_id: str = "default"
    ) -> Dict[str, Any]:
        """
        Generate Risk Register showing all identified risks.
        
        Structure:
        {
            "risks": [
                {
                    "risk_id": "...",
                    "risk_type": "litigation|IP|data|regulatory|tax|termination",
                    "description": "...",
                    "severity": "low|medium|high|critical",
                    "mitigation": "...",
                    "allocated_to": "Seller|Buyer",
                    "evidence": "..."
                }
            ],
            "summary": {
                "total_risks": 10,
                "by_type": {"litigation": 3, "IP": 2, ...},
                "by_severity": {"high": 5, "medium": 3, ...}
            }
        }
        
        Args:
            matter_id: Matter identifier
            tenant_id: Tenant identifier
            
        Returns:
            Risk register dictionary
        """
        logger.info(f"Generating risk register for matter: {matter_id}")
        
        try:
            self.neo4j.connect()
            
            # Query all risks for this matter
            query = """
            MATCH (m:Matter {matter_id: $matter_id, tenant_id: $tenant_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (r:Risk)
            WHERE r.matter_id = $matter_id OR r.document_id = d.document_id
            OPTIONAL MATCH (r)-[:DISCLOSED_IN]->(s:Schedule)
            OPTIONAL MATCH (r)-[:CAPPED_BY]->(cap:Cap)
            RETURN r, 
                   collect(DISTINCT s.name) as schedules,
                   collect(DISTINCT cap.name) as caps
            """
            
            results = self.neo4j.execute_query(
                query,
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            
            risks = []
            
            for record in results:
                risk = record.get('r', {})
                risk_id = risk.get('risk_id') or risk.get('id')
                risk_type = risk.get('risk_type', 'unknown')
                description = risk.get('description', '')
                severity = risk.get('severity', 'medium')
                mitigation = risk.get('mitigation', '')
                
                schedules = record.get('schedules', [])
                caps = record.get('caps', [])
                
                risks.append({
                    "risk_id": risk_id,
                    "risk_type": risk_type,
                    "description": description,
                    "severity": severity,
                    "mitigation": mitigation,
                    "allocated_to": "Seller",  # Default - would need actual allocation logic
                    "evidence": ", ".join(schedules) if schedules else "",
                    "capped_by": caps[0] if caps else None
                })
            
            # Generate summary
            by_type = {}
            by_severity = {}
            
            for risk in risks:
                risk_type = risk.get('risk_type', 'unknown')
                by_type[risk_type] = by_type.get(risk_type, 0) + 1
                
                severity = risk.get('severity', 'medium')
                by_severity[severity] = by_severity.get(severity, 0) + 1
            
            return {
                "risks": risks,
                "summary": {
                    "total_risks": len(risks),
                    "by_type": by_type,
                    "by_severity": by_severity
                },
                "generated_at": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"Error generating risk register: {e}")
            return {
                "risks": [],
                "summary": {
                    "total_risks": 0,
                    "by_type": {},
                    "by_severity": {}
                },
                "error": str(e)
            }
    
    def generate_policy_compliance_report(
        self,
        matter_id: str,
        tenant_id: str = "default"
    ) -> Dict[str, Any]:
        """
        Generate Policy Compliance Report showing policy violations and compliance.
        
        Structure:
        {
            "policies": [
                {
                    "policy_id": "...",
                    "policy_name": "...",
                    "policy_type": "...",
                    "status": "compliant|violated|warning",
                    "violations": [
                        {
                            "violation_id": "...",
                            "description": "...",
                            "clause_reference": "...",
                            "severity": "low|medium|high"
                        }
                    ]
                }
            ],
            "summary": {
                "total_policies": 10,
                "compliant": 8,
                "violated": 2,
                "compliance_rate": 0.8
            }
        }
        
        Args:
            matter_id: Matter identifier
            tenant_id: Tenant identifier
            
        Returns:
            Policy compliance report dictionary
        """
        logger.info(f"Generating policy compliance report for matter: {matter_id}")
        
        try:
            self.neo4j.connect()
            
            # Query all policies and violations for this matter
            query = """
            MATCH (m:Matter {matter_id: $matter_id, tenant_id: $tenant_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (p:Policy)
            WHERE p.matter_id = $matter_id OR p.tenant_id = $tenant_id
            OPTIONAL MATCH (c:Clause)-[:VIOLATES]->(p)
            OPTIONAL MATCH (da:DecisionAtom)-[:DECISION_ATOM_VIOLATES_POLICY]->(p)
            RETURN p,
                   collect(DISTINCT c.title) as violating_clauses,
                   collect(DISTINCT da.name) as violating_atoms
            """
            
            results = self.neo4j.execute_query(
                query,
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            
            policies = []
            
            for record in results:
                policy = record.get('p', {})
                policy_id = policy.get('policy_id') or policy.get('id')
                policy_name = policy.get('policy_name', '')
                policy_type = policy.get('policy_type', '')
                
                violating_clauses = record.get('violating_clauses', [])
                violating_atoms = record.get('violating_atoms', [])
                
                violations = []
                for clause in violating_clauses:
                    violations.append({
                        "violation_id": f"{policy_id}_clause_{len(violations)}",
                        "description": f"Clause violates policy: {clause}",
                        "clause_reference": clause,
                        "severity": "medium"
                    })
                
                for atom in violating_atoms:
                    violations.append({
                        "violation_id": f"{policy_id}_atom_{len(violations)}",
                        "description": f"Decision atom violates policy: {atom}",
                        "clause_reference": None,
                        "severity": "low"
                    })
                
                status = "compliant" if not violations else "violated"
                
                policies.append({
                    "policy_id": policy_id,
                    "policy_name": policy_name,
                    "policy_type": policy_type,
                    "status": status,
                    "violations": violations
                })
            
            # Generate summary
            compliant = sum(1 for p in policies if p['status'] == 'compliant')
            violated = sum(1 for p in policies if p['status'] == 'violated')
            total = len(policies)
            compliance_rate = compliant / total if total > 0 else 1.0
            
            return {
                "policies": policies,
                "summary": {
                    "total_policies": total,
                    "compliant": compliant,
                    "violated": violated,
                    "compliance_rate": compliance_rate
                },
                "generated_at": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"Error generating policy compliance report: {e}")
            return {
                "policies": [],
                "summary": {
                    "total_policies": 0,
                    "compliant": 0,
                    "violated": 0,
                    "compliance_rate": 0.0
                },
                "error": str(e)
            }
    
    def generate_clause_dependency_map(
        self,
        matter_id: str,
        tenant_id: str = "default"
    ) -> Dict[str, Any]:
        """
        Generate Clause Dependency Map showing clause relationships.
        
        Structure:
        {
            "clauses": [
                {
                    "clause_id": "...",
                    "clause_title": "...",
                    "dependencies": ["clause_id_1", "clause_id_2"],
                    "dependents": ["clause_id_3"],
                    "references": ["DefinedTerm1", "DefinedTerm2"]
                }
            ],
            "summary": {
                "total_clauses": 50,
                "total_dependencies": 100,
                "most_referenced_clause": "..."
            }
        }
        
        Args:
            matter_id: Matter identifier
            tenant_id: Tenant identifier
            
        Returns:
            Clause dependency map dictionary
        """
        logger.info(f"Generating clause dependency map for matter: {matter_id}")
        
        try:
            self.neo4j.connect()
            
            # Query all clauses and their relationships
            query = """
            MATCH (m:Matter {matter_id: $matter_id, tenant_id: $tenant_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (c:Clause)
            WHERE c.matter_id = $matter_id OR c.document_id = d.document_id
            OPTIONAL MATCH (c)-[:REFERENCES]->(c2:Clause)
            OPTIONAL MATCH (c2:Clause)-[:REFERENCES]->(c)
            OPTIONAL MATCH (dt:DefinedTerm)-[:DEFINED_IN]->(c)
            RETURN c,
                   collect(DISTINCT c2.id) as dependent_clauses,
                   collect(DISTINCT dt.name) as defined_terms
            """
            
            results = self.neo4j.execute_query(
                query,
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            
            clauses = []
            clause_references = {}
            
            for record in results:
                clause = record.get('c', {})
                clause_id = clause.get('clause_id') or clause.get('id')
                clause_title = clause.get('title', '')
                
                dependent_clauses = record.get('dependent_clauses', [])
                defined_terms = record.get('defined_terms', [])
                
                clauses.append({
                    "clause_id": clause_id,
                    "clause_title": clause_title,
                    "dependencies": [],  # Would need reverse query
                    "dependents": dependent_clauses,
                    "references": defined_terms
                })
                
                clause_references[clause_id] = len(defined_terms)
            
            # Find most referenced clause
            most_referenced = max(clause_references.items(), key=lambda x: x[1])[0] if clause_references else None
            
            return {
                "clauses": clauses,
                "summary": {
                    "total_clauses": len(clauses),
                    "total_dependencies": sum(len(c['dependents']) for c in clauses),
                    "most_referenced_clause": most_referenced
                },
                "generated_at": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"Error generating clause dependency map: {e}")
            return {
                "clauses": [],
                "summary": {
                    "total_clauses": 0,
                    "total_dependencies": 0,
                    "most_referenced_clause": None
                },
                "error": str(e)
            }
