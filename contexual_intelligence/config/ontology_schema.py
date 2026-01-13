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
    DISCLOSURE_ITEM = "DisclosureItem"  # Disclosure items in schedules
    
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
    RIGHT = "Right"  # Rights (who may do what, when)
    COVENANT = "Covenant"  # Covenants and undertakings
    
    # Party and entity nodes
    PARTY = "Party"
    PARTY_ROLE = "PartyRole"  # Buyer/Seller/Disclosing Party/Service Provider roles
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
    APPROVAL_CONSENT = "ApprovalConsent"  # Regulatory, third-party, board/shareholder approvals/consents
    
    # Evidence and provenance nodes
    EVIDENCE = "Evidence"  # Evidence nodes (email, attachment, data room doc, term sheet line, prior deal, user input)
    
    # Risk and liability nodes
    INDEMNITY = "Indemnity"  # Indemnification provisions (general)
    WARRANTY = "Warranty"  # Warranties and representations
    RISK = "Risk"  # Risk (litigation, IP, data, regulatory, tax, termination) - the actual risk
    RISK_ALLOCATION = "RiskAllocation"  # Risk allocation mechanisms (how risk is allocated, e.g., via indemnity)
    
    # Threshold and limitation nodes (Core Ontology)
    THRESHOLD = "Threshold"  # Threshold (cap, basket, materiality, time limits) - generic threshold concept
    
    # SPA Module - Specialized nodes for Stock Purchase Agreements
    CONSIDERATION = "Consideration"  # Purchase price mechanics
    REPRESENTATIONS_WARRANTIES = "RepresentationsWarranties"  # Rep categories
    COVENANTS = "Covenants"  # Ongoing obligations
    INDEMNITY_LIMITATIONS = "IndemnityLimitations"  # Cap, basket, survival
    DISCLOSURE_SCHEDULES = "DisclosureSchedules"  # Schedule mappings (container for DisclosureItems)
    ESCROW_ARRANGEMENT = "EscrowArrangement"  # Escrow holdback arrangements
    SURVIVAL_PERIOD = "SurvivalPeriod"  # Survival periods for warranties/indemnities
    DEAL_STRUCTURE = "DealStructure"  # Share vs asset deal structure
    EQUITY_INSTRUMENT = "EquityInstrument"  # Equity instruments (shares, options, etc.)
    # Note: CAP and BASKET are specific instances of THRESHOLD (threshold_type="cap" or "basket")
    # They are kept for SPA-specific extraction but should link to THRESHOLD nodes
    CAP = "Cap"  # Indemnity cap (percentage or amount) - instance of THRESHOLD
    BASKET = "Basket"  # Indemnity basket (first dollar, deductible, tipping) - instance of THRESHOLD
    
    # Outcome and venue nodes
    OUTCOME = "Outcome"
    VENUE = "Venue"
    JURISDICTION = "Jurisdiction"
    LAW = "Law"  # Governing law (e.g., "Delaware General Corporation Law", "New York Law")
    INDUSTRY = "Industry"
    
    # Payment and financial transaction nodes
    PAYMENT = "Payment"  # Payment transactions (explicit payment node type, distinct from Consideration)
    
    # Generic concept node (fallback)
    CONCEPT = "Concept"  # Generic legal concepts, terms, definitions
    
    # Clause Graph (Library Layer)
    CLAUSE_TEMPLATE = "ClauseTemplate"  # Clause template in library layer
    
    # Policy Graph (Firm Layer)
    POLICY_RULE = "PolicyRule"  # Policy rule in firm layer (the rule definition)
    POLICY_EVALUATION = "PolicyEvaluation"  # Policy evaluation result (evaluation process/outcome)
    POLICY_DECISION = "PolicyDecision"  # Policy decision (final decision: approve/reject/override) - outcome of evaluation
    POLICY_FLAG = "PolicyFlag"  # Policy compliance flag (specific type of decision indicating compliance issue)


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
    CLAUSE_DEFINES_TERM = "CLAUSE_DEFINES_TERM"  # Clause → DefinedTerm (alternative direction for clarity)
    REFERENCED_IN = "REFERENCED_IN"  # Term/Concept → Clause (where referenced)
    TERM_REFERENCED_IN_CLAUSE = "TERM_REFERENCED_IN_CLAUSE"  # Term/Concept → Clause (explicit naming for clarity)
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
    EVALUATED_BY = "EVALUATED_BY"  # Clause/Term → PolicyRule
    RESULTS_IN = "RESULTS_IN"  # Clause/Term → PolicyDecision/Flag
    SELECTED_FROM = "SELECTED_FROM"  # Clause instance → ClauseTemplate (with selection rationale)
    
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
    REP_CATEGORY_SURVIVES_UNTIL = "REP_CATEGORY_SURVIVES_UNTIL"  # RepresentationWarranty → SurvivalPeriod (specific for rep categories)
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
    REQUIRES = "REQUIRES"  # Obligation → Approval/Consent/Event
    SATISFIED_BY = "SATISFIED_BY"  # ConditionPrecedent → Evidence/Approval/Event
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
    DISCLOSED_IN = "DISCLOSED_IN"  # Rep/Risk → Schedule/DisclosureItem
    
    # Participation relationships
    PARTY_TO = "PARTY_TO"  # Party/Person → Matter/Document
    HAS_PARTY = "HAS_PARTY"  # Matter/Document → Party
    HAS_ROLE = "HAS_ROLE"  # Matter/Document → PartyRole → Party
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
    # Standardized attributes per Core Ontology
    jurisdiction: Optional[str] = None  # Jurisdiction
    governing_law: Optional[str] = None  # Governing law
    effective_date: Optional[str] = None  # Effective date
    time_period: Optional[str] = None  # Time period
    currency: Optional[str] = None  # Currency
    negotiability: Optional[str] = None  # "mandatory" / "preferred" / "fallback"
    materiality_qualifier: Optional[str] = None  # "material" / "MAE" / "none"
    scope: Optional[str] = None  # Entity scope: "group", "affiliates", "subsidiaries"
    standard: Optional[str] = None  # "commercially reasonable efforts" / "best efforts" / "reasonable efforts"
    confidence: Optional[float] = None  # Confidence score (0.0-1.0)
    source_pointer: Optional[str] = None  # Provenance/source pointer
    version: Optional[str] = None  # Version (doc version, clause version, policy version)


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
class PartyRoleNode:
    """
    PartyRole node properties (Buyer/Seller/Disclosing Party/Service Provider roles)
    
    The role a Party plays in a transaction, separate from the Party entity itself.
    Hierarchy: Matter/Document → HAS_ROLE → PartyRole → Party
    Relationship: PartyRole links to Party via party_id reference
    """
    # Required fields first
    role_id: str
    role_name: str  # "Buyer", "Seller", "Disclosing Party", "Service Provider", "Guarantor", etc.
    # Optional fields
    role_type: Optional[str] = None  # "buyer", "seller", "disclosing_party", "service_provider", "guarantor", "counterparty"
    party_id: Optional[str] = None  # Reference to Party node (the actual entity)
    matter_id: Optional[str] = None  # Which matter this role applies to
    document_id: Optional[str] = None  # Which document this role is defined in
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
class RightNode:
    """
    Right node properties (who may do what, when)
    
    Permissive rights (who MAY do something), as opposed to Obligation (who MUST do something).
    Relationship: Right → party_holder → Party
    Relationship: Event → TRIGGERS → Right (event triggers the right)
    """
    # Required fields
    right_id: str
    description: str  # What may be done
    # Optional fields
    party_holder: Optional[str] = None  # Who holds the right (Party node reference)
    right_type: Optional[str] = None  # "termination", "waiver", "consent", "approval", "option", "election"
    exercise_condition: Optional[str] = None  # Conditions for exercising the right
    exercise_deadline: Optional[str] = None  # When the right must be exercised by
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
class ApprovalConsentNode:
    """ApprovalConsent node properties (regulatory, third-party, board/shareholder approvals/consents)"""
    # Required fields
    approval_id: str
    description: str
    # Optional fields
    approval_type: Optional[str] = None  # "regulatory", "third_party", "board", "shareholder", "government"
    required_for: Optional[str] = None  # What it's required for (e.g., "Closing", "Transaction")
    granting_party: Optional[str] = None  # Who grants the approval/consent
    can_be_waived: Optional[bool] = None  # Whether approval can be waived
    waived_by: Optional[str] = None  # Who can waive
    approval_status: Optional[str] = None  # "pending", "granted", "denied", "waived"
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EvidenceNode:
    """Evidence node properties (email, attachment, data room doc, term sheet line, prior deal, user input)"""
    # Required fields
    evidence_id: str
    evidence_type: str  # "email", "attachment", "data_room_doc", "term_sheet_line", "prior_deal", "user_input"
    content: str  # Evidence content or reference
    # Optional fields
    source_document: Optional[str] = None  # Source document reference
    source_clause: Optional[str] = None  # Source clause reference
    extraction_method: Optional[str] = None  # "llm", "regex", "manual", "template"
    confidence: Optional[float] = None  # Confidence score (0.0-1.0)
    page_number: Optional[int] = None  # Page number if from document
    evidence_span: Optional[str] = None  # Text span from document
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RiskNode:
    """
    Risk node properties (litigation, IP, data, regulatory, tax, termination)
    
    The actual risk identified in the transaction.
    Relationship: Risk → DISCLOSED_IN → DisclosureItem/Schedule
    Relationship: RiskAllocation → allocates → Risk (via RISK_ALLOCATION mechanism)
    """
    # Required fields
    risk_id: str
    description: str
    risk_type: str  # "litigation", "IP", "data", "regulatory", "tax", "termination", "environmental", "employment"
    # Optional fields
    severity: Optional[str] = None  # "high", "medium", "low", "critical"
    mitigation: Optional[str] = None  # Mitigation strategy
    disclosed_in_schedule: Optional[str] = None  # Which schedule this risk is disclosed in
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ThresholdNode:
    """
    Threshold node properties (cap, basket, materiality, time limits)
    
    Generic threshold concept from Core Ontology. 
    CAP and BASKET (SPA module nodes) are specific instances of THRESHOLD.
    Relationship: CAP/BASKET nodes should link to THRESHOLD via INSTANCE_OF or LIMITED_BY edges.
    """
    # Required fields
    threshold_id: str
    threshold_type: str  # "cap", "basket", "materiality", "time_limit", "de_minimis"
    value: Optional[Any] = None  # Threshold value
    # Optional fields
    threshold_basis: Optional[str] = None  # Basis for threshold (e.g., "purchase_price", "deal_value")
    threshold_unit: Optional[str] = None  # Unit (e.g., "percentage", "amount", "months", "currency")
    applies_to: Optional[str] = None  # What this threshold applies to (e.g., "Indemnity", "Obligation")
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DisclosureItemNode:
    """
    DisclosureItem node properties (items in disclosure schedules)
    
    Individual disclosure items within a disclosure schedule.
    Hierarchy: Schedule → DISCLOSURE_SCHEDULES → DisclosureItem
    Relationship: Rep/Risk → DISCLOSED_IN → DisclosureItem
    """
    # Required fields
    disclosure_item_id: str
    description: str
    # Optional fields
    schedule_reference: Optional[str] = None  # Reference to Schedule or DisclosureSchedules node
    disclosure_schedules_id: Optional[str] = None  # Reference to DisclosureSchedules (SPA module) if applicable
    category: Optional[str] = None  # Category of disclosure (e.g., "litigation", "contracts", "intellectual_property")
    item_type: Optional[str] = None  # Type of item (e.g., "exception", "carve_out", "qualification")
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PolicyDecisionNode:
    """
    PolicyDecision node properties (firm rule decision)
    
    Final decision outcome from policy evaluation.
    Hierarchy: PolicyRule → EVALUATED_BY → PolicyEvaluation → RESULTS_IN → PolicyDecision/PolicyFlag
    PolicyDecision is the outcome (approve/reject/override), PolicyEvaluation is the process.
    """
    # Required fields
    decision_id: str
    decision_type: str  # "approve", "reject", "override", "conditional_approval"
    # Optional fields
    rationale: Optional[str] = None  # Decision rationale
    policy_rule_id: Optional[str] = None  # Reference to PolicyRule that was evaluated
    policy_evaluation_id: Optional[str] = None  # Reference to PolicyEvaluation that produced this decision
    decision_maker: Optional[str] = None  # Who made the decision (human/system)
    # Base properties
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PaymentNode:
    """Payment node properties (explicit payment transactions)"""
    # Required fields
    payment_id: str
    description: str  # Payment description
    # Optional fields
    amount: Optional[float] = None  # Payment amount
    currency: Optional[str] = None  # Payment currency
    payment_date: Optional[str] = None  # When payment is due/made
    payment_method: Optional[str] = None  # "wire", "check", "escrow", "cash"
    payer: Optional[str] = None  # Who makes the payment (Party reference)
    payee: Optional[str] = None  # Who receives the payment (Party reference)
    payment_timing: Optional[str] = None  # "closing", "post-closing", "installment"
    # Base properties (with standard attributes)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)
    # Standard attributes
    jurisdiction: Optional[str] = None
    governing_law: Optional[str] = None
    effective_date: Optional[str] = None
    time_period: Optional[str] = None
    negotiability: Optional[str] = None
    materiality_qualifier: Optional[str] = None
    scope: Optional[str] = None
    standard: Optional[str] = None
    confidence: Optional[float] = None
    source_pointer: Optional[str] = None
    version: Optional[str] = None


