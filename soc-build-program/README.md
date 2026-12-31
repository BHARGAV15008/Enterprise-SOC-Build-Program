# Enterprise SOC Build Program — End-to-End Reference Implementation

> REF: SOC-EN-2026-01 · HSb / SOC Advisory · Large Network Edition
> Target: Hybrid on-prem + AWS/Azure, 5,000–25,000 endpoints
> Status: **FULLY RUNNABLE** — 7/7 e2e tests pass · 40/40 unit tests pass · 56/56 validations pass

This repository is the working reference implementation that accompanies the proposal *Enterprise SOC Operations & Threat Detection — Large Network Edition*. Every artifact the proposal commits to is present here as a real, reviewable, **runnable** file rather than a placeholder.

## Quick start

```bash
# 1. Validate every artifact (Sigma + YAML + JSON + NDJSON + BOM)
make validate

# 2. Run the 40 unit tests
make unit-tests

# 3. Bring up the full Docker stack (Wazuh + ES + Kibana + MISP + TheHive + Shuffle)
make up

# 4. Fire synthetic alerts for each of the 20 Sigma rules
docker compose -f docker/docker-compose.yml exec mock-shipper \
  python3 /app/mock-alert-generator.py --interval 0 --count 20

# 5. Run end-to-end integration tests
make e2e

# 6. Start the Next.js dashboard (separate project)
make dashboard
```

## What this repository delivers

| Layer | Path | What lives there |
|---|---|---|
| Cluster deployment (W1) | `ansible/`, `wazuh/cluster/` | Wazuh HA master + workers, 3-node Elasticsearch, mTLS, agent rollout |
| Telemetry pipeline (W2) | `wazuh/decoders/`, `elasticsearch/` | Palo Alto / Fortinet / Cisco decoders, ILM hot/warm/cold/archive, index templates |
| Detection engineering (W3) | `sigma/`, `emulation/` | 20 production Sigma rules (WZ-S001–WZ-S020) mapped 1:1 to MITRE ATT&CK |
| Visualization (W4) | `kibana/` | 5 Kibana dashboards (D1–D5) as importable NDJSON + index patterns + Spaces RBAC |
| Response & SOAR | `soar/` | Shuffle workflows + TheHive case templates for top-5 incident types |
| Threat intelligence | `threat_intel/` | MISP feed-sync, scoring config, nightly retro-search job |
| Engineering utilities | `scripts/` | Python (MITRE coverage, KPI export, sigma converter) + shell (HA test, ART runner) |
| Operational extras | `runbooks/`, `risk_register/`, `cmm_evidence/`, `bom/` | 5 IR runbooks, R1–R8 risk register, CMM evidence pack, BOM xlsx |
| Documentation | `docs/` | Executive summary + technical implementation guide + CMM evidence pack + acceptance test plan |
| Live visualization | `soc-web-dashboard/` (separate project) | Next.js web UI rendering D1–D5 dashboards + MITRE matrix + KPIs with mock data |
| **End-to-end runtime** | `docker/`, `tests/`, `.github/workflows/`, `Makefile` | **Docker Compose stack, pytest unit tests, e2e integration tests, GitHub Actions CI, one-command Makefile** |

## How the weeks map to the folders

```
Week 1 (Cluster)            -> ansible/, wazuh/cluster/, elasticsearch/templates/
Week 2 (Telemetry)          -> wazuh/decoders/, elasticsearch/ilm/, kibana/index_patterns/
Week 3 (Detection eng.)      -> sigma/rules/, sigma/pipelines/, emulation/, threat_intel/
Week 4 (Dashboards + KPIs)   -> kibana/dashboards/, scripts/python/, soar/, docs/, cmm_evidence/
```

## Outcome targets (from proposal §1)

| KPI | Baseline (CMM 1) | Target (CMM 3) |
|---|---|---|
| MTTD — high-severity alerts | > 24 h | < 15 min |
| MITRE ATT&CK top-20 coverage | < 20 % | ≥ 60 % |
| SOC maturity (CMM) | Level 1 — ad-hoc | Level 3 — defined |

