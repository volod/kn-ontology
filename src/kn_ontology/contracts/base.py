"""Strict immutable bases shared by every recovery contract.

A record that lost or gained a field is refused where it is read, not where a missing key surfaces
much later, so every model forbids extras, is frozen, and validates strictly.
"""

from typing import Any, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

# A PEP 695 `type` alias would export as a `$ref`; the plain alias keeps the schemas inline.
JsonObject: TypeAlias = dict[str, Any]  # noqa: UP040

SCHEMA_ID_PATTERN = r"^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*$"
SEMANTIC_VERSION_PATTERN = r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$"


class StrictRow(BaseModel):
    """Strict nested row shared by the recovery records."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class ArtifactContract(BaseModel):
    """Strict immutable base for one version of a durable record: it carries its identity."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    schema_id: str = Field(pattern=SCHEMA_ID_PATTERN)
    schema_version: str = Field(pattern=SEMANTIC_VERSION_PATTERN)
