#!/usr/bin/env bash
# scripts/shell/sigma-validate.sh
# CI gate: validates every Sigma YAML in sigma/rules/ and converts to Wazuh XML
# at wazuh/rules/generated_rules.xml. The diff between generated_rules.xml and
# local_rules.xml is the tuning signal for the detection engineer.
set -euo pipefail

SIGMA_DIR="${1:-../sigma/rules}"
PIPELINE="${2:-../sigma/pipelines/wazuh-backend.yml}"
OUTPUT="${3:-../wazuh/rules/generated_rules.xml}"
LOCAL_RULES="${4:-../wazuh/rules/local_rules.xml}"

if ! command -v sigma >/dev/null 2>&1; then
  echo "ERROR: sigma-cli not installed"
  exit 2
fi

echo "[$(date -Is)] Sigma validate+convert CI gate starting"
echo "  Sigma dir : $SIGMA_DIR"
echo "  Pipeline  : $PIPELINE"
echo "  Output XML: $OUTPUT"

# Validate each Sigma file
ERRORS=0
for f in $(find "$SIGMA_DIR" -name "*.yml" -type f | sort); do
  if ! sigma check "$f" >/dev/null 2>&1; then
    echo "  INVALID: $f"
    sigma check "$f"
    ERRORS=$((ERRORS+1))
  fi
done

if [[ $ERRORS -gt 0 ]]; then
  echo "[$(date -Is)] $ERRORS Sigma files failed validation"
  exit 1
fi

echo "[$(date -Is)] All Sigma files valid. Converting to Wazuh XML..."

# Convert all Sigma files into a single Wazuh XML output
sigma convert \
  --target wazuh \
  --config "$PIPELINE" \
  --output "$OUTPUT" \
  $(find "$SIGMA_DIR" -name "*.yml" -type f | sort)

echo "[$(date -Is)] Wazuh XML written: $OUTPUT ($(wc -l <"$OUTPUT") lines)"

# Diff against the manually tuned local_rules.xml
if [[ -f "$LOCAL_RULES" ]]; then
  if diff -q "$OUTPUT" "$LOCAL_RULES" >/dev/null; then
    echo "[$(date -Is)] Generated XML matches local_rules.xml — no tuning delta"
  else
    echo "[$(date -Is)] Tuning delta between generated_rules.xml and local_rules.xml:"
    diff "$OUTPUT" "$LOCAL_RULES" | head -40
    echo "[$(date -Is)] (manual tuning applied — review and reconcile)"
  fi
fi

echo "[$(date -Is)] Sigma validate+convert CI gate complete"
exit 0
