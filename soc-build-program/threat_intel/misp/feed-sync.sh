#!/usr/bin/env bash
# threat_intel/misp/feed-sync.sh
# Pulls IOCs from MISP, OTX, and CISA STIX/TAXII feeds into the local scoring cache.
# Runs every 15 minutes via cron.
# Usage:  ./feed-sync.sh  (called from cron:  */15 * * * * /opt/soc/threat_intel/misp/feed-sync.sh)

set -euo pipefail
MISP_URL="https://misp.internal"
MISP_API_KEY="${MISP_API_KEY:?MISP_API_KEY env var required}"
OTX_API_KEY="${OTX_API_KEY:?OTX_API_KEY env var required}"
CACHE_DIR="/var/cache/soc/intel"
LOG_FILE="/var/log/soc/intel-sync.log"

mkdir -p "$CACHE_DIR"
exec >>"$LOG_FILE" 2>&1
echo "[$(date -Is)] intel-sync start"

# --- MISP pull (last 24h, TLP AMBER or below) ---
curl -sS -k \
  -H "Authorization: $MISP_API_KEY" \
  -H "Accept: application/json" \
  -H "Content-Type: application/json" \
  -d '{"returnFormat":"json","last":"24h","to_ids":true,"enforceWarninglist":true,"tags":["tlp:amber","tlp:green"]}' \
  "$MISP_URL/events/index" \
  | jq -c '.response[] | {uuid, info, threat_level_id, attribution, tags: [.Tag[].name]}' \
  > "$CACHE_DIR/misp-events.jsonl"

# Extract IOCs from attributes
curl -sS -k \
  -H "Authorization: $MISP_API_KEY" \
  -H "Accept: application/json" \
  "$MISP_URL/attributes/restSearch/json?last=24h&type[]=ip-src&type[]=domain&type[]=hostname&type[]=md5&type[]=sha256&type[]=url&to_ids=1" \
  | jq -c '.response.Attribute[] | {type,value,event_id,comment,tags: [.Tag[].name]}' \
  > "$CACHE_DIR/misp-iocs.jsonl"

# --- AlienVault OTX pull (subscribed pulses, last 24h, modified) ---
curl -sS -k \
  -H "X-OTX-API-KEY: $OTX_API_KEY" \
  "https://otx.alienvault.com/api/v1/pulses/subscribed?modified_since=$(date -d '24 hours ago' -Is)&limit=100" \
  | jq -c '.results[] | {id, name, adversary, created, indicators_count, references}' \
  > "$CACHE_DIR/otx-pulses.jsonl"

curl -sS -k \
  -H "X-OTX-API-KEY: $OTX_API_KEY" \
  "https://otx.alienvault.com/api/v1/indicators/export?modified_since=$(date -d '24 hours ago' -Is)&types=domain,IPv4,FileHash-SHA256,URL" \
  > "$CACHE_DIR/otx-iocs.csv"

# --- CISA STIX/TAXII pull (known exploited vulnerabilities + IOCs) ---
python3 /opt/soc/threat_intel/taxii/fetch-cisa-taxii.py \
  --collection "CISA Known Exploited Vulnerabilities" \
  --since "24h" \
  --output "$CACHE_DIR/cisa-kev.json"

echo "[$(date -Is)] intel-sync done: misp=$(wc -l <"$CACHE_DIR/misp-iocs.jsonl") otx=$(wc -l <"$CACHE_DIR/otx-iocs.csv") cisa=$(jq '.total | length' "$CACHE_DIR/cisa-kev.json" 2>/dev/null || echo 0)"
