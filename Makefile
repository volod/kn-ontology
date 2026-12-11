# kn-ontology developer entrypoints.
SHELL := /bin/bash
PROJECT_ROOT := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))
VENV := $(PROJECT_ROOT)/.venv
PY := $(VENV)/bin/python
PYTHON_VERSION ?= 3.12
DATA_DIR ?= .data
DATA_ROOT := $(if $(filter /%,$(DATA_DIR)),$(DATA_DIR),$(PROJECT_ROOT)/$(DATA_DIR))
RUN_ID ?= $(shell date -u +%Y%m%d-%H%M%S)
PYTEST_CACHE := -o cache_dir=$(DATA_ROOT)/cache/pytest

export RUFF_CACHE_DIR := $(DATA_ROOT)/cache/ruff
export MYPY_CACHE_DIR := $(DATA_ROOT)/cache/mypy

.DEFAULT_GOAL := help

.PHONY: help bootstrap venv lock run evaluate-linear-knowledge-ordering replay-source-snapshots \
	resolve-evidence-anchors validate-domain-profiles index-source-passages project-knowledge-maps \
	measure-graph-evidence-retrieval evaluate-coverage-profiles prototype-ramble-session-space pilot-nadra-books-and-texts \
	pilot-ss-video-observations pilot-fl-op-plan-revisions evaluate-arxiv-int-adapter doctor \
	format format-check lint typecheck test coverage \
	complexity-gate shell-lint-gate lint-md lint-doc-links lint-spec-plan plan-status generate-contracts check-contracts \
	check-compatibility check-compatibility-clean-env \
	ci-checks ci ci-github build quality code-quality quality-report

help: ## List available targets
	@awk 'BEGIN {FS = ":.*## "; print "Usage: make <target>\n"} /^[a-zA-Z0-9_.-]+:.*## / {printf "  %-20s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

bootstrap: ## Create/update .venv from uv.lock with development tools
	@command -v uv >/dev/null 2>&1 || { echo "ERROR: uv is required"; exit 1; }
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; \
		uv sync --locked --extra dev --python "$(PYTHON_VERSION)"

venv: bootstrap ## Alias for bootstrap

lock: ## Refresh uv.lock after dependency changes
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; uv lock

run: ## Build an ontology from the installed synthetic fixture
	@"$(PY)" -c 'from kn_ontology.testing import planted_source; from kn_ontology.ontology.assemble import assemble_ontology; source, claims = planted_source(); print(assemble_ontology(source, claims).concepts[0].label)'

evaluate-linear-knowledge-ordering: ## Compare reading orders on synthetic artifacts
	@"$(PY)" -m kn_ontology.devtools.linear_ordering.evaluation

replay-source-snapshots: ## Publish and replay planted snapshots under DATA_DIR/stage-2/RUN_ID
	@"$(PY)" -m kn_ontology.devtools.snapshot_replay --out "$(DATA_ROOT)/stage-2/$(RUN_ID)/snapshots"

resolve-evidence-anchors: ## Resolve planted evidence references under DATA_DIR/stage-2/RUN_ID
	@"$(PY)" -m kn_ontology.devtools.anchor_resolution --out "$(DATA_ROOT)/stage-2/$(RUN_ID)/anchors"

validate-domain-profiles: ## Validate and review planted profile statements under DATA_DIR/stage-2/RUN_ID
	@"$(PY)" -m kn_ontology.devtools.profile_statements --out "$(DATA_ROOT)/stage-2/$(RUN_ID)/profiles"

index-source-passages: ## Index and replay planted passages under DATA_DIR/stage-2/RUN_ID
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; \
		"$(PY)" -m kn_ontology.devtools.passage_index \
		--out "$(if $(filter file,$(origin DATA_DIR)),$$DATA_DIR,$(DATA_ROOT))/stage-2/$(RUN_ID)/passages"

