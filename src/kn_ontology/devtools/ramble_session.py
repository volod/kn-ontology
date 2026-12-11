"""Publish the Ramble Session pilot and its topic, project, time, and status views."""

import argparse
import logging
from pathlib import Path

from kn_ontology.contracts.anchors import reference_id
from kn_ontology.contracts.catalog import json_bytes
from kn_ontology.devtools.ramble_checks import PilotChecks, Views, maps
from kn_ontology.maps.project import project_knowledge_maps
from kn_ontology.maps.render import map_json, map_markdown
from kn_ontology.passages.build import restrict_passage_catalog
from kn_ontology.profiles.build import StatementReport
from kn_ontology.profiles.validate import payload_target
from kn_ontology.testing.ramble_review import RambleReview, ramble_profile
from kn_ontology.testing.ramble_transcripts import FIRST_DAY, LATER_DAY, build_transcripts

LOGGER = logging.getLogger(__name__)


def _views(review: RambleReview, record: StatementReport, *, reverse: bool) -> Views:
    fixture = review.transcript
    early = restrict_passage_catalog(
        fixture.catalog,
        {
            reference_id(row.reference)
            for row in fixture.turns.values()
            if row.session.day <= FIRST_DAY and not row.turn.withheld
        },
    )
    alpha = {"qualifier:project": ["alpha"]}
    return {
        "topic": project_knowledge_maps(
            fixture.snapshot, fixture.catalog, review.profile, record.record
        ),
        "project-alpha": project_knowledge_maps(
            fixture.snapshot, fixture.catalog, review.profile, record.record, facets=alpha
        ),
        "project-beta": project_knowledge_maps(
            fixture.snapshot,
            fixture.catalog,
            review.profile,
            record.record,
            facets={"qualifier:project": ["beta"]},
        ),
        "time-first": project_knowledge_maps(
            fixture.snapshot,
            early,
            review.profile,
            review.build(FIRST_DAY, reverse=reverse).record,
            facets=alpha,
        ),
        "status-open": project_knowledge_maps(
            fixture.snapshot,
            fixture.catalog,
            review.profile,
            record.record,
            facets={**alpha, "property:status": ["open"]},
        ),
        "renamed": project_knowledge_maps(
            fixture.renamed_snapshot, fixture.renamed_catalog, review.profile, record.record
        ),
    }


def run(out: Path, *, reverse: bool = False) -> dict[str, object]:
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"Output folder is not empty: {out}")
    fixture = build_transcripts(out / "store", reverse=reverse)
    profile, scheme = ramble_profile(out / "scheme")
    review = RambleReview(profile, scheme, fixture)
    built = review.build(reverse=reverse)
    views = _views(review, built, reverse=reverse)
    pilot = PilotChecks(review, views)
    checks = {
        "change_in_direct_view": pilot.traces_change(views["topic"]),
        "change_in_project_view": pilot.traces_change(views["project-alpha"]),
        "every_citation_resolves": pilot.citations_resolve(),
        "uncertainty_in_direct_view": pilot.keeps_uncertainty(views["topic"]),
        "uncertainty_in_project_view": pilot.keeps_uncertainty(views["project-alpha"]),
        "time_project_and_status_boundaries": pilot.scoped_views(),
        "homonyms_stay_separate": pilot.keeps_homonyms(),
        "rename_preserves_identity": pilot.stable_after_rename(),
        "unsupported_or_withheld_material_absent": pilot.private_material_absent(),
        "unsupported_candidate_refused": {
            (row.code, row.target_id) for row in built.diagnostics if row.code != "shared-label"
        }
        == {("malformed", payload_target(review.uncited_candidate()))},
    }
    for name, projection in views.items():
        folder = out / name
        folder.mkdir()
        for view in maps(projection):
            (folder / f"{view.kind}.json").write_bytes(map_json(view))
            (folder / f"{view.kind}.md").write_bytes(map_markdown(view))
    (out / "answers.json").write_bytes(json_bytes(pilot.answers()))
    (out / "turns.json").write_bytes(json_bytes(pilot.turn_index()))
    (out / "profile.json").write_bytes(json_bytes(profile.model_dump(mode="json")))
    report = {
        "passed": all(checks.values()),
        "checks": checks,
        "admitted_turns": sum(len(part.passages) for part in fixture.catalog.partitions),
        "snapshot_id": fixture.snapshot.snapshot_id,
        "renamed_snapshot_id": fixture.renamed_snapshot.snapshot_id,
        "timeline": {FIRST_DAY: "time-first", LATER_DAY: "project-alpha"},
        "input_diagnostics": [row.code for row in built.diagnostics],
    }
    (out / "report.json").write_bytes(json_bytes(report))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new or empty output folder")
    parser.add_argument("--reverse", action="store_true", help="replay reversed producer inputs")
    args = parser.parse_args()
    try:
        report = run(args.out, reverse=args.reverse)
    except (OSError, ValueError) as error:
        LOGGER.error("%s", error)
        return 1
    LOGGER.info("Wrote %s", args.out / "report.json")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
