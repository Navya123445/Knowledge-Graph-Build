// ============================================================================
// SPA MVP GRAPH VISUALIZATION QUERIES
// ============================================================================
// Copy and paste these queries into Neo4j Browser to visualize your SPA graph
// Replace $document_id and $matter_id with actual values, or remove WHERE clauses
// ============================================================================

// 1. View complete MVP graph structure
// Shows all MVP nodes and their relationships
// Parameters: {document_id: 'your_document_id'} (optional)

MATCH path = (m:Matter)-[:MATTER_HAS_DOCUMENT]->(d:Document)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
WHERE d.document_id = $document_id  // Remove this line to see all documents
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
OPTIONAL MATCH (d)-[:HAS_PARTY|PARTY_TO]-(p:Party)
OPTIONAL MATCH (c)-[:CLAUSE_DEFINES_TERM]->(dt:DefinedTerm)
OPTIONAL MATCH (cp:ConditionPrecedent)-[:REQUIRED_FOR]->(e:EventConcept)
WHERE cp.document_id = $document_id  // Remove this line to see all documents
RETURN path, m, d, c, da, p, dt, cp, e
LIMIT 500

// ============================================================================

// 2. View MVP node types and counts
// Shows how many of each MVP node type exist in the graph

MATCH (n)
WHERE n.document_id = $document_id  // Remove this line to see all documents
AND labels(n)[0] IN ['Matter', 'Document', 'Clause', 'Party', 'ConditionPrecedent', 
                      'ApprovalConsent', 'EconomicTerm', 'Indemnity', 'RepresentationsWarranties',
                      'Covenant', 'DefinedTerm', 'DecisionAtom', 'TimingConcept', 'SurvivalPeriod', 'Evidence']
RETURN labels(n)[0] as node_type, count(n) as count
ORDER BY count DESC

// ============================================================================

// 3. View MVP edge types and counts
// Shows how many of each MVP edge type exist in the graph

MATCH (a)-[r]->(b)
WHERE (a.document_id = $document_id OR b.document_id = $document_id)  // Remove this line to see all documents
AND type(r) IN ['MATTER_HAS_DOCUMENT', 'DOCUMENT_HAS_CLAUSE', 'CLAUSE_HAS_DECISION_ATOM',
                'CLAUSE_DEFINES_TERM', 'TERM_REFERENCED_IN_CLAUSE', 'HAS_PARTY', 'PARTY_TO',
                'REQUIRED_FOR', 'REP_CATEGORY_SURVIVES_UNTIL', 'CALCULATED_FROM']
RETURN type(r) as edge_type, count(r) as count
ORDER BY count DESC

// ============================================================================

// 4. View Evidence relationships (SUPPORTED_BY pattern)
// Shows which nodes are supported by Evidence

MATCH (n)-[r]->(e:Evidence)
WHERE n.document_id = $document_id  // Remove this line to see all documents
RETURN labels(n)[0] as source_type, type(r) as relationship_type, count(r) as count
ORDER BY count DESC

// ============================================================================

// 5. View Economic Terms and calculations
// Shows EconomicTerm nodes and their CALCULATED_FROM relationships

MATCH (et1:EconomicTerm)-[:CALCULATED_FROM]->(et2:EconomicTerm)
WHERE et1.document_id = $document_id  // Remove this line to see all documents
RETURN et1.name as calculated_term, et2.name as from_term, et1.value as value
LIMIT 50

// ============================================================================

// 6. View Representation Warranty Categories and survival periods
// Shows RepresentationsWarranties nodes and their survival periods

MATCH (rw:RepresentationsWarranties)-[:REP_CATEGORY_SURVIVES_UNTIL]->(sp:SurvivalPeriod)
WHERE rw.document_id = $document_id  // Remove this line to see all documents
RETURN rw.name as rep_category, sp.duration_months as survival_months, sp.type as survival_type
LIMIT 50

// ============================================================================

// 7. View Condition Precedents and their requirements
// Shows ConditionPrecedent nodes and what events they're required for

MATCH (cp:ConditionPrecedent)-[:REQUIRED_FOR]->(e:EventConcept)
WHERE cp.document_id = $document_id  // Remove this line to see all documents
RETURN cp.name as condition, e.name as required_for_event, cp.status as status
LIMIT 50

// ============================================================================

// 8. View complete document structure (Matter → Document → Clause → DecisionAtom)
// Visual graph view of the core structure

MATCH path = (m:Matter)-[:MATTER_HAS_DOCUMENT]->(d:Document)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
WHERE d.document_id = $document_id  // Remove this line to see all documents
RETURN path
LIMIT 200

