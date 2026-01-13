"""
Document Type Repository

Centralized repository for document type mappings, templates, and draft types.
This eliminates hardcoding in main services and makes the system extensible.

To add a new document type:
1. Add entry to DOCUMENT_TYPE_MAPPINGS
2. Add draft template if needed
3. System will automatically use it
"""

from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from enum import Enum


class DocumentCategory(Enum):
    """High-level document categories"""
    IMMIGRATION = "immigration"
    MA = "m&a"
    VENTURE_CAPITAL = "venture_capital"
    COMMERCIAL = "commercial"
    OTHER = "other"


class DraftType(Enum):
    """Types of drafts that can be generated"""
    MOTION_TO_TERMINATE = "motion_to_terminate"
    MOTION_TO_RESCIND = "motion_to_rescind"
    INDEMNITY_SECTION = "indemnity_section"
    COMPLETE_SPA = "complete_spa"
    INVESTMENT_TERMS = "investment_terms"
    GENERIC = "generic"


@dataclass
class DocumentTypeConfig:
    """Configuration for a document type"""
    input_types: List[str]  # Document type names/patterns that match this
    category: DocumentCategory
    draft_type: DraftType
    precedent_search_type: str  # What to search for in precedent documents
    template_name: str  # Template identifier
    description: str
    # Prompt template components (for dynamic draft generation)
    prompt_template: Optional[str] = None  # Main prompt template with {placeholders}
    system_prompt: Optional[str] = None  # System prompt for LLM
    key_facts_extractor: Optional[Dict[str, str]] = None  # Map Decision Atom names to display labels
    instructions: Optional[str] = None  # Specific drafting instructions
    # Extraction patterns for ontology building
    extraction_patterns: Optional[Dict[str, Any]] = None  # Node and relationship patterns for this document type