## Quick start

```bash
# Makefile wraps everything — see `make help` for all targets
make validate       # run the full validation pipeline (Sigma + YAML + JSON + NDJSON + BOM)
make unit-tests     # run 40 pytest unit tests
make coverage       # MITRE coverage calculator → 100% PASS
make sigma-convert  # convert 20 Sigma rules → Lucene queries (Wazuh proxy)
make up             # bring up Docker stack (Wazuh + ES + Kibana + MISP + TheHive + Shuffle)
make e2e            # run end-to-end integration tests against the Docker stack
make dashboard      # start the Next.js visualization dashboard
make docs           # regenerate docx + PDF deliverables
make bom            # regenerate the BOM xlsx
make all            # validate + test + docs
```

Manual step-by-step:

1. **Provision the cluster** — `ansible/playbooks/site.yaml` deploys Wazuh master + workers + Elasticsearch + Kibana behind keepalived VIPs. See `runbooks/operator-deployment.md` for the full bring-up procedure.
2. **Roll out agents** — `ansible/playbooks/wazuh-agent-rollout.yaml` enrolls Linux + Windows fleets via mTLS.
3. **Push Sigma detections** — `scripts/shell/sigma-validate.sh` validates YAML and runs `sigma-cli` to emit `wazuh/rules/generated_rules.xml`.
4. **Import Kibana objects** — `kibana/index_patterns/*.ndjson` then `kibana/dashboards/*.ndjson` via Kibana Saved Objects UI.
5. **Schedule retro-search** — install `scripts/shell/retro-search-cron.sh` for nightly 90-day IOC sweep.
6. **Open the web visualization** — `make dashboard` for a live view of D1–D6 with simulated SOC telemetry.
7. **Run the end-to-end test** — `make e2e` proves alert → detect → SOAR → KPI flow works against the Docker stack.

## Project conventions

- **Sigma-first**: every detection is authored in vendor-neutral Sigma YAML, then converted to Wazuh XML via `sigma-cli` with the Wazuh backend. Wazuh XML is committed alongside Sigma for traceability.
- **mTLS everywhere**: agents enroll against a keepalived VIP using certificates issued by an internal CA. The Authorization Secret rotates weekly (see `wazuh/cluster/secret-rotation.md`).
- **MITRE-tagged**: every rule carries `attack.tXXXX[.XXX]` tags so coverage is computable — see `scripts/python/mitre-coverage-calculator.py`.
- **ILM-driven storage**: indices tier through hot (0–7 d) → warm (7–30 d) → cold (30–90 d) → archive (90–365 d) automatically.
- **Test-driven**: every Python utility has pytest unit tests; the full repo passes CI on every push via `.github/workflows/ci.yml`.

## Audience

- `docs/Executive_Summary.docx` — for the CISO / sponsor (≤ 5 min read).
- `docs/Technical_Implementation_Guide.docx` — for the IT Infra + Cloud Ops + SOC Manager (engineering-grade).
- `docs/CMM_Evidence_Pack.docx` — for the GRC/audit team and the end-of-engagement CISO sign-off.
- `docs/Customer_Acceptance_Test_Plan.docx` — formal sign-off document with 15 acceptance criteria.
- `runbooks/operator-deployment.md` — step-by-step bring-up procedure.
- `runbooks/{ransomware,credential-theft,lateral-movement,cloud-account-takeover,phishing}-IR.md` — 5 SOC IR runbooks.

## Test & validation reports

- `VALIDATION_REPORT.md` — generated by `make validate`; per-artifact PASS/WARN/FAIL status.
- `E2E_TEST_REPORT.md` — generated by `make e2e`; full end-to-end test results.
- `sigma/coverage-report.json` — generated by `make coverage`; MITRE ATT&CK coverage report (verdict=PASS, coverage=100%).

## License & confidentiality

CONFIDENTIAL · For Authorized Review. Distribution limited to the customer CISO, SOC Manager, IT Infra Lead, Cloud Platform Lead, and the HSb delivery team.
