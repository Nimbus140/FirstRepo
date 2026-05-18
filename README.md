# Daktronics Mail-Triggered Automation

This repository is a Windows prototype for the workflow described in
`workflow.md`:

1. watch for an LC Daily File email
2. trigger a UI automation test sequence
3. validate the outbound SMTP path separately

The current implementation is intentionally focused on proving the mail trigger
and the UI automation mechanics first. It does not yet attempt to fully
download, package, and send back the final report artifacts.

## Current Prototype Status

Implemented now:

- IMAP polling for new messages from `noreply.dailyfile@lc.ca.gov`
- subject/body matching for the Daily File pattern
- a configurable UI test sequence driven by JSON
- manual-style opening behavior using a double-click on a shortcut or icon
- window refocus, clicks, typing, hotkeys, and timed waits
- a separate SMTP relay helper for LC mail delivery testing

Still to finish:

- replace placeholder coordinates with the real Daktronics coordinates
- wire the actual PDF export/download path
- attach generated files and send them back through SMTP as part of one flow

## Workflow Alignment

The sample workflow currently maps to the repo like this:

- Step 1 in `workflow.md`: handled by `inbox_ui_automation.py`
- Step 2 in `workflow.md`: handled by `ui_trigger_config.json`,
  `run_ui_sequence.py`, and `ui_automation_core.py`
- Step 3 in `workflow.md`: currently isolated in `send_lc_smtp_message.py`

That separation is deliberate. The UI portion is being stabilized first so the
mail send-back can be added after the report generation path is reliable.

## Repository Layout

- `workflow.md`: target workflow and current prototype scope
- `inbox_ui_automation.py`: polls IMAP and triggers the configured UI sequence
- `ui_trigger_config.json`: mail trigger rules and step-by-step UI test actions
- `ui_automation_core.py`: low-level Windows mouse, keyboard, and window helpers
- `run_ui_sequence.py`: runs the UI sequence once without polling mail
- `show_mouse_position.py`: captures screen or window-relative coordinates
- `send_lc_smtp_message.py`: sends a plain-text message through the LC SMTP relay
- `run_inbox_ui_automation.bat`: convenience launcher for the inbox watcher
- `.env.example`: local configuration template
- `conversations.md`: source material, including the cited LC SMTP example

## Configuration

Create a local `.env` from `.env.example`, or export the same values in your
shell.

### Inbox Watcher Settings

`inbox_ui_automation.py` reads:

```env
MAIL_ADDRESS="user1@lc.ca.gov"
MAIL_PASSWORD="replace_with_mail_password"
IMAP_HOST="replace_with_imap_host"
IMAP_PORT="993"
```

Required values:

- `MAIL_ADDRESS`
- `MAIL_PASSWORD`
- `IMAP_HOST`

The sample `ui_trigger_config.json` is already pointed at:

- sender: `noreply.dailyfile@lc.ca.gov`
- subject must contain: `Senate`, `Regular Daily File`, `Floor Session File`

### SMTP Relay Settings

`send_lc_smtp_message.py` defaults to the LC relay values cited in
`conversations.md`:

```env
SMTP_HOST="smtp.lc.ca.gov"
SMTP_PORT="25"
SMTP_FROM="ETTAutomated@lc.ca.gov"
SMTP_TO="user1@lc.ca.gov"
```

The cited example does not show SMTP authentication, so the helper script only
logs in when you explicitly provide `SMTP_USERNAME` and `SMTP_PASSWORD`.

## Running The Prototype

### 1. Capture UI Coordinates

Use the coordinate helper while hovering over the controls you want to test:

```bash
python show_mouse_position.py --window-title "Daktronics"
```

Copy the reported coordinates into `ui_trigger_config.json`.

### 2. Test The UI Sequence Locally

Run the current UI sequence once:

```bash
python run_ui_sequence.py --config ui_trigger_config.json
```

Run it without clicking or typing:

```bash
python run_ui_sequence.py --config ui_trigger_config.json --dry-run
```

### 3. Test The Inbox Trigger

Do a mail-trigger dry run first:

```bash
python inbox_ui_automation.py --config ui_trigger_config.json --once --dry-run
```

Then start the watcher:

```bash
python inbox_ui_automation.py --config ui_trigger_config.json --poll-seconds 30
```

Or on Windows:

```bat
run_inbox_ui_automation.bat
```

### 4. Validate The SMTP Path Separately

```bat
python send_lc_smtp_message.py ^
  --subject "Routine automated message" ^
  --body "This message was sent directly to IronPort."
```

## UI Sequence Notes

The current sample config is intentionally set up to look like a manual test
session rather than a direct process launch:

- the automation starts with a screen-based double-click
- the next step refocuses the Daktronics window
- later steps click fields, type a test value, tab through controls, and pause

Supported step types in `automation.steps`:

```json
{ "type": "click", "origin": "window", "x": 120, "y": 85 }
{ "type": "click", "origin": "screen", "x": 120, "y": 220, "count": 2 }
{ "type": "focus_window", "title_contains": "Daktronics" }
{ "type": "type_text", "text": "04/30/2026" }
{ "type": "key", "key": "ENTER" }
{ "type": "hotkey", "keys": ["CTRL", "S"] }
{ "type": "sleep", "seconds": 2 }
```

`origin` can be `screen` or `window`.

## Important Limits

- This is coordinate-based automation, so screen scaling, monitor layout, and
  window position matter.
- The placeholder coordinates in `ui_trigger_config.json` are not portable and
  need to be recaptured on the target machine.
- Test with `run_ui_sequence.py --dry-run` before allowing live inbox events to
  drive mouse and keyboard input.
