#!/usr/bin/env python3.14
"""Operator entry point for the installed-wheel snapshot controls."""

import argparse
import os
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment", type=Path, required=True)
    parser.add_argument("--non-root-config", type=Path, required=True)
    parser.add_argument("--root-config", type=Path, required=True)
    parser.add_argument(
        "--prepare", action="store_true", help="create fixtures without Docker"
    )
    args = parser.parse_args()
    deployment = args.deployment
    if not deployment.is_absolute() or deployment.resolve(strict=True) != deployment:
        parser.error("deployment must be a canonical absolute directory")
    python = deployment / "venv/bin/python"
    if not sys.flags.isolated or Path(sys.executable) != python:
        os.execv(
            python, [str(python), "-I", str(Path(__file__).resolve()), *sys.argv[1:]]
        )
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from host_tests.non_root_snapshot import run

    run(deployment, args.non_root_config, args.root_config, prepare=args.prepare)


if __name__ == "__main__":
    main()
