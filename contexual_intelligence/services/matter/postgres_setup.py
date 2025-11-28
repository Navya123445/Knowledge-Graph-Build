"""
Postgres Database Setup

Creates database tables for Matter Service.
Can be run as a migration script or imported for programmatic setup.
"""

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from config.settings import (
    POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB,
    POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_SSL_MODE
)
import logging

logger = logging.getLogger(__name__)


def get_connection_string() -> str:
    """Build PostgreSQL connection string."""
    return (
        f"host={POSTGRES_HOST} "
        f"port={POSTGRES_PORT} "
        f"dbname={POSTGRES_DB} "
        f"user={POSTGRES_USER} "
        f"password={POSTGRES_PASSWORD} "
        f"sslmode={POSTGRES_SSL_MODE}"
    )


def create_tables():
    """
    Create all required tables for Matter Service.
    
    Tables:
    - matters: Matter information
    - documents: Document metadata
    - clauses: Clause information
    - decision_atoms: Decision Atom storage
    - policy_rules: Policy rules
    """
    conn = None
    try:
        conn = psycopg2.connect(get_connection_string())
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        
        # Create matters table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS matters (
                matter_id VARCHAR(255) PRIMARY KEY,
                tenant_id VARCHAR(255) NOT NULL,
                name VARCHAR(500) NOT NULL,
                client_id VARCHAR(255),
                status VARCHAR(50) DEFAULT 'active',
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        logger.info("Created 'matters' table")
        
        # Create documents table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                document_id VARCHAR(255) PRIMARY KEY,
                matter_id VARCHAR(255),
                tenant_id VARCHAR(255) NOT NULL,
                title VARCHAR(500) NOT NULL,
                document_type VARCHAR(100),
                version VARCHAR(50),
                file_path TEXT,
                source_type VARCHAR(50),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (matter_id) REFERENCES matters(matter_id) ON DELETE CASCADE
            );
        """)
        logger.info("Created 'documents' table")
        
        # Create clauses table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clauses (
                clause_id VARCHAR(255) PRIMARY KEY,
                document_id VARCHAR(255) NOT NULL,
                matter_id VARCHAR(255),
                tenant_id VARCHAR(255) NOT NULL,
                title VARCHAR(500) NOT NULL,
                clause_type VARCHAR(100),
                content TEXT,
                version_number INTEGER,
                status VARCHAR(50) DEFAULT 'draft',
                start_page INTEGER,
                end_page INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (document_id) REFERENCES documents(document_id) ON DELETE CASCADE,
                FOREIGN KEY (matter_id) REFERENCES matters(matter_id) ON DELETE CASCADE
            );
        """)
        logger.info("Created 'clauses' table")
        
        # Create decision_atoms table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS decision_atoms (
                atom_id VARCHAR(255) PRIMARY KEY,
                matter_id VARCHAR(255),
                clause_id VARCHAR(255),
                tenant_id VARCHAR(255) NOT NULL,
                name VARCHAR(100) NOT NULL,
                value TEXT NOT NULL,
                value_type VARCHAR(50) NOT NULL,
                source_type VARCHAR(50) NOT NULL,
                source_ref VARCHAR(255),
                confidence_score FLOAT DEFAULT 0.0 CHECK (confidence_score >= 0.0 AND confidence_score <= 1.0),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                metadata JSONB DEFAULT '{}',
                FOREIGN KEY (matter_id) REFERENCES matters(matter_id) ON DELETE CASCADE,
                FOREIGN KEY (clause_id) REFERENCES clauses(clause_id) ON DELETE CASCADE
            );
        """)
        logger.info("Created 'decision_atoms' table")
        
        # Create policy_rules table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS policy_rules (
                policy_id VARCHAR(255) PRIMARY KEY,
                tenant_id VARCHAR(255) NOT NULL,
                policy_name VARCHAR(500) NOT NULL,
                policy_type VARCHAR(100),
                scope VARCHAR(100),
                condition_expression TEXT NOT NULL,
                action VARCHAR(50) DEFAULT 'flag',
                suggested_fix TEXT,
                severity VARCHAR(50) DEFAULT 'warning',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                metadata JSONB DEFAULT '{}'
            );
        """)
        logger.info("Created 'policy_rules' table")
        
        # Create indexes for performance
        indexes = [
            ("matters_tenant_id_idx", "matters", "tenant_id"),
            ("matters_status_idx", "matters", "status"),
            ("documents_matter_id_idx", "documents", "matter_id"),
            ("documents_tenant_id_idx", "documents", "tenant_id"),
            ("clauses_document_id_idx", "clauses", "document_id"),
            ("clauses_matter_id_idx", "clauses", "matter_id"),
            ("clauses_tenant_id_idx", "clauses", "tenant_id"),
            ("decision_atoms_matter_id_idx", "decision_atoms", "matter_id"),
            ("decision_atoms_clause_id_idx", "decision_atoms", "clause_id"),
            ("decision_atoms_tenant_id_idx", "decision_atoms", "tenant_id"),
            ("decision_atoms_name_idx", "decision_atoms", "name"),
            ("decision_atoms_source_type_idx", "decision_atoms", "source_type"),
            ("policy_rules_tenant_id_idx", "policy_rules", "tenant_id"),
            ("policy_rules_scope_idx", "policy_rules", "scope"),
        ]
        
        for index_name, table_name, column_name in indexes:
            cursor.execute(f"""
                CREATE INDEX IF NOT EXISTS {index_name}
                ON {table_name}({column_name});
            """)
            logger.debug(f"Created index: {index_name}")
        
        logger.info("✅ All tables and indexes created successfully!")
        
        cursor.close()
        return True
        
    except psycopg2.Error as e:
        logger.error(f"PostgreSQL error: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return False
    finally:
        if conn:
            conn.close()


def drop_tables():
    """Drop all tables (use with caution!)."""
    conn = None
    try:
        conn = psycopg2.connect(get_connection_string())
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        
        tables = [
            "decision_atoms",
            "clauses",
            "documents",
            "policy_rules",
            "matters"
        ]
        
        for table in tables:
            cursor.execute(f"DROP TABLE IF EXISTS {table} CASCADE;")
            logger.info(f"Dropped table: {table}")
        
        cursor.close()
        logger.info("✅ All tables dropped successfully!")
        return True
        
    except psycopg2.Error as e:
        logger.error(f"PostgreSQL error: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return False
    finally:
        if conn:
            conn.close()


def main():
    """Main function to run schema setup."""
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "drop":
        logger.warning("Dropping all tables...")
        if drop_tables():
            logger.info("Tables dropped successfully")
            return 0
        else:
            logger.error("Failed to drop tables")
            return 1
    else:
        logger.info("Creating tables...")
        if create_tables():
            logger.info("Schema setup completed successfully!")
            return 0
        else:
            logger.error("Schema setup failed!")
            return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    exit(main())

