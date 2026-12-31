#!/usr/bin/env python3
"""
scripts/python/mitre-coverage-calculator.py

Computes MITRE ATT&CK coverage for the customer's top-20 techniques by joining
the Sigma catalog (sigma/rules/) against the customer's MITRE technique list.
Outputs a coverage report (JSON + Markdown) for the CMM evidence pack and the
weekly SOC report.

Usage:
  python3 mitre-coverage-calculator.py \\
    --sigma-dir sigma/rules/ \\
    --top20-customer techniques-top20.json \\
    --output coverage-report.json

Exit codes:
  0 - coverage >= 60 % (target met)
  1 - coverage < 60 % (target not met)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml

TAG_RE = re.compile(r"attack\.t(\d{4})(?:\.(\d{3}))?")


def parse_mitre_tags(tags: list[str]) -> list[str]:
    """Extract normalized MITRE technique IDs from a Sigma rule's tags list."""
    out = []
    for tag in tags or []:
        m = TAG_RE.match(tag.strip())
        if not m:
            continue
        tech_id = f"T{m.group(1)}"
        if m.group(2):
            tech_id += f".{m.group(2)}"
        out.append(tech_id)
    return out


def load_sigma_catalog(sigma_dir: Path) -> dict[str, dict]:
    """Walk the Sigma rules directory, parse each YAML, return rule_id -> metadata."""
    catalog: dict[str, dict] = {}
    for path in sigma_dir.rglob("*.yml"):
        try:
            with path.open() as f:
                doc = yaml.safe_load(f)
        except yaml.YAMLError as exc:
            print(f"WARN: could not parse {path}: {exc}", file=sys.stderr)
            continue
        if not isinstance(doc, dict):
            continue
        rule_id = doc.get("id", path.stem)
        techs = parse_mitre_tags(doc.get("tags", []))
        tactics = [t.split("attack.", 1)[1] for t in (doc.get("tags") or []) if t.startswith("attack.") and not t.startswith("attack.t")]
        catalog[rule_id] = {
            "title": doc.get("title"),
            "id": rule_id,
            "file": str(path.relative_to(sigma_dir)),
            "techniques": techs,
            "tactics": tactics,
            "level": doc.get("level", "unknown"),
            "status": doc.get("status", "unknown"),
        }
    return catalog


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sigma-dir", type=Path, required=True, help="Sigma rules root directory")
    parser.add_argument("--top20-customer", type=Path, required=True, help="JSON file listing the customer's top-20 MITRE techniques")
    parser.add_argument("--output", type=Path, required=True, help="Output JSON report path")
    args = parser.parse_args()

    catalog = load_sigma_catalog(args.sigma_dir)
    print(f"Loaded {len(catalog)} Sigma rules from {args.sigma_dir}", file=sys.stderr)

    customer_top20 = json.loads(args.top20_customer.read_text())
    if not isinstance(customer_top20, list):
        print("ERROR: top20 file must be a JSON array of technique IDs", file=sys.stderr)
        return 2

    # Build coverage map: technique -> list of rule IDs
    covered_by_technique: dict[str, list[str]] = defaultdict(list)
    for rule_id, meta in catalog.items():
        for tech in meta["techniques"]:
            covered_by_technique[tech].append(rule_id)

    # Compute coverage against customer top-20
    coverage_rows = []
    covered = 0
    for tech in customer_top20:
        rules = covered_by_technique.get(tech, [])
        if rules:
            covered += 1
        coverage_rows.append({
            "technique": tech,
            "covered": bool(rules),
            "rules": rules,
        })

    pct = (covered / len(customer_top20)) * 100.0
    verdict = "PASS" if pct >= 60.0 else "FAIL"

    report = {
        "report_date": str(__import__("datetime").datetime.utcnow()),
        "sigma_dir": str(args.sigma_dir),
        "top20_customer_file": str(args.top20_customer),
        "sigma_rule_count": len(catalog),
        "top20_size": len(customer_top20),
        "covered_count": covered,
        "coverage_pct": round(pct, 1),
        "target_pct": 60.0,
        "verdict": verdict,
        "rows": coverage_rows,
        "uncovered_techniques": [r["technique"] for r in coverage_rows if not r["covered"]],
    }

    args.output.write_text(json.dumps(report, indent=2))
    print(f"Coverage: {covered}/{len(customer_top20)} = {pct:.1f}%  ->  verdict: {verdict}", file=sys.stderr)
    print(f"Report written to {args.output}", file=sys.stderr)
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
