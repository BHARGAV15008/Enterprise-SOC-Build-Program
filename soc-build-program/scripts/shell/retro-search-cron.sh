#!/usr/bin/env bash
# scripts/shell/retro-search-cron.sh
# Wrapper that installs the nightly retro-search Python job into /etc/cron.d.
# Schedule: 0 2 * * *  (nightly at 02:00 customer-local time)
set -euo pipefail
CRON_FILE="/etc/cron.d/soc-retro-search"
SCRIPT="/opt/soc/threat_intel/retro_search/nightly-retro-search.py"
LOG_FILE="/var/log/soc/retro-search.log"

if [[ $EUID -ne 0 ]]; then
  echo "Must run as root (to install cron file)"
  exit 1
fi

mkdir -p /var/log/soc

cat > "$CRON_FILE" <<EOF
# HSb SOC — nightly retro-search job
# Pulls new IOCs from the last 24h and runs them against the last 90 days of Wazuh + Zeek telemetry
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
0 2 * * *  soc  /usr/bin/python3 $SCRIPT >> $LOG_FILE 2>&1
EOF

chmod 0644 "$CRON_FILE"

echo "Installed nightly retro-search cron: $CRON_FILE"
echo "  Script: $SCRIPT"
echo "  Log   : $LOG_FILE"
echo "Verify with:  systemctl status cron"
