# SOC Runbook — Ransomware Investigation (WZ-S016 / WZ-S017)

**Severity**: Critical · **SLA**: 15 min response, phone+PageDuty escalation
**Trigger rules**: WZ-S016 (mass file rename .enc), WZ-S017 (vssadmin delete / bcdedit)
**SOAR**: Auto-isolate-host playbook fires automatically on detection

## 1. Triage (0–5 min)

1. Confirm the alert is not a known false positive from backup software or developer CI.
2. Cross-check the host in the asset inventory for asset criticality (Tier-1 production database = highest priority).
3. Verify SOAR playbook `auto-isolate-host` has executed — check TheHive case for the `host_isolated=true` flag.
4. If SOAR did not fire, manually execute:
   ```sh
   curl -k -H "Authorization: Bearer $WAZUH_API_TOKEN" \
     -X PUT https://wazuh-vip.internal:55000/active-response \
     -d '{"command":"host-isolate","arguments":["<agent_id>"]}'
   ```

## 2. Containment (5–15 min)

1. **Confirm host isolated** — check EDR fleet for the host's network state (should be DROP all except Wazuh manager).
2. **Pull network cable / port-disable** the host at the switch if isolation did not complete in 60s.
3. **Identify patient zero** — pull lateral-movement telemetry (WZ-S013) and SMB write history for the last 24h.
4. **Block known C2 IOCs** at perimeter (extract from WZ-S018, WZ-S019 detections).
5. **Force password reset** for every account that authenticated to the host in the last 30 days.

## 3. Preservation (15–60 min)

1. **Capture volatile memory** before disk image (Volatility / Magnet RAM Capture).
2. **Image the disk** (FTK Imager or dd over network) — store on immutable storage.
3. **Check VSS survival** — `vssadmin list shadows` on the host (if still reachable) tells you whether any recovery points survived.
4. **Identify encryption scope** — file server inventory + EDR fleet hunt for `.enc` / `.locked` extensions across the estate.

## 4. Communications (15–60 min)

| Audience | Channel | Message |
|---|---|---|
| CISO + Executive crisis team | Phone (out-of-band) | "Confirmed ransomware on host X. Host isolated. Patient zero under investigation. Dwell time estimated Y hours." |
| Legal | Phone + email | Activate cyber-insurance notification timeline (24h). |
| Comms / PR | Phone + email | Prepare holding statement; do NOT acknowledge publicly until Legal approves. |
| Regulators (if PII accessed) | Within statutory window | Prepare GDPR/state breach notification. |

## 5. Recovery

1. **Restore from last known-good backup** — verify backup integrity BEFORE restore (ransomware often corrupts backups too).
2. **Validate the restore** with application owners before reconnecting to the network.
3. **Monitor the host for 7 days** post-restore with elevated Sigma rule sensitivity (lower frequency thresholds).

## 6. Post-incident review (within 5 business days)

- Update Sigma rules that missed the attack (if any).
- File detection-tuning backlog entries in Jira.
- Document lessons learned in `cmm_evidence/post-incident-review.md`.
- Brief the CISO + Board at next steering meeting.

## Reference: Wazuh active-response commands

| Command | Effect |
|---|---|
| `host-isolate` | Drops all egress traffic except to Wazuh manager (port 1514/1515/1516) |
| `ad-disable-user <user>` | Disables the AD account via PowerShell `Disable-ADAccount` |
| `firewall-drop` | Adds a firewall rule blocking a specific source IP |
