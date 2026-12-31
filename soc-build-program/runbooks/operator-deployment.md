# Operator Deployment Runbook — End-to-End Bring-Up

> Audience: IT Infrastructure Lead, Cloud Platform Lead, SOC Manager
> Purpose: Step-by-step procedure to deploy the SOC stack from this repository into the customer environment.

## Pre-flight checklist (before engagement day 1)

- [ ] Customer SOC VLAN provisioned (10.10.20.0/24)
- [ ] Firewall rules approved: agent TCP 1514/1515/1516, analyst TCP 5601/55000/9000/3001
- [ ] DNS entries registered: `wazuh-vip.internal`, `wazuh-master-01.internal`, `wazuh-standby-01.internal`, `wazuh-worker-{01..04}.internal`, `es-node-{01..03}.internal`, `kibana-{01..02}.internal`, `lb-{01..02}.internal`, `misp.internal`, `thehive.internal`, `shuffle.internal`
- [ ] Internal CA reachable for issuing mTLS certificates
- [ ] Customer IT team has admin access to a representative sample of 50 endpoints
- [ ] Customer cloud team has read-only IAM roles ready for CloudTrail + Azure AD
- [ ] CMDB export available (CSV or ServiceNow API access)
- [ ] Ansible control node provisioned: Python 3.12 + Ansible 2.16+ + `pip install pyyaml requests elasticsearch openpyxl sigma-cli==3.1.0`

## Phase 1 — Local smoke test (1 hour)

Before touching customer infrastructure, validate the repo works locally:

```bash
cd /home/z/my-project/download/soc-build-program

# 1. Validate all source artifacts
make validate

# 2. Run the unit tests
make unit-tests

# 3. Bring up the Docker Compose stack locally
make up

# 4. Wait 60s for stack to be healthy, then check
make ps

# 5. Fire 20 synthetic alerts (one per Sigma rule) into the local indexer
docker compose -f docker/docker-compose.yml exec mock-shipper \
  python3 /app/mock-alert-generator.py --interval 0 --count 20

# 6. Run the end-to-end integration test
make e2e

# 7. Stop the local stack
make down
```

If all of the above pass, the repo is sound and ready for customer deployment.

## Phase 2 — Production cluster deployment (Week 1 day 1-2)

### 2.1 Inventory the production targets

Edit `ansible/inventory/hosts.ini` with the real customer hostnames:

```ini
[wazuh_master]
wazuh-master-01.internal  ansible_host=10.10.20.11

[wazuh_standby]
wazuh-standby-01.internal  ansible_host=10.10.20.12

[wazuh_workers]
wazuh-worker-01.internal  ansible_host=10.10.20.21
# ... add 3 more

[elasticsearch_nodes]
es-node-01.internal  ansible_host=10.10.20.31  node_type=master
# ... add 2 more
```

### 2.2 Issue mTLS certificates from the internal CA

The customer's internal CA must issue:

| Cert | Subject | SAN |
|---|---|---|
| `wazuh-master.crt` | CN=wazuh-master-01.internal | DNS:wazuh-master-01.internal, DNS:wazuh-vip.internal |
| `wazuh-standby.crt` | CN=wazuh-standby-01.internal | DNS:wazuh-standby-01.internal, DNS:wazuh-vip.internal |
| `root-ca.crt` | CN=Customer Internal Root CA | (self-signed root) |

Place these in `ansible/certs/`. The Ansible playbook reads them at deploy time.

### 2.3 Set up Ansible Vault secrets

```bash
# Create the vault password file (store in password manager, not in git)
echo 'my-vault-password' > ~/.ansible-vault-pass
chmod 600 ~/.ansible-vault-pass

# Create vault variables
ansible-vault create ansible/group_vars/vault.yml \
  --vault-password-file ~/.ansible-vault-pass
```

Add these secrets:

```yaml
vault_cluster_key: <random 32-byte base64 string>
vault_wazuh_enrollment_secret: <random 32-byte base64 string>
vault_wazuh_api_password: <strong password>
vault_elastic_password: <strong password>
vault_oidc_client_id: <from customer IdP>
vault_oidc_client_secret: <from customer IdP>
```

### 2.4 Run the site playbook

```bash
cd /home/z/my-project/download/soc-build-program

# Dry-run first
ansible-playbook -i ansible/inventory/hosts.ini ansible/playbooks/site.yaml \
  --vault-password-file ~/.ansible-vault-pass \
  --check --diff

# Real run
ansible-playbook -i ansible/inventory/hosts.ini ansible/playbooks/site.yaml \
  --vault-password-file ~/.ansible-vault-pass
```

Expected runtime: 25-40 minutes for the full cluster.

### 2.5 Verify the cluster is healthy

