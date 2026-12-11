"""Diagnostics a producer keeps beside a statement set: refused inputs and reviewable leads.

A **refused** input or decision never enters the record; its diagnostic names the first problem
found. A **lead** is a finding for a reviewer, such as objects that share a label or a reference
concept without an accepted identity, or a decision about an input that was not admitted.
"""

from typing import Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import StrictRow

# A refused input never enters the record; a lead is a reviewable finding beside it.
DiagnosticStatus = Literal["refused", "lead"]
ProfileCode = Literal[
    "malformed",
    "profile-mismatch",
    "conflicting-object",
    "unknown-object-type",
    "unknown-scheme",
    "unknown-concept",
    "unknown-property",
    "unknown-object",
    "subject-type",
    "object-type",
    "datatype",
    "value-not-allowed",
    "unit",
    "undeclared-qualifier",
    "qualifier-value",
    "missing-qualifier",
    "identity-type",
    "invalid-decision",
    "unknown-target",
    "shared-label",
    "unsafe-identity",
    "overlapping-identity",
]
LEAD_CODES: frozenset[str] = frozenset(
    {"shared-label", "unsafe-identity", "overlapping-identity", "unknown-target"}
)


class ProfileDiagnostic(StrictRow):
    """Why an input was refused, or a lead to review; kept by the producer beside the record."""

    target_id: str = Field(min_length=1)
    status: DiagnosticStatus
    code: ProfileCode
    detail: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check_status(self) -> Self:
        expected = "lead" if self.code in LEAD_CODES else "refused"
        if self.status != expected:
            raise ValueError(f"diagnostic {self.code} has status {expected}")
        return self


def profile_diagnostic(target_id: str, code: ProfileCode, detail: str) -> ProfileDiagnostic:
    """A diagnostic with the status its code implies."""
    status: DiagnosticStatus = "lead" if code in LEAD_CODES else "refused"
    return ProfileDiagnostic(target_id=target_id, status=status, code=code, detail=detail)
