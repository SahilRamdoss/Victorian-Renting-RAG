import re
from typing import Optional, Tuple
from langsmith import traceable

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

    @traceable(name="input-security-pipeline")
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

        # Mask PII before its reaches the LLM
        pii_found = self.__pii_detector.detect(cleaned)
        if pii_found:
            cleaned = self.__pii_detector.mask(cleaned)
            notes.append(f"Input PII masked: {list[pii_found.keys()]}")

        return True, cleaned, notes

    @traceable(name="output-security-pipeline")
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

class OutputValidator:
    """
    Validate LLM output before returning it to the client.
    Catches PII leakage and hamrful content in responses.
    """

    HARMFUL_PATTERNS = [
        r"here('s| is) (how|the way) to (hack|steal|attack)",
        r"password is",
        r"api[_\s]?key",
    ]

    def __init__(self):
        self.__pii_detector = PIIDetector()

    def validate(self, output:str) -> tuple[str, list[str]]:
        """
        Validate and clean output
        Returns: (cleaned_output, list_of_warnings)
        """

        warnings = []

        # Check for PII leakage
        pii_found = self.__pii_detector.detect(output)

        if pii_found:
            output = self.__pii_detector.mask(output)
            warnings.append(f"PII masked in output: {list[pii_found.keys()]}")

        # Check for harmful content
        for pattern in self.HARMFUL_PATTERNS:
            if re.search(pattern=pattern, string=output):
                output = "[Response blocked: potentially harmful content]"
                warnings.append("Harmful content blocked")
                break

        return  output, warnings

    