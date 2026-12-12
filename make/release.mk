# Schema exports and the release compatibility baseline.
##@ Contracts and Release

.PHONY: generate-contracts check-contracts check-compatibility check-compatibility-clean-env \
	capture-release capture-release-candidate

RELEASE_COMPATIBILITY := PYTHON_VERSION="$(PYTHON_VERSION)" RUN_ID="$(RUN_ID)" \
	"$(PROJECT_ROOT)/scripts/release-compatibility.sh"

generate-contracts: ## Generate the default and extension JSON Schema exports
	@"$(PY)" -m kn_ontology.devtools.contracts generate

check-contracts: ## Check that the committed schemas match the catalog
	@"$(PY)" -m kn_ontology.devtools.contracts check

check-compatibility: ## Compare the library and committed schemas to the release baseline
	@"$(PY)" -m kn_ontology.devtools.compatibility.check

check-compatibility-clean-env: ## Check a built wheel against the release baseline in a clean env
	@$(RELEASE_COMPATIBILITY) check

capture-release: ## Capture a released Git ref in a clean env (REF=<tag>)
	@test -n "$(REF)" || { echo "ERROR: set REF to a released Git tag"; exit 1; }
	@$(RELEASE_COMPATIBILITY) capture "$(REF)"

capture-release-candidate: ## Capture a wheel of the working tree in a clean env
	@$(RELEASE_COMPATIBILITY) capture-wheel
