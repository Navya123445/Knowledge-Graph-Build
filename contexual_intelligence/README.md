# QLaws Contextual Intelligence Engine

**LOI → SPA Indemnity & Risk Allocation Workflow**

An autonomous, agentic legal document processing system that builds a comprehensive **Matter Graph** from documents, extracts **Decision Atoms** (typed legal units), and uses this graph to generate accurate, policy-compliant legal drafts with full provenance and explainability.

---

## 🎯 North Star: What We Are Actually Trying to Win

For the next 2-3 weeks, we are **not** building a generic legal AI platform.

We are doing one thing exceptionally well:

> **Make LOI → SPA indemnity & core risk allocation drafting/review so context-intelligent, explainable, and on-policy that mid-market M&A firms cannot imagine doing this work without QLaws.**

Everything in this plan serves that wedge:

- **Domain:** Corporate M&A
- **Jurisdiction (initial):** US (Delaware-heavy), expand later
- **Firm profile:** 10-200 lawyer firms
- **Primary users:** 4–15 PQE corporate associates + reviewing partners
- **Workflow:** LOI + firm policies + precedents → SPA indemnity & risk allocation sections (with cross-clause consistency and governance)

If a task does not move this wedge toward "un-rippable infrastructure," it's a distraction.

---

## 🏗️ System at a Glance

We are building a **Contextual Intelligence Engine** that serves as the store and utilizes context to enhance downstream workflows, such as drafting. Our policy-embedded agents enable auto-compliance for lawyers and drastically reduce execution time.

**`Capture → Store → Retrieve → Generate clause → Review`**

### Core Capabilities

1. **Context Capture & Normalization (Decision Atoms)**
   - Ingest LOIs, SPAs, side letters, deal emails, and firm playbooks
   - Extract **Decision Atoms** – smallest units of deal/legal decision
   - Attach them to a persistent **Matter Graph** representing each deal
   - Ensure each relationship is tracked to a single or multiple legal objective

2. **Policy-Governed Context Layer**
   - Encode firm playbooks & policies as a **policy engine**
   - Firm defaults, client-specific overrides, matter-specific exceptions
   - Evaluate Decision Atoms against policies
   - Detect off-policy positions and determine required escalations

3. **Clause Drafting & Cross-Document Consistency**
   - Clause generator that drafts/re-drafts clauses given Deal Facts, policies, and precedents
   - Propagate changes through all **dependent clauses** (indemnity, limitations, survival, escrow, carve-outs, specific indemnities)

4. **Provenance, Governance & Decision Trace**
   - Every clause version linked to source inputs (LOI, emails, prior SPAs, precedents)
   - Decision Atoms, Policy rules, Human approvals/overrides
   - Expose a **Decision Trace**: "This wording exists because of LOI §X, Policy Y, and Prior Deal Z, approved by Partner A on date B."

5. **Continuous Memory & Learning**
   - Edits, approvals, rejections, and overrides feed back into the graph
   - Policy priors & client-specific norms
   - Precedent ranking & retrieval
   - Over time, QLaws reflects **how the firm actually negotiates this risk**

---

## 🏛️ Architecture: Matter Graph & Decision Atoms

### 1.1 Matter

A **Matter** represents one deal/transaction.

**Examples:**
- "ACME acquires Foobar Inc."
- "Series B financing for XYZ Labs"

**Attributes:**
- `matter_id`
- `tenant_id`
- `name`
- `client_id`
- `status`
- Documents (LOI, SPA drafts, side letters)
- Associated Matter Graph

### 1.2 Decision Atom

**Decision Atoms** are the smallest structured unit of a legal/business decision. They are **Deal Facts**.

**Examples:**
- `cap_percent = 10`
- `basket_type = "tipping"`
- `basket_amount = 1_000_000`
- `survival_general_months = 24`
- `escrow_percent = 8`
- `governing_law = "Delaware"`
- `industry = "Healthcare"`

**Fields:**
- `atom_id`
- `matter_id`
- `name` (term type: `cap_percent`, `basket_type`, etc.)
- `value`
- `value_type`
- `source_type` (LOI | SPA | User | Playbook | AI)
- `source_ref`
- `confidence_score`
- `created_at`, `updated_at`

### 1.3 Clause

A bounded section of legal text.

**Types:**
- Indemnity
- Limitations
- Survival
- Escrow
- Dispute resolution
- Specific indemnities

**Fields:**
- `clause_id`
- `document_id`
- `matter_id`
- `clause_type`
- `text`
- `version_number`
- `status`

### 1.4 Matter Graph

Graph representation of all contextual relationships inside a deal.

