#!/usr/bin/env python3
"""
Send a plain-text message through the LC SMTP relay.

This mirrors the sample in conversations.md:
  SMTP host: smtp.lc.ca.gov
  SMTP port: 25

It is intended as a separate validation step for the workflow's outbound
delivery path while the UI automation path is still being stabilized.
"""

from __future__ import annotations

import argparse
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

DEFAULT_SMTP_HOST = "smtp.lc.ca.gov"
DEFAULT_SMTP_PORT = 25
DEFAULT_SUBJECT = "Routine automated message"
DEFAULT_BODY = "This message was sent directly to IronPort."


def load_dotenv(dotenv_path: Path) -> None:
    if not dotenv_path.exists():
        return

    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()

        if value and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]

        os.environ.setdefault(key, value)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Send a plain-text message through the LC SMTP relay as a "
            "standalone SMTP validation step."
        )
    )
    parser.add_argument(
        "--host",
        default=os.getenv("SMTP_HOST", DEFAULT_SMTP_HOST).strip() or DEFAULT_SMTP_HOST,
        help="SMTP relay host.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("SMTP_PORT", str(DEFAULT_SMTP_PORT)).strip()),
        help="SMTP relay port.",
    )
    parser.add_argument(
        "--from",
        dest="from_addr",
        default=os.getenv("SMTP_FROM", "").strip(),
        help="From address.",
    )
    parser.add_argument(
        "--to",
        dest="to_addrs",
        action="append",
        help="Recipient address. Repeat for multiple recipients.",
    )
    parser.add_argument(
        "--subject",
        default=os.getenv("SMTP_SUBJECT", DEFAULT_SUBJECT).strip() or DEFAULT_SUBJECT,
        help="Message subject.",
    )
    parser.add_argument(
        "--body",
        default=os.getenv("SMTP_BODY", DEFAULT_BODY).strip() or DEFAULT_BODY,
        help="Message body.",
    )
    parser.add_argument(
        "--username",
        default=os.getenv("SMTP_USERNAME", "").strip(),
        help="Optional SMTP username.",
    )
    parser.add_argument(
        "--password",
        default=os.getenv("SMTP_PASSWORD", "").strip(),
        help="Optional SMTP password.",
    )
    parser.add_argument(
        "--starttls",
        action="store_true",
        default=os.getenv("SMTP_STARTTLS", "").strip().lower()
        in {"1", "true", "yes"},
        help="Enable STARTTLS before sending.",
    )
    return parser.parse_args()


def load_recipients(cli_values: list[str] | None) -> list[str]:
    if cli_values:
        return [value.strip() for value in cli_values if value.strip()]

    env_value = os.getenv("SMTP_TO", "").strip()
    if not env_value:
        return []

    return [value.strip() for value in env_value.split(",") if value.strip()]


def main() -> None:
    script_dir = Path(__file__).resolve().parent
    load_dotenv(script_dir / ".env")
    args = parse_args()

    recipients = load_recipients(args.to_addrs)
    if not args.from_addr:
        raise RuntimeError("Missing from address. Set SMTP_FROM or pass --from.")
    if not recipients:
        raise RuntimeError("Missing recipients. Set SMTP_TO or pass one or more --to.")

    msg = EmailMessage()
    msg["Subject"] = args.subject
    msg["From"] = args.from_addr
    msg["To"] = ", ".join(recipients)
    msg.set_content(args.body)

    with smtplib.SMTP(args.host, args.port, timeout=30) as smtp:
        if args.starttls:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
        if args.username or args.password:
            if not args.username or not args.password:
                raise RuntimeError(
                    "Both SMTP_USERNAME and SMTP_PASSWORD are required for login."
                )
            smtp.login(args.username, args.password)
        smtp.send_message(msg)

    print(
        f"Sent SMTP test message to {', '.join(recipients)} "
        f"via {args.host}:{args.port}."
    )


if __name__ == "__main__":
    main()
