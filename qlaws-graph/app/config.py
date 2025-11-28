import logging
import os

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "legaltech123")

# Configure Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)