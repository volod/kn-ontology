"""Validate producer objects and statements against one domain profile.

The same validator serves every profile. It refuses an input with one diagnostic naming the first
problem found: a payload that is not a valid record, another profile, an unknown type, property,
or object, a wrong endpoint type, a literal of the wrong datatype, value, or unit, an undeclared
or disallowed qualifier, or a missing required one. Admitted inputs are returned by ID; identical
repeats collapse, and differing records under one object ID are both refused.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from kn_ontology.contracts.profile_diagnostics import (
    ProfileCode,
    ProfileDiagnostic,
    profile_diagnostic,
)
from kn_ontology.contracts.profiles import DomainProfile, ObjectRange, PropertyType, profile_ref
from kn_ontology.contracts.snapshot import canonical_digest
from kn_ontology.contracts.statements import (
    LiteralValue,
    ObjectValue,
    ProducerObject,
    Statement,
)
from kn_ontology.profiles.values import ValueProblem, check_literal
from kn_ontology.taxonomy.input import Scheme

# What a caller passes: a typed record, or its JSON object as another producer exchanged it.
ObjectInput = ProducerObject | Mapping[str, object]
StatementInput = Statement | Mapping[str, object]
PAYLOAD_PREFIX = "payload-"
type Check[T] = Callable[[T], None]


class Refusal(Exception):
    def __init__(self, code: ProfileCode, detail: str) -> None:
        super().__init__(detail)
        self.code: ProfileCode = code
        self.detail = detail


@dataclass
class Admitted[T]:
    """Admitted records by ID and the diagnostics of the refused ones."""

    rows: dict[str, T] = field(default_factory=dict)
    diagnostics: list[ProfileDiagnostic] = field(default_factory=list)


class ProfileValidator:
    """Checks inputs against one profile and, when supplied, its pinned schemes' concepts."""

    def __init__(self, profile: DomainProfile, schemes: Sequence[Scheme] = ()) -> None:
        self.profile = profile
        self.ref = profile_ref(profile)
        self._concepts = _pinned_concepts(profile, schemes) if schemes else None

    def objects(self, inputs: Iterable[ObjectInput]) -> Admitted[ProducerObject]:
        result = Admitted[ProducerObject]()
        copies: dict[str, set[str]] = defaultdict(set)
        parsed: dict[str, ProducerObject] = {}
        for payload in inputs:
            try:
                row = _parse(ProducerObject, payload)
            except Refusal as refusal:
                found = payload.get("object_id") if isinstance(payload, Mapping) else None
                target = found if isinstance(found, str) and found else payload_target(payload)
                result.diagnostics.append(profile_diagnostic(target, refusal.code, refusal.detail))
                continue
            copies[row.object_id].add(canonical_digest(row.model_dump(mode="json")))
            parsed[row.object_id] = row
        for key in sorted(parsed):
            if len(copies[key]) > 1:
                detail = f"{len(copies[key])} different records share this object ID"
                result.diagnostics.append(profile_diagnostic(key, "conflicting-object", detail))
                continue
            _admit(key, parsed[key], self._check_object, result)
        return result

    def statements(
        self, inputs: Iterable[StatementInput], objects: Mapping[str, ProducerObject]
    ) -> Admitted[Statement]:
        result = Admitted[Statement]()
        for payload in inputs:
            try:
                row = _parse(Statement, payload)
            except Refusal as refusal:
                target = payload_target(payload)
                result.diagnostics.append(profile_diagnostic(target, refusal.code, refusal.detail))
                continue
            if row.statement_id not in result.rows:
                _admit(row.statement_id, row, lambda item: self._check(item, objects), result)
        return result

    def _check_object(self, row: ProducerObject) -> None:
        if self.profile.find_type(row.type) is None:
            raise Refusal("unknown-object-type", f"type {row.type} is not in the profile")
        pinned = {scheme.scheme_id for scheme in self.profile.schemes}
        for mapping in row.mappings:
            if mapping.scheme_id not in pinned:
                raise Refusal("unknown-scheme", f"scheme {mapping.scheme_id} is not pinned")
            known = None if self._concepts is None else self._concepts[mapping.scheme_id]
            if known is not None and mapping.reference_id not in known:
                detail = f"{mapping.reference_id} is not a concept of {mapping.scheme_id}"
                raise Refusal("unknown-concept", detail)

    def _check(self, row: Statement, objects: Mapping[str, ProducerObject]) -> None:
        if row.profile != self.ref:
            named = f"{row.profile.namespace} {row.profile.version}"
            raise Refusal("profile-mismatch", f"statement follows profile {named}, not this one")
        prop = self.profile.find_property(row.property)
        if prop is None:
            raise Refusal("unknown-property", f"property {row.property} is not in the profile")
        subject = self._object(row.subject, objects)
        if not any(self.profile.is_a(subject.type, name) for name in prop.subject_types):
            raise Refusal("subject-type", f"{prop.name} does not apply to a {subject.type}")
        self._check_value(row, prop, objects)
        self._check_qualifiers(row, prop)

    def _check_value(
        self, row: Statement, prop: PropertyType, objects: Mapping[str, ProducerObject]
    ) -> None:
        value = row.value
        if isinstance(prop.range, ObjectRange):
            if not isinstance(value, ObjectValue):
                raise Refusal("datatype", f"{prop.name} takes an object, not a literal")
            found = self._object(value.object_id, objects)
            if not any(self.profile.is_a(found.type, name) for name in prop.range.types):
                raise Refusal("object-type", f"{prop.name} cannot point to a {found.type}")
            return
        if not isinstance(value, LiteralValue):
            raise Refusal("datatype", f"{prop.name} takes a {prop.range.datatype} literal")
        try:
            check_literal(value, prop.range)
        except ValueProblem as problem:
            raise Refusal(_code(problem.code), problem.detail) from problem

    def _check_qualifiers(self, row: Statement, prop: PropertyType) -> None:
        for qualifier in row.qualifiers:
            declared = self.profile.find_qualifier(qualifier.name)
            if declared is None or qualifier.name not in prop.qualifiers:
                detail = f"{prop.name} does not declare qualifier {qualifier.name}"
                raise Refusal("undeclared-qualifier", detail)
            if declared.allowed and qualifier.value not in declared.allowed:
                detail = f"{qualifier.value!r} is not an allowed {qualifier.name}"
                raise Refusal("qualifier-value", detail)
        missing = sorted(set(prop.required_qualifiers) - {row.name for row in row.qualifiers})
        if missing:
            raise Refusal("missing-qualifier", f"{prop.name} requires {', '.join(missing)}")

    @staticmethod
    def _object(key: str, objects: Mapping[str, ProducerObject]) -> ProducerObject:
        found = objects.get(key)
        if found is None:
            raise Refusal("unknown-object", f"object {key} is not admitted")
        return found


