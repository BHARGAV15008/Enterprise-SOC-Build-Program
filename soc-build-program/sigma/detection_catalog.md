# detection_catalog.md — Week 3 MITRE ATT&CK-mapped detection catalog (WZ-S001 to WZ-S020)

> Source of truth for the production detection set. Every row maps 1:1 to a Sigma YAML
> in `sigma/rules/` and to a Wazuh XML rule in `wazuh/rules/local_rules.xml`.

| Rule ID | Sigma Path | MITRE Tactic | MITRE Technique | Source | Severity | Recommended Response |
|---|---|---|---|---|---|---|
| WZ-S001 | `sigma/rules/initial_access/win_cloud_login_new_geo.yml` | Initial Access | T1078.004 — Valid Accounts: Cloud Accounts | Azure AD Sign-in Logs | Medium | Verify with user; conditional access challenge |
| WZ-S002 | `sigma/rules/initial_access/win_public_app_exploit.yml` | Initial Access | T1190 — Exploit Public-Facing Application | Suricata + nginx | High | Isolate host; engage IR |
| WZ-S003 | `sigma/rules/execution/win_powershell_amsi_bypass.yml` | Execution + Defense Evasion | T1059.001 + T1562.001 | Sysmon EID 1 | High | Contain host; user interview |
| WZ-S004 | `sigma/rules/execution/linux_bash_reverse_shell.yml` | Execution | T1059.004 — Unix Shell | auditd EXECVE | High | Contain host; revoke session |
| WZ-S005 | `sigma/rules/persistence/win_hidden_schtasks.yml` | Persistence | T1053.005 — Scheduled Task | Sysmon EID 1 + 12 | Medium | Quarantine host; dump task XML |
| WZ-S006 | `sigma/rules/persistence/win_run_key_outside_swdistro.yml` | Persistence | T1547.001 — Registry Run Key | Sysmon EID 12-13 | Medium | Reverse diff; verify with admin |
| WZ-S007 | `sigma/rules/privilege_escalation/linux_kernel_exploit.yml` | Privilege Escalation | T1068 — Exploitation for Privilege Escalation | auditd + Suricata | High | Isolate; check kernel logs |
| WZ-S008 | `sigma/rules/defense_evasion/linux_high_entropy_decode.yml` | Defense Evasion | T1027 — Obfuscated Files | Sysmon EID 1, 11 | Medium | Capture file; submit to sandbox |
| WZ-S009 | `sigma/rules/defense_evasion/win_defender_disabled.yml` | Defense Evasion | T1562.001 — Disable Tools | Win Event 5001 | High | Re-enable via GPO; investigate user |
| WZ-S010 | `sigma/rules/credential_access/win_lsass_access_non_microsoft.yml` | Credential Access | T1003.001 — LSASS Memory | Sysmon EID 10 | **Critical** | Isolate; dump LSASS for IR; reset creds |
| WZ-S011 | `sigma/rules/credential_access/win_password_spray.yml` | Credential Access | T1110.003 — Password Spraying | Win Event 4625 | High | Block source IP; force password reset |
| WZ-S012 | `sigma/rules/discovery/win_domain_account_enum.yml` | Discovery | T1087.002 — Domain Account | Sysmon EID 1 | Low | Triage; correlate with user role |
| WZ-S013 | `sigma/rules/lateral_movement/win_smb_admin_share_service.yml` | Lateral Movement | T1021.002 — SMB/Admin Shares | Suricata + Sysmon | **Critical** | Isolate source + target; IR escalation |
| WZ-S014 | `sigma/rules/collection/win_mass_file_access.yml` | Collection | T1005 — Data from Local System | Sysmon EID 11 | Medium | Capture access list; interview user |
| WZ-S015 | `sigma/rules/exfiltration/zeek_large_outbound_rare_asn.yml` | Exfiltration | T1041 — Exfil over C2 Channel | Zeek conn.log | High | Block egress; quantify exfil size |
| WZ-S016 | `sigma/rules/impact/win_ransomware_file_rename.yml` | Impact | T1486 — Data Encrypted for Impact | Sysmon EID 11 | **Critical** | Isolate; activate IR; preserve originals |
| WZ-S017 | `sigma/rules/impact/win_inhibit_recovery.yml` | Impact | T1490 — Inhibit System Recovery | Sysmon EID 1 | **Critical** | Isolate; preserve disks for forensics |
| WZ-S018 | `sigma/rules/command_and_control/zeek_http_beacon.yml` | Command & Control | T1071.001 — Web Protocols | Zeek http.log | High | Block destination; hunt lateral spread |
| WZ-S019 | `sigma/rules/command_and_control/zeek_dns_tunneling.yml` | Command & Control | T1572 — Protocol Tunneling | Zeek dns.log | Medium | Block domain; check resolver logs |
| WZ-S020 | `sigma/rules/exfiltration/zeek_large_https_to_s3.yml` | Exfiltration | T1567.002 — Exfil to Cloud Storage | Zeek + AWS S3 logs | High | Revoke S3 token; quantify exfil |

## MITRE ATT&CK top-20 coverage summary

| Tactic | Rules | Coverage |
|---|---|---|
| Initial Access | WZ-S001, WZ-S002 | 2 |
| Execution | WZ-S003, WZ-S004 | 2 |
| Persistence | WZ-S005, WZ-S006 | 2 |
| Privilege Escalation | WZ-S007 | 1 |
| Defense Evasion | WZ-S008, WZ-S009 | 2 |
| Credential Access | WZ-S010, WZ-S011 | 2 |
| Discovery | WZ-S012 | 1 |
| Lateral Movement | WZ-S013 | 1 |
| Collection | WZ-S014 | 1 |
| Command & Control | WZ-S018, WZ-S019 | 2 |
| Exfiltration | WZ-S015, WZ-S020 | 2 |
| Impact | WZ-S016, WZ-S017 | 2 |
| **TOTAL** | **20 rules** | **12 of 14 tactics = 85 % tactic coverage** |

## CI workflow (Week 3 deliverable)

```sh
# 1. Validate Sigma YAML syntax
sigma check sigma/rules/

# 2. Convert to Wazuh XML
sigma convert -t wazuh \
  -c sigma/pipelines/wazuh-backend.yml \
  -o wazuh/rules/generated_rules.xml \
  sigma/rules/

# 3. Diff against committed Wazuh XML (catch unreviewed changes)
diff wazuh/rules/generated_rules.xml wazuh/rules/local_rules.xml
```

## Quarterly tuning cadence (CMM Level 3 evidence)

1. Every detection is reviewed for FP rate (target < 15 % per rule family).
2. Zero-fire rules from the last 30 days are queued for tuning or retirement.
3. Detection coverage gaps identified by red-team emulation are added as new
   Sigma candidates and prioritized for the next sprint.
4. Tuning is documented in `cmm_evidence/detection-tuning-log.md` for the
   end-of-engagement CISO readout.
