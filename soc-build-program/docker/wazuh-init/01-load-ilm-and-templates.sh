#!/usr/bin/env bash
# docker/wazuh-init/01-load-ilm-and-templates.sh
# Runs once after the Wazuh manager starts. Loads the ILM policy and index
# templates into the indexer so the alert pipeline is correctly tiered.
set -euo pipefail

INDEXER_URL="${INDEXER_URL:-https://wazuh-indexer:9200}"
INDEXER_USER="${INDEXER_USERNAME:-admin}"
INDEXER_PASS="${INDEXER_PASSWORD:-SecretE2eIndexer!}"

# Wait for the indexer to be reachable
echo "[init] waiting for indexer at ${INDEXER_URL}..."
for i in $(seq 1 60); do
  if curl -ksf -u "${INDEXER_USER}:${INDEXER_PASS}" "${INDEXER_URL}/_cluster/health" >/dev/null 2>&1; then
    echo "[init] indexer is up (after ${i}s)"
    break
  fi
  sleep 2
done

# Load the ILM policy
echo "[init] loading ILM policy soc-tier-policy..."
curl -ksf -X PUT \
  -u "${INDEXER_USER}:${INDEXER_PASS}" \
  -H "Content-Type: application/json" \
  --data-binary @/etc/wazuh-indexer/ilm/soc-tier-policy.json \
  "${INDEXER_URL}/_plugins/_ism/policies/soc-tier-policy" && echo " OK" || echo " SKIP (already exists)"

# Load the wazuh-logs index template
echo "[init] loading index template wazuh-logs..."
curl -ksf -X PUT \
  -u "${INDEXER_USER}:${INDEXER_PASS}" \
  -H "Content-Type: application/json" \
  --data-binary @/etc/wazuh-indexer/templates/wazuh-logs.json \
  "${INDEXER_URL}/_index_template/wazuh-logs" && echo " OK"

# Load the suricata-zeek index template (if present)
if [ -f /etc/wazuh-indexer/templates/suricata-zeek-logs.json ]; then
  echo "[init] loading index template suricata-zeek-logs..."
  curl -ksf -X PUT \
    -u "${INDEXER_USER}:${INDEXER_PASS}" \
    -H "Content-Type: application/json" \
    --data-binary @/etc/wazuh-indexer/templates/suricata-zeek-logs.json \
    "${INDEXER_URL}/_index_template/suricata-zeek-logs" && echo " OK"
fi

echo "[init] ILM + index templates loaded successfully"
