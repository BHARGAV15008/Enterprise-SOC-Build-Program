#!/usr/bin/env bash
# scripts/shell/ha-failover-test.sh
# Standalone HA failover test runner. Wraps the Ansible playbook of the same name
# and produces a JSON result file. Used in Week 1 day 5 acceptance test.
#
# Usage:  ./ha-failover-test.sh [--playbook ../ansible/playbooks/ha-failover-test.yaml]
set -euo pipefail

PLAYBOOK="${1:-../ansible/playbooks/ha-failover-test.yaml}"
INVENTORY="${2:-../ansible/inventory/hosts.ini}"
RESULT_FILE="${3:-../wazuh/cluster/ha-failover-test-result.json}"

echo "[$(date -Is)] HA failover test starting"
echo "  Playbook : $PLAYBOOK"
echo "  Inventory: $INVENTORY"

START=$(date +%s)
if ! ansible-playbook -i "$INVENTORY" "$PLAYBOOK"; then
  echo "[$(date -Is)] HA failover test FAILED (Ansible playbook exit non-zero)"
  exit 1
fi
END=$(date +%s)
DURATION=$((END - START))

if [[ ! -f "$RESULT_FILE" ]]; then
  echo "[$(date -Is)] Result file $RESULT_FILE was not produced"
  exit 1
fi

VERDICT=$(jq -r .verdict "$RESULT_FILE")
MTTR=$(jq -r .mttr_seconds "$RESULT_FILE")
PRE=$(jq -r .pre_failover_agents "$RESULT_FILE")
POST=$(jq -r .post_failover_agents "$RESULT_FILE")

echo "[$(date -Is)] HA failover test complete:"
echo "  Verdict            : $VERDICT"
echo "  MTTR (s)           : $MTTR"
echo "  Pre-failover agents: $PRE"
echo "  Post-failover agents: $POST"
echo "  Total test duration: ${DURATION}s"

if [[ "$VERDICT" != "PASS" ]]; then
  exit 1
fi
exit 0