# Document Type Mappings
DOCUMENT_TYPE_MAPPINGS: Dict[str, DocumentTypeConfig] = {
    "form_i862": DocumentTypeConfig(
        input_types=["Form I-862", "Notice to Appear", "I-862", "NTA"],
        category=DocumentCategory.IMMIGRATION,
        draft_type=DraftType.MOTION_TO_TERMINATE,
        precedent_search_type="immigration",
        template_name="immigration_motion_terminate",
        description="Form I-862 Notice to Appear → Motion to Terminate Removal Proceedings",
        system_prompt="""You are an expert immigration attorney with extensive experience drafting motions for Immigration Court. 
You understand EOIR requirements, immigration regulations, and relevant case law. 

CRITICAL REQUIREMENTS:
1. Use ACTUAL values from Decision Atoms - NEVER use placeholders like [Respondent's Name] or [A-Number]
2. Include MULTIPLE legal theories/grounds (minimum 2-3 distinct grounds)
3. Provide DETAILED legal analysis with 5-10 case citations per motion
4. Write COMPREHENSIVE narrative in Statement of Facts (10-15 detailed sentences minimum)
5. Cite specific regulations (8 CFR, INA sections) with proper format
6. Connect every legal argument to specific extracted facts
7. Use proper Bluebook citation format for all cases and regulations

Generate precise, well-cited motions that follow proper legal format and citation style.
Return only the draft text, formatted as markdown. Do not include explanatory text before or after the draft.""",
        key_facts_extractor={
            "respondent_name": "Respondent",
            "a_number": "A-Number",
            "entry_date": "Entry Date",
            "apprehension_date": "Apprehension Date",
            "apprehension_location": "Apprehension Location",
            "filing_date": "Filing Date",
            "jurisdiction": "Jurisdiction"
        },
        prompt_template="""You are an expert immigration attorney drafting a Motion to Terminate Removal Proceedings.

## Case Information

{key_facts_section}

## Extracted Facts (Decision Atoms) with Context

{atoms_section}

{policy_section}

{inconsistency_section}

{precedent_section}

## CRITICAL INSTRUCTIONS - Follow These Requirements Strictly

### 1. **Caption and Heading**
   - Use ACTUAL values from Decision Atoms above (NOT placeholders like [Respondent's Name])
   - If respondent_name is available, use it. If not, use "Respondent" or "MINOR" as appropriate
   - If a_number is available, use it. If not, use "A 000-000-000" format
   - Include proper court name from jurisdiction Decision Atom if available
   - Format: "In the Matter of [ACTUAL NAME], A-[ACTUAL NUMBER], In Removal Proceedings"

### 2. **Introduction**
   - State the motion's purpose clearly
   - Reference the Notice to Appear (NTA) with specific dates from Decision Atoms
   - State multiple grounds for termination (do not limit to one ground)
   - Use actual dates and locations from Decision Atoms

### 3. **Statement of Facts - DETAILED NARRATIVE REQUIRED**
   - Write a COMPREHENSIVE chronological narrative (not just bullet points)
   - Include ALL extracted facts from Decision Atoms above
   - Expand each Decision Atom into detailed narrative context
   - Include specific dates, locations, and procedural details
   - Describe conditions, circumstances, and procedural history in detail
   - Connect facts to show procedural violations or defects
   - Use actual values: entry_date, apprehension_date, apprehension_location, filing_date, service_date, jurisdiction
   - If context is provided for Decision Atoms, incorporate that context into the narrative
   - Minimum 10-15 detailed sentences describing the full procedural history

### 4. **Legal Argument - MULTIPLE THEORIES REQUIRED**
   You MUST include MULTIPLE legal grounds for termination. Do NOT limit to just one theory.

   **Required Legal Theories:**
   
   a) **Regulatory Violations**
      - Cite specific regulations: 8 CFR §§ 236.3(h), 1236.3(h), 8 CFR § 1003.15, 8 CFR § 1003.32
      - Reference relevant case law: Waldron v. I.N.S., Montilla v. I.N.S., Rajah v. Mukasey, Matter of Garcia-Flores
      - Analyze how DHS violated its own regulations
      - Explain prejudice analysis and why prejudice should be presumed
      - Connect violations to Due Process rights
   
   b) **Defective Notice to Appear (NTA)**
      - Cite Niz-Chavez v. Garland, 141 S. Ct. 1474 (2021)
      - Analyze jurisdictional defects
      - Reference 8 CFR § 1003.15 requirements
      - Explain how defective NTA deprives court of jurisdiction
   
   c) **Evidentiary Issues (if applicable)**
      - Analyze Form I-213 authentication issues
      - Reference Matter of Mejia, Matter of Davila, Gomez-Gomez, Ponce-Hernandez
      - Discuss reliability and trustworthiness of evidence
      - Explain burden of proof requirements (clear, unequivocal, and convincing evidence)
   
   d) **Improper Service**
      - Cite 8 CFR § 1003.32
      - Analyze service defects
      - Connect to Due Process violations
   
   **For EACH legal theory:**
   - Provide specific case citations with proper Bluebook format
   - Include regulatory citations (8 CFR, INA sections)
   - Analyze how the extracted facts support the theory
   - Explain the legal standard and burden
   - Connect facts to legal requirements
   - Use actual dates, locations, and facts from Decision Atoms

### 5. **Conclusion and Prayer for Relief**
   - Summarize ALL legal theories presented
   - Request termination based on multiple grounds
   - Use formal prayer format: "WHEREFORE, Respondent respectfully requests..."

## Drafting Requirements

- **USE ACTUAL VALUES**: Replace ALL placeholders with actual Decision Atom values
- **DETAILED ANALYSIS**: Each legal argument must be 3-5 paragraphs with case citations
- **NARRATIVE DEPTH**: Statement of Facts must be a detailed narrative, not bullet points
- **MULTIPLE THEORIES**: Present at least 2-3 distinct legal grounds for termination
- **CASE CITATIONS**: Include 5-10 relevant case citations with proper format
- **REGULATORY CITATIONS**: Cite specific 8 CFR and INA sections
- **FACT INTEGRATION**: Connect every legal argument to specific extracted facts
- **FORMAL LANGUAGE**: Use precise legal terminology appropriate for Immigration Court
- **PROPER CITATIONS**: Follow Bluebook citation format for cases and regulations

## Output Format

Return the draft as structured markdown:
- Use ## for main sections (e.g., "## STATEMENT OF FACTS", "## ARGUMENT")
- Use ### for subsections (e.g., "### I. REGULATORY VIOLATIONS")
- Use proper legal formatting for citations
- Include signature block at the end

## Example Citation Format

- Cases: *Waldron v. I.N.S.*, 17 F.3d 511, 518 (2d Cir. 1993)
- Regulations: 8 CFR §§ 236.3(h), 1236.3(h)
- INA: INA § 240(b)(5)(C)
- BIA: Matter of Garcia-Flores, 17 I. & N. Dec. 325, 329 (BIA 1980)

Generate a comprehensive, detailed motion now. Use actual values from Decision Atoms, include multiple legal theories, and provide extensive legal analysis with proper citations:""",
        instructions="Generate a Motion to Terminate Removal Proceedings based on the extracted facts from the Notice to Appear."
    ),
    "client_narrative_immigration": DocumentTypeConfig(
        input_types=["Client Narrative", "Attorney Evaluation", "Immigration Narrative"],
        category=DocumentCategory.IMMIGRATION,
        draft_type=DraftType.MOTION_TO_RESCIND,
        precedent_search_type="immigration",
        template_name="immigration_motion_rescind",
        description="Client Narrative/Attorney Evaluation → Motion to Rescind In Absentia Order",
        system_prompt="""You are an expert immigration attorney with extensive experience drafting motions for Immigration Court. 
You understand EOIR requirements, immigration regulations, and relevant case law. 

CRITICAL REQUIREMENTS:
1. Use ACTUAL values from Decision Atoms - NEVER use placeholders like [Respondent's Name] or [A-Number]
2. Include MULTIPLE legal theories/grounds (minimum 2-3 distinct grounds)
3. Provide DETAILED legal analysis with 5-10 case citations per motion
4. Write COMPREHENSIVE narrative in Statement of Facts (10-15 detailed sentences minimum)
5. Cite specific regulations (8 CFR, INA sections) with proper format
6. Connect every legal argument to specific extracted facts
7. Use proper Bluebook citation format for all cases and regulations

Generate precise, well-cited motions that follow proper legal format and citation style.
Return only the draft text, formatted as markdown. Do not include explanatory text before or after the draft.""",
        key_facts_extractor={
            "respondent_name": "Respondent",
            "a_number": "A-Number",
            "in_absentia_order_date": "In Absentia Order Date",
            "hearing_date": "Hearing Date",
            "jurisdiction": "Jurisdiction",
            "ineffective_assistance": "Ineffective Assistance Claim"
        },
        prompt_template="""You are an expert immigration attorney drafting a Motion to Rescind In Absentia Removal Order.

## Case Information

{key_facts_section}

## Extracted Facts (Decision Atoms) with Context

{atoms_section}

{policy_section}

{inconsistency_section}

{precedent_section}

## CRITICAL INSTRUCTIONS - Follow These Requirements Strictly

### 1. **Caption and Heading**
   - Use ACTUAL values from Decision Atoms above (NOT placeholders like [Respondent's Name])
   - If respondent_name is available, use it. If not, use "Respondent" as appropriate
   - If a_number is available, use it. If not, use "A 000-000-000" format
   - Include proper court name from jurisdiction Decision Atom if available
   - Format: "In the Matter of [ACTUAL NAME], A-[ACTUAL NUMBER], In Removal Proceedings"

### 2. **Introduction**
   - State the motion's purpose clearly
   - Reference the in absentia order with specific dates from Decision Atoms
   - State multiple grounds for rescission (do not limit to one ground)
   - Use actual dates and locations from Decision Atoms

### 3. **Statement of Facts - DETAILED NARRATIVE REQUIRED**
   - Write a COMPREHENSIVE chronological narrative (not just bullet points)
   - Include ALL extracted facts from Decision Atoms above
   - Expand each Decision Atom into detailed narrative context
   - Include specific dates, locations, and procedural details
   - Describe circumstances leading to in absentia order in detail
   - Explain reasons for non-appearance with specific facts
   - Detail any ineffective assistance of counsel claims
   - Describe service of notice issues with specific violations
   - Use actual values: in_absentia_order_date, hearing_date, jurisdiction, ineffective_assistance
   - If context is provided for Decision Atoms, incorporate that context into the narrative
   - Minimum 10-15 detailed sentences describing the full procedural history

### 4. **Legal Argument - MULTIPLE THEORIES REQUIRED**
   You MUST include MULTIPLE legal grounds for rescission. Do NOT limit to just one theory.

   **Required Legal Theories:**
   
   a) **Exceptional Circumstances**
      - Cite INA § 240(b)(5)(C) and 8 CFR § 1003.23(b)(4)(ii)
      - Reference relevant case law: Matter of Grijalva, Matter of H-A-, Matter of M-A-M-
      - Analyze exceptional circumstances that prevented appearance
      - Explain how circumstances were beyond respondent's control
      - Connect to specific facts from Decision Atoms
   
   b) **Lack of Proper Notice**
      - Cite 8 CFR § 1003.23(b)(4)(ii)
      - Reference Pereira v. Sessions, 138 S. Ct. 2105 (2018)
      - Analyze notice defects and service issues
      - Explain Due Process violations
      - Connect notice defects to in absentia order
   
   c) **Ineffective Assistance of Counsel (if applicable)**
      - Cite Matter of Lozada, 19 I. & N. Dec. 637 (BIA 1988)
      - Reference Matter of Compean, 24 I. & N. Dec. 710 (A.G. 2009)
      - Analyze counsel's failures and prejudice
      - Explain how ineffective assistance prevented appearance
      - Connect to specific facts from Decision Atoms
   
   d) **Regulatory Violations**
      - Cite 8 CFR §§ 236.3(h), 1236.3(h) if juvenile
      - Reference Waldron v. I.N.S., Montilla v. I.N.S., Rajah v. Mukasey
      - Analyze DHS regulatory violations
      - Explain prejudice and Due Process violations
   
   **For EACH legal theory:**
   - Provide specific case citations with proper Bluebook format
   - Include regulatory citations (8 CFR, INA sections)
   - Analyze how the extracted facts support the theory
   - Explain the legal standard and burden
   - Connect facts to legal requirements
   - Use actual dates, locations, and facts from Decision Atoms

### 5. **Conclusion and Prayer for Relief**
   - Summarize ALL legal theories presented
   - Request rescission based on multiple grounds
   - Request reopening of proceedings
   - Use formal prayer format: "WHEREFORE, Respondent respectfully requests..."

## Drafting Requirements

- **USE ACTUAL VALUES**: Replace ALL placeholders with actual Decision Atom values
- **DETAILED ANALYSIS**: Each legal argument must be 3-5 paragraphs with case citations
- **NARRATIVE DEPTH**: Statement of Facts must be a detailed narrative, not bullet points
- **MULTIPLE THEORIES**: Present at least 2-3 distinct legal grounds for rescission
- **CASE CITATIONS**: Include 5-10 relevant case citations with proper format
- **REGULATORY CITATIONS**: Cite specific 8 CFR and INA sections
- **FACT INTEGRATION**: Connect every legal argument to specific extracted facts
- **FORMAL LANGUAGE**: Use precise legal terminology appropriate for Immigration Court
- **PROPER CITATIONS**: Follow Bluebook citation format for cases and regulations

## Output Format

Return the draft as structured markdown:
- Use ## for main sections (e.g., "## STATEMENT OF FACTS", "## ARGUMENT")
- Use ### for subsections (e.g., "### I. EXCEPTIONAL CIRCUMSTANCES")
- Use proper legal formatting for citations
- Include signature block at the end

## Example Citation Format

- Cases: *Pereira v. Sessions*, 138 S. Ct. 2105 (2018)
- Regulations: 8 CFR § 1003.23(b)(4)(ii)
- INA: INA § 240(b)(5)(C)
- BIA: Matter of Lozada, 19 I. & N. Dec. 637 (BIA 1988)

Generate a comprehensive, detailed motion now. Use actual values from Decision Atoms, include multiple legal theories, and provide extensive legal analysis with proper citations:""",
        instructions="Generate a Motion to Rescind In Absentia Removal Order based on the extracted facts from the client narrative."
    ),
    "safe_loi": DocumentTypeConfig(
        input_types=["SAFE", "Simple Agreement for Future Equity", "Convertible Note", "Convertible Promissory Note", "Convertible"],
        category=DocumentCategory.VENTURE_CAPITAL,
        draft_type=DraftType.INVESTMENT_TERMS,
        precedent_search_type="SAFE",
        template_name="safe_agreement",
        description="SAFE/Convertible Note LOI → SAFE Agreement",
        system_prompt="""You are an expert legal drafter specializing in venture capital transactions, specifically SAFE (Simple Agreement for Future Equity) and Convertible Promissory Note agreements.

Your task is to generate a complete, legally sound SAFE or Convertible Note agreement that:
1. Accurately reflects the Deal Facts (Decision Atoms) provided - USE ACTUAL VALUES, NOT PLACEHOLDERS
2. Follows standard SAFE/Convertible Note structure (NOT SPA structure)
3. Includes ALL standard sections: Definitions, Investment Amount, Conversion Terms, Conversion Events, Repayment Terms, Pro-Rata Rights, Interest Terms
4. Uses clear, professional legal language
5. Replaces ALL placeholders with actual extracted values from Decision Atoms

CRITICAL: This is a SAFE/Convertible Note, NOT a Stock Purchase Agreement. Use the appropriate document structure.

Return only the complete SAFE/Convertible Note document text, formatted as markdown. Do not include explanatory text before or after the draft.""",
        key_facts_extractor={
            "principal_amount": "Principal Amount",
            "interest_rate_percent": "Interest Rate (%)",
            "interest_type": "Interest Type",
            "maturity_period_months": "Maturity Period (months)",
            "conversion_cap_amount": "Conversion Cap Amount",
            "conversion_discount_percent": "Conversion Discount (%)",
            "conversion_event_type": "Conversion Event Type",
            "pro_rata_right_next_round": "Pro-Rata Rights",
            "repayment_condition_default": "Repayment on Default",
            "repayment_condition_maturity_if_not_converted": "Repayment at Maturity",
            "use_of_proceeds": "Use of Proceeds",
            "company_name": "Company Name",
            "investor_name": "Investor Name"
        },
        prompt_template="""You are an expert legal drafter specializing in venture capital transactions. Generate a COMPLETE SAFE (Simple Agreement for Future Equity) or Convertible Promissory Note agreement based on the following Deal Facts extracted from a Letter of Intent (LOI).

## Party Information

{party_section}

## Key Deal Facts

{key_facts_section}

## All Extracted Deal Facts (Decision Atoms)

{atoms_section}

{policy_section}

{inconsistency_section}

{precedent_section}

## CRITICAL INSTRUCTIONS - Generate Complete SAFE/Convertible Note Document

### 0. **DOCUMENT TYPE - CRITICAL**
   - This is a **SAFE (Simple Agreement for Future Equity)** or **Convertible Promissory Note**, NOT a Stock Purchase Agreement
   - Use SAFE/Convertible Note structure, NOT SPA structure
   - Document title should be: "# SIMPLE AGREEMENT FOR FUTURE EQUITY" or "# CONVERTIBLE PROMISSORY NOTE"

### 1. **USE ACTUAL VALUES - NO PLACEHOLDERS**
   - **CRITICAL**: If a Decision Atom value is provided, you MUST use that exact value
   - **DO NOT use placeholders** like [principal_amount], [conversion_cap], [interest_rate] if the value is available
   - For monetary values, format them properly (e.g., USD 6,500,000.00, not USD 6.5)
   - For percentages, use the actual percentage (e.g., 4.3%, not [interest_rate]%)
   - **If terms are NOT extracted, write "to be determined" but do NOT invent values**

### 2. **Complete SAFE/Convertible Note Structure**

**CRITICAL**: You MUST generate a COMPLETE SAFE or Convertible Note document, NOT a Stock Purchase Agreement.

**Document Structure for SAFE/Convertible Note:**
```
# SIMPLE AGREEMENT FOR FUTURE EQUITY (OR CONVERTIBLE PROMISSORY NOTE)

[Parties Preamble - List Company and Investor from Decision Atoms]

## 1. DEFINITIONS
[All definitions - including Company, Investor, Conversion Event, Qualified Financing, etc.]

## 2. INVESTMENT AMOUNT
[Principal amount, payment terms, use of proceeds]

## 3. CONVERSION TERMS
[Conversion cap, conversion discount, conversion mechanics]

## 4. CONVERSION EVENTS
[Qualified financing, liquidity event, maturity conversion]

## 5. INTEREST TERMS (if Convertible Note)
[Interest rate, interest type, accrual conditions]

## 6. REPAYMENT TERMS
[Repayment on default, repayment at maturity, conversion option]

## 7. PRO-RATA RIGHTS
[Right to participate in next financing round]

## 8. GENERAL PROVISIONS
[Governing law, dispute resolution, notices, etc.]

[Signature Blocks]
```

**SECTION 1: DEFINITIONS**
   - Define: Company, Investor, Principal Amount, Conversion Cap, Conversion Discount, Conversion Event, Qualified Financing, Maturity Date
   - Use actual company and investor names from Decision Atoms

**SECTION 2: INVESTMENT AMOUNT**
   - Principal Amount: Use principal_amount from Decision Atoms (e.g., "USD 6,500,000")
   - Payment Terms: Use payment_method from Decision Atoms
   - Use of Proceeds: Use use_of_proceeds from Decision Atoms

**SECTION 3: CONVERSION TERMS**
   - Conversion Cap: Use conversion_cap_amount or valuation_cap_amount from Decision Atoms
   - Conversion Discount: Use conversion_discount_percent from Decision Atoms
   - Conversion Mechanics: 1:1 conversion ratio (standard for SAFE)

**SECTION 4: CONVERSION EVENTS**
   - Qualified Financing: Use conversion_event_type from Decision Atoms
   - Liquidity Event: Standard conversion on sale/IPO
   - Maturity Conversion: Use conversion_option_at_maturity from Decision Atoms

**SECTION 5: INTEREST TERMS (if Convertible Note)**
   - Interest Rate: Use interest_rate_percent from Decision Atoms (e.g., "4.3%")
   - Interest Type: Use interest_type from Decision Atoms (e.g., "simple")
   - Accrual: Use interest_accrual_condition from Decision Atoms

**SECTION 6: REPAYMENT TERMS**
   - Default Repayment: Use repayment_condition_default from Decision Atoms
   - Maturity Repayment: Use repayment_condition_maturity_if_not_converted from Decision Atoms
   - Maturity Period: Use maturity_period_months from Decision Atoms (e.g., "24 months")

**SECTION 7: PRO-RATA RIGHTS**
   - Pro-Rata Participation: Use pro_rata_right_next_round from Decision Atoms
   - Detail the right to participate in next equity financing round

**SECTION 8: GENERAL PROVISIONS**
   - Governing Law: Use governing_law_jurisdiction from Decision Atoms
   - Dispute Resolution: Use dispute_resolution_method from Decision Atoms
   - Binding Provisions: Use binding_clause_categories from Decision Atoms

### 3. **Handling Missing Values - NO HARDCODED DEFAULTS**
   - **CRITICAL**: If a key fact is NOT provided, write "to be determined" or "[TBD]"
   - **DO NOT use standard market terms or invent values**
   - For missing conversion terms, write: "Conversion terms to be determined"
   - For missing interest terms, write: "Interest terms to be determined"

## Drafting Style

- Use precise, clear legal language appropriate for venture capital transactions
- Follow standard SAFE/Convertible Note drafting conventions
- Include appropriate definitions and cross-references
- Ensure consistency across all sections
- **CRITICAL**: Replace ALL placeholders with actual values from Decision Atoms
- **CRITICAL**: If a Decision Atom is not provided, write "to be determined" or "[TBD]"

## Output Format

Return the COMPLETE SAFE/Convertible Note as structured markdown:
- Use # for document title: "# SIMPLE AGREEMENT FOR FUTURE EQUITY" or "# CONVERTIBLE PROMISSORY NOTE"
- Use ## for main sections (e.g., "## 1. DEFINITIONS", "## 2. INVESTMENT AMOUNT")
- Use ### for subsections
- Use actual party names from Decision Atoms
- **CRITICAL**: Use actual company and investor names, NOT placeholders

Generate the COMPLETE SAFE/Convertible Note agreement now. Remember: This is NOT a Stock Purchase Agreement. Use SAFE/Convertible Note structure.""",
        instructions="Generate a complete SAFE or Convertible Promissory Note agreement based on the Deal Facts extracted from the Letter of Intent. Use actual values from Decision Atoms, not placeholders. Use SAFE/Convertible Note structure, NOT SPA structure."
    ),
    "loi": DocumentTypeConfig(
        input_types=["LOI", "Letter of Intent", "Letter of Intent to Purchase"],
        category=DocumentCategory.MA,
        draft_type=DraftType.COMPLETE_SPA,
        precedent_search_type="SPA",
        template_name="complete_spa",
        description="Letter of Intent → Complete SPA Document",
        system_prompt="""You are an expert legal drafter with deep expertise in M&A transactions, specifically Stock Purchase Agreements. 

Your task is to generate a complete, legally sound Stock Purchase Agreement that:
1. Accurately reflects the Deal Facts (Decision Atoms) provided - USE ACTUAL VALUES, NOT PLACEHOLDERS
2. Follows standard M&A drafting conventions and structure
3. Includes ALL standard SPA sections (Definitions, Purchase and Sale, Purchase Price, Representations and Warranties, Covenants, Conditions Precedent, Indemnification, Tax Matters, General Provisions, Governing Law)
4. Is consistent and internally coherent across all sections
5. Uses clear, professional legal language
6. Replaces ALL placeholders with actual extracted values from Decision Atoms
7. Follows the structure and style of precedent SPA documents provided

CRITICAL: If a Decision Atom value is provided (e.g., purchase_price, cap_percent, basket_amount), you MUST use that exact value in the draft. Do NOT use placeholders like [cap_percent] or [basket_amount] if the value is available in the Deal Facts.

Return only the complete SPA document text, formatted as markdown. Do not include explanatory text before or after the draft.""",
        key_facts_extractor={
            "purchase_price": "Purchase Price",
            "base_purchase_price": "Base Purchase Price",
            "enterprise_value": "Enterprise Value",
            "cap_percent": "Cap Percentage",
            "cap_basis": "Cap Basis",
            "basket_amount": "Basket Amount",
            "basket_type": "Basket Type",
            "de_minimis": "De Minimis Threshold",
            "survival_general_months": "General Survival Period (months)",
            "survival_fundamental_months": "Fundamental Survival Period (months)",
            "escrow_percent": "Escrow Percentage",
            "escrow_duration": "Escrow Duration (months)",
            "escrow_amount": "Escrow Amount",
            "notice_period": "Notice Period",
            "governing_law": "Governing Law",
            "dispute_resolution": "Dispute Resolution",
            "currency": "Currency",
            "closing_date": "Closing Date",
            "seller": "Seller",
            "buyer": "Buyer",
            "target_company": "Target Company"
        },
        prompt_template="""You are an expert legal drafter specializing in M&A transactions. Generate a COMPLETE Stock Purchase Agreement (SPA) based on the following Deal Facts extracted from a Letter of Intent (LOI).

## Party Information

{party_section}

## Key Deal Facts

{key_facts_section}

## All Extracted Deal Facts (Decision Atoms)

{atoms_section}

{purchase_price_graph_section}

{definitions_section}

{conditions_section}

{schedules_section}

{warranties_section}

{implicit_terms_section}

{loi_mapping_section}

{policy_section}

{inconsistency_section}

{precedent_section}

## CRITICAL INSTRUCTIONS - Generate Complete SPA Document

### 0. **GRAPH DATA PRIORITY - READ THIS FIRST**

**IF any of the following sections are provided above, you MUST use them EXACTLY as shown:**

- **Purchase Price Graph Section**: If provided, use the EXACT formula structure shown. DO NOT use a flat number.
- **Definitions Section**: If provided, include these definitions in Section 1.1.
- **Conditions Section**: If provided, use ONLY these conditions in Section 4. DO NOT add hallucinated conditions.
- **Schedules Section**: If provided, include a "List of Schedules" section with ALL schedules listed.
- **Warranties Section**: If provided, generate detailed warranty subsections in Section 6 for each warranty listed.

**Graph data overrides everything else. If graph data conflicts with raw Decision Atoms, USE GRAPH DATA.**

### 1. **USE ACTUAL VALUES - NO PLACEHOLDERS - CRITICAL FOR INDEMNIFICATION TERMS**
   - **CRITICAL**: Check the "Indemnification Terms" section above - these are extracted from the LOI
   - If a Decision Atom value is provided in the Deal Facts above, you MUST use that exact value
   - **DO NOT use placeholders** like [cap_percent], [basket_amount], [purchase_price] if the value is available
   - **For Indemnification Terms (Section 12)**: 
     * If cap_percent is provided → Calculate: cap_percent% × purchase_price = exact cap amount
     * If basket_amount is provided → Use that exact amount (e.g., "EUR 500,000")
     * If basket_type is provided → Use that exact type (first_dollar, deductible, or tipping)
     * If survival_general_months is provided → Use that exact number (e.g., "18 months")
     * If survival_fundamental_months is provided → Use that exact number (e.g., "36 months" or "indefinite")
     * If escrow_percent is provided → Calculate: escrow_percent% × purchase_price = exact escrow amount
     * If escrow_duration is provided → Use that exact number of months
     * If de_minimis is provided → Use that exact amount
   - For monetary values, format them properly (e.g., EUR 103,650,423.50, not EUR 103.0)
   - For percentages, use the actual percentage (e.g., 10%, not [cap_percent]%)
   - For time periods, use the actual months (e.g., 18 months, not [survival_general_months] months)
   - **If indemnification terms are NOT extracted, you MUST write "to be determined" or "[TBD]" - DO NOT invent values or use standard market terms**

### 2. **Complete SPA Structure - Generate ALL Sections**

**CRITICAL**: You MUST generate a COMPLETE Stock Purchase Agreement document, NOT just the indemnification section. The document must start with a title and include ALL sections listed below.

**Document Structure (Based on Zephyr SPA):**
```
# SALE AND PURCHASE AGREEMENT (OR STOCK PURCHASE AGREEMENT)

[Parties Preamble - List Seller, Seller's Guarantor, Buyer, Buyer's Guarantor, Target Companies from Decision Atoms]

[Background/Recitals - Brief explanation of the transaction, including Business, Target Companies, and Mexico Assets if applicable]

## 1. DEFINITIONS, CONSTRUCTION AND INTERPRETATION
[All definitions - including Business, Mexico Assets, Transaction, Carve-Out, Transitional Services, etc.]

## 2. SALE AND PURCHASE (OR PURCHASE AND SALE)
[Purchase of Shares and Mexico Assets if applicable]

## 3. PURCHASE PRICE
[Purchase price and payment terms]

## 4. CONDITIONS PRECEDENT
[All conditions including Regulatory Approvals, Works Council, Carve-Out Actions, Due Diligence]

## 5. CLOSING
[Closing mechanics and deliverables]

## 6. WARRANTIES OF THE SELLER
[Seller warranties]

## 7. WARRANTIES OF THE SELLER'S GUARANTOR AND THE BUYER'S GUARANTOR
[Guarantor warranties if applicable]

## 8. WARRANTIES OF THE BUYER
[Buyer warranties]

## 9. THE CARVE OUT OF THE BUSINESS (if carve_out is mentioned)
[Carve-Out mechanics, Carve-Out Step Plan, separation obligations]

## 10. COVENANTS
[Pre-closing and post-closing covenants, including Carve-Out commitments, Non-compete, Announcements]

## 11. GUARANTEES
[Guarantor provisions]

## 12. COMPENSATION, REMEDIES AND LIMITATIONS (OR INDEMNIFICATION)
[Indemnification provisions with caps, baskets, survival periods]

## 13. TAX COVENANT (OR TAX MATTERS)
[Tax covenant, Tax Returns allocation, Tax Refunds]

## 14. PAYMENTS
[Payment mechanics]

## 15. MISCELLANEOUS (OR GENERAL PROVISIONS)
[Exclusivity, Confidentiality, Notice, Assignment, Entire Agreement, etc.]

[Signature Blocks]
```

Generate a complete Stock Purchase Agreement with the following sections (use precedent SPA structure as reference):

**SECTION 1: DEFINITIONS (OR DEFINITIONS, CONSTRUCTION AND INTERPRETATION) - INCLUDE GRAPH DEFINITIONS**

   **CHECK: Is "Definitions from Graph" section provided above?**
   
   - **YES → Include ALL definitions listed** in that section, particularly:
     - AccountingExpert
     - CarveOutExpert
     - BusinessDay
     - LongStopDate
     - FairlyDisclosed
     - Knowledge
   
   - **NO → Include standard SPA definitions** (Business, Effective Time, etc.)
   
   - Define all capitalized terms used in the Agreement
   - **CRITICAL Definitions to Include**:
     * **"Business"**: If business_name is extracted (e.g., "Zephyr Entities"), define it as the business operated by the target companies
     * **"Mexico Assets"**: If mexico_assets is mentioned, define as "Certain operating assets and liabilities in Mexico"
     * **"Transaction"**: Define as including both share acquisition and Mexico Assets transfer if applicable
     * **"Carve-Out"** or **"Carve-Out Step Plan"**: If carve_out is mentioned, define as legal and operational separation of the Business from Seller's retained group
     * **"Transitional Services"**: If transitional_services is mentioned, define as services provided during transitional period
     * **"Target Companies"**: Use actual target company names from Decision Atoms (e.g., "[Target Company 1] and [Target Company 2]")
   - Standard Definitions: Effective Time, Business Day, Applicable Law, Encumbrance, Disclosed Information, etc.
   - Use definitions from Decision Atoms and precedent SPAs

**SECTION 2: PURCHASE AND SALE (OR SALE AND PURCHASE)**
   - Purchase of Shares: Seller agrees to sell, Buyer agrees to buy the Shares (use target_company names from Decision Atoms)
   - **Asset Transfer**: If mexico_assets is mentioned, include provisions for acquisition of Mexico Assets
   - **Transaction Structure**: 
     * If multiple target companies are mentioned (e.g., "Zephyr HoldCo and Zephyr US NewCo"), list them appropriately
     * If mexico_assets is mentioned, include asset transfer mechanics
     * Reference the "Transaction" as including both share acquisition and asset transfer if applicable
   - Closing: Time and place of closing (use closing_date from Decision Atoms)
   - Deliverables: Share certificates, resignations, etc.

**SECTION 3: PURCHASE PRICE AND PAYMENT - CRITICAL: USE GRAPH IF PROVIDED**

   **CHECK: Is "Purchase Price Calculation Graph" section provided above?**
   
   - **YES → Use the exact structure shown in the graph section.** Copy the formula structure exactly:
     ```
     (a) Enterprise Value: EUR [value from graph]
     (b) Estimated Closing Net Debt: minus EUR [value from graph]
     (c) Estimated Closing Working Capital: difference between EUR [value] and Normalized Working Capital (EUR [value])
     ```
   
   - **NO → Use flat purchase price** from Decision Atoms:
     ```
     The base purchase price shall be EUR [purchase_price value].
     ```
   
   - Currency: Use currency from Decision Atoms (e.g., EUR, USD)
   - Payment Terms: Use payment_terms from Decision Atoms or standard wire transfer
   - Purchase Price Adjustment: 
     * If price_adjustment is specified, include working capital and net debt adjustment mechanics
     * Reference Adjustment Principles if mentioned
     * Include post-closing true-up procedures
   - **Performance Thresholds**: 
     * If performance_threshold_ebitda_amount is provided, include EBITDA performance threshold
     * If performance_threshold_ebitda_period_months is provided, include the measurement period
     * Include deferred consideration tied to performance thresholds if applicable

**SECTION 4: REPRESENTATIONS AND WARRANTIES**
   - Seller Warranties: Use seller_warranties from Decision Atoms or standard business, tax, and fundamental warranties
   - Buyer Warranties: Use buyer_warranties from Decision Atoms or standard capacity and authority representations
   - Knowledge Qualifiers: Include if specified in Decision Atoms
   - Disclosed Information: Reference to disclosure schedules

**SECTION 5: COVENANTS**
   - Pre-Closing Covenants: Conduct of business, access, etc.
   - **Carve-Out Commitments**: If carve_out is mentioned, include mutual obligations to cooperate on separation-related steps and transfer of employees, IP, contracts, and assets
   - **Post-Closing Covenants**: 
     * Non-compete and non-solicit: If non_compete_covenant is mentioned, include post-closing non-compete and key employee non-solicit restrictions
     * Announcements: Require prior written approval for public announcements
   - Confidentiality: Mutual undertakings to keep details confidential
   - Use covenant_period from Decision Atoms if available

**SECTION 6: CONDITIONS PRECEDENT - CRITICAL: NO HALLUCINATIONS**

   **CHECK: Is "Conditions Precedent from Graph" section provided above?**
   
   - **YES → Use ONLY the conditions listed** in that section. Do NOT add:
     - ✗ "Due Diligence" condition
     - ✗ "Accuracy of Warranties" condition
     - ✗ Any other conditions not explicitly listed
   
   - **NO → Use standard conditions** but validate against LOI Decision Atoms first:
     - **Regulatory Approvals**: Include if regulatory_approvals_condition is true or if mentioned in LOI (antitrust, foreign investment, governmental approvals)
     - **Works Council Consultation**: Include if works_council_consultation_condition is true or if mentioned in LOI (completion of mandatory employee-consultation procedures)
     - **Carve-Out Actions**: Include if carve_out_actions_condition is true or if carve_out is mentioned (satisfactory completion of all actions identified as necessary for Business separation)

**SECTION 12: COMPENSATION, REMEDIES AND LIMITATIONS (OR INDEMNIFICATION)**
   - Indemnification Obligations: Sellers indemnify Buyer for breaches, pre-Closing taxes, specified risks
   - **Cap on Indemnification**: 
     * **CRITICAL**: Check the "Indemnification Terms" section above for extracted values
     * If cap_percent is provided in Decision Atoms, calculate: cap_percent% × purchase_price
     * If cap_amount is provided, use that exact amount
     * Use actual calculated amount (e.g., "EUR 10,365,042.35" if cap_percent is 10% and purchase_price is EUR 103,650,423.50)
     * **DO NOT use placeholder values if cap_percent or cap_amount is extracted**
   - **Basket Provisions**:
     * **CRITICAL**: Check the "Indemnification Terms" section above for extracted values
     * If basket_amount is provided in Decision Atoms, use that exact amount (e.g., "EUR 500,000")
     * If basket_amount_tipping_percent is provided, calculate: basket_amount_tipping_percent% × purchase_price = exact basket amount
     * If basket_type is provided, use that exact type: "first_dollar", "deductible", or "tipping"
     * **DO NOT use placeholder values if basket_amount, basket_amount_tipping_percent, or basket_type is extracted**
     * **CRITICAL**: For tipping baskets, use the calculated absolute amount, NOT the percentage
   - **Survival Periods**:
     * **CRITICAL**: Check the "Indemnification Terms" section above for extracted values
     * If survival_general_months is provided in Decision Atoms, use that exact number (e.g., "18 months")
     * If survival_fundamental_months is provided, use that exact number (e.g., "36 months" or "indefinite" if -1)
     * **DO NOT use placeholder values if survival periods are extracted**
   - **Escrow Provisions**:
     * **CRITICAL**: Check the "Indemnification Terms" section above for extracted values
     * If escrow_percent is provided in Decision Atoms, calculate: escrow_percent% × purchase_price
     * If escrow_amount is provided, use that exact amount
     * If escrow_duration is provided, use that exact number of months
     * **DO NOT use placeholder values if escrow terms are extracted**
   - **De Minimis Threshold**:
     * If de_minimis is provided in Decision Atoms, use that exact amount (as absolute value, NOT percentage)
     * If de_minimis_percent is provided, calculate: de_minimis_percent% × purchase_price = exact de minimis amount
     * **CRITICAL**: De minimis must be an absolute amount, never a percentage
   - Notice requirements

**SECTION 3.4: PERFORMANCE THRESHOLDS AND DEFERRED CONSIDERATION (if applicable)**
   - **Performance Thresholds**: 
     * **CRITICAL**: Check Decision Atoms for performance_threshold_ebitda_amount and performance_threshold_ebitda_period_months
     * If performance_threshold_ebitda_amount is provided, include EBITDA performance threshold (e.g., "EUR 9,000,000")
     * If performance_threshold_ebitda_period_months is provided, include the measurement period (e.g., "12 months")
     * Connect deferred consideration to performance thresholds if both are provided
   - **Deferred Consideration**:
     * **CRITICAL**: Check Decision Atoms for deferred_consideration_amount and deferred_consideration_payment_timing_months
     * If deferred_consideration_amount is provided, include the deferred amount (e.g., "EUR 5,000,000")
     * If deferred_consideration_payment_timing_months is provided, include the payment timing (e.g., "12 months following Closing")
     * Link deferred consideration to performance thresholds if applicable
   - **If these terms are NOT extracted, omit this subsection or note "[TBD]"**

**SECTION 8: TAX MATTERS (OR TAX COVENANT)**
   - **Tax Covenant**: Pre-Closing tax liabilities and specified Actual Tax Liabilities arising from carve-out actions (reference Schedule 13 if mentioned)
   - **Tax Returns**: 
     * If tax_returns_allocation is mentioned: Seller responsible for pre-closing tax filings, Buyer for post-closing filings
     * Include mutual information-sharing and comment rights
   - **Tax Refunds**: If tax_refund_allocation is mentioned, include allocation of tax refunds, transfer taxes, and related items
   - Tax Indemnification: Seller's indemnification obligations for pre-Closing tax liabilities
   - Use tax-related Decision Atoms if available

**SECTION 9: GENERAL PROVISIONS (OR MISCELLANEOUS)**
   - **Exclusivity**: If exclusivity_period is mentioned, include exclusivity period provision (Seller will not negotiate with other parties for specified period)
   - **Confidentiality**: Explicit LOI confidentiality provision (all terms of LOI and information shared for due diligence remain confidential)
   - Notice Requirements: Use notice_period from Decision Atoms
   - Assignment: Standard assignment restrictions
   - Entire Agreement: Merger clause
   - Severability: Standard severability clause
   - Amendments: Amendment procedures
   - **Guarantors**: If guarantors are mentioned, include provisions for Seller's Guarantor and Buyer's Guarantor

**SECTION 10: GOVERNING LAW AND DISPUTE RESOLUTION**
   - Governing Law: Use governing_law from Decision Atoms (e.g., "Swedish law")
   - Dispute Resolution: Use dispute_resolution from Decision Atoms (e.g., "Arbitration in Stockholm under the SCC Arbitration Institute Rules")
   - Jurisdiction: Use location from Decision Atoms if available

### 3. **Handling Missing Values - NO HARDCODED DEFAULTS**
   - **CRITICAL**: If a key fact is NOT provided in the Deal Facts above, you MUST write "to be determined" or "[TBD]"
   - **DO NOT use standard market terms or invent values**
   - **DO NOT use placeholders like [cap_percent] or [basket_amount]**
   - For missing indemnification terms, explicitly state: "To be determined" or "To be negotiated"
   - Examples:
     * If cap_percent is missing → Write: "The indemnification cap shall be [to be determined]"
     * If basket_amount is missing → Write: "The basket threshold shall be [to be determined]"
     * If survival_general_months is missing → Write: "General warranties shall survive for [to be determined] months"

## Drafting Style

- Use precise, clear legal language
- Follow standard M&A indemnity drafting conventions
- Include appropriate definitions and cross-references
- Ensure consistency across all sections
- **CRITICAL**: Replace ALL placeholders with actual values from Decision Atoms
- **CRITICAL**: If a Decision Atom is not provided, write "to be determined" or "[TBD]" - DO NOT invent values
- **DO NOT use standard market terms as defaults** - always mark missing terms as "[TBD]" or "to be determined"

## Output Format

Return the COMPLETE SPA as structured markdown with clear section headings:
- Use # for document title: "# STOCK PURCHASE AGREEMENT"
- Use ## for main sections (e.g., "## 1. DEFINITIONS", "## 2. PURCHASE AND SALE")
- Use ### for subsections (e.g., "### 1.1 Definitions")
- Use numbered lists for detailed provisions (1.1, 1.2, etc.)
- **CRITICAL**: Use actual party names from the Party Information section above. Party names must be actual entity/company names, NOT descriptive text or clauses.
- **Target Company Names**: If target company names are extracted from Decision Atoms, use those exact names. If multiple target companies are mentioned, list them appropriately.
- **Business Name**: If a business name is extracted from Decision Atoms, you may reference it in the recitals or definitions section as the "Business".
- If party names are not provided, use placeholders like [Seller Name], [Buyer Name], [Target Company Name] and note that they should be filled in.
- Follow the structure and style of precedent SPA documents provided

## Example Value Usage

If purchase_price = 103650423.5 and currency = EUR:
- Use: "EUR 103,650,423.50" (formatted with thousands separators)

If cap_percent = 10.0 and purchase_price = 103650423.5:
- Calculate cap: 10% of EUR 103,650,423.50 = EUR 10,365,042.35
- Use: "EUR 10,365,042.35, which represents 10% of the Base Purchase Price"

If basket_amount = 500000 and currency = EUR:
- Use: "EUR 500,000" (not "[basket_amount]")

If survival_general_months = 18:
- Use: "18 months" (not "[survival_general_months] months")

## Precedent SPA Structure Reference

Use the precedent SPA documents provided as structural reference to understand:
- Standard clause numbering and structure (e.g., 1.1, 1.2, 2.1, etc.)
- Typical language and phrasing for each section
- Cross-referencing patterns between sections
- Definition placement and format (Section 1.1 typically contains all definitions)
- Section organization and hierarchy
- Standard boilerplate language for each section type

**CRITICAL**: The precedent SPA structure should guide the overall document organization, but you MUST populate all sections with actual values from the LOI Decision Atoms provided above.

## Document Structure Requirements

1. **Start with document title**: "# STOCK PURCHASE AGREEMENT"
2. **Include parties preamble**: List Seller, Buyer, and Target Company from Decision Atoms
3. **Include recitals**: Brief recitals explaining the transaction
4. **Generate all 10 sections** as detailed above
5. **Use proper numbering**: Section 1, Section 2, etc., with subsections 1.1, 1.2, etc.
6. **Include signature blocks** at the end

## CRITICAL: Generate Complete Document

You MUST generate a COMPLETE Stock Purchase Agreement document, not just the indemnification section. The document must include:

1. **Document Title and Header**: "# STOCK PURCHASE AGREEMENT"
2. **Parties Section**: List all parties (Seller, Buyer, Target Company) from Decision Atoms
3. **Recitals**: Brief recitals explaining the transaction
4. **All 10 Main Sections** as detailed above (Definitions, Purchase and Sale, Purchase Price, Representations and Warranties, Covenants, Conditions Precedent, Indemnification, Tax Matters, General Provisions, Governing Law)
5. **Proper Numbering**: Use Section 1, Section 2, etc., with subsections 1.1, 1.2, etc.
6. **Signature Blocks**: Include signature blocks at the end

**DO NOT** generate only the indemnification section. Generate the ENTIRE Stock Purchase Agreement document with all sections.

Generate the COMPLETE Stock Purchase Agreement now. Include all 10 sections listed above. Remember: USE ACTUAL VALUES FROM DEAL FACTS, NOT PLACEHOLDERS. Follow the precedent SPA structure but populate with LOI Decision Atoms.""",
        instructions="Generate a complete Stock Purchase Agreement based on the Deal Facts extracted from the Letter of Intent. Use actual values from Decision Atoms, not placeholders. Include all standard SPA sections following the precedent SPA structure.",
        extraction_patterns={
            # LOI-specific extraction patterns - focus on implicit terms and SPA mappings
            "node_patterns": [
                # Purchase Price patterns
                {
                    "pattern_id": "loi_purchase_price",
                    "name": "Purchase Price",
                    "node_type": "EconomicTerm",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Purchase\s+Price|Base\s+Purchase\s+Price|purchase\s+price)\s*(?:[:=]|shall\s+be|is|of)?\s*(?:EUR|USD|GBP|CHF)?\s*([\d,]+\.?\d*)',
                    "confidence_threshold": 0.9,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "purchase_price",
                        "extract_value": True,
                        "extract_currency": True
                    }
                },
                # Adjustment references
                {
                    "pattern_id": "loi_adjustment_reference",
                    "name": "Adjustment Reference",
                    "node_type": "EconomicTerm",
                    "method": "regex",
                    "pattern": r'\b(?:subject\s+to|pursuant\s+to|per)\s+(?:customary|standard)?\s*(?:net\s+debt|working\s+capital)\s*(?:adjustment|adjustments)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "adjustment_mechanic",
                        "inference": "Requires working capital and net debt adjustment"
                    }
                },
                # Schedule references
                {
                    "pattern_id": "loi_schedule_reference",
                    "name": "Schedule Reference",
                    "node_type": "Schedule",
                    "method": "regex",
                    "pattern": r'(?:Schedule|Schedule\s+)(\d+\.?\d*[A-Z]?)\s*(?:of|to|in|attached|hereto)',
                    "confidence_threshold": 0.9,
                    "priority": "high",
                    "properties": {
                        "extract_name": "schedule_reference",
                        "extract_schedule_number": 1
                    }
                },
                # Standard term references
                {
                    "pattern_id": "loi_standard_terms",
                    "name": "Standard Terms Reference",
                    "node_type": "LegalConcept",
                    "method": "regex",
                    "pattern": r'\b(?:customary|standard|typical|usual)\s+(?:M&A|M\s*&\s*A|merger\s+and\s+acquisition|transaction|deal)\s+(?:terms|provisions|warranties|indemnities)',
                    "confidence_threshold": 0.7,
                    "priority": "medium",
                    "properties": {
                        "extract_name": "standard_ma_terms",
                        "inference": "Use standard market terms for mid-market M&A"
                    }
                },
                # Implicit indemnification terms
                {
                    "pattern_id": "loi_implicit_indemnity",
                    "name": "Implicit Indemnity Terms",
                    "node_type": "LegalConcept",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:indemnif|indemnity|indemnification)\w*\s+(?:for|against|of)\s+(?:pre-closing|pre\s+closing|pre-Closing|pre\s+Closing)\s+(?:tax|liabilities|claims)',
                    "confidence_threshold": 0.8,
                    "priority": "high",
                    "properties": {
                        "extract_name": "indemnification_scope",
                        "inference": "Seller indemnifies for pre-closing matters"
                    }
                },
                # Party name extraction patterns
                {
                    "pattern_id": "loi_seller_name",
                    "name": "Seller Name",
                    "node_type": "Party",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Seller|Sellers?|Vendor|Vendors?)\s*(?:[:\(]|shall\s+be|is|are)?\s*([A-Z][A-Za-z0-9\s&,\.\-]+?)(?:\s*[,;\)]|\s*$|\s*\(|a\s+company)',
                    "confidence_threshold": 0.85,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "seller_name",
                        "extract_value": True,
                        "party_type": "seller"
                    }
                },
                {
                    "pattern_id": "loi_buyer_name",
                    "name": "Buyer Name",
                    "node_type": "Party",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Buyer|Buyers?|Purchaser|Purchasers?|Acquirer|Acquirers?)\s*(?:[:\(]|shall\s+be|is|are)?\s*([A-Z][A-Za-z0-9\s&,\.\-]+?)(?:\s*[,;\)]|\s*$|\s*\(|a\s+company)',
                    "confidence_threshold": 0.85,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "buyer_name",
                        "extract_value": True,
                        "party_type": "buyer"
                    }
                },
                {
                    "pattern_id": "loi_target_company",
                    "name": "Target Company Name",
                    "node_type": "Party",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Target|Target\s+Company|Company|the\s+Company|Acquired\s+Company|Acquisition\s+Target|shares\s+in|shares\s+of)\s*(?:[:\(]|shall\s+be|is|are|means)?\s*([A-Z][A-Za-z0-9\s&,\.\-]+?)(?:\s*[,;\)]|\s*$|\s*\(|a\s+company|and)',
                    "confidence_threshold": 0.85,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "target_company",
                        "extract_value": True,
                        "party_type": "target"
                    }
                },
                {
                    "pattern_id": "loi_business_name",
                    "name": "Business Name",
                    "node_type": "LegalConcept",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Business|the\s+Business|operates\s+the\s+Business|Business\s+\(["\']?)([A-Z][A-Za-z0-9\s&,\.\-]+?)(?:["\']?\)|Entities|Entity)',
                    "confidence_threshold": 0.8,
                    "priority": "high",
                    "properties": {
                        "extract_name": "business_name",
                        "extract_value": True
                    }
                },
                {
                    "pattern_id": "loi_acquired_companies",
                    "name": "Acquired Companies",
                    "node_type": "Party",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:shares\s+in|shares\s+of|acquire|acquiring|purchase|purchasing)\s+([A-Z][A-Za-z0-9\s&,\.\-]+?)(?:\s+and\s+([A-Z][A-Za-z0-9\s&,\.\-]+?))?(?:\s*[,;\)]|\s*$)',
                    "confidence_threshold": 0.8,
                    "priority": "high",
                    "properties": {
                        "extract_name": "acquired_companies",
                        "extract_value": True,
                        "extract_multiple": True
                    }
                },
                # Indemnification Cap - Percentage
                {
                    "pattern_id": "loi_cap_percent",
                    "name": "Indemnification Cap Percentage",
                    "node_type": "EconomicTerm",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:cap|maximum\s+liability|limited\s+to|shall\s+not\s+exceed)\s+(?:of\s+)?(?:the\s+)?(?:purchase\s+price|deal\s+value|base\s+purchase\s+price)?\s*(?:of\s+)?(\d+(?:\.\d+)?)\s*%',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "cap_percent",
                        "extract_value": 1,
                        "value_type": "float"
                    }
                },
                # Indemnification Cap - Absolute Amount
                {
                    "pattern_id": "loi_cap_amount",
                    "name": "Indemnification Cap Amount",
                    "node_type": "EconomicTerm",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:cap|maximum\s+liability|limited\s+to|shall\s+not\s+exceed)\s+(?:of\s+)?(?:EUR|USD|GBP|CHF)?\s*([\d,]+\.?\d*)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "cap_amount",
                        "extract_value": 1,
                        "value_type": "float"
                    }
                },
                # Basket Amount
                {
                    "pattern_id": "loi_basket_amount",
                    "name": "Basket Amount",
                    "node_type": "EconomicTerm",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:basket|deductible|threshold|de\s+minimis)\s+(?:amount|of)?\s*(?:EUR|USD|GBP|CHF)?\s*([\d,]+\.?\d*)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "basket_amount",
                        "extract_value": 1,
                        "value_type": "float"
                    }
                },
                # Basket Type
                {
                    "pattern_id": "loi_basket_type",
                    "name": "Basket Type",
                    "node_type": "LegalConcept",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:first\s+dollar|deductible|tipping)\s+(?:basket|threshold)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "basket_type",
                        "extract_value": True,
                        "value_type": "string",
                        "normalize_values": {
                            "first dollar": "first_dollar",
                            "deductible": "deductible",
                            "tipping": "tipping"
                        }
                    }
                },
                # Escrow references - Percentage
                {
                    "pattern_id": "loi_escrow_percent",
                    "name": "Escrow Percentage",
                    "node_type": "EconomicTerm",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:escrow|holdback|hold\s+back)\s+(?:of\s+)?(?:the\s+)?(?:purchase\s+price|deal\s+value)?\s*(?:of\s+)?(\d+(?:\.\d+)?)\s*%',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "escrow_percent",
                        "extract_value": 1,
                        "value_type": "float"
                    }
                },
                # Escrow references - Amount
                {
                    "pattern_id": "loi_escrow_amount",
                    "name": "Escrow Amount",
                    "node_type": "EconomicTerm",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:escrow|holdback|hold\s+back)\s+(?:amount|of)?\s*(?:EUR|USD|GBP|CHF)?\s*([\d,]+\.?\d*)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "escrow_amount",
                        "extract_value": 1,
                        "value_type": "float"
                    }
                },
                # Escrow Duration
                {
                    "pattern_id": "loi_escrow_duration",
                    "name": "Escrow Duration",
                    "node_type": "TimingConcept",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:escrow|holdback)\s+(?:period|duration|for)\s+(?:of\s+)?(\d+)\s+(?:month|months|year|years)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "escrow_duration",
                        "extract_value": 1,
                        "value_type": "int",
                        "normalize_to_months": True
                    }
                },
                # Survival period references - General
                {
                    "pattern_id": "loi_survival_general",
                    "name": "General Warranty Survival Period",
                    "node_type": "TimingConcept",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:general|standard|ordinary)\s+(?:warranties?|representations?|reps?)\s+(?:shall\s+)?(?:survive|survival)\s+(?:for\s+)?(?:a\s+period\s+of\s+)?(\d+)\s+(?:month|months|year|years)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "survival_general_months",
                        "extract_value": 1,
                        "value_type": "int",
                        "normalize_to_months": True
                    }
                },
                # Survival period references - Fundamental
                {
                    "pattern_id": "loi_survival_fundamental",
                    "name": "Fundamental Warranty Survival Period",
                    "node_type": "TimingConcept",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:fundamental|title|organization|authority)\s+(?:warranties?|representations?|reps?)\s+(?:shall\s+)?(?:survive|survival)\s+(?:for\s+)?(?:a\s+period\s+of\s+)?(\d+)\s+(?:month|months|year|years|indefinite)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "survival_fundamental_months",
                        "extract_value": 1,
                        "value_type": "int",
                        "normalize_to_months": True,
                        "indefinite_value": -1
                    }
                },
                # Survival period references - Generic (fallback)
                {
                    "pattern_id": "loi_survival_reference",
                    "name": "Survival Period Reference",
                    "node_type": "TimingConcept",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:survival\s+period|survive\s+for|survival)\s+(?:of\s+)?(\d+)\s+(?:month|months|year|years)',
                    "confidence_threshold": 0.85,
                    "priority": "medium",
                    "properties": {
                        "extract_name": "survival_general_months",
                        "extract_value": 1,
                        "value_type": "int",
                        "normalize_to_months": True
                    }
                },
                # De Minimis Threshold
                {
                    "pattern_id": "loi_de_minimis",
                    "name": "De Minimis Threshold",
                    "node_type": "EconomicTerm",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:de\s+minimis|de\s+minimus|minimum\s+threshold)\s+(?:amount|of)?\s*(?:EUR|USD|GBP|CHF)?\s*([\d,]+\.?\d*)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "de_minimis",
                        "extract_value": 1,
                        "value_type": "float"
                    }
                },
                # Governing law
                {
                    "pattern_id": "loi_governing_law",
                    "name": "Governing Law",
                    "node_type": "ContextualConcept",
                    "method": "regex",
                    "pattern": r'\b(?:governed\s+by|subject\s+to|under)\s+(?:the\s+)?(?:laws?|law)\s+of\s+([A-Z][a-zA-Z\s]+?)(?=\s*[,\.]|\s*$|\n)',
                    "confidence_threshold": 0.9,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "governing_law",
                        "extract_value": 1
                    }
                },
                # Dispute resolution
                {
                    "pattern_id": "loi_dispute_resolution",
                    "name": "Dispute Resolution",
                    "node_type": "LegalConcept",
                    "method": "regex",
                    "pattern": r'\b(?:arbitration|arbitrate|dispute\s+resolution)\s+(?:in|at|under)\s+([A-Z][a-zA-Z\s]+?)(?:\s+under\s+([A-Z][a-zA-Z\s]+?))?',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "dispute_resolution",
                        "extract_venue": 1,
                        "extract_rules": 2
                    }
                },
                # Mexico Assets
                {
                    "pattern_id": "loi_mexico_assets",
                    "name": "Mexico Assets",
                    "node_type": "ContractualObject",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Mexico\s+Assets?|Mexico\s+assets?|operating\s+assets?\s+and\s+liabilities?\s+in\s+Mexico|assets?\s+and\s+liabilities?\s+in\s+Mexico)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "mexico_assets",
                        "extract_value": True,
                        "object_type": "asset"
                    }
                },
                # Carve-Out references
                {
                    "pattern_id": "loi_carve_out",
                    "name": "Carve-Out",
                    "node_type": "LegalConcept",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Carve\s*[-]?Out|carve\s*[-]?out|Carve\s*[-]?Out\s+Step\s+Plan|legal\s+and\s+operational\s+separation|separation\s+of\s+the\s+Business)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "carve_out",
                        "extract_value": True,
                        "inference": "Requires carve-out mechanics and step plan"
                    }
                },
                # Transitional Services
                {
                    "pattern_id": "loi_transitional_services",
                    "name": "Transitional Services",
                    "node_type": "LegalConcept",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Transitional\s+Services|transitional\s+services|TSA|transitional\s+services\s+agreement)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "transitional_services",
                        "extract_value": True,
                        "inference": "Requires transitional services agreement"
                    }
                },
                # Works Council Consultation
                {
                    "pattern_id": "loi_works_council",
                    "name": "Works Council Consultation",
                    "node_type": "ConditionPrecedent",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Works\s+Council|works\s+council|employee\s*[-]?consultation|mandatory\s+employee\s*[-]?consultation)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "works_council_consultation_condition",
                        "extract_value": True,
                        "condition_type": "regulatory"
                    }
                },
                # Carve-Out Actions condition
                {
                    "pattern_id": "loi_carve_out_actions",
                    "name": "Carve-Out Actions",
                    "node_type": "ConditionPrecedent",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Carve\s*[-]?Out\s+Actions|carve\s*[-]?out\s+actions|satisfactory\s+completion\s+of\s+.*?separation|Business\s+separation)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "carve_out_actions_condition",
                        "extract_value": True,
                        "condition_type": "operational"
                    }
                },
                # Non-compete / Non-solicit
                {
                    "pattern_id": "loi_non_compete",
                    "name": "Non-Compete",
                    "node_type": "Covenant",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:non\s*[-]?compete|non\s*[-]?solicit|non\s*[-]?solicitation|post\s*[-]?closing\s+restrictions)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "non_compete_covenant",
                        "extract_value": True,
                        "covenant_type": "post_closing"
                    }
                },
                # Tax Returns allocation
                {
                    "pattern_id": "loi_tax_returns",
                    "name": "Tax Returns",
                    "node_type": "LegalConcept",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Tax\s+Returns|tax\s+returns|pre\s*[-]?closing\s+tax\s+filings|post\s*[-]?closing\s+tax\s+filings)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "tax_returns_allocation",
                        "extract_value": True,
                        "inference": "Seller responsible for pre-closing, Buyer for post-closing"
                    }
                },
                # Tax Refunds
                {
                    "pattern_id": "loi_tax_refunds",
                    "name": "Tax Refunds",
                    "node_type": "EconomicTerm",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Tax\s+Refund|tax\s+refund|tax\s+refunds|allocation\s+of\s+tax\s+refunds)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "tax_refund_allocation",
                        "extract_value": True,
                        "inference": "Allocation of tax refunds to be governed by SPA"
                    }
                },
                # Exclusivity
                {
                    "pattern_id": "loi_exclusivity",
                    "name": "Exclusivity",
                    "node_type": "Covenant",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Exclusivity|exclusivity|exclusive\s+negotiation|not\s+negotiate\s+with\s+other\s+party)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "exclusivity_period",
                        "extract_value": True,
                        "extract_duration": True,
                        "covenant_type": "pre_closing"
                    }
                },
                # Due Diligence
                {
                    "pattern_id": "loi_due_diligence",
                    "name": "Due Diligence",
                    "node_type": "ConditionPrecedent",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Due\s+Diligence|due\s+diligence|satisfactory\s+due\s+diligence|completion\s+of\s+due\s+diligence)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "due_diligence_condition",
                        "extract_value": True,
                        "condition_type": "commercial"
                    }
                },
                # Operating Entities
                {
                    "pattern_id": "loi_operating_entities",
                    "name": "Operating Entities",
                    "node_type": "Party",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:operating\s+entities|Local\s+Business\s+Asset\s+Transferors|Share\s+Sale\s+Entities)',
                    "confidence_threshold": 0.8,
                    "priority": "medium",
                    "properties": {
                        "extract_name": "operating_entities",
                        "extract_value": True,
                        "party_type": "operating"
                    }
                }
            ],
            "relationship_patterns": [
                # Note: LOI-to-SPA mapping is handled programmatically in EnhancedLOIExtractor
                # rather than via relationship patterns, as it requires inference logic
            ]
        }
    ),
    "spa": DocumentTypeConfig(
        input_types=["SPA", "Share Purchase Agreement", "Stock Purchase Agreement"],
        category=DocumentCategory.MA,
        draft_type=DraftType.INDEMNITY_SECTION,
        precedent_search_type="SPA",
        template_name="indemnity_section",
        description="SPA → Indemnity Section",
        system_prompt="""You are an expert legal drafter with deep expertise in M&A transactions, specifically Stock Purchase Agreements and indemnity provisions. 

Your task is to generate precise, legally sound indemnity sections that:
1. Accurately reflect the Deal Facts (Decision Atoms) provided
2. Follow standard M&A drafting conventions
3. Are consistent and internally coherent
4. Use clear, professional legal language

Return only the draft text, formatted as markdown. Do not include explanatory text before or after the draft.""",
        prompt_template="""You are an expert legal drafter specializing in M&A transactions. Generate a comprehensive indemnity section for a Stock Purchase Agreement (SPA) based on the following Deal Facts.

## Deal Facts (Decision Atoms)

{atoms_section}

{policy_section}

{inconsistency_section}

{precedent_section}

## Instructions

Generate a complete indemnity section that includes:

1. **Indemnification Clause**
   - Indemnification obligations of the Sellers
   - Scope of indemnifiable claims
   - Use the cap_percent, basket_type, and basket_amount from the Deal Facts above
   - If cap_percent is specified, include language limiting indemnification to that percentage
   - If basket_type is specified, include appropriate basket language (first dollar, deductible, or tipping basket)
   - If basket_amount is specified, include the threshold amount

2. **Limitations on Indemnification**
   - Time limitations (survival periods)
   - Use survival_general_months and survival_fundamental_months from Deal Facts
   - De minimis threshold if specified
   - Knowledge qualifiers if applicable

3. **Escrow Provisions**
   - Escrow holdback amount (use escrow_percent from Deal Facts)
   - Escrow duration if specified
   - Release conditions

4. **General Provisions**
   - Notice requirements (use notice_period if specified)
   - Governing law (use governing_law from Deal Facts)
   - Dispute resolution (use dispute_resolution if specified)

## Drafting Style

- Use precise, clear legal language
- Follow standard M&A indemnity drafting conventions
- Include appropriate definitions and cross-references
- Ensure consistency across all sections
- If a Decision Atom is not provided, use standard market terms for mid-market M&A transactions

## Output Format

Return the draft as structured markdown with clear section headings:
- Use ## for main sections (e.g., "## Indemnification")
- Use ### for subsections
- Use numbered lists for detailed provisions
- Include placeholders like [Seller] and [Buyer] for party names

Generate the indemnity section now:""",
        instructions="Generate an indemnity section for a Stock Purchase Agreement based on the extracted Deal Facts.",
        extraction_patterns={
            # Comprehensive node patterns based on Zephyr reference ontology
            "node_patterns": [
                # DefinedTerm patterns - extract ALL capitalized terms from definitions section
                {
                    "pattern_id": "spa_all_capitalized_defined_terms",
                    "name": "All Capitalized Defined Terms",
                    "node_type": "DefinedTerm",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b"([A-Z][a-zA-Z0-9\s]+)"\s+(?:means|shall mean|is defined as|shall have the meaning)\s+(.*?)(?=\.\s+[A-Z]|\.$|\n\n|$)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": 1,
                        "extract_definition": 2,
                        "extract_from_clause": "1.1",
                        "extract_evidence_text": True
                    }
                },
                {
                    "pattern_id": "spa_business_defined_term",
                    "name": "Business Defined Term",
                    "node_type": "DefinedTerm",
                    "method": "regex",
                    "pattern": r'\b"Business"\s+(?:means|shall mean|is defined as)\s+(.*?)(?=\.\s+[A-Z]|\.$|\n\n|$)',
                    "confidence_threshold": 0.9,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "Business",
                        "extract_definition": 1
                    }
                },
                {
                    "pattern_id": "spa_ordinary_course_business",
                    "name": "OrdinaryCourseOfBusiness Defined Term",
                    "node_type": "DefinedTerm",
                    "method": "regex",
                    "pattern": r'\b(?:Ordinary\s+Course\s+of\s+Business|ordinary\s+course\s+of\s+business|Ordinary\s+Course|ordinary\s+course|Ordinary\s+Course\s+of\s+Business|ordinary\s+course\s+of\s+business|in\s+the\s+ordinary\s+course\s+of\s+business|in\s+Ordinary\s+Course)\b',
                    "confidence_threshold": 0.8,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "OrdinaryCourseOfBusiness",
                        "ocr_tolerance": True,
                        "case_insensitive": True
                    }
                },
                {
                    "pattern_id": "spa_effective_time_defined_term",
                    "name": "EffectiveTime Defined Term",
                    "node_type": "DefinedTerm",
                    "method": "regex",
                    "pattern": r'\b"Effective\s+Time"\s+(?:means|shall mean|is defined as)\s+(.*?)(?=\.\s+[A-Z]|\.$|\n\n|$)',
                    "confidence_threshold": 0.9,
                    "properties": {
                        "extract_name": "EffectiveTime",
                        "extract_definition": 1
                    }
                },
                {
                    "pattern_id": "spa_business_day_defined_term",
                    "name": "BusinessDay Defined Term",
                    "node_type": "DefinedTerm",
                    "method": "regex",
                    "pattern": r'\b(?:[\"\'])?Business\s+Day(?:[\"\'])?\s+(?:means|shall mean|is defined as|shall have the meaning)\s+(.*?)(?=\.\s+[A-Z]|\.$|\n\n|$)',
                    "confidence_threshold": 0.85,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "BusinessDay",
                        "extract_definition": 1,
                        "ocr_tolerance": True,
                        "flexible_quotes": True
                    }
                },
                {
                    "pattern_id": "spa_applicable_law_defined_term",
                    "name": "ApplicableLaw Defined Term",
                    "node_type": "DefinedTerm",
                    "method": "regex",
                    "pattern": r'\b"Applicable\s+Law"\s+(?:means|shall mean|is defined as)\s+(.*?)(?=\.\s+[A-Z]|\.$|\n\n|$)',
                    "confidence_threshold": 0.9,
                    "properties": {
                        "extract_name": "ApplicableLaw",
                        "extract_definition": 1
                    }
                },
                {
                    "pattern_id": "spa_working_capital_economic_term",
                    "name": "WorkingCapital Economic Term",
                    "node_type": "EconomicTerm",
                    "method": "regex",
                    "pattern": r'\b(?:Working\s+Capital|working\s+capital)\s*(?:adjustment|calculation|target|amount|means|shall mean)?\s*(?:[:=]|positive\s+or\s+negative)?\s*([A-Z]{3})?\s*([\d,]+\.?\d*)?',
                    "confidence_threshold": 0.85,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "WorkingCapital",
                        "extract_currency": 1,
                        "extract_value": 2,
                        "extract_formula": True
                    }
                },
                {
                    "pattern_id": "spa_net_debt_economic_term",
                    "name": "NetDebt Economic Term",
                    "node_type": "EconomicTerm",
                    "method": "regex",
                    "pattern": r'\b(?:Net\s+Debt|net\s+debt)\s*(?:amount|calculation|means|shall mean)?\s*(?:[:=]|positive\s+or\s+negative)?\s*([A-Z]{3})?\s*([\d,]+\.?\d*)?',
                    "confidence_threshold": 0.85,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "NetDebt",
                        "extract_currency": 1,
                        "extract_value": 2,
                        "extract_formula": True
                    }
                },
                {
                    "pattern_id": "spa_adjustment_principles_economic_term",
                    "name": "AdjustmentPrinciples Economic Term",
                    "node_type": "EconomicTerm",
                    "method": "regex",
                    "pattern": r'\b(?:Adjustment\s+Principles|adjustment\s+principles|Purchase\s+Price\s+Adjustment)\s+(?:means|shall mean|is defined as)?\s*(.*?)(?=\.\s+[A-Z]|\.$|\n\n|$)',
                    "confidence_threshold": 0.85,
                    "properties": {
                        "extract_name": "AdjustmentPrinciples",
                        "extract_definition": 1
                    }
                },
                {
                    "pattern_id": "spa_knowledge_qualifier",
                    "name": "KnowledgeQualifier Qualifier",
                    "node_type": "Qualifier",
                    "method": "regex",
                    "pattern": r'\b(?:to\s+the\s+)?(?:best\s+of\s+)?(?:Seller\'?s?\s+)?(?:actual\s+)?knowledge\b',
                    "confidence_threshold": 0.9,
                    "properties": {
                        "extract_name": "KnowledgeQualifier",
                        "qualifier_type": "knowledge"
                    }
                },
                {
                    "pattern_id": "spa_disclosed_information_qualifier",
                    "name": "DisclosedInformation Qualifier",
                    "node_type": "Qualifier",
                    "method": "regex",
                    "pattern": r'\b(?:except\s+as\s+)?(?:disclosed\s+in\s+)?(?:the\s+)?(?:Disclosure\s+Schedule|Disclosure\s+Letter|Disclosure\s+Document)',
                    "confidence_threshold": 0.9,
                    "properties": {
                        "extract_name": "DisclosedInformation",
                        "qualifier_type": "disclosure"
                    }
                },
                {
                    "pattern_id": "spa_jurisdiction_contextual_concept",
                    "name": "Jurisdiction ContextualConcept",
                    "node_type": "ContextualConcept",
                    "method": "regex",
                    "pattern": r'\b(?:governed\s+by|subject\s+to|under)\s+the\s+(?:laws?|jurisdiction)\s+of\s+([A-Z][a-zA-Z\s]+?)(?=\s*[,\.]|\s*$|\n)',
                    "confidence_threshold": 0.85,
                    "properties": {
                        "extract_name": "Jurisdiction",
                        "concept_type": "jurisdiction",
                        "extract_value": 1
                    }
                },
                {
                    "pattern_id": "spa_time_period_timing_concept",
                    "name": "TimePeriod TimingConcept",
                    "node_type": "TimingConcept",
                    "method": "regex",
                    "pattern": r'\b(?:within|during|for\s+a\s+period\s+of|for|within\s+a\s+period)\s+(\d+)\s+(?:Business\s+)?(?:Day|Days|Month|Months|Year|Years)\s*(?:from|after|following)?',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "TimePeriod",
                        "timing_type": "duration",
                        "extract_duration": 1
                    }
                },
                {
                    "pattern_id": "spa_survival_period_timing_concept",
                    "name": "SurvivalPeriod TimingConcept",
                    "node_type": "TimingConcept",
                    "method": "regex",
                    "pattern": r'\b(?:survival\s+period|survive\s+for)\s+(?:of\s+)?(\d+)\s+(?:Business\s+)?(?:Day|Days|Month|Months|Year|Years)',
                    "confidence_threshold": 0.85,
                    "properties": {
                        "extract_name": "SurvivalPeriod",
                        "timing_type": "survival",
                        "extract_duration": 1
                    }
                },
                # Additional critical nodes from reference ontology
                {
                    "pattern_id": "spa_encumbrance_defined_term",
                    "name": "Encumbrance Defined Term",
                    "node_type": "DefinedTerm",
                    "method": "regex",
                    "pattern": r'\b"Encumbrance"\s+(?:means|shall mean|is defined as)\s+(.*?)(?=\.\s+[A-Z]|\.$|\n\n|$)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "Encumbrance",
                        "extract_definition": 1
                    }
                },
                {
                    "pattern_id": "spa_disclosed_information_defined_term",
                    "name": "DisclosedInformation Defined Term",
                    "node_type": "DefinedTerm",
                    "method": "regex",
                    "pattern": r'\b(?:Disclosed\s+Information|Fairly\s+Disclosed)\s+(?:means|shall mean|is defined as)?\s*(.*?)(?=\.\s+[A-Z]|\.$|\n\n|$)',
                    "confidence_threshold": 0.85,
                    "priority": "high",
                    "properties": {
                        "extract_name": "DisclosedInformation",
                        "extract_definition": 1
                    }
                },
                {
                    "pattern_id": "spa_purchase_price_economic_term",
                    "name": "PurchasePrice Economic Term",
                    "node_type": "EconomicTerm",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Purchase\s+Price|purchase\s+price|Puce\s+Prhciase|purchase\s+Price)\s*(?:means|shall mean|is defined as|[:=])?\s*(?:Enterprise\s+Value\s+)?(?:EUR|USD|GBP|CHF)?\s*([\d,]+\.?\d*)?',
                    "confidence_threshold": 0.9,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "PurchasePrice",
                        "extract_value": True,
                        "extract_currency": True,
                        "extract_enterprise_value": True,
                        "context_window": 5000,
                        "value_extraction_patterns": [
                            # Standard patterns
                            r'Enterprise\s+Value\s+(EUR|USD|GBP|CHF)\s+(\d{6,}(?:\.\d{2})?)',
                            r'Enterprise\s+Value\s+(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
                            r'Purchase\s+Price\s+(?:shall\s+be|is|equals?|of)\s+(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
                            r'Purchase\s+Price\s+(?:shall\s+be|is|equals?|of)\s+(EUR|USD|GBP|CHF)\s+(\d{6,}(?:\.\d{2})?)',
                            # OCR-tolerant patterns (handles garbled text)
                            r'Enterprise\s+Value\s+(?:is\s+)?(?:equal\s+to\s+)?(?:of\s+)?(?:plus\s+)?(EUR|USD|GBP|CHF)\s*[:\s]*(\d{1,3}(?:[,\s]?\d{3})*(?:\.\d{2})?)',
                            r'Enterprise\s+Value\s+(?:equals?|is)\s+(EUR|USD|GBP|CHF)\s*[:\s]*(\d{1,3}(?:[,\s]?\d{3})*(?:\.\d+)?)',
                            r'(?:Enterprise\s+)?Value\s+(EUR|USD|GBP|CHF)\s+(\d{6,}(?:\.\d{2})?)',
                            r'(?:Enterprise\s+)?Value\s+(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:[,\s]?\d{3})*(?:\.\d{2})?)',
                            # Handle OCR errors in "Enterprise Value" text
                            r'[Ee]nterprise\s+[Vv]alue\s+(EUR|USD|GBP|CHF)\s*[:\s]*(\d{1,3}(?:[,\s]?\d{3})*(?:\.\d{2})?)',
                            r'[Ee]nterprise\s+[Vv]alue\s+(EUR|USD|GBP|CHF)\s+(\d{6,}(?:\.\d{2})?)',
                            # CRITICAL FIX: Handle heavily garbled "Enterprise Value" like "Entearueprseli V"
                            # Pattern matches: "Entearueprseli V", "Enterprise V", "Entearueprseli Value", etc.
                            r'Ent[^\s]*\s+[Vv](?:alue|\.)?\s*[:.]?\s*(?:\.ei\.)?\s*(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
                            r'Ent[^\s]*\s+[Vv](?:alue|\.)?\s*[:.]?\s*(?:\.ei\.)?\s*(EUR|USD|GBP|CHF)\s+(\d{6,}(?:\.\d+)?)',
                            # Pattern: Garbled "Enterprise Value" with colon and dots: "Entearueprseli V : .ei. EUR"
                            r'Ent[^\s]*\s+[Vv](?:alue|\.)?\s*:\s*\.ei\.\s*(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',
                            # FALLBACK: Direct currency + large number pattern (for heavily garbled text)
                            # Matches "EUR 107,500,000" even if "Enterprise Value" is completely garbled
                            r'(?:\(a\)\s+)?(?:[^\s]+\s+)?[Vv](?:alue|\.)?\s*[:.]?\s*(?:\.ei\.)?\s*(EUR|USD|GBP|CHF)\s+(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)\s*;',
                            # Pattern without "Enterprise Value" prefix (direct value)
                            r'Purchase\s+Price\s*(?:shall\s+be|is|equals?|of|[:=])\s*(EUR|USD|GBP|CHF)\s*[:\s]*(\d{1,3}(?:[,\s]?\d{3})*(?:\.\d{2})?)',
                            r'Purchase\s+Price\s*(?:shall\s+be|is|equals?|of|[:=])\s*(EUR|USD|GBP|CHF)\s+(\d{6,}(?:\.\d{2})?)'
                        ],
                        "ocr_tolerance": True,
                        "min_value_threshold": 1000000,
                        "preferred_value_range": [50000000, 200000000]
                    }
                },
                {
                    "pattern_id": "spa_material_adverse_effect_legal_concept",
                    "name": "MaterialAdverseEffect LegalConcept",
                    "node_type": "LegalConcept",
                    "method": "llm_regex_hybrid",
                    "pattern": r'\b(?:Material\s+Adverse\s+Effect|MAE|materially\s+adverse)\b',
                    "confidence_threshold": 0.8,
                    "priority": "high",
                    "properties": {
                        "extract_name": "MaterialAdverseEffect",
                        "implicit_concept": True
                    }
                },
                {
                    "pattern_id": "spa_breach_legal_concept",
                    "name": "Breach LegalConcept",
                    "node_type": "LegalConcept",
                    "method": "regex",
                    "pattern": r'\b(?:breach\s+of|breach|default|violation|material\s+breach|materially\s+breach|breach\s+thereof)\s+(?:warranty|representation|covenant|obligation|agreement|warranties|representations|covenants)?',
                    "confidence_threshold": 0.8,
                    "priority": "high",
                    "properties": {
                        "extract_name": "Breach",
                        "ocr_tolerance": True,
                        "case_insensitive": True
                    }
                },
                {
                    "pattern_id": "spa_third_party_consent_legal_concept",
                    "name": "ThirdPartyConsent LegalConcept",
                    "node_type": "LegalConcept",
                    "method": "regex",
                    "pattern": r'\b(?:third\s+party\s+consent|consent\s+of\s+third\s+party|required\s+consent|third\s+party\s+approval|consent\s+required|third\s+party\s+consents?|obtaining\s+third\s+party\s+consent|third\s+party\s+consent\s+required)\b',
                    "confidence_threshold": 0.8,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "ThirdPartyConsent",
                        "ocr_tolerance": True,
                        "case_insensitive": True
                    }
                },
                {
                    "pattern_id": "spa_material_contracts_contractual_object",
                    "name": "MaterialContracts ContractualObject",
                    "node_type": "ContractualObject",
                    "method": "regex",
                    "pattern": r'\b(?:Material\s+Contracts?|material\s+contracts?)\b',
                    "confidence_threshold": 0.85,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "MaterialContracts",
                        "object_type": "contract"
                    }
                },
                {
                    "pattern_id": "spa_asset_contractual_object",
                    "name": "Asset ContractualObject",
                    "node_type": "ContractualObject",
                    "method": "regex",
                    "pattern": r'\b(?:Assets?|asset)(?!\s+Purchase)',
                    "confidence_threshold": 0.85,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "Asset",
                        "object_type": "asset"
                    }
                },
                {
                    "pattern_id": "spa_share_contractual_object",
                    "name": "Share ContractualObject",
                    "node_type": "ContractualObject",
                    "method": "regex",
                    "pattern": r'\b(?:Shares?|share|Stock|stock|Equity|equity)\b',
                    "confidence_threshold": 0.85,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "Share",
                        "object_type": "share"
                    }
                },
                {
                    "pattern_id": "spa_closing_deliverable_contractual_object",
                    "name": "ClosingDeliverable ContractualObject",
                    "node_type": "ContractualObject",
                    "method": "regex",
                    "pattern": r'\b(?:Closing\s+Deliverable|deliverable|closing\s+deliverables?)\b',
                    "confidence_threshold": 0.85,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "ClosingDeliverable",
                        "object_type": "deliverable"
                    }
                },
                {
                    "pattern_id": "spa_closing_event_event_concept",
                    "name": "ClosingEvent EventConcept",
                    "node_type": "EventConcept",
                    "method": "regex",
                    "pattern": r'\b(?:Closing|closing\s+event|closing\s+date|closing\s+shall\s+take\s+place)\b',
                    "confidence_threshold": 0.9,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "ClosingEvent",
                        "event_type": "milestone"
                    }
                },
                {
                    "pattern_id": "spa_buyers_guarantor_party",
                    "name": "BuyersGuarantor Party",
                    "node_type": "Party",
                    "method": "regex",
                    "pattern": r'\b(?:Buyer\'?s?\s+Guarantor|Buyers\s+Guarantor|Guarantor\s+of\s+Buyer|K\s+W\s+treoranurus\s+GaB\'?y|Buyer\s+Guarantor)\b',
                    "confidence_threshold": 0.85,
                    "priority": "critical",
                    "properties": {
                        "extract_name": "BuyersGuarantor",
                        "party_type": "guarantor",
                        "entity_type": "corporation"
                    }
                }
            ],
            "relationship_patterns": [
                {
                    "pattern_id": "spa_defined_in_relationship",
                    "name": "DefinedTerm DEFINED_IN Clause",
                    "edge_type": "DEFINED_IN",
                    "source_node_type": "DefinedTerm",
                    "target_node_type": "Clause",
                    "method": "rule_based",
                    "confidence_threshold": 1.0
                },
                {
                    "pattern_id": "spa_included_in_relationship",
                    "name": "EconomicTerm INCLUDED_IN Calculation",
                    "edge_type": "INCLUDED_IN",
                    "source_node_type": "EconomicTerm",
                    "target_node_type": "EconomicTerm",
                    "method": "regex",
                    "pattern": r'\b(?:Working\s+Capital|Net\s+Debt)\s+(?:is\s+)?(?:included\s+in|part\s+of|component\s+of)\s+(?:the\s+)?(?:Purchase\s+Price|Adjustment)',
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_calculated_from_relationship",
                    "name": "EconomicTerm CALCULATED_FROM EconomicTerm",
                    "edge_type": "CALCULATED_FROM",
                    "source_node_type": "EconomicTerm",
                    "target_node_type": "EconomicTerm",
                    "method": "regex",
                    "pattern": r'\b(?:calculated\s+from|based\s+on|derived\s+from)\s+(?:the\s+)?(?:Working\s+Capital|Net\s+Debt|Purchase\s+Price)',
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_qualifies_relationship",
                    "name": "Qualifier QUALIFIES Warranty/Obligation",
                    "edge_type": "QUALIFIES",
                    "source_node_type": "Qualifier",
                    "target_node_type": "Warranty",
                    "method": "regex",
                    "pattern": r'\b(?:to\s+the\s+)?(?:best\s+of\s+)?(?:Seller\'?s?\s+)?(?:actual\s+)?knowledge\b.*?\b(?:warranty|representation|obligation)',
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_limits_relationship",
                    "name": "Qualifier LIMITS Warranty/Obligation",
                    "edge_type": "LIMITS",
                    "source_node_type": "Qualifier",
                    "target_node_type": "Warranty",
                    "method": "regex",
                    "pattern": r'\b(?:except\s+as\s+)?(?:disclosed\s+in\s+)?(?:the\s+)?(?:Disclosure\s+Schedule|Disclosure\s+Letter).*?\b(?:warranty|representation|obligation)',
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_survives_until_relationship",
                    "name": "Obligation SURVIVES_UNTIL TimingConcept",
                    "edge_type": "SURVIVES_UNTIL",
                    "source_node_type": "Obligation",
                    "target_node_type": "TimingConcept",
                    "method": "regex",
                    "pattern": r'\b(?:survive|survival)\s+(?:for|until)\s+(\d+)\s+(?:Business\s+)?(?:Day|Days|Month|Months|Year|Years)',
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_due_at_relationship",
                    "name": "Obligation DUE_AT TimingConcept",
                    "edge_type": "DUE_AT",
                    "source_node_type": "Obligation",
                    "target_node_type": "TimingConcept",
                    "method": "regex",
                    "pattern": r'\b(?:due\s+at|payable\s+at|payable\s+on|due\s+on)\s+(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d+\s+(?:Business\s+)?(?:Day|Days|Month|Months|Year|Years))',
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_governs_relationship",
                    "name": "ContextualConcept GOVERNS Document/Clause",
                    "edge_type": "GOVERNS",
                    "source_node_type": "ContextualConcept",
                    "target_node_type": "Document",
                    "method": "regex",
                    "pattern": r'\b(?:governed\s+by|subject\s+to)\s+the\s+(?:laws?|jurisdiction)\s+of',
                    "confidence_threshold": 0.85
                },
                # Comprehensive edge mappings based on Dictionary Table
                {
                    "pattern_id": "spa_referenced_in_relationship",
                    "name": "DefinedTerm REFERENCED_IN Clause",
                    "edge_type": "REFERENCED_IN",
                    "source_node_type": "DefinedTerm",
                    "target_node_type": "Clause",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_restricted_by_relationship",
                    "name": "TimingConcept RESTRICTED_BY ContextualConcept",
                    "edge_type": "RESTRICTED_BY",
                    "source_node_type": "TimingConcept",
                    "target_node_type": "ContextualConcept",
                    "method": "rule_based",
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_has_synonym_relationship",
                    "name": "DefinedTerm HAS_SYNONYM DefinedTerm",
                    "edge_type": "HAS_SYNONYM",
                    "source_node_type": "DefinedTerm",
                    "target_node_type": "DefinedTerm",
                    "method": "llm_based",
                    "confidence_threshold": 0.8
                },
                {
                    "pattern_id": "spa_belongs_to_domain_relationship",
                    "name": "DefinedTerm BELONGS_TO_DOMAIN MetaConcept",
                    "edge_type": "BELONGS_TO_DOMAIN",
                    "source_node_type": "DefinedTerm",
                    "target_node_type": "MetaConcept",
                    "method": "rule_based",
                    "confidence_threshold": 1.0
                },
                {
                    "pattern_id": "spa_anchors_relationship",
                    "name": "DefinedTerm ANCHORS Node",
                    "edge_type": "ANCHORS",
                    "source_node_type": "DefinedTerm",
                    "target_node_type": "Node",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_triggers_relationship",
                    "name": "DefinedTerm TRIGGERS Condition",
                    "edge_type": "TRIGGERS",
                    "source_node_type": "DefinedTerm",
                    "target_node_type": "Condition",
                    "method": "llm_based",
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_party_to_relationship",
                    "name": "Party PARTY_TO Document",
                    "edge_type": "PARTY_TO",
                    "source_node_type": "Party",
                    "target_node_type": "Document",
                    "method": "rule_based",
                    "confidence_threshold": 1.0
                },
                {
                    "pattern_id": "spa_guarantees_relationship",
                    "name": "Party GUARANTEES ObligationSet",
                    "edge_type": "GUARANTEES",
                    "source_node_type": "Party",
                    "target_node_type": "ObligationSet",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_owned_by_relationship",
                    "name": "LegalEntity OWNED_BY Party",
                    "edge_type": "OWNED_BY",
                    "source_node_type": "LegalEntity",
                    "target_node_type": "Party",
                    "method": "llm_based",
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_governed_by_relationship",
                    "name": "EconomicTerm GOVERNED_BY EconomicTerm",
                    "edge_type": "GOVERNED_BY",
                    "source_node_type": "EconomicTerm",
                    "target_node_type": "EconomicTerm",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_obligated_to_relationship",
                    "name": "Party OBLIGATED_TO Obligation",
                    "edge_type": "OBLIGATED_TO",
                    "source_node_type": "Party",
                    "target_node_type": "Obligation",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_qualified_by_relationship",
                    "name": "Warranty QUALIFIED_BY Qualifier",
                    "edge_type": "QUALIFIED_BY",
                    "source_node_type": "Warranty",
                    "target_node_type": "Qualifier",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_limited_by_relationship",
                    "name": "Warranty LIMITED_BY Qualifier",
                    "edge_type": "LIMITED_BY",
                    "source_node_type": "Warranty",
                    "target_node_type": "Qualifier",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_obligates_relationship",
                    "name": "Covenant OBLIGATES Party",
                    "edge_type": "OBLIGATES",
                    "source_node_type": "Covenant",
                    "target_node_type": "Party",
                    "method": "rule_based",
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_required_for_relationship",
                    "name": "ConditionPrecedent REQUIRED_FOR Closing",
                    "edge_type": "REQUIRED_FOR",
                    "source_node_type": "ConditionPrecedent",
                    "target_node_type": "EventConcept",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_triggered_by_relationship",
                    "name": "Closing TRIGGERED_BY Condition",
                    "edge_type": "TRIGGERED_BY",
                    "source_node_type": "EventConcept",
                    "target_node_type": "Condition",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_waived_by_relationship",
                    "name": "ConditionPrecedent WAIVED_BY Party",
                    "edge_type": "WAIVED_BY",
                    "source_node_type": "ConditionPrecedent",
                    "target_node_type": "Party",
                    "method": "llm_based",
                    "confidence_threshold": 0.8
                },
                {
                    "pattern_id": "spa_set_by_relationship",
                    "name": "TimingConcept SET_BY Clause",
                    "edge_type": "SET_BY",
                    "source_node_type": "TimingConcept",
                    "target_node_type": "Clause",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_terminates_upon_relationship",
                    "name": "Covenant TERMINATES_UPON Closing",
                    "edge_type": "TERMINATES_UPON",
                    "source_node_type": "Covenant",
                    "target_node_type": "EventConcept",
                    "method": "rule_based",
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_depends_on_relationship",
                    "name": "ConditionPrecedent DEPENDS_ON LegalConcept",
                    "edge_type": "DEPENDS_ON",
                    "source_node_type": "ConditionPrecedent",
                    "target_node_type": "LegalConcept",
                    "method": "llm_based",
                    "confidence_threshold": 0.85
                },
                {
                    "pattern_id": "spa_requires_consent_relationship",
                    "name": "ContractualObject REQUIRES_CONSENT LegalConcept",
                    "edge_type": "REQUIRES_CONSENT",
                    "source_node_type": "ContractualObject",
                    "target_node_type": "LegalConcept",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_backed_by_relationship",
                    "name": "Obligation BACKED_BY Party",
                    "edge_type": "BACKED_BY",
                    "source_node_type": "Obligation",
                    "target_node_type": "Party",
                    "method": "rule_based",
                    "confidence_threshold": 0.9
                },
                {
                    "pattern_id": "spa_relates_to_relationship",
                    "name": "LegalConcept RELATES_TO LegalConcept",
                    "edge_type": "RELATES_TO",
                    "source_node_type": "LegalConcept",
                    "target_node_type": "LegalConcept",
                    "method": "llm_based",
                    "confidence_threshold": 0.8
                }
            ],
            # Edge relationship mapper based on Dictionary Table CSV
            "edge_mappings": {
                # DefinedTerm allowed edges (from Dictionary Table)
                "DefinedTerm": {
                    "outgoing": ["definedIn", "referencedIn", "triggers", "hasSynonym"],
                    "incoming": ["belongsToDomain", "referenced"]
                },
                # LegalConcept allowed edges
                "LegalConcept": {
                    "outgoing": ["qualifies", "triggeredBy", "relatesTo"],
                    "incoming": ["implicit_derivation"]
                },
                # EconomicTerm allowed edges
                "EconomicTerm": {
                    "outgoing": ["includedIn", "governedBy", "adjustedBy"],
                    "incoming": ["calculated_from"]
                },
                # Obligation allowed edges
                "Obligation": {
                    "outgoing": ["obligatedTo", "survivesUntil", "backedBy"],
                    "incoming": ["performed_by"]
                },
                # ObligationSet allowed edges
                "ObligationSet": {
                    "outgoing": ["backedBy", "guarantees"],
                    "incoming": ["represented_by"]
                },
                # Party allowed edges
                "Party": {
                    "outgoing": ["obligatedTo", "guarantees", "partyTo"],
                    "incoming": ["represented_by"]
                },
                # LegalEntity allowed edges
                "LegalEntity": {
                    "outgoing": ["ownedBy", "operates"],
                    "incoming": ["owned_by"]
                },
                # Qualifier allowed edges
                "Qualifier": {
                    "outgoing": ["limits", "qualifies"],
                    "incoming": ["qualified_by"]
                },
                # ContextualConcept allowed edges
                "ContextualConcept": {
                    "outgoing": ["appliesTo", "restrictedBy", "governs"],
                    "incoming": ["applied_by"]
                },
                # TimingConcept allowed edges
                "TimingConcept": {
                    "outgoing": ["survivesUntil", "triggeredBy", "dueAt"],
                    "incoming": ["triggered_by"]
                },
                # ContractualObject allowed edges
                "ContractualObject": {
                    "outgoing": ["requiresConsent", "supplements", "incorporates"],
                    "incoming": ["referenced_in"]
                },
                # EventConcept allowed edges
                "EventConcept": {
                    "outgoing": ["triggeredBy", "relatesTo"],
                    "incoming": ["requiredFor"]
                },
                # DeliverableObject allowed edges
                "DeliverableObject": {
                    "outgoing": ["requiresConsent", "triggeredBy"],
                    "incoming": ["produced_in"]
                }
            }
        }
    ),
    "venture_term_sheet": DocumentTypeConfig(
        input_types=["Term Sheet", "Venture Term Sheet", "Investment Term Sheet"],
        category=DocumentCategory.VENTURE_CAPITAL,
        draft_type=DraftType.INVESTMENT_TERMS,
        precedent_search_type="venture_capital",
        template_name="investment_terms",
        description="Venture Term Sheet → Investment Terms"
    ),
}


