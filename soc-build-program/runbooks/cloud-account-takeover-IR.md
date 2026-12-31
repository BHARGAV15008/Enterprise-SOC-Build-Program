# SOC Runbook — Cloud Account Takeover (WZ-S001 / WZ-S020)

**Severity**: High · **SLA**: 30 min response, Slack + email escalation
**Trigger rules**: WZ-S001 (Azure AD sign-in from new geo), WZ-S020 (large HTTPS to S3 by non-IT)
**SOAR**: disable-ad-account fires when MISP enrichment score >= 70

## 1. Triage (0–5 min)

1. **Verify via out-of-band channel** — call the user (via phone, NOT email/chat which the attacker controls).
2. **Confirm the source IP reputation** — check against MISP + OTX + VirusTotal.
3. **Determine whether SOAR W2 has already executed** — check TheHive case for `ad_account_disabled` flag.
4. **Identify which cloud resources the account has touched** in the last 7 days:
   ```sh
   aws cloudtrail lookup-events --lookup-attributes AttributeKey=Username,AttributeValue=<user> --start-time <7d_ago>
   az monitor activity-log list --filter "eventTimestamp ge '<7d_ago>' and caller eq '<user>@customer.com'"
   ```

## 2. Containment (5–15 min)

1. **Revoke all active sessions** for the cloud account:
   - Azure AD: `Revoke-AzureADUserAllRefreshToken -ObjectId <user>`
   - AWS: `aws iam delete-access-key --access-key-id <key>` (rotate all keys)
2. **Block the malicious source IP** via Conditional Access + AWS NACL.
3. **Force password reset + MFA re-registration** (Azure AD requires admin reset).
4. **Revoke all OAuth grants** the user has consented to (token theft vector).

## 3. Investigation (15–60 min)

1. **Review last 30 days of activity** for the cloud account (CloudTrail + Azure AD).
2. **Identify IAM roles / policies the account assumed** in the last 7 days.
3. **List cloud resources created or modified** by the account in last 7 days.
4. **For WZ-S020 (S3 exfiltration)** — list bucket contents accessed and export full log for IR.
5. **Identify other accounts** that authenticated from the same source IP — likely related ATO cluster.

## 4. Communications

| Audience | When | Message |
|---|---|---|
| User's manager | Within 30 min | "User's account was auto-disabled due to ATO. Account will be restored after security review." |
| Cloud provider support | Within 1 hour | Notify Azure / AWS support for attacker account remediation |
| Legal + DPO | If customer data accessed | Activate breach notification timeline (GDPR 72h for PII) |
| Regulators | Within statutory window | File breach notification per jurisdiction |

## 5. Recovery

1. **Account restoration**: only after credential reset + MFA re-registration + malware scan of user's endpoint.
2. **Conditional access policy** added: block sign-in from new geo without MFA challenge.
3. **Monitor for 30 days** — alert on any sign-in from the original malicious source IP / geo.
4. **User education** — phishing awareness refresher; password manager rollout if not already in use.

## 6. Post-incident review

- Was the initial access vector identified (phishing, token theft, MFA fatigue, password reuse)?
- Did the retro-search find additional historical exposure?
- Are there detection gaps in the cloud logging pipeline?
- Document in `cmm_evidence/post-incident-review.md`.

## Reference: Cloud ATO indicators

| Indicator | Source | Confidence |
|---|---|---|
| Sign-in from new geo | Azure AD Sign-in Logs | High (combined with MFA failure) |
| Sign-in from anonymizing IP | Azure AD Identity Protection | High |
| Sign-in from unfamiliar device | Azure AD Sign-in Logs | Medium |
| Mass file download from S3 | CloudTrail + Zeek conn.log | High |
| New IAM role creation by user | CloudTrail | Critical (privilege escalation) |
| OAuth grant to unknown app | Azure AD audit log | High (token theft vector) |
