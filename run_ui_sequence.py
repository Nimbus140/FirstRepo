#!/usr/bin/env python3
"""
Run the configured prototype UI sequence once without polling email.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ui_automation_core import run_automation


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the configured UI automation test sequence once without "
            "waiting for an email trigger."
        )
    )
    parser.add_argument(
        "--config",
        default="ui_trigger_config.json",
        help="Path to JSON config file.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the steps without launching or clicking.",
    )
    return parser.parse_args()


def load_config(config_path: Path) -> dict:
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def main() -> None:
    args = parse_args()
    config_path = Path(args.config).expanduser().resolve()
    config = load_config(config_path)
    metadata = config.get("metadata", {})
    profile_name = str(metadata.get("profile_name", "")).strip()
    automation = config.get("automation", config)
    if profile_name:
        print(f"Profile: {profile_name}")
    print(
        f"Running automation from {config_path.name}"
        f"{' in dry-run mode' if args.dry_run else ''}."
    )
    run_automation(automation, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
