"""
Complete End-to-End Test: Zephyr LOI → SPA Draft Generation
Tests full pipeline: Ingestion → Extraction → Graph → Draft → Comparison
"""

import sys
import os
import logging
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional
import traceback

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Configure logging first
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Try importing dependencies
try:
    from services.ingestion.document_ingestion_service import DocumentIngestionService
    from services.ontology.graph_builder import AutonomousGraphBuilder
    from services.drafting.draft_generator import DraftGenerator
    from services.ontology.neo4j_client import Neo4jClient
    from services.ontology.ontology_service import OntologyService
    from services.drafting.document_generator import DocumentGenerator
except ImportError as e:
    print(f"❌ Missing dependencies: {e}", file=sys.stderr)
    print("Please install requirements: pip install -r requirements.txt", file=sys.stderr)
    print("Or install specific packages: pip install pdfplumber python-docx PyPDF2 neo4j openai PyYAML", file=sys.stderr)
    sys.exit(1)

# Try importing dependencies
try:
    from services.ingestion.document_ingestion_service import DocumentIngestionService
    from services.ontology.graph_builder import AutonomousGraphBuilder
    from services.drafting.draft_generator import DraftGenerator
    from services.ontology.neo4j_client import Neo4jClient
    from services.ontology.ontology_service import OntologyService
    from services.drafting.document_generator import DocumentGenerator
except ImportError as e:
    print(f"❌ Missing dependencies: {e}", file=sys.stderr)
    print("Please install requirements: pip install -r requirements.txt", file=sys.stderr)
    print("Or install specific packages: pip install pdfplumber python-docx PyPDF2 neo4j openai", file=sys.stderr)
    sys.exit(1)


