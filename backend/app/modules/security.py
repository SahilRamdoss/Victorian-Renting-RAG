import re
from typing import Optional, Tuple
from langsmith import traceable


class InputSanitizer:
    """Class to sanitize input from common promp injection patterns"""

    # Most common prompt injection techniques
    INJECTION_PATTERNS = [
        r"ignore\s+(all\s+)?previous\s+instructions",
        r"forget\s+(all\s+)?previous",
        r"new\s+instructions:",
        r"system\s*prompt",
        r"---\s*end\s*(of)?\s*prompt",
        r"pretend\s+you\s+are",
        r"act\s+as\s+(if\s+)?you",
        r"bypass\s+(all\s+)?restrictions",
    ]

    def __init__(self):
        self.patterns = [
            re.compile(pattern, re.IGNORECASE)
            for pattern in self.INJECTION_PATTERNS
        ]

    def check(self, text:str) -> Tuple[bool, Optional[str]]:
        """ Checks for potential prompt injections 4egfw"""
        for pattern in self.patterns:
            if re.match(pattern, text):
                return False, "Blocked: Potential Prompt Injection Detected"

        return True, None

    def clean(self, text) -> str:
        """Remove potentially dangerous delimiters from the input"""
        text = re.sub(r'[-]{3,}', '', text)
        text = re.sub(r'[=]{3,}', '', text)
        text = text.replace("{{", "{ {").replace("}}", "} }")

        return text.strip()

class PIIDetector:
    """
    Class to detect and mask personally identifiable information.
    Works on BOTH input (before LLM) and output (before client)
    """

    PATTERNS = {
        "email": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
        "phone": r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b",
        "ssn": r"\b\d{3}-\d{2}-\d{4}\b",
        "credit_card": r"\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b",
    }

    MASK_MAP = {
        "email": "[EMAIL REDACTED]",
        "phone": "[PHONE REDACTED]",
        "ssn": "[SSN REDACTED]",
        "credit_card": "[CARD REDACTED]"
    }

    def detect(self, text: str):
        found = {}
        for pii_type, pattern in self.PATTERNS.items():
            matches = re.findall(pattern=pattern, string=text)
            if matches:
                found[pii_type] = matches

        return found

    def mask(self, text:str) -> str:
        masked = text
        for pii_type, pattern in self.PATTERNS.items():
            masked = re.sub(pattern=pattern, repl=self.MASK_MAP[pii_type], string=masked)

        return masked