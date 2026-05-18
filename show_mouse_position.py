#!/usr/bin/env python3
"""
Print the current mouse position to help capture prototype UI test coordinates.
"""

from __future__ import annotations

import argparse
import time

from ui_automation_core import find_window_by_title, get_cursor_position, get_window_rect


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Print the current mouse position until you stop the script so "
            "you can capture screen or window-relative UI coordinates."
        )
    )
    parser.add_argument(
        "--window-title",
        default="",
        help="Optional window title substring to also print window-relative coordinates.",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.25,
        help="Seconds between updates.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    hwnd = None
    if args.window_title:
        hwnd = find_window_by_title(args.window_title, timeout_seconds=2.0)
        if hwnd is None:
            raise RuntimeError(
                f"Window not found for title match: {args.window_title}"
            )

    try:
        while True:
            x, y = get_cursor_position()
            if hwnd is not None:
                rect = get_window_rect(hwnd)
                relative_x = x - rect.left
                relative_y = y - rect.top
                print(
                    f"screen=({x}, {y}) window=({relative_x}, {relative_y})",
                    end="\r",
                    flush=True,
                )
            else:
                print(f"screen=({x}, {y})", end="\r", flush=True)
            time.sleep(max(args.interval, 0.05))
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
