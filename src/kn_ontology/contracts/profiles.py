"""A versioned, declarative domain profile: the types and constraints of a producer's statements.

A profile names its **object types** (with optional broader types and pinned SKOS concepts),
its **properties** (subject endpoint types, an object or literal range, the qualifiers each one
allows or requires, and whether its value is exclusive), and its **qualifier fields**. A
qualifier marked ``scope`` scopes a statement, such as a project, session, or scenario. Facets name
the properties and qualifiers a view may filter by. A profile shares meaning, not a storage schema.
"""

from collections.abc import Iterable
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from kn_ontology.contracts.base import SEMANTIC_VERSION_PATTERN, ArtifactContract, StrictRow
from kn_ontology.contracts.snapshot import canonical_digest
from kn_ontology.contracts.taxonomy import SHA256_PATTERN, ReferenceScheme

DOMAIN_PROFILE_SCHEMA_ID: Literal["kn-ontology.domain-profile"] = "kn-ontology.domain-profile"
DOMAIN_PROFILE_SCHEMA_VERSION: Literal["1.0.0"] = "1.0.0"
# A lowercase name: a profile namespace, a type, a property, or a qualifier field.
NAME_PATTERN = r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$"

Datatype = Literal["string", "integer", "decimal", "boolean", "date", "datetime", "quantity"]


class ConceptRef(StrictRow):
    """A concept of a reference scheme the profile pins."""

    scheme_id: str = Field(min_length=1)
    reference_id: str = Field(min_length=1)


class ObjectType(StrictRow):
    """A producer object type; an endpoint of a broader type also accepts this one."""

    name: str = Field(pattern=NAME_PATTERN)
    label: str = Field(min_length=1)
    broader: list[str] = Field(default_factory=list)
    concept: ConceptRef | None = None


class Unit(StrictRow):
    """A unit symbol and its exact factor to the property's first (base) unit."""

    symbol: str = Field(min_length=1)
    numerator: int = Field(default=1, ge=1)
    denominator: int = Field(default=1, ge=1)


class ObjectRange(StrictRow):
    """The value is a producer object of one of these types."""

    kind: Literal["object"]
    types: list[str] = Field(min_length=1)


class LiteralRange(StrictRow):
    """The value is a literal; a string may have a closed set, and a quantity needs units."""

    kind: Literal["literal"]
    datatype: Datatype
    allowed: list[str] = Field(default_factory=list)
    units: list[Unit] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_constraints(self) -> Self:
        if self.allowed and self.datatype != "string":
            raise ValueError("only a string range has allowed values")
        if len(set(self.allowed)) != len(self.allowed):
            raise ValueError("allowed values must be unique")
        if (self.datatype == "quantity") != bool(self.units):
            raise ValueError("a quantity range, and only a quantity range, declares units")
        if len({unit.symbol for unit in self.units}) != len(self.units):
            raise ValueError("unit symbols must be unique")
        if self.units and (self.units[0].numerator, self.units[0].denominator) != (1, 1):
            raise ValueError("the first unit is the base unit with factor 1")
        return self


Range = Annotated[ObjectRange | LiteralRange, Field(discriminator="kind")]


class PropertyType(StrictRow):
    """A typed property; an exclusive one has one value per subject in an overlapping scope."""

    name: str = Field(pattern=NAME_PATTERN)
    label: str = Field(min_length=1)
    subject_types: list[str] = Field(min_length=1)
    range: Range
    qualifiers: list[str] = Field(default_factory=list)
    required_qualifiers: list[str] = Field(default_factory=list)
    exclusive: bool = False
    concept: ConceptRef | None = None

    @model_validator(mode="after")
    def _check_qualifiers(self) -> Self:
        if len(set(self.qualifiers)) != len(self.qualifiers):
            raise ValueError(f"property {self.name} lists a qualifier twice")
        if not set(self.required_qualifiers) <= set(self.qualifiers):
            raise ValueError(f"property {self.name} requires a qualifier it does not allow")
        return self


class QualifierField(StrictRow):
    """A qualifier field; ``scope`` makes statements with different values disjoint."""

    name: str = Field(pattern=NAME_PATTERN)
    label: str = Field(min_length=1)
    scope: bool = False
    allowed: list[str] = Field(default_factory=list)