**Node Types:**
- Matter
- Document
- Clause
- DecisionAtom
- PolicyRule
- User
- Party
- Person
- Organization
- Outcome
- Venue
- Jurisdiction
- Industry

**Edge Types:**
- `MATTER_HAS_DOCUMENT`
- `DOCUMENT_HAS_CLAUSE`
- `CLAUSE_HAS_DECISION_ATOM`
- `DECISION_ATOM_AFFECTS_CLAUSE`
- `DECISION_ATOM_DERIVED_FROM`
- `DECISION_ATOM_VIOLATES_POLICY`
- `CLAUSE_APPROVED_BY`
- `CONTAINS`
- `HAS_TERM`
- `ALIGNS_WITH` / `VIOLATES`
- `PARTY_TO`
- `WORKED_ON`
- `AUTHORED`
- `RESULTED_IN`
- `FILED_IN`
- `GOVERNING_LAW`
- `REFERENCES`
- `RELATES_TO`
- `SIMILAR_TO`
- `DEPENDS_ON`
- `AFFECTS`
- `PRECEDES` / `SUPERSEDES`

**Purpose:**
- Enables contextual reasoning
- Enables cross-clause consistency
- Supports ripple changes
- Provides explainability

### 1.5 Policy Rule

Machine-readable rule defining how a firm negotiates risk.

**Examples:**
- `cap_percent <= 15 for Healthcare industry`
- `survival_general_months >= 24 for deals > $50M`

**Fields:**
- `policy_id`
- `tenant_id`
- `scope`
- `condition_expression`
- `action`
- `suggested_fix`

### 1.6 Decision Trace

Structured explanation of why a clause looks the way it does.

**Includes:**
- Decision Atoms used
- Source references (LOI 📄)
- Policy evaluations
- Precedents referenced
- User overrides

Displayed in UI as **"Why?"** panel.

---

## 🔄 North Star Workflow – LOI → SPA Indemnity & Risk Allocation

This workflow is the "reference story" for all engineering decisions.

### End-to-End Flow

1. **Matter Setup & LOI Ingestion**
   - User creates a Matter and uploads:
     - LOI
     - Any client playbook / prior SPA they want to base off
   - QLaws:
     - Classifies documents
     - Segments them
     - Extracts Decision Atoms relevant to indemnity & risk allocation

2. **Deal Facts Panel (Decision Atom View)**
   - UI shows structured **Deal Facts**:
     - Cap, basket, survival, escrow, governing law, industry, client preferences
   - User can edit, confirm, or override extracted values
   - Confirmed Decision Atoms become the **source of truth** for the drafting engine

3. **Initial Draft: Indemnity & Risk Allocation Sections**
   - User triggers "Generate indemnity & risk allocation from LOI"
   - QLaws:
     - Retrieves firm/client policies
     - Fetches relevant precedents from prior matters
     - Calls drafting models with:
       - Deal Facts
       - Policies as constraints
       - Precedents
     - Generates indemnity, limitations, survival, escrow, specific indemnities, related boilerplate
   - Output is a mark-up-ready SPA section, not a random generic template

4. **Policy & Consistency Checks**
   - QLaws runs:
     - Policy checks (on-policy/off-policy flags)
     - Cross-clause consistency checks via the Matter Graph
   - UI shows:
     - **Badges** on clauses: on-policy / off-policy / requires approval
     - **Cross-clause alerts:** "Cap here conflicts with survival + escrow in §§X, Y, Z"

5. **Partner Review with Decision Traces**
   - Partner opens the SPA view and can:
     - Click any clause → **Why?** panel:
       - LOI provision → firm policy → prior deals → Decision Atoms → AI action
     - See all off-policy items grouped by risk level
   - Partner can:
     - Approve
     - Edit
     - Mark as accepted deviation with reason (captured in provenance)

6. **Ripple Changes**
   - If partner or associate edits a key Decision Atom (e.g., cap from 10% → 12%):
     - QLaws identifies impacted clauses and:
       - Suggests redrafts
       - Flags misalignments that must be fixed
   - User can accept/reject cascaded changes

7. **Close & Learn**
   - At matter close:
     - Final clauses + Decision Atoms + overrides are added to the Matter Graph and precedent library
     - QLaws learns:
       - Which suggestions were accepted
       - Which policies were overridden and how often
       - Firm/client-specific preferences

---

## 🏢 Core Services

### 4.1 Matter Service

**Responsibilities:**
- Manage matters, documents, clauses, versions

**Tables:**
- `matters`
- `documents`
- `clauses`
- `clause_versions`

### 4.2 Graph & DecisionAtom Service

