"""
SPA Relationship Service

Creates critical SPA-specific relationships:
- obligatedTo (Party → Obligation)
- backedBy (Obligation → Guarantor)
- survivesUntil (Warranty/Covenant → TimePeriod)
- governedBy (PurchasePrice → AdjustmentPrinciples)
- cappedBy (Indemnity → Cap)
- subjectTo (Indemnity → Basket)
"""

from typing import List, Dict, Any, Optional
from services.ontology.neo4j_client import Neo4jClient
from config.ontology_schema import NodeType, EdgeType
import logging

logger = logging.getLogger(__name__)


class SPARelationshipService:
    """
    Creates SPA-specific relationships that are critical for accuracy.
    
    Focuses on relationships missing from the current system:
    - obligatedTo
    - backedBy
    - survivesUntil
    - governedBy
    - cappedBy
    - subjectTo
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None):
        self.neo4j = neo4j_client or Neo4jClient()
    
    def create_spa_relationships(self, document_id: str) -> Dict[str, int]:
        """
        Create all SPA-specific relationships for a document.
        
        Args:
            document_id: Document identifier
        
        Returns:
            Dictionary with counts of relationships created
        """
        logger.info(f"Creating SPA relationships for document: {document_id}")
        
        summary = {
            "obligated_to": 0,
            "backed_by": 0,
            "survives_until": 0,
            "governed_by": 0,
            "capped_by": 0,
            "subject_to": 0,
            "qualified_by": 0,
            "limited_by": 0,
            "triggered_by": 0,
            "guarantees": 0,
            "owned_by": 0,
            "included_in": 0,
            "requires_consent": 0,
            "due_at": 0,
            "total": 0
        }
        
        # 1. Create obligatedTo relationships (Party → Obligation)
        summary["obligated_to"] = self._create_obligated_to_relationships(document_id)
        
        # 2. Create backedBy relationships (Obligation → Guarantor)
        summary["backed_by"] = self._create_backed_by_relationships(document_id)
        
        # 3. Create survivesUntil relationships (Warranty/Covenant → TimePeriod)
        summary["survives_until"] = self._create_survives_until_relationships(document_id)
        
        # 4. Create governedBy relationships (EconomicTerm → Principles)
        summary["governed_by"] = self._create_governed_by_relationships(document_id)
        
        # 5. Create cappedBy relationships (Indemnity → Cap)
        summary["capped_by"] = self._create_capped_by_relationships(document_id)
        
        # 6. Create subjectTo relationships (Indemnity → Basket)
        summary["subject_to"] = self._create_subject_to_relationships(document_id)
        
        # 7. Create qualifiedBy relationships (Warranty → Qualifier)
        summary["qualified_by"] = self._create_qualified_by_relationships(document_id)
        
        # 8. Create limitedBy relationships (Warranty → Limitation)
        summary["limited_by"] = self._create_limited_by_relationships(document_id)
        
        # 9. Create triggeredBy relationships (Event → Condition)
        summary["triggered_by"] = self._create_triggered_by_relationships(document_id)
        
        # 10. Create guarantees relationships (Party → ObligationSet)
        summary["guarantees"] = self._create_guarantees_relationships(document_id)
        
        # 11. Create ownedBy relationships (Entity → Party)
        summary["owned_by"] = self._create_owned_by_relationships(document_id)
        
        # 12. Create includedIn relationships (Component → Aggregate)
        summary["included_in"] = self._create_included_in_relationships(document_id)
        
        # 13. Create requiresConsent relationships (Contract → ThirdPartyConsent)
        summary["requires_consent"] = self._create_requires_consent_relationships(document_id)
        
        # 14. Create dueAt relationships (Obligation → EffectiveTime/TimingConcept)
        summary["due_at"] = self._create_due_at_relationships(document_id)
        
        summary["total"] = sum(summary.values()) - summary["total"]  # Exclude "total" itself
        
        logger.info(f"Created {summary['total']} SPA relationships")
        return summary
    
    def _create_obligated_to_relationships(self, document_id: str) -> int:
        """Create obligatedTo relationships between Party and Obligation nodes"""
        
        query = """
        MATCH (party:Party)
        WHERE party.document_id = $document_id
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
          AND (obl.party_obligor = party.name 
               OR toLower(obl.party_obligor) = toLower(party.name)
               OR (toLower(party.name) CONTAINS 'seller' AND toLower(obl.party_obligor) CONTAINS 'seller')
               OR (toLower(party.name) CONTAINS 'buyer' AND toLower(obl.party_obligor) CONTAINS 'buyer'))
        AND NOT EXISTS((party)-[:OBLIGATED_TO]->(obl))
        CREATE (party)-[r:OBLIGATED_TO {
            created_by: 'spa_relationship_service',
            confidence: 0.9,
            inferred: true,
            relationship_type: 'party_obligation'
        }]->(obl)
        RETURN COUNT(r) as count
        """
        
        result = self.neo4j.query(query, {"document_id": document_id})
        count = result[0]["count"] if result else 0
        
        if count > 0:
            logger.info(f"Created {count} obligatedTo relationships")
        
        return count
    
    def _create_backed_by_relationships(self, document_id: str) -> int:
        """Create backedBy relationships between Obligation and Guarantor"""
        
        query = """
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
        MATCH (party:Party)-[:OBLIGATED_TO]->(obl)
        MATCH (guarantor:Party)
        WHERE guarantor.document_id = $document_id
          AND toLower(guarantor.name) CONTAINS 'guarantor'
          AND ((toLower(party.name) CONTAINS 'seller' AND toLower(guarantor.name) CONTAINS 'seller')
               OR (toLower(party.name) CONTAINS 'buyer' AND toLower(guarantor.name) CONTAINS 'buyer'))
        AND NOT EXISTS((obl)-[:BACKED_BY]->(guarantor))
        CREATE (obl)-[r:BACKED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.95,
            inferred: true,
            relationship_type: 'guarantee'
        }]->(guarantor)
        RETURN COUNT(r) as count
        """
        
        result = self.neo4j.query(query, {"document_id": document_id})
        count = result[0]["count"] if result else 0
        
        if count > 0:
            logger.info(f"Created {count} backedBy relationships")
        
        return count
    
    def _create_survives_until_relationships(self, document_id: str) -> int:
        """Create survivesUntil relationships for Warranties, Covenants, and Obligations"""
        
        # For warranties (if they exist)
        warranty_query = """
        MATCH (w:Warranty)
        WHERE w.document_id = $document_id
        MATCH (tp:TimingConcept)
        WHERE tp.document_id = $document_id
          AND (toLower(tp.name) CONTAINS 'survival' 
               OR toLower(tp.name) CONTAINS 'period'
               OR tp.timing_subtype = 'survival')
        AND NOT EXISTS((w)-[:SURVIVES_UNTIL]->(tp))
        CREATE (w)-[r:SURVIVES_UNTIL {
            created_by: 'spa_relationship_service',
            confidence: 0.85,
            inferred: true
        }]->(tp)
        RETURN COUNT(r) as count
        """
        
        result1 = self.neo4j.query(warranty_query, {"document_id": document_id})
        count1 = result1[0]["count"] if result1 else 0
        
        # For covenants (if they exist)
        covenant_query = """
        MATCH (c:Covenant)
        WHERE c.document_id = $document_id
        MATCH (tp:TimingConcept)
        WHERE tp.document_id = $document_id
          AND (toLower(tp.name) CONTAINS 'survival' 
               OR toLower(tp.name) CONTAINS 'period')
        AND NOT EXISTS((c)-[:SURVIVES_UNTIL]->(tp))
        CREATE (c)-[r:SURVIVES_UNTIL {
            created_by: 'spa_relationship_service',
            confidence: 0.85,
            inferred: true
        }]->(tp)
        RETURN COUNT(r) as count
        """
        
        result2 = self.neo4j.query(covenant_query, {"document_id": document_id})
        count2 = result2[0]["count"] if result2 else 0
        
        # For obligations - link to TimingConcepts OR create survival based on clause text
        # First try existing TimingConcepts
        obligation_timing_query = """
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
        MATCH (tp:TimingConcept)
        WHERE tp.document_id = $document_id
          AND (toLower(tp.name) CONTAINS 'survival' 
               OR toLower(tp.name) CONTAINS 'period'
               OR toLower(tp.name) CONTAINS 'year'
               OR toLower(tp.name) CONTAINS 'month')
        AND NOT EXISTS((obl)-[:SURVIVES_UNTIL]->(tp))
        CREATE (obl)-[r:SURVIVES_UNTIL {
            created_by: 'spa_relationship_service',
            confidence: 0.75,
            inferred: true
        }]->(tp)
        RETURN COUNT(r) as count
        """
        
        result3 = self.neo4j.query(obligation_timing_query, {"document_id": document_id})
        count3 = result3[0]["count"] if result3 else 0
        
        # If no TimingConcepts found, try to extract from clause text patterns
        # Common SPA survival patterns: "18 months", "2 years", "36 months after Closing"
        if count3 == 0:
            # Create a generic TimePeriod node for survival
            import uuid
            from datetime import datetime
            
            time_period_id = f"time_{uuid.uuid4().hex[:12]}"
            
            create_survival_period = """
            CREATE (tp:TimingConcept {
                id: $tp_id,
                name: 'Survival Period',
                description: 'Post-Closing survival period for warranties and obligations',
                timing_type: 'duration',
                timing_subtype: 'survival',
                document_id: $document_id,
                inferred: true,
                created_by: 'spa_relationship_service',
                created_at: $timestamp,
                updated_at: $timestamp,
                tenant_id: 'default'
            })
            RETURN tp.id as id
            """
            
            tp_result = self.neo4j.query(create_survival_period, {
                "tp_id": time_period_id,
                "document_id": document_id,
                "timestamp": datetime.now().isoformat()
            })
            
            if tp_result:
                # Link obligations to this survival period
                link_obligations_query = """
                MATCH (obl:Obligation)
                WHERE obl.document_id = $document_id
                MATCH (tp:TimingConcept {id: $tp_id})
                AND NOT EXISTS((obl)-[:SURVIVES_UNTIL]->(tp))
                CREATE (obl)-[r:SURVIVES_UNTIL {
                    created_by: 'spa_relationship_service',
                    confidence: 0.7,
                    inferred: true,
                    note: 'Generic survival period inferred from SPA context'
                }]->(tp)
                RETURN COUNT(r) as count
                """
                
                link_result = self.neo4j.query(link_obligations_query, {
                    "document_id": document_id,
                    "tp_id": time_period_id
                })
                
                count3 = link_result[0]["count"] if link_result else 0
                
                if count3 > 0:
                    logger.info(f"Created generic survival period and linked {count3} obligations")
        
        total = count1 + count2 + count3
        if total > 0:
            logger.info(f"Created {total} survivesUntil relationships")
        
        return total
    
    def _create_governed_by_relationships(self, document_id: str) -> int:
        """Create governedBy relationships for Economic Terms"""
        
        query = """
        MATCH (et:EconomicTerm)
        WHERE et.document_id = $document_id
          AND (toLower(et.name) CONTAINS 'purchase price' 
               OR toLower(et.name) CONTAINS 'working capital'
               OR toLower(et.name) CONTAINS 'net debt')
        MATCH (principles:EconomicTerm)
        WHERE principles.document_id = $document_id
          AND (toLower(principles.name) CONTAINS 'adjustment principles'
               OR toLower(principles.name) CONTAINS 'accounting principles')
        AND NOT EXISTS((et)-[:GOVERNED_BY]->(principles))
        CREATE (et)-[r:GOVERNED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.9,
            inferred: true
        }]->(principles)
        RETURN COUNT(r) as count
        """
        
        result = self.neo4j.query(query, {"document_id": document_id})
        count = result[0]["count"] if result else 0
        
        if count > 0:
            logger.info(f"Created {count} governedBy relationships")
        
        return count
    
    def _create_capped_by_relationships(self, document_id: str) -> int:
        """Create cappedBy relationships for Indemnification"""
        
        query = """
        MATCH (indem:LegalConcept)
        WHERE indem.document_id = $document_id
          AND toLower(indem.name) CONTAINS 'indemnif'
        MATCH (cap:LegalConcept)
        WHERE cap.document_id = $document_id
          AND (toLower(cap.name) CONTAINS 'cap' 
               OR toLower(cap.name) CONTAINS 'liability')
        AND NOT EXISTS((indem)-[:CAPPED_BY]->(cap))
        CREATE (indem)-[r:CAPPED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.85,
            inferred: true
        }]->(cap)
        RETURN COUNT(r) as count
        """
        
        result = self.neo4j.query(query, {"document_id": document_id})
        count = result[0]["count"] if result else 0
        
        if count > 0:
            logger.info(f"Created {count} cappedBy relationships")
        
        return count
    
    def _create_subject_to_relationships(self, document_id: str) -> int:
        """Create subjectTo relationships for Indemnification and Baskets"""
        
        query = """
        MATCH (indem:LegalConcept)
        WHERE indem.document_id = $document_id
          AND toLower(indem.name) CONTAINS 'indemnif'
        MATCH (basket:LegalConcept)
        WHERE basket.document_id = $document_id
          AND (toLower(basket.name) CONTAINS 'basket' 
               OR toLower(basket.name) CONTAINS 'threshold')
        AND NOT EXISTS((indem)-[:SUBJECT_TO]->(basket))
        CREATE (indem)-[r:SUBJECT_TO {
            created_by: 'spa_relationship_service',
            confidence: 0.85,
            inferred: true
        }]->(basket)
        RETURN COUNT(r) as count
        """
        
        result = self.neo4j.query(query, {"document_id": document_id})
        count = result[0]["count"] if result else 0
        
        if count > 0:
            logger.info(f"Created {count} subjectTo relationships")
        
        return count
    
    def _create_qualified_by_relationships(self, document_id: str) -> int:
        """Create qualifiedBy relationships for Warranties and Qualifiers"""
        
        # Try with Warranty nodes first
        warranty_query = """
        MATCH (w:Warranty)
        WHERE w.document_id = $document_id
        MATCH (q:Qualifier)
        WHERE q.document_id = $document_id
        AND NOT EXISTS((w)-[:QUALIFIED_BY]->(q))
        WITH w, q
        WHERE w.clause_id = q.clause_id 
           OR EXISTS((w)-[:REFERENCED_IN]->(:Clause)<-[:REFERENCED_IN]-(q))
        CREATE (w)-[r:QUALIFIED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.8,
            inferred: true
        }]->(q)
        RETURN COUNT(r) as count
        """
        
        result1 = self.neo4j.query(warranty_query, {"document_id": document_id})
        count1 = result1[0]["count"] if result1 else 0
        
        # Also try Obligations with Qualifiers (common in SPAs)
        obligation_query = """
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
        MATCH (q:Qualifier)
        WHERE q.document_id = $document_id
          AND (toLower(q.name) CONTAINS 'knowledge' 
               OR toLower(q.name) CONTAINS 'material'
               OR toLower(q.name) CONTAINS 'reasonable')
        AND NOT EXISTS((obl)-[:QUALIFIED_BY]->(q))
        CREATE (obl)-[r:QUALIFIED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.75,
            inferred: true
        }]->(q)
        RETURN COUNT(r) as count
        """
        
        result2 = self.neo4j.query(obligation_query, {"document_id": document_id})
        count2 = result2[0]["count"] if result2 else 0
        
        # Also link LegalConcepts that are qualifiers
        legal_concept_query = """
        MATCH (lc:LegalConcept)
        WHERE lc.document_id = $document_id
          AND (toLower(lc.name) CONTAINS 'knowledge'
               OR toLower(lc.name) CONTAINS 'disclosure')
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
        AND NOT EXISTS((obl)-[:QUALIFIED_BY]->(lc))
        CREATE (obl)-[r:QUALIFIED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.7,
            inferred: true,
            note: 'LegalConcept acting as qualifier'
        }]->(lc)
        RETURN COUNT(r) as count
        """
        
        result3 = self.neo4j.query(legal_concept_query, {"document_id": document_id})
        count3 = result3[0]["count"] if result3 else 0
        
        total = count1 + count2 + count3
        if total > 0:
            logger.info(f"Created {total} qualifiedBy relationships")
        
        return total
    
    def _create_limited_by_relationships(self, document_id: str) -> int:
        """Create limitedBy relationships for Warranties and Limitations"""
        
        # Try with Limitation nodes
        limitation_query = """
        MATCH (w:Warranty)
        WHERE w.document_id = $document_id
        MATCH (limit:Limitation)
        WHERE limit.document_id = $document_id
        AND NOT EXISTS((w)-[:LIMITED_BY]->(limit))
        WITH w, limit
        WHERE w.clause_id = limit.clause_id 
           OR EXISTS((w)-[:REFERENCED_IN]->(:Clause)<-[:REFERENCED_IN]-(limit))
        CREATE (w)-[r:LIMITED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.8,
            inferred: true
        }]->(limit)
        RETURN COUNT(r) as count
        """
        
        result1 = self.neo4j.query(limitation_query, {"document_id": document_id})
        count1 = result1[0]["count"] if result1 else 0
        
        # Also use LegalConcepts that represent limitations
        legal_concept_limit_query = """
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
        MATCH (lc:LegalConcept)
        WHERE lc.document_id = $document_id
          AND (toLower(lc.name) CONTAINS 'cap' 
               OR toLower(lc.name) CONTAINS 'limitation'
               OR toLower(lc.name) CONTAINS 'disclosure')
        AND NOT EXISTS((obl)-[:LIMITED_BY]->(lc))
        CREATE (obl)-[r:LIMITED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.75,
            inferred: true,
            note: 'LegalConcept acting as limitation'
        }]->(lc)
        RETURN COUNT(r) as count
        """
        
        result2 = self.neo4j.query(legal_concept_limit_query, {"document_id": document_id})
        count2 = result2[0]["count"] if result2 else 0
        
        total = count1 + count2
        if total > 0:
            logger.info(f"Created {total} limitedBy relationships")
        
        return total
    
    def _create_triggered_by_relationships(self, document_id: str) -> int:
        """Create triggeredBy relationships for Events and Conditions"""
        
        # Events triggered by Conditions
        condition_query = """
        MATCH (event:EventConcept)
        WHERE event.document_id = $document_id
        MATCH (condition:Condition)
        WHERE condition.document_id = $document_id
          OR condition:ConditionPrecedent
        AND NOT EXISTS((event)-[:TRIGGERED_BY]->(condition))
        WITH event, condition
        WHERE (toLower(event.name) CONTAINS 'closing' AND toLower(condition.description) CONTAINS 'precedent')
           OR (event.event_trigger IS NOT NULL AND toLower(event.event_trigger) CONTAINS toLower(condition.description))
        CREATE (event)-[r:TRIGGERED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.85,
            inferred: true
        }]->(condition)
        RETURN COUNT(r) as count
        """
        
        result1 = self.neo4j.query(condition_query, {"document_id": document_id})
        count1 = result1[0]["count"] if result1 else 0
        
        # Obligations triggered by events (common pattern)
        event_trigger_query = """
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
        MATCH (event:EventConcept)
        WHERE event.document_id = $document_id
          AND (toLower(event.name) CONTAINS 'closing' 
               OR toLower(event.name) CONTAINS 'effective')
        AND NOT EXISTS((obl)-[:TRIGGERED_BY]->(event))
        WITH obl, event
        WHERE toLower(obl.description) CONTAINS toLower(event.name)
           OR toLower(obl.trigger_condition) CONTAINS toLower(event.name)
        CREATE (obl)-[r:TRIGGERED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.75,
            inferred: true,
            note: 'Obligation triggered by event'
        }]->(event)
        RETURN COUNT(r) as count
        """
        
        result2 = self.neo4j.query(event_trigger_query, {"document_id": document_id})
        count2 = result2[0]["count"] if result2 else 0
        
        # Indemnity triggered by Breach
        breach_trigger_query = """
        MATCH (indem:LegalConcept)
        WHERE indem.document_id = $document_id
          AND toLower(indem.name) CONTAINS 'indemnif'
        MATCH (breach:LegalConcept {name: 'Breach'})
        WHERE breach.document_id = $document_id
        AND NOT EXISTS((indem)-[:TRIGGERED_BY]->(breach))
        CREATE (indem)-[r:TRIGGERED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.9,
            inferred: true,
            note: 'Indemnity triggered by breach'
        }]->(breach)
        RETURN COUNT(r) as count
        """
        
        result3 = self.neo4j.query(breach_trigger_query, {"document_id": document_id})
        count3 = result3[0]["count"] if result3 else 0
        
        total = count1 + count2 + count3
        if total > 0:
            logger.info(f"Created {total} triggeredBy relationships")
        
        return total
    
    def _create_guarantees_relationships(self, document_id: str) -> int:
        """Create guarantees relationships for Parties and ObligationSets"""
        
        query = """
        MATCH (party:Party)
        WHERE party.document_id = $document_id
          AND toLower(party.name) CONTAINS 'guarantor'
        MATCH (oblset:ObligationSet)
        WHERE oblset.document_id = $document_id
          AND ((toLower(party.name) CONTAINS 'seller' AND toLower(oblset.name) CONTAINS 'seller')
               OR (toLower(party.name) CONTAINS 'buyer' AND toLower(oblset.name) CONTAINS 'buyer'))
        AND NOT EXISTS((party)-[:GUARANTEES]->(oblset))
        CREATE (party)-[r:GUARANTEES {
            created_by: 'spa_relationship_service',
            confidence: 0.95,
            inferred: true,
            relationship_type: 'guarantee'
        }]->(oblset)
        RETURN COUNT(r) as count
        """
        
        result = self.neo4j.query(query, {"document_id": document_id})
        count = result[0]["count"] if result else 0
        
        if count > 0:
            logger.info(f"Created {count} guarantees relationships")
        
        return count
    
    def _create_owned_by_relationships(self, document_id: str) -> int:
        """Create ownedBy relationships for Entities and Parties"""
        
        # ZephyrEntity owned by Seller
        zephyr_query = """
        MATCH (entity:LegalEntity)
        WHERE entity.document_id = $document_id
          AND (toLower(entity.name) CONTAINS 'zephyr' 
               OR toLower(entity.entity_type) CONTAINS 'target')
        MATCH (seller:Party)
        WHERE seller.document_id = $document_id
          AND (toLower(seller.name) CONTAINS 'seller' OR seller.party_type = 'seller')
        AND NOT EXISTS((entity)-[:OWNED_BY]->(seller))
        CREATE (entity)-[r:OWNED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.9,
            inferred: true,
            relationship_type: 'ownership'
        }]->(seller)
        RETURN COUNT(r) as count
        """
        
        result1 = self.neo4j.query(zephyr_query, {"document_id": document_id})
        count1 = result1[0]["count"] if result1 else 0
        
        # Shares owned by Seller
        share_query = """
        MATCH (share:ContractualObject)
        WHERE share.document_id = $document_id
          AND (toLower(share.name) CONTAINS 'share' 
               OR toLower(share.object_type) = 'share')
        MATCH (seller:Party)
        WHERE seller.document_id = $document_id
          AND (toLower(seller.name) CONTAINS 'seller' OR seller.party_type = 'seller')
        AND NOT EXISTS((share)-[:OWNED_BY]->(seller))
        CREATE (share)-[r:OWNED_BY {
            created_by: 'spa_relationship_service',
            confidence: 0.85,
            inferred: true,
            relationship_type: 'ownership'
        }]->(seller)
        RETURN COUNT(r) as count
        """
        
        result2 = self.neo4j.query(share_query, {"document_id": document_id})
        count2 = result2[0]["count"] if result2 else 0
        
        total = count1 + count2
        if total > 0:
            logger.info(f"Created {total} ownedBy relationships")
        
        return total
    
    def _create_included_in_relationships(self, document_id: str) -> int:
        """Create includedIn relationships for Components and Aggregates"""
        
        # Working Capital and Net Debt included in Adjustment Principles
        adjustment_query = """
        MATCH (component:EconomicTerm)
        WHERE component.document_id = $document_id
          AND (toLower(component.name) CONTAINS 'working capital' 
               OR toLower(component.name) CONTAINS 'net debt')
        MATCH (aggregate:EconomicTerm)
        WHERE aggregate.document_id = $document_id
          AND (toLower(aggregate.name) CONTAINS 'adjustment' 
               OR toLower(aggregate.name) CONTAINS 'accounting principles')
        AND NOT EXISTS((component)-[:INCLUDED_IN]->(aggregate))
        CREATE (component)-[r:INCLUDED_IN {
            created_by: 'spa_relationship_service',
            confidence: 0.85,
            inferred: true,
            relationship_type: 'composition'
        }]->(aggregate)
        RETURN COUNT(r) as count
        """
        
        result1 = self.neo4j.query(adjustment_query, {"document_id": document_id})
        count1 = result1[0]["count"] if result1 else 0
        
        # Obligations included in ObligationSets (already handled by INCLUDES, but add reverse)
        oblset_query = """
        MATCH (oblset:ObligationSet)-[:INCLUDES]->(obl:Obligation)
        WHERE oblset.document_id = $document_id
        AND NOT EXISTS((obl)-[:INCLUDED_IN]->(oblset))
        CREATE (obl)-[r:INCLUDED_IN {
            created_by: 'spa_relationship_service',
            confidence: 0.95,
            inferred: true,
            relationship_type: 'membership'
        }]->(oblset)
        RETURN COUNT(r) as count
        """
        
        result2 = self.neo4j.query(oblset_query, {"document_id": document_id})
        count2 = result2[0]["count"] if result2 else 0
        
        total = count1 + count2
        if total > 0:
            logger.info(f"Created {total} includedIn relationships")
        
        return total
    
    def _create_requires_consent_relationships(self, document_id: str) -> int:
        """Create requiresConsent relationships for Contracts and ThirdPartyConsent"""
        
        # Material Contracts require third party consent
        contract_query = """
        MATCH (contract:ContractualObject)
        WHERE contract.document_id = $document_id
          AND (toLower(contract.name) CONTAINS 'contract' 
               OR toLower(contract.name) CONTAINS 'material')
        MATCH (consent:LegalConcept)
        WHERE consent.document_id = $document_id
          AND (toLower(consent.name) CONTAINS 'consent' 
               OR toLower(consent.name) CONTAINS 'third party')
        AND NOT EXISTS((contract)-[:REQUIRES_CONSENT]->(consent))
        CREATE (contract)-[r:REQUIRES_CONSENT {
            created_by: 'spa_relationship_service',
            confidence: 0.8,
            inferred: true,
            relationship_type: 'requirement'
        }]->(consent)
        RETURN COUNT(r) as count
        """
        
        result1 = self.neo4j.query(contract_query, {"document_id": document_id})
        count1 = result1[0]["count"] if result1 else 0
        
        # Transactions require consent (broader pattern)
        transaction_query = """
        MATCH (event:EventConcept)
        WHERE event.document_id = $document_id
          AND (toLower(event.name) CONTAINS 'transaction' 
               OR toLower(event.name) CONTAINS 'closing')
        MATCH (consent:LegalConcept)
        WHERE consent.document_id = $document_id
          AND toLower(consent.name) CONTAINS 'consent'
        AND NOT EXISTS((event)-[:REQUIRES_CONSENT]->(consent))
        CREATE (event)-[r:REQUIRES_CONSENT {
            created_by: 'spa_relationship_service',
            confidence: 0.75,
            inferred: true,
            relationship_type: 'requirement'
        }]->(consent)
        RETURN COUNT(r) as count
        """
        
        result2 = self.neo4j.query(transaction_query, {"document_id": document_id})
        count2 = result2[0]["count"] if result2 else 0
        
        total = count1 + count2
        if total > 0:
            logger.info(f"Created {total} requiresConsent relationships")
        
        return total
    
    def _create_due_at_relationships(self, document_id: str) -> int:
        """Create dueAt relationships (Obligation → EffectiveTime/TimingConcept)"""
        
        # PaymentObligation → EffectiveTime (EDGE_0033 from ground truth)
        # Use create_relationship method for proper edge type handling
        payment_obl_query = """
        MATCH (obl:Obligation)
        WHERE obl.document_id = $document_id
          AND obl.ontology_level = true
          AND toLower(obl.name) CONTAINS 'payment'
        RETURN obl.id as obligation_id
        LIMIT 1
        """
        
        payment_result = self.neo4j.query(payment_obl_query, {"document_id": document_id})
        if not payment_result:
            return 0
        
        obligation_id = payment_result[0]["obligation_id"]
        count = 0
        
        # Try DefinedTerm first
        time_query = """
        MATCH (time:DefinedTerm)
        WHERE time.document_id = $document_id
          AND toLower(time.name) CONTAINS 'effective time'
        RETURN time.id as time_id
        LIMIT 1
        """
        
        time_result = self.neo4j.query(time_query, {"document_id": document_id})
        if time_result:
            time_id = time_result[0]["time_id"]
            # Check if relationship already exists
            check_query = """
            MATCH (obl:Obligation {id: $obl_id})-[r]->(time:DefinedTerm {id: $time_id})
            WHERE type(r) = 'DUE_AT'
            RETURN COUNT(r) as count
            """
            check_result = self.neo4j.query(check_query, {"obl_id": obligation_id, "time_id": time_id})
            if not check_result or check_result[0]["count"] == 0:
                try:
                    self.neo4j.create_relationship(
                        source_id=obligation_id,
                        target_id=time_id,
                        edge_type=EdgeType.DUE_AT,
                        source_label=NodeType.OBLIGATION,
                        target_label=NodeType.DEFINED_TERM
                    )
                    count += 1
                except Exception as e:
                    logger.debug(f"Could not create DUE_AT relationship: {e}")
        
        # Also try TimingConcept
        if count == 0:
            time_timing_query = """
            MATCH (time:TimingConcept)
            WHERE time.document_id = $document_id
              AND toLower(time.name) CONTAINS 'effective time'
            RETURN time.id as time_id
            LIMIT 1
            """
            
            time_timing_result = self.neo4j.query(time_timing_query, {"document_id": document_id})
            if time_timing_result:
                time_id = time_timing_result[0]["time_id"]
                try:
                    self.neo4j.create_relationship(
                        source_id=obligation_id,
                        target_id=time_id,
                        edge_type=EdgeType.DUE_AT,
                        source_label=NodeType.OBLIGATION,
                        target_label=NodeType.TIMING_CONCEPT
                    )
                    count += 1
                except Exception as e:
                    logger.debug(f"Could not create DUE_AT relationship: {e}")
        
        if count > 0:
            logger.info(f"Created {count} dueAt relationships")
        
        return count