// ============================================================================

// 9. View Parties and their relationships to documents
// Shows all parties involved in the document

MATCH (d:Document)-[:HAS_PARTY|PARTY_TO]-(p:Party)
WHERE d.document_id = $document_id  // Remove this line to see all documents
RETURN d.name as document, p.name as party, labels(p) as party_types
ORDER BY document

// ============================================================================

// 10. View Defined Terms and where they're defined/referenced
// Shows DefinedTerm nodes and their relationships to clauses

MATCH (c:Clause)-[:CLAUSE_DEFINES_TERM]->(dt:DefinedTerm)
WHERE c.document_id = $document_id  // Remove this line to see all documents
OPTIONAL MATCH (dt)-[:TERM_REFERENCED_IN_CLAUSE]->(rc:Clause)
RETURN dt.name as term, c.text as defined_in_clause, count(rc) as referenced_in_clauses
LIMIT 50

// ============================================================================

// 11. View Indemnity terms and their limitations
// Shows Indemnity nodes and related threshold/limitation nodes

MATCH (i:Indemnity)
WHERE i.document_id = $document_id  // Remove this line to see all documents
OPTIONAL MATCH (i)-[:CAPPED_BY]->(cap:Threshold)
OPTIONAL MATCH (i)-[:SUBJECT_TO]->(basket:Threshold)
RETURN i.name as indemnity, cap.value as cap_value, basket.value as basket_value
LIMIT 50

// ============================================================================

// 12. View Approval/Consent requirements
// Shows ApprovalConsent nodes and what they're required for

MATCH (ac:ApprovalConsent)
WHERE ac.document_id = $document_id  // Remove this line to see all documents
OPTIONAL MATCH (ac)<-[:REQUIRES]-(o:Obligation)
RETURN ac.name as approval_consent, ac.type as type, ac.status as status, count(o) as required_by_obligations
LIMIT 50

// ============================================================================

// 13. View Covenants and their obligations
// Shows Covenant nodes and related obligations

MATCH (c:Covenant)
WHERE c.document_id = $document_id  // Remove this line to see all documents
OPTIONAL MATCH (c)-[:OBLIGATES]->(p:Party)
RETURN c.name as covenant, c.type as type, collect(p.name) as obligated_parties
LIMIT 50

// ============================================================================

// 14. View Time Periods and Survival Periods
// Shows TimingConcept and SurvivalPeriod nodes

MATCH (tp:TimingConcept)
WHERE tp.document_id = $document_id  // Remove this line to see all documents
RETURN tp.name as time_period, tp.type as type, tp.duration_months as duration_months
UNION
MATCH (sp:SurvivalPeriod)
WHERE sp.document_id = $document_id  // Remove this line to see all documents
RETURN sp.name as time_period, 'SurvivalPeriod' as type, sp.duration_months as duration_months
ORDER BY duration_months DESC
LIMIT 50

// ============================================================================

// 15. Complete MVP compliance check (all nodes and edges in one view)
// This query shows all MVP nodes and edges for a document

MATCH (m:Matter)-[:MATTER_HAS_DOCUMENT]->(d:Document)
WHERE d.document_id = $document_id  // Remove this line to see all documents
WITH m, d
OPTIONAL MATCH (d)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
OPTIONAL MATCH (d)-[:HAS_PARTY|PARTY_TO]-(p:Party)
OPTIONAL MATCH (c)-[:CLAUSE_DEFINES_TERM]->(dt:DefinedTerm)
OPTIONAL MATCH (cp:ConditionPrecedent)-[:REQUIRED_FOR]->(e:EventConcept)
WHERE cp.document_id = $document_id  // Remove this line to see all documents
OPTIONAL MATCH (rw:RepresentationsWarranties)-[:REP_CATEGORY_SURVIVES_UNTIL]->(sp:SurvivalPeriod)
WHERE rw.document_id = $document_id  // Remove this line to see all documents
OPTIONAL MATCH (et:EconomicTerm)-[:CALCULATED_FROM]->(et2:EconomicTerm)
WHERE et.document_id = $document_id  // Remove this line to see all documents
OPTIONAL MATCH (n)-[r]->(ev:Evidence)
WHERE n.document_id = $document_id  // Remove this line to see all documents
RETURN 
    m, d, c, da, p, dt, cp, e, rw, sp, et, et2, n, ev, r
LIMIT 1000

// ============================================================================
// END OF QUERIES
// ============================================================================

