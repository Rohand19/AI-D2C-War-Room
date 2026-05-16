import pytest

from app.core.errors import CitationValidationError
from app.services.citations import CitationEnforcer


def test_citation_enforcer_accepts_numbers_from_tool_results() -> None:
    CitationEnforcer().validate_structured_claims(
        "Campaign spent ₹18200 at 0.6x ROAS.",
        [{"spend": "18200", "roas": "0.6", "citations": [{"row_ids": ["1"]}]}],
    )


def test_citation_enforcer_rejects_uncited_numbers() -> None:
    with pytest.raises(CitationValidationError):
        CitationEnforcer().validate_structured_claims(
            "Campaign spent ₹99999 at 0.6x ROAS.",
            [{"spend": "18200", "roas": "0.6", "citations": [{"row_ids": ["1"]}]}],
        )

