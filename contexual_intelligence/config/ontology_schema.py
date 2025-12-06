"""
Ontology Schema Definition for Legal Knowledge Graph (Matter Graph)

Defines the universal node types, edge types, and Decision Atom types
that form the foundation of the legal knowledge graph.

This schema is specifically designed for the LOI → SPA Indemnity workflow.
"""

from enum import Enum
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
import uuid


# ============================================================================
# Node Type Definitions
# ============================================================================

class NodeType(str, Enum):
    """
    Universal node types in the legal knowledge graph (Matter Graph).
    
    Designed to be exhaustive and handle multiple document types dynamically.
    Based on Zephyr Ontology patterns but generalized for all legal documents.
    """
    # Core structural nodes
    MATTER = "Matter"
    DOCUMENT = "Document"
    CLAUSE = "Clause"
    SCHEDULE = "Schedule"  # Document schedules/appendices
    
    # Term and concept nodes
    TERM = "Term"  # Legal terms/definitions (from qlaws-graph integration)
    DEFINED_TERM = "DefinedTerm"  # Explicitly defined terms with definitions
    LEGAL_CONCEPT = "LegalConcept"  # Legal concepts (implicit or explicit)
    CONTEXTUAL_CONCEPT = "ContextualConcept"  # Contextual concepts (jurisdiction, scope, etc.)
    META_CONCEPT = "MetaConcept"  # Meta-level concepts (structural concepts like "DefinedTerm", "Clause")
    
    # Economic and financial nodes
    ECONOMIC_TERM = "EconomicTerm"  # Economic terms (purchase price, adjustments, etc.)
    FINANCIAL_TERM = "FinancialTerm"  # Financial calculations and terms
    
    # Obligation and performance nodes
    OBLIGATION = "Obligation"  # Legal obligations (who must do what)
    OBLIGATION_SET = "ObligationSet"  # Grouped obligations
    COVENANT = "Covenant"  # Covenants and undertakings
    
    # Party and entity nodes
    PARTY = "Party"
    PERSON = "Person"
    ORGANIZATION = "Organization"
    LEGAL_ENTITY = "LegalEntity"  # Legal entities with ownership structure
    
    # Qualifier and limitation nodes
    QUALIFIER = "Qualifier"  # Qualifiers that limit scope (knowledge, disclosed info, etc.)
    LIMITATION = "Limitation"  # Limitations on obligations/liabilities
    
    # Temporal nodes
    TIMING_CONCEPT = "TimingConcept"  # Time-related concepts (dates, periods, survival)
    EVENT_CONCEPT = "EventConcept"  # Events (closing, conditions precedent, etc.)
    
    # Contractual object nodes
    CONTRACTUAL_OBJECT = "ContractualObject"  # Contracts, assets, shares, deliverables
    DELIVERABLE_OBJECT = "DeliverableObject"  # Deliverables and closing items
    ASSET = "Asset"  # Assets being transferred
    SHARE = "Share"  # Shares/securities
    
    # Decision and policy nodes
    DECISION_ATOM = "DecisionAtom"  # Decision Atom - typed unit of legal meaning
    POLICY = "Policy"
    CONDITION = "Condition"  # Conditions precedent/subsequent
    CONDITION_PRECEDENT = "ConditionPrecedent"  # Conditions that must be satisfied
    
    # Risk and liability nodes
    INDEMNITY = "Indemnity"  # Indemnification provisions
    WARRANTY = "Warranty"  # Warranties and representations
    RISK_ALLOCATION = "RiskAllocation"  # Risk allocation mechanisms
    
    # Outcome and venue nodes
    OUTCOME = "Outcome"
    VENUE = "Venue"
    JURISDICTION = "Jurisdiction"
    INDUSTRY = "Industry"
    
    # Generic concept node (fallback)
    CONCEPT = "Concept"  # Generic legal concepts, terms, definitions


# ============================================================================
# Edge Type Definitions
# ============================================================================

