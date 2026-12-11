from pathlib import Path

import pytest

from kn_ontology.maps.project import MapProjection, project_knowledge_maps
from kn_ontology.testing.knowledge_maps import MapFixture, planted_maps


@pytest.fixture
def planted(tmp_path: Path) -> MapFixture:
    return planted_maps(tmp_path / "store")


@pytest.fixture
def projection(planted: MapFixture) -> MapProjection:
    return project_knowledge_maps(
        planted.snapshot, planted.catalog, planted.profile, planted.record()
    )
