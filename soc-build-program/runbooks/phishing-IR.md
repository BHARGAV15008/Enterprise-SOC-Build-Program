# SOC Runbook — Phishing Investigation (follow-on to WZ-S001 / WZ-S003)

**Severity**: High · **SLA**: 30 min response, Slack + email escalation
**Trigger rules**: WZ-S001 (cloud login from new geo with phishing-derived credential), WZ-S003 (PowerShell with AMSI bypass — common follow-on to phishing payload)
**SOAR**: disable-ad-account when phishing chain confirmed via MISP score >= 70

## 1. Triage (0–5 min)

1. **Identify the phishing email** — pull from Microsoft 365 Defender (`EmailEvents` table) using the affected user + timestamp window.
2. **Identify the payload delivery method**:
   - Attachment (Office macro, ISO, LNK)
   - Link to credential-harvest site
   - Link to direct malware download
3. **Identify other recipients** of the same phishing email across the estate.
4. **Quarantine the email** via Microsoft 365 Defender API.

## 2. Containment (5–15 min)

1. **Disable the affected user account** if ATO is confirmed (WZ-S001 + new geo).
2. **Block the phishing URL** at the web proxy + DNS resolver (Cisco Umbrella / Infoblox).
3. **Block the malware C2 domain** at the resolver (from WZ-S019 DNS tunneling if applicable).
4. **Quarantine all variants** of the phishing email from every recipient's mailbox.

## 3. Investigation (15–60 min)

1. **Determine click rate** — which recipients clicked the link? Were any of them on the customer's privileged groups?
2. **Pull endpoint telemetry** for each user who clicked — Sysmon EID 1 (process creation), EID 11 (file create), EID 22 (DNS query).
3. **Identify follow-on activity**:
   - WZ-S003 (encoded PowerShell + AMSI bypass) — common post-phishing tradecraft
   - WZ-S010 (LSASS access) — credential dump after foothold established
   - WZ-S013 (SMB admin$ write) — lateral movement using harvested credentials
4. **Hunt the malware hash across the EDR fleet**.
5. **Reverse-engineer the payload** in a sandbox (any.run / Joe Sandbox / internal Cuckoo).

## 4. Communications

| Audience | When | Message |
|---|---|---|
| User (the original phish recipient) | Within 1 hour | "Thanks for reporting — please reset your password at <self-service URL>." |
| All employees (if click rate > 1%) | Within 4 hours | Phishing awareness reminder; instructions to report suspicious emails |
| IT Helpdesk | Within 1 hour | Expect elevated password-reset volume |
| Legal + DPO | If mailbox data exfiltrated (user reported grant access) | Activate breach notification timeline |
| Insurance | If incident classification crosses cyber-insurance threshold | Notify carrier within 24h |

## 5. Recovery

1. **Reset credentials for every user** who clicked the link, regardless of whether ATO was confirmed.
2. **Revoke OAuth grants** if the phishing flow requested consent (token theft).
3. **Restore from backup** any endpoints that were re-imaged due to confirmed malware.
4. **Monitor affected users for 14 days** with elevated Sigma rule sensitivity.

## 6. Post-incident review

- Did Microsoft 365 Defender's anti-spam miss this? Why?
- Was the email authentication (SPF / DKIM / DMARC) bypassed via lookalike domain?
- Should a new Sigma detection be added to catch the payload's behavior pattern?
- Document in `cmm_evidence/post-incident-review.md`.

## Reference: Common phishing payload families

| Family | Indicator | Wazuh rule |
|---|---|---|
| Qakbot | Outlook COM abuse + scheduled task | WZ-S005 |
| IcedID | Word macro + child process spawn | WZ-S003 |
| Cobalt Strike beacon | HTTP beacon pattern | WZ-S018 |
| BumbleBee | ISO/LNK file + PowerShell execution | WZ-S003 |
| Pikabot | ZIP attachment + DNS tunneling | WZ-S019 |

## Reference: Phishing triage checklist

- [ ] Email subject + sender domain captured
- [ ] URL extracted and reputation-checked (VirusTotal, MISP)
- [ ] Hash of any attachment computed (SHA-256)
- [ ] Recipient list pulled from M365 Defender
- [ ] Email quarantined for all recipients
- [ ] Affected users contacted (out-of-band if ATO confirmed)
- [ ] Conditional access policy updated to block source geo / IP
- [ ] Detection-tuning backlog entry filed if email bypassed spam filter
