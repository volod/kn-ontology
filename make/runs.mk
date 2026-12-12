# Library smoke run and replayable runs of the library interfaces on planted fixtures.
##@ Library Runs

.PHONY: run evaluate-linear-knowledge-ordering replay-source-snapshots resolve-evidence-anchors \
	validate-domain-profiles index-source-passages project-knowledge-maps \
	measure-graph-evidence-retrieval evaluate-coverage-profiles

run: ## Build an ontology from the installed synthetic fixture
	@"$(PY)" -c 'from kn_ontology.testing import planted_source; from kn_ontology.ontology.assemble import assemble_ontology; source, claims = planted_source(); print(assemble_ontology(source, claims).concepts[0].label)'

evaluate-linear-knowledge-ordering: ## Compare reading orders on synthetic artifacts
	@"$(PY)" -m kn_ontology.devtools.linear_ordering.evaluation

replay-source-snapshots: ## Publish and replay planted snapshots under DATA_DIR/snapshots/RUN_ID
	$(call devtools_run,snapshot_replay,snapshots)

resolve-evidence-anchors: ## Resolve planted evidence references under DATA_DIR/anchors/RUN_ID
	$(call devtools_run,anchor_resolution,anchors)

validate-domain-profiles: ## Validate and review planted statements under DATA_DIR/profiles/RUN_ID
	$(call devtools_run,profile_statements,profiles)

index-source-passages: ## Index and replay planted passages under DATA_DIR/passages/RUN_ID
	$(call devtools_run,passage_index,passages)

project-knowledge-maps: ## Project and replay planted knowledge maps under DATA_DIR/maps/RUN_ID
	$(call devtools_run,knowledge_maps,maps)

measure-graph-evidence-retrieval: ## Compare lexical and graph retrieval under DATA_DIR/retrieval-eval/RUN_ID
	$(call devtools_run,retrieval_eval.run,retrieval-eval)

evaluate-coverage-profiles: ## Evaluate scoped gaps and review history under DATA_DIR/coverage/RUN_ID
	$(call devtools_run,coverage_profiles,coverage)
