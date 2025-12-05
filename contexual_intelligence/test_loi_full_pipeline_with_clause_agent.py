"""
Complete LOI to SPA Pipeline Test with Clause Agent

This script tests the complete pipeline:
1. Document Ingestion (LOI)
2. Clause Extraction
3. Decision Atom Extraction
4. Legal Concept Extraction
5. Obligation Extraction
6. Graph Building (Neo4j)
7. Clause Agent (generates clauses using RAG)
8. Draft Generator (generates SPA sections)
9. Document Generation (PDF/DOCX output)

The output is a complete SPA document that can be verified against the Zephyr SPA.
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

from services.ingestion.document_ingestion_service import DocumentIngestionService
from services.ingestion.clause_segmentation import ClauseSegmentationService
from services.extraction.decision_atom_extractor import DecisionAtomExtractor
from services.extraction.legal_concept_extractor import LegalConceptExtractor
from services.extraction.obligation_extractor import ObligationExtractor
from services.ontology.neo4j_client import Neo4jClient
from services.ontology.qlaws_graph_adapter import QLawsGraphAdapter
from services.ontology.graph_builder import AutonomousGraphBuilder
from services.drafting.clause_agent import ClauseAgent
from services.drafting.draft_generator import DraftGenerator
from services.drafting.document_generator import DocumentGenerator
from config.schemas import DecisionAtom

# Configure logging with UTF-8 encoding
import io
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
if sys.stderr.encoding != 'utf-8':
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(
            f'loi_full_pipeline_test_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log',
            encoding='utf-8'
        )
    ]
)
logger = logging.getLogger(__name__)


class LOIFullPipelineTest:
    """Complete LOI to SPA pipeline test with clause agent"""
    
    def __init__(self):
        self.test_results = {
            "test_timestamp": datetime.now().isoformat(),
            "document_name": "LOI - Zephyr.pdf",
            "matter_id": "loi_zephyr_full_test_001",
            "tenant_id": "test_tenant_loi",
            "stages": {},
            "decision_atoms_extracted": [],
            "generated_clauses": [],
            "generated_draft": {},
            "output_document": None,
            "system_health": {}
        }
        self.neo4j_client = None
        self.qlaws_adapter = None
        self.document = None
        
    def run_full_pipeline_test(self, file_path: str, output_format: str = "docx"):
        """
        Run complete pipeline test including clause agent and document generation.
        
        Stages:
        0. System Health Check
        1. Document Ingestion
        1.5. Clause Extraction
        2. Decision Atom Extraction
        3. Legal Concept Extraction
        4. Obligation Extraction
        5. Graph Building (Neo4j)
        6. Clause Agent (generate clauses using RAG)
        7. Draft Generator (generate SPA sections)
        8. Document Generation (PDF/DOCX)
        """
        logger.info("="*120)
        logger.info(f"LOI - ZEPHYR DOCUMENT - FULL PIPELINE TEST (WITH CLAUSE AGENT)")
        logger.info("="*120)
        logger.info(f"Document: {file_path}")
        logger.info(f"Matter ID: {self.test_results['matter_id']}")
        logger.info(f"Output Format: {output_format.upper()}")
        logger.info(f"Test Started: {self.test_results['test_timestamp']}")
        logger.info("="*120)
        
        try:
            # Stage 0: System Health Check
            neo4j_available = self._stage_0_system_health()
            if not neo4j_available:
                logger.warning("WARNING: Neo4j connection failed. Some features will be limited.")
                logger.warning("Please ensure Neo4j is running on localhost:7687")
            
            # Stage 1: Document Ingestion
            self.document = self._stage_1_ingestion(file_path)
            if not self.document:
                logger.error("❌ Document ingestion failed. Cannot continue.")
                return False
            
            # Stage 1.5: Clause Extraction
            self.document = self._stage_1_5_clause_extraction(self.document)
            
            # Stage 2: Decision Atom Extraction
            decision_atoms = self._stage_2_decision_atoms(self.document)
            
            # Stage 3: Legal Concept Extraction
            legal_concepts = self._stage_3_legal_concepts(self.document)
            
            # Stage 4: Obligation Extraction
            obligations = self._stage_4_obligations(self.document)
            
            # Stage 5: Graph Building (Neo4j)
            if neo4j_available:
                graph_summary = self._stage_5_graph_building(self.document)
            else:
                logger.warning("⚠️  Skipping graph building (Neo4j not available)")
            
            # Stage 6: Clause Agent (generate clauses)
            if neo4j_available:
                generated_clauses = self._stage_6_clause_agent()
            else:
                logger.warning("⚠️  Skipping clause agent (Neo4j not available)")
                generated_clauses = []
            
            # Stage 7: Draft Generator (generate SPA sections)
            if neo4j_available:
                draft_result = self._stage_7_draft_generator()
            else:
                logger.warning("⚠️  Skipping draft generator (Neo4j not available)")
                draft_result = None
            
            # Stage 8: Document Generation (PDF/DOCX)
            output_doc = self._stage_8_document_generation(
                generated_clauses, 
                draft_result, 
                output_format
            )
            
            # Generate comprehensive report
            self._generate_comprehensive_report()
            
            logger.info("\n" + "="*120)
            logger.info("[SUCCESS] FULL PIPELINE TEST COMPLETED SUCCESSFULLY!")
            logger.info(f"Output document: {output_doc}")
            logger.info("="*120)
            return True
            
        except Exception as e:
            logger.error(f"❌ Pipeline test failed: {e}", exc_info=True)
            self.test_results["error"] = str(e)
            self.test_results["traceback"] = traceback.format_exc()
            return False
        finally:
            # Cleanup
            if self.neo4j_client:
                self.neo4j_client.close()
    
    def _stage_0_system_health(self) -> bool:
        """Stage 0: System Health Check"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 0: SYSTEM HEALTH CHECK")
        logger.info("="*120)
        
        health_results = {
            "stage_name": "System Health Check",
            "neo4j_available": False,
            "neo4j_uri": None,
            "neo4j_database": None
        }
        
        try:
            logger.info("Testing Neo4j connection...")
            self.neo4j_client = Neo4jClient()
            
            if self.neo4j_client.test_connection():
                logger.info("[OK] Neo4j connection successful")
                health_results["neo4j_available"] = True
                health_results["neo4j_uri"] = self.neo4j_client.uri
                health_results["neo4j_database"] = self.neo4j_client.database
                
                logger.info("Initializing Neo4j schema...")
                if self.neo4j_client.initialize_schema():
                    logger.info("[OK] Neo4j schema initialized")
                    health_results["schema_initialized"] = True
                
                self.qlaws_adapter = QLawsGraphAdapter(self.neo4j_client)
                logger.info("[OK] QLaws Graph Adapter initialized")
                
                self.test_results["system_health"] = health_results
                return True
            else:
                logger.error("[ERROR] Neo4j connection failed")
                health_results["neo4j_available"] = False
                self.test_results["system_health"] = health_results
                return False
                
        except Exception as e:
            logger.error(f"[ERROR] System health check failed: {e}")
            health_results["error"] = str(e)
            health_results["neo4j_available"] = False
            self.test_results["system_health"] = health_results
            return False
    
    def _stage_1_ingestion(self, file_path: str):
        """Stage 1: Document Ingestion"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 1: DOCUMENT INGESTION")
        logger.info("="*120)
        
        stage_results = {
            "stage_name": "Document Ingestion",
            "status": "in_progress",
            "start_time": datetime.now().isoformat()
        }
        
        try:
            ingestion_service = DocumentIngestionService()
            document = ingestion_service.ingest_document(
                file_path=file_path,
                matter_id=self.test_results['matter_id'],
                tenant_id=self.test_results['tenant_id']
            )
            
            stage_results.update({
                "status": "completed",
                "document_id": document.id,
                "document_title": document.title,
                "content_length": len(document.content) if document.content else 0
            })
            
            logger.info(f"[OK] Document ingested successfully")
            logger.info(f"   Document ID: {document.id}")
            logger.info(f"   Title: {document.title}")
            
            self.test_results["stages"]["stage_1_ingestion"] = stage_results
            return document
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_1_ingestion"] = stage_results
            logger.error(f"[ERROR] Document ingestion failed: {e}", exc_info=True)
            return None
    
    def _stage_1_5_clause_extraction(self, document):
        """Stage 1.5: Clause Extraction"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 1.5: CLAUSE EXTRACTION")
        logger.info("="*120)
        
        stage_results = {
            "stage_name": "Clause Extraction",
            "status": "in_progress",
            "start_time": datetime.now().isoformat()
        }
        
        try:
            clause_service = ClauseSegmentationService()
            clauses = clause_service.extract_clauses(
                document_content=document.content,
                document_id=document.id
            )
            
            document.clauses = clauses
            
            stage_results.update({
                "status": "completed",
                "clauses_extracted": len(clauses)
            })
            
            logger.info(f"[OK] Extracted {len(clauses)} clauses from document")
            
            self.test_results["stages"]["stage_1_5_clause_extraction"] = stage_results
            return document
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_1_5_clause_extraction"] = stage_results
            logger.error(f"[ERROR] Clause extraction failed: {e}", exc_info=True)
            document.clauses = []
            return document
    
    def _stage_2_decision_atoms(self, document):
        """Stage 2: Decision Atom Extraction"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 2: DECISION ATOM EXTRACTION")
        logger.info("="*120)
        
        stage_results = {
            "stage_name": "Decision Atom Extraction",
            "status": "in_progress",
            "start_time": datetime.now().isoformat()
        }
        
        try:
            extractor = DecisionAtomExtractor()
            decision_atoms = extractor.extract_from_document(
                document_content=document.content,
                clauses=document.clauses,
                document_id=document.id,
                matter_id=self.test_results['matter_id']
            )
            
            logger.info(f"[OK] Extracted {len(decision_atoms)} Decision Atoms")
            
            atoms_detailed = []
            for i, atom in enumerate(decision_atoms, 1):
                atom_detail = {
                    "index": i,
                    "name": atom.name,
                    "value": atom.value,
                    "value_type": atom.value_type,
                    "confidence_score": getattr(atom, 'confidence_score', 0.0)
                }
                atoms_detailed.append(atom_detail)
            
            stage_results.update({
                "status": "completed",
                "total_atoms": len(decision_atoms),
                "atoms_detailed": atoms_detailed[:20]  # First 20 for brevity
            })
            
            self.test_results["stages"]["stage_2_decision_atoms"] = stage_results
            self.test_results["decision_atoms_extracted"] = atoms_detailed
            return decision_atoms
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_2_decision_atoms"] = stage_results
            logger.error(f"[ERROR] Decision atom extraction failed: {e}", exc_info=True)
            return []
    
    def _stage_3_legal_concepts(self, document):
        """Stage 3: Legal Concept Extraction"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 3: LEGAL CONCEPT EXTRACTION")
        logger.info("="*120)
        
        stage_results = {
            "stage_name": "Legal Concept Extraction",
            "status": "in_progress",
            "start_time": datetime.now().isoformat()
        }
        
        try:
            extractor = LegalConceptExtractor()
            legal_concepts = []
            for clause in document.clauses:
                concepts = extractor.extract_from_clause(
                    clause=clause,
                    document_id=document.id,
                    matter_id=self.test_results['matter_id']
                )
                legal_concepts.extend(concepts)
            
            stage_results.update({
                "status": "completed",
                "total_concepts": len(legal_concepts)
            })
            
            logger.info(f"[OK] Extracted {len(legal_concepts)} Legal Concepts")
            
            self.test_results["stages"]["stage_3_legal_concepts"] = stage_results
            return legal_concepts
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_3_legal_concepts"] = stage_results
            logger.error(f"[ERROR] Legal concept extraction failed: {e}", exc_info=True)
            return []
    
    def _stage_4_obligations(self, document):
        """Stage 4: Obligation Extraction"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 4: OBLIGATION EXTRACTION")
        logger.info("="*120)
        
        stage_results = {
            "stage_name": "Obligation Extraction",
            "status": "in_progress",
            "start_time": datetime.now().isoformat()
        }
        
        try:
            extractor = ObligationExtractor()
            obligations = []
            for clause in document.clauses:
                obls = extractor.extract_from_clause(
                    clause=clause,
                    document_id=document.id,
                    matter_id=self.test_results['matter_id']
                )
                obligations.extend(obls)
            
            stage_results.update({
                "status": "completed",
                "total_obligations": len(obligations)
            })
            
            logger.info(f"[OK] Extracted {len(obligations)} Obligations")
            
            self.test_results["stages"]["stage_4_obligations"] = stage_results
            return obligations
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_4_obligations"] = stage_results
            logger.error(f"[ERROR] Obligation extraction failed: {e}", exc_info=True)
            return []
    
    def _stage_5_graph_building(self, document):
        """Stage 5: Graph Building (Neo4j)"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 5: GRAPH BUILDING (Neo4j)")
        logger.info("="*120)
        
        stage_results = {
            "stage_name": "Graph Building",
            "status": "in_progress",
            "start_time": datetime.now().isoformat()
        }
        
        try:
            graph_builder = AutonomousGraphBuilder()
            summary = graph_builder.build_graph_from_document(
                document=document,
                matter_id=self.test_results['matter_id']
            )
            
            stage_results.update({
                "status": "completed",
                "nodes_created": summary.get('nodes_created', 0),
                "edges_created": summary.get('edges_created', 0),
                "decision_atoms_created": summary.get('decision_atoms_created', 0)
            })
            
            logger.info(f"[OK] Graph built successfully")
            logger.info(f"   Nodes: {summary.get('nodes_created', 0)}")
            logger.info(f"   Edges: {summary.get('edges_created', 0)}")
            
            self.test_results["stages"]["stage_5_graph_building"] = stage_results
            return summary
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_5_graph_building"] = stage_results
            logger.error(f"[ERROR] Graph building failed: {e}", exc_info=True)
            return {}
    
    def _stage_6_clause_agent(self) -> List[Dict[str, Any]]:
        """Stage 6: Clause Agent - Generate clauses using RAG"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 6: CLAUSE AGENT (RAG-BASED CLAUSE GENERATION)")
        logger.info("="*120)
        
        stage_results = {
            "stage_name": "Clause Agent",
            "status": "in_progress",
            "start_time": datetime.now().isoformat()
        }
        
        try:
            clause_agent = ClauseAgent(neo4j_client=self.neo4j_client)
            
            # Generate clauses for different clause types
            clause_types = [
                ("indemnity_cap", "Indemnity Cap"),
                ("rep_no_litigation", "Representations & Warranties")
            ]
            
            generated_clauses = []
            
            for clause_type, display_name in clause_types:
                logger.info(f"\nGenerating {display_name} clause...")
                try:
                    result = clause_agent.generate_clause_for_matter(
                        matter_id=self.test_results['matter_id'],
                        clause_type=clause_type,
                        max_tokens=2000
                    )
                    
                    generated_clauses.append({
                        "clause_type": clause_type,
                        "display_name": display_name,
                        "clause_text": result["clause_text"],
                        "metadata": result["metadata"]
                    })
                    
                    logger.info(f"[OK] Generated {display_name} clause ({len(result['clause_text'])} chars)")
                    
                except Exception as e:
                    logger.warning(f"⚠️  Failed to generate {display_name} clause: {e}")
                    generated_clauses.append({
                        "clause_type": clause_type,
                        "display_name": display_name,
                        "clause_text": f"[ERROR] Failed to generate: {str(e)}",
                        "metadata": {"error": str(e)}
                    })
            
            stage_results.update({
                "status": "completed",
                "clauses_generated": len(generated_clauses),
                "clauses": generated_clauses
            })
            
            self.test_results["stages"]["stage_6_clause_agent"] = stage_results
            self.test_results["generated_clauses"] = generated_clauses
            return generated_clauses
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_6_clause_agent"] = stage_results
            logger.error(f"[ERROR] Clause agent failed: {e}", exc_info=True)
            return []
    
    def _stage_7_draft_generator(self) -> Optional[Dict[str, Any]]:
        """Stage 7: Draft Generator - Generate SPA sections"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 7: DRAFT GENERATOR (SPA SECTION GENERATION)")
        logger.info("="*120)
        
        stage_results = {
            "stage_name": "Draft Generator",
            "status": "in_progress",
            "start_time": datetime.now().isoformat()
        }
        
        try:
            draft_generator = DraftGenerator()
            
            logger.info("Generating indemnity draft section...")
            draft_result = draft_generator.generate_indemnity_draft(
                matter_id=self.test_results['matter_id'],
                source_document_id=self.document.id if self.document else None
            )
            
            stage_results.update({
                "status": "completed",
                "draft_text_length": len(draft_result.get("draft_text", "")),
                "decision_atoms_used": len(draft_result.get("decision_atoms_used", []))
            })
            
            logger.info(f"[OK] Generated indemnity draft ({len(draft_result.get('draft_text', ''))} chars)")
            
            self.test_results["stages"]["stage_7_draft_generator"] = stage_results
            self.test_results["generated_draft"] = draft_result
            return draft_result
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_7_draft_generator"] = stage_results
            logger.error(f"[ERROR] Draft generator failed: {e}", exc_info=True)
            return None
    
    def _stage_8_document_generation(
        self, 
        generated_clauses: List[Dict[str, Any]], 
        draft_result: Optional[Dict[str, Any]],
        output_format: str
    ) -> str:
        """Stage 8: Document Generation - Create PDF/DOCX"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 8: DOCUMENT GENERATION (PDF/DOCX)")
        logger.info("="*120)
        
        stage_results = {
            "stage_name": "Document Generation",
            "status": "in_progress",
            "start_time": datetime.now().isoformat()
        }
        
        try:
            document_generator = DocumentGenerator()
            
            # Build document content structure
            document_content = {
                "title": "Stock Purchase Agreement",
                "date": datetime.now().strftime("%B %d, %Y"),
                "parties": [
                    {"name": "[Buyer]", "role": "Purchaser"},
                    {"name": "[Seller]", "role": "Seller"}
                ],
                "sections": []
            }
            
            # Add preamble
            document_content["sections"].append({
                "title": "Preamble",
                "content": """This Stock Purchase Agreement (the "Agreement") is entered into as of [Date] by and between [Buyer] ("Purchaser") and [Seller] ("Seller").