def _admit[T](key: str, row: T, check: Check[T], result: Admitted[T]) -> None:
    try:
        check(row)
    except Refusal as refusal:
        result.diagnostics.append(profile_diagnostic(key, refusal.code, refusal.detail))
        return
    result.rows[key] = row


def _code(code: str) -> ProfileCode:
    codes: dict[str, ProfileCode] = {
        "datatype": "datatype",
        "unit": "unit",
        "value-not-allowed": "value-not-allowed",
    }
    return codes[code]


def _parse[M: BaseModel](model: type[M], payload: M | Mapping[str, object]) -> M:
    if isinstance(payload, model):
        return payload
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"]) or "record"
        raise Refusal("malformed", f"{where}: {first['msg']}") from exc


def payload_target(payload: object) -> str:
    """The diagnostic target of an input that is not a valid record: its content digest."""
    if isinstance(payload, BaseModel):
        payload = payload.model_dump(mode="json")
    if isinstance(payload, Mapping):
        return PAYLOAD_PREFIX + canonical_digest(dict(payload))
    return PAYLOAD_PREFIX + canonical_digest(repr(payload))


def _pinned_concepts(profile: DomainProfile, schemes: Sequence[Scheme]) -> dict[str, set[str]]:
    """Each pinned scheme's concept IDs; refuses a missing or differing scheme or concept."""
    loaded = {scheme.metadata.scheme_id: scheme for scheme in schemes}
    concepts: dict[str, set[str]] = {}
    for pinned in profile.schemes:
        scheme = loaded.get(pinned.scheme_id)
        if scheme is None or scheme.metadata != pinned:
            raise ValueError(f"supplied scheme does not match the pinned {pinned.scheme_id}")
        concepts[pinned.scheme_id] = set(scheme.concepts)
    for name, concept in profile.concepts():
        if concept.reference_id not in concepts[concept.scheme_id]:
            raise ValueError(f"profile {name} names an unknown concept")
    return concepts