class EdgeType(str, Enum):
    """
    Universal edge types defining relationships in the Matter Graph.
    
    Designed to be exhaustive and handle multiple document types dynamically.
    Based on Zephyr Ontology patterns but generalized for all legal documents.
    """
    # Structural relationships
    MATTER_HAS_DOCUMENT = "MATTER_HAS_DOCUMENT"  # Matter → Document
    DOCUMENT_HAS_CLAUSE = "DOCUMENT_HAS_CLAUSE"  # Document → Clause
    DOCUMENT_HAS_SCHEDULE = "DOCUMENT_HAS_SCHEDULE"  # Document → Schedule
    CLAUSE_HAS_DECISION_ATOM = "CLAUSE_HAS_DECISION_ATOM"  # Clause → DecisionAtom
    MATTER_HAS_DECISION_ATOM = "MATTER_HAS_DECISION_ATOM"  # Matter → DecisionAtom
    DOCUMENT_HAS_DECISION_ATOM = "DOCUMENT_HAS_DECISION_ATOM"  # Document → DecisionAtom
    HAS_TERM = "HAS_TERM"  # Clause → Term (from qlaws-graph integration)
    CONTAINS = "CONTAINS"  # Generic containment (Document → Clause, Matter → Document)
    PART_OF = "PART_OF"  # Inverse of CONTAINS
    
    # Term and definition relationships
    DEFINED_IN = "DEFINED_IN"  # DefinedTerm → Clause (where term is defined)
    REFERENCED_IN = "REFERENCED_IN"  # Term/Concept → Clause (where referenced)
    HAS_SYNONYM = "HAS_SYNONYM"  # DefinedTerm → DefinedTerm (synonym relationship)
    BELONGS_TO_DOMAIN = "BELONGS_TO_DOMAIN"  # Term → Domain (domain classification)
    ANCHORS = "ANCHORS"  # DefinedTerm → Node (foundational anchor)
    TRIGGERS = "TRIGGERS"  # DefinedTerm/Concept → Condition/Event
    
    # Decision Atom relationships
    DECISION_ATOM_DERIVED_FROM = "DECISION_ATOM_DERIVED_FROM"  # DecisionAtom → Source
    DECISION_ATOM_AFFECTS_CLAUSE = "DECISION_ATOM_AFFECTS_CLAUSE"  # DecisionAtom → Clause
    DECISION_ATOM_VIOLATES_POLICY = "DECISION_ATOM_VIOLATES_POLICY"  # DecisionAtom → Policy
    
    # Policy relationships
    ALIGNS_WITH = "ALIGNS_WITH"  # Clause/DecisionAtom → Policy
    VIOLATES = "VIOLATES"  # Clause/DecisionAtom → Policy
    GOVERNED_BY = "GOVERNED_BY"  # Matter/Clause → Policy
    
    # Economic and financial relationships
    INCLUDED_IN = "INCLUDED_IN"  # EconomicTerm → EconomicTerm (e.g., WorkingCapital → PurchasePrice)
    CALCULATED_FROM = "CALCULATED_FROM"  # EconomicTerm → EconomicTerm (calculation dependency)
    ADJUSTED_BY = "ADJUSTED_BY"  # EconomicTerm → EconomicTerm (adjustment relationship)
    REFERENCED_IN_SCHEDULE = "REFERENCED_IN_SCHEDULE"  # EconomicTerm → Schedule
    
    # Obligation relationships
    OBLIGATED_TO = "OBLIGATED_TO"  # Party → Obligation (party is obligated)
    OBLIGATES = "OBLIGATES"  # Covenant/Clause → Party (creates obligation for party)
    PERFORMED_BY = "PERFORMED_BY"  # Obligation → Party (who performs the obligation)
    BACKED_BY = "BACKED_BY"  # Obligation/ObligationSet → Party (guarantor backing)
    GUARANTEES = "GUARANTEES"  # Party → ObligationSet (party guarantees obligations)
    SURVIVES_UNTIL = "SURVIVES_UNTIL"  # Obligation/Warranty → TimingConcept (survival period)
    DUE_AT = "DUE_AT"  # Obligation → TimingConcept (when obligation is due)
    
    # Qualifier and limitation relationships
    QUALIFIES = "QUALIFIES"  # Qualifier → Warranty/Clause (qualifies scope)
    QUALIFIED_BY = "QUALIFIED_BY"  # Warranty/Clause → Qualifier (is qualified by)
    LIMITS = "LIMITS"  # Qualifier/Limitation → Warranty/Clause (limits scope)
    LIMITED_BY = "LIMITED_BY"  # Warranty/Clause → Qualifier/Limitation (is limited by)
    RESTRICTED_BY = "RESTRICTED_BY"  # Concept → ContextualConcept (restriction)
    
    # Temporal relationships
    TRIGGERED_BY = "TRIGGERED_BY"  # EventConcept → Condition/Event (what triggers it)
    SET_BY = "SET_BY"  # TimingConcept → Clause (where timing is set)
    TERMINATES_UPON = "TERMINATES_UPON"  # Covenant/Obligation → EventConcept (when it ends)
    PRECEDES = "PRECEDES"  # Document → Document (versioning)
    SUPERSEDES = "SUPERSEDES"  # Document → Document
    
    # Event and condition relationships
    REQUIRED_FOR = "REQUIRED_FOR"  # ConditionPrecedent → EventConcept (required for event)
    DEPENDS_ON = "DEPENDS_ON"  # ConditionPrecedent → ThirdPartyConsent/Entity (dependency)
    WAIVED_BY = "WAIVED_BY"  # ConditionPrecedent → Party (who can waive)
    
    # Contractual object relationships
    REQUIRES_CONSENT = "REQUIRES_CONSENT"  # ContractualObject → ThirdPartyConsent (consent needed)
    SUPPLEMENTS = "SUPPLEMENTS"  # Schedule → Clause (schedule supplements clause)
    INCORPORATES = "INCORPORATES"  # ContractualObject → ContractualObject (incorporation)
    PRODUCED_IN = "PRODUCED_IN"  # DeliverableObject → EventConcept (produced at event)
    APPLIES_TO = "APPLIES_TO"  # Concept → ContractualObject (concept applies to object)
    
    # Risk and liability relationships
    CAPPED_BY = "CAPPED_BY"  # Indemnity → Cap (liability cap)
    SUBJECT_TO = "SUBJECT_TO"  # Indemnity → Basket (subject to basket)
    
    # Participation relationships
    PARTY_TO = "PARTY_TO"  # Party/Person → Matter/Document
    WORKED_ON = "WORKED_ON"  # Person → Matter/Document
    AUTHORED = "AUTHORED"  # Person → Document
    CLAUSE_APPROVED_BY = "CLAUSE_APPROVED_BY"  # Clause → Person
    REPRESENTED_BY = "REPRESENTED_BY"  # Party → Person (legal representation)
    
    # Ownership and entity relationships
    OWNED_BY = "OWNED_BY"  # LegalEntity → Party (ownership)
    OPERATES = "OPERATES"  # LegalEntity → Jurisdiction (where it operates)
    
    # Legal relationships
    FILED_IN = "FILED_IN"  # Matter → Venue
    GOVERNING_LAW = "GOVERNING_LAW"  # Clause/Document → Jurisdiction
    RESULTED_IN = "RESULTED_IN"  # Matter → Outcome
    GOVERNS = "GOVERNS"  # ContextualConcept → Document/Clause (governing concept)
    
    # Semantic relationships
    REFERENCES = "REFERENCES"  # Document → Document, Clause → Clause
    SIMILAR_TO = "SIMILAR_TO"  # Clause → Clause, DecisionAtom → DecisionAtom
    AFFECTS = "AFFECTS"  # DecisionAtom → Clause (ripple effect)
    RELATES_TO = "RELATES_TO"  # Entity → Entity (generic fallback)


