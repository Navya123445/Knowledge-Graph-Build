"""
Draft Generator Service

Generates legal document drafts (e.g., SPA indemnity sections) from Decision Atoms.
Uses LLM to create contextually intelligent drafts based on extracted Deal Facts.
"""

from typing import List, Dict, Any, Optional
from services.ontology.ontology_service import OntologyService
from services.ontology.policy_engine import PolicyEngine, PolicyViolation
from services.drafting.clause_reasoner import ClauseReasoner
from services.provenance.provenance_service import ProvenanceService
from services.generation.llm_service import LLMService
from config.schemas import DecisionAtom
from config.document_type_repository import (
    get_document_config, get_draft_type_for_document, 
    get_precedent_search_type, get_template_name, DraftType
)
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class DraftGenerator:
    """
    Generates legal document drafts from Decision Atoms.
    
    Core workflow:
    1. Get Decision Atoms from source document (LOI)
    2. Build structured prompt with Decision Atoms
    3. Generate draft using LLM
    4. Return formatted draft text
    """
    
    def __init__(
        self,
        ontology_service: Optional[OntologyService] = None,
        llm_service: Optional[LLMService] = None,
        policy_engine: Optional[PolicyEngine] = None,
        clause_reasoner: Optional[ClauseReasoner] = None,
        provenance_service: Optional[ProvenanceService] = None
    ):
        """
        Initialize Draft Generator.
        
        Args:
            ontology_service: Optional OntologyService instance
            llm_service: Optional LLMService instance
            policy_engine: Optional PolicyEngine instance
            clause_reasoner: Optional ClauseReasoner instance
            provenance_service: Optional ProvenanceService instance
        """
        self.ontology_service = ontology_service or OntologyService()
        self.llm_service = llm_service or LLMService()
        self.policy_engine = policy_engine or PolicyEngine()
        self.clause_reasoner = clause_reasoner or ClauseReasoner()
        self.provenance_service = provenance_service or ProvenanceService()
    
    def generate_draft(
        self,
        matter_id: str,
        source_document_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        user_id: Optional[str] = None,
        draft_type: Optional[DraftType] = None
    ) -> Dict[str, Any]:
        """
        Generate draft document based on source document type.
        
        This is the main method that automatically detects document type and generates
        the appropriate draft (Motion to Terminate, Motion to Rescind, Indemnity, etc.)
        
        Args:
            matter_id: Matter identifier
            source_document_id: Optional source document ID (if None, uses all Decision Atoms from matter)
            tenant_id: Optional tenant identifier for tenant-specific policies and isolation
            user_id: Optional user identifier for provenance tracking
            draft_type: Optional draft type override (if None, auto-detects from document)
        
        Returns:
            Dictionary with:
            - draft_text: Generated draft text
            - decision_atoms_used: List of Decision Atoms used
            - metadata: Generation metadata (timestamp, source, etc.)
        """
        logger.info(f"Generating draft for matter: {matter_id} (tenant: {tenant_id}, user: {user_id})")
        
        try:
            # Step 0: Detect document type and get configuration
            document_title = None
            document_type = None
            doc_config = None
            
            if source_document_id:
                doc_info = self.ontology_service.get_document_info(source_document_id)
                if doc_info:
                    document_title = doc_info.get("title")
                    document_type = doc_info.get("document_type")
                    doc_config = get_document_config(document_title=document_title, document_type=document_type)
                    logger.info(f"Detected document: '{document_title}' (type: {document_type})")
                    if doc_config:
                        logger.info(f"Document config: {doc_config.description}")
            
            # Determine draft type
            if draft_type is None:
                draft_type = get_draft_type_for_document(document_title, document_type)
            
            # Get precedent search type
            precedent_search_type = get_precedent_search_type(document_title, document_type)
            template_name = get_template_name(document_title, document_type)
            
            logger.info(f"Using draft type: {draft_type.value}, template: {template_name}, precedent search: {precedent_search_type}")
            
            # Step 1: Get Decision Atoms from source document or matter
            if source_document_id:
                logger.info(f"Getting Decision Atoms from source document: {source_document_id}")
                decision_atoms = self.ontology_service.get_document_terms(source_document_id)
            else:
                logger.info(f"Getting all Decision Atoms from matter: {matter_id}")
                decision_atoms = self.ontology_service.get_matter_deal_facts(matter_id, tenant_id=tenant_id)
            
            if not decision_atoms:
                logger.warning(f"No Decision Atoms found for matter {matter_id}. Generating generic draft.")
                decision_atoms = []
            
            # Step 2: Check Decision Atoms against policies (tenant-specific if tenant_id provided)
            logger.info("Checking Decision Atoms against policies...")
            policy_violations = self.policy_engine.evaluate_policy(
                decision_atoms,
                tenant_id=tenant_id
            )
            
            # Step 3: Detect clause dependencies and inconsistencies
            logger.info("Detecting clause dependencies...")
            dependencies = self.clause_reasoner.detect_dependencies(decision_atoms)
            inconsistencies = self.clause_reasoner.detect_inconsistencies(decision_atoms)
            
            # Step 4: Find precedent documents using hybrid search (structured + vector)
            logger.info(f"Finding precedent documents (type: {precedent_search_type}) using hybrid search...")
            source_terms = [
                {"name": atom.name, "value": atom.value}
                for atom in decision_atoms
            ]
            # Build query text from Decision Atoms for vector search
            query_text = " ".join([f"{atom.name}: {atom.value}" for atom in decision_atoms])
            precedents = self.ontology_service.find_precedent_documents(
                source_terms=source_terms,
                document_type=precedent_search_type,  # ✅ Use detected type, not hardcoded "SPA"
                query_text=query_text  # Enable hybrid search
            )
            logger.info(f"Found {len(precedents)} precedent documents (hybrid search)")
            
            # Step 5: Build prompt with Decision Atoms, policy constraints, and precedents
            # Use dynamic prompt builder from repository (not hardcoded methods)
            prompt = self._build_draft_prompt_dynamic(
                decision_atoms, 
                matter_id,
                doc_config=doc_config,
                document_title=document_title,
                policy_violations=policy_violations,
                inconsistencies=inconsistencies,
                precedents=precedents
            )
            
            # Step 6: Generate draft using LLM
            logger.info(f"Calling LLM to generate {draft_type.value} draft...")
            # Get system prompt from repository if available, otherwise use fallback
            system_prompt = doc_config.system_prompt if doc_config and doc_config.system_prompt else self._get_system_prompt_fallback(draft_type, template_name)
            max_tokens = 4000 if draft_type in [DraftType.INDEMNITY_SECTION, DraftType.MOTION_TO_TERMINATE, DraftType.MOTION_TO_RESCIND] else 3000
            
            draft_text = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=max_tokens
            )
            
            # Step 7: Log provenance (Decision Trace)
            logger.info("Logging draft generation provenance...")
            trace_id = self.provenance_service.log_draft_generation(
                matter_id=matter_id,
                source_document_id=source_document_id or "",
                draft_text=draft_text,
                decision_atoms=decision_atoms,
                policies_evaluated=[v.policy_id for v in policy_violations],
                policy_violations=policy_violations,
                precedents_referenced=precedents,
                generated_by="system",
                tenant_id=decision_atoms[0].tenant_id if decision_atoms else "default",
                metadata={
                    "draft_type": draft_type.value,
                    "template_name": template_name,
                    "dependencies": len(dependencies),
                    "inconsistencies": len(inconsistencies)
                }
            )
            
            # Step 8: Format and return result
            result = {
                "draft_text": draft_text,
                "decision_atoms_used": [
                    {
                        "name": atom.name,
                        "value": atom.value,
                        "value_type": atom.value_type,
                        "confidence": atom.confidence_score
                    }
                    for atom in decision_atoms
                ],
                "metadata": {
                    "matter_id": matter_id,
                    "source_document_id": source_document_id,
                    "generated_at": datetime.now().isoformat(),
                    "decision_atom_count": len(decision_atoms),
                    "draft_type": draft_type.value,
                    "template_name": template_name,
                    "document_title": document_title,
                    "document_type": document_type,
                    "trace_id": trace_id,
                    "policy_violations": [
                        {
                            "policy_id": v.policy_id,
                            "atom_name": v.decision_atom_name,
                            "severity": v.severity,
                            "message": v.message,
                            "suggested_fix": v.suggested_fix
                        }
                        for v in policy_violations
                    ],
                    "inconsistencies": [
                        {
                            "type": inc["type"],
                            "atoms": [inc["atom1"], inc["atom2"]],
                            "message": inc["message"],
                            "severity": inc["severity"]
                        }
                        for inc in inconsistencies
                    ],
                    "precedents_referenced": [
                        {
                            "document_id": p["document_id"],
                            "title": p["title"],
                            "similarity_score": p["similarity_score"],
                            "matched_atoms": p.get("matched_atoms", [])
                        }
                        for p in precedents
                    ]
                }
            }
            
            logger.info(f"✅ Draft generated successfully ({len(draft_text)} characters)")
            return result
            
        except Exception as e:
            logger.error(f"Error generating draft: {e}", exc_info=True)
            return {
                "draft_text": f"Error generating draft: {str(e)}",
                "decision_atoms_used": [],
                "metadata": {
                    "matter_id": matter_id,
                    "source_document_id": source_document_id,
                    "error": str(e),
                    "generated_at": datetime.now().isoformat()
                }
            }
    
    def generate_indemnity_draft(
        self,
        matter_id: str,
        source_document_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate SPA indemnity section draft from LOI Decision Atoms.
        
        This is a convenience method that calls generate_draft with DraftType.INDEMNITY_SECTION.
        Maintained for backward compatibility.
        
        Args:
            matter_id: Matter identifier
            source_document_id: Optional source document ID
            tenant_id: Optional tenant identifier
            user_id: Optional user identifier
        
        Returns:
            Dictionary with draft_text, decision_atoms_used, and metadata
        """
        return self.generate_draft(
            matter_id=matter_id,
            source_document_id=source_document_id,
            tenant_id=tenant_id,
            user_id=user_id,
            draft_type=DraftType.INDEMNITY_SECTION
        )
    
    def _build_draft_prompt_dynamic(
        self,
        decision_atoms: List[DecisionAtom],
        matter_id: str,
        doc_config: Optional[Any] = None,  # DocumentTypeConfig
        document_title: Optional[str] = None,
        policy_violations: Optional[List[PolicyViolation]] = None,
        inconsistencies: Optional[List[Dict[str, Any]]] = None,
        precedents: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """
        Build LLM prompt dynamically from repository configuration.
        
        This method uses the document_type_repository to get prompt templates,
        eliminating hardcoded methods. Any document type can be processed through
        the same code path by adding configuration to the repository.
        
        Args:
            decision_atoms: List of Decision Atoms to use
            matter_id: Matter identifier
            doc_config: DocumentTypeConfig from repository (contains prompt templates)
            document_title: Optional document title
            policy_violations: Optional policy violations
            inconsistencies: Optional inconsistencies
            precedents: Optional precedent documents
        
        Returns:
            Prompt string
        """
        # Format common sections
        atoms_section = self._format_decision_atoms(decision_atoms)
        policy_section = self._format_policy_violations(policy_violations) if policy_violations else ""
        inconsistency_section = self._format_inconsistencies(inconsistencies) if inconsistencies else ""
        precedent_section = self._format_precedents(precedents) if precedents else ""
        
            # If repository has a prompt template, use it dynamically
        if doc_config and doc_config.prompt_template:
            # Extract key facts if configured
            key_facts_section = ""
            if doc_config.key_facts_extractor:
                key_facts = []
                key_facts.append("## Key Deal Facts (USE THESE ACTUAL VALUES - DO NOT USE PLACEHOLDERS)")
                key_facts.append("")
                # Get currency from decision atoms if available
                currency_atom = next((a for a in decision_atoms if a.name == "currency"), None)
                currency = currency_atom.value if currency_atom else None
                
                missing_key_facts = []  # Track missing key facts for note in draft
                for atom_name, display_label in doc_config.key_facts_extractor.items():
                    atom = next((a for a in decision_atoms if a.name == atom_name), None)
                    if atom:
                        value_str = self._format_atom_value(atom, currency=currency)
                        key_facts.append(f"- **{display_label}**: `{value_str}`")
                        # Add context if available
                        if atom.metadata and isinstance(atom.metadata, dict):
                            context = atom.metadata.get("context", "")
                            if context:
                                key_facts.append(f"  - Context: {context}")
                    else:
                        # Show that this key fact is missing
                        key_facts.append(f"- **{display_label}**: *Not extracted - will use standard market terms*")
                        missing_key_facts.append(display_label)
                if len(key_facts) > 2:  # More than just header
                    key_facts.append("")
                    key_facts.append("**IMPORTANT**: Use the actual values shown above. Replace any placeholders in the draft with these actual values.")
                    if missing_key_facts:
                        key_facts.append("")
                        key_facts.append(f"**NOTE**: The following key facts were not extracted from the LOI and will use standard market terms: {', '.join(missing_key_facts)}")
                        key_facts.append("When drafting, explicitly note in the draft that these terms are standard market terms as the LOI did not specify them.")
                    key_facts_section = "\n".join(key_facts)
                else:
                    key_facts_section = "*No key facts extracted - use standard placeholders*"
            
            # Build prompt from template with placeholders
            # Use safe formatting to handle missing placeholders
            try:
                prompt = doc_config.prompt_template.format(
                    atoms_section=atoms_section,
                    policy_section=policy_section or "",
                    inconsistency_section=inconsistency_section or "",
                    precedent_section=precedent_section or "",
                    key_facts_section=key_facts_section or "",
                    matter_id=matter_id,
                    document_title=document_title or "Document",
                    instructions=doc_config.instructions or ""
                )
                return prompt
            except KeyError as e:
                logger.warning(f"Prompt template has missing placeholder: {e}. Using fallback.")
                # Fall through to fallback
        
        # Fallback: Use generic template if no repository template
        return self._build_generic_prompt_fallback(
            decision_atoms, matter_id,
            policy_violations, inconsistencies, precedents
        )
    
    def _build_generic_prompt_fallback(
        self,
        decision_atoms: List[DecisionAtom],
        matter_id: str,
        policy_violations: Optional[List[PolicyViolation]] = None,
        inconsistencies: Optional[List[Dict[str, Any]]] = None,
        precedents: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """Build generic prompt fallback when no repository template is available"""
        atoms_section = self._format_decision_atoms(decision_atoms)
        policy_section = self._format_policy_violations(policy_violations) if policy_violations else ""
        inconsistency_section = self._format_inconsistencies(inconsistencies) if inconsistencies else ""
        precedent_section = self._format_precedents(precedents) if precedents else ""
        
        prompt = f"""You are an expert legal drafter. Generate a comprehensive legal document based on the following extracted facts.

## Extracted Facts (Decision Atoms)

{atoms_section}

{policy_section}

{inconsistency_section}

{precedent_section}

## Instructions

Generate a complete legal document draft that:
1. Incorporates all relevant facts from the Decision Atoms above
2. Addresses any policy violations or inconsistencies noted
3. Follows standard legal drafting conventions
4. Uses clear, professional legal language
5. Is internally consistent and well-structured

## Output Format

Return the draft as structured markdown with clear section headings.

Generate the draft now:"""
        
        return prompt
    
    def _format_atom_value(self, atom: DecisionAtom, currency: Optional[str] = None) -> str:
        """
        Format Decision Atom value for display in prompts.
        
        Handles:
        - Monetary values: formats with currency and thousands separators
        - Float values: formats with appropriate decimal places
        - Dates: preserves date format
        - Other types: converts to string
        
        Args:
            atom: DecisionAtom object
            currency: Optional currency code (EUR, USD, etc.)
        
        Returns:
            Formatted value string
        """
        value = atom.value
        
        # Handle monetary values
        monetary_terms = ['purchase_price', 'base_purchase_price', 'enterprise_value', 
                         'basket_amount', 'de_minimis', 'escrow_amount', 'cap_amount',
                         'investment_amount', 'valuation']
        
        if atom.name in monetary_terms and atom.value_type == "float":
            if value is not None:
                # Format with thousands separators and 2 decimal places
                formatted_value = f"{float(value):,.2f}"
                # Add currency if available
                if currency:
                    return f"{currency} {formatted_value}"
                else:
                    return formatted_value
        
        # Handle percentage values
        if atom.name in ['cap_percent', 'escrow_percent'] and atom.value_type == "float":
            if value is not None:
                return f"{float(value):.1f}%"
        
        # Handle float values (general)
        if atom.value_type == "float" and value is not None:
            # Check if it's a whole number
            if float(value) == int(float(value)):
                return str(int(float(value)))
            else:
                return f"{float(value):.2f}"
        
        # Handle int values
        if atom.value_type == "int" and value is not None:
            return str(int(value))
        
        # Handle boolean values
        if atom.value_type == "boolean":
            return "Yes" if value else "No"
        
        # Handle dates
        if "date" in atom.name.lower() and isinstance(value, str):
            return value
        
        # Default: convert to string
        return str(value) if value is not None else "N/A"
    
    def _format_decision_atoms(self, decision_atoms: List[DecisionAtom]) -> str:
        """
        Format Decision Atoms for inclusion in prompt with context and narrative detail.
        
        This enhanced formatting includes:
        - Context from metadata if available
        - Narrative expansion of facts
        - Connection to legal arguments
        - Detailed value descriptions
        
        Args:
            decision_atoms: List of Decision Atoms
        
        Returns:
            Formatted string with enhanced detail
        """
        if not decision_atoms:
            return "No specific facts provided. Use standard legal terms and practices."
        
        formatted = []
        formatted.append("## Extracted Decision Atoms (Use These Actual Values - DO NOT Use Placeholders)")
        formatted.append("")
        
        # Get currency from decision atoms if available
        currency_atom = next((a for a in decision_atoms if a.name == "currency"), None)
        currency = currency_atom.value if currency_atom else None
        
        for atom in decision_atoms:
            value_str = self._format_atom_value(atom, currency=currency)
            
            # Build atom entry with value
            atom_entry = f"- **{atom.name}**: `{value_str}` ({atom.value_type})"
            
            # Add confidence if low
            if atom.confidence_score < 0.8:
                atom_entry += f" [confidence: {atom.confidence_score:.2f}]"
            
            formatted.append(atom_entry)
            
            # Add context from metadata if available
            if atom.metadata and isinstance(atom.metadata, dict):
                context = atom.metadata.get("context", "")
                if context:
                    formatted.append(f"  - **Context**: {context}")
                    formatted.append(f"  - **Use in narrative**: Incorporate this context into the Statement of Facts")
            
            # Add source information
            if atom.source_ref:
                formatted.append(f"  - **Source**: Extracted from {atom.source_type} (clause: {atom.source_ref})")
            
            formatted.append("")  # Blank line between atoms
        
        formatted.append("## Instructions for Using Decision Atoms")
        formatted.append("")
        formatted.append("1. **Replace ALL placeholders** with actual values from Decision Atoms above")
        formatted.append("2. **Use actual names, dates, locations** - do NOT use [Respondent's Name], [A-Number], etc.")
        formatted.append("3. **Expand into narrative**: Convert each Decision Atom into detailed narrative sentences")
        formatted.append("4. **Connect to legal arguments**: Reference specific Decision Atoms when making legal points")
        formatted.append("5. **Include context**: If context is provided for a Decision Atom, incorporate it into the narrative")
        formatted.append("")
        
        return "\n".join(formatted)
    
    def _format_policy_violations(self, violations: List[PolicyViolation]) -> str:
        """Format policy violations for prompt."""
        if not violations:
            return ""
        
        formatted = ["## Policy Violations (Please Address)"]
        for v in violations:
            formatted.append(f"- **{v.decision_atom_name}** = {v.decision_atom_value} violates policy: {v.condition_expression}")
            formatted.append(f"  - Severity: {v.severity}")
            if v.suggested_fix:
                formatted.append(f"  - Suggested Fix: {v.suggested_fix}")
        
        formatted.append("\nIMPORTANT: When drafting, consider these policy violations and incorporate suggested fixes where appropriate.")
        return "\n".join(formatted)
    
    def _format_inconsistencies(self, inconsistencies: List[Dict[str, Any]]) -> str:
        """Format inconsistencies for prompt."""
        if not inconsistencies:
            return ""
        
        formatted = ["## Inconsistencies Detected (Please Review)"]
        for inc in inconsistencies:
            formatted.append(f"- {inc['message']}")
            formatted.append(f"  - Severity: {inc['severity']}")
        
        formatted.append("\nIMPORTANT: Review these inconsistencies and ensure the draft is internally consistent.")
        return "\n".join(formatted)
    
    def _format_precedents(self, precedents: List[Dict[str, Any]]) -> str:
        """
        Format precedent documents with case law examples and regulatory citations.
        
        Enhanced to include:
        - Case law citations from precedents
        - Regulatory citation examples
        - Structural guidance
        - Legal argument patterns
        """
        if not precedents:
            # Provide default case law and regulatory examples if no precedents found
            return """## Precedent Case Law and Regulatory Citations (Reference Examples)

### Relevant Case Law for Motion to Terminate:
- *Waldron v. I.N.S.*, 17 F.3d 511, 518 (2d Cir. 1993) - Regulatory violations invalidate proceedings
- *Montilla v. I.N.S.*, 926 F.2d 162, 167 (2d Cir. 1991) - Internal procedures must be followed
- *Rajah v. Mukasey*, 544 F.3d 427, 446 (2d Cir. 2008) - Egregious violations shock conscience
- *Niz-Chavez v. Garland*, 141 S. Ct. 1474 (2021) - Defective NTA deprives jurisdiction
- Matter of Garcia-Flores, 17 I. & N. Dec. 325, 329 (BIA 1980) - Prejudice presumption
- Matter of Mejia, 16 I. & N. Dec. 6, 8 (BIA 1976) - I-213 admissibility
- Matter of Davila, 15 I. & N. Dec. 781, 782 (BIA 1976) - Public records exception
- Gomez-Gomez, 23 I&N Dec. 524 (BIA 2002) - I-213 reliability requirements
- Ponce-Hernandez, 22 I&N Dec. 785 (BIA 1999) - Detailed I-213 requirements

### Relevant Regulations:
- 8 CFR §§ 236.3(h), 1236.3(h) - Notice of Rights for juveniles
- 8 CFR § 1003.15 - Notice to Appear requirements
- 8 CFR § 1003.32 - Service requirements
- 8 CFR § 1003.23(b)(4)(ii) - Rescission of in absentia orders
- INA § 240(b)(5)(C) - In absentia order rescission
- INA § 212(a)(6)(A)(i) - Unlawful presence

### Legal Argument Structure:
1. State multiple grounds for termination
2. Cite specific regulations and case law for each ground
3. Analyze how facts support each legal theory
4. Connect violations to Due Process rights
5. Explain prejudice analysis
6. Request termination based on all grounds

IMPORTANT: Use these citations as examples. Adapt them to your specific facts and include additional relevant case law as appropriate."""
        
        formatted = ["## Precedent Documents with Case Law and Regulatory Citations"]
        formatted.append("")
        
        for i, prec in enumerate(precedents[:3], 1):  # Include top 3 precedents
            formatted.append(f"### Precedent {i}: {prec.get('title', 'Unknown')}")
            formatted.append(f"- Similarity Score: {prec.get('similarity_score', 0):.2f}")
            formatted.append(f"- Matched Decision Atoms: {', '.join(prec.get('matched_atoms', []))}")
            formatted.append("")
            
            # Extract case citations from precedent content
            clauses = prec.get('clauses', [])
            case_citations = []
            regulatory_citations = []
            
            for clause in clauses[:3]:  # Check first 3 clauses
                content = clause.get('content', '')
                if content:
                    # Look for case citations (patterns like "v.", "F.3d", "I. & N. Dec.", etc.)
                    import re
                    # Pattern for case citations: Name v. Name, volume reporter page (court year)
                    case_pattern = r'([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\s+v\.\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*),\s+(\d+)\s+([A-Z]\.?\d+[a-z]?)\s+(\d+)\s+\(([^)]+)\s+(\d{4})\)'
                    cases = re.findall(case_pattern, content)
                    for case in cases[:2]:  # Limit to 2 per clause
                        case_citations.append(f"*{case[0]}*, {case[1]} {case[2]} {case[3]} ({case[4]} {case[5]})")
                    
                    # Pattern for regulations: 8 CFR § or INA §
                    reg_pattern = r'(8\s+CFR|INA)\s+§§?\s*([\d\.]+(?:\s*,\s*[\d\.]+)*)'
                    regs = re.findall(reg_pattern, content)
                    for reg in regs[:2]:  # Limit to 2 per clause
                        regulatory_citations.append(f"{reg[0]} §{'§' if ',' in reg[1] else ''} {reg[1]}")
            
            # Include case citations found
            if case_citations:
                formatted.append("**Case Citations Found in Precedent:**")
                for citation in set(case_citations[:5]):  # Unique citations, max 5
                    formatted.append(f"  - {citation}")
                formatted.append("")
            
            # Include regulatory citations found
            if regulatory_citations:
                formatted.append("**Regulatory Citations Found in Precedent:**")
                for citation in set(regulatory_citations[:5]):  # Unique citations, max 5
                    formatted.append(f"  - {citation}")
                formatted.append("")
            
            # Include relevant clauses from precedent
            if clauses:
                formatted.append(f"**Relevant Clauses ({len(clauses)}):**")
                for clause in clauses[:2]:  # Include first 2 clauses
                    formatted.append(f"  - {clause.get('clause_type', 'unknown')}: {clause.get('title', 'No title')}")
                    if clause.get('content'):
                        # Extract key legal arguments from clause
                        content_preview = clause['content'][:500]
                        formatted.append(f"    Preview: {content_preview}...")
                formatted.append("")
        
        # Add default case law if no citations found in precedents
        if not case_citations and not regulatory_citations:
            formatted.append("**Note**: No specific citations found in precedents. Use standard case law:")
            formatted.append("  - *Waldron v. I.N.S.*, 17 F.3d 511 (2d Cir. 1993)")
            formatted.append("  - *Niz-Chavez v. Garland*, 141 S. Ct. 1474 (2021)")
            formatted.append("  - 8 CFR §§ 236.3(h), 1236.3(h)")
            formatted.append("  - 8 CFR § 1003.15")
            formatted.append("")
        
        formatted.append("**IMPORTANT**:")
        formatted.append("1. Use these precedents as reference for structure, style, and legal argument patterns")
        formatted.append("2. Adapt case citations to your specific legal theories")
        formatted.append("3. Include additional relevant case law beyond what's shown here")
        formatted.append("4. Follow the legal argument structure from precedents")
        formatted.append("5. Use regulatory citations appropriate to your specific grounds for termination")
        
        return "\n".join(formatted)
    
    def _get_system_prompt_fallback(self, draft_type: DraftType = DraftType.GENERIC, template_name: str = "generic") -> str:
        """
        Get system prompt fallback when repository doesn't provide one.
        
        This is a fallback method. The preferred approach is to have system_prompt
        in the DocumentTypeConfig in the repository.
        
        Args:
            draft_type: Type of draft being generated
            template_name: Template name identifier
        
        Returns:
            System prompt string
        """
        # Generic fallback - repository should provide specific prompts
        return """You are an expert legal drafter. Generate precise, well-structured legal documents 
that follow standard legal conventions and use appropriate terminology.
Return only the draft text, formatted as markdown. Do not include explanatory text before or after the draft."""


class IndemnityDraftTemplate:
    """
    Template structure for indemnity drafts.
    
    Provides a standard structure that can be filled with Decision Atoms.
    """
    
    @staticmethod
    def get_section_structure() -> Dict[str, List[str]]:
        """
        Get standard section structure for indemnity draft.
        
        Returns:
            Dictionary mapping section names to subsection lists
        """
        return {
            "Indemnification": [
                "Indemnification Obligations",
                "Scope of Indemnifiable Claims",
                "Indemnification Procedures"
            ],
            "Limitations on Indemnification": [
                "Survival Periods",
                "Basket and Deductible",
                "Cap on Indemnification",
                "De Minimis Threshold"
            ],
            "Escrow Provisions": [
                "Escrow Amount",
                "Escrow Duration",
                "Release Conditions"
            ],
            "General Provisions": [
                "Notice Requirements",
                "Governing Law",
                "Dispute Resolution"
            ]
        }