@dataclass
class LawNode:
    """Law node properties (governing law, statutes, regulations)"""
    # Required fields
    law_id: str
    name: str  # Law name (e.g., "Delaware General Corporation Law")
    # Optional fields
    law_type: Optional[str] = None  # "statute", "regulation", "common_law", "case_law"
    jurisdiction: Optional[str] = None  # Jurisdiction where law applies
    citation: Optional[str] = None  # Legal citation
    effective_date: Optional[str] = None  # When law became effective
    description: Optional[str] = None  # Description of the law
    # Base properties (with standard attributes)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = "default"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)
    # Standard attributes
    governing_law: Optional[str] = None  # Self-reference or parent law
    time_period: Optional[str] = None
    negotiability: Optional[str] = None
    materiality_qualifier: Optional[str] = None
    scope: Optional[str] = None
    standard: Optional[str] = None
    confidence: Optional[float] = None
    source_pointer: Optional[str] = None
    version: Optional[str] = None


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
        NodeType.DISCLOSURE_ITEM: DisclosureItemNode,
        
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
        NodeType.RIGHT: RightNode,
        NodeType.COVENANT: CovenantNode,
        
        # Party and entity nodes
        NodeType.PARTY: PartyNode,
        NodeType.PARTY_ROLE: PartyRoleNode,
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
        NodeType.APPROVAL_CONSENT: ApprovalConsentNode,
        
        # Evidence and provenance nodes
        NodeType.EVIDENCE: EvidenceNode,
        
        # Risk and liability nodes
        NodeType.INDEMNITY: IndemnityNode,
        NodeType.WARRANTY: WarrantyNode,
        NodeType.RISK: RiskNode,
        NodeType.RISK_ALLOCATION: ConceptNode,  # Use ConceptNode as fallback
        
        # Threshold and limitation nodes
        NodeType.THRESHOLD: ThresholdNode,
        # Note: CAP and BASKET are SPA-specific instances of THRESHOLD
        # They use ThresholdNode schema but are kept as separate types for SPA extraction
        NodeType.CAP: ThresholdNode,  # SPA-specific cap instance (threshold_type="cap")
        NodeType.BASKET: ThresholdNode,  # SPA-specific basket instance (threshold_type="basket")
        
        # SPA Module nodes (specialized for Stock Purchase Agreements)
        # These are registered elsewhere or use generic node schemas
        
        # Outcome and venue nodes
        NodeType.OUTCOME: OutcomeNode,
        NodeType.VENUE: VenueNode,
        NodeType.JURISDICTION: JurisdictionNode,
        NodeType.LAW: LawNode,
        NodeType.INDUSTRY: IndustryNode,
        
        # Payment nodes
        NodeType.PAYMENT: PaymentNode,
        
        # Clause Graph (Library Layer)
        NodeType.CLAUSE_TEMPLATE: ClauseNode,  # Reuse ClauseNode structure
        
        # Policy Graph (Firm Layer)
        NodeType.POLICY_RULE: PolicyNode,  # Reuse PolicyNode structure
        NodeType.POLICY_DECISION: PolicyDecisionNode,
        NodeType.POLICY_EVALUATION: PolicyNode,  # Reuse PolicyNode structure
        NodeType.POLICY_FLAG: PolicyNode,  # Reuse PolicyNode structure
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
        EdgeType.CLAUSE_DEFINES_TERM: ReferencesEdge,  # Clause → DefinedTerm (alternative direction)
        EdgeType.REFERENCED_IN: ReferencesEdge,  # Term/Concept → Clause
        EdgeType.TERM_REFERENCED_IN_CLAUSE: ReferencesEdge,  # Term/Concept → Clause (explicit naming)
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
        EdgeType.EVALUATED_BY: RelatesToEdge,  # Clause/Term → PolicyRule
        EdgeType.RESULTS_IN: RelatesToEdge,  # Clause/Term → PolicyDecision/Flag
        EdgeType.SELECTED_FROM: ReferencesEdge,  # Clause instance → ClauseTemplate
        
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
        EdgeType.REP_CATEGORY_SURVIVES_UNTIL: RelatesToEdge,  # RepresentationWarranty → SurvivalPeriod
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
        EdgeType.REQUIRES: DependsOnEdge,  # Obligation → Approval/Consent/Event
        EdgeType.SATISFIED_BY: DependsOnEdge,  # ConditionPrecedent → Evidence/Approval/Event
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
        EdgeType.DISCLOSED_IN: RelatesToEdge,  # Rep/Risk → Schedule/DisclosureItem
        EdgeType.RELATES_TO: RelatesToEdge,  # Generic fallback
        
        # Participation relationships
        EdgeType.PARTY_TO: RelatesToEdge,  # Party → Matter/Document
        EdgeType.HAS_PARTY: RelatesToEdge,  # Matter/Document → Party
        EdgeType.HAS_ROLE: RelatesToEdge,  # Matter/Document → PartyRole → Party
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

