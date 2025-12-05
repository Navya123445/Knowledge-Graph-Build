import logging
from neo4j import GraphDatabase, basic_auth, Session
from .config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD
from .models import DocumentSchema, ClauseSchema, TermSchema

logger = logging.getLogger(__name__)


class LegalGraphDB:
    def __init__(self):
        # Initialize driver using config variables
        self.driver = GraphDatabase.driver(NEO4J_URI, auth=basic_auth(NEO4J_USER, NEO4J_PASSWORD))

    def close(self):
        self.driver.close()

    def get_session(self) -> Session:
        return self.driver.session()

    def create_indexes(self):
        """
        Creates constraints (which include indexes) to ensure data integrity
        and fast lookup speeds on IDs and Names.
        """
        queries = [
            "CREATE CONSTRAINT document_id_unique IF NOT EXISTS FOR (d:Document) REQUIRE d.doc_id IS UNIQUE",
            "CREATE INDEX document_client_idx IF NOT EXISTS FOR (d:Document) ON (d.client)",
            "CREATE CONSTRAINT clause_id_unique IF NOT EXISTS FOR (c:Clause) REQUIRE c.clause_id IS UNIQUE",
            "CREATE INDEX clause_type_idx IF NOT EXISTS FOR (c:Clause) ON (c.type)",
            "CREATE INDEX term_name_idx IF NOT EXISTS FOR (t:Term) ON (t.name)"
        ]

        with self.driver.session() as session:
            for q in queries:
                try:
                    session.run(q)
                    logger.info(f"Executed Schema Ops: {q}")
                except Exception as e:
                    logger.error(f"Schema Ops Failed: {e}")

    def create_full_document(self, doc: DocumentSchema):
        query = """
        MERGE (d:Document {doc_id: $doc_id})
        ON CREATE SET d.title = $title, d.client = $client, d.created_at = datetime()
        ON MATCH SET d.updated_at = datetime()
        RETURN d
        """
        with self.driver.session() as session:
            result = session.run(query, doc_id=doc.doc_id, title=doc.title, client=doc.client)
            return result.single()[0]

    def add_clause_to_document(self, doc_id: str, clause: ClauseSchema):
        query = """
        MATCH (d:Document {doc_id: $doc_id})
        MERGE (c:Clause {clause_id: $clause_id})
        SET c.text = $text, c.type = $type
        MERGE (d)-[:CONTAINS]->(c)
        RETURN d, c
        """
        with self.driver.session() as session:
            session.run(query, doc_id=doc_id, clause_id=clause.clause_id, text=clause.text, type=clause.type)
            for term in clause.terms:
                self.add_term_to_clause(clause.clause_id, term)

    def add_term_to_clause(self, clause_id: str, term: TermSchema):
        query = """
        MATCH (c:Clause {clause_id: $clause_id})
        MERGE (t:Term {name: $name})
        ON CREATE SET t.definition = $definition
        MERGE (c)-[:HAS_TERM]->(t)
        RETURN c, t
        """
        with self.driver.session() as session:
            session.run(query, clause_id=clause_id, name=term.name, definition=term.definition)

    def get_document_graph(self, doc_id: str):
        query = """
        MATCH (d:Document {doc_id: $doc_id})
        OPTIONAL MATCH (d)-[:CONTAINS]->(c:Clause)
        OPTIONAL MATCH (c)-[:HAS_TERM]->(t:Term)
        RETURN d, c, t
        """
        with self.driver.session() as session:
            result = session.run(query, doc_id=doc_id)
            return [record.data() for record in result]


# Create a singleton instance to be imported by other files
db = LegalGraphDB()