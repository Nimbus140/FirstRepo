# Workflow

## Target Flow

1. Wait for an email from `noreply.dailyfile@lc.ca.gov` whose subject includes
   `Senate`, `Regular Daily File`, and `Floor Session File`.
2. Trigger a prototype UI automation sequence that behaves like a manual test:
   double-click the app shortcut or icon, focus the opened window, and run a
   few controlled clicks and keystrokes.
3. After the UI path is stable, use SMTP to send the resulting files back out.

## Current State

- Implemented: IMAP polling and mail filtering for the Daily File trigger
- Implemented: configurable UI automation steps for click, type, key, hotkey,
  sleep, and `focus_window`
- Implemented: separate LC SMTP relay helper for outbound mail validation
- In progress: replacing placeholder coordinates with the real Daktronics path
- Next: hook the actual PDF download/export and send-back into one flow
