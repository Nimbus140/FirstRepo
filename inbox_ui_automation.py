#!/usr/bin/env python3
"""
Poll an IMAP inbox and trigger a Windows UI automation sequence on matching mail.
"""

from __future__ import annotations

import argparse
import email
import html
import imaplib
import json
import os
import re
import sqlite3
import ssl
import time
from email import policy
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path

from ui_automation_core import run_automation


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Watch an inbox for Daily File-style messages and run a "
            "prototype Windows UI automation sequence."
        )
    )
    parser.add_argument(
        "--config",
        default="ui_trigger_config.json",
        help="Path to JSON config file.",
    )
    parser.add_argument(
        "--poll-seconds",
        type=int,
        default=30,
        help="Seconds between inbox checks.",
    )
    parser.add_argument(
        "--db-path",
        default="ui_triggered_emails.db",
        help="SQLite DB path for processed trigger messages.",
    )
    parser.add_argument(
        "--mailbox",
        default="INBOX",
        help="Mailbox to poll.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run one poll cycle and exit.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Match messages and print actions without clicking or typing.",
    )
    return parser.parse_args()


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


def load_mail_settings() -> tuple[str, str, str, int]:
    email_address = os.getenv("MAIL_ADDRESS", "").strip()
    password = os.getenv("MAIL_PASSWORD", "").strip()
    imap_host = os.getenv("IMAP_HOST", "").strip()
    imap_port_raw = os.getenv("IMAP_PORT", "993").strip()

    missing = []
    if not email_address:
        missing.append("MAIL_ADDRESS")
    if not password:
        missing.append("MAIL_PASSWORD")
    if not imap_host:
        missing.append("IMAP_HOST")
    if missing:
        raise RuntimeError(f"Missing mail settings: {', '.join(missing)}.")

    try:
        imap_port = int(imap_port_raw)
    except ValueError as exc:
        raise RuntimeError(f"Invalid IMAP_PORT: {imap_port_raw!r}") from exc

    return email_address, password, imap_host, imap_port


def load_config(config_path: Path) -> dict:
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    if "automation" not in config or "trigger" not in config:
        raise ValueError("Config must include top-level 'trigger' and 'automation'.")
    return config


