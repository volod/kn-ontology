# Markdown, links, and specification and plan integrity.
##@ Documentation and Planning

.PHONY: lint-md lint-doc-links lint-spec-plan plan-status

lint-md: ## Lint repository Markdown and then validate relative links
	@"$(PY)" -m pymarkdown scan -r README.md AGENTS.md CLAUDE.md GEMINI.md docs
	@$(MAKE) --no-print-directory lint-doc-links

lint-doc-links: ## Check that relative Markdown links and anchors resolve
	@"$(PY)" -m kn_ontology.devtools.doc_links --root "$(PROJECT_ROOT)"

lint-spec-plan: ## Check capability registry, plan tasks, and the closed-research register
	@"$(PY)" -m kn_ontology.devtools.plan_integrity --root "$(PROJECT_ROOT)"
	@"$(PY)" -m kn_ontology.devtools.research_register --root "$(PROJECT_ROOT)"

plan-status: ## Count tasks by lane and status and show declared priority
	@"$(PY)" -m kn_ontology.devtools.plan_summary --root "$(PROJECT_ROOT)"
