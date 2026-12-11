#!/usr/bin/env bash
# Run the release compatibility probe in clean environments that hold only runtime dependencies.
#
#   scripts/release-compatibility.sh capture REF   capture a released Git ref with the probe
#   scripts/release-compatibility.sh check         check a wheel of the working tree
#
# Output goes to $DATA_DIR/stage-2/<run-id>/compatibility/; RUN_ID overrides the run id.
set -euo pipefail

# shellcheck source=shared/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/shared/common.sh"
kno_load_env

# The probe folder loads as the top-level `compatibility` package beside any installed release;
# keep this launcher in step with LAUNCHER in probe.py.
DEVTOOLS="$PROJECT_ROOT/src/kn_ontology/devtools"
LAUNCHER='import sys; sys.path.insert(0, sys.argv[1]); from compatibility.probe import main; raise SystemExit(main(sys.argv[2:]))'
RUN_ID="${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}"
OUT="$DATA_DIR/stage-2/$RUN_ID/compatibility"
PYTHON_VERSION="${PYTHON_VERSION:-3.12}"

kno_clean_env() {
  local env="$1"
  shift
  uv venv --quiet --python "$PYTHON_VERSION" "$env"
  uv pip install --quiet --python "$env/bin/python" "$@"
  uv pip freeze --python "$env/bin/python" >"$env.freeze.txt"
}

kno_capture_release() {
  local ref="$1"
  local env="$OUT/env-$ref-py$PYTHON_VERSION"
  kno_clean_env "$env" "kn-ontology @ git+file://$PROJECT_ROOT@$ref"
  (cd "$OUT" && "$env/bin/python" -I -c "$LAUNCHER" "$DEVTOOLS" \
    --out "$OUT/release-$ref-py$PYTHON_VERSION.json")
  echo "Captured $ref in $OUT/release-$ref-py$PYTHON_VERSION.json"
}

kno_check_wheel() {
  local env="$OUT/env-wheel-py$PYTHON_VERSION"
  uv build --quiet --wheel --out-dir "$OUT/dist" "$PROJECT_ROOT"
  kno_clean_env "$env" "$OUT"/dist/*.whl
  (cd "$PROJECT_ROOT" && "$env/bin/python" -I -m kn_ontology.devtools.compatibility.check \
    --report "$OUT/wheel-py$PYTHON_VERSION")
}

mkdir -p "$OUT"
case "${1:-}" in
  capture) kno_capture_release "${2:?usage: $0 capture REF}" ;;
  check) kno_check_wheel ;;
  *) echo "usage: $0 capture REF | check" >&2; exit 2 ;;
esac