```bash
# Elasticsearch cluster health
curl -ks -u elastic:$ELASTIC_PW https://wazuh-vip.internal:9200/_cluster/health
# Expect: {"status": "green", ...}

# Wazuh manager status
curl -ks -u wazuh:$WAZUH_PW https://wazuh-vip.internal:55000/manager/status
# Expect: {"data": {"affected_items": [{"status": "running"}]}}

# Kibana reachable
curl -ksf http://kibana-vip.internal:5601/api/status | jq .status.state
# Expect: "green"
```

## Phase 3 — Mass agent rollout (Week 1 day 3-5)

### 3.1 Stage the CMDB export

```bash
# Pull the CMDB into the Ansible dynamic inventory
ansible-playbook -i ansible/inventory/hosts.ini \
  ansible/playbooks/wazuh-agent-rollout.yaml \
  --vault-password-file ~/.ansible-vault-pass \
  --limit linux_servers,windows_servers \
  --tags enroll
```

### 3.2 Verify agent count

```bash
# Active agent count must be > 200 to satisfy Week 1 exit criterion
curl -ks -u wazuh:$WAZUH_PW https://wazuh-vip.internal:55000/agents/stats/distinct | \
  jq '.data.total_affected_items'
# Expect: >= 200
```

### 3.3 Run the HA failover acceptance test

```bash
make -C /home/z/my-project/download/soc-build-program sigma-check
# Or directly:
ansible-playbook -i ansible/inventory/hosts.ini ansible/playbooks/ha-failover-test.yaml \
  --vault-password-file ~/.ansible-vault-pass

# Result file written to wazuh/cluster/ha-failover-test-result.json
cat wazuh/cluster/ha-failover-test-result.json | jq .
# Expect: { "verdict": "PASS", "mttr_seconds": <under 60>, "agent_loss": 0 }
```

## Phase 4 — Telemetry pipeline + decoders (Week 2)

### 4.1 Apply custom Wazuh decoders

The decoders in `wazuh/decoders/local_decoder.xml` are deployed by the Ansible master playbook. To manually re-apply after edits:

```bash
scp wazuh/decoders/local_decoder.xml \
    root@wazuh-master-01:/var/ossec/etc/decoders/local_decoder.xml
ssh root@wazuh-master-01 'systemctl restart wazuh-manager'
```

### 4.2 Apply ILM + index templates

```bash
# From a host with curl + the indexer credentials
curl -ks -u elastic:$ELASTIC_PW -X PUT \
  -H "Content-Type: application/json" \
  --data-binary @elasticsearch/ilm/soc-tier-policy.json \
  https://wazuh-vip.internal:9200/_plugins/_ism/policies/soc-tier-policy

curl -ks -u elastic:$ELASTIC_PW -X PUT \
  -H "Content-Type: application/json" \
  --data-binary @elasticsearch/templates/wazuh-logs.json \
  https://wazuh-vip.internal:9200/_index_template/wazuh-logs

curl -ks -u elastic:$ELASTIC_PW -X PUT \
  -H "Content-Type: application/json" \
  --data-binary @elasticsearch/templates/suricata-zeek-logs.json \
  https://wazuh-vip.internal:9200/_index_template/suricata-zeek-logs
```

### 4.3 Import Kibana saved objects

In the Kibana UI:

1. Navigate to **Management → Stack Management → Kibana → Saved Objects**
2. Click **Import**
3. Upload `kibana/index_patterns/soc-index-patterns.ndjson` first
4. Upload each of `kibana/dashboards/D{1..5}-*.ndjson`

Verify: navigate to **Dashboards** and confirm all 5 dashboards (D1-D5) are present.

## Phase 5 — Detection engineering (Week 3)

### 5.1 Convert Sigma rules to Wazuh XML

```bash
# Use the project's converter script (Lucene proxy when Wazuh backend isn't available)
python3 scripts/python/sigma-to-wazuh-convert.py \
  --sigma-dir sigma/rules/ \
  --pipeline sigma/pipelines/wazuh-backend.yml \
  --output wazuh/rules/generated_rules.xml

# Copy generated rules to the master and restart
scp wazuh/rules/local_rules.xml \
    root@wazuh-master-01:/var/ossec/etc/rules/local_rules.xml
ssh root@wazuh-master-01 'systemctl restart wazuh-manager'
```

### 5.2 Verify MITRE coverage

```bash
python3 scripts/python/mitre-coverage-calculator.py \
  --sigma-dir sigma/rules/ \
  --top20-customer sigma/techniques-top20.json \
  --output sigma/coverage-report.json

cat sigma/coverage-report.json | jq '{verdict, coverage_pct, covered_count}'
# Expect: { "verdict": "PASS", "coverage_pct": 100.0, "covered_count": 20 }
```

### 5.3 Run the Atomic Red Team emulation