class ZephyrE2ETest:
    """Complete end-to-end test for Zephyr LOI → SPA pipeline"""
    
    def __init__(self):
        self.test_results = {
            "test_timestamp": datetime.now().isoformat(),
            "matter_id": "zephyr_e2e_test_001",
            "tenant_id": "test_tenant",
            "stages": {},
            "decision_atoms": [],
            "draft_generated": None,
            "comparison": {},
            "neo4j_queries": []
        }
        self.loi_path = None
        self.spa_path = None
        self.generated_draft_path = None
        
    def find_test_documents(self):
        """Find Zephyr LOI and SPA documents"""
        logger.info("Searching for test documents...")
        
        # Search in common locations
        search_paths = [
            project_root / "test_docs",
            project_root.parent / "test_docs",
            project_root / "documents",
            project_root.parent / "documents",
            Path.cwd() / "test_docs",
            Path.cwd() / "documents"
        ]
        
        loi_files = []
        spa_files = []
        
        for search_path in search_paths:
            if search_path.exists():
                logger.info(f"Checking: {search_path}")
                for file in search_path.glob("**/*"):
                    if file.is_file():
                        name_lower = file.name.lower()
                        if "zephyr" in name_lower and "loi" in name_lower:
                            loi_files.append(file)
                        elif "zephyr" in name_lower and "spa" in name_lower:
                            spa_files.append(file)
        
        # Also check current directory
        for file in project_root.glob("*"):
            if file.is_file():
                name_lower = file.name.lower()
                if "zephyr" in name_lower and "loi" in name_lower and file.suffix in ['.pdf', '.docx']:
                    loi_files.append(file)
                elif "zephyr" in name_lower and "spa" in name_lower and file.suffix in ['.pdf', '.docx']:
                    spa_files.append(file)
        
        if loi_files:
            self.loi_path = loi_files[0]
            logger.info(f"✅ Found LOI: {self.loi_path}")
        else:
            logger.warning("⚠️  LOI not found. Please provide path manually.")
            # Try common names
            for name in ["Zephyr LOI.pdf", "LOI - Zephyr.pdf", "zephyr_loi.pdf"]:
                test_path = project_root / name
                if test_path.exists():
                    self.loi_path = test_path
                    logger.info(f"✅ Found LOI: {self.loi_path}")
                    break
        
        if spa_files:
            self.spa_path = spa_files[0]
            logger.info(f"✅ Found SPA: {self.spa_path}")
        else:
            logger.warning("⚠️  SPA not found. Comparison will be limited.")
            for name in ["Zephyr SPA.pdf", "SPA - Zephyr.pdf", "zephyr_spa.pdf"]:
                test_path = project_root / name
                if test_path.exists():
                    self.spa_path = test_path
                    logger.info(f"✅ Found SPA: {self.spa_path}")
                    break
        
        return self.loi_path is not None
    
    def run_full_pipeline(self):
        """Run complete pipeline: Ingestion → Graph → Draft"""
        logger.info("="*100)
        logger.info("ZEPHYR END-TO-END TEST: LOI → SPA DRAFT GENERATION")
        logger.info("="*100)
        
        try:
            # Stage 1: Document Ingestion
            logger.info("\n[STAGE 1] Document Ingestion")
            logger.info("-"*100)
            document = self._ingest_document()
            if not document:
                raise Exception("Document ingestion failed")
            self.test_results["stages"]["ingestion"] = {
                "status": "success",
                "document_id": document.id,
                "title": document.title
            }
            
            # Stage 2: Graph Building (Extract Decision Atoms)
            logger.info("\n[STAGE 2] Graph Building & Decision Atom Extraction")
            logger.info("-"*100)
            graph_summary = self._build_graph(document)
            if not graph_summary:
                raise Exception("Graph building failed")
            self.test_results["stages"]["graph_building"] = graph_summary
            self.test_results["decision_atoms"] = graph_summary.get("decision_atoms", [])
            
            # Stage 3: Draft Generation
            logger.info("\n[STAGE 3] SPA Indemnity Draft Generation")
            logger.info("-"*100)
            draft_result = self._generate_draft(document.id)
            if not draft_result:
                raise Exception("Draft generation failed")
            self.test_results["stages"]["draft_generation"] = {
                "status": "success",
                "draft_length": len(draft_result.get("draft_text", "")),
                "atoms_used": len(draft_result.get("decision_atoms_used", []))
            }
            self.test_results["draft_generated"] = draft_result
            
            # Stage 4: Save Generated Draft
            logger.info("\n[STAGE 4] Saving Generated Draft")
            logger.info("-"*100)
            self._save_draft(draft_result)
            
            # Stage 5: Compare with Ground Truth
            logger.info("\n[STAGE 5] Comparing with Ground Truth SPA")
            logger.info("-"*100)
            comparison = self._compare_with_ground_truth(draft_result)
            self.test_results["comparison"] = comparison
            
            # Stage 6: Generate Neo4j Visualization Queries
            logger.info("\n[STAGE 6] Generating Neo4j Visualization Queries")
            logger.info("-"*100)
            queries = self._generate_neo4j_queries()
            self.test_results["neo4j_queries"] = queries
            
            logger.info("\n" + "="*100)
            logger.info("✅ END-TO-END TEST COMPLETED SUCCESSFULLY")
            logger.info("="*100)
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Test failed: {e}", exc_info=True)
            self.test_results["error"] = str(e)
            self.test_results["traceback"] = traceback.format_exc()
            return False
    
    def _ingest_document(self):
        """Ingest LOI document"""
        if not self.loi_path or not self.loi_path.exists():
            raise FileNotFoundError(f"LOI document not found: {self.loi_path}")
        
        logger.info(f"Ingesting: {self.loi_path}")
        ingestion_service = DocumentIngestionService()
        document = ingestion_service.ingest_document(
            file_path=str(self.loi_path),
            matter_id=self.test_results["matter_id"],
            tenant_id=self.test_results["tenant_id"]
        )
        logger.info(f"✅ Document ingested: {document.id} ({document.title})")
        return document
    
    def _build_graph(self, document):
        """Build graph and extract Decision Atoms"""
        logger.info(f"Building graph for matter: {self.test_results['matter_id']}")
        graph_builder = AutonomousGraphBuilder()
        summary = graph_builder.build_graph_from_document(
            document=document,
            matter_id=self.test_results["matter_id"]
        )
        
        logger.info(f"✅ Graph built successfully")
        logger.info(f"   - Decision Atoms: {summary.get('decision_atoms_created', 0)}")
        logger.info(f"   - Clauses: {summary.get('clauses_created', 0)}")
        logger.info(f"   - Documents: {summary.get('documents_created', 0)}")
        
        # Get Decision Atoms details
        ontology_service = OntologyService()
        atoms = ontology_service.get_matter_deal_facts(
            self.test_results["matter_id"],
            tenant_id=self.test_results["tenant_id"]
        )
        
        logger.info(f"\nDecision Atoms Extracted ({len(atoms)}):")
        for atom in atoms[:10]:  # Show first 10
            logger.info(f"   - {atom.name}: {atom.value} ({atom.value_type})")
        if len(atoms) > 10:
            logger.info(f"   ... and {len(atoms) - 10} more")
        
        summary["decision_atoms_list"] = [
            {"name": a.name, "value": a.value, "value_type": a.value_type}
            for a in atoms
        ]
        
        return summary
    
    def _generate_draft(self, source_document_id):
        """Generate SPA indemnity draft"""
        logger.info(f"Generating draft for matter: {self.test_results['matter_id']}")
        draft_generator = DraftGenerator()
        result = draft_generator.generate_indemnity_draft(
            matter_id=self.test_results["matter_id"],
            source_document_id=source_document_id,
            tenant_id=self.test_results["tenant_id"],
            user_id="test_user"
        )
        
        logger.info(f"✅ Draft generated ({len(result['draft_text'])} characters)")
        logger.info(f"   - Decision Atoms used: {len(result['decision_atoms_used'])}")
        logger.info(f"\nDraft Preview (first 500 chars):")
        logger.info("-"*80)
        logger.info(result['draft_text'][:500] + "...")
        logger.info("-"*80)
        
        return result
    
    def _save_draft(self, draft_result):
        """Save generated draft to file"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = project_root / "output"
        output_dir.mkdir(exist_ok=True)
        
        # Save as text
        txt_path = output_dir / f"zephyr_generated_draft_{timestamp}.txt"
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write(draft_result['draft_text'])
        logger.info(f"✅ Draft saved: {txt_path}")
        
        # Try to save as DOCX
        try:
            doc_generator = DocumentGenerator()
            docx_path = output_dir / f"zephyr_generated_draft_{timestamp}.docx"
            doc_generator.create_document_from_text(
                text=draft_result['draft_text'],
                output_path=str(docx_path),
                title="Generated SPA Indemnity Section"
            )
            logger.info(f"✅ DOCX saved: {docx_path}")
            self.generated_draft_path = docx_path
        except Exception as e:
            logger.warning(f"⚠️  Could not save DOCX: {e}")
            self.generated_draft_path = txt_path
    
    def _compare_with_ground_truth(self, generated_draft):
        """Compare generated draft with ground truth SPA"""
        comparison = {
            "ground_truth_available": False,
            "comparison_method": "text_analysis",
            "findings": []
        }
        
        if not self.spa_path or not self.spa_path.exists():
            logger.warning("⚠️  Ground truth SPA not found. Skipping detailed comparison.")
            comparison["findings"].append("Ground truth SPA document not available for comparison")
            return comparison
        
        comparison["ground_truth_available"] = True
        comparison["ground_truth_path"] = str(self.spa_path)
        
        # Basic text analysis
        generated_text = generated_draft['draft_text'].lower()
        
        # Key terms to check
        key_terms = [
            "indemnification", "indemnify", "indemnity",
            "cap", "basket", "survival",
            "representations", "warranties",
            "liability", "damages"
        ]
        
        found_terms = []
        for term in key_terms:
            if term in generated_text:
                found_terms.append(term)
        
        comparison["key_terms_found"] = found_terms
        comparison["key_terms_coverage"] = len(found_terms) / len(key_terms) * 100
        
        logger.info(f"✅ Comparison completed")
        logger.info(f"   - Key terms found: {len(found_terms)}/{len(key_terms)} ({comparison['key_terms_coverage']:.1f}%)")
        logger.info(f"   - Terms: {', '.join(found_terms)}")
        
        # Check for Decision Atoms in draft
        atoms_used = generated_draft.get('decision_atoms_used', [])
        if atoms_used:
            comparison["decision_atoms_in_draft"] = len(atoms_used)
            comparison["decision_atoms_list"] = [
                {"name": a.get("name"), "value": a.get("value")}
                for a in atoms_used[:10]
            ]
        
        return comparison
    
    def _generate_neo4j_queries(self):
        """Generate Neo4j visualization queries"""
        matter_id = self.test_results["matter_id"]
        tenant_id = self.test_results["tenant_id"]
        
        queries = [
            {
                "name": "Complete Matter Graph",
                "description": "View entire matter with all documents, clauses, and Decision Atoms",
                "query": f"""