# ============================================================================
# Decision Atom (Term) Type Definitions
# ============================================================================

class TermType(str, Enum):
    """
    Decision Atoms - Typed units of legal meaning extracted from documents.
    These are the most valuable data points for contextual intelligence.
    
    Focused on LOI → SPA Indemnity workflow.
    """
    # Core Indemnity Terms
    CAP_PERCENT = "cap_percent"  # Indemnification cap percentage (e.g., 10, 15)
    CAP_BASIS = "cap_basis"  # Cap basis (e.g., "purchase_price", "deal_value")
    BASKET_TYPE = "basket_type"  # Basket type: "first_dollar", "deductible", "tipping"
    BASKET_AMOUNT = "basket_amount"  # Basket threshold amount
    DE_MINIMIS = "de_minimis"  # De minimis threshold
    
    # Survival Terms
    SURVIVAL_GENERAL_MONTHS = "survival_general_months"  # General reps survival period (e.g., 24)
    SURVIVAL_FUNDAMENTAL_MONTHS = "survival_fundamental_months"  # Fundamental reps survival (e.g., indefinite = -1)
    
    # Escrow Terms
    ESCROW_PERCENT = "escrow_percent"  # Escrow holdback percentage (e.g., 8)
    ESCROW_DURATION = "escrow_duration"  # Escrow duration in months
    
    # Legal Terms
    GOVERNING_LAW = "governing_law"  # Governing law jurisdiction (e.g., "Delaware")
    DISPUTE_RESOLUTION = "dispute_resolution"  # Dispute resolution method
    
    # Deal Context
    INDUSTRY = "industry"  # Industry (e.g., "Healthcare", "SaaS")
    CLIENT_ID = "client_id"  # Client identifier
    COUNTERPARTY_PROFILE = "counterparty_profile"  # Counterparty profile/type
    
    # Additional Terms
    NOTICE_PERIOD = "notice_period"  # Notice period for claims
    KNOWLEDGE_QUALIFIER = "knowledge_qualifier"  # Knowledge qualifier type
    IP_GAP_FLAG = "ip_gap_flag"  # IP gap flag (boolean)
    
    # Financial Terms
    PURCHASE_PRICE = "purchase_price"  # Purchase price amount
    DEAL_SIZE = "deal_size"  # Deal size category
    
    # Specific Indemnities
    SPECIFIC_INDEMNITIES = "specific_indemnities"  # List of specific indemnities


# ============================================================================
# Node Property Schemas
# ============================================================================

