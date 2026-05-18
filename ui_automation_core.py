#!/usr/bin/env python3
"""
Windows UI automation helpers backed by user32 via ctypes.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path


if ctypes.sizeof(ctypes.c_void_p) == ctypes.sizeof(ctypes.c_ulonglong):
    ULONG_PTR = ctypes.c_ulonglong
else:
    ULONG_PTR = ctypes.c_ulong


user32 = ctypes.WinDLL("user32", use_last_error=True)

ENUM_WINDOWS_PROC = ctypes.WINFUNCTYPE(
    wintypes.BOOL,
    wintypes.HWND,
    wintypes.LPARAM,
)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040

SW_RESTORE = 9


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", INPUT_UNION)]


@dataclass(frozen=True)
class WindowRect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top


user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.SetCursorPos.argtypes = [wintypes.INT, wintypes.INT]
user32.SetCursorPos.restype = wintypes.BOOL
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.EnumWindows.argtypes = [ENUM_WINDOWS_PROC, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL


VK_CODES = {
    "ALT": 0x12,
    "BACKSPACE": 0x08,
    "CTRL": 0x11,
    "DELETE": 0x2E,
    "DOWN": 0x28,
    "END": 0x23,
    "ENTER": 0x0D,
    "ESC": 0x1B,
    "F1": 0x70,
    "F2": 0x71,
    "F3": 0x72,
    "F4": 0x73,
    "F5": 0x74,
    "F6": 0x75,
    "F7": 0x76,
    "F8": 0x77,
    "F9": 0x78,
    "F10": 0x79,
    "F11": 0x7A,
    "F12": 0x7B,
    "HOME": 0x24,
    "INSERT": 0x2D,
    "LEFT": 0x25,
    "PAGEDOWN": 0x22,
    "PAGEUP": 0x21,
    "PGDN": 0x22,
    "PGUP": 0x21,
    "RIGHT": 0x27,
    "SHIFT": 0x10,
    "SPACE": 0x20,
    "TAB": 0x09,
    "UP": 0x26,
    "WIN": 0x5B,
}

EXTENDED_KEYS = {
    "DELETE",
    "DOWN",
    "END",
    "HOME",
    "INSERT",
    "LEFT",
    "PAGEDOWN",
    "PAGEUP",
    "PGDN",
    "PGUP",
    "RIGHT",
    "UP",
    "WIN",
}


def ensure_windows() -> None:
    if os.name != "nt":
        raise RuntimeError("This automation only runs on Windows.")


def get_cursor_position() -> tuple[int, int]:
    ensure_windows()
    point = POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        raise ctypes.WinError(ctypes.get_last_error())
    return point.x, point.y


def move_cursor(x: int, y: int) -> None:
    ensure_windows()
    if not user32.SetCursorPos(int(x), int(y)):
        raise ctypes.WinError(ctypes.get_last_error())


def _send_input(input_struct: INPUT) -> None:
    result = user32.SendInput(1, ctypes.byref(input_struct), ctypes.sizeof(INPUT))
    if result != 1:
        raise ctypes.WinError(ctypes.get_last_error())


def _send_vk(vk_code: int, key_up: bool = False, extended: bool = False) -> None:
    flags = 0
    if key_up:
        flags |= KEYEVENTF_KEYUP
    if extended:
        flags |= KEYEVENTF_EXTENDEDKEY

    keyboard = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(
            wVk=vk_code,
            wScan=0,
            dwFlags=flags,
            time=0,
            dwExtraInfo=0,
        ),
    )
    _send_input(keyboard)


def _send_unicode_char(char: str) -> None:
    key_down = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(
            wVk=0,
            wScan=ord(char),
            dwFlags=KEYEVENTF_UNICODE,
            time=0,
            dwExtraInfo=0,
        ),
    )
    key_up = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(
            wVk=0,
            wScan=ord(char),
            dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
            time=0,
            dwExtraInfo=0,
        ),
    )
    _send_input(key_down)
    _send_input(key_up)


def _resolve_vk(key_name: str) -> tuple[int, bool]:
    normalized = key_name.strip().upper()
    if not normalized:
        raise ValueError("Key name cannot be empty.")

    if normalized in VK_CODES:
        return VK_CODES[normalized], normalized in EXTENDED_KEYS

    if len(normalized) == 1:
        return ord(normalized), False

    raise ValueError(f"Unsupported key name: {key_name}")


def press_key(key_name: str, hold_seconds: float = 0.05) -> None:
    vk_code, is_extended = _resolve_vk(key_name)
    _send_vk(vk_code, key_up=False, extended=is_extended)
    time.sleep(max(hold_seconds, 0.0))
    _send_vk(vk_code, key_up=True, extended=is_extended)


def press_hotkey(keys: list[str], hold_seconds: float = 0.05) -> None:
    if not keys:
        raise ValueError("Hotkey sequence cannot be empty.")

    resolved = [_resolve_vk(key) for key in keys]
    for vk_code, is_extended in resolved[:-1]:
        _send_vk(vk_code, key_up=False, extended=is_extended)

    final_vk, final_extended = resolved[-1]
    _send_vk(final_vk, key_up=False, extended=final_extended)
    time.sleep(max(hold_seconds, 0.0))
    _send_vk(final_vk, key_up=True, extended=final_extended)

    for vk_code, is_extended in reversed(resolved[:-1]):
        _send_vk(vk_code, key_up=True, extended=is_extended)


def type_text(text: str, char_delay_seconds: float = 0.03) -> None:
    for char in text:
        _send_unicode_char(char)
        time.sleep(max(char_delay_seconds, 0.0))


def click_mouse(
    x: int,
    y: int,
    button: str = "left",
    count: int = 1,
    click_delay_seconds: float = 0.15,
) -> None:
    ensure_windows()
    move_cursor(x, y)

    normalized = button.strip().lower()
    if normalized == "left":
        down_flag, up_flag = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
    elif normalized == "right":
        down_flag, up_flag = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
    elif normalized == "middle":
        down_flag, up_flag = MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP
    else:
        raise ValueError(f"Unsupported mouse button: {button}")

    for index in range(max(count, 1)):
        user32.mouse_event(down_flag, 0, 0, 0, 0)
        user32.mouse_event(up_flag, 0, 0, 0, 0)
        if index < count - 1:
            time.sleep(max(click_delay_seconds, 0.0))


def launch_app(app_path: str, app_args: list[str] | None = None) -> subprocess.Popen[str]:
    executable = Path(app_path).expanduser()
    if not executable.exists():
        raise FileNotFoundError(f"Application not found: {executable}")

    command = [str(executable)]
    if app_args:
        command.extend(str(arg) for arg in app_args)

    return subprocess.Popen(command, cwd=str(executable.parent))


def _read_window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""

    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, len(buffer))
    return buffer.value


def find_window_by_title(
    title_substring: str,
    timeout_seconds: float = 10.0,
) -> int | None:
    ensure_windows()
    normalized = title_substring.strip().lower()
    if not normalized:
        return None

    deadline = time.time() + max(timeout_seconds, 0.0)

    while True:
        matches: list[int] = []

        def callback(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True

            title = _read_window_title(hwnd)
            if title and normalized in title.lower():
                matches.append(hwnd)
                return False
            return True

        user32.EnumWindows(ENUM_WINDOWS_PROC(callback), 0)
        if matches:
            return matches[0]

        if time.time() >= deadline:
            return None

        time.sleep(0.25)


def focus_window(hwnd: int) -> None:
    ensure_windows()
    user32.ShowWindow(hwnd, SW_RESTORE)
    if not user32.SetForegroundWindow(hwnd):
        raise ctypes.WinError(ctypes.get_last_error())
    time.sleep(0.4)


def get_window_rect(hwnd: int) -> WindowRect:
    ensure_windows()
    rect = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise ctypes.WinError(ctypes.get_last_error())
    return WindowRect(
        left=rect.left,
        top=rect.top,
        right=rect.right,
        bottom=rect.bottom,
    )


def resolve_point(
    x: int,
    y: int,
    origin: str,
    window_rect: WindowRect | None,
) -> tuple[int, int]:
    normalized_origin = origin.strip().lower()
    if normalized_origin == "screen":
        return x, y
    if normalized_origin == "window":
        if window_rect is None:
            raise RuntimeError(
                "Window-relative coordinates require window_title_contains in config."
            )
        return window_rect.left + x, window_rect.top + y
    raise ValueError(f"Unsupported coordinate origin: {origin}")


def _describe_step(step: dict) -> str:
    step_type = str(step.get("type", "")).strip().lower()
    label = str(step.get("label", "")).strip()
    prefix = f"{label}: " if label else ""
    if step_type == "click":
        return prefix + (
            f"click {step.get('button', 'left')} at "
            f"{step.get('origin', 'screen')}({step.get('x')}, {step.get('y')})"
        )
    if step_type == "type_text":
        return prefix + f"type_text {step.get('text', '')!r}"
    if step_type == "key":
        return prefix + f"key {step.get('key', '')}"
    if step_type == "hotkey":
        return prefix + f"hotkey {step.get('keys', [])}"
    if step_type == "sleep":
        return prefix + f"sleep {step.get('seconds', 0)}s"
    if step_type == "focus_window":
        return prefix + f"focus_window {step.get('title_contains', '')!r}"
    return prefix + f"step {step_type}"


def run_automation(automation: dict, dry_run: bool = False) -> None:
    ensure_windows()

    app_path = str(automation.get("app_path", "")).strip()
    app_args = list(automation.get("app_args", []))
    launch_wait_seconds = float(automation.get("launch_wait_seconds", 0))
    window_title = str(automation.get("window_title_contains", "")).strip()
    window_wait_seconds = float(automation.get("window_wait_seconds", 10))
    steps = automation.get("steps", [])

    if not isinstance(steps, list) or not steps:
        raise ValueError("automation.steps must be a non-empty list.")

    if app_path:
        if dry_run:
            print(f"[dry-run] Would launch: {app_path} {app_args}")
        else:
            launched = launch_app(app_path, app_args)
            print(f"Launched app PID {launched.pid}: {app_path}")
            if launch_wait_seconds > 0:
                time.sleep(launch_wait_seconds)

    window_rect: WindowRect | None = None
    if window_title:
        if dry_run:
            print(f"[dry-run] Would focus window containing: {window_title!r}")
        else:
            hwnd = find_window_by_title(
                title_substring=window_title,
                timeout_seconds=window_wait_seconds,
            )
            if hwnd is None:
                raise RuntimeError(f"Window not found for title match: {window_title}")
            focus_window(hwnd)
            window_rect = get_window_rect(hwnd)
            print(
                "Focused window "
                f"{window_title!r} at ({window_rect.left}, {window_rect.top})"
            )

    for index, raw_step in enumerate(steps, start=1):
        if not isinstance(raw_step, dict):
            raise ValueError(f"Step {index} must be an object.")

        step = dict(raw_step)
        step_type = str(step.get("type", "")).strip().lower()
        if not step_type:
            raise ValueError(f"Step {index} is missing a type.")

        if dry_run:
            print(f"[dry-run] Step {index}: {_describe_step(step)}")
            continue

        print(f"Step {index}: {_describe_step(step)}")

        if step_type == "sleep":
            time.sleep(float(step.get("seconds", 0)))
        elif step_type == "focus_window":
            title_contains = str(step.get("title_contains", "")).strip()
            if not title_contains:
                raise ValueError(
                    f"focus_window step {index} requires title_contains."
                )

            hwnd = find_window_by_title(
                title_substring=title_contains,
                timeout_seconds=float(
                    step.get("timeout_seconds", step.get("window_wait_seconds", window_wait_seconds))
                ),
            )
            if hwnd is None:
                raise RuntimeError(
                    f"Window not found for title match: {title_contains}"
                )

            focus_window(hwnd)
            window_rect = get_window_rect(hwnd)
            print(
                "Focused window "
                f"{title_contains!r} at ({window_rect.left}, {window_rect.top})"
            )
        elif step_type == "click":
            target_x, target_y = resolve_point(
                x=int(step["x"]),
                y=int(step["y"]),
                origin=str(step.get("origin", "screen")),
                window_rect=window_rect,
            )
            click_mouse(
                x=target_x,
                y=target_y,
                button=str(step.get("button", "left")),
                count=int(step.get("count", 1)),
                click_delay_seconds=float(step.get("click_delay_seconds", 0.15)),
            )
        elif step_type == "type_text":
            type_text(
                text=str(step.get("text", "")),
                char_delay_seconds=float(step.get("char_delay_seconds", 0.03)),
            )
        elif step_type == "key":
            press_key(
                key_name=str(step["key"]),
                hold_seconds=float(step.get("hold_seconds", 0.05)),
            )
        elif step_type == "hotkey":
            keys = [str(key) for key in step.get("keys", [])]
            press_hotkey(
                keys=keys,
                hold_seconds=float(step.get("hold_seconds", 0.05)),
            )
        else:
            raise ValueError(f"Unsupported step type in step {index}: {step_type}")

        delay_after = float(step.get("delay_after", 0))
        if delay_after > 0:
            time.sleep(delay_after)