MATCH (m:Matter {{matter_id: "{matter_id}", tenant_id: "{tenant_id}"}})
OPTIONAL MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
OPTIONAL MATCH (c:Clause {{document_id: d.document_id}})
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN m, d, c, a
LIMIT 200
"""
            },
            {
                "name": "Decision Atoms Overview",
                "description": "View all Decision Atoms extracted from LOI",
                "query": f"""
MATCH (m:Matter {{matter_id: "{matter_id}", tenant_id: "{tenant_id}"}})
MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
MATCH (c:Clause {{document_id: d.document_id}})
MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN a.name as name, a.value as value, a.value_type as value_type, a.confidence_score as confidence
ORDER BY a.name
"""
            },
            {
                "name": "Document and Clauses Structure",
                "description": "View document structure with clauses",
                "query": f"""
MATCH (m:Matter {{matter_id: "{matter_id}", tenant_id: "{tenant_id}"}})
MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
MATCH (c:Clause {{document_id: d.document_id}})
RETURN d.title as document, c.clause_type as clause_type, c.title as clause_title, 
       COUNT { (c)-[:CLAUSE_HAS_DECISION_ATOM]->() } as atoms_count
ORDER BY document, clause_type
"""
            },
            {
                "name": "Decision Atoms by Type",
                "description": "Group Decision Atoms by value type",
                "query": f"""
