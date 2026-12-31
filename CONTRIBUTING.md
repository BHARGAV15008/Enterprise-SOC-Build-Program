# Contributing to Enterprise SOC Build Program

Thank you for your interest in contributing to the Enterprise SOC Build Program.

## Repository Structure

- `soc-build-program/` — Core SOC platform reference implementation (Wazuh, Elasticsearch, Kibana, Sigma, SOAR, MISP, AIOps, Discovery, Governance, Enterprise modules, Ansible, Docker, tests, and documentation).
- `soc-web-dashboard/` — Next.js 16 SOC Operations Center web dashboard (D1–D11 visualizations).

## Development Guidelines

1. **Detection Engineering (Sigma-First)**
   - Author detections in vendor-neutral Sigma YAML under `soc-build-program/sigma/rules/`.
   - Ensure every rule includes MITRE ATT&CK tags (`attack.tXXXX[.XXX]`).
   - Validate all artifacts before committing:
     ```bash
     cd soc-build-program
     make validate
     make unit-tests
     ```

2. **Web Dashboard (`soc-web-dashboard`)**
   - Follow TypeScript strict mode and ESLint rules:
     ```bash
     cd soc-web-dashboard
     npm run lint
     npm run build
     ```

3. **Pull Requests**
   - Create a feature branch from `main`.
   - Keep commits atomic and descriptive.
   - Ensure all validation checks and tests pass before submitting a PR.