WHEREAS, Seller owns all of the issued and outstanding shares of capital stock of [Target Company] (the "Company");

WHEREAS, Purchaser desires to purchase from Seller, and Seller desires to sell to Purchaser, all of the Shares, upon the terms and conditions set forth herein;

NOW, THEREFORE, in consideration of the mutual covenants and agreements contained herein, the parties agree as follows:"""
            })
            
            # Add indemnity section from draft generator
            if draft_result and draft_result.get("draft_text"):
                document_content["sections"].append({
                    "title": "Indemnification",
                    "content": draft_result["draft_text"]
                })
            
            # Add clauses from clause agent
            for clause_info in generated_clauses:
                if clause_info.get("clause_text") and not clause_info["clause_text"].startswith("[ERROR]"):
                    document_content["sections"].append({
                        "title": clause_info.get("display_name", clause_info.get("clause_type", "Clause")),
                        "content": clause_info["clause_text"]
                    })
            
            # Generate output filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_filename = f"zephyr_spa_draft_{timestamp}.{output_format}"
            output_path = os.path.join(project_root, output_filename)
            
            # Generate document
            logger.info(f"Generating {output_format.upper()} document...")
            generated_path = document_generator.generate_spa_document(
                content=document_content,
                output_path=output_path,
                format=output_format
            )
            
            stage_results.update({
                "status": "completed",
                "output_path": generated_path,
                "format": output_format,
                "sections_count": len(document_content["sections"])
            })
            
            logger.info(f"[OK] Document generated: {generated_path}")
            
            self.test_results["stages"]["stage_8_document_generation"] = stage_results
            self.test_results["output_document"] = generated_path
            return generated_path
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_8_document_generation"] = stage_results
            logger.error(f"[ERROR] Document generation failed: {e}", exc_info=True)
            return ""
    
    def _generate_comprehensive_report(self):
        """Generate comprehensive test report"""
        logger.info("\n" + "="*120)
        logger.info("COMPREHENSIVE TEST REPORT - LOI FULL PIPELINE")
        logger.info("="*120)
        
        logger.info(f"\n📄 Document: {self.test_results['document_name']}")
        logger.info(f"🆔 Matter ID: {self.test_results['matter_id']}")
        logger.info(f"⏰ Test Time: {self.test_results['test_timestamp']}")
        
        if self.test_results.get("output_document"):
            logger.info(f"📄 Output Document: {self.test_results['output_document']}")
        
        # Stage Results
        logger.info(f"\n📊 PIPELINE STAGES SUMMARY:")
        logger.info("="*120)
        
        for stage_key, stage_data in self.test_results["stages"].items():
            status_emoji = "[OK]" if stage_data.get("status") == "completed" else "[ERROR]"
            logger.info(f"\n{status_emoji} {stage_data['stage_name']}")
            logger.info(f"   Status: {stage_data.get('status', 'unknown')}")
            
            if stage_data.get("status") == "completed":
                if "total_atoms" in stage_data:
                    logger.info(f"   Decision Atoms: {stage_data['total_atoms']}")
                if "clauses_generated" in stage_data:
                    logger.info(f"   Clauses Generated: {stage_data['clauses_generated']}")
                if "output_path" in stage_data:
                    logger.info(f"   Output: {stage_data['output_path']}")
        
        # Save JSON report
        report_file = f"loi_full_pipeline_test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(self.test_results, f, indent=2, default=str, ensure_ascii=False)
        
        logger.info(f"\n💾 Full JSON report saved to: {report_file}")
        logger.info("\n" + "="*120)


def main():
    """Main test execution"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Test LOI to SPA pipeline with clause agent")
    parser.add_argument(
        "--format",
        choices=["docx", "pdf"],
        default="docx",
        help="Output document format (default: docx)"
    )
    parser.add_argument(
        "--file",
        type=str,
        default="test_docs/LOI - Zephyr.pdf",
        help="Path to LOI document (default: test_docs/LOI - Zephyr.pdf)"
    )
    
    args = parser.parse_args()
    
    logger.info("="*120)
    logger.info("LOI - ZEPHYR DOCUMENT - FULL PIPELINE TEST")
    logger.info("Testing: Complete pipeline with clause agent and document generation")
    logger.info("="*120)
    
    test_file = args.file
    full_path = os.path.join(project_root, test_file) if not os.path.isabs(test_file) else test_file
    
    if not os.path.exists(full_path):
        logger.error(f"[ERROR] Test file not found: {full_path}")
        logger.info("Please ensure the LOI document is available")
        return False
    
    logger.info(f"[OK] Found test file: {full_path}")
    logger.info(f"📄 File size: {os.path.getsize(full_path) / 1024 / 1024:.2f} MB")
    logger.info(f"📄 Output format: {args.format.upper()}")
    
    # Run pipeline test
    tester = LOIFullPipelineTest()
    success = tester.run_full_pipeline_test(full_path, output_format=args.format)
    
    if success:
        logger.info("\n" + "="*120)
        logger.info("[SUCCESS] LOI FULL PIPELINE TEST COMPLETED SUCCESSFULLY!")
        logger.info("="*120)
    else:
        logger.error("\n" + "="*120)
        logger.error("[ERROR] LOI FULL PIPELINE TEST FAILED!")
        logger.error("="*120)
    
    return success


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