def init_db(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS processed_triggers (
            message_id TEXT PRIMARY KEY,
            processed_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    return conn


def is_processed(conn: sqlite3.Connection, message_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM processed_triggers WHERE message_id = ?",
        (message_id,),
    ).fetchone()
    return row is not None


def mark_processed(conn: sqlite3.Connection, message_id: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO processed_triggers (message_id) VALUES (?)",
        (message_id,),
    )
    conn.commit()


def build_search_criteria(trigger: dict) -> list[str]:
    criteria: list[str] = []
    if bool(trigger.get("unseen_only", True)):
        criteria.append("UNSEEN")

    sender = str(trigger.get("sender", "")).strip()
    if sender:
        criteria.append(f'FROM "{sender}"')

    if not criteria:
        criteria.append("ALL")

    return criteria


def strip_html(html_text: str) -> str:
    without_tags = re.sub(r"<[^>]+>", " ", html_text)
    collapsed = re.sub(r"\s+", " ", without_tags)
    return html.unescape(collapsed).strip()


def decode_part(part: EmailMessage) -> str:
    try:
        content = part.get_content()
        if isinstance(content, str):
            return content
    except LookupError:
        pass

    payload = part.get_payload(decode=True) or b""
    charset = part.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="replace")


def extract_message_text(message: EmailMessage) -> tuple[str, str]:
    plain_chunks: list[str] = []
    html_chunks: list[str] = []

    if message.is_multipart():
        for part in message.walk():
            if part.get_content_disposition() == "attachment":
                continue

            content_type = part.get_content_type()
            if content_type == "text/plain":
                plain_chunks.append(decode_part(part))
            elif content_type == "text/html":
                html_chunks.append(strip_html(decode_part(part)))
    else:
        content_type = message.get_content_type()
        if content_type == "text/plain":
            plain_chunks.append(decode_part(message))
        elif content_type == "text/html":
            html_chunks.append(strip_html(decode_part(message)))

    plain_text = "\n".join(chunk.strip() for chunk in plain_chunks if chunk.strip())
    if plain_text:
        return message.get("Subject", ""), plain_text

    html_text = "\n".join(chunk.strip() for chunk in html_chunks if chunk.strip())
    return message.get("Subject", ""), html_text


def normalize_terms(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    raise ValueError(f"Unsupported trigger term value: {value!r}")


def describe_trigger(trigger: dict) -> str:
    parts = []

    sender = str(trigger.get("sender", "")).strip()
    if sender:
        parts.append(f"sender={sender}")

    subject_terms = normalize_terms(trigger.get("subject_contains"))
    if subject_terms:
        parts.append("subject contains " + ", ".join(repr(term) for term in subject_terms))

    body_terms = normalize_terms(trigger.get("body_contains"))
    if body_terms:
        parts.append("body contains " + ", ".join(repr(term) for term in body_terms))

    phrases = normalize_terms(trigger.get("phrases", trigger.get("phrase")))
    if phrases:
        parts.append("combined text contains " + ", ".join(repr(term) for term in phrases))

    if bool(trigger.get("unseen_only", True)):
        parts.append("unseen only")

    return "; ".join(parts) if parts else "no trigger filters configured"


def describe_automation(automation: dict) -> str:
    steps = automation.get("steps", [])
    step_count = len(steps) if isinstance(steps, list) else 0
    app_path = str(automation.get("app_path", "")).strip()
    window_title = str(automation.get("window_title_contains", "")).strip()

    parts = [f"{step_count} configured step(s)"]
    if app_path:
        parts.append("direct app launch enabled")
    else:
        parts.append("manual-style open expected from click steps")
    if window_title:
        parts.append(f"default window focus={window_title!r}")

    return "; ".join(parts)


def message_matches_trigger(message: EmailMessage, trigger: dict) -> bool:
    actual_sender = parseaddr(message.get("From", ""))[1].lower()
    required_sender = str(trigger.get("sender", "")).strip().lower()
    if required_sender and required_sender not in actual_sender:
        return False

    subject, body = extract_message_text(message)
    subject_lower = subject.lower()
    body_lower = body.lower()
    combined_text = f"{subject_lower}\n{body_lower}"

    phrases = normalize_terms(trigger.get("phrases", trigger.get("phrase")))
    subject_terms = normalize_terms(trigger.get("subject_contains"))
    body_terms = normalize_terms(trigger.get("body_contains"))

    if phrases and not any(term.lower() in combined_text for term in phrases):
        return False
    if subject_terms and not all(term.lower() in subject_lower for term in subject_terms):
        return False
    if body_terms and not all(term.lower() in body_lower for term in body_terms):
        return False

    return bool(phrases or subject_terms or body_terms or required_sender)


def process_cycle(
    config: dict,
    email_address: str,
    password: str,
    imap_host: str,
    imap_port: int,
    mailbox: str,
    db_conn: sqlite3.Connection,
    dry_run: bool,
) -> int:
    trigger = config["trigger"]
    ssl_context = ssl.create_default_context()
    matched_count = 0

    with imaplib.IMAP4_SSL(imap_host, imap_port, ssl_context=ssl_context) as imap:
        imap.login(email_address, password)
        status, _ = imap.select(mailbox)
        if status != "OK":
            raise RuntimeError(f"Unable to open mailbox: {mailbox}")

        criteria = build_search_criteria(trigger)
        status, ids_data = imap.search(None, *criteria)
        if status != "OK":
            raise RuntimeError("IMAP search failed.")

        ids = ids_data[0].split()
        for msg_id in ids:
            # Fetch only the Message-ID header first to check dedup before
            # downloading the full body.
            status, hdr_data = imap.fetch(msg_id, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
            if status != "OK" or not hdr_data or hdr_data[0] is None:
                continue

            partial = email.message_from_bytes(hdr_data[0][1])
            message_id = partial.get("Message-ID") or f"imap-{msg_id.decode()}"
            if is_processed(db_conn, message_id):
                continue

            # Full body fetch only for messages not yet seen by this tool.
            status, msg_data = imap.fetch(msg_id, "(BODY.PEEK[])")
            if status != "OK" or not msg_data or msg_data[0] is None:
                continue

            raw_email = msg_data[0][1]
            message = email.message_from_bytes(raw_email, policy=policy.default)

            if not message_matches_trigger(message, trigger):
                # Record as processed so it is not re-fetched on future cycles.
                if not dry_run:
                    mark_processed(db_conn, message_id)
                continue

            matched_count += 1
            sender = parseaddr(message.get("From", ""))[1] or "<unknown>"
            subject = message.get("Subject", "")
            print(f"Trigger matched for {sender}: {subject}")

            run_automation(config["automation"], dry_run=dry_run)

            if not dry_run:
                imap.store(msg_id, "+FLAGS", "(\\Seen)")
                mark_processed(db_conn, message_id)

    return matched_count


def main() -> None:
    script_dir = Path(__file__).resolve().parent
    load_dotenv(script_dir / ".env")
    args = parse_args()

    config_path = Path(args.config).expanduser().resolve()
    config = load_config(config_path)
    metadata = config.get("metadata", {})
    profile_name = str(metadata.get("profile_name", "")).strip()
    email_address, password, imap_host, imap_port = load_mail_settings()
    db_conn = init_db(args.db_path)

    if profile_name:
        print(f"Profile: {profile_name}")
    print(
        f"Watching {args.mailbox!r} on {imap_host} every {args.poll_seconds}s "
        f"using {config_path.name}."
    )
    print(f"Trigger: {describe_trigger(config['trigger'])}")
    print(f"Automation: {describe_automation(config['automation'])}")
    try:
        while True:
            try:
                matched = process_cycle(
                    config=config,
                    email_address=email_address,
                    password=password,
                    imap_host=imap_host,
                    imap_port=imap_port,
                    mailbox=args.mailbox,
                    db_conn=db_conn,
                    dry_run=args.dry_run,
                )
                if matched:
                    print(f"Triggered automation {matched} time(s).")
            except Exception as exc:
                print(f"Cycle error: {exc}")

            if args.once:
                break

            time.sleep(args.poll_seconds)
    finally:
        db_conn.close()


if __name__ == "__main__":
    main()