project-knowledge-maps: ## Project and replay planted knowledge maps under DATA_DIR/stage-2/RUN_ID
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; \
		"$(PY)" -m kn_ontology.devtools.knowledge_maps \
		--out "$(if $(filter file,$(origin DATA_DIR)),$$DATA_DIR,$(DATA_ROOT))/stage-2/$(RUN_ID)/maps"

measure-graph-evidence-retrieval: ## Compare lexical and reviewed graph retrieval under DATA_DIR/stage-2/RUN_ID
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; \
		"$(PY)" -m kn_ontology.devtools.retrieval_eval.run \
		--out "$(if $(filter file,$(origin DATA_DIR)),$$DATA_DIR,$(DATA_ROOT))/stage-2/$(RUN_ID)/retrieval-eval"

evaluate-coverage-profiles: ## Evaluate scoped gaps and review history under DATA_DIR/stage-2/RUN_ID
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; \
		"$(PY)" -m kn_ontology.devtools.coverage_profiles \
		--out "$(if $(filter file,$(origin DATA_DIR)),$$DATA_DIR,$(DATA_ROOT))/stage-2/$(RUN_ID)/coverage"

prototype-ramble-session-space: ## Publish synthetic Ramble views under DATA_DIR/stage-2/RUN_ID
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; \
		"$(PY)" -m kn_ontology.devtools.ramble_session \
		--out "$(if $(filter file,$(origin DATA_DIR)),$$DATA_DIR,$(DATA_ROOT))/stage-2/$(RUN_ID)/ramble"

pilot-nadra-books-and-texts: ## Replay the Nadra books and texts pilot under DATA_DIR/stage-2/RUN_ID
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; \
		"$(PY)" -m kn_ontology.devtools.nadra.run \
		--out "$(if $(filter file,$(origin DATA_DIR)),$$DATA_DIR,$(DATA_ROOT))/stage-2/$(RUN_ID)/nadra"

pilot-ss-video-observations: ## Replay a verified ss-video fixture under DATA_DIR/stage-2/RUN_ID
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; \
		"$(PY)" -m kn_ontology.devtools.ss_video.run \
		--fixture "$(PROJECT_ROOT)/tests/fixtures/ss-video" \
		--out "$(if $(filter file,$(origin DATA_DIR)),$$DATA_DIR,$(DATA_ROOT))/stage-2/$(RUN_ID)/ss-video"

pilot-fl-op-plan-revisions: ## Replay the fl-op planning fixture under DATA_DIR/stage-2/RUN_ID
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; \
		"$(PY)" -m kn_ontology.devtools.fl_op.run \
		--archive "$(PROJECT_ROOT)/tests/fixtures/fl-op" \
		--out "$(if $(filter file,$(origin DATA_DIR)),$$DATA_DIR,$(DATA_ROOT))/stage-2/$(RUN_ID)/fl-op"

evaluate-arxiv-int-adapter: ## Run the arxiv-int interchange trial under DATA_DIR/stage-2/RUN_ID
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; \
		"$(PY)" -m kn_ontology.devtools.arxiv_int.run \
		--archive "$(PROJECT_ROOT)/tests/fixtures/arxiv-int" \
		--out "$(if $(filter file,$(origin DATA_DIR)),$$DATA_DIR,$(DATA_ROOT))/stage-2/$(RUN_ID)/arxiv-int"

doctor: ## Verify required tools, files, and the installed package
	@command -v git >/dev/null
	@command -v uv >/dev/null
	@command -v make >/dev/null
	@test -f pyproject.toml -a -f uv.lock -a -f AGENTS.md
	@test -x "$(PY)" || { echo "ERROR: run 'make bootstrap' first"; exit 1; }
	@"$(PY)" -c 'import kn_ontology; print(kn_ontology.project_info().distribution)'

format: ## Format production code and tests with Ruff
	@"$(VENV)/bin/ruff" format src tests
	@"$(VENV)/bin/ruff" check --fix src tests

format-check: ## Check Python formatting without changing files
	@"$(VENV)/bin/ruff" format --check src tests