class ProfileRef(StrictRow):
    """The namespace, version, and content digest of the profile a statement follows."""

    namespace: str = Field(pattern=NAME_PATTERN)
    version: str = Field(pattern=SEMANTIC_VERSION_PATTERN)
    sha256: str = Field(pattern=SHA256_PATTERN)


class DomainProfile(ArtifactContract):
    """One version of a producer's declarative profile."""

    schema_id: Literal["kn-ontology.domain-profile"] = DOMAIN_PROFILE_SCHEMA_ID
    schema_version: Literal["1.0.0"] = DOMAIN_PROFILE_SCHEMA_VERSION
    kind: Literal["domain-profile"] = "domain-profile"
    namespace: str = Field(pattern=NAME_PATTERN)
    version: str = Field(pattern=SEMANTIC_VERSION_PATTERN)
    label: str = Field(min_length=1)
    schemes: list[ReferenceScheme] = Field(default_factory=list)
    object_types: list[ObjectType] = Field(min_length=1)
    properties: list[PropertyType] = Field(min_length=1)
    qualifiers: list[QualifierField] = Field(default_factory=list)
    facets: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_references(self) -> Self:
        types = _unique("object type", (row.name for row in self.object_types))
        properties = _unique("property", (row.name for row in self.properties))
        qualifiers = _unique("qualifier", (row.name for row in self.qualifiers))
        schemes = _unique("scheme", (row.scheme_id for row in self.schemes))
        _unique("facet", self.facets)
        for row in self.object_types:
            _known("broader type", row.broader, types)
        for prop in self.properties:
            _known("subject type", prop.subject_types, types)
            if isinstance(prop.range, ObjectRange):
                _known("object type", prop.range.types, types)
            _known("qualifier", prop.qualifiers, qualifiers)
        _known("scheme", (row.scheme_id for _, row in self.concepts()), schemes)
        _known("facet", self.facets, properties | qualifiers)
        _check_acyclic({row.name: row.broader for row in self.object_types})
        return self

    def concepts(self) -> list[tuple[str, ConceptRef]]:
        """Each object type's and property's name with the pinned concept it reuses."""
        named = [(row.name, row.concept) for row in self.object_types]
        named += [(row.name, row.concept) for row in self.properties]
        return [(name, concept) for name, concept in named if concept is not None]

    def find_type(self, name: str) -> ObjectType | None:
        return next((row for row in self.object_types if row.name == name), None)

    def find_property(self, name: str) -> PropertyType | None:
        return next((row for row in self.properties if row.name == name), None)

    def find_qualifier(self, name: str) -> QualifierField | None:
        return next((row for row in self.qualifiers if row.name == name), None)

    def is_a(self, name: str, ancestor: str) -> bool:
        """Whether type ``name`` is ``ancestor`` or one of its narrower types."""
        pending, seen = [name], set[str]()
        while pending:
            current = pending.pop()
            if current == ancestor:
                return True
            found = self.find_type(current)
            if found is not None and current not in seen:
                seen.add(current)
                pending.extend(found.broader)
        return False


def profile_ref(profile: DomainProfile) -> ProfileRef:
    """The reference a statement carries: the profile's identity and content digest."""
    return ProfileRef(
        namespace=profile.namespace,
        version=profile.version,
        sha256=canonical_digest(profile.model_dump(mode="json")),
    )


def _unique(what: str, names: Iterable[str]) -> set[str]:
    listed = list(names)
    if len(set(listed)) != len(listed):
        raise ValueError(f"profile {what} names must be unique")
    return set(listed)


def _known(what: str, names: Iterable[str], declared: set[str]) -> None:
    missing = sorted(set(names) - declared)
    if missing:
        raise ValueError(f"profile names an undeclared {what}: {', '.join(missing)}")


def _check_acyclic(broader: dict[str, list[str]]) -> None:
    state: dict[str, bool] = {}

    def visit(name: str) -> None:
        if state.get(name) is False:
            raise ValueError(f"object type {name} is its own broader type")
        if name in state:
            return
        state[name] = False
        for parent in broader[name]:
            visit(parent)
        state[name] = True

    for name in sorted(broader):
        visit(name)