**Responsibilities:**
- Manage nodes/edges
- Provide graph queries
- Store/update Decision Atoms

**Tables:**
- `decision_atoms`
- `graph_nodes`
- `graph_edges`

### 4.3 Ingestion Service

**Responsibilities:**
- PDF/DOCX → text
- Clause segmentation
- LLM extraction of Decision Atoms
- Persist atoms in graph

### 4.4 Policy Service

**Responsibilities:**
- Store policy rules
- Evaluate on-policy/off-policy
- Provide suggestions

**Table:**
- `policy_rules`

### 4.5 Drafting & Reasoning Service

**Responsibilities:**
- Generate initial indemnity draft
- Redraft clauses after updates
- Use Deal Facts + Policies + Precedents

**APIs:**
- `POST /drafting/matters/{id}/indemnity`
- `POST /clauses/{id}/redraft`

### 4.6 Provenance Service

**Responsibilities:**
- Log every drafting/redrafting event
- Serve Decision Traces

**Table:**
- `provenance_records`

### 4.7 Analytics/Evals Service

**Tracks:**
- Clause acceptance rates
- Edit distance
- Failure modes
- Model quality

---

## 🔌 API Endpoints

### Matter Management
- `GET /matters/{id}` - Get matter details
- `GET /matters/{id}/deal_facts` - Get all Decision Atoms for a matter
- `POST /matters/{id}/documents` - Upload and ingest document

### Drafting
- `POST /matters/{id}/draft/indemnity` - Generate indemnity sections from LOI
- `POST /clauses/{id}/redraft` - Redraft a specific clause

### Decision Atoms
- `PATCH /decision_atoms/{id}` - Update a Decision Atom (triggers ripple changes)

### Provenance & Explainability
- `GET /clauses/{id}/trace` - Get Decision Trace for a clause

### Policy
- `POST /policies/evaluate` - Evaluate Decision Atoms against policies

---

## 🛠️ Technology Stack

- **Backend:** Python (FastAPI) or TypeScript (NestJS)
- **Database:** Postgres (primary)
- **Graph:** Neo4j (or Postgres tables w/ adjacency for v1)
- **Blob Storage:** S3
- **Vector Store:** Weaviate
- **Cache:** Redis
- **LLM:** AWS OpenAI
- **Queue:** Kafka or equivalent
- **Frontend:** React/Next.js
- **Deployment:** GitOps

---

## 📋 15-Day Sprint Plan: Working Prototype

**Goal:** Deliver a basic functioning prototype demonstrating LOI → SPA Indemnity workflow with all core requirements in 15 days.

### Sprint Overview

| Day Range | Focus | Key Deliverable |
|-----------|-------|----------------|
| **Days 1-3** | Foundation & Schema | Matter Graph schema, Decision Atom types, basic storage |
| **Days 4-6** | Ingestion & Extraction | LOI parsing, Decision Atom extraction, graph building |
| **Days 7-9** | Draft Generation | SPA indemnity draft from LOI, basic policy checking |
| **Days 10-12** | UI & Integration | Deal Facts panel, draft viewer, basic Decision Trace |
| **Days 13-15** | Polish & Demo | Ripple changes, policy badges, end-to-end testing |

---

### **Days 1-3: Foundation & Schema** 🏗️

**Goal:** Set up core data models, graph schema, and basic infrastructure.

#### Day 1: Schema & Configuration
- [ ] Create `config/ontology_schema.py` with:
  - [ ] `NodeType` enum (Matter, Document, Clause, DecisionAtom, Policy, Party, Person)
  - [ ] `EdgeType` enum (MATTER_HAS_DOCUMENT, DOCUMENT_HAS_CLAUSE, CLAUSE_HAS_DECISION_ATOM, etc.)
  - [ ] `TermType` enum (cap_percent, basket_type, survival_general_months, escrow_percent, governing_law, industry)
  - [ ] Node property dataclasses (MatterNode, DocumentNode, ClauseNode, DecisionAtomNode, PolicyNode)
  - [ ] Edge property dataclasses
- [ ] Create `config/schemas.py` updates for DecisionAtom Pydantic model
- [ ] Set up `.env` with all required keys (Neo4j, OpenAI, Weaviate, Postgres)
- [ ] Create project structure (`services/ontology/`, `services/matter/`, `services/drafting/`)

#### Day 2: Database Setup
- [ ] Set up Neo4j instance (cloud or local)
- [ ] Create `services/ontology/neo4j_client.py`:
  - [ ] Connection management with API key
  - [ ] Health check
  - [ ] Basic CRUD operations (create_node, create_relationship, query)