In the quarantined lab VLAN only:

```bash
# On the Atomic Red Team runner host
cd /home/z/my-project/download/soc-build-program
./scripts/shell/atomic-red-team-runner.sh \
  --plan emulation/atomic_red_team/atomic-tests-plan.yaml

# Verify all 20 tests passed (verdict=PASS in each result file)
ls emulation/results/ | wc -l   # Expect 20
jq '.verdict' emulation/results/WZ-S010.json
# Expect: "PASS"
```

### 5.4 Configure the MISP feed sync

```bash
# Set up the MISP API key
export MISP_API_KEY=<customer's MISP key>
export OTX_API_KEY=<customer's OTX key>

# Install the cron jobs
sudo cp scripts/shell/retro-search-cron.sh /etc/cron.d/soc-retro-search
sudo bash threat_intel/misp/feed-sync.sh
# Verify the first sync ran
tail /var/log/soc/intel-sync.log
```

## Phase 6 — SOAR playbooks (Week 4)

### 6.1 Import the Shuffle workflows

1. Open `http://shuffle.internal:3001`
2. Sign in with `admin@customer.internal` / `shuffle-admin`
3. For each workflow in `soar/shuffle/*.json`:
   - Click **Workflows → Import**
   - Upload the JSON file
   - Click **Save & Activate**

### 6.2 Import the TheHive case templates

```bash
# Bulk import via TheHive API
for tpl in soar/thehive/case_templates/*.json; do
  curl -s -X POST \
    -H "Authorization: Bearer $THEHIVE_API_KEY" \
    -H "Content-Type: application/json" \
    --data-binary @$tpl \
    http://thehive.internal:9000/api/caseTemplate
done
```

### 6.3 Verify the SOAR end-to-end

Run a synthetic test:

```bash
# Trigger the auto-isolate playbook via a fake Critical alert
python3 scripts/python/mock-alert-generator.py \
  --indexer wazuh-vip.internal \
  --rule WZ-S016 \  # ransomware
  --count 1 \
  --interval 0

# Within 5 minutes, verify:
# 1. TheHive case created
curl -s -H "Authorization: Bearer $THEHIVE_API_KEY" \
  http://thehive.internal:9000/api/case | jq '.[].title'
# Expect: "[SOC] Ransomware pattern: rapid mass file rename + .enc extension on <hostname>"

# 2. PagerDuty incident triggered (check the on-call engineer's phone)
# 3. Slack post in #soc-alerts channel
```

## Phase 7 — Steady-state operations

After engagement handoff, the customer SOC team owns:

| Cadence | Activity | Owner |
|---|---|---|
| Daily 09:00 | Review the D1 dashboard with the SOC Manager | SOC Manager |
| Daily 09:30 | Triage overnight alerts from D3 alert queue | Tier-1 Analyst |
| Daily 17:00 | Shift handover — open incidents + active hunts | Tier-1 → Tier-1 |
| Weekly Mon 09:00 | Weekly SOC report distribution (auto-generated) | SOC Manager |
| Weekly Mon 10:00 | Detection tuning review — D5 zero-fire rules + Sigma change log | Detection Engineer |
| Weekly Tue 14:00 | Hunt backlog review — D4 panel + retro-search results | Tier-2 Hunter |
| Weekly Fri 16:00 | Risk register review — `risk_register/risk-register.json` | SOC Manager |
| Monthly 1st | CISO readout + KPI review | SOC Manager → CISO |
| Quarterly | Atomic Red Team re-run + detection-tuning sprint | Detection Engineer |
| Quarterly | Kibana Spaces RBAC audit | IT Infra Lead |

## Troubleshooting

### Cluster is RED

```bash
curl -ks -u elastic:$ELASTIC_PW https://wazuh-vip.internal:9200/_cluster/allocation/explain | jq .
# Look for "decision" array — most common cause is disk watermarks (90% full)
# Mitigation: add disk space or raise cluster.routing.allocation.disk.watermark.high to 95%
```

### Agent count drops suddenly

```bash
# Check whether the VIP failovered
ssh root@wazuh-master-01 'systemctl status wazuh-manager'
ssh root@wazuh-standby-01 'systemctl status wazuh-manager'
# If both are 'running' but VIP is unreachable, restart keepalived on both
ssh root@wazuh-master-01 'systemctl restart keepalived'
ssh root@wazuh-standby-01 'systemctl restart keepalived'
```

### High false-positive rate on a specific rule

```bash
# Look up the rule's FP rate from the KPI export
jq '.kpis.fp_per_family[] | select(.family | contains("credential_access"))' kpis/2026-W46.json

# If FP > 15%, add the offending binary/path to the Sigma rule's filter_* block
# Re-run sigma-to-wazuh-convert.py and re-apply the local_rules.xml
```
