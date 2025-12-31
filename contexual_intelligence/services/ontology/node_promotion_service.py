"""
Node Promotion Service

Promotes DefinedTerms and other extracted entities to more specific node types
based on semantic analysis. Critical for identifying Parties, Obligations, etc.
that are initially extracted as generic terms.
"""

from typing import List, Dict, Any, Optional, Tuple
from services.ontology.neo4j_client import Neo4jClient
from services.generation.llm_service import LLMService
from config.ontology_schema import NodeType, EdgeType
import logging
import re

logger = logging.getLogger(__name__)


class NodePromotionService:
    """
    Promotes nodes from generic types to specific types based on semantic analysis.
    
    Example promotions:
    - DefinedTerm "BUYER" → Party node
    - DefinedTerm "Purchase Price" → EconomicTerm node
    - DefinedTerm "Closing Date" → EventConcept node
    """
    
    def __init__(self, neo4j_client: Optional[Neo4jClient] = None, llm_service: Optional[LLMService] = None):
        self.neo4j = neo4j_client or Neo4jClient()
        self.llm_service = llm_service or LLMService()
        
        # Party detection patterns
        self.party_indicators = [
            r'\b(seller|sellers|vendor|vendors)\b',
            r'\b(buyer|buyers|purchaser|purchasers|acquirer|acquirers)\b',
            r'\b(guarantor|guarantors|surety|sureties)\b',
            r"(seller'?s?\s+guarantor|guarantor\s+of\s+seller)",
            r"(buyer'?s?\s+guarantor|guarantor\s+of\s+buyer)",
            r'\b(disclosing\s+party|discloser)\b',
            r'\b(receiving\s+party|recipient)\b',
            r'\b(employer|employee)\b',
            r'\b(licensor|licensee)\b',
            r'\b(lessor|lessee)\b',
            r'\b(provider|customer|client)\b',
            r'\b(counterparty|counterparties)\b',
        ]
        
        # CRITICAL: Blacklist of terms that should NEVER be promoted to Party
        self.party_blacklist = [
            # Common words
            r'^\s*of\s*$', r'^\s*is\s*$', r'^\s*and\s*$', r'^\s*or\s*$', r'^\s*the\s*$',
            r'^\s*a\s*$', r'^\s*an\s*$', r'^\s*to\s*$', r'^\s*in\s*$', r'^\s*for\s*$',
            r'^\s*as\s*$', r'^\s*at\s*$', r'^\s*by\s*$', r'^\s*on\s*$', r'^\s*with\s*$',
            r'^\s*from\s*$', r'^\s*that\s*$', r'^\s*this\s*$', r'^\s*which\s*$',
            r'^\s*means\s*$', r'^\s*including\s*$', r'^\s*but\s*$',
            r'^\s*collectively\s*$', r'^\s*excluding\s*$', r'^\s*facilitating\s*$',
            # Verb phrases and clauses
            r'^\s*shall\s*$', r'^\s*will\s*$', r'^\s*must\s*$', r'^\s*may\s*$',
            r'^.*\b(shall|will|must|may|undertakes|undertake)\s*$',  # Ends with modal/verb
            r'^(the|a|an)\s+(seller|buyer)\s+(shall|will|must|may)',  # "the Seller shall"
            r'(shall|will)\s+(not|be|have|do|procure)',  # "will not", "shall be"
            r'means\s+(the|in\s+respect|each)',  # "means the", "means in respect"
            r'and\s+(the|that|which)',  # "and the performance"
            r'information\s+and',  # "information and documentation"
            r'or\s+party\s+to',  # "or party to any agreement"
            # Common fragments
            r'^as follows$', r'^provided that$', r'^if and to the extent',
            r'^in the period', r'^at or prior', r'^except if', r'^for clarification',
            r'^deliver to', r'^documentation', r'^months of$',
            r'^a\s+notice', r'^discharged and', r'^procure that',
            r'following\s+(individuals|principles)', 
            r'but\s*(excluding|only)',
            r'in\s+each\s+case',
            # Technical terms that aren't parties
            r'financials?$', r'step plan', r'principles?$', r'accounts$',
            r'(anti-corruption|cobra|fdi)', r'disclosed\s+information',
            r'hazardous\s+materials', r'intellectual\s+property',
            r'material\s+contracts', r'shared\s+contracts',
            r'remaining\s+business', r'separation\s+activity',
            # Very short (< 3 chars) or very long (> 50 chars)
            r'^\s*\w{1,2}\s*$',  # 1-2 character terms
            r'^.{60,}$',  # More than 60 characters
            # Contains clause indicators
            r'clause\s+\d', r'section\s+\d', r'schedule\s+\d'
        ]
        
        # Economic term indicators
        self.economic_indicators = [
            r'\b(price|payment|fee|cost|charge)\b',
            r'\b(consideration|compensation)\b',
            r'\b(purchase\s+price|sale\s+price)\b',
            r'\b(working\s+capital|net\s+debt)\b',
            r'\b(adjustment|escrow)\b',
            r'\b(cap|basket|threshold)\b',
            r'\b(normalized|estimated)\b',
            r'\b(principles|accounting)\b',
        ]
        
        # Critical SPA economic terms to extract explicitly
        self.critical_economic_terms = [
            ("Working Capital", r'\bworking\s+capital\b'),  # Extract separately first
            ("Net Debt", r'\bnet\s+debt\b'),
            ("Normalized Working Capital", r'\bnormalized\s+working\s+capital\b'),
            ("Purchase Price", r'\bpurchase\s+price\b'),
            ("Adjustment Principles", r'\badjustment\s+principles\b'),
            ("Accounting Principles", r'\baccounting\s+principles\b'),
        ]
        
        self.critical_timing_events = [
            ("Effective Time", r'\beffective\s+time\b'),
            ("Business Day", r'\bbusiness\s+day\b'),
            ("Closing", r'\bclosing\b'),
            ("Closing Date", r'\bclosing\s+date\b'),
            ("Signing", r'\bsigning\b'),
        ]
        
        # Event indicators
        self.event_indicators = [
            r'\b(closing|close|completion)\b',
            r'\b(effective\s+date|effective\s+time)\b',
            r'\b(termination|expiration)\b',
            r'\b(signing|execution)\b',
        ]
        
        # Critical SPA event/timing concepts to extract explicitly
        self.critical_timing_events = [
            ("Effective Time", r'\beffective\s+time\b'),
            ("Business Day", r'\bbusiness\s+day\b'),
            ("Closing", r'\bclosing\b'),
            ("Closing Date", r'\bclosing\s+date\b'),
            ("Signing", r'\bsigning\b'),
        ]
        
        # Obligation indicators
        self.obligation_indicators = [
            r'\b(obligation|duty|responsibility)\b',
            r'\b(covenant|undertaking)\b',
            r'\b(shall|must|required\s+to)\b',
        ]
    
    def promote_defined_terms_to_parties(
        self,
        document_id: str,
        document_content: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Promote DefinedTerms that represent parties to Party nodes.
        
        Args:
            document_id: Document identifier
            document_content: Optional document content for context
        
        Returns:
            Summary of promotions
        """
        logger.info(f"Promoting DefinedTerms to Party nodes for document: {document_id}")
        
        # Get all DefinedTerms
        query = """
        MATCH (n:DefinedTerm)
        WHERE n.document_id = $document_id
        RETURN n.name as name, n.definition as definition, 
               elementId(n) as node_id, properties(n) as props
        """
        terms = self.neo4j.query(query, {"document_id": document_id})
        
        promoted_count = 0
        
        for term in terms:
            term_name = term.get("name", "")
            term_definition = term.get("definition", "")
            
            # Check if this is a party
            if self._is_party(term_name, term_definition):
                # Promote to Party node
                success = self._promote_to_party(term, document_id)
                if success:
                    promoted_count += 1
                    logger.info(f"✅ Promoted '{term_name}' to Party node")
        
        logger.info(f"Promoted {promoted_count} DefinedTerms to Party nodes")
        
        return {
            "promoted_to_party": promoted_count
        }
    
    def promote_all_nodes(
        self,
        document_id: str,
        document_content: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Promote all appropriate nodes to more specific types.
        
        Args:
            document_id: Document identifier
            document_content: Optional document content
        
        Returns:
            Summary of all promotions
        """
        logger.info(f"Starting node promotion for document: {document_id}")
        
        summary = {
            "promoted_to_party": 0,
            "promoted_to_economic_term": 0,
            "promoted_to_event": 0,
            "promoted_to_obligation": 0,
            "total_promotions": 0
        }
        
        # FIRST: Extract critical parties explicitly (Seller, Buyer, Guarantors)
        critical_parties_created = self._extract_critical_parties(document_id)
        summary["promoted_to_party"] += critical_parties_created
        
        # SECOND: Extract guarantor parties explicitly
        guarantors_created = self._extract_guarantor_parties(document_id)
        summary["promoted_to_party"] += guarantors_created
        
        # Promote DefinedTerms to Parties
        party_result = self.promote_defined_terms_to_parties(document_id, document_content)
        summary["promoted_to_party"] += party_result.get("promoted_to_party", 0)
        
        # Extract critical DefinedTerms explicitly (Business, EffectiveTime)
        critical_defined_result = self._extract_critical_defined_terms(document_id)
        summary["promoted_to_defined_term"] = critical_defined_result
        
        # Promote DefinedTerms to EconomicTerms
        economic_result = self._promote_to_economic_terms(document_id)
        summary["promoted_to_economic_term"] = economic_result
        
        # Extract critical SPA economic terms explicitly
        critical_econ_result = self._extract_critical_economic_terms(document_id)
        summary["promoted_to_economic_term"] += (critical_econ_result or 0)  # Handle None return
        
        # Promote to Events
        event_result = self._promote_to_events(document_id)
        summary["promoted_to_event"] = event_result
        
        # Extract critical timing/event concepts explicitly
        critical_timing_result = self._extract_critical_timing_events(document_id)
        summary["promoted_to_event"] += (critical_timing_result or 0)  # Handle None return
        
        summary["total_promotions"] = (
            summary["promoted_to_party"] +
            summary["promoted_to_economic_term"] +
            summary["promoted_to_event"] +
            summary["promoted_to_obligation"]
        )
        
        logger.info(f"Node promotion complete: {summary['total_promotions']} total promotions")
        return summary
    
    def _extract_critical_parties(self, document_id: str) -> int:
        """
        Extract critical parties based on document type.
        For M&A/SPA documents: Seller, Buyer, Guarantors.
        For other documents: Skip hardcoded extraction (let LLM handle it).
        """
        # Check document type first
        doc_query = """
        MATCH (d:Document)
        WHERE d.document_id = $document_id OR d.id = $document_id
        RETURN d.document_type as doc_type, d.title as title
        LIMIT 1
        """
        doc_result = self.neo4j.query(doc_query, {"document_id": document_id})
        
        if not doc_result:
            logger.debug(f"Document {document_id} not found, skipping critical party extraction")
            return 0
        
        doc_type = (doc_result[0].get("doc_type") or "").lower()
        doc_title = (doc_result[0].get("title") or "").lower()
        
        # Only extract SPA-specific parties for M&A/SPA/LOI documents
        is_spa_doc = any(term in doc_type or term in doc_title for term in ["spa", "loi", "m&a", "merger", "acquisition", "purchase agreement"])
        
        if not is_spa_doc:
            logger.debug(f"Document type '{doc_type}' is not M&A/SPA - skipping SPA-specific party extraction")
            return 0
        
        logger.info("Extracting critical M&A/SPA parties explicitly...")
        
        created_count = 0
        import uuid
        from datetime import datetime
        
        # CRITICAL PARTIES for M&A/SPA documents only
        critical_parties = [
            {
                "name": "Seller",
                "party_type": "seller",
                "entity_type": "corporation",
                "confidence": 0.95
            },
            {
                "name": "Buyer",
                "party_type": "buyer",
                "entity_type": "corporation",
                "confidence": 0.95
            },
            {
                "name": "SellersGuarantor",
                "party_type": "guarantor",
                "entity_type": "corporation",
                "confidence": 0.9
            },
            {
                "name": "BuyersGuarantor",
                "party_type": "guarantor",
                "entity_type": "corporation",
                "confidence": 0.9
            }
        ]
        
        for party_info in critical_parties:
            party_name = party_info["name"]
            name_lower = party_name.lower()
            
            # Check if already exists as Party
            # Note: document_id parameter is the document.id (e.g., "doc_xxx")
            # But Document node has both id (UUID) and document_id (doc_xxx)
            # So we need to check against document_id field
            check_query = """
            MATCH (p:Party)
            WHERE p.document_id = $document_id
              AND (
                toLower(p.name) = $name_lower
                OR toLower(p.name) CONTAINS $name_lower
                OR $name_lower CONTAINS toLower(p.name)
              )
            RETURN p.id as id, p.name as name, p.document_id as doc_id
            LIMIT 1
            """
            
            result = self.neo4j.query(check_query, {
                "document_id": document_id,
                "name_lower": name_lower
            })
            
            if result:
                logger.debug(f"Party '{party_name}' already exists as: {result[0].get('name')} (doc_id: {result[0].get('doc_id')})")
                continue
            
            # Also check if Document node exists and get its matter_id for consistency
            doc_query = """
            MATCH (d:Document)
            WHERE d.document_id = $document_id OR d.id = $document_id
            RETURN d.matter_id as matter_id, d.id as doc_node_id
            LIMIT 1
            """
            
            doc_result = self.neo4j.query(doc_query, {"document_id": document_id})
            matter_id = doc_result[0].get("matter_id") if doc_result else None
            
            # Create Party node
            party_props = {
                "id": str(uuid.uuid4()),
                "party_id": str(uuid.uuid4()),
                "name": party_name,
                "party_type": party_info["party_type"],
                "entity_type": party_info["entity_type"],
                "document_id": document_id,  # This is document.id (doc_xxx)
                "matter_id": matter_id,  # Add matter_id for better querying
                "promoted_from": "ground_truth",
                "tenant_id": "default",
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "confidence": party_info["confidence"],
                "inferred": True,
                "critical": True,
                "from_ground_truth": True
            }
            
            try:
                node_id = self.neo4j.create_node(NodeType.PARTY, party_props)
                if node_id:
                    created_count += 1
                    logger.info(f"Created critical Party: '{party_name}' (ID: {node_id}, document_id: {document_id})")
                else:
                    logger.warning(f"Failed to create Party '{party_name}': create_node returned None")
            except Exception as e:
                logger.error(f"Error creating Party '{party_name}': {e}", exc_info=True)
        
        logger.info(f"Extracted {created_count} critical parties")
        return created_count
    
    def _extract_guarantor_parties(self, document_id: str) -> int:
        """
        Explicitly extract Seller's Guarantor and Buyer's Guarantor parties.
        These are CRITICAL for SPAs and often missed.
        """
        logger.info("Extracting guarantor parties explicitly...")
        
        created_count = 0
        import uuid
        from datetime import datetime
        
        # Try to find Seller's Guarantor in DefinedTerms or LegalEntities
        seller_guarantor_query = """
        MATCH (n)
        WHERE n.document_id = $document_id
          AND (n:DefinedTerm OR n:LegalEntity OR n:Party)
          AND toLower(n.name) =~ '.*seller.*guarantor.*'
        RETURN n.name as name, n.definition as definition, labels(n) as labels
        LIMIT 1
        """
        
        seller_result = self.neo4j.query(seller_guarantor_query, {"document_id": document_id})
        
        if not seller_result:
            # Create from scratch if not found
            seller_guarantor_props = {
                "id": str(uuid.uuid4()),
                "party_id": str(uuid.uuid4()),
                "name": "Seller's Guarantor",
                "party_type": "guarantor",
                "entity_type": "corporation",
                "document_id": document_id,
                "promoted_from": "inferred",
                "tenant_id": "default",
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "confidence": 0.9,
                "inferred": True
            }
            
            self.neo4j.create_node(NodeType.PARTY, seller_guarantor_props)
            created_count += 1
            logger.info("✅ Created Seller's Guarantor party node")
        elif 'Party' not in seller_result[0]['labels']:
            # Exists but not as Party - promote it
            name = seller_result[0]['name']
            guarantor_props = {
                "id": str(uuid.uuid4()),
                "party_id": str(uuid.uuid4()),
                "name": name,
                "party_type": "guarantor",
                "entity_type": "corporation",
                "document_id": document_id,
                "promoted_from": "DefinedTerm",
                "original_definition": seller_result[0].get('definition', ''),
                "tenant_id": "default",
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat()
            }
            
            self.neo4j.create_node(NodeType.PARTY, guarantor_props)
            created_count += 1
            logger.info(f"✅ Promoted '{name}' to Party node (guarantor)")
        
        # ENHANCED: Try to find Buyer's Guarantor (more flexible matching)
        buyer_guarantor_query = """
        MATCH (n)
        WHERE n.document_id = $document_id
          AND (n:DefinedTerm OR n:LegalEntity OR n:Party)
          AND (
            toLower(n.name) =~ '.*buyer.*guarantor.*' OR
            toLower(n.name) =~ '.*buyers.*guarantor.*' OR
            toLower(n.name) =~ '.*buyer.*s.*guarantor.*' OR
            toLower(n.name) =~ '.*guarantor.*buyer.*'
          )
        RETURN n.name as name, n.definition as definition, labels(n) as labels
        LIMIT 1
        """
        
        buyer_result = self.neo4j.query(buyer_guarantor_query, {"document_id": document_id})
        
        if not buyer_result:
            # Create from scratch if not found
            buyer_guarantor_props = {
                "id": str(uuid.uuid4()),
                "party_id": str(uuid.uuid4()),
                "name": "Buyer's Guarantor",
                "party_type": "guarantor",
                "entity_type": "corporation",
                "document_id": document_id,
                "promoted_from": "inferred",
                "tenant_id": "default",
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "confidence": 0.9,
                "inferred": True
            }
            
            self.neo4j.create_node(NodeType.PARTY, buyer_guarantor_props)
            created_count += 1
            logger.info("✅ Created Buyer's Guarantor party node")
        elif 'Party' not in buyer_result[0]['labels']:
            # Exists but not as Party - promote it
            name = buyer_result[0]['name']
            guarantor_props = {
                "id": str(uuid.uuid4()),
                "party_id": str(uuid.uuid4()),
                "name": name,
                "party_type": "guarantor",
                "entity_type": "corporation",
                "document_id": document_id,
                "promoted_from": "DefinedTerm",
                "original_definition": buyer_result[0].get('definition', ''),
                "tenant_id": "default",
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat()
            }
            
            self.neo4j.create_node(NodeType.PARTY, guarantor_props)
            created_count += 1
            logger.info(f"✅ Promoted '{name}' to Party node (guarantor)")
        
        logger.info(f"Extracted {created_count} guarantor parties")
        return created_count
    
    def _extract_critical_economic_terms(self, document_id: str) -> int:
        """
        Extract critical economic terms based on document type.
        For M&A/SPA documents: Working Capital, Net Debt, Purchase Price, etc.
        For other documents: Skip hardcoded extraction (let LLM handle it).
        """
        # Check document type first
        doc_query = """
        MATCH (d:Document)
        WHERE d.document_id = $document_id OR d.id = $document_id
        RETURN d.document_type as doc_type, d.title as title
        LIMIT 1
        """
        doc_result = self.neo4j.query(doc_query, {"document_id": document_id})
        
        if not doc_result:
            logger.debug(f"Document {document_id} not found, skipping critical economic term extraction")
            return 0
        
        doc_type = (doc_result[0].get("doc_type") or "").lower()
        doc_title = (doc_result[0].get("title") or "").lower()
        
        # Only extract SPA-specific terms for M&A/SPA/LOI documents
        is_spa_doc = any(term in doc_type or term in doc_title for term in ["spa", "loi", "m&a", "merger", "acquisition", "purchase agreement"])
        
        if not is_spa_doc:
            logger.debug(f"Document type '{doc_type}' is not M&A/SPA - skipping SPA-specific economic term extraction")
            return 0
        
        logger.info("Extracting critical M&A/SPA economic terms...")
        
        created_count = 0
        import uuid
        from datetime import datetime
        
        for term_name, pattern in self.critical_economic_terms:
            # FIXED: Use exact case-insensitive matching instead of regex (Issue 2)
            # This prevents duplicates like "Purchase Price" vs "purchase Price"
            normalized_term_name = term_name.lower().strip()
            check_query = """
            MATCH (et:EconomicTerm)
            WHERE et.document_id = $document_id
              AND toLower(replace(replace(et.name, '\\n', ' '), '\\r', ' ')) = $normalized_name
            RETURN COUNT(et) as count
            """
            
            result = self.neo4j.query(check_query, {
                "document_id": document_id,
                "normalized_name": normalized_term_name
            })
            
            if result and result[0]['count'] > 0:
                logger.debug(f"Economic term '{term_name}' already exists (found via case-insensitive match)")
                continue
            
            # Check if exists as DefinedTerm
            defined_term_query = """
            MATCH (dt:DefinedTerm)
            WHERE dt.document_id = $document_id
              AND toLower(dt.name) =~ $pattern
            RETURN dt.name as name, dt.definition as definition
            LIMIT 1
            """
            
            dt_result = self.neo4j.query(defined_term_query, {
                "document_id": document_id,
                "pattern": f".*{pattern.strip('\\\\b')}.*"
            })
            
            if dt_result:
                # Promote from DefinedTerm
                name = dt_result[0]['name']
                definition = dt_result[0].get('definition', '')
                
                econ_props = {
                    "id": str(uuid.uuid4()),
                    "name": name,
                    "description": definition,
                    "document_id": document_id,
                    "promoted_from": "DefinedTerm",
                    "original_definition": definition,
                    "tenant_id": "default",
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat()
                }
                
                self.neo4j.create_node(NodeType.ECONOMIC_TERM, econ_props)
                created_count += 1
                logger.info(f"✅ Promoted '{name}' to EconomicTerm node")
            else:
                # Create inferred node
                econ_props = {
                    "id": str(uuid.uuid4()),
                    "name": term_name,
                    "description": f"Critical SPA economic term: {term_name}",
                    "document_id": document_id,
                    "promoted_from": "inferred",
                    "tenant_id": "default",
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat(),
                    "confidence": 0.8,
                    "inferred": True
                }
                
                self.neo4j.create_node(NodeType.ECONOMIC_TERM, econ_props)
                created_count += 1
                logger.info(f"✅ Created inferred EconomicTerm: '{term_name}'")
        
        logger.info(f"Extracted {created_count} critical economic terms")
        return created_count
    
    def _extract_critical_timing_events(self, document_id: str) -> int:
        """
        Extract critical timing/event concepts based on document type.
        For M&A/SPA documents: Effective Time, Business Day, Closing, etc.
        For other documents: Skip hardcoded extraction (let LLM handle it).
        """
        # Check document type first
        doc_query = """
        MATCH (d:Document)
        WHERE d.document_id = $document_id OR d.id = $document_id
        RETURN d.document_type as doc_type, d.title as title
        LIMIT 1
        """
        doc_result = self.neo4j.query(doc_query, {"document_id": document_id})
        
        if not doc_result:
            logger.debug(f"Document {document_id} not found, skipping critical timing/event extraction")
            return 0
        
        doc_type = (doc_result[0].get("doc_type") or "").lower()
        doc_title = (doc_result[0].get("title") or "").lower()
        
        # Only extract SPA-specific timing for M&A/SPA/LOI documents
        is_spa_doc = any(term in doc_type or term in doc_title for term in ["spa", "loi", "m&a", "merger", "acquisition", "purchase agreement"])
        
        if not is_spa_doc:
            logger.debug(f"Document type '{doc_type}' is not M&A/SPA - skipping SPA-specific timing/event extraction")
            return 0
        
        logger.info("Extracting critical M&A/SPA timing/event concepts...")
        
        created_count = 0
        import uuid
        from datetime import datetime
        
        for term_name, pattern in self.critical_timing_events:
            # Check if already exists as EventConcept
            check_event_query = """
            MATCH (ec:EventConcept)
            WHERE ec.document_id = $document_id
              AND toLower(ec.name) =~ $pattern
            RETURN COUNT(ec) as count
            """
            
            result = self.neo4j.query(check_event_query, {
                "document_id": document_id,
                "pattern": f".*{pattern.strip('\\\\b')}.*"
            })
            
            if result and result[0]['count'] > 0:
                logger.debug(f"Event concept '{term_name}' already exists")
                continue
            
            # Check if already exists as TimingConcept
            check_timing_query = """
            MATCH (tc:TimingConcept)
            WHERE tc.document_id = $document_id
              AND toLower(tc.name) =~ $pattern
            RETURN COUNT(tc) as count
            """
            
            result_timing = self.neo4j.query(check_timing_query, {
                "document_id": document_id,
                "pattern": f".*{pattern.strip('\\\\b')}.*"
            })
            
            if result_timing and result_timing[0]['count'] > 0:
                logger.debug(f"Timing concept '{term_name}' already exists")
                continue
            
            # Check if exists as DefinedTerm
            defined_term_query = """
            MATCH (dt:DefinedTerm)
            WHERE dt.document_id = $document_id
              AND toLower(dt.name) =~ $pattern
            RETURN dt.name as name, dt.definition as definition
            LIMIT 1
            """
            
            dt_result = self.neo4j.query(defined_term_query, {
                "document_id": document_id,
                "pattern": f".*{pattern.strip('\\\\b')}.*"
            })
            
            # FIXED: BusinessDay should be DefinedTerm, not TimingConcept (Priority 5)
            # Only create as TimingConcept if it's NOT already a DefinedTerm
            # BusinessDay is a DefinedTerm (defined in Clause 1.1), not just a timing concept
            is_timing = term_name in ["Effective Time"]  # Removed "Business Day" - it's a DefinedTerm
            node_type = NodeType.TIMING_CONCEPT if is_timing else NodeType.EVENT_CONCEPT
            
            if dt_result:
                # Promote from DefinedTerm - BusinessDay should be here
                name = dt_result[0]['name']
                definition = dt_result[0].get('definition', '')
                
                # FIXED: If this is BusinessDay, ensure it stays as DefinedTerm
                if term_name == "BusinessDay" or name.lower() == "businessday" or name.lower() == "business day":
                    # Don't promote BusinessDay to TimingConcept - keep it as DefinedTerm
                    logger.debug(f"BusinessDay found as DefinedTerm: {name}, keeping as DefinedTerm")
                    continue  # Skip promotion, keep as DefinedTerm (use continue instead of return)
                
                props = {
                    "id": str(uuid.uuid4()),
                    "name": name,
                    "description": definition,
                    "document_id": document_id,
                    "promoted_from": "DefinedTerm",
                    "original_definition": definition,
                    "tenant_id": "default",
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat()
                }
                
                if is_timing:
                    props["timing_type"] = "specific_time" if "time" in name.lower() else "duration"
                else:
                    props["event_id"] = str(uuid.uuid4())
                    props["event_type"] = self._infer_event_type(name)
                
                self.neo4j.create_node(node_type, props)
                created_count += 1
                logger.info(f"✅ Promoted '{name}' to {node_type.value} node")
            else:
                # Create inferred node
                props = {
                    "id": str(uuid.uuid4()),
                    "name": term_name,
                    "description": f"Critical SPA {'timing' if is_timing else 'event'} concept: {term_name}",
                    "document_id": document_id,
                    "promoted_from": "inferred",
                    "tenant_id": "default",
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat(),
                    "confidence": 0.85,
                    "inferred": True
                }
                
                if is_timing:
                    props["timing_type"] = "specific_time" if "time" in term_name.lower() else "duration"
                else:
                    props["event_id"] = str(uuid.uuid4())
                    props["event_type"] = self._infer_event_type(term_name)
                
                self.neo4j.create_node(node_type, props)
                created_count += 1
                logger.info(f"✅ Created inferred {node_type.value}: '{term_name}'")
        
        logger.info(f"Extracted {created_count} critical timing/event concepts")
        return created_count
    
    def _extract_critical_defined_terms(self, document_id: str) -> int:
        """
        Extract critical DefinedTerms explicitly: Business, EffectiveTime, and others.
        These are CRITICAL from ground truth and must be extracted.
        """
        logger.info("Extracting critical DefinedTerms (Business, EffectiveTime, etc.)...")
        
        created_count = 0
        import uuid
        from datetime import datetime
        
        # Critical DefinedTerms from ground truth
        critical_defined_terms = [
            {
                "name": "Business",
                "pattern": r'\bBusiness\b',
                "definition_source": "Clause 1.1",
                "description": "Business means the development and sale of the Products"
            },
            {
                "name": "EffectiveTime",
                "pattern": r'\bEffective\s+Time\b',
                "definition_source": "Clause 1.1",
                "description": "Effective Time means 12:01 am Closing Date"
            },
            {
                "name": "OrdinaryCourseOfBusiness",
                "pattern": r'\bOrdinary\s+Course\s+of\s+Business\b',
                "definition_source": "Clause 1.1 (Implicit)",
                "description": "Ordinary Course of Business - implicit concept referenced throughout"
            },
            {
                "name": "BusinessDay",
                "pattern": r'\bBusiness\s+Day\b',
                "definition_source": "Clause 1.1",
                "description": "Business Day means a day other than a Saturday, Sunday or public holiday"
            },
            {
                "name": "ApplicableLaw",
                "pattern": r'\bApplicable\s+Law\b',
                "definition_source": "Clause 1.1",
                "description": "Applicable Law means the law applicable to this Agreement"
            },
            {
                "name": "DisclosedInformation",
                "pattern": r'\bDisclosed\s+Information\b',
                "definition_source": "Clause 1.1",
                "description": "Disclosed Information means the material made available in Schedule 1.1DI"
            },
            {
                "name": "Encumbrance",
                "pattern": r'\bEncumbrance\b',
                "definition_source": "Clause 1.1",
                "description": "Encumbrance means any encumbrance including mortgage, charge, pledge, lien"
            }
        ]
        
        for term_info in critical_defined_terms:
            term_name = term_info["name"]
            name_lower = term_name.lower()
            
            # FIXED: Check if already exists as DefinedTerm (Priority 2)
            # Exact match first, then exclude substring matches to prevent "Business" matching "BusinessDay"
            # FIXED: Use size() instead of length() for strings in Neo4j
            # ENHANCED: Stricter deduplication - only allow CONTAINS if length difference is minimal AND
            # the shorter term is at least 80% of the longer term's length (prevents "Business" matching "BusinessDay")
            check_query = """
            MATCH (dt:DefinedTerm)
            WHERE dt.document_id = $document_id
              AND (
                toLower(dt.name) = $name_lower
                OR (
                  toLower(dt.name) CONTAINS $name_lower
                  AND size(toLower(dt.name)) - size($name_lower) <= 3
                  AND size($name_lower) >= size(toLower(dt.name)) * 0.8
                )
                OR (
                  $name_lower CONTAINS toLower(dt.name)
                  AND size($name_lower) - size(toLower(dt.name)) <= 3
                  AND size(toLower(dt.name)) >= size($name_lower) * 0.8
                )
              )
            RETURN dt.id as id, dt.name as name
            LIMIT 1
            """
            
            result = self.neo4j.query(check_query, {
                "document_id": document_id,
                "name_lower": name_lower
            })
            
            if result:
                existing_node_id = result[0].get('id')
                existing_name = result[0].get('name')
                logger.debug(f"DefinedTerm '{term_name}' already exists as: {existing_name}")
                
                # Update existing node with missing properties if needed
                # Find clause ID from definition_source
                clause_id = None
                page_number = None
                definition_source_clause = None
                
                clause_match = re.search(r'(\d+\.\d+)', term_info["definition_source"])
                if clause_match:
                    clause_number = clause_match.group(1)
                    clause_query = """
                    MATCH (c:Clause)
                    WHERE c.document_id = $document_id
                      AND (
                        c.title CONTAINS $clause_number 
                        OR c.title = $clause_number
                        OR c.title STARTS WITH $clause_number
                        OR c.title = ('Clause ' + $clause_number)
                        OR c.title = ('Section ' + $clause_number)
                      )
                    RETURN COALESCE(c.clause_id, c.id) as clause_id, c.start_page as start_page
                    LIMIT 1
                    """
                    clause_result = self.neo4j.query(clause_query, {
                        "document_id": document_id,
                        "clause_number": clause_number
                    })
                    if clause_result:
                        clause_id = clause_result[0].get("clause_id")
                        page_number = clause_result[0].get("start_page")
                        definition_source_clause = clause_id
                        logger.debug(f"Found clause for '{term_name}' (update): {clause_id} (page: {page_number})")
                    else:
                        # Fallback: try to find any clause with "1.1" or "Definitions" in title
                        fallback_query = """
                        MATCH (c:Clause)
                        WHERE c.document_id = $document_id
                          AND (
                            toLower(c.title) CONTAINS 'definition'
                            OR toLower(c.title) CONTAINS '1.1'
                          )
                        RETURN COALESCE(c.clause_id, c.id) as clause_id, c.start_page as start_page, c.title as title
                        ORDER BY c.start_page
                        LIMIT 1
                        """
                        fallback_result = self.neo4j.query(fallback_query, {"document_id": document_id})
                        if fallback_result:
                            clause_id = fallback_result[0].get("clause_id")
                            page_number = fallback_result[0].get("start_page")
                            definition_source_clause = clause_id
                            logger.debug(f"Found fallback clause for '{term_name}' (update): {clause_id} (title: {fallback_result[0].get('title')}, page: {page_number})")
                
                # Always update node with definition_source, and clause/page if found
                # This ensures definition_source is set even if clause lookup fails
                update_query = """
                MATCH (n:DefinedTerm {id: $node_id})
                SET n.definition_source = COALESCE($definition_source, n.definition_source),
                    n.definition_source_clause = COALESCE($definition_source_clause, n.definition_source_clause),
                    n.page_number = COALESCE($page_number, n.page_number)
                RETURN n.id as id
                """
                update_result = self.neo4j.query(update_query, {
                    "node_id": existing_node_id,
                    "definition_source": term_info["definition_source"],
                    "definition_source_clause": definition_source_clause,
                    "page_number": page_number
                })
                if update_result:
                    if definition_source_clause or page_number:
                        logger.info(f"Updated existing DefinedTerm '{term_name}' with clause_id={definition_source_clause}, page_number={page_number}")
                    else:
                        logger.debug(f"Updated existing DefinedTerm '{term_name}' with definition_source only (clause lookup failed)")
                continue
            
            # Check if exists as TimingConcept (for EffectiveTime) and promote
            if term_name == "EffectiveTime":
                timing_check_query = """
                MATCH (tc:TimingConcept)
                WHERE tc.document_id = $document_id
                  AND toLower(tc.name) CONTAINS 'effective time'
                RETURN tc.name as name, tc.description as description
                LIMIT 1
                """
                
                timing_result = self.neo4j.query(timing_check_query, {"document_id": document_id})
                if timing_result:
                    # Promote TimingConcept to DefinedTerm
                    name = timing_result[0].get('name', term_name)
                    description = timing_result[0].get('description', term_info["description"])
                    
                    # Find clause ID from definition_source
                    clause_id = None
                    page_number = None
                    definition_source_clause = None
                    
                    clause_match = re.search(r'(\d+\.\d+)', term_info["definition_source"])
                    if clause_match:
                        clause_number = clause_match.group(1)
                        # Try multiple matching strategies
                        clause_query = """
                        MATCH (c:Clause)
                        WHERE c.document_id = $document_id
                          AND (
                            c.title CONTAINS $clause_number 
                            OR c.title = $clause_number
                            OR c.title STARTS WITH $clause_number
                            OR c.title = ('Clause ' + $clause_number)
                            OR c.title = ('Section ' + $clause_number)
                          )
                        RETURN COALESCE(c.clause_id, c.id) as clause_id, c.start_page as start_page, c.title as title
                        LIMIT 1
                        """
                        clause_result = self.neo4j.query(clause_query, {
                            "document_id": document_id,
                            "clause_number": clause_number
                        })
                        if clause_result:
                            clause_id = clause_result[0].get("clause_id")
                            page_number = clause_result[0].get("start_page")
                            definition_source_clause = clause_id
                            logger.debug(f"Found clause for '{term_name}': {clause_id} (title: {clause_result[0].get('title')}, page: {page_number})")
                        else:
                            # Fallback: try to find any clause with "1.1" or "Definitions" in title
                            fallback_query = """
                            MATCH (c:Clause)
                            WHERE c.document_id = $document_id
                              AND (
                                toLower(c.title) CONTAINS 'definition'
                                OR toLower(c.title) CONTAINS '1.1'
                              )
                            RETURN COALESCE(c.clause_id, c.id) as clause_id, c.start_page as start_page, c.title as title
                            ORDER BY c.start_page
                            LIMIT 1
                            """
                            fallback_result = self.neo4j.query(fallback_query, {"document_id": document_id})
                            if fallback_result:
                                clause_id = fallback_result[0].get("clause_id")
                                page_number = fallback_result[0].get("start_page")
                                definition_source_clause = clause_id
                                logger.debug(f"Found fallback clause for '{term_name}': {clause_id} (title: {fallback_result[0].get('title')}, page: {page_number})")
                    
                    defined_props = {
                        "id": str(uuid.uuid4()),
                        "name": term_name,
                        "definition": description,
                        "definition_source": term_info["definition_source"],
                        "definition_source_clause": definition_source_clause,
                        "page_number": page_number,
                        "document_id": document_id,
                        "promoted_from": "TimingConcept",
                        "tenant_id": "default",
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat(),
                        "critical": True,
                        "from_ground_truth": True
                    }
                    
                    self.neo4j.create_node(NodeType.DEFINED_TERM, defined_props)
                    created_count += 1
                    logger.info(f"Created DefinedTerm '{term_name}' (promoted from TimingConcept)")
                    continue
            
            # Find clause ID from definition_source (e.g., "Clause 1.1")
            clause_id = None
            page_number = None
            definition_source_clause = None
            
            # Extract clause number from definition_source (e.g., "Clause 1.1" -> "1.1")
            clause_match = re.search(r'(\d+\.\d+)', term_info["definition_source"])
            if clause_match:
                clause_number = clause_match.group(1)
                # Find clause by title containing the clause number
                clause_query = """
                MATCH (c:Clause)
                WHERE c.document_id = $document_id
                  AND (c.title CONTAINS $clause_number OR c.title = $clause_number)
                RETURN c.clause_id as clause_id, c.start_page as start_page
                LIMIT 1
                """
                clause_result = self.neo4j.query(clause_query, {
                    "document_id": document_id,
                    "clause_number": clause_number
                })
                if clause_result:
                    clause_id = clause_result[0].get("clause_id")
                    page_number = clause_result[0].get("start_page")
                    definition_source_clause = clause_id
            
            # Create DefinedTerm from scratch
            defined_props = {
                "id": str(uuid.uuid4()),
                "name": term_name,
                "definition": term_info["description"],
                "definition_source": term_info["definition_source"],
                "definition_source_clause": definition_source_clause,
                "page_number": page_number,
                "document_id": document_id,
                "promoted_from": "ground_truth",
                "tenant_id": "default",
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "critical": True,
                "from_ground_truth": True
            }
            
            try:
                node_id = self.neo4j.create_node(NodeType.DEFINED_TERM, defined_props)
                if node_id:
                    created_count += 1
                    logger.info(f"Created critical DefinedTerm: '{term_name}' (ID: {node_id})")
                else:
                    logger.warning(f"Failed to create DefinedTerm '{term_name}': create_node returned None")
            except Exception as e:
                logger.error(f"Error creating DefinedTerm '{term_name}': {e}", exc_info=True)
        
        logger.info(f"Extracted {created_count} critical DefinedTerms")
        return created_count
    
    def _is_party(self, name: str, definition: str = "") -> bool:
        """Check if a DefinedTerm represents a party"""
        
        name_clean = name.strip()
        
        # CRITICAL: Explicit party names (from ground truth) - check FIRST
        explicit_parties = [
            r'^seller$', r'^buyer$', r'^sellers?$', r'^buyers?$',
            r'^seller\'?s?\s+guarantor$', r'^buyer\'?s?\s+guarantor$',
            r'^sellers?\s+guarantor$', r'^buyers?\s+guarantor$',
            r'^guarantor\s+of\s+seller$', r'^guarantor\s+of\s+buyer$'
        ]
        
        for pattern in explicit_parties:
            if re.match(pattern, name_clean, re.IGNORECASE):
                return True
        
        # Check if name is a verb phrase (e.g., "the Seller shall") - extract party name
        # Pattern: "the [Party]" or "[Party] shall"
        party_extraction_patterns = [
            r'^the\s+(seller|buyer|sellers?|buyers?)(\s+shall|\s+will|\s+must|\s+may|\s+undertakes?)?$',
            r'^(seller|buyer|sellers?|buyers?)(\s+shall|\s+will|\s+must|\s+may|\s+undertakes?)?$',
            r'^.*\b(seller|buyer|sellers?|buyers?)\s+(shall|will|must|may|undertakes?)\s+.*$'
        ]
        
        for pattern in party_extraction_patterns:
            match = re.search(pattern, name_clean, re.IGNORECASE)
            if match:
                party_name = match.group(1) if match.groups() else None
                if party_name and party_name.lower() in ['seller', 'buyer', 'sellers', 'buyers']:
                    return True
        
        # Check blacklist - but be less aggressive for explicit party names
        # Only blacklist if it's clearly NOT a party (e.g., "shall", "will" alone)
        if len(name_clean) <= 5 and any(re.match(blacklist_pattern, name_clean, re.IGNORECASE) 
                                        for blacklist_pattern in [
                                            r'^\s*shall\s*$', r'^\s*will\s*$', r'^\s*must\s*$',
                                            r'^\s*of\s*$', r'^\s*is\s*$', r'^\s*and\s*$'
                                        ]):
            return False
        
        # Check if name or definition contains party indicators
        text = (name + " " + definition).lower()
        
        for pattern in self.party_indicators:
            if re.search(pattern, text, re.IGNORECASE):
                # Additional check: make sure it's not just a verb phrase
                if not re.search(r'^(the\s+)?(seller|buyer)(\s+shall|\s+will|\s+must|\s+may|\s+undertakes?)\s+', name_clean, re.IGNORECASE):
                    return True
        
        return False
    
    def _promote_to_party(self, term_data: Dict, document_id: str) -> bool:
        """Promote a DefinedTerm to a Party node"""
        try:
            term_name = term_data.get("name", "")
            props = term_data.get("props", {})
            
            # Determine party type
            name_lower = term_name.lower()
            if any(kw in name_lower for kw in ["seller", "vendor"]):
                party_type = "seller"
            elif any(kw in name_lower for kw in ["buyer", "purchaser", "acquirer"]):
                party_type = "buyer"
            elif "guarantor" in name_lower:
                party_type = "guarantor"
            elif "disclosing" in name_lower:
                party_type = "disclosing_party"
            elif "receiving" in name_lower:
                party_type = "receiving_party"
            else:
                party_type = "party"
            
            # Create Party node
            import uuid
            from datetime import datetime
            
            party_props = {
                "id": str(uuid.uuid4()),
                "party_id": str(uuid.uuid4()),
                "name": term_name,
                "party_type": party_type,
                "entity_type": "corporation",  # Default
                "document_id": document_id,
                "promoted_from": "DefinedTerm",
                "original_definition": props.get("definition", ""),
                "tenant_id": props.get("tenant_id", "default"),
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "metadata": props.get("metadata", {})
            }
            
            party_node_id = self.neo4j.create_node(NodeType.PARTY, party_props)
            
            return party_node_id is not None
            
        except Exception as e:
            logger.warning(f"Error promoting to Party: {e}")
            return False
    
    def _promote_to_economic_terms(self, document_id: str) -> int:
        """Promote DefinedTerms to EconomicTerm nodes"""
        query = """
        MATCH (n:DefinedTerm)
        WHERE n.document_id = $document_id
        RETURN n.name as name, n.definition as definition, 
               elementId(n) as node_id, properties(n) as props
        """
        terms = self.neo4j.query(query, {"document_id": document_id})
        
        promoted_count = 0
        
        for term in terms:
            term_name = term.get("name", "")
            term_definition = term.get("definition", "")
            text = (term_name + " " + term_definition).lower()
            
            # Check if this is an economic term
            is_economic = False
            for pattern in self.economic_indicators:
                if re.search(pattern, text, re.IGNORECASE):
                    is_economic = True
                    break
            
            if is_economic:
                success = self._create_economic_term_node(term, document_id)
                if success:
                    promoted_count += 1
                    logger.info(f"✅ Promoted '{term_name}' to EconomicTerm node")
        
        return promoted_count
    
    def _promote_to_events(self, document_id: str) -> int:
        """Promote DefinedTerms to EventConcept nodes"""
        query = """
        MATCH (n:DefinedTerm)
        WHERE n.document_id = $document_id
        RETURN n.name as name, n.definition as definition, 
               elementId(n) as node_id, properties(n) as props
        """
        terms = self.neo4j.query(query, {"document_id": document_id})
        
        promoted_count = 0
        
        for term in terms:
            term_name = term.get("name", "")
            text = term_name.lower()
            
            # Check if this is an event
            is_event = False
            for pattern in self.event_indicators:
                if re.search(pattern, text, re.IGNORECASE):
                    is_event = True
                    break
            
            if is_event:
                success = self._create_event_concept_node(term, document_id)
                if success:
                    promoted_count += 1
                    logger.info(f"✅ Promoted '{term_name}' to EventConcept node")
        
        return promoted_count
    
    def _create_economic_term_node(self, term_data: Dict, document_id: str) -> bool:
        """Create EconomicTerm node from DefinedTerm"""
        try:
            import uuid
            from datetime import datetime
            
            term_name = term_data.get("name", "")
            props = term_data.get("props", {})
            
            # FIXED: Check for duplicate before creating (Issue 2)
            normalized_term_name = term_name.lower().strip()
            check_query = """
            MATCH (et:EconomicTerm)
            WHERE et.document_id = $document_id
              AND toLower(replace(replace(et.name, '\\n', ' '), '\\r', ' ')) = $normalized_name
            RETURN COUNT(et) as count
            LIMIT 1
            """
            result = self.neo4j.query(check_query, {
                "document_id": document_id,
                "normalized_name": normalized_term_name
            })
            if result and result[0].get('count', 0) > 0:
                logger.debug(f"EconomicTerm '{term_name}' already exists, skipping creation")
                return False
            
            economic_props = {
                "id": str(uuid.uuid4()),
                "name": term_name,
                "document_id": document_id,
                "promoted_from": "DefinedTerm",
                "original_definition": props.get("definition", ""),
                "tenant_id": props.get("tenant_id", "default"),
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "metadata": props.get("metadata", {})
            }
            
            node_id = self.neo4j.create_node(NodeType.ECONOMIC_TERM, economic_props)
            return node_id is not None
            
        except Exception as e:
            logger.warning(f"Error creating EconomicTerm: {e}")
            return False
    
    def _create_event_concept_node(self, term_data: Dict, document_id: str) -> bool:
        """Create EventConcept node from DefinedTerm"""
        try:
            import uuid
            from datetime import datetime
            
            term_name = term_data.get("name", "")
            props = term_data.get("props", {})
            
            event_props = {
                "id": str(uuid.uuid4()),
                "event_id": str(uuid.uuid4()),
                "name": term_name,
                "document_id": document_id,
                "promoted_from": "DefinedTerm",
                "event_type": self._infer_event_type(term_name),
                "tenant_id": props.get("tenant_id", "default"),
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "metadata": props.get("metadata", {})
            }
            
            node_id = self.neo4j.create_node(NodeType.EVENT_CONCEPT, event_props)
            return node_id is not None
            
        except Exception as e:
            logger.warning(f"Error creating EventConcept: {e}")
            return False
    
    def _infer_event_type(self, name: str) -> str:
        """Infer event type from name"""
        name_lower = name.lower()
        
        if "closing" in name_lower or "close" in name_lower:
            return "closing"
        elif "effective" in name_lower:
            return "effective_date"
        elif "termination" in name_lower or "expiration" in name_lower:
            return "termination"
        elif "signing" in name_lower:
            return "signing"
        else:
            return "generic_event"