- [ ] Create Neo4j constraints and indexes:
  - [ ] Unique constraint on `matter_id`, `document_id`, `clause_id`, `atom_id`
  - [ ] Indexes on `tenant_id`, `matter_id`, `source_type`
- [ ] Set up Postgres (if using for Matter Service):
  - [ ] Create tables: `matters`, `documents`, `clauses`, `decision_atoms`, `policy_rules`
  - [ ] Add tenant_id to all tables

#### Day 3: Matter Service Foundation
- [ ] Create `services/matter/matter_service.py`:
  - [ ] `create_matter(matter_id, tenant_id, name, client_id)`
  - [ ] `get_matter(matter_id)`
  - [ ] `list_matters(tenant_id)`
- [ ] Create `services/matter/document_service.py`:
  - [ ] `create_document(matter_id, file_path, document_type)`
  - [ ] `get_document(document_id)`
  - [ ] `list_documents(matter_id)`
- [ ] Test Matter Service with sample data

**End of Day 3 Checkpoint:** Can create matters and documents, store in Neo4j/Postgres.

---

### **Days 4-6: Ingestion & Extraction** 📥

**Goal:** Ingest LOI PDFs, extract Decision Atoms, build Matter Graph.

#### Day 4: Document Ingestion
- [ ] Enhance `services/ingestion/document_ingestion_service.py`:
  - [ ] PDF parsing (PyPDF2 or pdfplumber)
  - [ ] Document classification (LOI vs SPA vs other)
  - [ ] Basic text extraction and cleaning
- [ ] Create `services/ingestion/clause_segmentation.py`:
  - [ ] Identify indemnity-related sections
  - [ ] Extract clause boundaries
  - [ ] Classify clause types (indemnity, limitations, survival, escrow)
- [ ] Test with sample LOI PDF

#### Day 5: Decision Atom Extraction
- [ ] Create `services/extraction/decision_atom_extractor.py`:
  - [ ] LLM prompt for Decision Atom extraction from LOI text
  - [ ] Extract: `cap_percent`, `basket_type`, `basket_amount`, `survival_general_months`, `escrow_percent`, `governing_law`, `industry`
  - [ ] Parse LLM response into structured DecisionAtom objects
  - [ ] Confidence scoring
- [ ] Create `services/ontology/graph_builder.py`:
  - [ ] `build_graph_from_document(document, matter_id)`:
    - [ ] Create Matter node (if new)
    - [ ] Create Document node
    - [ ] Create Clause nodes
    - [ ] Create DecisionAtom nodes
    - [ ] Create edges (MATTER_HAS_DOCUMENT, DOCUMENT_HAS_CLAUSE, CLAUSE_HAS_DECISION_ATOM)
- [ ] Test Decision Atom extraction with sample LOI

#### Day 6: Graph Building & Queries
- [ ] Complete `services/ontology/graph_builder.py`:
  - [ ] Entity linking (link parties to existing nodes)
  - [ ] Basic policy compliance checking (placeholder)
- [ ] Create `services/ontology/ontology_service.py`:
  - [ ] `get_matter_deal_facts(matter_id)` - Get all Decision Atoms for a matter
  - [ ] `get_document_terms(document_id)` - Get Decision Atoms from a document
  - [ ] `find_precedent_documents(source_terms, document_type)` - Find similar matters
- [ ] Test end-to-end: LOI → Extract Atoms → Build Graph → Query Atoms

**End of Day 6 Checkpoint:** Can ingest LOI, extract Decision Atoms, store in Matter Graph, query them.

---

### **Days 7-9: Draft Generation** ✍️

**Goal:** Generate SPA indemnity sections from LOI Decision Atoms.

#### Day 7: Basic Draft Generation
- [ ] Create `services/drafting/draft_generator.py`:
  - [ ] `generate_indemnity_draft(matter_id, source_document_id)`:
    - [ ] Get Decision Atoms from LOI
    - [ ] Build prompt with Decision Atoms
    - [ ] Call LLM to generate indemnity section
    - [ ] Return draft text
- [ ] Create basic prompt template:
  - [ ] Include all Decision Atoms
  - [ ] Request indemnity, limitations, survival, escrow sections
  - [ ] Format as markdown/structured text
- [ ] Test draft generation with sample LOI

#### Day 8: Policy Engine (Basic)
- [ ] Create `services/ontology/policy_engine.py`:
  - [ ] `PolicyRule` model with `condition_expression` (e.g., "cap_percent <= 15")
  - [ ] `evaluate_policy(decision_atoms, policy_rules)` - Check if atoms violate policies
  - [ ] Hard-code 2-3 sample policies (e.g., "cap_percent <= 15 for Healthcare")