lint: ## Run Ruff lint checks
	@"$(VENV)/bin/ruff" check src tests

typecheck: ## Run mypy over production code
	@"$(VENV)/bin/mypy" --python-version "$(PYTHON_VERSION)"

test: ## Run deterministic unit tests
	@"$(PY)" -m pytest $(PYTEST_CACHE)

coverage: ## Run tests and enforce the coverage floor
	@"$(PY)" -m pytest $(PYTEST_CACHE) --cov=kn_ontology --cov-report=term-missing

complexity-gate: ## Fail on Radon D-or-worse or cognitive complexity above 15
	@output="$$($(VENV)/bin/radon cc src tests -s -n D)"; \
		if [ -n "$$output" ]; then printf '%s\n' "$$output"; exit 1; fi
	@mkdir -p "$(DATA_ROOT)/cache/complexipy"
	@cd "$(DATA_ROOT)/cache/complexipy"; \
		output="$$($(VENV)/bin/complexipy "$(PROJECT_ROOT)/src" "$(PROJECT_ROOT)/tests" \
		--max-complexity-allowed 15 --failed --ignore-complexity --color no --plain --sort desc)"; \
		if [ -n "$$output" ]; then printf '%s\n' "$$output"; exit 1; fi

shell-lint-gate: ## Check every tracked shell script with bash and ShellCheck
	@find scripts -type f -name '*.sh' -print0 | xargs -0 -r -n1 bash -n
	@find scripts -type f -name '*.sh' -print0 | \
		xargs -0 -r "$(VENV)/bin/shellcheck" -x -P SCRIPTDIR -S warning

lint-md: ## Lint repository Markdown and then validate relative links
	@"$(PY)" -m pymarkdown scan -r README.md AGENTS.md CLAUDE.md GEMINI.md docs
	@$(MAKE) --no-print-directory lint-doc-links

lint-doc-links: ## Check that relative Markdown links and anchors resolve
	@"$(PY)" -m kn_ontology.devtools.doc_links --root "$(PROJECT_ROOT)"

lint-spec-plan: ## Check capability registry, plan tasks, and the closed-research register
	@"$(PY)" -m kn_ontology.devtools.plan_integrity --root "$(PROJECT_ROOT)"
	@"$(PY)" -m kn_ontology.devtools.research_register --root "$(PROJECT_ROOT)"

plan-status: ## Count tasks by lane/status and show declared priority
	@"$(PY)" -m kn_ontology.devtools.plan_summary --root "$(PROJECT_ROOT)"

generate-contracts: ## Generate the released and extension JSON Schema exports
	@"$(PY)" -m kn_ontology.devtools.contracts generate

check-contracts: ## Check that the committed schemas match the catalog
	@"$(PY)" -m kn_ontology.devtools.contracts check

check-compatibility: ## Compare the library and committed schemas to the release baseline
	@"$(PY)" -m kn_ontology.devtools.compatibility.check

check-compatibility-clean-env: ## Check a built wheel against the release baseline in a clean env
	@PYTHON_VERSION="$(PYTHON_VERSION)" "$(PROJECT_ROOT)/scripts/release-compatibility.sh" check

ci-checks: format-check lint typecheck complexity-gate shell-lint-gate lint-doc-links lint-spec-plan \
	check-contracts check-compatibility

ci: ci-checks test ## Run the required local and GitHub CI gate

ci-github: ci ## Explicit GitHub Actions entrypoint

build: ## Build source and wheel distributions
	@source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env; uv build

quality: ci-checks coverage lint-md build ## Run the full local quality suite

code-quality: quality ## Alias for the full local quality suite

quality-report: ## Report Python/shell files over the 250-line soft limit
	@find src tests scripts -type f \( -name '*.py' -o -name '*.sh' \) -print0 | \
		xargs -0 -r wc -l | awk '$$2 != "total" && $$1 > 250 {print}' | sort -nr
