# SOC Runbook — Lateral Movement Investigation (WZ-S013)

**Severity**: Critical · **SLA**: 15 min response, phone+PageDuty escalation
**Trigger rule**: WZ-S013 (SMB write to ADMIN$ + new service)
**SOAR**: Auto-isolate-host fires on both source and target hosts

## 1. Triage (0–5 min)

1. **Identify source and target hosts** — extract from alert context:
   ```
   Source host = alert.data.srcip  (asset inventory lookup)
   Target host = alert.data.dstip
   Service binary = alert.data.win.eventdata.serviceFileName
   ```
2. **Verify this is not legitimate IT activity** — check the source account:
   - Approved: SCCM agent, IT-OPS deployment service account, Domain Admin on call
   - Suspicious: regular user account, non-IT service account, no recent change ticket
3. **Confirm SOAR dual isolation** has fired on both source and target hosts.
4. **Pull the service binary hash** for sandbox detonation.

## 2. Containment (5–15 min)

1. **Isolate BOTH hosts** via SOAR W1 (verify via EDR fleet).
2. **Capture the service binary** before the attacker can clean it:
   ```sh
   velociraptor hunt --artifact 'Windows.Search.FileFinder' --name 'svc_binary'
     --path 'C:\Windows\*' --glob 'PSEXESVC*.exe' --timestamp '<incident_start>'
   ```
3. **Block C2 IOCs** from the binary's static analysis (PE strings, embedded URLs).
4. **Reset credentials** for accounts that authenticated to the source host in the last 24h.

## 3. Investigation (15–60 min)

1. **Pull RDP logon history** for the source host (last 24h) — Wazuh EID 4624 LogonType=10.
2. **Pull WMI activity log** for the source host — `Microsoft-Windows-WMI-Activity/Operational`.
3. **Hunt the same service binary hash across the EDR fleet** — at least 50k endpoints scanned.
4. **Identify patient zero** — trace the source host's infection vector backwards:
   - Was it phished? Pull email logs.
   - Was it a drive-by? Pull web proxy logs.
   - Was it insider? Pull HR schedule for the source user.
5. **Map MITRE ATT&CK timeline** of the intrusion — every detection (WZ-S001 to WZ-S020) that fired from the source host.

## 4. Communications

| Audience | When | Message |
|---|---|---|
| CISO + Executive crisis team | If dwell time > 4 hours | Activate IR retainer |
| IR retainer (if contracted) | If dwell time > 4 hours | Engage external IR firm |
| Legal | If customer data accessed | Activate breach notification timeline |
| HR | If insider indicators | Off-hours lateral movement with elevated privileges |

## 5. Recovery

1. **Rebuild compromised hosts** from gold image — do NOT trust in-place cleanup.
2. **Verify domain integrity** — pull all DC event logs for last 30 days; check for DCShadow / DCSync activity.
3. **Force domain-wide password reset** if DC compromise is suspected.
4. **Monitor for attacker return** — elevated Sigma rule sensitivity on the source subnet for 14 days.

## 6. Post-incident review

- Was the lateral movement technique known to the customer's MITRE top-20?
- Did the Sigma rule fire within the expected latency window?
- Were there gaps in detection coverage identified by the MITRE timeline?
- Document in `cmm_evidence/post-incident-review.md`.

## Reference: Common lateral movement techniques

| MITRE ID | Technique | Wazuh rule |
|---|---|---|
| T1021.002 | SMB/Admin Shares | WZ-S013 |
| T1021.001 | Remote Desktop Services | Future detection |
| T1021.006 | Windows Remote Management | Future detection |
| T1055 | Process Injection | (covered by EDR) |
| T1570 | Lateral Tool Transfer | WZ-S013 (overlap) |
