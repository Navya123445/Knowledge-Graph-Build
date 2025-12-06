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
    "loi": DocumentTypeConfig(
        input_types=["LOI", "Letter of Intent", "Letter of Intent to Purchase"],
        category=DocumentCategory.MA,
        draft_type=DraftType.INDEMNITY_SECTION,
        precedent_search_type="SPA",
        template_name="indemnity_section",
        description="Letter of Intent → SPA Indemnity Section",
        system_prompt="""You are an expert legal drafter with deep expertise in M&A transactions, specifically Stock Purchase Agreements and indemnity provisions. 

Your task is to generate precise, legally sound indemnity sections that:
1. Accurately reflect the Deal Facts (Decision Atoms) provided - USE ACTUAL VALUES, NOT PLACEHOLDERS
2. Follow standard M&A drafting conventions
3. Are consistent and internally coherent
4. Use clear, professional legal language
5. Replace ALL placeholders with actual extracted values from Decision Atoms

CRITICAL: If a Decision Atom value is provided (e.g., purchase_price, cap_percent, basket_amount), you MUST use that exact value in the draft. Do NOT use placeholders like [cap_percent] or [basket_amount] if the value is available in the Deal Facts.

Return only the draft text, formatted as markdown. Do not include explanatory text before or after the draft.""",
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
        prompt_template="""You are an expert legal drafter specializing in M&A transactions. Generate a comprehensive indemnity section for a Stock Purchase Agreement (SPA) based on the following Deal Facts extracted from a Letter of Intent (LOI).

## Key Deal Facts

{key_facts_section}

## All Extracted Deal Facts (Decision Atoms)

{atoms_section}

{policy_section}

{inconsistency_section}

{precedent_section}

## CRITICAL INSTRUCTIONS - Follow These Requirements Strictly

### 1. **USE ACTUAL VALUES - NO PLACEHOLDERS**
   - If a Decision Atom value is provided in the Deal Facts above, you MUST use that exact value
   - Do NOT use placeholders like [cap_percent], [basket_amount], [purchase_price] if the value is available
   - For monetary values, format them properly (e.g., EUR 103,650,423.50, not EUR 103.0)
   - For percentages, use the actual percentage (e.g., 10%, not [cap_percent]%)
   - For time periods, use the actual months (e.g., 18 months, not [survival_general_months] months)

### 2. **Indemnification Clause**
   - Indemnification obligations of the Sellers
   - Scope of indemnifiable claims
   - **Cap on Indemnification**: 
     * If cap_percent is provided, calculate the cap amount as: cap_percent% of purchase_price (or base_purchase_price)
     * Use the actual calculated amount (e.g., "EUR 10,365,042.35" if cap_percent is 10% and purchase_price is EUR 103,650,423.50)
     * Include language: "The Sellers' aggregate liability for indemnifiable claims shall not exceed [ACTUAL CAP AMOUNT], which represents [ACTUAL CAP PERCENT]% of the Base Purchase Price."
   - **Basket Provisions**:
     * If basket_amount is provided, use the actual amount (e.g., "EUR 500,000", not "[basket_amount]")
     * If basket_type is provided, use the actual type (e.g., "deductible basket", "first dollar basket", or "tipping basket")
     * Include appropriate language based on basket_type

### 3. **Limitations on Indemnification**
   - **Survival Periods**:
     * If survival_general_months is provided, use the actual number (e.g., "18 months", not "[survival_general_months] months")
     * If survival_fundamental_months is provided, use the actual number (e.g., "36 months", not "[survival_fundamental_months] months")
     * Include language: "The indemnification obligations of the Sellers shall survive for a period of [ACTUAL NUMBER] months following the Closing Date..."
   - De minimis threshold if specified (use actual amount if provided)
   - Knowledge qualifiers if applicable

### 4. **Escrow Provisions**
   - **Escrow Amount**:
     * If escrow_percent is provided, calculate: escrow_percent% of purchase_price (or base_purchase_price)
     * Use the actual calculated amount (e.g., "EUR 10,365,042.35" if escrow_percent is 10% and purchase_price is EUR 103,650,423.50)
     * Include language: "An amount equal to [ACTUAL ESCROW AMOUNT], which represents [ACTUAL ESCROW PERCENT]% of the Base Purchase Price, shall be held in escrow..."
   - Escrow duration if specified (use actual months if escrow_duration is provided)
   - Release conditions

### 5. **General Provisions**
   - Notice requirements (use actual period if notice_period is provided)
   - Governing law (use actual jurisdiction if governing_law is provided, e.g., "Sweden", not "[governing_law]")
   - Dispute resolution (use actual method if dispute_resolution is provided, e.g., "arbitration in Stockholm under the SCC Arbitration Institute Rules", not "[dispute_resolution]")

### 6. **Purchase Price References**
   - Always reference the actual purchase_price (or base_purchase_price) when calculating percentages
   - Format monetary values with proper currency and thousands separators (e.g., "EUR 103,650,423.50")
   - Use the currency from the Deal Facts if provided

### 7. **Handling Missing Values - Standard Market Terms**
   - If a key fact is NOT provided in the Deal Facts above (marked as "Not extracted"), use standard market terms for mid-market M&A transactions
   - **CRITICAL**: When using standard market terms, you MUST explicitly note this in the draft
   - Add a note at the end of the relevant section, for example:
     * "The following terms are standard market terms as the LOI did not specify: [list the terms]"
     * Or: "The cap percentage, basket amount, and survival periods set forth above are standard market terms, as these were not specified in the LOI."
   - Standard market terms for mid-market M&A typically include:
     * Cap: 10-15% of purchase price
     * Basket: EUR 500,000 - EUR 1,000,000 (deductible basket)
     * Survival: 18-24 months (general), 36 months (fundamental warranties)
     * Escrow: 10-15% of purchase price for 12-18 months
     * De minimis: EUR 100,000 - EUR 250,000

## Drafting Style

- Use precise, clear legal language
- Follow standard M&A indemnity drafting conventions
- Include appropriate definitions and cross-references
- Ensure consistency across all sections
- **CRITICAL**: Replace ALL placeholders with actual values from Decision Atoms
- **CRITICAL**: When using standard market terms (because values are missing), explicitly note this in the draft
- If a Decision Atom is not provided, use standard market terms for mid-market M&A transactions, but clearly indicate it's a standard term

## Output Format

Return the draft as structured markdown with clear section headings:
- Use ## for main sections (e.g., "## Indemnification")
- Use ### for subsections
- Use numbered lists for detailed provisions
- Include placeholders like [Seller] and [Buyer] for party names ONLY if seller/buyer names are not in Deal Facts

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

Generate the indemnity section now. Remember: USE ACTUAL VALUES FROM DEAL FACTS, NOT PLACEHOLDERS:""",
        instructions="Generate an indemnity section for a Stock Purchase Agreement based on the Deal Facts extracted from the Letter of Intent. Use actual values from Decision Atoms, not placeholders."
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
        instructions="Generate an indemnity section for a Stock Purchase Agreement based on the extracted Deal Facts."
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
        Document type key (e.g., "form_i862", "loi") or None
    """
    # Combine title and type for matching
    search_text = f"{document_title} {document_type or ''}".lower()
    
    # Check each mapping
    for doc_key, config in DOCUMENT_TYPE_MAPPINGS.items():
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

