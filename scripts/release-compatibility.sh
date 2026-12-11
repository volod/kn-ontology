#!/usr/bin/env bash
# Run the release compatibility probe in clean environments that hold only runtime dependencies.
#
#   scripts/release-compatibility.sh capture REF    capture a released Git ref with the probe
#   scripts/release-compatibility.sh capture-wheel capture a wheel of the working tree
#   scripts/release-compatibility.sh check          check a wheel of the working tree
#
# Output goes to $DATA_DIR/compatibility/<run-id>/; RUN_ID overrides the run id.
set -euo pipefail

# shellcheck source=shared/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/shared/common.sh"
kno_load_env

# The probe folder loads as the top-level `compatibility` package beside any installed release;
# keep this launcher in step with LAUNCHER in probe.py.
DEVTOOLS="$PROJECT_ROOT/src/kn_ontology/devtools"
LAUNCHER='import sys; sys.path.insert(0, sys.argv[1]); from compatibility.probe import main; raise SystemExit(main(sys.argv[2:]))'
RUN_ID="${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}"
OUT="$DATA_DIR/compatibility/$RUN_ID"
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

# Build a wheel of the working tree and install it with runtime dependencies only.
WHEEL_ENV="$OUT/env-wheel-py$PYTHON_VERSION"
kno_wheel_env() {
  uv build --quiet --wheel --out-dir "$OUT/dist" "$PROJECT_ROOT"
  kno_clean_env "$WHEEL_ENV" "$OUT"/dist/*.whl
}

kno_capture_wheel() {
  kno_wheel_env
  (cd "$OUT" && "$WHEEL_ENV/bin/python" -I -c "$LAUNCHER" "$DEVTOOLS" \
    --out "$OUT/release-candidate-py$PYTHON_VERSION.json")
  echo "Captured the working tree in $OUT/release-candidate-py$PYTHON_VERSION.json"
}

kno_check_wheel() {
  kno_wheel_env
  (cd "$PROJECT_ROOT" && "$WHEEL_ENV/bin/python" -I -m kn_ontology.devtools.compatibility.check \
    --report "$OUT/wheel-py$PYTHON_VERSION")
}

mkdir -p "$OUT"
case "${1:-}" in
  capture) kno_capture_release "${2:?usage: $0 capture REF}" ;;
  capture-wheel) kno_capture_wheel ;;
  check) kno_check_wheel ;;
  *) echo "usage: $0 capture REF | capture-wheel | check" >&2; exit 2 ;;
esac
