# kn-ontology developer entrypoints. Targets live in make/*.mk, grouped by their `##@` sections.
SHELL := /bin/bash
PROJECT_ROOT := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))

.DEFAULT_GOAL := help

include $(PROJECT_ROOT)/make/config.mk
include $(PROJECT_ROOT)/make/gates.mk
include $(PROJECT_ROOT)/make/env.mk
include $(PROJECT_ROOT)/make/checks.mk
include $(PROJECT_ROOT)/make/docs.mk
include $(PROJECT_ROOT)/make/release.mk
include $(PROJECT_ROOT)/make/runs.mk
include $(PROJECT_ROOT)/make/pilots.mk

##@ General
.PHONY: help
help: ## List available targets
	@awk -f "$(PROJECT_ROOT)/make/help.awk" $(MAKEFILE_LIST)