- [ ] Integrate policy checking into draft generation:
  - [ ] Check Decision Atoms against policies before drafting
  - [ ] Include policy violations in draft metadata
- [ ] Create `services/drafting/clause_reasoner.py`:
  - [ ] Basic clause dependency detection (cap ↔ escrow ↔ survival)
  - [ ] Flag inconsistencies

#### Day 9: Precedent Retrieval & Enhanced Drafting
- [ ] Enhance `ontology_service.find_precedent_documents()`:
  - [ ] Match Decision Atoms (cap_percent, basket_type, industry)
  - [ ] Return similar matters with their clauses
- [ ] Enhance draft generation:
  - [ ] Include precedent clauses in prompt
  - [ ] Generate draft that aligns with precedents
- [ ] Create `services/provenance/provenance_service.py`:
  - [ ] `log_draft_generation(matter_id, source_doc_id, draft_text, decision_atoms, policies_used)`
  - [ ] Store Decision Trace metadata
- [ ] Test: LOI → Extract Atoms → Find Precedents → Generate Draft → Log Provenance

**End of Day 9 Checkpoint:** Can generate SPA indemnity draft from LOI with policy checking and precedent retrieval.

---

### **Days 10-12: UI & Integration** 🖥️

**Goal:** Create basic UI for Deal Facts panel, draft viewing, and Decision Trace.

#### Day 10: Backend API
- [ ] Create FastAPI app (`api/main.py`):
  - [ ] `POST /matters` - Create matter
  - [ ] `POST /matters/{id}/documents` - Upload LOI
  - [ ] `GET /matters/{id}/deal_facts` - Get Decision Atoms
  - [ ] `POST /matters/{id}/draft/indemnity` - Generate draft
  - [ ] `GET /clauses/{id}/trace` - Get Decision Trace
- [ ] Add authentication (basic API key or JWT)
- [ ] Test all endpoints with Postman/curl

#### Day 11: Deal Facts Panel UI
- [ ] Create React/Next.js component:
  - [ ] Display all Decision Atoms in editable table
  - [ ] Show: `cap_percent`, `basket_type`, `basket_amount`, `survival_general_months`, `escrow_percent`, `governing_law`, `industry`
  - [ ] Allow editing and saving
  - [ ] Show source (LOI, User, Playbook)
- [ ] Connect to backend API
- [ ] Test: Upload LOI → View Deal Facts → Edit values

#### Day 12: Draft Viewer & Decision Trace
- [ ] Create Draft Viewer component:
  - [ ] Display generated SPA indemnity sections
  - [ ] Show policy badges (on-policy / off-policy / needs approval)
  - [ ] Click clause → Show "Why?" panel with Decision Trace:
    - [ ] Source Decision Atoms
    - [ ] Policies evaluated
    - [ ] Precedents used
- [ ] Create Decision Trace component:
  - [ ] Display provenance: LOI → Decision Atoms → Policies → Precedents → Draft
- [ ] Test: Generate draft → View draft → Click clause → See Decision Trace

**End of Day 12 Checkpoint:** Full UI flow: Upload LOI → View Deal Facts → Generate Draft → View Draft → See Decision Trace.

---

### **Days 13-15: Polish & Demo** 🎯

**Goal:** Add ripple changes, policy badges, end-to-end testing, and demo preparation.

#### Day 13: Ripple Changes
- [ ] Enhance `ontology_service`:
  - [ ] `update_decision_atom(atom_id, new_value)` - Update atom
  - [ ] `find_impacted_clauses(atom_id)` - Find clauses affected by atom change
- [ ] Create `services/drafting/ripple_engine.py`:
  - [ ] Detect dependencies (cap_percent change → affects escrow, survival)
  - [ ] Suggest clause redrafts
  - [ ] Flag inconsistencies
- [ ] Add UI for ripple changes:
  - [ ] Show impacted clauses when atom is updated
  - [ ] Allow accepting/rejecting redrafts
- [ ] Test: Update cap_percent → See impacted clauses → Accept redrafts

#### Day 14: Policy Badges & Issues View
- [ ] Enhance policy checking:
  - [ ] Evaluate all Decision Atoms against all policies
  - [ ] Return violation list with severity
- [ ] Create Issues View UI:
  - [ ] List all policy violations
  - [ ] Group by severity (error, warning, info)
  - [ ] Show suggested fixes
- [ ] Add policy badges to clauses in draft viewer
- [ ] Test: Generate draft → View issues → See policy badges

