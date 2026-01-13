// ============================================================================
// SPA MVP GRAPH VISUALIZATION QUERIES
// ============================================================================

// 1. View complete MVP graph structure
// Shows all MVP nodes and their relationships

MATCH path = (m:Matter)-[:MATTER_HAS_DOCUMENT]->(d:Document)-[:DOCUMENT_HAS_CLAUSE]->(c:Clause)
WHERE n.matter_id = $matter_id
WITH path, m, d, c
OPTIONAL MATCH (c)-[:CLAUSE_HAS_DECISION_ATOM]->(da:DecisionAtom)
OPTIONAL MATCH (d)-[:HAS_PARTY|PARTY_TO]-(p:Party)
OPTIONAL MATCH (c)-[:CLAUSE_DEFINES_TERM]->(dt:DefinedTerm)
OPTIONAL MATCH (cp:ConditionPrecedent)-[:REQUIRED_FOR]->(e:EventConcept)
WHERE cp.matter_id = $matter_id
RETURN path, m, d, c, da, p, dt, cp, e
LIMIT 500

// 2. View MVP node types and counts

MATCH (n)
WHERE n.matter_id = $matter_id
AND labels(n)[0] IN ['Matter', 'Document', 'Clause', 'Party', 'ConditionPrecedent', 
                      'ApprovalConsent', 'EconomicTerm', 'Indemnity', 'RepresentationsWarranties',
                      'Covenant', 'DefinedTerm', 'DecisionAtom', 'TimingConcept', 'SurvivalPeriod', 'Evidence']
RETURN labels(n)[0] as node_type, count(n) as count
ORDER BY count DESC

// 3. View MVP edge types and counts

MATCH (a)-[r]->(b)
WHERE (a.matter_id = $matter_id OR b.matter_id = $matter_id)
AND type(r) IN ['MATTER_HAS_DOCUMENT', 'DOCUMENT_HAS_CLAUSE', 'CLAUSE_HAS_DECISION_ATOM',
                'CLAUSE_DEFINES_TERM', 'TERM_REFERENCED_IN_CLAUSE', 'HAS_PARTY', 'PARTY_TO',
                'REQUIRED_FOR', 'REP_CATEGORY_SURVIVES_UNTIL', 'CALCULATED_FROM']
RETURN type(r) as edge_type, count(r) as count
ORDER BY count DESC

// 4. View Evidence relationships (SUPPORTED_BY)

MATCH (n)-[r]->(e:Evidence)
WHERE n.matter_id = $matter_id
RETURN labels(n)[0] as source_type, type(r) as relationship_type, count(r) as count
ORDER BY count DESC

// 5. View Economic Terms and calculations

MATCH (et1:EconomicTerm)-[:CALCULATED_FROM]->(et2:EconomicTerm)
WHERE et1.matter_id = $matter_id
RETURN et1.name as calculated_term, et2.name as from_term, et1.value as value
LIMIT 50

// 6. View Representation Warranty Categories and survival periods

MATCH (rw:RepresentationsWarranties)-[:REP_CATEGORY_SURVIVES_UNTIL]->(sp:SurvivalPeriod)
WHERE rw.matter_id = $matter_id
RETURN rw.name as rep_category, sp.duration_months as survival_months, sp.type as survival_type
LIMIT 50

// 7. View Condition Precedents and their requirements

MATCH (cp:ConditionPrecedent)-[:REQUIRED_FOR]->(e:EventConcept)
WHERE cp.matter_id = $matter_id
RETURN cp.name as condition, e.name as required_for_event, cp.status as status
LIMIT 50
