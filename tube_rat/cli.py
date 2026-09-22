from __future__ import annotations

import argparse
import os
import time
from collections.abc import Sequence
from pathlib import Path

from .config import load_config
from .delivery import UrllibJsonClient
from .runner import run_once
from .youtube import UrllibTextClient


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        return int(error.code) if isinstance(error.code, int) else 2

    try:
        settings = load_config(args.config)
    except ValueError as error:
        parser.error(str(error))
        return 2

    feed_client = UrllibTextClient()
    webhook_client = UrllibJsonClient()
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL") or None

    while True:
        try:
            summary = run_once(settings, feed_client, webhook_client, webhook_url)
        except (OSError, ValueError) as error:
            print(f"Tube Rat failed: {error}")
            return 1

        print(
            "Tube Rat: "
            f"checked={summary.channels_checked} seeded={summary.seeded} "
            f"delivered={summary.delivered} pending={summary.pending} "
            f"feed_failures={summary.feed_failures} delivery_failures={summary.delivery_failures}"
        )
        exit_code = 1 if summary.feed_failures or summary.delivery_failures else 0
        if not args.watch:
            return exit_code
        try:
            time.sleep(settings.poll_interval_seconds)
        except KeyboardInterrupt:
            return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Watch public YouTube channel feeds and notify Discord.")
    parser.add_argument("--config", type=Path, default=Path("config.json"), help="Path to the JSON configuration file.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--once", action="store_true", help="Poll once and exit (the default).")
    modes.add_argument("--watch", action="store_true", help="Poll repeatedly using poll_interval_seconds.")
    return parser
