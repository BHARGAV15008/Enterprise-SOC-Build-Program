# Security Policy

## Supported Versions

This repository contains the **Enterprise SOC Build Program** reference implementation (`SOC-EN-2026-01`).

## Reporting a Vulnerability

If you discover a security vulnerability in any module, detection rule, playbook, or dashboard component:

1. **Do not** open a public GitHub issue with exploit details.
2. Contact the repository maintainer directly via GitHub (`@BHARGAV15008`) or email (`bhargavjani008@gmail.com`) with:
   - A clear description of the vulnerability and affected component.
   - Steps to reproduce or proof of concept.
   - Potential impact and suggested remediation, if known.

## Security Best Practices for Deployment

- Rotate all default credentials, mTLS certificates, and Wazuh enrollment secrets before production use.
- Never commit `.env`, private keys (`*.pem`, `*.key`), or production secrets to version control.
- Review `soc-build-program/runbooks/operator-deployment.md` for hardening and mTLS setup instructions.