#### Day 15: End-to-End Testing & Demo Prep
- [ ] End-to-end test:
  - [ ] Create matter
  - [ ] Upload LOI
  - [ ] Extract Decision Atoms
  - [ ] Generate draft
  - [ ] Update Decision Atom
  - [ ] See ripple changes
  - [ ] View Decision Trace
  - [ ] Check policy violations
- [ ] Fix critical bugs
- [ ] Create demo script:
  - [ ] Sample LOI with known Decision Atoms
  - [ ] Expected draft output
  - [ ] Policy violations to demonstrate
- [ ] Prepare demo presentation:
  - [ ] Show Deal Facts extraction
  - [ ] Show draft generation
  - [ ] Show Decision Trace
  - [ ] Show ripple changes
  - [ ] Show policy compliance

**End of Day 15 Checkpoint:** ✅ **Working prototype ready for demo!**

---

## 🎯 Prototype Success Criteria

By Day 15, the prototype must demonstrate:

1. ✅ **LOI Ingestion**: Upload LOI PDF, extract text, classify document
2. ✅ **Decision Atom Extraction**: Extract at least 5 Decision Atoms (cap_percent, basket_type, survival_general_months, escrow_percent, governing_law)
3. ✅ **Matter Graph**: Store Matter, Document, Clause, DecisionAtom nodes with relationships
4. ✅ **Deal Facts Panel**: Display Decision Atoms in editable UI
5. ✅ **Draft Generation**: Generate SPA indemnity sections from LOI Decision Atoms
6. ✅ **Policy Checking**: Check Decision Atoms against at least 2 policies, show violations
7. ✅ **Decision Trace**: Show "Why?" for a clause (source atoms, policies, precedents)
8. ✅ **Ripple Changes**: Update Decision Atom, see impacted clauses, accept redrafts
9. ✅ **Basic UI**: Deal Facts panel, draft viewer, Decision Trace panel
10. ✅ **End-to-End Flow**: Complete workflow from LOI upload to draft generation

---

## 🚨 Critical Path Items (Must Have)

These items are **non-negotiable** for the prototype:

1. **Decision Atom Extraction** (Day 5) - Core data structure
2. **Matter Graph Building** (Day 5-6) - Foundation for all features
3. **Draft Generation** (Day 7) - Core value proposition
4. **Deal Facts Panel UI** (Day 11) - User-facing feature
5. **Decision Trace** (Day 12) - Explainability requirement

**If any of these slip, the prototype is at risk.**

---

## 🔧 Prototype Simplifications

To meet the 15-day deadline, these areas can be simplified (but must work):

### ✅ Acceptable Simplifications

1. **Policy Engine**: Hard-code 2-3 sample policies instead of full policy management UI
2. **Precedent Retrieval**: Simple matching on 2-3 Decision Atoms (cap_percent, basket_type, industry) instead of complex similarity
3. **Ripple Changes**: Basic dependency detection (cap → escrow, cap → survival) instead of full graph traversal
4. **UI**: Basic React components, no advanced styling or animations
5. **Authentication**: API key or simple JWT, no full SSO/OAuth
6. **Error Handling**: Basic try-catch with logging, not full error recovery
7. **Testing**: Manual testing with sample LOIs, not full test suite
8. **Multi-tenancy**: Tenant ID filtering only, not full row-level security

### ❌ Must Work (No Simplifications)

1. **Decision Atom Extraction**: Must extract at least 5 core atoms accurately
2. **Matter Graph**: Must store and query nodes/edges correctly
3. **Draft Generation**: Must produce coherent indemnity sections
4. **Decision Trace**: Must show source atoms, policies, precedents
5. **End-to-End Flow**: Must work from LOI upload to draft generation

---

## 📝 Daily Standup Template

For the 15-day sprint, use this daily standup format:

**Yesterday:**
- What did I complete?
- What blockers did I hit?

**Today:**
- What am I working on?
- What do I need help with?

**Blockers:**
- [List any blockers]

**Checkpoint Status:**
- [ ] On track
- [ ] At risk
- [ ] Blocked

---

## 📊 Performance Requirements

### Prototype (15-Day Sprint)
- **Draft generation < 30s** - Acceptable for prototype demo
- **LOI ingestion < 2min** - Acceptable for prototype demo
- **Basic multi-tenancy** - Tenant ID filtering (full security in production)
- **Basic logging** - Console/file logging (full audit trail in production)

### Production (Post-Prototype)
- **p95 draft < 10s** - 95th percentile draft generation time
- **LOI ingestion < 60s** - Complete LOI processing time
- **99.5% uptime target** - System availability
- **Secure multi-tenancy** - Row-level security, per-tenant encryption
- **Full audit logging** - All actions logged

---

## 🔒 Security & Multi-Tenancy

