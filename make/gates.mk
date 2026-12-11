# The required CI gate and the full release gate.
##@ Gates

.PHONY: ci-checks ci ci-github quality code-quality

CI_CHECKS := format-check lint typecheck complexity-gate shell-lint-gate lint-doc-links \
	lint-spec-plan check-contracts check-compatibility

ci-checks: $(CI_CHECKS) ## Run every static check of the CI gate

ci: ci-checks test ## Run the required local and GitHub CI gate

ci-github: ci ## Explicit GitHub Actions entrypoint

quality: ci-checks coverage lint-md build ## Run the full local quality suite before a release

code-quality: quality ## Alias for the full local quality suite
