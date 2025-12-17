"""
Embedding Service for Vector Search

Generates embeddings for text content using OpenAI or sentence-transformers.
Used for semantic similarity search in Neo4j.
"""

from typing import List, Optional
from config.settings import (
    EMBEDDING_PROVIDER, EMBEDDING_MODEL, EMBEDDING_DIMENSION,
    OPENAI_API_KEY, SENTENCE_TRANSFORMERS_MODEL
)
import logging

logger = logging.getLogger(__name__)


class EmbeddingService:
    """
    Service for generating text embeddings.
    
    Supports:
    - OpenAI embeddings (text-embedding-ada-002, text-embedding-3-small, etc.)
    - Sentence-transformers (local models)
    
    Example:
        service = EmbeddingService()
        embedding = service.generate_embedding("This is a legal clause...")
    """
    
    def __init__(
        self,
        provider: Optional[str] = None,
        model: Optional[str] = None
    ):
        """
        Initialize embedding service.
        
        Args:
            provider: Embedding provider ('openai' or 'sentence-transformers')
            model: Model name (provider-specific)
        """
        self.provider = provider or EMBEDDING_PROVIDER
        self.model = model or EMBEDDING_MODEL
        self.dimension = EMBEDDING_DIMENSION
        
        # Initialize provider
        if self.provider == "openai":
            self._init_openai()
        elif self.provider == "sentence-transformers":
            self._init_sentence_transformers()
        else:
            raise ValueError(f"Unsupported embedding provider: {self.provider}")
    
    def _init_openai(self):
        """Initialize OpenAI client for embeddings"""
        try:
            from openai import OpenAI
            if not OPENAI_API_KEY:
                raise ValueError("OPENAI_API_KEY is required for OpenAI embeddings")
            self.client = OpenAI(api_key=OPENAI_API_KEY)
            logger.info(f"Initialized OpenAI embedding service with model: {self.model}")
        except ImportError:
            raise ImportError("openai package not installed. Install with: pip install openai")
    
    def _init_sentence_transformers(self):
        """Initialize sentence-transformers"""
        try:
            from sentence_transformers import SentenceTransformer
            self.model_instance = SentenceTransformer(SENTENCE_TRANSFORMERS_MODEL)
            # Get actual dimension from model
            self.dimension = self.model_instance.get_sentence_embedding_dimension()
            logger.info(f"Initialized sentence-transformers with model: {SENTENCE_TRANSFORMERS_MODEL}, dimension: {self.dimension}")
        except ImportError:
            raise ImportError("sentence-transformers package not installed. Install with: pip install sentence-transformers")
    
    def generate_embedding(self, text: str) -> List[float]:
        """
        Generate embedding for a single text.
        
        Args:
            text: Text to embed
            
        Returns:
            List of floats representing the embedding vector
        """
        if not text or not text.strip():
            logger.warning("Empty text provided for embedding, returning zero vector")
            return [0.0] * self.dimension
        
        if self.provider == "openai":
            return self._generate_openai_embedding(text)
        elif self.provider == "sentence-transformers":
            return self._generate_sentence_transformer_embedding(text)
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")
    
    def generate_embeddings_batch(self, texts: List[str], batch_size: int = 100) -> List[List[float]]:
        """
        Generate embeddings for multiple texts (batched for efficiency).
        
        Args:
            texts: List of texts to embed
            batch_size: Batch size for processing
            
        Returns:
            List of embedding vectors
        """
        if not texts:
            return []
        
        if self.provider == "openai":
            return self._generate_openai_embeddings_batch(texts, batch_size)
        elif self.provider == "sentence-transformers":
            return self._generate_sentence_transformer_embeddings_batch(texts, batch_size)
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")
    
    def _generate_openai_embedding(self, text: str) -> List[float]:
        """Generate embedding using OpenAI"""
        try:
            # FIX: Truncate text to prevent token limit errors
            # OpenAI embedding models have token limits (text-embedding-ada-002: 8191 tokens)
            # Approximate: 1 token ≈ 4 characters, so 8191 tokens ≈ 32,764 chars
            # Use safe margin: 6000 tokens ≈ 24,000 chars
            MAX_CHARS = 24000
            if len(text) > MAX_CHARS:
                logger.warning(f"Text too long ({len(text)} chars), truncating to {MAX_CHARS} chars for embedding")
                text = text[:MAX_CHARS]
            
            response = self.client.embeddings.create(
                model=self.model,
                input=text
            )
            return response.data[0].embedding
        except Exception as e:
            # Check if it's a token limit error and try truncating more aggressively
            if "maximum context length" in str(e) or "token" in str(e).lower():
                logger.warning(f"Token limit error, retrying with more aggressive truncation: {e}")
                # More aggressive truncation: 4000 tokens ≈ 16,000 chars
                text_truncated = text[:16000]
                try:
                    response = self.client.embeddings.create(
                        model=self.model,
                        input=text_truncated
                    )
                    return response.data[0].embedding
                except Exception as e2:
                    logger.error(f"Error generating OpenAI embedding even after truncation: {e2}")
                    raise
            else:
                logger.error(f"Error generating OpenAI embedding: {e}")
                raise
    
    def _generate_openai_embeddings_batch(self, texts: List[str], batch_size: int) -> List[List[float]]:
        """Generate embeddings in batches using OpenAI"""
        all_embeddings = []
        
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            try:
                response = self.client.embeddings.create(
                    model=self.model,
                    input=batch
                )
                batch_embeddings = [item.embedding for item in response.data]
                all_embeddings.extend(batch_embeddings)
            except Exception as e:
                logger.error(f"Error generating OpenAI embeddings batch {i//batch_size + 1}: {e}")
                # Fallback: generate one by one for this batch
                for text in batch:
                    try:
                        embedding = self._generate_openai_embedding(text)
                        all_embeddings.append(embedding)
                    except:
                        # Return zero vector if embedding fails
                        all_embeddings.append([0.0] * self.dimension)
        
        return all_embeddings
    
    def _generate_sentence_transformer_embedding(self, text: str) -> List[float]:
        """Generate embedding using sentence-transformers"""
        try:
            embedding = self.model_instance.encode(text, convert_to_numpy=True)
            return embedding.tolist()
        except Exception as e:
            logger.error(f"Error generating sentence-transformer embedding: {e}")
            raise
    
    def _generate_sentence_transformer_embeddings_batch(self, texts: List[str], batch_size: int) -> List[List[float]]:
        """Generate embeddings in batches using sentence-transformers"""
        try:
            embeddings = self.model_instance.encode(
                texts,
                batch_size=batch_size,
                convert_to_numpy=True,
                show_progress_bar=False
            )
            return embeddings.tolist()
        except Exception as e:
            logger.error(f"Error generating sentence-transformer embeddings batch: {e}")
            raise
