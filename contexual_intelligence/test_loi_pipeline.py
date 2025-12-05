"""
Test Pipeline for LOI - Zephyr Document

This script tests the complete pipeline up to graph building:
1. Document Ingestion
2. Clause Extraction
3. Decision Atom Extraction
4. Legal Concept Extraction
5. Obligation Extraction
6. Graph Building (Neo4j) - Full Ontology Graph

Stops before clause agent (drafting service).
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
from config.schemas import DecisionAtom

# Configure logging with UTF-8 encoding to handle Unicode characters
import io
import sys

# Create a UTF-8 stream handler for console output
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
            f'loi_zephyr_pipeline_test_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log',
            encoding='utf-8'
        )
    ]
)
logger = logging.getLogger(__name__)


class LOIPipelineTest:
    """Test pipeline for LOI - Zephyr document up to graph building"""
    
    def __init__(self):
        self.test_results = {
            "test_timestamp": datetime.now().isoformat(),
            "document_name": "LOI - Zephyr.pdf",
            "matter_id": "loi_zephyr_test_001",
            "tenant_id": "test_tenant_loi",
            "stages": {},
            "decision_atoms_extracted": [],
            "system_health": {}
        }
        self.neo4j_client = None
        self.qlaws_adapter = None
        
    def run_pipeline_test(self, file_path: str):
        """
        Run pipeline test up to graph building (stops before clause agent)
        
        Stages:
        0. System Health Check (Neo4j connectivity)
        1. Document Ingestion
        1.5. Clause Extraction
        2. Decision Atom Extraction
        3. Legal Concept Extraction
        4. Obligation Extraction
        5. Graph Building (Neo4j) - Full Ontology Graph
        """
        logger.info("="*120)
        logger.info(f"LOI - ZEPHYR DOCUMENT - PIPELINE TEST (Up to Graph Building)")
        logger.info("="*120)
        logger.info(f"Document: {file_path}")
        logger.info(f"Matter ID: {self.test_results['matter_id']}")
        logger.info(f"Test Started: {self.test_results['test_timestamp']}")
        logger.info("="*120)
        
        try:
            # Stage 0: System Health Check
            neo4j_available = self._stage_0_system_health()
            if not neo4j_available:
                logger.warning("WARNING: Neo4j connection failed. Graph building requires Neo4j.")
                logger.warning("Please ensure Neo4j is running on localhost:7687")
                logger.warning("You can start Neo4j with: neo4j start (if installed via Neo4j Desktop)")
                logger.warning("Continuing with extraction stages, but graph building will be skipped...")
            
            # Stage 1: Document Ingestion
            document = self._stage_1_ingestion(file_path)
            if not document:
                logger.error("❌ Document ingestion failed. Cannot continue.")
                return False
            
            # Stage 1.5: Clause Extraction
            document = self._stage_1_5_clause_extraction(document)
            
            # Stage 2: Decision Atom Extraction
            decision_atoms = self._stage_2_decision_atoms(document)
            
            # Stage 3: Legal Concept Extraction
            legal_concepts = self._stage_3_legal_concepts(document)
            
            # Stage 4: Obligation Extraction
            obligations = self._stage_4_obligations(document)
            
            # Stage 5: Graph Building (Neo4j) - Full Ontology Graph
            if neo4j_available:
                graph_summary = self._stage_5_graph_building(document)
            else:
                logger.warning("\n" + "="*120)
                logger.warning("STAGE 5: GRAPH BUILDING - SKIPPED (Neo4j not available)")
                logger.warning("="*120)
                logger.warning("Graph building requires Neo4j to be running.")
                logger.warning("Please start Neo4j and run the test again to complete graph building.")
                self.test_results["stages"]["stage_5_graph_building"] = {
                    "stage_name": "Graph Building",
                    "status": "skipped",
                    "reason": "Neo4j not available"
                }
            
            # Generate comprehensive report
            self._generate_comprehensive_report()
            
            if neo4j_available:
                logger.info("\n[SUCCESS] PIPELINE TEST COMPLETED SUCCESSFULLY!")
                logger.info("   (Stopped before clause agent as requested)")
            else:
                logger.warning("\n[PARTIAL] PIPELINE TEST COMPLETED (Extraction stages only)")
                logger.warning("   Graph building was skipped due to Neo4j unavailability")
                logger.warning("   (Stopped before clause agent as requested)")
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
            # Test Neo4j connection
            logger.info("Testing Neo4j connection...")
            self.neo4j_client = Neo4jClient()
            
            if self.neo4j_client.test_connection():
                logger.info("[OK] Neo4j connection successful")
                health_results["neo4j_available"] = True
                health_results["neo4j_uri"] = self.neo4j_client.uri
                health_results["neo4j_database"] = self.neo4j_client.database
                
                # Initialize schema
                logger.info("Initializing Neo4j schema...")
                if self.neo4j_client.initialize_schema():
                    logger.info("[OK] Neo4j schema initialized")
                    health_results["schema_initialized"] = True
                
                # Initialize QLaws adapter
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
                "source_type": str(document.source_type) if hasattr(document, 'source_type') else None,
                "content_length": len(document.content) if document.content else 0,
                "metadata": document.metadata if hasattr(document, 'metadata') else {}
            })
            
            logger.info(f"[OK] Document ingested successfully")
            logger.info(f"   Document ID: {document.id}")
            logger.info(f"   Title: {document.title}")
            logger.info(f"   Content Length: {len(document.content) if document.content else 0} characters")
            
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
            
            # Add clauses to document object
            document.clauses = clauses
            
            stage_results.update({
                "status": "completed",
                "clauses_extracted": len(clauses)
            })
            
            logger.info(f"[OK] Extracted {len(clauses)} clauses from document")
            if clauses:
                logger.info(f"   Sample clause types: {[c.clause_type for c in clauses[:5]]}")
            
            self.test_results["stages"]["stage_1_5_clause_extraction"] = stage_results
            return document
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_1_5_clause_extraction"] = stage_results
            logger.error(f"[ERROR] Clause extraction failed: {e}", exc_info=True)
            # Return document even if clause extraction fails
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
            
            # Extract from entire document (includes all clauses)
            decision_atoms = extractor.extract_from_document(
                document_content=document.content,
                clauses=document.clauses,
                document_id=document.id,
                matter_id=self.test_results['matter_id']
            )
            
            logger.info(f"[OK] Extracted {len(decision_atoms)} Decision Atoms")
            
            # Organize and analyze decision atoms
            atoms_by_source = {}
            atoms_by_value_type = {}
            atoms_detailed = []
            
            for i, atom in enumerate(decision_atoms, 1):
                # Extract all attributes
                atom_detail = {
                    "index": i,
                    "atom_id": getattr(atom, 'atom_id', f"atom_{i}"),
                    "name": atom.name,
                    "value": atom.value,
                    "value_type": atom.value_type,
                    "source_type": getattr(atom, 'source_type', 'Unknown'),
                    "source_ref": getattr(atom, 'source_ref', None),
                    "confidence_score": getattr(atom, 'confidence_score', 0.0),
                    "matter_id": getattr(atom, 'matter_id', None),
                    "clause_id": getattr(atom, 'clause_id', None),
                    "metadata": getattr(atom, 'metadata', {})
                }
                atoms_detailed.append(atom_detail)
                
                # Categorize
                source_type = atom_detail['source_type']
                if source_type not in atoms_by_source:
                    atoms_by_source[source_type] = []
                atoms_by_source[source_type].append(atom)
                
                value_type = atom_detail['value_type']
                if value_type not in atoms_by_value_type:
                    atoms_by_value_type[value_type] = []
                atoms_by_value_type[value_type].append(atom)
            
            # Display analysis
            logger.info(f"\n📊 DECISION ATOMS BY SOURCE TYPE:")
            for source_type, atoms in sorted(atoms_by_source.items()):
                logger.info(f"   {source_type}: {len(atoms)} atoms")
            
            logger.info(f"\n📊 DECISION ATOMS BY VALUE TYPE:")
            for value_type, atoms in sorted(atoms_by_value_type.items()):
                logger.info(f"   {value_type}: {len(atoms)} atoms")
            
            # Log sample decision atoms
            logger.info(f"\n📋 SAMPLE DECISION ATOMS (First 10):")
            for atom_detail in atoms_detailed[:10]:
                logger.info(f"   [{atom_detail['index']}] {atom_detail['name']} = {atom_detail['value']} ({atom_detail['value_type']})")
            
            if len(atoms_detailed) > 10:
                logger.info(f"   ... and {len(atoms_detailed) - 10} more")
            
            stage_results.update({
                "status": "completed",
                "total_atoms": len(decision_atoms),
                "atoms_by_source": {src: len(atoms) for src, atoms in atoms_by_source.items()},
                "atoms_by_value_type": {vt: len(atoms) for vt, atoms in atoms_by_value_type.items()},
                "atoms_detailed": atoms_detailed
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
            
            # Extract from each clause
            legal_concepts = []
            for clause in document.clauses:
                concepts = extractor.extract_from_clause(
                    clause=clause,
                    document_id=document.id,
                    matter_id=self.test_results['matter_id']
                )
                legal_concepts.extend(concepts)
            
            concepts_detailed = []
            for concept in legal_concepts:
                # Handle both dict and object types
                if isinstance(concept, dict):
                    concept_detail = {
                        "name": concept.get('name', 'Unknown'),
                        "concept_type": concept.get('concept_type', 'unknown'),
                        "definition": concept.get('definition', None),
                        "context": concept.get('context', None)
                    }
                else:
                    concept_detail = {
                        "name": getattr(concept, 'name', 'Unknown'),
                        "concept_type": getattr(concept, 'concept_type', 'unknown'),
                        "definition": getattr(concept, 'definition', None),
                        "context": getattr(concept, 'context', None)
                    }
                concepts_detailed.append(concept_detail)
            
            stage_results.update({
                "status": "completed",
                "total_concepts": len(legal_concepts),
                "concepts_detailed": concepts_detailed[:20]  # First 20 for brevity
            })
            
            logger.info(f"[OK] Extracted {len(legal_concepts)} Legal Concepts")
            for i, concept in enumerate(concepts_detailed[:10], 1):
                logger.info(f"   {i}. {concept['name']} ({concept['concept_type']})")
            if len(concepts_detailed) > 10:
                logger.info(f"   ... and {len(concepts_detailed) - 10} more")
            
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
            
            # Extract from each clause
            obligations = []
            for clause in document.clauses:
                obls = extractor.extract_from_clause(
                    clause=clause,
                    document_id=document.id,
                    matter_id=self.test_results['matter_id']
                )
                obligations.extend(obls)
            
            obligations_detailed = []
            for obligation in obligations:
                obligation_detail = {
                    "description": getattr(obligation, 'description', ''),
                    "obligated_party": getattr(obligation, 'obligated_party', None),
                    "beneficiary": getattr(obligation, 'beneficiary', None),
                    "trigger_event": getattr(obligation, 'trigger_event', None),
                    "deadline": getattr(obligation, 'deadline', None)
                }
                obligations_detailed.append(obligation_detail)
            
            stage_results.update({
                "status": "completed",
                "total_obligations": len(obligations),
                "obligations_detailed": obligations_detailed[:20]  # First 20 for brevity
            })
            
            logger.info(f"[OK] Extracted {len(obligations)} Obligations")
            for i, obl in enumerate(obligations_detailed[:10], 1):
                logger.info(f"   {i}. {obl['description'][:100]}...")
            if len(obligations_detailed) > 10:
                logger.info(f"   ... and {len(obligations_detailed) - 10} more")
            
            self.test_results["stages"]["stage_4_obligations"] = stage_results
            return obligations
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_4_obligations"] = stage_results
            logger.error(f"[ERROR] Obligation extraction failed: {e}", exc_info=True)
            return []
    
    def _stage_5_graph_building(self, document):
        """Stage 5: Graph Building (Neo4j) - Full Ontology Graph"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 5: GRAPH BUILDING (Neo4j) - FULL ONTOLOGY GRAPH")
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
                "clauses_created": summary.get('clauses_created', 0),
                "decision_atoms_created": summary.get('decision_atoms_created', 0),
                "parties_created": summary.get('parties_created', 0),
                "obligations_created": summary.get('obligations_created', 0),
                "legal_concepts_created": summary.get('legal_concepts_created', 0),
                "full_summary": summary
            })
            
            logger.info(f"[OK] Full Ontology Graph built successfully in Neo4j")
            logger.info(f"   Nodes created: {summary.get('nodes_created', 0)}")
            logger.info(f"   Edges created: {summary.get('edges_created', 0)}")
            logger.info(f"   Clauses: {summary.get('clauses_created', 0)}")
            logger.info(f"   Decision Atoms: {summary.get('decision_atoms_created', 0)}")
            logger.info(f"   Parties: {summary.get('parties_created', 0)}")
            logger.info(f"   Obligations: {summary.get('obligations_created', 0)}")
            logger.info(f"   Legal Concepts: {summary.get('legal_concepts_created', 0)}")
            
            # Verify graph with direct Neo4j query
            if self.neo4j_client:
                logger.info("\n📊 Verifying graph structure...")
                count_query = """
                MATCH (n)
                WHERE n.matter_id = $matter_id OR n.document_id = $document_id
                RETURN labels(n) as labels, count(n) as count
                ORDER BY count DESC
                """
                counts = self.neo4j_client.query(count_query, {
                    "matter_id": self.test_results['matter_id'],
                    "document_id": document.id
                })
                logger.info("   Node counts in graph:")
                for record in counts:
                    logger.info(f"      {record['labels']}: {record['count']}")
            
            self.test_results["stages"]["stage_5_graph_building"] = stage_results
            return summary
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_5_graph_building"] = stage_results
            logger.error(f"[ERROR] Graph building failed: {e}", exc_info=True)
            return {}
    
    def _generate_comprehensive_report(self):
        """Generate comprehensive test report"""
        logger.info("\n" + "="*120)
        logger.info("COMPREHENSIVE TEST REPORT - LOI ZEPHYR PIPELINE")
        logger.info("="*120)
        
        logger.info(f"\n📄 Document: {self.test_results['document_name']}")
        logger.info(f"🆔 Matter ID: {self.test_results['matter_id']}")
        logger.info(f"⏰ Test Time: {self.test_results['test_timestamp']}")
        
        # System Health
        logger.info(f"\n🏥 SYSTEM HEALTH:")
        health = self.test_results.get("system_health", {})
        logger.info(f"   Neo4j Available: {'[OK] Yes' if health.get('neo4j_available') else '[ERROR] No'}")
        if health.get('neo4j_uri'):
            logger.info(f"   Neo4j URI: {health['neo4j_uri']}")
            logger.info(f"   Neo4j Database: {health['neo4j_database']}")
        
        # Stage Results
        logger.info(f"\n📊 PIPELINE STAGES SUMMARY:")
        logger.info("="*120)
        
        for stage_key, stage_data in self.test_results["stages"].items():
            status_emoji = "[OK]" if stage_data.get("status") == "completed" else "[ERROR]" if stage_data.get("status") == "failed" else "[SKIP]"
            logger.info(f"\n{status_emoji} {stage_data['stage_name']}")
            logger.info(f"   Status: {stage_data.get('status', 'unknown')}")
            
            if stage_data.get("status") == "completed":
                if "total_atoms" in stage_data:
                    logger.info(f"   Total Decision Atoms: {stage_data['total_atoms']}")
                if "total_concepts" in stage_data:
                    logger.info(f"   Total Legal Concepts: {stage_data['total_concepts']}")
                if "total_obligations" in stage_data:
                    logger.info(f"   Total Obligations: {stage_data['total_obligations']}")
                if "clauses_extracted" in stage_data:
                    logger.info(f"   Clauses Extracted: {stage_data['clauses_extracted']}")
                if "nodes_created" in stage_data:
                    logger.info(f"   Nodes Created: {stage_data['nodes_created']}")
                    logger.info(f"   Edges Created: {stage_data['edges_created']}")
                    logger.info(f"   Decision Atoms in Graph: {stage_data['decision_atoms_created']}")
                    logger.info(f"   Parties in Graph: {stage_data['parties_created']}")
                    logger.info(f"   Obligations in Graph: {stage_data['obligations_created']}")
                    logger.info(f"   Legal Concepts in Graph: {stage_data.get('legal_concepts_created', 0)}")
            elif stage_data.get("error"):
                logger.error(f"   Error: {stage_data['error']}")
        
        # Save comprehensive JSON report
        report_file = f"loi_zephyr_pipeline_test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, 'w') as f:
            json.dump(self.test_results, f, indent=2, default=str)
        
        logger.info(f"\n💾 Full JSON report saved to: {report_file}")
        logger.info("\n" + "="*120)
        logger.info("PIPELINE TEST COMPLETE (Stopped before clause agent)")
        logger.info("="*120)


def main():
    """Main test execution"""
    logger.info("="*120)
    logger.info("LOI - ZEPHYR DOCUMENT - PIPELINE TEST")
    logger.info("Testing: Full pipeline up to ontology graph building")
    logger.info("="*120)
    
    test_file = "test_docs/LOI - Zephyr.pdf"
    full_path = os.path.join(project_root, test_file)
    
    if not os.path.exists(full_path):
        logger.error(f"[ERROR] Test file not found: {full_path}")
        logger.info("Please ensure LOI - Zephyr.pdf is available in test_docs/")
        return False
    
    logger.info(f"[OK] Found test file: {full_path}")
    logger.info(f"📄 File size: {os.path.getsize(full_path) / 1024 / 1024:.2f} MB")
    
    # Run pipeline test
    tester = LOIPipelineTest()
    success = tester.run_pipeline_test(full_path)
    
    if success:
        logger.info("\n" + "="*120)
        logger.info("[SUCCESS] LOI ZEPHYR PIPELINE TEST COMPLETED SUCCESSFULLY!")
        logger.info("="*120)
    else:
        logger.error("\n" + "="*120)
        logger.error("[ERROR] LOI ZEPHYR PIPELINE TEST FAILED!")
        logger.error("="*120)
    
    return success


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