def detect_document_type(document_title: str, document_type: Optional[str] = None) -> Optional[str]:
    """
    Detect document type from title and/or document_type field.
    
    Args:
        document_title: Document title
        document_type: Optional document type from classification
        
    Returns:
        Document type key (e.g., "form_i862", "loi", "safe_loi") or None
    """
    # Combine title and type for matching
    search_text = f"{document_title} {document_type or ''}".lower()
    
    # Check for SAFE/Convertible Note first (more specific)
    for doc_key, config in DOCUMENT_TYPE_MAPPINGS.items():
        if doc_key == "safe_loi":
            for input_type in config.input_types:
                if input_type.lower() in search_text:
                    return doc_key
    
    # Check for instrument_type in Decision Atoms if available (would need to be passed)
    # For now, check document content patterns
    safe_patterns = ["safe", "simple agreement for future equity", "convertible", "promissory note", 
                    "convertible note", "convertible promissory"]
    if any(pattern in search_text for pattern in safe_patterns):
        return "safe_loi"
    
    # Check each mapping (excluding safe_loi which we already checked)
    for doc_key, config in DOCUMENT_TYPE_MAPPINGS.items():
        if doc_key == "safe_loi":
            continue
        for input_type in config.input_types:
            if input_type.lower() in search_text:
                return doc_key
    
    return None