@dataclass
class NodeProperties:
    """Base properties for all nodes"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MatterNode:
    """Matter node properties"""
    # Required fields first
    matter_id: str
    name: str
    # Optional fields
    client_id: Optional[str] = None
    status: str = "active"  # "active", "closed", "pending"
    description: Optional[str] = None
    created_by: Optional[str] = None  # Track creator
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DocumentNode:
    """Document node properties"""
    # Required fields first
    document_id: str
    title: str
    document_type: str  # "LOI", "SPA", "diligence_memo", "email", etc.
    source_type: str  # "pdf", "word", "email"
    # Optional fields
    version: Optional[str] = None
    file_path: Optional[str] = None
    matter_id: Optional[str] = None
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ClauseNode:
    """Clause node properties"""
    # Required fields first
    clause_id: str
    title: str
    clause_type: str  # "indemnification", "termination", "payment", etc.
    content: str
    document_id: str
    # Optional fields
    version_number: Optional[int] = None
    status: str = "draft"  # "draft", "approved", "final"
    start_page: Optional[int] = None
    end_page: Optional[int] = None
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DecisionAtomNode:
    """Decision Atom node properties"""
    # Required fields first
    atom_id: str
    name: str  # TermType enum value (e.g., "cap_percent")
    value: Any  # The actual value (could be str, int, float, bool, etc.)
    value_type: str  # "float", "int", "string", "boolean"
    source_type: str  # "LOI", "SPA", "User", "Playbook", "AI"
    # Optional fields
    source_ref: Optional[str] = None  # Reference to source document/clause
    confidence_score: float = 1.0  # 0.0-1.0
    matter_id: Optional[str] = None
    clause_id: Optional[str] = None  # If derived from a clause
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PolicyNode:
    """Policy node properties"""
    # Required fields first
    policy_id: str
    policy_name: str
    policy_type: str  # "firm_playbook", "client_preference", "regulatory"
    scope: str  # "All", "Healthcare", "SaaS", etc.
    condition_expression: str  # e.g., "cap_percent <= 15"
    # Optional fields
    action: str = "flag"  # "flag", "block", "warn"
    suggested_fix: Optional[str] = None
    severity: str = "warning"  # "error", "warning", "info"
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PartyNode:
    """Party node properties"""
    # Required fields first
    party_id: str
    name: str
    party_type: str  # "plaintiff", "defendant", "client", "counterparty"
    entity_type: str  # "individual", "corporation", "partnership", "llc"
    # Optional fields
    contact_info: Optional[Dict[str, str]] = None
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PersonNode:
    """Person node properties"""
    # Required fields first
    person_id: str
    name: str
    # Optional fields
    role: Optional[str] = None  # e.g., "Associate", "Partner"
    email: Optional[str] = None
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class OrganizationNode:
    """Organization node properties"""
    # Required fields first
    organization_id: str
    name: str
    # Optional fields
    industry: Optional[str] = None
    location: Optional[str] = None
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class OutcomeNode:
    """Outcome node properties"""
    # Required fields first
    outcome_id: str
    status: str  # e.g., "Closed Successfully", "Settled", "Dismissed"
    # Optional fields
    value: Optional[float] = None  # e.g., deal value, settlement amount
    currency: str = "USD"
    date: Optional[str] = None
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class VenueNode:
    """Venue node properties (e.g., court, arbitration forum)"""
    # Required fields first
    venue_id: str
    name: str
    venue_type: str  # "court", "arbitration", "mediation"
    # Optional fields
    jurisdiction: Optional[str] = None
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class JurisdictionNode:
    """Jurisdiction node properties"""
    # Required fields first
    jurisdiction_id: str
    name: str
    country: str
    # Optional fields
    state_province: Optional[str] = None
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class IndustryNode:
    """Industry node properties"""
    # Required fields first
    industry_id: str
    name: str
    # Optional fields
    category: Optional[str] = None
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConceptNode:
    """Legal concept node properties"""
    # Required fields first
    concept_id: str
    name: str
    # Optional fields
    definition: Optional[str] = None
    category: Optional[str] = None  # e.g., "contract_law", "corporate_law"
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TermNode:
    """Term node properties (from qlaws-graph integration)"""
    # Required fields first
    name: str
    # Optional fields
    definition: Optional[str] = None
    # Base properties (with defaults)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DefinedTermNode:
    """DefinedTerm node properties (enhanced term with metadata)"""
    # Required fields
    name: str
    # Optional fields
    definition: Optional[str] = None
    definition_source_clause: Optional[str] = None  # Clause where defined
    evidence_text: Optional[str] = None  # Evidence text from document
    page_number: Optional[int] = None  # Page where defined
    usage_count: Optional[int] = None  # How many times referenced
    synonyms: Optional[List[str]] = None  # Synonym terms
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LegalConceptNode:
    """LegalConcept node properties"""
    # Required fields
    name: str
    # Optional fields
    definition: Optional[str] = None
    definition_source: Optional[str] = None  # Where concept is defined/referenced
    triggers: Optional[List[str]] = None  # What this concept triggers
    qualifies: Optional[List[str]] = None  # What this concept qualifies
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EconomicTermNode:
    """EconomicTerm node properties"""
    # Required fields
    name: str
    value: Optional[Any] = None  # The economic value
    # Optional fields
    calculation_methodology: Optional[str] = None  # How it's calculated
    schedule_reference: Optional[str] = None  # Reference to schedule
    adjustment_basis: Optional[str] = None  # Basis for adjustment
    value_type: Optional[str] = None  # "float", "int", "string"
    currency: Optional[str] = None  # Currency if applicable
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ObligationNode:
    """Obligation node properties"""
    # Required fields
    obligation_id: str
    description: str  # What must be done
    # Optional fields
    party_obligor: Optional[str] = None  # Who is obligated
    party_obligee: Optional[str] = None  # Who benefits from obligation
    performance_deadline: Optional[str] = None  # When it must be performed
    performance_condition: Optional[str] = None  # Conditions for performance
    obligation_type: Optional[str] = None  # "payment", "transfer", "delivery", etc.
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ObligationSetNode:
    """ObligationSet node properties (grouped obligations)"""
    # Required fields
    obligation_set_id: str
    name: str  # e.g., "SellerObligations", "BuyerObligations"
    # Optional fields
    grouped_obligations: Optional[List[str]] = None  # List of obligation IDs
    guarantee_structure: Optional[str] = None  # How obligations are guaranteed
    party: Optional[str] = None  # Party whose obligations these are
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LegalEntityNode:
    """LegalEntity node properties"""
    # Required fields
    entity_id: str
    name: str
    # Optional fields
    ownership_structure: Optional[str] = None  # Ownership details
    share_class: Optional[str] = None  # Share class if applicable
    jurisdiction: Optional[str] = None  # Jurisdiction of incorporation
    entity_type: Optional[str] = None  # "corporation", "llc", "partnership", etc.
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class QualifierNode:
    """Qualifier node properties (limits scope of warranties/obligations)"""
    # Required fields
    qualifier_id: str
    name: str  # e.g., "KnowledgeQualifier", "DisclosedInformation"
    # Optional fields
    limits_scope: Optional[str] = None  # What scope is limited
    excludes_concepts: Optional[List[str]] = None  # Concepts excluded
    carve_outs: Optional[List[str]] = None  # Specific carve-outs
    qualifier_type: Optional[str] = None  # "knowledge", "disclosure", "materiality", etc.
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TimingConceptNode:
    """TimingConcept node properties"""
    # Required fields
    timing_id: str
    name: str  # e.g., "EffectiveTime", "BusinessDay", "TimePeriod"
    # Optional fields
    start_date: Optional[str] = None  # Start date/time
    end_date: Optional[str] = None  # End date/time
    duration: Optional[str] = None  # Duration description
    survival_period: Optional[int] = None  # Survival period in months/days
    timing_type: Optional[str] = None  # "date", "period", "survival", "deadline"
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EventConceptNode:
    """EventConcept node properties"""
    # Required fields
    event_id: str
    name: str  # e.g., "ClosingEvent", "ConditionPrecedent"
    # Optional fields
    event_trigger: Optional[str] = None  # What triggers the event
    event_type: Optional[str] = None  # "closing", "condition", "milestone", etc.
    event_date: Optional[str] = None  # When event occurs/occurred
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ContractualObjectNode:
    """ContractualObject node properties"""
    # Required fields
    object_id: str
    name: str  # e.g., "Contract", "Asset", "Share"
    # Optional fields
    terms_reference: Optional[str] = None  # Reference to terms
    parties_bound: Optional[List[str]] = None  # Parties bound by object
    obligations: Optional[List[str]] = None  # Related obligations
    object_type: Optional[str] = None  # "contract", "asset", "share", "deliverable"
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DeliverableObjectNode:
    """DeliverableObject node properties"""
    # Required fields
    deliverable_id: str
    name: str
    # Optional fields
    delivery_requirements: Optional[str] = None  # What must be delivered
    closing_conditions: Optional[List[str]] = None  # Conditions for delivery
    delivered_by: Optional[str] = None  # Who delivers
    delivered_to: Optional[str] = None  # Who receives
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ContextualConceptNode:
    """ContextualConcept node properties"""
    # Required fields
    concept_id: str
    name: str  # e.g., "Jurisdiction", "ApplicableLaw"
    # Optional fields
    spatial_scope: Optional[str] = None  # Geographic scope
    temporal_scope: Optional[str] = None  # Time scope
    regulatory_regime: Optional[str] = None  # Regulatory context
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MetaConceptNode:
    """MetaConcept node properties (meta-level structural concepts)"""
    # Required fields
    meta_concept_id: str
    name: str  # e.g., "DefinedTerm", "Clause", "Schedule"
    description: str  # Description of the meta-concept
    # Optional fields
    meta_type: Optional[str] = None  # "structural", "organizational", "procedural"
    anchors_domain: Optional[str] = None  # Domain this concept anchors
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ScheduleNode:
    """Schedule node properties (document schedules/appendices)"""
    # Required fields
    schedule_id: str
    name: str  # e.g., "Schedule 1.1AP"
    # Optional fields
    schedule_type: Optional[str] = None  # Type of schedule
    supplements_clause: Optional[str] = None  # Which clause it supplements
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConditionNode:
    """Condition node properties (conditions precedent/subsequent)"""
    # Required fields
    condition_id: str
    description: str
    # Optional fields
    condition_type: Optional[str] = None  # "precedent", "subsequent", "concurrent"
    required_for: Optional[str] = None  # What it's required for
    can_be_waived: Optional[bool] = None  # Whether condition can be waived
    waived_by: Optional[str] = None  # Who can waive
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CovenantNode:
    """Covenant node properties"""
    # Required fields
    covenant_id: str
    description: str
    # Optional fields
    covenant_type: Optional[str] = None  # "affirmative", "negative", "restrictive"
    party: Optional[str] = None  # Party bound by covenant
    survives_closing: Optional[bool] = None  # Whether covenant survives closing
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class WarrantyNode:
    """Warranty node properties"""
    # Required fields
    warranty_id: str
    description: str
    # Optional fields
    warranty_type: Optional[str] = None  # "representation", "warranty", "disclosure"
    party: Optional[str] = None  # Party making warranty
    survival_period: Optional[int] = None  # Survival period in months
    qualified_by: Optional[List[str]] = None  # Qualifiers that limit warranty
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class IndemnityNode:
    """Indemnity node properties"""
    # Required fields
    indemnity_id: str
    description: str
    # Optional fields
    indemnifying_party: Optional[str] = None  # Who provides indemnity
    indemnified_party: Optional[str] = None  # Who receives indemnity
    cap_amount: Optional[float] = None  # Cap on indemnity
    basket_amount: Optional[float] = None  # Basket threshold
    basket_type: Optional[str] = None  # "first_dollar", "deductible", "tipping"
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


# ============================================================================
# Edge Property Schemas
# ============================================================================

@dataclass
class EdgeProperties:
    """Base properties for all edges"""
    relationship_type: str  # EdgeType enum value
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ContainsEdge:
    """CONTAINS / MATTER_HAS_DOCUMENT / DOCUMENT_HAS_CLAUSE edge properties"""
    # Required fields first
    source_id: str
    target_id: str
    relationship_type: str  # EdgeType enum value
    # Optional fields
    position: Optional[int] = None  # Order/position in container
    # Base properties (with defaults)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class HasDecisionAtomEdge:
    """CLAUSE_HAS_DECISION_ATOM edge properties"""
    # Required fields first
    clause_id: str
    atom_id: str
    relationship_type: str  # EdgeType enum value
    # Optional fields
    extraction_confidence: float = 1.0
    # Base properties (with defaults)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AlignsWithEdge:
    """ALIGNS_WITH / VIOLATES edge properties"""
    # Required fields first
    policy_id: str
    alignment_status: str  # "aligned", "violated", "partial"
    relationship_type: str  # EdgeType enum value
    # Optional fields
    clause_id: Optional[str] = None
    atom_id: Optional[str] = None
    rationale: Optional[str] = None
    approved_by: Optional[str] = None  # Person who approved override
    # Base properties (with defaults)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ReferencesEdge:
    """REFERENCES edge properties"""
    # Required fields first
    source_id: str
    target_id: str
    relationship_type: str  # EdgeType enum value
    # Optional fields
    reference_type: Optional[str] = None  # e.g., "cites", "amends", "supersedes"
    # Base properties (with defaults)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RelatesToEdge:
    """RELATES_TO edge properties"""
    # Required fields first
    source_id: str
    target_id: str
    relationship_type: str  # EdgeType enum value
    # Optional fields
    relation_strength: float = 0.5
    # Base properties (with defaults)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DependsOnEdge:
    """DEPENDS_ON edge properties"""
    # Required fields first
    source_id: str
    target_id: str
    relationship_type: str  # EdgeType enum value
    # Optional fields
    dependency_type: Optional[str] = None  # e.g., "financial", "temporal", "definitional"
    rationale: Optional[str] = None
    # Base properties (with defaults)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AffectsEdge:
    """AFFECTS / DECISION_ATOM_AFFECTS_CLAUSE edge properties"""
    # Required fields first
    atom_id: str
    clause_id: str
    relationship_type: str  # EdgeType enum value
    # Optional fields
    impact_type: Optional[str] = None  # e.g., "requires_update", "inconsistent"
    rationale: Optional[str] = None
    # Base properties (with defaults)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


# ============================================================================
# Ontology Schema Registry
# ============================================================================

ONTOLOGY_SCHEMA = {
    "nodes": {
        # Core structural nodes
        NodeType.MATTER: MatterNode,
        NodeType.DOCUMENT: DocumentNode,
        NodeType.CLAUSE: ClauseNode,
        NodeType.SCHEDULE: ScheduleNode,
        
        # Term and concept nodes
        NodeType.TERM: TermNode,
        NodeType.DEFINED_TERM: DefinedTermNode,
        NodeType.LEGAL_CONCEPT: LegalConceptNode,
        NodeType.CONTEXTUAL_CONCEPT: ContextualConceptNode,
        NodeType.META_CONCEPT: MetaConceptNode,
        NodeType.CONCEPT: ConceptNode,  # Generic fallback
        
        # Economic and financial nodes
        NodeType.ECONOMIC_TERM: EconomicTermNode,
        NodeType.FINANCIAL_TERM: EconomicTermNode,  # Reuse EconomicTermNode structure
        
        # Obligation and performance nodes
        NodeType.OBLIGATION: ObligationNode,
        NodeType.OBLIGATION_SET: ObligationSetNode,
        NodeType.COVENANT: CovenantNode,
        
        # Party and entity nodes
        NodeType.PARTY: PartyNode,
        NodeType.PERSON: PersonNode,
        NodeType.ORGANIZATION: OrganizationNode,
        NodeType.LEGAL_ENTITY: LegalEntityNode,
        
        # Qualifier and limitation nodes
        NodeType.QUALIFIER: QualifierNode,
        NodeType.LIMITATION: QualifierNode,  # Reuse QualifierNode structure
        
        # Temporal nodes
        NodeType.TIMING_CONCEPT: TimingConceptNode,
        NodeType.EVENT_CONCEPT: EventConceptNode,
        
        # Contractual object nodes
        NodeType.CONTRACTUAL_OBJECT: ContractualObjectNode,
        NodeType.DELIVERABLE_OBJECT: DeliverableObjectNode,
        NodeType.ASSET: ContractualObjectNode,  # Reuse ContractualObjectNode
        NodeType.SHARE: ContractualObjectNode,  # Reuse ContractualObjectNode
        
        # Decision and policy nodes
        NodeType.DECISION_ATOM: DecisionAtomNode,
        NodeType.POLICY: PolicyNode,
        NodeType.CONDITION: ConditionNode,
        NodeType.CONDITION_PRECEDENT: ConditionNode,  # Reuse ConditionNode
        
        # Risk and liability nodes
        NodeType.INDEMNITY: IndemnityNode,
        NodeType.WARRANTY: WarrantyNode,
        NodeType.RISK_ALLOCATION: ConceptNode,  # Use ConceptNode as fallback
        
        # Outcome and venue nodes
        NodeType.OUTCOME: OutcomeNode,
        NodeType.VENUE: VenueNode,
        NodeType.JURISDICTION: JurisdictionNode,
        NodeType.INDUSTRY: IndustryNode,
    },
    "edges": {
        # Structural relationships
        EdgeType.CONTAINS: ContainsEdge,
        EdgeType.MATTER_HAS_DOCUMENT: ContainsEdge,
        EdgeType.DOCUMENT_HAS_CLAUSE: ContainsEdge,
        EdgeType.DOCUMENT_HAS_SCHEDULE: ContainsEdge,
        EdgeType.CLAUSE_HAS_DECISION_ATOM: HasDecisionAtomEdge,
        EdgeType.MATTER_HAS_DECISION_ATOM: ContainsEdge,  # Matter → DecisionAtom
        EdgeType.DOCUMENT_HAS_DECISION_ATOM: ContainsEdge,  # Document → DecisionAtom
        EdgeType.HAS_TERM: ContainsEdge,  # Clause → Term (from qlaws-graph)
        EdgeType.PART_OF: ContainsEdge,  # Inverse of CONTAINS
        
        # Term and definition relationships
        EdgeType.DEFINED_IN: ReferencesEdge,  # DefinedTerm → Clause
        EdgeType.REFERENCED_IN: ReferencesEdge,  # Term/Concept → Clause
        EdgeType.HAS_SYNONYM: RelatesToEdge,  # DefinedTerm → DefinedTerm
        EdgeType.BELONGS_TO_DOMAIN: RelatesToEdge,  # Term → Domain
        EdgeType.ANCHORS: RelatesToEdge,  # DefinedTerm → Node
        EdgeType.TRIGGERS: AffectsEdge,  # DefinedTerm/Concept → Condition/Event
        
        # Decision Atom relationships
        EdgeType.DECISION_ATOM_DERIVED_FROM: ReferencesEdge,
        EdgeType.DECISION_ATOM_AFFECTS_CLAUSE: AffectsEdge,
        EdgeType.DECISION_ATOM_VIOLATES_POLICY: AlignsWithEdge,
        
        # Policy relationships
        EdgeType.ALIGNS_WITH: AlignsWithEdge,
        EdgeType.VIOLATES: AlignsWithEdge,
        EdgeType.GOVERNED_BY: RelatesToEdge,
        
        # Economic and financial relationships
        EdgeType.INCLUDED_IN: DependsOnEdge,  # EconomicTerm → EconomicTerm
        EdgeType.CALCULATED_FROM: DependsOnEdge,  # EconomicTerm → EconomicTerm
        EdgeType.ADJUSTED_BY: DependsOnEdge,  # EconomicTerm → EconomicTerm
        EdgeType.REFERENCED_IN_SCHEDULE: ReferencesEdge,  # EconomicTerm → Schedule
        
        # Obligation relationships
        EdgeType.OBLIGATED_TO: RelatesToEdge,  # Party → Obligation
        EdgeType.OBLIGATES: RelatesToEdge,  # Covenant/Clause → Party
        EdgeType.PERFORMED_BY: RelatesToEdge,  # Obligation → Party
        EdgeType.BACKED_BY: RelatesToEdge,  # Obligation → Party (guarantor)
        EdgeType.GUARANTEES: RelatesToEdge,  # Party → ObligationSet
        EdgeType.SURVIVES_UNTIL: RelatesToEdge,  # Obligation/Warranty → TimingConcept
        EdgeType.DUE_AT: RelatesToEdge,  # Obligation → TimingConcept
        
        # Qualifier and limitation relationships
        EdgeType.QUALIFIES: RelatesToEdge,  # Qualifier → Warranty/Clause
        EdgeType.QUALIFIED_BY: RelatesToEdge,  # Warranty/Clause → Qualifier
        EdgeType.LIMITS: RelatesToEdge,  # Qualifier → Warranty/Clause
        EdgeType.LIMITED_BY: RelatesToEdge,  # Warranty/Clause → Qualifier
        EdgeType.RESTRICTED_BY: RelatesToEdge,  # Concept → ContextualConcept
        
        # Temporal relationships
        EdgeType.TRIGGERED_BY: AffectsEdge,  # EventConcept → Condition/Event
        EdgeType.SET_BY: ReferencesEdge,  # TimingConcept → Clause
        EdgeType.TERMINATES_UPON: AffectsEdge,  # Covenant → EventConcept
        EdgeType.PRECEDES: ReferencesEdge,  # Document → Document
        EdgeType.SUPERSEDES: ReferencesEdge,  # Document → Document
        
        # Event and condition relationships
        EdgeType.REQUIRED_FOR: DependsOnEdge,  # ConditionPrecedent → EventConcept
        EdgeType.DEPENDS_ON: DependsOnEdge,  # ConditionPrecedent → Entity
        EdgeType.WAIVED_BY: RelatesToEdge,  # ConditionPrecedent → Party
        
        # Contractual object relationships
        EdgeType.REQUIRES_CONSENT: DependsOnEdge,  # ContractualObject → ThirdPartyConsent
        EdgeType.SUPPLEMENTS: ReferencesEdge,  # Schedule → Clause
        EdgeType.INCORPORATES: ReferencesEdge,  # ContractualObject → ContractualObject
        EdgeType.PRODUCED_IN: RelatesToEdge,  # DeliverableObject → EventConcept
        EdgeType.APPLIES_TO: RelatesToEdge,  # Concept → ContractualObject
        
        # Risk and liability relationships
        EdgeType.CAPPED_BY: RelatesToEdge,  # Indemnity → Cap
        EdgeType.SUBJECT_TO: RelatesToEdge,  # Indemnity → Basket
        EdgeType.RELATES_TO: RelatesToEdge,  # Generic fallback
        
        # Participation relationships
        EdgeType.PARTY_TO: RelatesToEdge,  # Party → Matter/Document
        EdgeType.WORKED_ON: RelatesToEdge,  # Person → Matter/Document
        EdgeType.AUTHORED: RelatesToEdge,  # Person → Document
        EdgeType.CLAUSE_APPROVED_BY: RelatesToEdge,  # Clause → Person
        EdgeType.REPRESENTED_BY: RelatesToEdge,  # Party → Person
        
        # Ownership and entity relationships
        EdgeType.OWNED_BY: RelatesToEdge,  # LegalEntity → Party
        EdgeType.OPERATES: RelatesToEdge,  # LegalEntity → Jurisdiction
        
        # Legal relationships
        EdgeType.FILED_IN: RelatesToEdge,  # Matter → Venue
        EdgeType.GOVERNING_LAW: RelatesToEdge,  # Clause/Document → Jurisdiction
        EdgeType.RESULTED_IN: RelatesToEdge,  # Matter → Outcome
        EdgeType.GOVERNS: RelatesToEdge,  # ContextualConcept → Document/Clause
        
        # Semantic relationships
        EdgeType.REFERENCES: ReferencesEdge,  # Document → Document, Clause → Clause
        EdgeType.SIMILAR_TO: RelatesToEdge,  # Clause → Clause
        EdgeType.AFFECTS: AffectsEdge,  # DecisionAtom → Clause
    }
}

