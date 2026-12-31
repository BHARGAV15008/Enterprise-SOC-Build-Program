# wazuh/cluster/secret-rotation.md
# Weekly rotation of the Wazuh Authorization Secret used for agent enrollment.

## Why rotate

The Authorization Secret gates every new agent that enrolls against the cluster VIP.
A leaked secret means an attacker who has reached the SOC VLAN can enroll a rogue
agent that masquerades as a legitimate endpoint and starts feeding false telemetry
into the SIEM. Weekly rotation limits the window of abuse to 7 days.

## Rotation procedure (every Monday 02:00 customer-local)

1. Generate a new 32-byte secret:

   ```sh
   NEW_SECRET=$(openssl rand -base64 32)
   ```

2. Push the new secret to Ansible Vault (CI) and to the master + standby via:

   ```sh
   ansible-playbook -i inventory/hosts.ini \
     playbooks/wazuh-master-cluster.yaml \
     --extra-vars "vault_wazuh_enrollment_secret=$NEW_SECRET" \
     --tags rotate-secret
   ```

3. Verify enrollment still works (canary agent):

   ```sh
   ansible-playbook -i inventory/hosts.ini playbooks/wazuh-agent-rollout.yaml \
     --limit canary-agent.internal
   ```

4. Distribute the new secret to the customer IT team for downstream Windows MSIs
   and other CI-driven enrollments.

## Rollover tolerance

Existing agents are **not** re-enrolled — only newly-enrolling agents need the
new secret. Existing agents use mTLS for ongoing traffic and never re-present the
secret.

## Audit

- Every rotation commits a SHA-256 hash of the new secret to `audit/secret-rotation.log`
  (never the secret itself).
- The audit log is forwarded to the SOC's `wazuh` index for tamper-evident review.