def get_document_config(document_type_key: Optional[str] = None, 
                       document_title: Optional[str] = None,
                       document_type: Optional[str] = None) -> Optional[DocumentTypeConfig]:
    """
    Get document configuration for a document.
    
    Args:
        document_type_key: Direct key (e.g., "form_i862")
        document_title: Document title for auto-detection
        document_type: Document type from classification
        
    Returns:
        DocumentTypeConfig or None if not found
    """
    # If key provided, use it directly
    if document_type_key and document_type_key in DOCUMENT_TYPE_MAPPINGS:
        return DOCUMENT_TYPE_MAPPINGS[document_type_key]
    
    # Otherwise, try to detect
    if document_title or document_type:
        detected_key = detect_document_type(document_title or "", document_type)
        if detected_key:
            return DOCUMENT_TYPE_MAPPINGS[detected_key]
    
    return None


def get_draft_type_for_document(document_title: Optional[str] = None,
                                document_type: Optional[str] = None) -> DraftType:
    """
    Get draft type for a document.
    
    Args:
        document_title: Document title
        document_type: Document type from classification
        
    Returns:
        DraftType enum value (defaults to GENERIC)
    """
    config = get_document_config(document_title=document_title, document_type=document_type)
    if config:
        return config.draft_type
    return DraftType.GENERIC


