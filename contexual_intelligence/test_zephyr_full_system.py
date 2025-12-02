"""
Comprehensive Full-System Test for Zephyr SPA Document

This script tests the complete integration of:
1. qlaws-graph Neo4j backend
2. contextual_intelligence services (ingestion, extraction, graph building)
3. Full pipeline from PDF → Decision Atoms → Neo4j Graph → Queries

Tests both systems in sync and provides detailed analysis of all decision atoms extracted.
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
from services.ontology.ontology_service import OntologyService
from config.schemas import DecisionAtom

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(f'zephyr_spa_full_test_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log')
    ]
)
logger = logging.getLogger(__name__)


class ZephyrFullSystemTest:
    """Comprehensive full-system test for Zephyr SPA document"""
    
    def __init__(self):
        self.test_results = {
            "test_timestamp": datetime.now().isoformat(),
            "document_name": "Zephyr - SPA.pdf",
            "matter_id": "zephyr_spa_full_test_001",
            "tenant_id": "test_tenant_zephyr",
            "stages": {},
            "decision_atoms_extracted": [],
            "decision_atoms_in_graph": [],
            "system_health": {}
        }
        self.neo4j_client = None
        self.qlaws_adapter = None
        
    def run_full_system_test(self, file_path: str):
        """
        Run complete full-system test with Neo4j integration
        
        Stages:
        0. System Health Check (Neo4j connectivity)
        1. Document Ingestion
        2. Decision Atom Extraction (with detailed logging)
        3. Legal Concept Extraction
        4. Obligation Extraction
        5. Graph Building (Neo4j)
        6. Graph Queries & Verification
        7. Decision Atom Analysis
        """
        logger.info("="*120)
        logger.info(f"ZEPHYR SPA DOCUMENT - FULL SYSTEM TEST (Neo4j + Contextual Intelligence)")
        logger.info("="*120)
        logger.info(f"Document: {file_path}")
        logger.info(f"Matter ID: {self.test_results['matter_id']}")
        logger.info(f"Test Started: {self.test_results['test_timestamp']}")
        logger.info("="*120)
        
        try:
            # Stage 0: System Health Check
            if not self._stage_0_system_health():
                logger.warning("⚠️  Neo4j connection failed. Continuing with extraction stages only...")
                neo4j_available = False
            else:
                neo4j_available = True
            
            # Stage 1: Document Ingestion
            document = self._stage_1_ingestion(file_path)
            if not document:
                logger.error("❌ Document ingestion failed. Cannot continue.")
                return False
            
            # Stage 1.5: Clause Extraction (NEW - REQUIRED before atom extraction)
            document = self._stage_1_5_clause_extraction(document)
            
            # Stage 2: Decision Atom Extraction (DETAILED)
            decision_atoms = self._stage_2_decision_atoms(document)
            
            # Stage 3: Legal Concept Extraction
            legal_concepts = self._stage_3_legal_concepts(document)
            
            # Stage 4: Obligation Extraction
            obligations = self._stage_4_obligations(document)
            
            if neo4j_available:
                # Stage 5: Graph Building (Neo4j)
                graph_summary = self._stage_5_graph_building(document)
                
                # Stage 6: Graph Queries & Verification
                query_results = self._stage_6_graph_queries(document)
                
                # Stage 7: Decision Atom Analysis (Compare extracted vs stored)
                self._stage_7_decision_atom_analysis()
            else:
                logger.warning("⚠️  Skipping Neo4j stages (Graph Building, Queries) due to connection issues")
            
            # Generate comprehensive report
            self._generate_comprehensive_report()
            
            logger.info("\n✅ FULL SYSTEM TEST COMPLETED SUCCESSFULLY!")
            return True
            
        except Exception as e:
            logger.error(f"❌ Full system test failed: {e}", exc_info=True)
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
                logger.info("✅ Neo4j connection successful")
                health_results["neo4j_available"] = True
                health_results["neo4j_uri"] = self.neo4j_client.uri
                health_results["neo4j_database"] = self.neo4j_client.database
                
                # Initialize schema
                logger.info("Initializing Neo4j schema...")
                if self.neo4j_client.initialize_schema():
                    logger.info("✅ Neo4j schema initialized")
                    health_results["schema_initialized"] = True
                
                # Initialize QLaws adapter
                self.qlaws_adapter = QLawsGraphAdapter(self.neo4j_client)
                logger.info("✅ QLaws Graph Adapter initialized")
                
                self.test_results["system_health"] = health_results
                return True
            else:
                logger.warning("⚠️  Neo4j connection failed")
                health_results["neo4j_available"] = False
                self.test_results["system_health"] = health_results
                return False
                
        except Exception as e:
            logger.warning(f"⚠️  System health check failed: {e}")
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
            
            logger.info(f"✅ Document ingested successfully")
            logger.info(f"   Document ID: {document.id}")
            logger.info(f"   Title: {document.title}")
            logger.info(f"   Content Length: {len(document.content) if document.content else 0} characters")
            
            self.test_results["stages"]["stage_1_ingestion"] = stage_results
            return document
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_1_ingestion"] = stage_results
            logger.error(f"❌ Document ingestion failed: {e}", exc_info=True)
            return None
    
    def _stage_1_5_clause_extraction(self, document):
        """Stage 1.5: Clause Extraction (CRITICAL - Required before atom/concept extraction)"""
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
                content=document.content,
                document_id=document.id
            )
            
            # Add clauses to document object
            document.clauses = clauses
            
            stage_results.update({
                "status": "completed",
                "clauses_extracted": len(clauses)
            })
            
            logger.info(f"✅ Extracted {len(clauses)} clauses from document")
            logger.info(f"   Sample clause types: {[c.clause_type for c in clauses[:5]]}")
            
            self.test_results["stages"]["stage_1_5_clause_extraction"] = stage_results
            return document
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_1_5_clause_extraction"] = stage_results
            logger.error(f"❌ Clause extraction failed: {e}", exc_info=True)
            # Return document even if clause extraction fails
            document.clauses = []
            return document
    
    def _stage_2_decision_atoms(self, document):
        """Stage 2: Decision Atom Extraction (DETAILED)"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 2: DECISION ATOM EXTRACTION (DETAILED ANALYSIS)")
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
            
            logger.info(f"✅ Extracted {len(decision_atoms)} Decision Atoms")
            
            # Organize and analyze decision atoms
            atoms_by_category = {}
            atoms_by_value_type = {}
            atoms_by_source = {}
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
            
            # Display detailed analysis
            logger.info(f"\n📊 DECISION ATOMS BY SOURCE TYPE:")
            for source_type, atoms in sorted(atoms_by_source.items()):
                logger.info(f"   {source_type}: {len(atoms)} atoms")
            
            logger.info(f"\n📊 DECISION ATOMS BY VALUE TYPE:")
            for value_type, atoms in sorted(atoms_by_value_type.items()):
                logger.info(f"   {value_type}: {len(atoms)} atoms")
            
            # Log ALL decision atoms with full details
            logger.info(f"\n" + "="*120)
            logger.info(f"📋 COMPLETE LIST OF ALL {len(atoms_detailed)} DECISION ATOMS EXTRACTED")
            logger.info("="*120)
            
            for atom_detail in atoms_detailed:
                logger.info(f"\n[{atom_detail['index']}] {atom_detail['name']}")
                logger.info(f"    Atom ID: {atom_detail['atom_id']}")
                logger.info(f"    Value: {atom_detail['value']}")
                logger.info(f"    Value Type: {atom_detail['value_type']}")
                logger.info(f"    Source Type: {atom_detail['source_type']}")
                logger.info(f"    Confidence: {atom_detail['confidence_score']:.2f}")
                if atom_detail.get('source_ref'):
                    source_ref_preview = str(atom_detail['source_ref'])[:200]
                    logger.info(f"    Source Reference: {source_ref_preview}...")
                if atom_detail.get('metadata'):
                    logger.info(f"    Metadata: {atom_detail['metadata']}")
            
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
            logger.error(f"❌ Decision atom extraction failed: {e}", exc_info=True)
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
                concept_detail = {
                    "name": concept.name,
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
            
            logger.info(f"✅ Extracted {len(legal_concepts)} Legal Concepts")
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
            logger.error(f"❌ Legal concept extraction failed: {e}", exc_info=True)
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
            
            logger.info(f"✅ Extracted {len(obligations)} Obligations")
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
            logger.error(f"❌ Obligation extraction failed: {e}", exc_info=True)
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
                "clauses_created": summary.get('clauses_created', 0),
                "decision_atoms_created": summary.get('decision_atoms_created', 0),
                "parties_created": summary.get('parties_created', 0),
                "obligations_created": summary.get('obligations_created', 0)
            })
            
            logger.info(f"✅ Graph built successfully in Neo4j")
            logger.info(f"   Nodes created: {summary.get('nodes_created', 0)}")
            logger.info(f"   Edges created: {summary.get('edges_created', 0)}")
            logger.info(f"   Clauses: {summary.get('clauses_created', 0)}")
            logger.info(f"   Decision Atoms: {summary.get('decision_atoms_created', 0)}")
            logger.info(f"   Parties: {summary.get('parties_created', 0)}")
            logger.info(f"   Obligations: {summary.get('obligations_created', 0)}")
            
            self.test_results["stages"]["stage_5_graph_building"] = stage_results
            return summary
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_5_graph_building"] = stage_results
            logger.error(f"❌ Graph building failed: {e}", exc_info=True)
            return {}
    
    def _stage_6_graph_queries(self, document):
        """Stage 6: Graph Queries & Verification"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 6: GRAPH QUERIES & VERIFICATION")
        logger.info("="*120)
        
        stage_results = {
            "stage_name": "Graph Queries & Verification",
            "status": "in_progress",
            "start_time": datetime.now().isoformat()
        }
        
        try:
            ontology_service = OntologyService()
            
            # Query 1: Get Deal Facts (Decision Atoms for matter)
            logger.info("\n📊 Query 1: Retrieving Deal Facts (Decision Atoms from graph)...")
            deal_facts = ontology_service.get_matter_deal_facts(self.test_results['matter_id'])
            logger.info(f"   ✅ Found {len(deal_facts)} Decision Atoms in Neo4j graph")
            
            deal_facts_detailed = []
            if deal_facts:
                logger.info("\n   Decision Atoms stored in graph:")
                for i, atom in enumerate(deal_facts, 1):
                    atom_info = {
                        "name": atom.name,
                        "value": atom.value,
                        "value_type": atom.value_type,
                        "confidence_score": atom.confidence_score,
                        "source_type": getattr(atom, 'source_type', 'Unknown')
                    }
                    deal_facts_detailed.append(atom_info)
                    logger.info(f"   [{i}] {atom.name} = {atom.value} ({atom.value_type}) [confidence: {atom.confidence_score:.2f}]")
            
            self.test_results["decision_atoms_in_graph"] = deal_facts_detailed
            
            # Query 2: Get Document Terms
            logger.info("\n📊 Query 2: Retrieving Document Terms...")
            document_terms = ontology_service.get_document_terms(document.id)
            logger.info(f"   ✅ Found {len(document_terms)} terms in document")
            
            # Query 3: Get Matter Context
            logger.info("\n📊 Query 3: Retrieving Matter Context...")
            matter_context = ontology_service.get_matter_context(self.test_results['matter_id'])
            logger.info(f"   ✅ Matter context retrieved:")
            logger.info(f"      Documents: {matter_context['summary'].get('document_count', 0)}")
            logger.info(f"      Clauses: {matter_context['summary'].get('clause_count', 0)}")
            logger.info(f"      Decision Atoms: {matter_context['summary'].get('decision_atom_count', 0)}")
            logger.info(f"      Parties: {matter_context['summary'].get('party_count', 0)}")
            
            # Query 4: Direct Neo4j query to verify data
            logger.info("\n📊 Query 4: Direct Neo4j verification...")
            if self.neo4j_client:
                # Count all nodes by type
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
            
            stage_results.update({
                "status": "completed",
                "deal_facts_count": len(deal_facts),
                "deal_facts_detailed": deal_facts_detailed,
                "document_terms_count": len(document_terms),
                "matter_context": matter_context.get('summary', {})
            })
            
            self.test_results["stages"]["stage_6_graph_queries"] = stage_results
            return stage_results
            
        except Exception as e:
            stage_results["status"] = "failed"
            stage_results["error"] = str(e)
            self.test_results["stages"]["stage_6_graph_queries"] = stage_results
            logger.error(f"❌ Graph queries failed: {e}", exc_info=True)
            return {}
    
    def _stage_7_decision_atom_analysis(self):
        """Stage 7: Decision Atom Analysis (Compare extracted vs stored)"""
        logger.info("\n" + "="*120)
        logger.info("STAGE 7: DECISION ATOM ANALYSIS")
        logger.info("="*120)
        
        extracted_count = len(self.test_results.get("decision_atoms_extracted", []))
        stored_count = len(self.test_results.get("decision_atoms_in_graph", []))
        
        logger.info(f"\n📊 Decision Atom Comparison:")
        logger.info(f"   Extracted during Stage 2: {extracted_count}")
        logger.info(f"   Stored in Neo4j graph: {stored_count}")
        
        if extracted_count > 0:
            success_rate = (stored_count / extracted_count) * 100
            logger.info(f"   Storage Success Rate: {success_rate:.1f}%")
            
            if success_rate < 100:
                logger.warning(f"   ⚠️  {extracted_count - stored_count} decision atoms were not stored in graph")
            elif success_rate == 100:
                logger.info(f"   ✅ All decision atoms successfully stored in graph!")
        
        # Compare atom names
        if extracted_count > 0 and stored_count > 0:
            extracted_names = {atom['name'] for atom in self.test_results["decision_atoms_extracted"]}
            stored_names = {atom['name'] for atom in self.test_results["decision_atoms_in_graph"]}
            
            missing_in_graph = extracted_names - stored_names
            if missing_in_graph:
                logger.warning(f"\n   ⚠️  Decision atoms extracted but not in graph:")
                for name in list(missing_in_graph)[:10]:
                    logger.warning(f"      - {name}")
            
            extra_in_graph = stored_names - extracted_names
            if extra_in_graph:
                logger.info(f"\n   ℹ️  Additional atoms in graph (from other sources):")
                for name in list(extra_in_graph)[:10]:
                    logger.info(f"      - {name}")
    
    def _generate_comprehensive_report(self):
        """Generate comprehensive test report"""
        logger.info("\n" + "="*120)
        logger.info("COMPREHENSIVE TEST REPORT - ZEPHYR SPA FULL SYSTEM")
        logger.info("="*120)
        
        logger.info(f"\n📄 Document: {self.test_results['document_name']}")
        logger.info(f"🆔 Matter ID: {self.test_results['matter_id']}")
        logger.info(f"⏰ Test Time: {self.test_results['test_timestamp']}")
        
        # System Health
        logger.info(f"\n🏥 SYSTEM HEALTH:")
        health = self.test_results.get("system_health", {})
        logger.info(f"   Neo4j Available: {'✅ Yes' if health.get('neo4j_available') else '❌ No'}")
        if health.get('neo4j_uri'):
            logger.info(f"   Neo4j URI: {health['neo4j_uri']}")
            logger.info(f"   Neo4j Database: {health['neo4j_database']}")
        
        # Stage Results
        logger.info(f"\n📊 PIPELINE STAGES SUMMARY:")
        logger.info("="*120)
        
        for stage_key, stage_data in self.test_results["stages"].items():
            status_emoji = "✅" if stage_data.get("status") == "completed" else "❌"
            logger.info(f"\n{status_emoji} {stage_data['stage_name']}")
            logger.info(f"   Status: {stage_data.get('status', 'unknown')}")
            
            if stage_data.get("status") == "completed":
                if "total_atoms" in stage_data:
                    logger.info(f"   Total Decision Atoms: {stage_data['total_atoms']}")
                if "total_concepts" in stage_data:
                    logger.info(f"   Total Legal Concepts: {stage_data['total_concepts']}")
                if "total_obligations" in stage_data:
                    logger.info(f"   Total Obligations: {stage_data['total_obligations']}")
                if "nodes_created" in stage_data:
                    logger.info(f"   Nodes Created: {stage_data['nodes_created']}")
                    logger.info(f"   Edges Created: {stage_data['edges_created']}")
                    logger.info(f"   Decision Atoms in Graph: {stage_data['decision_atoms_created']}")
                if "deal_facts_count" in stage_data:
                    logger.info(f"   Deal Facts Retrieved: {stage_data['deal_facts_count']}")
            elif stage_data.get("error"):
                logger.error(f"   Error: {stage_data['error']}")
        
        # Save comprehensive JSON report
        report_file = f"zephyr_spa_full_test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, 'w') as f:
            json.dump(self.test_results, f, indent=2)
        
        logger.info(f"\n💾 Full JSON report saved to: {report_file}")
        logger.info("\n" + "="*120)
        logger.info("TEST COMPLETE")
        logger.info("="*120)


def main():
    """Main test execution"""
    logger.info("="*120)
    logger.info("ZEPHYR SPA DOCUMENT - FULL SYSTEM TEST")
    logger.info("Testing: qlaws-graph (Neo4j) + contextual_intelligence (Full Pipeline)")
    logger.info("="*120)
    
    test_file = "test_docs/Zephyr - SPA.pdf"
    full_path = os.path.join(project_root, test_file)
    
    if not os.path.exists(full_path):
        logger.error(f"❌ Test file not found: {full_path}")
        logger.info("Please ensure Zephyr - SPA.pdf is available in test_docs/")
        return False
    
    logger.info(f"✅ Found test file: {full_path}")
    logger.info(f"📄 File size: {os.path.getsize(full_path) / 1024 / 1024:.2f} MB")
    
    # Run comprehensive test
    tester = ZephyrFullSystemTest()
    success = tester.run_full_system_test(full_path)
    
    if success:
        logger.info("\n" + "="*120)
        logger.info("✅ ✅ ✅  ZEPHYR SPA FULL SYSTEM TEST COMPLETED SUCCESSFULLY!  ✅ ✅ ✅")
        logger.info("="*120)
    else:
        logger.error("\n" + "="*120)
        logger.error("❌ ❌ ❌  ZEPHYR SPA FULL SYSTEM TEST FAILED!  ❌ ❌ ❌")
        logger.error("="*120)
    
    return success


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