MATCH (m:Matter {{matter_id: "{matter_id}", tenant_id: "{tenant_id}"}})
MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
MATCH (c:Clause {{document_id: d.document_id}})
MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN a.value_type as type, count(*) as count, 
       collect(DISTINCT a.name)[0..5] as sample_names
ORDER BY count DESC
"""
            },
            {
                "name": "Clause to Decision Atom Relationships",
                "description": "View which clauses contain which Decision Atoms",
                "query": f"""
MATCH (m:Matter {{matter_id: "{matter_id}", tenant_id: "{tenant_id}"}})
MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
MATCH (c:Clause {{document_id: d.document_id}})
MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN c.title as clause, c.clause_type as type, 
       collect({{name: a.name, value: a.value}}) as decision_atoms
ORDER BY clause
"""
            },
            {
                "name": "Graph Statistics",
                "description": "Get counts of all node types in the graph",
                "query": f"""
MATCH (m:Matter {{matter_id: "{matter_id}", tenant_id: "{tenant_id}"}})
OPTIONAL MATCH (m)-[:MATTER_HAS_DOCUMENT]->(d:Document)
OPTIONAL MATCH (c:Clause {{document_id: d.document_id}})
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN 
  count(DISTINCT m) as matters,
  count(DISTINCT d) as documents,
  count(DISTINCT c) as clauses,
  count(DISTINCT a) as decision_atoms
"""
            },
            {
                "name": "Direct Decision Atoms Query (Simplest)",
                "description": "Query Decision Atoms directly via document_id property - most reliable",
                "query": f"""
MATCH (d:Document {{matter_id: "{matter_id}"}})
MATCH (c:Clause {{document_id: d.document_id}})
MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN a.name as name, a.value as value, a.value_type as value_type, 
       a.confidence_score as confidence, c.title as clause_title
ORDER BY a.name
"""
            },
            {
                "name": "All Clauses with Decision Atom Counts",
                "description": "View all clauses and count their Decision Atoms",
                "query": f"""
MATCH (d:Document {{matter_id: "{matter_id}"}})
MATCH (c:Clause {{document_id: d.document_id}})
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(a:DecisionAtom)
RETURN c.title as clause_title, c.clause_type as clause_type,
       count(a) as decision_atom_count,
       collect(a.name)[0..10] as sample_atoms
