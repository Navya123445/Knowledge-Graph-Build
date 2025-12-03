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
    
    def generate_indemnity_draft(
        self,
        matter_id: str,
        source_document_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate SPA indemnity section draft from LOI Decision Atoms.
        
        This is the core method for the LOI → SPA indemnity workflow.
        
        Args:
            matter_id: Matter identifier
            source_document_id: Optional source document ID (if None, uses all Decision Atoms from matter)
            tenant_id: Optional tenant identifier for tenant-specific policies and isolation
            user_id: Optional user identifier for provenance tracking
        
        Returns:
            Dictionary with:
            - draft_text: Generated draft text
            - decision_atoms_used: List of Decision Atoms used
            - metadata: Generation metadata (timestamp, source, etc.)
        """
        logger.info(f"Generating indemnity draft for matter: {matter_id} (tenant: {tenant_id}, user: {user_id})")
        
        try:
            # Step 1: Get Decision Atoms from source document or matter
            if source_document_id:
                logger.info(f"Getting Decision Atoms from source document: {source_document_id}")
                decision_atoms = self.ontology_service.get_document_terms(source_document_id)
            else:
                logger.info(f"Getting all Decision Atoms from matter: {matter_id}")
                decision_atoms = self.ontology_service.get_matter_deal_facts(matter_id, tenant_id=tenant_id)
            
            if not decision_atoms:
                logger.warning(f"No Decision Atoms found for matter {matter_id}. Generating generic draft.")
                # Still generate draft, but with placeholder note
                decision_atoms = []
            
            # Step 2: Check Decision Atoms against policies (tenant-specific if tenant_id provided)
            logger.info("Checking Decision Atoms against policies...")
            policy_violations = self.policy_engine.evaluate_policy(
                decision_atoms,
                tenant_id=tenant_id  # Pass tenant_id for tenant-specific policies
            )
            
            # Step 3: Detect clause dependencies and inconsistencies
            logger.info("Detecting clause dependencies...")
            dependencies = self.clause_reasoner.detect_dependencies(decision_atoms)
            inconsistencies = self.clause_reasoner.detect_inconsistencies(decision_atoms)
            
            # Step 4: Find precedent documents
            logger.info("Finding precedent documents...")
            source_terms = [
                {"name": atom.name, "value": atom.value}
                for atom in decision_atoms
            ]
            precedents = self.ontology_service.find_precedent_documents(
                source_terms=source_terms,
                document_type="SPA"
            )
            logger.info(f"Found {len(precedents)} precedent documents")
            
            # Step 5: Build prompt with Decision Atoms, policy constraints, and precedents
            prompt = self._build_draft_prompt(
                decision_atoms, 
                matter_id,
                policy_violations=policy_violations,
                inconsistencies=inconsistencies,
                precedents=precedents
            )
            
            # Step 6: Generate draft using LLM
            logger.info("Calling LLM to generate indemnity draft...")
            draft_text = self.llm_service.generate_text(
                prompt=prompt,
                system_prompt=self._get_system_prompt(),
                max_tokens=4000  # Increased for longer indemnity sections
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
                    "draft_type": "indemnity_section",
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
                    "draft_type": "indemnity_section",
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
            logger.error(f"Error generating indemnity draft: {e}", exc_info=True)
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
    
    def _build_draft_prompt(
        self,
        decision_atoms: List[DecisionAtom],
        matter_id: str,
        policy_violations: Optional[List[PolicyViolation]] = None,
        inconsistencies: Optional[List[Dict[str, Any]]] = None,
        precedents: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """
        Build LLM prompt for draft generation.
        
        Includes:
        - All Decision Atoms in structured format
        - Instructions for indemnity, limitations, survival, escrow sections
        - Legal drafting style guidelines
        
        Args:
            decision_atoms: List of Decision Atoms to use
            matter_id: Matter identifier
        
        Returns:
            Prompt string
        """
        # Format Decision Atoms for prompt
        atoms_section = self._format_decision_atoms(decision_atoms)
        
        # Format policy violations
        policy_section = ""
        if policy_violations:
            policy_section = self._format_policy_violations(policy_violations)
        
        # Format inconsistencies
        inconsistency_section = ""
        if inconsistencies:
            inconsistency_section = self._format_inconsistencies(inconsistencies)
        
        # Format precedents
        precedent_section = ""
        if precedents:
            precedent_section = self._format_precedents(precedents)
        
        prompt = f"""You are an expert legal drafter specializing in M&A transactions. Generate a comprehensive indemnity section for a Stock Purchase Agreement (SPA) based on the following Deal Facts extracted from a Letter of Intent (LOI).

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

Generate the indemnity section now:"""
        
        return prompt
    
    def _format_decision_atoms(self, decision_atoms: List[DecisionAtom]) -> str:
        """
        Format Decision Atoms for inclusion in prompt.
        
        Args:
            decision_atoms: List of Decision Atoms
        
        Returns:
            Formatted string
        """
        if not decision_atoms:
            return "No specific Deal Facts provided. Use standard market terms for mid-market M&A transactions."
        
        formatted = []
        for atom in decision_atoms:
            value_str = str(atom.value)
            if atom.value_type == "float" and "." in value_str:
                # Format floats nicely
                value_str = f"{float(atom.value):.2f}"
            
            formatted.append(f"- **{atom.name}**: {value_str} ({atom.value_type})")
            if atom.confidence_score < 0.8:
                formatted[-1] += f" [confidence: {atom.confidence_score:.2f}]"
        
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
        """Format precedent documents for prompt."""
        if not precedents:
            return ""
        
        formatted = ["## Precedent Documents (Reference for Style and Structure)"]
        
        for i, prec in enumerate(precedents[:3], 1):  # Include top 3 precedents
            formatted.append(f"\n### Precedent {i}: {prec.get('title', 'Unknown')}")
            formatted.append(f"- Similarity Score: {prec.get('similarity_score', 0):.2f}")
            formatted.append(f"- Matched Decision Atoms: {', '.join(prec.get('matched_atoms', []))}")
            
            # Include relevant clauses from precedent
            clauses = prec.get('clauses', [])
            if clauses:
                formatted.append(f"- Relevant Clauses ({len(clauses)}):")
                for clause in clauses[:2]:  # Include first 2 clauses
                    formatted.append(f"  - {clause.get('clause_type', 'unknown')}: {clause.get('title', 'No title')}")
                    if clause.get('content'):
                        formatted.append(f"    Preview: {clause['content'][:200]}...")
        
        formatted.append("\nIMPORTANT: Use these precedents as reference for style, structure, and language. Align your draft with similar deals while incorporating the specific Deal Facts provided above.")
        return "\n".join(formatted)
    
    def _get_system_prompt(self) -> str:
        """
        Get system prompt for LLM.
        
        Returns:
            System prompt string
        """
        return """You are an expert legal drafter with deep expertise in M&A transactions, specifically Stock Purchase Agreements and indemnity provisions. 

Your task is to generate precise, legally sound indemnity sections that:
1. Accurately reflect the Deal Facts (Decision Atoms) provided
2. Follow standard M&A drafting conventions
3. Are consistent and internally coherent
4. Use clear, professional legal language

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

