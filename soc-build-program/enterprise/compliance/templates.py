"""enterprise.compliance.templates — Compliance framework control definitions.

Each framework defines:
  - name: short identifier (soc2, iso27001, nist800-53)
  - full_name: human-readable name
  - controls: list of {control_id, control_name, description, evidence_source}

The evidence_source maps a control to a platform capability that provides
the compliance evidence (e.g., "mitre_coverage" → SOC 2 CC7.1).
"""
from __future__ import annotations

SOC2_TEMPLATE = {
    "name": "soc2",
    "full_name": "SOC 2 Type II (AICPA Trust Services Criteria)",
    "controls": [
        {
            "control_id": "CC1.1",
            "control_name": "Control Environment",
            "description": "The entity demonstrates commitment to integrity and ethical values.",
            "evidence_source": "audit_log",
        },
        {
            "control_id": "CC6.1",
            "control_name": "Logical and Physical Access Controls",
            "description": "The entity implements logical access security software, infrastructure, and architectures over protected information assets.",
            "evidence_source": "sso_config",
        },
        {
            "control_id": "CC6.6",
            "control_name": "Transmission Protection",
            "description": "The entity implements controls to protect data during transmission.",
            "evidence_source": "mtls_config",
        },
        {
            "control_id": "CC7.1",
            "control_name": "System Monitoring",
            "description": "The entity detects security events and anomalies.",
            "evidence_source": "mitre_coverage",
        },
        {
            "control_id": "CC7.2",
            "control_name": "Anomaly Detection",
            "description": "The entity monitors for anomalies in system activity.",
            "evidence_source": "anomaly_detection",
        },
        {
            "control_id": "CC7.3",
            "control_name": "Incident Response",
            "description": "The entity responds to identified security incidents.",
            "evidence_source": "soar_playbooks",
        },
        {
            "control_id": "CC8.1",
            "control_name": "Change Management",
            "description": "The entity authorizes, designs, tests, and approves changes to systems.",
            "evidence_source": "topology_changes",
        },
        {
            "control_id": "A1.2",
            "control_name": "Availability Monitoring",
            "description": "The entity monitors system availability and performance.",
            "evidence_source": "kpi_mttd_mttr",
        },
    ],
}

ISO27001_TEMPLATE = {
    "name": "iso27001",
    "full_name": "ISO 27001:2022 (Information Security Management System)",
    "controls": [
        {
            "control_id": "A.5.1",
            "control_name": "Policies for Information Security",
            "description": "Management direction for information security.",
            "evidence_source": "audit_log",
        },
        {
            "control_id": "A.6.3",
            "control_name": "Information Security Awareness",
            "description": "Workforce is aware of information security threats and risks.",
            "evidence_source": "runbooks",
        },
        {
            "control_id": "A.8.2",
            "control_name": "Privileged Access Rights",
            "description": "Access rights are provisioned and managed.",
            "evidence_source": "sso_config",
        },
        {
            "control_id": "A.8.24",
            "control_name": "Use of Cryptography",
            "description": "Cryptographic controls are used to protect information.",
            "evidence_source": "mtls_config",
        },
        {
            "control_id": "A.8.16",
            "control_name": "Monitoring Activities",
            "description": "Networks, systems, and applications are monitored for security anomalies.",
            "evidence_source": "mitre_coverage",
        },
        {
            "control_id": "A.8.23",
            "control_name": "Web Filtering",
            "description": "Web filtering is managed to protect against malicious content.",
            "evidence_source": "soar_playbooks",
        },
        {
            "control_id": "A.5.24",
            "control_name": "Information Security Incident Management Planning",
            "description": "The organization plans for information security incident response.",
            "evidence_source": "ir_runbooks",
        },
        {
            "control_id": "A.5.26",
            "control_name": "Response to Information Security Incidents",
            "description": "Incidents are responded to in accordance with documented procedures.",
            "evidence_source": "soar_playbooks",
        },
        {
            "control_id": "A.5.27",
            "control_name": "Learning from Incidents",
            "description": "Knowledge gained from incidents is used to strengthen controls.",
            "evidence_source": "post_incident_reviews",
        },
        {
            "control_id": "A.8.34",
            "control_name": "Protection of Information Systems During Audit Testing",
            "description": "Audit testing does not impact operational systems.",
            "evidence_source": "audit_log",
        },
    ],
}

NIST800_53_TEMPLATE = {
    "name": "nist800-53",
    "full_name": "NIST SP 800-53 Rev 5 (Security and Privacy Controls)",
    "controls": [
        {
            "control_id": "AC-2",
            "control_name": "Account Management",
            "description": "Manage system accounts, group memberships, and privileges.",
            "evidence_source": "sso_config",
        },
        {
            "control_id": "AC-17",
            "control_name": "Remote Access",
            "description": "Authorize and monitor remote access sessions.",
            "evidence_source": "audit_log",
        },
        {
            "control_id": "AU-2",
            "control_name": "Event Logging",
            "description": "Log security-relevant events.",
            "evidence_source": "audit_log",
        },
        {
            "control_id": "AU-6",
            "control_name": "Audit Record Review, Analysis, and Reporting",
            "description": "Integrate audit record review, analysis, and reporting.",
            "evidence_source": "kpi_mttd_mttr",
        },
        {
            "control_id": "AU-10",
            "control_name": "Protection of Audit Information",
            "description": "Protect audit information and audit logging tools from unauthorized access.",
            "evidence_source": "audit_hash_chain",
        },
        {
            "control_id": "CP-9",
            "control_name": "System Backup",
            "description": "Conduct backups of user-level and system-level information.",
            "evidence_source": "ilm_policy",
        },
        {
            "control_id": "IA-2",
            "control_name": "Identification and Authentication",
            "description": "Uniquely identify and authenticate system users.",
            "evidence_source": "sso_config",
        },
        {
            "control_id": "IA-5",
            "control_name": "Authenticator Management",
            "description": "Manage system authenticators (passwords, tokens, certificates).",
            "evidence_source": "mtls_config",
        },
        {
            "control_id": "IR-4",
            "control_name": "Incident Handling",
            "description": "Handle security incidents consistently and effectively.",
            "evidence_source": "ir_runbooks",
        },
        {
            "control_id": "IR-6",
            "control_name": "Incident Reporting",
            "description": "Report security incidents to designated organizational authorities.",
            "evidence_source": "soar_playbooks",
        },
        {
            "control_id": "SI-2",
            "control_name": "Flaw Remediation",
            "description": "Identify, report, and correct system flaws.",
            "evidence_source": "detection_tuning",
        },
        {
            "control_id": "SI-4",
            "control_name": "System Monitoring",
            "description": "Monitor the system for security anomalies and attacks.",
            "evidence_source": "mitre_coverage",
        },
    ],
}


def get_framework_template(framework: str) -> dict:
    """Get the compliance template for a framework."""
    templates = {
        "soc2": SOC2_TEMPLATE,
        "iso27001": ISO27001_TEMPLATE,
        "nist800-53": NIST800_53_TEMPLATE,
    }
    return templates.get(framework, {
        "name": framework,
        "full_name": framework.upper(),
        "controls": [],
    })


def list_frameworks() -> list[dict]:
    """List all available compliance frameworks."""
    return [
        {"name": t["name"], "full_name": t["full_name"], "control_count": len(t["controls"])}
        for t in [SOC2_TEMPLATE, ISO27001_TEMPLATE, NIST800_53_TEMPLATE]
    ]
