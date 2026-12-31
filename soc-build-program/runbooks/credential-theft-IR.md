# SOC Runbook — Credential Theft Investigation (WZ-S010 / WZ-S011)

**Severity**: Critical / High · **SLA**: 15 min (Critical) / 30 min (High)
**Trigger rules**: WZ-S010 (LSASS access), WZ-S011 (password spraying)
**SOAR**: Auto-isolate-host for WZ-S010 (Critical); disable-ad-account for WZ-S011 with intel >= 70

## 1. Triage (0–5 min)

1. **Verify the alert is real** — confirm the accessing binary is not on the EDR allowlist (e.g., CrowdStrike, Defender for Endpoint).
2. **Identify the binary** — capture its SHA-256 hash and run it against VirusTotal + MISP retro-search.
3. **Determine credential exposure** — what credentials are at risk:
   - Local accounts on the host
   - Domain cached credentials (10 by default on Win10)
   - Service accounts running as the logged-in user
   - Kerberos tickets held in the LSASS process memory
4. **Check intel enrichment** — if MISP score >= 70, SOAR W2 has already disabled the user account.

## 2. Containment (5–15 min)

1. **Isolate the host** (WZ-S010) — SOAR W1 fires automatically; verify via EDR fleet.
2. **Disable the source IP at the perimeter** (WZ-S011) — block at HAProxy + Fortinet + Cisco.
3. **Reset credentials for affected accounts**:
   - LSASS dump → reset every account that logged into the host in last 30 days
   - Password spray → reset only affected accounts (targeted reset)
4. **Force MFA re-registration** for cloud-attached accounts (Azure AD).

## 3. Investigation (15–60 min)

1. **Pull parent process chain** of the accessing binary — Wazuh + Sysmon EID 1 + Velociraptor EDR hunt.
2. **Identify initial access** — was this a follow-on to phishing? lateral movement? insider?
3. **Hunt for follow-on activity**:
   - WZ-S012 (domain account enumeration) — indicates Kerberoasting prep
   - WZ-S013 (SMB admin$ write) — lateral movement using stolen creds
   - WZ-S018 (HTTP beacon) — C2 establishment
4. **Run retro-search** of all LSASS-accessing binaries across the estate (last 30 days).

## 4. Communications

| Audience | When | Message |
|---|---|---|
| SOC Manager | Immediately | Triage summary + containment status |
| IR Lead | If domain admin cred at risk | Phone escalation — domain-wide reset required |
| HR | If insider indicators | Off-hours access, suspicious binary launched by named user |
| Legal | If privileged credentials compromised | Engage outside counsel; preserve attorney-client privilege |

## 5. Recovery

1. **Confirm credential reset complete** via AD audit (`Get-ADUser -Filter * -Properties LastLogonDate | Where {$_.LastLogonDate -gt <incident_start>}`).
2. **Verify host integrity** before reconnecting to network — run full EDR scan + memory forensics.
3. **Monitor for credential reuse** — if the attacker has the credentials, expect a retry via different vector (VPN, OWA, MFA fatigue).

## 6. Post-incident review

- Tune the EDR allowlist — was this a true positive or a FP from an approved binary?
- Update the LSASS Sigma rule's `filter_microsoft` clause if needed.
- Document findings in `cmm_evidence/post-incident-review.md`.

## Reference: LSASS access masks

| Mask | Meaning | Risk |
|---|---|---|
| 0x10 | PROCESS_VM_READ | Reading memory — dump-capable |
| 0x1010 | PROCESS_VM_READ + PROCESS_QUERY_INFORMATION | dump-capable |
| 0x1410 | PROCESS_VM_READ + PROCESS_QUERY_LIMITED_INFORMATION | dump-capable |
| 0x143a | PROCESS_VM_READ + PROCESS_CREATE_THREAD + PROCESS_QUERY_INFORMATION | dump-capable + thread injection |
| 0x1f0fff | PROCESS_ALL_ACCESS | full access — definitely dump-capable |
