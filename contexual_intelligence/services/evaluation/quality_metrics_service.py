"""
Quality Metrics Service

Implements automated quality scoring, extraction accuracy tracking,
and completeness dashboard.

Provides real-time quality metrics for the knowledge graph.
"""

import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
from collections import defaultdict
from services.ontology.neo4j_client import Neo4jClient
from services.ontology.ontology_service import OntologyService
from services.evaluation.validation_checker import ValidationChecker
from config.document_type_repository import get_category_profile, get_required_aspects

logger = logging.getLogger(__name__)


class QualityMetricsService:
    """
    Service for tracking and calculating quality metrics.
    
    Provides:
    - Automated quality scoring
    - Extraction accuracy tracking per entity type
    - Completeness dashboard
    - Real-time quality monitoring
    """
    
    def __init__(
        self,
        neo4j_client: Optional[Neo4jClient] = None,
        ontology_service: Optional[OntologyService] = None,
        validation_checker: Optional[ValidationChecker] = None
    ):
        """
        Initialize quality metrics service.
        
        Args:
            neo4j_client: Optional Neo4j client
            ontology_service: Optional ontology service
            validation_checker: Optional validation checker
        """
        self.neo4j = neo4j_client or Neo4jClient()
        self.ontology_service = ontology_service or OntologyService()
        self.validation_checker = validation_checker or ValidationChecker()
    
    def calculate_quality_score(
        self,
        matter_id: str,
        document_id: Optional[str] = None,
        tenant_id: str = "default"
    ) -> Dict[str, Any]:
        """
        Calculate overall quality score for a matter or document.
        
        Quality score components:
        - Extraction completeness (40%)
        - Cross-clause consistency (20%)
        - Policy compliance (20%)
        - Graph connectivity (10%)
        - Evidence coverage (10%)
        
        Args:
            matter_id: Matter identifier
            document_id: Optional document identifier
            tenant_id: Tenant identifier
            
        Returns:
            Quality score dictionary with breakdown
        """
        logger.info(f"Calculating quality score for matter: {matter_id}")
        
        try:
            # Get completeness score
            completeness_result = self.validation_checker.check_completeness(
                matter_id=matter_id,
                document_type="SPA",  # Default, should be detected
                tenant_id=tenant_id
            )
            completeness_score = completeness_result.get("completeness", 0.0)
            
            # Get consistency score
            consistency_result = self.validation_checker.check_consistency(
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            consistency_score = consistency_result.get("consistency", 0.0)
            
            # Get policy compliance score
            policy_score = self._calculate_policy_compliance_score(matter_id, tenant_id)
            
            # Get graph connectivity score
            connectivity_score = self._calculate_connectivity_score(matter_id, document_id, tenant_id)
            
            # Get evidence coverage score
            evidence_score = self._calculate_evidence_coverage_score(matter_id, document_id, tenant_id)
            
            # Calculate weighted overall score
            overall_score = (
                completeness_score * 0.40 +
                consistency_score * 0.20 +
                policy_score * 0.20 +
                connectivity_score * 0.10 +
                evidence_score * 0.10
            )
            
            return {
                "overall_score": round(overall_score, 3),
                "components": {
                    "extraction_completeness": {
                        "score": round(completeness_score, 3),
                        "weight": 0.40,
                        "contribution": round(completeness_score * 0.40, 3)
                    },
                    "cross_clause_consistency": {
                        "score": round(consistency_score, 3),
                        "weight": 0.20,
                        "contribution": round(consistency_score * 0.20, 3)
                    },
                    "policy_compliance": {
                        "score": round(policy_score, 3),
                        "weight": 0.20,
                        "contribution": round(policy_score * 0.20, 3)
                    },
                    "graph_connectivity": {
                        "score": round(connectivity_score, 3),
                        "weight": 0.10,
                        "contribution": round(connectivity_score * 0.10, 3)
                    },
                    "evidence_coverage": {
                        "score": round(evidence_score, 3),
                        "weight": 0.10,
                        "contribution": round(evidence_score * 0.10, 3)
                    }
                },
                "matter_id": matter_id,
                "document_id": document_id,
                "calculated_at": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"Error calculating quality score: {e}")
            return {
                "overall_score": 0.0,
                "components": {},
                "error": str(e)
            }
    
    def track_extraction_accuracy(
        self,
        matter_id: str,
        document_id: Optional[str] = None,
        tenant_id: str = "default"
    ) -> Dict[str, Any]:
        """
        Track extraction accuracy per entity type.
        
        Args:
            matter_id: Matter identifier
            document_id: Optional document identifier
            tenant_id: Tenant identifier
            
        Returns:
            Extraction accuracy dictionary by entity type
        """
        logger.info(f"Tracking extraction accuracy for matter: {matter_id}")
        
        try:
            self.neo4j.connect()
            
            # Query node counts by type
            query = """
            MATCH (m:Matter {matter_id: $matter_id, tenant_id: $tenant_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (n)
            WHERE (n.matter_id = $matter_id OR n.document_id = d.document_id)
            AND labels(n)[0] IN ['DefinedTerm', 'Party', 'EconomicTerm', 'Obligation', 
                                 'Warranty', 'ConditionPrecedent', 'DecisionAtom']
            RETURN labels(n)[0] as node_type, 
                   count(n) as count,
                   avg(n.confidence_score) as avg_confidence
            """
            
            results = self.neo4j.execute_query(
                query,
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            
            accuracy_by_type = {}
            total_nodes = 0
            total_confidence = 0.0
            
            for record in results:
                node_type = record.get('node_type')
                count = record.get('count', 0)
                avg_confidence = record.get('avg_confidence', 0.0) or 0.0
                
                accuracy_by_type[node_type] = {
                    "count": count,
                    "average_confidence": round(avg_confidence, 3),
                    "extraction_rate": "N/A"  # Would need expected counts
                }
                
                total_nodes += count
                total_confidence += avg_confidence * count
            
            overall_avg_confidence = total_confidence / total_nodes if total_nodes > 0 else 0.0
            
            return {
                "by_entity_type": accuracy_by_type,
                "overall": {
                    "total_nodes": total_nodes,
                    "average_confidence": round(overall_avg_confidence, 3)
                },
                "matter_id": matter_id,
                "document_id": document_id,
                "tracked_at": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"Error tracking extraction accuracy: {e}")
            return {
                "by_entity_type": {},
                "overall": {},
                "error": str(e)
            }
    
    def get_completeness_dashboard(
        self,
        matter_id: str,
        tenant_id: str = "default"
    ) -> Dict[str, Any]:
        """
        Get completeness dashboard with real-time metrics.
        
        Args:
            matter_id: Matter identifier
            tenant_id: Tenant identifier
            
        Returns:
            Completeness dashboard dictionary
        """
        logger.info(f"Generating completeness dashboard for matter: {matter_id}")
        
        try:
            # Get completeness check
            completeness_result = self.validation_checker.check_completeness(
                matter_id=matter_id,
                document_type="SPA",
                tenant_id=tenant_id
            )
            
            # Get node counts
            node_counts = self._get_node_counts(matter_id, tenant_id)
            
            # Get missing items
            missing_items = completeness_result.get("missing_aspects", [])
            
            return {
                "completeness_percentage": round(completeness_result.get("completeness", 0.0) * 100, 2),
                "present_aspects": completeness_result.get("present_aspects", []),
                "missing_aspects": missing_items,
                "node_counts": node_counts,
                "total_nodes": sum(node_counts.values()),
                "matter_id": matter_id,
                "updated_at": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"Error generating completeness dashboard: {e}")
            return {
                "completeness_percentage": 0.0,
                "present_aspects": [],
                "missing_aspects": [],
                "node_counts": {},
                "error": str(e)
            }
    
    def _calculate_policy_compliance_score(
        self,
        matter_id: str,
        tenant_id: str
    ) -> float:
        """Calculate policy compliance score (0.0 to 1.0)"""
        try:
            from services.ontology.graph_output_generators import GraphOutputGenerators
            generators = GraphOutputGenerators()
            report = generators.generate_policy_compliance_report(matter_id, tenant_id)
            
            summary = report.get("summary", {})
            compliance_rate = summary.get("compliance_rate", 0.0)
            return compliance_rate
        except Exception as e:
            logger.debug(f"Error calculating policy compliance: {e}")
            return 0.0
    
    def _calculate_connectivity_score(
        self,
        matter_id: str,
        document_id: Optional[str],
        tenant_id: str
    ) -> float:
        """Calculate graph connectivity score (0.0 to 1.0)"""
        try:
            self.neo4j.connect()
            
            # Query node and edge counts
            query = """
            MATCH (m:Matter {matter_id: $matter_id, tenant_id: $tenant_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (n)
            WHERE (n.matter_id = $matter_id OR n.document_id = d.document_id)
            WITH count(n) as node_count
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (a)-[r]->(b)
            WHERE (a.matter_id = $matter_id OR a.document_id = d.document_id)
            AND (b.matter_id = $matter_id OR b.document_id = d.document_id)
            WITH node_count, count(r) as edge_count
            RETURN node_count, edge_count, 
                   CASE WHEN node_count > 0 
                   THEN toFloat(edge_count) / toFloat(node_count) 
                   ELSE 0.0 END as connectivity_ratio
            """
            
            results = self.neo4j.execute_query(
                query,
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            
            if results:
                record = results[0]
                connectivity_ratio = record.get('connectivity_ratio', 0.0) or 0.0
                # Normalize to 0-1 scale (target: 2.5 edges per node)
                normalized = min(connectivity_ratio / 2.5, 1.0)
                return normalized
            
            return 0.0
        except Exception as e:
            logger.debug(f"Error calculating connectivity score: {e}")
            return 0.0
    
    def _calculate_evidence_coverage_score(
        self,
        matter_id: str,
        document_id: Optional[str],
        tenant_id: str
    ) -> float:
        """Calculate evidence coverage score (0.0 to 1.0)"""
        try:
            self.neo4j.connect()
            
            # Query evidence nodes
            query = """
            MATCH (m:Matter {matter_id: $matter_id, tenant_id: $tenant_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (e:Evidence)
            WHERE e.matter_id = $matter_id OR e.document_id = d.document_id
            WITH count(e) as evidence_count
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (n)
            WHERE (n.matter_id = $matter_id OR n.document_id = d.document_id)
            AND labels(n)[0] IN ['DefinedTerm', 'EconomicTerm', 'Obligation', 'Warranty']
            WITH evidence_count, count(n) as node_count
            RETURN evidence_count, node_count,
                   CASE WHEN node_count > 0 
                   THEN toFloat(evidence_count) / toFloat(node_count) 
                   ELSE 0.0 END as evidence_ratio
            """
            
            results = self.neo4j.execute_query(
                query,
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            
            if results:
                record = results[0]
                evidence_ratio = record.get('evidence_ratio', 0.0) or 0.0
                # Normalize to 0-1 scale (target: 0.5 evidence nodes per entity)
                normalized = min(evidence_ratio / 0.5, 1.0)
                return normalized
            
            return 0.0
        except Exception as e:
            logger.debug(f"Error calculating evidence coverage: {e}")
            return 0.0
    
    def _get_node_counts(
        self,
        matter_id: str,
        tenant_id: str
    ) -> Dict[str, int]:
        """Get node counts by type"""
        try:
            self.neo4j.connect()
            
            query = """
            MATCH (m:Matter {matter_id: $matter_id, tenant_id: $tenant_id})
            MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
            MATCH (n)
            WHERE (n.matter_id = $matter_id OR n.document_id = d.document_id)
            RETURN labels(n)[0] as node_type, count(n) as count
            """
            
            results = self.neo4j.execute_query(
                query,
                matter_id=matter_id,
                tenant_id=tenant_id
            )
            
            counts = {}
            for record in results:
                node_type = record.get('node_type')
                count = record.get('count', 0)
                counts[node_type] = count
            
            return counts
        except Exception as e:
            logger.debug(f"Error getting node counts: {e}")
            return {}
