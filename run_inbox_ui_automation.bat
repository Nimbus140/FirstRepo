@echo off
setlocal
cd /d "%~dp0"
echo Starting Daktronics inbox watcher with ui_trigger_config.json
echo Press Ctrl+C to stop.
python inbox_ui_automation.py --config ui_trigger_config.json %*
if errorlevel 1 pause
