"""
LLM Service for Context Generation

This module provides a unified interface for multiple LLM providers:
- OpenAI (GPT-4, GPT-4o-mini)
- Anthropic (Claude)
- Cohere (optional)

Features:
- Multi-provider support
- Legal domain prompts
- Risk identification
- Recommendation generation
- Clause comparison
"""

from typing import List, Optional, Dict, Any
from config.settings import (
    LLM_PROVIDER, LLM_MODEL, LLM_TEMPERATURE, LLM_MAX_TOKENS,
    OPENAI_API_KEY, ANTHROPIC_API_KEY, ANTHROPIC_MODEL
)
from config.schemas import Risk, RiskSeverity, RiskCategory


class LLMService:
    """
    Unified LLM service supporting multiple providers.
    
    Provides methods for:
    - Text generation
    - Risk identification
    - Recommendation generation
    - Clause comparison
    
    Example:
        service = LLMService(provider="openai")
        response = service.generate_text("Analyze this contract...")
    """
    
    def __init__(self, provider: str = None, model: str = None, temperature: float = None):
        """
        Initialize LLM service.
        
        Args:
            provider: LLM provider ('openai', 'anthropic', 'cohere')
            model: Model name (provider-specific)
            temperature: Temperature for generation
        """
        self.provider = provider or LLM_PROVIDER
        self.model = model or LLM_MODEL
        self.temperature = temperature if temperature is not None else LLM_TEMPERATURE
        self.max_tokens = LLM_MAX_TOKENS
        
        # Initialize provider client
        if self.provider == "openai":
            self._init_openai()
        elif self.provider == "anthropic":
            self._init_anthropic()
        elif self.provider == "cohere":
            self._init_cohere()
        else:
            raise ValueError(f"Unsupported LLM provider: {self.provider}")
    
    def _init_openai(self):
        """Initialize OpenAI client"""
        try:
            import openai
            if not OPENAI_API_KEY:
                raise ValueError("OPENAI_API_KEY is required for OpenAI")
            # Set timeout for long-running requests (300 seconds = 5 minutes)
            from openai import OpenAI
            self.client = OpenAI(
                api_key=OPENAI_API_KEY,
                timeout=300.0  # 5 minutes timeout for reasoning models
            )
        except ImportError:
            raise ImportError("openai package not installed. Install with: pip install openai")
    
    def _init_anthropic(self):
        """Initialize Anthropic client"""
        try:
            from anthropic import Anthropic
            if not ANTHROPIC_API_KEY:
                raise ValueError("ANTHROPIC_API_KEY is required for Anthropic")
            self.client = Anthropic(api_key=ANTHROPIC_API_KEY)
            self.model = ANTHROPIC_MODEL
        except ImportError:
            raise ImportError("anthropic package not installed. Install with: pip install anthropic")
    
    def _init_cohere(self):
        """Initialize Cohere client (optional)"""
        try:
            import cohere
            from config.settings import COHERE_API_KEY
            if not COHERE_API_KEY:
                raise ValueError("COHERE_API_KEY is required for Cohere")
            self.client = cohere.Client(COHERE_API_KEY)
        except ImportError:
            raise ImportError("cohere package not installed. Install with: pip install cohere")
    
    def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: Optional[int] = None
    ) -> str:
        """
        Generate text using the configured LLM.
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            max_tokens: Maximum tokens to generate
        
        Returns:
            Generated text
        
        Example:
            response = service.generate_text("Summarize this contract...")
        """
        max_tokens = max_tokens or self.max_tokens
        
        if self.provider == "openai":
            return self._generate_openai(prompt, system_prompt, max_tokens)
        elif self.provider == "anthropic":
            return self._generate_anthropic(prompt, system_prompt, max_tokens)
        elif self.provider == "cohere":
            return self._generate_cohere(prompt, max_tokens)
        else:
            raise ValueError(f"Unsupported provider: {self.provider}")
    
    def _generate_openai(self, prompt: str, system_prompt: Optional[str], max_tokens: int) -> str:
        """Generate text using OpenAI"""
        import logging
        logger = logging.getLogger(__name__)
        
        try:
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            
            # Standard OpenAI API parameters
            kwargs = {
                "model": self.model,
                "messages": messages
            }
            
            # GPT-4o-mini and o-series models require max_completion_tokens instead of max_tokens
            # Check for o-series models: gpt-4o, gpt-4o-mini, o1, o1-preview, etc.
            model_lower = self.model.lower()
            is_o_series = (
                "gpt-4o" in model_lower or 
                "o1" in model_lower or 
                (model_lower.startswith("o") and "-" in model_lower)
            )
            
            if is_o_series:
                kwargs["max_completion_tokens"] = max_tokens
                logger.info(f"Using max_completion_tokens for o-series model: {self.model}")
            else:
                kwargs["max_tokens"] = max_tokens
                logger.debug(f"Using max_tokens for model: {self.model}")
            
            # Temperature is supported for most models
            if LLM_TEMPERATURE is not None:
                kwargs["temperature"] = LLM_TEMPERATURE
            elif self.temperature is not None:
                kwargs["temperature"] = self.temperature
            
            # Debug: Log the actual model name and kwargs being sent
            logger.info(f"OpenAI API call: model={self.model!r}, model_bytes={[hex(ord(c)) for c in self.model]}, kwargs_model={kwargs.get('model')!r}")
            logger.debug(f"OpenAI API call: max_tokens={max_tokens}, prompt_length={len(prompt)}")
            
            # Timeout is already set in client initialization (300 seconds)
            import time
            start_time = time.time()
            try:
                response = self.client.chat.completions.create(**kwargs)
                duration = time.time() - start_time
                logger.info(f"OpenAI API call completed in {duration:.2f}s (model: {self.model})")
            except Exception as e:
                duration = time.time() - start_time
                logger.error(f"OpenAI API error after {duration:.2f}s with model={self.model!r}: {e}")
                raise
            
            if not response or not response.choices:
                logger.error("OpenAI API returned empty response or no choices")
                logger.error(f"Full response object: {response}")
                return ""
            
            content = response.choices[0].message.content
            # Handle None or empty content
            if content is None:
                logger.error("OpenAI API returned None content")
                logger.error(f"Response object: {response}")
                logger.error(f"Choices: {response.choices}")
                logger.error(f"First choice: {response.choices[0] if response.choices else 'N/A'}")
                return ""
            
            if len(content) == 0:
                logger.error("OpenAI API returned empty string content")
                logger.error(f"Response object: {response}")
                logger.error(f"Message object: {response.choices[0].message}")
                return ""
            
            logger.info(f"OpenAI API returned content length: {len(content)}")
            logger.debug(f"OpenAI API content preview: {content[:500]}")
            return content or ""
        except Exception as e:
            logger.error(f"OpenAI API error: {str(e)}", exc_info=True)
            logger.error(f"Error type: {type(e).__name__}")
            raise
    
    def _generate_anthropic(self, prompt: str, system_prompt: Optional[str], max_tokens: int) -> str:
        """Generate text using Anthropic"""
        import time
        logger = logging.getLogger(__name__)
        system_message = system_prompt or ""
        
        start_time = time.time()
        response = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=self.temperature,
            system=system_message,
            messages=[{"role": "user", "content": prompt}]
        )
        duration = time.time() - start_time
        logger.info(f"Anthropic API call completed in {duration:.2f}s (model: {self.model})")
        
        return response.content[0].text
    
    def _generate_cohere(self, prompt: str, max_tokens: int) -> str:
        """Generate text using Cohere"""
        response = self.client.generate(
            model=self.model,
            prompt=prompt,
            max_tokens=max_tokens,
            temperature=self.temperature
        )
        
        return response.generations[0].text
    
    def identify_risks(
        self,
        document_content: str,
        context: Optional[str] = None
    ) -> List[Risk]:
        """
        Identify risks in a document.
        
        Args:
            document_content: Document content to analyze
            context: Optional additional context
        
        Returns:
            List of Risk models
        
        Example:
            risks = service.identify_risks(contract_text)
        """
        prompt = f"""Analyze the following legal document and identify potential risks.

DOCUMENT CONTENT:
{document_content[:4000]}

{f"ADDITIONAL CONTEXT:\n{context[:1000]}" if context else ""}

Identify risks in the following categories:
- Legal risks (non-compliance, liability issues)
- Financial risks (payment terms, penalties)
- Compliance risks (regulatory issues)
- Operational risks (process issues)
- Reputational risks (public relations issues)

For each risk, provide:
1. Risk description
2. Severity (low, medium, high, critical)
3. Category
4. Potential impact
5. Recommendations

Format as JSON with the following structure:
{{
    "risks": [
        {{
            "description": "Risk description",
            "severity": "low|medium|high|critical",
            "category": "legal|financial|compliance|operational|reputational",
            "impact": "Potential impact description",
            "recommendation": "Recommendation text"
        }}
    ]
}}
"""
        
        response = self.generate_text(
            prompt,
            system_prompt="You are a senior legal risk analyst. Provide precise, actionable risk assessments."
        )
        
        # Parse response and create Risk models
        risks = self._parse_risks_from_response(response)
        return risks
    
    def generate_recommendations(
        self,
        query: str,
        context: str,
        max_recommendations: int = 10
    ) -> List[str]:
        """
        Generate recommendations based on query and context.
        
        Args:
            query: User query or question
            context: Context from retrieved documents
            max_recommendations: Maximum number of recommendations
        
        Returns:
            List of recommendation strings
        
        Example:
            recommendations = service.generate_recommendations(
                "What should I do about this contract?",
                context_text
            )
        """
        prompt = f"""Based on the following context, provide actionable recommendations for the query.

QUERY: {query}

CONTEXT:
{context[:3000]}

Provide {max_recommendations} specific, actionable recommendations. Each recommendation should:
1. Be specific and actionable
2. Reference relevant information from the context
3. Be prioritized by importance
4. Include rationale

Format as a numbered list.
"""
        
        response = self.generate_text(
            prompt,
            system_prompt="You are a legal advisor providing actionable recommendations."
        )
        
        # Parse recommendations from response
        recommendations = self._parse_recommendations(response)
        return recommendations[:max_recommendations]
    
    def compare_clauses(
        self,
        clause1_content: str,
        clause2_content: str,
        clause_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Compare two contract clauses.
        
        Args:
            clause1_content: First clause content
            clause2_content: Second clause content
            clause_type: Optional clause type (e.g., "termination", "payment")
        
        Returns:
            Dictionary with comparison results
        
        Example:
            comparison = service.compare_clauses(clause1, clause2, "termination")
        """
        prompt = f"""Compare the following two contract clauses and identify key differences.

CLAUSE 1:
{clause1_content}

CLAUSE 2:
{clause2_content}

{f"CLAUSE TYPE: {clause_type}" if clause_type else ""}

Provide a detailed comparison including:
1. Key differences
2. Similarities
3. Potential implications
4. Which clause is more favorable (and to whom)
5. Recommendations

Format as JSON:
{{
    "differences": ["Difference 1", "Difference 2"],
    "similarities": ["Similarity 1", "Similarity 2"],
    "implications": ["Implication 1", "Implication 2"],
    "favorability": "Clause 1 is more favorable to [party] because...",
    "recommendations": ["Recommendation 1", "Recommendation 2"]
}}
"""
        
        response = self.generate_text(
            prompt,
            system_prompt="You are a contract analysis expert. Provide detailed, accurate comparisons."
        )
        
        # Parse comparison from response
        comparison = self._parse_comparison(response)
        return comparison
    
    def extract_facts(
        self,
        document_content: str,
        max_facts: int = 20
    ) -> List[str]:
        """
        Extract key facts from a document.
        
        Args:
            document_content: Document content
            max_facts: Maximum number of facts to extract
        
        Returns:
            List of fact strings
        
        Example:
            facts = service.extract_facts(contract_text, max_facts=15)
        """
        prompt = f"""Extract key facts from the following legal document.

DOCUMENT:
{document_content[:4000]}

Extract {max_facts} key facts. Each fact should be:
1. Specific and verifiable
2. Important to understanding the document
3. Clearly stated

Format as a numbered list of facts.
"""
        
        response = self.generate_text(
            prompt,
            system_prompt="You are a legal analyst extracting key facts from documents."
        )
        
        facts = self._parse_list_items(response)
        return facts[:max_facts]
    
    def _parse_risks_from_response(self, response: str) -> List[Risk]:
        """Parse risks from LLM response"""
        import json
        import re
        
        risks = []
        
        # Try to extract JSON from response
        json_match = re.search(r'\{.*\}', response, re.DOTALL)
        if json_match:
            try:
                data = json.loads(json_match.group(0))
                for risk_data in data.get("risks", []):
                    risk = Risk(
                        title=risk_data.get("title", risk_data.get("description", "Risk")[:100]),
                        description=risk_data.get("description", ""),
                        severity=RiskSeverity(risk_data.get("severity", "medium")),
                        category=RiskCategory(risk_data.get("category", "legal")),
                        mitigation=risk_data.get("recommendation", risk_data.get("mitigation", ""))
                    )
                    risks.append(risk)
            except:
                pass
        
        # Fallback: parse from text
        if not risks:
            # Simple text parsing fallback
            lines = response.split('\n')
            for line in lines:
                if any(severity in line.lower() for severity in ['critical', 'high', 'medium', 'low']):
                    risks.append(Risk(
                        title="Risk",
                        description=line.strip(),
                        severity=RiskSeverity.MEDIUM,
                        category=RiskCategory.LEGAL
                    ))
        
        return risks
    
    def _parse_recommendations(self, response: str) -> List[str]:
        """Parse recommendations from response"""
        recommendations = self._parse_list_items(response)
        return [r.strip() for r in recommendations if r.strip()]
    
    def _parse_comparison(self, response: str) -> Dict[str, Any]:
        """Parse clause comparison from response"""
        import json
        import re
        
        # Try to extract JSON
        json_match = re.search(r'\{.*\}', response, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except:
                pass
        
        # Fallback: structure from text
        return {
            "differences": self._parse_list_items(response, keyword="difference"),
            "similarities": self._parse_list_items(response, keyword="similarity"),
            "implications": self._parse_list_items(response, keyword="implication"),
            "favorability": response[:500],
            "recommendations": self._parse_list_items(response, keyword="recommendation")
        }
    
    def _parse_list_items(self, text: str, keyword: Optional[str] = None) -> List[str]:
        """Parse numbered or bulleted list items from text"""
        import re
        
        items = []
        
        # Pattern for numbered lists
        pattern = r'(?:^|\n)\s*(?:\d+[\.\)]|\-|\*)\s+(.+?)(?=\n\s*(?:\d+[\.\)]|\-|\*)|\n\n|$)'
        matches = re.findall(pattern, text, re.MULTILINE)
        
        for match in matches:
            item = match.strip()
            if keyword:
                if keyword.lower() in item.lower():
                    items.append(item)
            else:
                items.append(item)
        
        return items if items else [text]  # Fallback to full text if no list found

