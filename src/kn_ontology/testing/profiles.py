"""Two planted domain profiles that share one validator: session notes and field observations.

The **session-notes** profile types what a recorded discussion yields: people, components, ideas,
and decisions, with ``project`` and ``session`` scopes and a ``stance`` qualifier. Its component
type reuses the pinned synthetic SKOS ``sensor`` concept. The **field-ops** profile types planned
and observed task records: hours as a quantity in hours or minutes, assigned resources with a
narrower ``machine`` type, and ``scenario`` and ``status`` scopes.
"""

from pathlib import Path

from kn_ontology.contracts.profiles import (
    ConceptRef,
    DomainProfile,
    LiteralRange,
    ObjectRange,
    ObjectType,
    PropertyType,
    QualifierField,
    Unit,
)
from kn_ontology.contracts.taxonomy import ReferenceScheme
from kn_ontology.taxonomy.input import Scheme, load_scheme, read_scheme_input
from kn_ontology.testing.schemes import planted_reference_scheme

SCHEME_ID = "urn:kn-ontology:testing:scheme"
PROBE_CONCEPT = "urn:kn-ontology:testing:probe"
SENSOR_CONCEPT = "urn:kn-ontology:testing:sensor"
STATUS_VALUES = ["open", "adopted", "dropped"]
MINUTES = Unit(symbol="min", numerator=1, denominator=60)


def planted_scheme(folder: Path) -> Scheme:
    """Write and load the pinned synthetic SKOS scheme."""
    manifest = planted_reference_scheme(folder)
    return load_scheme(read_scheme_input(manifest), manifest.parent)


def transcript_profile(scheme: ReferenceScheme) -> DomainProfile:
    """The session-notes profile, pinning ``scheme`` for its component concept."""
    component = ConceptRef(scheme_id=scheme.scheme_id, reference_id=SENSOR_CONCEPT)
    return DomainProfile(
        namespace="session-notes",
        version="1.0.0",
        label="Session notes",
        schemes=[scheme],
        object_types=[
            ObjectType(name="person", label="Person"),
            ObjectType(name="component", label="Component", concept=component),
            ObjectType(name="idea", label="Idea"),
            ObjectType(name="decision", label="Decision"),
        ],
        properties=[
            _object("chooses", ["decision"], ["component"], ["project", "session"], ["project"]),
            _object(
                "proposes",
                ["person"],
                ["component", "idea"],
                ["session", "stance"],
                ["session"],
                exclusive=False,
            ),
            PropertyType(
                name="status",
                label="Status",
                subject_types=["idea"],
                range=LiteralRange(kind="literal", datatype="string", allowed=STATUS_VALUES),
                qualifiers=["project", "session"],
                required_qualifiers=["project"],
                exclusive=True,
            ),
            PropertyType(
                name="budget",
                label="Budget",
                subject_types=["decision"],
                range=LiteralRange(kind="literal", datatype="quantity", units=[Unit(symbol="EUR")]),
                qualifiers=["project"],
                exclusive=True,
            ),
        ],
        qualifiers=[
            QualifierField(name="project", label="Project", scope=True),
            QualifierField(name="session", label="Session", scope=True),
            QualifierField(name="stance", label="Stance", allowed=["support", "dissent"]),
        ],
        facets=["project", "session", "stance", "status"],
    )


def observation_profile() -> DomainProfile:
    """The field-ops profile for planned and observed task records."""
    scoped = ["scenario", "status"]
    return DomainProfile(
        namespace="field-ops",
        version="1.0.0",
        label="Field operations",
        object_types=[
            ObjectType(name="task", label="Task"),
            ObjectType(name="resource", label="Resource"),
            ObjectType(name="machine", label="Machine", broader=["resource"]),
        ],
        properties=[
            PropertyType(
                name="hours",
                label="Hours",
                subject_types=["task"],
                range=LiteralRange(
                    kind="literal", datatype="quantity", units=[Unit(symbol="h"), MINUTES]
                ),
                qualifiers=[*scoped, "revision"],
                required_qualifiers=scoped,
                exclusive=True,
            ),
            _object("assigned", ["task"], ["resource"], scoped, scoped),
            PropertyType(
                name="completed",
                label="Completed",
                subject_types=["task"],
                range=LiteralRange(kind="literal", datatype="boolean"),
                qualifiers=scoped,
                exclusive=True,
            ),
        ],
        qualifiers=[
            QualifierField(name="scenario", label="Scenario", scope=True),
            QualifierField(
                name="status", label="Status", scope=True, allowed=["planned", "observed"]
            ),
            QualifierField(name="revision", label="Plan revision"),
        ],
        facets=["scenario", "status"],
    )


def _object(
    name: str,
    subjects: list[str],
    objects: list[str],
    qualifiers: list[str],
    required: list[str],
    *,
    exclusive: bool = True,
) -> PropertyType:
    return PropertyType(
        name=name,
        label=name.capitalize(),
        subject_types=subjects,
        range=ObjectRange(kind="object", types=objects),
        qualifiers=qualifiers,
        required_qualifiers=required,
        exclusive=exclusive,
    )
