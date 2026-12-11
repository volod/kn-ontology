"""The planted session-notes and field-ops inputs over a published store, shared per module."""

from pathlib import Path

import pytest

from kn_ontology.devtools.profile_statements import planted_inputs
from kn_ontology.taxonomy.input import Scheme
from kn_ontology.testing.statements import PlantedInputs


@pytest.fixture(scope="module")
def planted(tmp_path_factory: pytest.TempPathFactory) -> tuple[list[PlantedInputs], list[Scheme]]:
    out: Path = tmp_path_factory.mktemp("profiles")
    inputs, schemes, _ = planted_inputs(out)
    return inputs, schemes


@pytest.fixture(scope="module")
def session(planted: tuple[list[PlantedInputs], list[Scheme]]) -> PlantedInputs:
    return planted[0][0]


@pytest.fixture(scope="module")
def observations(planted: tuple[list[PlantedInputs], list[Scheme]]) -> PlantedInputs:
    return planted[0][1]


@pytest.fixture(scope="module")
def schemes(planted: tuple[list[PlantedInputs], list[Scheme]]) -> list[Scheme]:
    return planted[1]
