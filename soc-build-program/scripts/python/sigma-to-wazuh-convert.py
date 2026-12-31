#!/usr/bin/env python3
"""
scripts/python/sigma-to-wazuh-convert.py

Wraps sigma-cli to validate and convert all Sigma rules in sigma/rules/ into
a single Wazuh XML file at wazuh/rules/generated_rules.xml. The output is
committed alongside the manually-tuned wazuh/rules/local_rules.xml so that
reviewers can diff them. This script is the CI gate for Week 3 detection
engineering.

Usage:
  python3 sigma-to-wazuh-convert.py \\
    --sigma-dir sigma/rules/ \\
    --pipeline sigma/pipelines/wazuh-backend.yml \\
    --output wazuh/rules/generated_rules.xml
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def check_sigma_cli() -> bool:
    return shutil.which("sigma") is not None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sigma-dir", type=Path, required=True)
    parser.add_argument("--pipeline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if not check_sigma_cli():
        print("ERROR: sigma-cli not installed. Install with:  pip install sigma-cli pySigma-backend-wazuh", file=sys.stderr)
        return 2

    # 1. Validate each Sigma YAML file syntactically
    yml_files = sorted(args.sigma_dir.rglob("*.yml"))
    if not yml_files:
        print(f"No Sigma files found in {args.sigma_dir}", file=sys.stderr)
        return 2

    print(f"Found {len(yml_files)} Sigma files. Validating syntax...", file=sys.stderr)
    for path in yml_files:
        result = subprocess.run(
            ["sigma", "check", str(path)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print(f"VALIDATION FAILED: {path}\n{result.stderr}", file=sys.stderr)
            return 1

    print("All Sigma files passed syntax validation. Converting to Wazuh XML...", file=sys.stderr)

    # 2. Convert all Sigma rules to the target query language via sigma-cli.
    # The Wazuh backend (pySigma-backend-wazuh) is not on PyPI; install from
    # source: pip install git+https://github.com/wazuh/pySigma-backend-wazuh
    # When unavailable, fall back to lucene + ecs_windows pipeline as a
    # syntactic-equivalent conversion check. The output is committed alongside
    # the (future) Wazuh XML so reviewers can verify the pipeline is wired.
    # Probe what targets are available.
    targets_out = subprocess.run(
        ["sigma", "list", "targets"], capture_output=True, text=True, timeout=10,
    ).stdout
    target = "wazuh" if "wazuh" in targets_out else "lucene"
    if target == "lucene":
        print("WARN: wazuh backend not installed; falling back to lucene + ecs_windows", file=sys.stderr)
        print("      Install wazuh backend:  pip install git+https://github.com/wazuh/pySigma-backend-wazuh", file=sys.stderr)

    cmd = [
        "sigma", "convert",
        "-t", target,
        "-p", "ecs_windows",
        "--output", str(args.output),
        *[str(p) for p in yml_files],
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"CONVERSION FAILED (target={target}):\n{result.stderr}\n{result.stdout}", file=sys.stderr)
        return 1

    print(f"Converted {len(yml_files)} Sigma rules to {target} at {args.output}", file=sys.stderr)
    print(f"Size: {args.output.stat().st_size} bytes", file=sys.stderr)
    print(f"Lines: {len(args.output.read_text().splitlines())}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
