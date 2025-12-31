"""
Obligation Node Extractor

Extracts Obligation nodes from legal clauses by identifying:
- Modal verbs (shall, must, will, may)
- Party obligations (Seller shall, Buyer must)
- Performance requirements
- Delivery obligations
"""

from typing import List, Dict, Any, Optional
from services.generation.llm_service import LLMService
from config.schemas import Clause
import logging
import json
import re
import uuid
from datetime import datetime

logger = logging.getLogger(__name__)


class ObligationExtractor:
    """
    Extracts Obligation nodes from legal clauses.
    
    Identifies:
    - Party obligor (who must perform)
    - Obligation description (what must be done)
    - Performance deadline (when)
    - Conditions (if any)
    """
    
    def __init__(self, llm_service: Optional[LLMService] = None):
        self.llm_service = llm_service or LLMService()
        
        # Modal verbs indicating obligations
        self.obligation_indicators = [
            r'\bshall\b',
            r'\bmust\b',
            r'\bwill\b',
            r'\brequired to\b',
            r'\bobliged to\b',
            r'\bobligation to\b',
            r'\bhas to\b',
            r'\bneeds to\b'
        ]
        
        # Party patterns
        self.party_patterns = [
            r'\b(Seller|Sellers)\b',
            r'\b(Buyer|Buyers|Purchaser|Purchasers)\b',
            r'\b(Guarantor)\b',
            r'\b(Party|Parties)\b'
        ]
    
    def extract_from_clause(
        self,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract Obligation nodes from a clause.
        
        Args:
            clause: Clause object
            document_id: Document identifier
            matter_id: Optional matter identifier
        
        Returns:
            List of obligation dictionaries
        """
        logger.debug(f"Extracting obligations from clause: {clause.id}")
        
        # Quick check: Does clause contain obligation indicators?
        has_obligations = any(
            re.search(pattern, clause.content, re.IGNORECASE)
            for pattern in self.obligation_indicators
        )
        
        if not has_obligations:
            logger.debug(f"No obligation indicators in clause {clause.id}")
            return []
        
        # Try LLM extraction first
        try:
            obligations = self._llm_extract_obligations(clause, document_id, matter_id)
            if obligations and len(obligations) > 0:
                logger.info(f"Extracted {len(obligations)} obligations from clause {clause.id}")
                return obligations
            else:
                # LLM failed, try pattern matching
                logger.info(f"LLM returned no obligations, trying pattern matching for clause {clause.id}")
                return self._pattern_extract_obligations(clause, document_id, matter_id)
        except Exception as e:
            logger.warning(f"LLM extraction failed, falling back to pattern matching: {e}")
            return self._pattern_extract_obligations(clause, document_id, matter_id)
    
    def _llm_extract_obligations(
        self,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str],
        retry_count: int = 0,
        max_retries: int = 2
    ) -> List[Dict[str, Any]]:
        """Extract obligations using LLM with retry logic"""
        
        prompt = f"""Extract legal obligations from this clause. An obligation is a duty or requirement that a party must perform.

Clause Title: {clause.title}
Clause Type: {clause.clause_type}
Clause Content:
{clause.content[:2000]}

Extract ALL obligations mentioned. For each obligation, identify:
1. party_obligor: Who must perform (Seller, Buyer, Party name)
2. party_obligee: Who receives the benefit (if mentioned)
3. description: What must be done (brief, 1-2 sentences)
4. performance_deadline: When it must be done (if mentioned)
5. condition: Any conditions that trigger the obligation (if any)
6. obligation_type: Type (payment, transfer, delivery, reporting, compliance, notification, cooperation, indemnification)

CRITICAL FORMATTING REQUIREMENTS:
- Return ONLY valid JSON, no explanations before or after
- Start your response with {{ and end with }}
- Do NOT use markdown code blocks (no ```)
- Use double quotes for all strings
- Return empty array if no obligations found

Return in this EXACT format:
{{
    "obligations": [
        {{
            "party_obligor": "Seller",
            "party_obligee": "Buyer",
            "description": "Transfer all shares in the Company",
            "performance_deadline": "at Closing",
            "condition": "upon satisfaction of Conditions Precedent",
            "obligation_type": "transfer",
            "confidence": 0.95
        }}
    ]
}}

If no obligations, return: {{"obligations": []}}
"""
        
        system_prompt = """You are a legal obligation analyst. Extract obligations from clauses. 

CRITICAL: Return ONLY valid JSON. NO markdown. NO explanations. NO code blocks. 
Start with {{ and end with }}. Use this exact format: {{"obligations": [...]}}"""
        
        # Call LLM for obligation extraction
        response = self.llm_service.generate_text(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=3000
        )
        
        # Parse response
        obligations = self._parse_llm_response(response, clause, document_id, matter_id)
        
        # Retry logic if parsing failed and we haven't exceeded max retries
        if not obligations and retry_count < max_retries:
            # Check if clause actually has obligation indicators
            has_obligations = any(
                re.search(pattern, clause.content, re.IGNORECASE)
                for pattern in self.obligation_indicators
            )
            
            if has_obligations:
                logger.info(f"Retrying obligation extraction for clause {clause.id} (attempt {retry_count + 1}/{max_retries})")
                return self._llm_extract_obligations(clause, document_id, matter_id, retry_count + 1, max_retries)
        
        return obligations
    
    def _parse_llm_response(
        self,
        response: str,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Parse LLM response into obligation dictionaries with robust JSON extraction"""
        
        try:
            # Clean response
            response = response.strip()
            
            # Remove markdown code blocks if present
            if '```json' in response:
                response = re.sub(r'```json\s*', '', response)
                response = re.sub(r'```\s*', '', response)
            elif '```' in response:
                response = re.sub(r'```\s*', '', response)
            
            # Remove common prefixes/suffixes
            response = re.sub(r'^(Here\'s|Here is|The obligations are):\s*', '', response, flags=re.IGNORECASE)
            response = response.strip()
            
            # Try multiple JSON extraction strategies (ENHANCED)
            json_str = None
            
            # Strategy 1: Find JSON object with "obligations" key (enhanced pattern)
            json_match = re.search(r'\{(?:[^{}]|(?:\{[^{}]*\}))*"obligations"\s*:\s*\[(?:[^\[\]]|(?:\[[^\[\]]*\]))*\](?:[^{}]|(?:\{[^{}]*\}))*\}', response, re.DOTALL | re.MULTILINE)
            if json_match:
                json_str = json_match.group()
            else:
                # Strategy 2: Find JSON object with "obligations" (simpler pattern)
                json_match = re.search(r'\{[^{}]*"obligations"[^{}]*:\s*\[[^\]]*\][^{}]*\}', response, re.DOTALL)
                if json_match:
                    json_str = json_match.group()
                else:
                    # Strategy 3: Find any JSON object starting with {
                    json_match = re.search(r'\{(?:[^{}]|\{[^{}]*\})*\}', response, re.DOTALL)
                    if json_match:
                        json_str = json_match.group()
                    else:
                        # Strategy 4: Try to find JSON even if it has text before/after
                        start_idx = response.find('{"obligations')
                        if start_idx == -1:
                            start_idx = response.find("{'obligations")
                        if start_idx == -1:
                            start_idx = response.find('{\n"obligations')
                        
                        if start_idx >= 0:
                            # Find the matching closing brace
                            brace_count = 0
                            end_idx = start_idx
                            for i in range(start_idx, len(response)):
                                if response[i] == '{':
                                    brace_count += 1
                                elif response[i] == '}':
                                    brace_count -= 1
                                    if brace_count == 0:
                                        end_idx = i + 1
                                        break
                            if end_idx > start_idx:
                                json_str = response[start_idx:end_idx]
                        
                        if not json_str:
                            # Strategy 5: Try the entire response if it starts with {
                            if response.startswith('{'):
                                json_str = response
                            else:
                                logger.warning("LLM response doesn't contain valid JSON")
                                logger.debug(f"Response (first 500 chars): {response[:500]}")
                                return []
            
            # Fix common JSON issues (ENHANCED)
            # Remove any leading/trailing text that's not JSON
            first_brace = json_str.find('{')
            if first_brace > 0:
                json_str = json_str[first_brace:]
            last_brace = json_str.rfind('}')
            if last_brace >= 0 and last_brace < len(json_str) - 1:
                json_str = json_str[:last_brace + 1]
            
            # Fix smart quotes (but DO NOT touch escaped quotes - JSON parser handles them)
            # Only replace smart quotes that are NOT escaped
            # Strategy: Replace smart quotes only when they're not preceded by backslash
            json_str = re.sub(r'(?<!\\)"', '"', json_str)  # Replace smart double quotes (not escaped)
            json_str = re.sub(r'(?<!\\)"', '"', json_str)  # Replace smart double quotes (not escaped)
            json_str = re.sub(r"(?<!\\)'", "'", json_str)  # Replace smart single quotes (not escaped)
            json_str = re.sub(r"(?<!\\)'", "'", json_str)  # Replace smart single quotes (not escaped)
            
            # Remove trailing commas before } or ]
            json_str = re.sub(r',\s*([}\]])', r'\1', json_str)
            
            # Fix unescaped quotes inside string values (common LLM error)
            # The issue: "description": "text with "quotes" inside" breaks JSON
            # Solution: Use a state machine to escape quotes inside string values
            def fix_unescaped_quotes_in_strings(text):
                """Escape unescaped quotes that appear inside JSON string values"""
                result = []
                i = 0
                in_string = False
                escape_next = False
                string_start = -1
                
                while i < len(text):
                    char = text[i]
                    
                    if escape_next:
                        result.append(char)
                        escape_next = False
                        i += 1
                        continue
                    
                    if char == '\\':
                        result.append(char)
                        escape_next = True
                        i += 1
                        continue
                    
                    if char == '"':
                        if in_string:
                            # We're inside a string - check if this closes it
                            # Look ahead for : or , or } or ] (after whitespace)
                            j = i + 1
                            while j < len(text) and text[j] in ' \t\n\r':
                                j += 1
                            
                            if j < len(text) and text[j] in ':,\n}]':
                                # This closes the string
                                in_string = False
                                result.append(char)
                            else:
                                # This is an unescaped quote inside the string - escape it
                                result.append('\\"')
                        else:
                            # This opens a string
                            in_string = True
                            string_start = i
                            result.append(char)
                    else:
                        result.append(char)
                    
                    i += 1
                
                return ''.join(result)
            
            # Apply quote fixing
            try:
                json_str = fix_unescaped_quotes_in_strings(json_str)
            except Exception as e:
                logger.debug(f"Quote fixing failed, continuing with original: {e}")
            
            # Replace newlines with spaces (but preserve \n escape sequences)
            # First protect \n sequences
            json_str = json_str.replace('\\n', '__NEWLINE_ESCAPE__')
            json_str = re.sub(r'\n\s*', ' ', json_str)  # Replace actual newlines with spaces
            json_str = re.sub(r'\r\n', ' ', json_str)  # Replace Windows newlines
            json_str = json_str.replace('__NEWLINE_ESCAPE__', '\\n')  # Restore \n sequences
            
            # Parse JSON
            data = json.loads(json_str)
            obligations_data = data.get("obligations", [])
            
            # If empty, return empty list (not an error)
            if not obligations_data:
                return []
            
            # Convert to obligation dictionaries
            obligations = []
            for obl_data in obligations_data:
                # Validate required fields
                if not obl_data.get("description"):
                    continue
                
                obligation = {
                    "id": f"obl_{uuid.uuid4().hex[:12]}",
                    "obligation_id": f"obl_{uuid.uuid4().hex[:12]}",
                    "name": obl_data.get("description", "")[:100],  # First 100 chars as name
                    "description": obl_data.get("description", ""),
                    "party_obligor": obl_data.get("party_obligor", ""),
                    "party_obligee": obl_data.get("party_obligee"),
                    "performance_deadline": obl_data.get("performance_deadline"),
                    "condition": obl_data.get("condition"),
                    "obligation_type": obl_data.get("obligation_type", "generic"),
                    "confidence": float(obl_data.get("confidence", 0.8)),
                    "document_id": document_id,
                    "matter_id": matter_id,
                    "clause_id": clause.id,
                    "tenant_id": "default",
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat(),
                    "evidence_text": clause.content[:500]  # First 500 chars
                }
                obligations.append(obligation)
            
            return obligations
            
        except json.JSONDecodeError as e:
            # Enhanced error logging with context
            error_msg = str(e)
            error_pos = getattr(e, 'pos', None)
            error_col = getattr(e, 'colno', None)
            error_line = getattr(e, 'lineno', None)
            
            logger.warning(f"Failed to parse LLM response as JSON: {error_msg}")
            if error_pos is not None:
                # Show context around the error
                start = max(0, error_pos - 50)
                end = min(len(json_str), error_pos + 50)
                context = json_str[start:end]
                logger.warning(f"JSON error at position {error_pos} (line {error_line}, col {error_col}): ...{context}...")
            logger.debug(f"Full response ({len(response)} chars): {response[:1000]}")
            logger.debug(f"JSON string attempted ({len(json_str) if 'json_str' in locals() else 0} chars)")
            
            # Try to fix common issues and retry once
            if 'json_str' in locals():
                try:
                    # Re-apply quote fixing (the function is defined above in the try block)
                    # We need to re-escape quotes that might have been missed
                    fixed_json = json_str
                    # Apply the same fix_unescaped_quotes_in_strings logic inline
                    result = []
                    i = 0
                    in_string = False
                    escape_next = False
                    
                    while i < len(fixed_json):
                        char = fixed_json[i]
                        if escape_next:
                            result.append(char)
                            escape_next = False
                            i += 1
                            continue
                        if char == '\\':
                            result.append(char)
                            escape_next = True
                            i += 1
                            continue
                        if char == '"':
                            if in_string:
                                j = i + 1
                                while j < len(fixed_json) and fixed_json[j] in ' \t\n\r':
                                    j += 1
                                if j < len(fixed_json) and fixed_json[j] in ':,\n}]':
                                    in_string = False
                                    result.append(char)
                                else:
                                    result.append('\\"')
                            else:
                                in_string = True
                                result.append(char)
                        else:
                            result.append(char)
                        i += 1
                    
                    fixed_json = ''.join(result)
                    # Remove trailing commas
                    fixed_json = re.sub(r',(\s*[}\]])', r'\1', fixed_json)
                    fixed_json = re.sub(r',\s*,', ',', fixed_json)
                    # Protect newlines
                    fixed_json = fixed_json.replace('\\n', '__NEWLINE_ESCAPE__')
                    fixed_json = re.sub(r'\n\s*', ' ', fixed_json)
                    fixed_json = re.sub(r'\r\n', ' ', fixed_json)
                    fixed_json = fixed_json.replace('__NEWLINE_ESCAPE__', '\\n')
                    
                    # Try parsing again
                    data = json.loads(fixed_json)
                    obligations_data = data.get("obligations", [])
                    if obligations_data:
                        logger.info("Successfully parsed JSON after fixing quotes and commas in retry")
                        # Process obligations normally (reuse existing processing logic)
                        obligations = []
                        for ob_data in obligations_data:
                            if not ob_data.get("description"):
                                continue
                            obligation = {
                                "id": f"obl_{uuid.uuid4().hex[:12]}",
                                "obligation_id": f"obl_{uuid.uuid4().hex[:12]}",
                                "name": ob_data.get("description", "")[:100],
                                "description": ob_data.get("description", ""),
                                "party_obligor": ob_data.get("party_obligor", ""),
                                "party_obligee": ob_data.get("party_obligee"),
                                "performance_deadline": ob_data.get("performance_deadline"),
                                "condition": ob_data.get("condition"),
                                "obligation_type": ob_data.get("obligation_type", "generic"),
                                "confidence": float(ob_data.get("confidence", 0.8)),
                                "document_id": document_id,
                                "matter_id": matter_id,
                                "clause_id": clause.id,
                                "tenant_id": "default",
                                "created_at": datetime.now().isoformat(),
                                "updated_at": datetime.now().isoformat(),
                                "evidence_text": clause.content[:500]
                            }
                            obligations.append(obligation)
                        return obligations
                except Exception as retry_error:
                    logger.debug(f"Retry parsing also failed: {retry_error}")
                    pass  # Fall through to return []
            
            return []
        except Exception as e:
            logger.warning(f"Error parsing obligations: {e}")
            return []
    
    def _pattern_extract_obligations(
        self,
        clause: Clause,
        document_id: str,
        matter_id: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Fallback: Extract obligations using regex patterns"""
        
        obligations = []
        
        # Enhanced patterns for better obligation extraction
        patterns = [
            # Pattern 1: [Party] shall/must/will [action]
            r'(Seller|Buyer|Purchaser|Guarantor|Party|Parties)\s+(shall|must|will)\s+([^.;]+)',
            # Pattern 2: [Party] is required to/obligated to [action]
            r'(Seller|Buyer|Purchaser|Guarantor|Party|Parties)\s+(?:is|are)\s+(?:required|obligated)\s+to\s+([^.;]+)',
            # Pattern 3: [Party] undertakes to [action]
            r'(Seller|Buyer|Purchaser|Guarantor|Party|Parties)\s+(?:undertakes?|agrees?)\s+to\s+([^.;]+)',
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, clause.content, re.IGNORECASE)
            
            for match in matches:
                if len(match.groups()) == 3:
                    party = match.group(1)
                    modal = match.group(2)
                    action = match.group(3).strip()
                elif len(match.groups()) == 2:
                    party = match.group(1)
                    modal = "shall"
                    action = match.group(2).strip()
                else:
                    continue
                
                # Skip if action is too long (likely sentence fragment)
                if len(action) > 200:
                    action = action[:197] + "..."
                
                # Skip if action is too short
                if len(action) < 5:
                    continue
                
                obligation = {
                    "id": f"obl_{uuid.uuid4().hex[:12]}",
                    "obligation_id": f"obl_{uuid.uuid4().hex[:12]}",
                    "name": f"{party} {modal} {action[:50]}",
                    "description": f"{party} {modal} {action}",
                    "party_obligor": party,
                    "party_obligee": None,
                    "performance_deadline": None,
                    "condition": None,
                    "obligation_type": self._infer_obligation_type(action),
                    "confidence": 0.75,  # Pattern matching confidence
                    "document_id": document_id,
                    "matter_id": matter_id,
                    "clause_id": clause.id,
                    "tenant_id": "default",
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat(),
                    "evidence_text": match.group(0)
                }
                obligations.append(obligation)
        
        if obligations:
            logger.info(f"Pattern matching extracted {len(obligations)} obligations from clause {clause.id}")
        
        return obligations
    
    def _infer_obligation_type(self, action: str) -> str:
        """Infer obligation type from action description"""
        action_lower = action.lower()
        
        if any(word in action_lower for word in ['pay', 'payment', 'price', 'fee']):
            return 'payment'
        elif any(word in action_lower for word in ['transfer', 'convey', 'assign']):
            return 'transfer'
        elif any(word in action_lower for word in ['deliver', 'provide', 'supply']):
            return 'delivery'
        elif any(word in action_lower for word in ['notify', 'notice', 'inform']):
            return 'notification'
        elif any(word in action_lower for word in ['indemnify', 'hold harmless', 'defend']):
            return 'indemnification'
        elif any(word in action_lower for word in ['cooperate', 'assist', 'support']):
            return 'cooperation'
        elif any(word in action_lower for word in ['comply', 'compliance', 'observe']):
            return 'compliance'
        elif any(word in action_lower for word in ['report', 'reporting', 'disclose']):
            return 'reporting'
        else:
            return 'generic'

