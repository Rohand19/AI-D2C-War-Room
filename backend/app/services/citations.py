import re
from decimal import Decimal
from typing import Any

from app.core.errors import CitationValidationError

NUMBER_RE = re.compile(r"(?<![\w.])-?₹?\d+(?:,\d{3})*(?:\.\d+)?x?%?")


class CitationEnforcer:
    def validate_structured_claims(self, answer: str, cited_tool_results: list[dict[str, Any]]) -> None:
        numbers = [n.group(0) for n in NUMBER_RE.finditer(answer)]
        if not numbers:
            return
        allowed = set()
        for result in cited_tool_results:
            self._collect_numbers(result, allowed)
        missing = [number for number in numbers if self._normalize(number) not in allowed]
        if missing:
            raise CitationValidationError(f"Numerical claims lack cited tool support: {missing}")

    def _collect_numbers(self, value: Any, allowed: set[str]) -> None:
        if isinstance(value, dict):
            for child in value.values():
                self._collect_numbers(child, allowed)
        elif isinstance(value, list):
            for child in value:
                self._collect_numbers(child, allowed)
        elif isinstance(value, (int, float, Decimal, str)):
            text = str(value)
            for match in NUMBER_RE.finditer(text):
                allowed.add(self._normalize(match.group(0)))

    def _normalize(self, value: str) -> str:
        return value.replace("₹", "").replace(",", "").replace("x", "").replace("%", "")

