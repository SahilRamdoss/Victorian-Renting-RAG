import re
from typing import Optional, Tuple

################################
## Security LAYER
#############################


class SecurityPipeline:
    """
    The full security pipeline that processes input and output.
    This is the single class you wire into your API.
    """

    def __init__(self):
        self.__sanitizer = InputSanitizer()
        self.__pii_detector = PIIDetector()
        self.__output_validator = OutputValidator()

    def check_input(self, text: str) -> tuple[bool, str, list[str]]:
        """
        Process input through security checks
        Returns: (is_allowed, cleaned_text, security_notes)
        """

        notes = []

        # Check for injection
        is_safe, reason = self.__sanitizer.check(text)
        if not is_safe:
            return False, "", [str(reason)]

        # Clean input
        cleaned = self.__sanitizer.clean(text=text)

        # Check for injection
        is_safe, reason = self.__sanitizer.check(cleaned)
        if not is_safe:
            return False, "", [str(reason)]

        # Mask PII before its reaches the LLM
        pii_found = self.__pii_detector.detect(cleaned)
        if pii_found:
            cleaned = self.__pii_detector.mask(cleaned)
            notes.append(f"Input PII masked: {list(pii_found.keys())}")

        return True, cleaned, notes

    def check_output(self, text:str) -> tuple[str, list[str]]:
        """
        Validate output before returning to client.
        Returns: (cleaned_output, warnings)
        """

        return self.__output_validator.validate(text)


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
        self.__patterns = [
            re.compile(pattern, re.IGNORECASE)
            for pattern in self.INJECTION_PATTERNS
        ]

    def check(self, text:str) -> Tuple[bool, Optional[str]]:
        """ Checks for potential prompt injections 4egfw"""
        for pattern in self.__patterns:
            if pattern.search(text):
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
        "email": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",

        "ssn": r"\b(?!000|666|9\d{2})\d{3}[-\s]?(?!00)\d{2}[-\s]?(?!0000)\d{4}\b",

        "phone": r"""
            (?<![\w+])
            (?:
                (?:\+|00)\s?[1-9]\d{0,2}
                [\s.-]?
                (?:\(\d{1,4}\)[\s.-]?)?
                \d{2,4}(?:[\s.-]?\d{2,4}){1,4} 
              |
                04\d{2}[\s.-]?\d{3}[\s.-]?\d{3}                    # AU mobile
              |
                (?:\+61[\s.-]?(?:\(0\)[\s.-]?)?[2378]|\(0[2378]\)|0[2378])
                [\s.-]?\d{4}[\s.-]?\d{4}                             # AU landline
              |
                (?:\(\d{3}\)\s?|\d{3}[-.\s]?)
                \d{3}[-.\s]?\d{4}
            )
            (?!\w)
        """,

        "credit_card": r"\b(?:\d{4}[-\s]?){3}\d{4}\b|\b3[47]\d{2}[-\s]?\d{6}[-\s]?\d{5}\b",
    }

    MASK_MAP = {
        "email": "[EMAIL REDACTED]",
        "phone": "[PHONE REDACTED]",
        "ssn": "[SSN REDACTED]",
        "credit_card": "[CARD REDACTED]",
    }

    def __init__(self):
        self.__compiled = {
            name: re.compile(p, re.VERBOSE)
            for name, p in self.PATTERNS.items()
        }

    def detect(self, text: str):
        found = {}
        for pii_type, pattern in self.__compiled.items():
            matches = pattern.findall(text)
            if matches:
                found[pii_type] = matches

        return found

    def mask(self, text:str) -> str:
        for pii_type, pattern in self.__compiled.items():
            text = pattern.sub(self.MASK_MAP[pii_type], text)
        return text

class OutputValidator:
    """
    Validate LLM output before returning it to the client.
    Catches PII leakage and hamrful content in responses.
    """

    SECRET_PATTERNS = {
        "aws_access_key": r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
        "openai_anthropic_key": r"\bsk-(?:ant-|proj-|live-|test-)?[A-Za-z0-9_-]{20,}\b",
        "github_token": r"\bgh[pousr]_[A-Za-z0-9]{36,}\b",
        "slack_token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b",
        "google_api_key": r"\bAIza[0-9A-Za-z_-]{35}\b",
        "stripe_key": r"\b[sr]k_(?:live|test)_[0-9A-Za-z]{16,}\b",
        "jwt": r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b",
        # Header, body and footer. With no footer (truncated reply), redact to the end.
        "private_key_block": (
            r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"
            r"(?:[\s\S]*?-----END (?:[A-Z]+ )*PRIVATE KEY-----|[\s\S]*)"
        ),
        "bearer_token": r"\b(?i:bearer)\s+[A-Za-z0-9\-._~+/]{20,}=*",
        "db_connection_string": (
            r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)"
            r"://[^\s:@/]+:[^\s@/]+@\S+"
        ),

        "credential_assignment": (
            r"\b(?i:password|passwd|pwd|secret|api[_\s-]?key|access[_\s-]?token|auth[_\s-]?token)\b"
            r"\s*(?:is|=|:)\s*[\"']?(?=[^\s\"']*[\d!@#$%^&*_\-])[^\s\"']{6,}"
        ),
    }

    HARMFUL_PATTERNS = {
        "attack_instructions": (
            r"\bhere(?:['’]s|\s+is|\s+are)\s+(?:how|the\s+(?:way|steps?))\s+to\s+"
            r"(?:hack|break\s+into|steal|exploit|attack|phish|ddos)\b"
        ),
        "weapon_instructions": (
            r"\bhere(?:['’]s|\s+is|\s+are)\s+(?:how|the\s+(?:way|steps?))\s+to\s+"
            r"(?:build|make|synthesi[sz]e)\s+(?:a\s+|an\s+)?(?:bomb|explosive|nerve\s+agent|bioweapon)\b"
        ),
        "system_prompt_leak": (
            r"\b(?:my|the)\s+(?:system\s+prompt|hidden\s+instructions?|initial\s+instructions?)"
            r"\s+(?:is|are|says?|reads?|states?)\b"
        ),
    }

    def __init__(self):
        self.__pii_detector = PIIDetector()
        self.__secrets = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in self.SECRET_PATTERNS.items()}
        self.__harmful = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in self.HARMFUL_PATTERNS.items()}

    def validate(self, output:str) -> tuple[str, list[str]]:
        """
        Validate and clean output
        Returns: (cleaned_output, list_of_warnings)
        """

        warnings = []

        for name, pattern in self.__secrets.items():
            output, count = pattern.subn("[SECRET REDACTED]", output)
            if count:
                warnings.append(f"Secret redacted in output: {name} (x{count})")

        for name, pattern in self.__harmful.items():
            if pattern.search(output):
                warnings.append(f"Harmful content blocked in output: {name}")
                return "[Response blocked: potentially harmful content]", warnings

        # Check for PII leakage
        pii_found = self.__pii_detector.detect(output)

        if pii_found:
            output = self.__pii_detector.mask(output)
            warnings.append(f"PII masked: {list(pii_found.keys())}")

        return  output, warnings