- **Tenant-based data segregation** - Complete isolation between tenants
- **Row-Level Security** - Database-level tenant filtering
- **Per-tenant encryption** - Encrypted data at rest and in transit
- **Zero training on customer data** - No customer data used for model training
- **Audit logs for all actions** - Complete audit trail

---

## 📈 Observability

- **OpenTelemetry** - Distributed tracing
- **Request traces** - End-to-end request tracking
- **LLM logs (redacted)** - Logged with PII redaction
- **Metrics dashboards** - Performance and usage metrics

---

## 🔧 Configuration

### Environment Variables

Create a `.env` file with the following variables:

```env
# OpenAI Configuration
OPENAI_API_KEY=your-openai-api-key

# Weaviate Configuration
WEAVIATE_URL=http://localhost:8080
WEAVIATE_API_KEY=your-weaviate-api-key

# Neo4j Configuration
NEO4J_URI=neo4j+s://your-instance.databases.neo4j.io
NEO4J_API_KEY=your-neo4j-api-key
NEO4J_DATABASE=neo4j
NEO4J_MAX_CONNECTION_POOL_SIZE=50

# Postgres Configuration
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=qlaws
POSTGRES_USER=qlaws_user
POSTGRES_PASSWORD=your-password

# LLM Configuration
LLM_PROVIDER=openai
LLM_MODEL=gpt-4-turbo-preview
LLM_TEMPERATURE=0.3
LLM_MAX_TOKENS=2000

# Embedding Configuration
EMBEDDING_MODEL=text-embedding-ada-002
EMBEDDING_PROVIDER=openai

# Decision Atom Extraction Configuration
DECISION_ATOM_EXTRACTION_ENABLED=true
DECISION_ATOM_CONFIDENCE_THRESHOLD=0.7

# Policy Engine Configuration
POLICY_CHECK_ENABLED=true
POLICY_ESCALATION_ENABLED=true

# Performance Configuration
DRAFT_GENERATION_TIMEOUT=10
LOI_INGESTION_TIMEOUT=60
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.8+
- Neo4j database (cloud or self-hosted) with API key
- Postgres database
- Weaviate instance (local or cloud)
- OpenAI API key (or other LLM provider)

### Installation

1. **Clone and setup:**
   ```bash
   cd contexual_intelligence
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Configure environment:**
   ```bash
   cp env.example .env
   # Edit .env with your API keys and configuration
   ```

3. **Initialize databases:**
     ```bash
   # Run migrations for Postgres
   # Initialize Neo4j schema (constraints and indexes)
   ```

4. **Run the pipeline:**
   ```bash
   python main.py --file path/to/loi.pdf --matter-id matter_001
   ```

---

## 📁 Project Structure

```
contexual_intelligence/
├── config/                      # Configuration and schemas
│   ├── settings.py             # Environment variables
│   ├── schemas.py              # Pydantic models
│   └── ontology_schema.py     # Matter Graph schema (Decision Atoms, nodes, edges)
├── services/                   # Core service modules
│   ├── ingestion/             # Document ingestion (LOI, SPA, etc.)
│   ├── extraction/            # Metadata extraction
│   ├── embedding/             # Embedding generation
│   ├── storage/               # Vector storage (Weaviate)
│   ├── ontology/              # Matter Graph (Neo4j)
│   │   ├── neo4j_client.py    # Neo4j connection
│   │   ├── graph_builder.py   # Autonomous graph builder
│   │   ├── ontology_service.py # Graph queries
│   │   └── policy_engine.py   # Policy compliance
│   ├── matter/                # Matter Service
│   │   ├── matter_service.py  # Matter CRUD
│   │   └── document_service.py # Document management
│   ├── drafting/              # Drafting & Reasoning Service
│   │   ├── draft_generator.py # Draft generation
│   │   └── clause_reasoner.py # Clause reasoning
│   ├── provenance/            # Provenance Service
│   │   └── provenance_service.py # Decision Trace logging
│   └── generation/            # Context generation
│       ├── rag_engine.py      # RAG queries
│       ├── context_sheet.py   # ContextSheet generation
│       └── llm_service.py     # LLM integration
├── utils/                      # Utility functions
├── test_docs/                  # Test documents
├── test_outputs/              # Test results
├── main.py                     # Main pipeline
├── test_pipeline.py           # Test script
└── requirements.txt           # Dependencies
```

---

## 📝 Usage Examples

### Process LOI and Extract Decision Atoms