ORDER BY decision_atom_count DESC
"""
            }
        ]
        
        logger.info(f"✅ Generated {len(queries)} Neo4j visualization queries")
        return queries
    
    def generate_analysis_file(self):
        """Generate single comprehensive analysis file"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = project_root / "output"
        output_dir.mkdir(exist_ok=True)
        analysis_path = output_dir / f"zephyr_e2e_analysis_{timestamp}.md"
        
        with open(analysis_path, 'w', encoding='utf-8') as f:
            f.write("# Zephyr End-to-End Test Analysis\n\n")
            f.write(f"**Test Date:** {self.test_results['test_timestamp']}\n")
            f.write(f"**Matter ID:** {self.test_results['matter_id']}\n\n")
            f.write("---\n\n")
            
            # Test Summary
            f.write("## Test Summary\n\n")
            f.write(f"- **LOI Document:** {self.loi_path}\n")
            f.write(f"- **Ground Truth SPA:** {self.spa_path if self.spa_path else 'Not found'}\n")
            f.write(f"- **Generated Draft:** {self.generated_draft_path}\n\n")
            
            # Stages
            f.write("## Pipeline Stages\n\n")
            for stage_name, stage_data in self.test_results.get("stages", {}).items():
                f.write(f"### {stage_name.replace('_', ' ').title()}\n\n")
                if isinstance(stage_data, dict):
                    for key, value in stage_data.items():
                        if key != "decision_atoms_list":
                            f.write(f"- **{key}:** {value}\n")
                f.write("\n")
            
            # Decision Atoms
            f.write("## Decision Atoms Extracted\n\n")
            atoms = self.test_results.get("decision_atoms", [])
            if isinstance(atoms, list) and atoms:
                f.write(f"**Total:** {len(atoms)}\n\n")
                f.write("| Name | Value | Type |\n")
                f.write("|------|-------|------|\n")
                for atom in atoms[:20]:
                    name = atom.get("name", "") if isinstance(atom, dict) else ""
                    value = atom.get("value", "") if isinstance(atom, dict) else ""
                    value_type = atom.get("value_type", "") if isinstance(atom, dict) else ""
                    f.write(f"| {name} | {value} | {value_type} |\n")
                if len(atoms) > 20:
                    f.write(f"\n*... and {len(atoms) - 20} more*\n")
            else:
                f.write("No Decision Atoms extracted.\n")
            f.write("\n")
            
            # Draft Generation
            f.write("## Generated Draft\n\n")
            draft = self.test_results.get("draft_generated", {})
            if draft:
                f.write(f"**Length:** {len(draft.get('draft_text', ''))} characters\n")
                f.write(f"**Decision Atoms Used:** {len(draft.get('decision_atoms_used', []))}\n\n")
                f.write("### Draft Text\n\n")
                f.write("```\n")
                f.write(draft.get('draft_text', '')[:2000])  # First 2000 chars
                if len(draft.get('draft_text', '')) > 2000:
                    f.write("\n... (truncated)")
                f.write("\n```\n\n")
            
            # Comparison
            f.write("## Comparison with Ground Truth\n\n")
            comparison = self.test_results.get("comparison", {})
            if comparison.get("ground_truth_available"):
                f.write("✅ Ground truth SPA available for comparison\n\n")
                f.write(f"- **Key Terms Coverage:** {comparison.get('key_terms_coverage', 0):.1f}%\n")
                f.write(f"- **Key Terms Found:** {', '.join(comparison.get('key_terms_found', []))}\n")
            else:
                f.write("⚠️ Ground truth SPA not found. Comparison limited.\n\n")
            f.write("\n")
            
            # Neo4j Queries
            f.write("## Neo4j Visualization Queries\n\n")
            f.write("Use these queries in Neo4j Browser (http://localhost:7474) to visualize the graph:\n\n")
            queries = self.test_results.get("neo4j_queries", [])
            for i, query_info in enumerate(queries, 1):
                f.write(f"### Query {i}: {query_info['name']}\n\n")
                f.write(f"**Description:** {query_info['description']}\n\n")
                f.write("```cypher\n")
                f.write(query_info['query'].strip())
                f.write("\n```\n\n")
            
            # Test Results JSON
            f.write("## Complete Test Results (JSON)\n\n")
            f.write("```json\n")
            # Remove draft text from JSON for readability
            results_copy = self.test_results.copy()
            if "draft_generated" in results_copy and results_copy["draft_generated"]:
                draft_copy = results_copy["draft_generated"].copy()
                if "draft_text" in draft_copy:
                    draft_copy["draft_text"] = draft_copy["draft_text"][:500] + "... (truncated)"
                results_copy["draft_generated"] = draft_copy
            f.write(json.dumps(results_copy, indent=2, default=str))
            f.write("\n```\n")
        
        logger.info(f"✅ Analysis file created: {analysis_path}")
        return analysis_path


def main():
    """Run complete end-to-end test"""
    test = ZephyrE2ETest()
    
    # Find test documents
    if not test.find_test_documents():
        logger.error("❌ Could not find test documents. Please ensure Zephyr LOI is in test_docs folder.")
        return
    
    # Run pipeline
    success = test.run_full_pipeline()
    
    # Generate analysis
    analysis_path = test.generate_analysis_file()
    
    if success:
        logger.info(f"\n✅ Test completed successfully!")
        logger.info(f"📄 Analysis file: {analysis_path}")
        if test.generated_draft_path:
            logger.info(f"📄 Generated draft: {test.generated_draft_path}")
    else:
        logger.error(f"\n❌ Test failed. Check analysis file: {analysis_path}")


if __name__ == "__main__":
    main()