def get_precedent_search_type(document_title: Optional[str] = None,
                              document_type: Optional[str] = None) -> str:
    """
    Get precedent search type for a document.
    
    Args:
        document_title: Document title
        document_type: Document type from classification
        
    Returns:
        Precedent search type string (defaults to "other")
    """
    config = get_document_config(document_title=document_title, document_type=document_type)
    if config:
        return config.precedent_search_type
    return "other"


def get_template_name(document_title: Optional[str] = None,
                     document_type: Optional[str] = None) -> str:
    """
    Get template name for a document.
    
    Args:
        document_title: Document title
        document_type: Document type from classification
        
    Returns:
        Template name string (defaults to "generic")
    """
    config = get_document_config(document_title=document_title, document_type=document_type)
    if config:
        return config.template_name
    return "generic"


def list_all_document_types() -> List[Dict[str, Any]]:
    """List all registered document types"""
    return [
        {
            "key": key,
            "input_types": config.input_types,
            "category": config.category.value,
            "draft_type": config.draft_type.value,
            "precedent_search_type": config.precedent_search_type,
            "template_name": config.template_name,
            "description": config.description
        }
        for key, config in DOCUMENT_TYPE_MAPPINGS.items()
    ]


def get_extraction_patterns(document_title: Optional[str] = None,
                            document_type: Optional[str] = None,
                            document_type_key: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Get extraction patterns for a document type.
    
    Args:
        document_title: Document title for auto-detection
        document_type: Document type from classification
        document_type_key: Direct key (e.g., "spa")
        
    Returns:
        Dictionary with 'node_patterns' and 'relationship_patterns' keys, or None
    """
    config = get_document_config(
        document_type_key=document_type_key,
        document_title=document_title,
        document_type=document_type
    )
    if config and config.extraction_patterns:
        return config.extraction_patterns
    return None


def get_node_patterns(document_title: Optional[str] = None,
                     document_type: Optional[str] = None,
                     document_type_key: Optional[str] = None,
                     node_type: Optional[str] = None,
                     priority: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Get node extraction patterns for a document type, optionally filtered by node_type or priority.
    
    Args:
        document_title: Document title for auto-detection
        document_type: Document type from classification
        document_type_key: Direct key (e.g., "spa")
        node_type: Optional filter by node type (e.g., "DefinedTerm", "EconomicTerm")
        priority: Optional filter by priority (e.g., "critical", "high")
        
    Returns:
        List of node pattern dictionaries
    """
    patterns = get_extraction_patterns(
        document_type_key=document_type_key,
        document_title=document_title,
        document_type=document_type
    )
    
    if not patterns or "node_patterns" not in patterns:
        return []
    
    node_patterns = patterns["node_patterns"]
    
    # Apply filters
    if node_type:
        node_patterns = [p for p in node_patterns if p.get("node_type") == node_type]
    
    if priority:
        node_patterns = [p for p in node_patterns if p.get("priority") == priority]
    
    return node_patterns


def get_relationship_patterns(document_title: Optional[str] = None,
                             document_type: Optional[str] = None,
                             document_type_key: Optional[str] = None,
                             edge_type: Optional[str] = None,
                             source_node_type: Optional[str] = None,
                             target_node_type: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Get relationship extraction patterns for a document type, optionally filtered.
    
    Args:
        document_title: Document title for auto-detection
        document_type: Document type from classification
        document_type_key: Direct key (e.g., "spa")
        edge_type: Optional filter by edge type
        source_node_type: Optional filter by source node type
        target_node_type: Optional filter by target node type
        
    Returns:
        List of relationship pattern dictionaries
    """
    patterns = get_extraction_patterns(
        document_type_key=document_type_key,
        document_title=document_title,
        document_type=document_type
    )
    
    if not patterns or "relationship_patterns" not in patterns:
        return []
    
    rel_patterns = patterns["relationship_patterns"]
    
    # Apply filters
    if edge_type:
        rel_patterns = [p for p in rel_patterns if p.get("edge_type") == edge_type]
    
    if source_node_type:
        rel_patterns = [p for p in rel_patterns if p.get("source_node_type") == source_node_type]
    
    if target_node_type:
        rel_patterns = [p for p in rel_patterns if p.get("target_node_type") == target_node_type]
    
    return rel_patterns


def get_edge_mappings(document_title: Optional[str] = None,
                     document_type: Optional[str] = None,
                     document_type_key: Optional[str] = None) -> Optional[Dict[str, Dict[str, List[str]]]]:
    """
    Get edge relationship mappings for a document type.
    
    Args:
        document_title: Document title for auto-detection
        document_type: Document type from classification
        document_type_key: Direct key (e.g., "spa")
        
    Returns:
        Dictionary mapping node types to allowed outgoing/incoming edges, or None
    """
    patterns = get_extraction_patterns(
        document_type_key=document_type_key,
        document_title=document_title,
        document_type=document_type
    )
    
    if not patterns or "edge_mappings" not in patterns:
        return None
    
    return patterns["edge_mappings"]


def is_valid_edge(source_node_type: str, edge_type: str, target_node_type: str,
                 document_title: Optional[str] = None,
                 document_type: Optional[str] = None,
                 document_type_key: Optional[str] = None) -> bool:
    """
    Check if an edge relationship is valid according to the edge mappings.
    
    Args:
        source_node_type: Source node type
        edge_type: Edge type
        target_node_type: Target node type
        document_title: Document title for auto-detection
        document_type: Document type from classification
        document_type_key: Direct key (e.g., "spa")
        
    Returns:
        True if the edge is valid, False otherwise
    """
    edge_mappings = get_edge_mappings(
        document_type_key=document_type_key,
        document_title=document_title,
        document_type=document_type
    )
    
    if not edge_mappings:
        # If no mappings defined, allow all edges (backward compatibility)
        return True
    
    # Check if source node type has mappings
    if source_node_type not in edge_mappings:
        return False
    
    source_mappings = edge_mappings[source_node_type]
    
    # Check if edge_type is in outgoing edges for source
    if edge_type in source_mappings.get("outgoing", []):
        return True
    
    # Check if target node type has mappings and edge_type is in incoming edges
    if target_node_type in edge_mappings:
        target_mappings = edge_mappings[target_node_type]
        if edge_type in target_mappings.get("incoming", []):
            return True
    
    return False


# ============================================================================
# Category-Specific Profiles
# ============================================================================
# These profiles define node types, required aspects, and validation rules
# for specific document categories (NDA, MSA/SaaS/DPA, SPA/M&A)

NDA_PROFILE = {
    "node_types": [
        "ConfidentialInfoCategory",  # business, technical, source code, personal data
        "PermittedRecipient",  # employees, advisors, affiliates
        "UseRestriction",
        "DisclosureRestriction",
        "CompelledDisclosureProcess"
    ],
    "required_aspects": [
        "confidential_information_scope",
        "exclusions",
        "purpose",
        "permitted_recipients",
        "standard_of_care",
        "term_and_survival",
        "return_destruction",
        "residuals",
        "compelled_disclosure",
        "injunctive_relief"
    ],
    "validations": [
        "purpose_present",
        "term_present",
        "permitted_recipients_present",
        "residuals_clause_present"
    ]
}

MSA_SAAS_DPA_PROFILE = {
    "node_types": [
        "ServiceComponent",
        "SLA",
        "SecurityControl",
        "Subprocessor",
        "DataType",  # PII, PHI, customer content
        "ProcessingPurpose",
        "ComplianceFramework"  # SOC2, ISO27001
    ],
    "required_aspects": [
        "services_scope",
        "slas",
        "pricing",
        "ip_ownership",
        "license_grants",
        "data_processing_roles",
        "subprocessors",
        "security_measures",
        "breach_notice",
        "liability_caps",
        "indemnities"
    ],
    "validations": [
        "services_scope_present",
        "data_processing_roles_present",
        "security_measures_present"
    ]
}

SPA_MA_PROFILE = {
    "node_types": [
        "DealStructure",  # share vs asset
        "EquityInstrument",
        "EscrowArrangement",
        "SurvivalPeriod",
        "Consideration",  # purchase price mechanics
        "ConditionPrecedent",  # CPs with deliverables
        "RepresentationsWarranties",  # rep categories
        "Covenants",  # ongoing obligations
        "IndemnityLimitations",  # cap, basket, survival
        "DisclosureSchedules"  # schedule mappings
    ],
    "required_aspects": [
        "consideration_mechanics",
        "closing_conditions",
        "reps_warranties",
        "covenants",
        "indemnity_structure",
        "cap_basket_survival",
        "escrows_holdbacks",
        "regulatory_approvals",
        "third_party_consents",
        "disclosure_schedules"
    ],
    "validations": [
        "cap_present_if_indemnity_exists",
        "basket_present_if_indemnity_exists",
        "survival_period_present_if_indemnity_exists",
        "cp_has_deliverable",
        "cp_has_responsible_party",
        "purchase_price_has_currency",
        "purchase_price_has_payment_timing"
    ]
}

# Category profile mapping
CATEGORY_PROFILES = {
    "NDA": NDA_PROFILE,
    "MSA": MSA_SAAS_DPA_PROFILE,
    "SaaS": MSA_SAAS_DPA_PROFILE,
    "DPA": MSA_SAAS_DPA_PROFILE,
    "SPA": SPA_MA_PROFILE,
    "M&A": SPA_MA_PROFILE,
    "m&a": SPA_MA_PROFILE
}


def get_category_profile(document_type: Optional[str] = None, category: Optional[DocumentCategory] = None) -> Optional[Dict[str, Any]]:
    """
    Get category profile for a document type or category.
    
    Args:
        document_type: Document type string (e.g., "SPA", "NDA")
        category: DocumentCategory enum value
    
    Returns:
        Category profile dictionary or None if not found
    """
    # Try document_type first
    if document_type:
        doc_type_upper = document_type.upper()
        if doc_type_upper in CATEGORY_PROFILES:
            return CATEGORY_PROFILES[doc_type_upper]
    
    # Try category
    if category:
        category_str = category.value.lower()
        if category_str in CATEGORY_PROFILES:
            return CATEGORY_PROFILES[category_str]
    
    return None


def get_required_aspects(document_type: Optional[str] = None, category: Optional[DocumentCategory] = None) -> List[str]:
    """
    Get required aspects for a document type or category.
    
    Args:
        document_type: Document type string
        category: DocumentCategory enum value
    
    Returns:
        List of required aspect names
    """
    profile = get_category_profile(document_type=document_type, category=category)
    if profile:
        return profile.get("required_aspects", [])
    return []


def get_validation_rules(document_type: Optional[str] = None, category: Optional[DocumentCategory] = None) -> List[str]:
    """
    Get validation rules for a document type or category.
    
    Args:
        document_type: Document type string
        category: DocumentCategory enum value
    
    Returns:
        List of validation rule names
    """
    profile = get_category_profile(document_type=document_type, category=category)
    if profile:
        return profile.get("validations", [])
    return []
