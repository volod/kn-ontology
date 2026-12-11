# Shared variables and exported environment for kn-ontology make targets.
VENV := $(PROJECT_ROOT)/.venv
PY := $(VENV)/bin/python
PYTHON_VERSION ?= 3.12
DATA_DIR ?= .data
DATA_ROOT := $(if $(filter /%,$(DATA_DIR)),$(DATA_DIR),$(PROJECT_ROOT)/$(DATA_DIR))
RUN_ID ?= $(shell date -u +%Y%m%d-%H%M%S)

# Tool caches live under DATA_DIR so the project root stays clean.
export RUFF_CACHE_DIR := $(DATA_ROOT)/cache/ruff
export MYPY_CACHE_DIR := $(DATA_ROOT)/cache/mypy
PYTEST_CACHE := -o cache_dir=$(DATA_ROOT)/cache/pytest

# Prefix for a recipe line that needs .env, DATA_DIR, and the uv link mode resolved.
WITH_ENV := source "$(PROJECT_ROOT)/scripts/shared/common.sh"; kno_load_env;

# A replayable run writes to DATA_DIR/<method>/RUN_ID. DATA_DIR from .env applies unless make
# was given one. Usage: $(call devtools_run,<devtools module>,<method>[,<extra arguments>])
RUN_DATA = $(if $(filter file,$(origin DATA_DIR)),$$DATA_DIR,$(DATA_ROOT))
devtools_run = @$(WITH_ENV) \
	"$(PY)" -m kn_ontology.devtools.$(1) --out "$(RUN_DATA)/$(2)/$(RUN_ID)" $(3)
