# Locked environment, installed package identity, and distributions.
##@ Environment

.PHONY: bootstrap venv lock doctor build

bootstrap: ## Create/update .venv from uv.lock with development tools
	@command -v uv >/dev/null 2>&1 || { echo "ERROR: uv is required"; exit 1; }
	@$(WITH_ENV) uv sync --locked --extra dev --python "$(PYTHON_VERSION)"

venv: bootstrap ## Alias for bootstrap

lock: ## Refresh uv.lock after dependency changes
	@$(WITH_ENV) uv lock

doctor: ## Verify required tools, files, and the installed package
	@command -v git >/dev/null
	@command -v uv >/dev/null
	@command -v make >/dev/null
	@test -f pyproject.toml -a -f uv.lock -a -f AGENTS.md
	@test -x "$(PY)" || { echo "ERROR: run 'make bootstrap' first"; exit 1; }
	@"$(PY)" -c 'import kn_ontology; print(kn_ontology.project_info())'

build: ## Build source and wheel distributions
	@$(WITH_ENV) uv build