```python
from main import ContextualIntelligencePipeline

pipeline = ContextualIntelligencePipeline()
document = pipeline.process_document(
    file_path="loi.pdf",
    matter_id="matter_001",
    tenant_id="tenant_001"
)

# Matter Graph is automatically built with:
# - Matter, Document, Clause, DecisionAtom nodes
# - MATTER_HAS_DOCUMENT, DOCUMENT_HAS_CLAUSE, CLAUSE_HAS_DECISION_ATOM edges
# - Policy compliance edges
# - Clause dependency edges
```

### Get Deal Facts (Decision Atoms)

```python
from services.ontology.ontology_service import OntologyService

ontology = OntologyService()

# Get all Decision Atoms for a matter
deal_facts = ontology.get_matter_deal_facts(matter_id="matter_001")
for atom in deal_facts:
    print(f"{atom.name}: {atom.value} (source: {atom.source_type})")
```

### Generate SPA Indemnity Sections from LOI

```python
from services.drafting.draft_generator import DraftGenerator

draft_generator = DraftGenerator(
    neo4j_client=pipeline.neo4j_client,
    llm_service=pipeline.llm_service,
    ontology_service=ontology,
    policy_engine=pipeline.policy_engine
)

# Generate indemnity sections from LOI
spa_draft = draft_generator.generate_indemnity_draft(
    matter_id="matter_001",
    source_document_id="loi_001"
)

# Draft includes:
# - All Decision Atoms from LOI applied
# - Precedent clauses from similar matters
# - Policy-compliant language
# - Full provenance (source, precedents, policies)
```

### Update Decision Atom (Ripple Changes)

```python
# Update cap_percent - triggers ripple changes
ontology.update_decision_atom(
    atom_id="atom_123",
    new_value=12.0
)

# System automatically:
# - Identifies impacted clauses (escrow, survival, etc.)
# - Suggests redrafts
# - Flags inconsistencies
```

### Get Decision Trace (Why?)

```python
# Get Decision Trace for a clause
trace = provenance_service.get_clause_trace(clause_id="clause_456")

print(f"Clause: {trace.clause_text}")
print(f"Decision Atoms: {trace.decision_atoms}")
print(f"Source: {trace.source_document}")
print(f"Policies: {trace.policies_evaluated}")
print(f"Precedents: {trace.precedents_used}")
print(f"Approved by: {trace.approved_by}")
```

### Check Policy Compliance

```python
# Evaluate Decision Atoms against policies
violations = policy_engine.evaluate_matter(matter_id="matter_001")

for violation in violations:
    print(f"Policy: {violation.policy_name}")
    print(f"Decision Atom: {violation.atom_name} = {violation.atom_value}")
    print(f"Status: {violation.status}")  # off-policy, needs_approval
    print(f"Suggested fix: {violation.suggested_fix}")
```

---

## 🧪 Testing

Run the test pipeline:
```bash
python test_pipeline.py
```

This will:
- Process LOI documents in `test_docs/`
- Extract Decision Atoms
- Build Matter Graph
- Generate embeddings
- Store in Weaviate
- Store in Neo4j
- Generate SPA indemnity drafts
- Run policy compliance checks
- Save results to `test_outputs/`

---

## 🐛 Troubleshooting

### Neo4j Connection Issues
- Verify `NEO4J_URI` and `NEO4J_API_KEY` in `.env`
- Check network connectivity to Neo4j instance
- Verify API key has proper permissions
- Test connection: `python -c "from services.ontology.neo4j_client import Neo4jClient; Neo4jClient().test_connection()"`

### Decision Atom Extraction Issues
- Check LLM API key and quota
- Verify `DECISION_ATOM_EXTRACTION_ENABLED=true` in `.env`
- Review extraction confidence scores (may need threshold adjustment)
- Check logs for extraction errors

### Policy Compliance Issues
- Verify policies are loaded in graph
- Check policy rule syntax
- Review `POLICY_CHECK_ENABLED` setting
- Check logs for policy evaluation errors

### Draft Generation Performance
- Check draft generation timeout settings
- Review LLM API latency
- Verify graph query performance
- Check for bottlenecks in precedent retrieval

---

## 📚 Additional Resources

- [Weaviate Documentation](https://weaviate.io/developers/weaviate)
- [Neo4j Python Driver](https://neo4j.com/docs/python-manual/current/)
- [Neo4j Cypher Query Language](https://neo4j.com/docs/cypher-manual/current/)
- [OpenAI API Documentation](https://platform.openai.com/docs)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)

---

## 📄 License

[Add your license information here]

---

## 🤝 Support

For issues or questions, please open an issue in the repository.

---

**Last Updated**: 2025-01-XX
**Version**: 1.0.0
**Focus**: LOI → SPA Indemnity & Risk Allocation Workflow
