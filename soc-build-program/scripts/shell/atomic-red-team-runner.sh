#!/usr/bin/env bash
# scripts/shell/atomic-red-team-runner.sh
# Executes the Week 3 Atomic Red Team emulation plan against the quarantined lab
# VLAN and captures detection latency for each test. Produces a JSON report that
# feeds the MITRE coverage calculator.
#
# Pre-flight: lab VLAN isolated; Atomic Red Team installed; the SOAR test
# incident target (TheHive + Shuffle) reachable from the lab.
#
# Usage: ./atomic-red-team-runner.sh [--plan ../emulation/atomic_red_team/atomic-tests-plan.yaml]
set -euo pipefail

PLAN="${1:-../emulation/atomic_red_team/atomic-tests-plan.yaml}"
GROUND_TRUTH_LOG="/var/log/HSb/emulation-ground-truth.jsonl"
RESULT_DIR="../emulation/results"
mkdir -p "$RESULT_DIR"

# Requires yq for YAML parsing
if ! command -v yq >/dev/null 2>&1; then
  echo "ERROR: yq required (pip install yq)"
  exit 1
fi
if ! command -v Invoke-AtomicRedTeam >/dev/null 2>&1; then
  echo "ERROR: Invoke-AtomicRedTeam PowerShell module required"
  exit 1
fi

echo "[$(date -Is)] Atomic Red Team runner starting — plan=$PLAN"

TEST_COUNT=$(yq '.tests | length' "$PLAN")
echo "  Tests in plan: $TEST_COUNT"

for i in $(seq 0 $((TEST_COUNT - 1))); do
  TEST_ID=$(yq ".tests[$i].id" "$PLAN")
  ATOMIC=$(yq ".tests[$i].atomic" "$PLAN")
  EXPECTED_RULE=$(yq ".tests[$i].expected_detection_rule" "$PLAN")
  EXPECTED_LATENCY=$(yq ".tests[$i].expected_max_latency_seconds" "$PLAN")
  CMD=$(yq ".tests[$i].command" "$PLAN")

  echo "[$(date -Is)] [$((i+1))/$TEST_COUNT] $TEST_ID — $ATOMIC"
  echo "  Expected rule  : $EXPECTED_RULE"
  echo "  Expected latency: ${EXPECTED_LATENCY}s"

  # Record ground-truth start
  START_TS=$(date -Is)
  echo "{\"test_id\":\"$TEST_ID\",\"atomic\":\"$ATOMIC\",\"start_ts\":\"$START_TS\"}" >> "$GROUND_TRUTH_LOG"

  # Execute the atomic test
  if eval "$CMD"; then
    echo "  Test execution  : OK"
  else
    echo "  Test execution  : FAILED"
    continue
  fi

  # Wait up to EXPECTED_LATENCY seconds for the detection to fire
  END_TS=$(date -Is)
  DETECTED_RULE=""
  for _ in $(seq 1 "$EXPECTED_LATENCY"); do
    DETECTED_RULE=$(curl -ksf -u "$WAZUH_API_USER:$WAZUH_API_PASSWORD" \
      "https://wazuh-vip.internal:55000/alerts?rule_ids=$EXPECTED_RULE&from=$(date -d "$START_TS" +%s)&limit=1" \
      | jq -r '.data.affected_items[0].rule.id // empty' 2>/dev/null) || true
    if [[ -n "$DETECTED_RULE" ]]; then
      break
    fi
    sleep 1
  done

  # Compute latency
  DETECT_TS=$(date -Is)
  LATENCY=$(($(date -d "$DETECT_TS" +%s) - $(date -d "$START_TS" +%s)))

  RESULT_FILE="$RESULT_DIR/$TEST_ID.json"
  cat > "$RESULT_FILE" <<EOF
{
  "test_id": "$TEST_ID",
  "atomic": "$ATOMIC",
  "expected_rule": "$EXPECTED_RULE",
  "detected_rule": "${DETECTED_RULE:-NONE}",
  "start_ts": "$START_TS",
  "detect_ts": "$DETECT_TS",
  "latency_seconds": $LATENCY,
  "expected_max_latency_seconds": $EXPECTED_LATENCY,
  "verdict": "$([[ -n "$DETECTED_RULE" && $LATENCY -le $EXPECTED_LATENCY ]] && echo "PASS" || echo "FAIL")"
}
EOF
  echo "  Latency        : ${LATENCY}s"
  echo "  Verdict        : $(jq -r .verdict "$RESULT_FILE")"
done

# Aggregate verdict
PASS_COUNT=$(find "$RESULT_DIR" -name "*.json" -exec jq -r 'select(.verdict=="PASS") .test_id' {} \; | wc -l)
FAIL_COUNT=$((TEST_COUNT - PASS_COUNT))
echo "[$(date -Is)] Atomic Red Team runner complete: $PASS_COUNT/$TEST_COUNT tests passed, $FAIL_COUNT failed"
exit $FAIL_COUNT
