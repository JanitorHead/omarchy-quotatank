#!/usr/bin/env python3
"""Claude Code status line hook: records the subscription limits Claude Code reports to its status line, then runs the
status line the user had before, if any.

Claude Code documents what it sends a status line command (code.claude.com/docs/en/statusline): for a Pro, Max or
Ultra subscription, `rate_limits.five_hour` and `rate_limits.seven_day`, each with `used_percentage` and `resets_at`.
This is how Quotatank reads Claude's limits: it sends no request to Anthropic and never opens Claude Code's
credentials. The user adds this script as Claude Code's `statusLine` command by hand; Quotatank never writes Claude
Code's settings.

    python3 claude-statusline.py [--state-dir DIR] [-- COMMAND ARG...]

Each run reads Claude Code's JSON from stdin, saves the two limits with the account they belong to in
`<state>/claude-status/`, and then, with `-- COMMAND`, becomes that command with the same input, so its output is the
status line and Claude Code's cancel reaches it. Without one it prints nothing. Recording never fails the status line.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import time
from pathlib import Path
from typing import Any

# Nothing may be written beside the scripts: Omarchy reloads every plugin when a file in a plugin's folder changes.
sys.dont_write_bytecode = True

from quotatank_common import CLAUDE_STATUS_FOLDER, atomic_write_json, claude_status_record_name, state_folder  # noqa: E402

SCHEMA_VERSION = 1
MAX_INPUT_BYTES = 4 * 1024 * 1024
MAX_ACCOUNT_FILE_BYTES = 32 * 1024 * 1024
MAX_RECORD_BYTES = 64 * 1024
MAX_EMAIL_CHARS = 254
MAX_ID_CHARS = 64
MAX_VERSION_CHARS = 32
# Claude Code runs its status line after every response; an unchanged record is rewritten at most this often.
REWRITE_SECONDS = 120
# `resets_at` is epoch seconds; anything at or past 2^40 (the year 36812) is not a time.
MAX_EPOCH = 2 ** 40
WINDOWS = ("five_hour", "seven_day")


def parse_arguments(argv: list[str]) -> tuple[Path | None, list[str]]:
    """`--state-dir DIR` and the command after `--`. Anything else is ignored: a status line must not fail on a
    setting it does not understand."""
    command: list[str] = []
    if "--" in argv:
        split = argv.index("--")
        argv, command = argv[:split], argv[split + 1:]
    state_dir = None
    for index, value in enumerate(argv):
        if value == "--state-dir" and index + 1 < len(argv) and argv[index + 1]:
            state_dir = Path(argv[index + 1]).expanduser()
    return state_dir, command


def limit_window(raw: Any) -> dict[str, Any] | None:
    """One `rate_limits` window as `{"used", "resetsAt"}`, or None unless it has both a finite percentage and a
    reset time."""
    if not isinstance(raw, dict):
        return None
    used = raw.get("used_percentage")
    resets_at = raw.get("resets_at")
    if isinstance(used, bool) or not isinstance(used, (int, float)) or used != used or used in (float("inf"), float("-inf")):
        return None
    if isinstance(resets_at, bool) or not isinstance(resets_at, int) or not 0 < resets_at < MAX_EPOCH:
        return None
    return {"used": round(min(100.0, max(0.0, float(used))), 2), "resetsAt": resets_at}


def limit_windows(status: Any) -> dict[str, dict[str, Any]]:
    """The five-hour and weekly windows Claude Code reported; empty when it reported neither."""
    limits = status.get("rate_limits") if isinstance(status, dict) else None
    if not isinstance(limits, dict):
        return {}
    windows = {}
    for name in WINDOWS:
        window = limit_window(limits.get(name))
        if window is not None:
            windows[name] = window
    return windows


def text(value: Any, limit: int) -> str:
    return value if isinstance(value, str) and 0 < len(value) <= limit and value.isprintable() else ""


def config_folder() -> tuple[Path, Path]:
    """Claude Code's config folder and account file, by its own rule: with `CLAUDE_CONFIG_DIR` set, both live
    there; otherwise the folder is `~/.claude` and the account file `~/.claude.json`."""
    override = os.environ.get("CLAUDE_CONFIG_DIR")
    if override:
        folder = Path(override).expanduser()
        return folder, folder / ".claude.json"
    return Path.home() / ".claude", Path.home() / ".claude.json"


def read_bounded_json(path: Path, limit: int, follow: bool = True) -> Any:
    """JSON from a regular file of at most `limit` bytes; anything else (a FIFO, a device) is refused without waiting
    on it. With `follow` false a link is refused too: the record is Quotatank's own file, while Claude Code's account
    file may be a link a dotfiles setup made."""
    flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK | (0 if follow else os.O_NOFOLLOW)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("not a regular file")
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("too large")
    return json.loads(raw)


def signed_in_account(account_file: Path) -> dict[str, str]:
    """The email and account id of the Claude Code sign-in, from its account record (no network)."""
    try:
        data = read_bounded_json(account_file, MAX_ACCOUNT_FILE_BYTES)
    except (OSError, ValueError, RecursionError):
        return {"email": "", "accountUuid": ""}
    account = data.get("oauthAccount") if isinstance(data, dict) else None
    if not isinstance(account, dict):
        return {"email": "", "accountUuid": ""}
    return {"email": text(account.get("emailAddress"), MAX_EMAIL_CHARS), "accountUuid": text(account.get("accountUuid"), MAX_ID_CHARS)}


def record(status: Any, state_dir: Path | None, now: float) -> None:
    """Save what Claude Code reported, unless it reported no limits or the same record is fresh already."""
    windows = limit_windows(status)
    if not windows:
        return
    folder, account_file = config_folder()
    folder_text = os.path.realpath(folder)
    account = signed_in_account(account_file)
    path = (state_dir or state_folder()) / CLAUDE_STATUS_FOLDER / claude_status_record_name(account["email"], folder_text)
    entry = {"schemaVersion": SCHEMA_VERSION, "recordedAt": now, "email": account["email"],
             "accountUuid": account["accountUuid"], "configDir": folder_text,
             "claudeVersion": text(status.get("version"), MAX_VERSION_CHARS), "windows": windows}
    try:
        saved = read_bounded_json(path, MAX_RECORD_BYTES, follow=False)
    except (OSError, ValueError, RecursionError):
        saved = None
    if isinstance(saved, dict) and isinstance(saved.get("recordedAt"), (int, float)) \
            and 0 <= now - saved["recordedAt"] < REWRITE_SECONDS \
            and {key: value for key, value in saved.items() if key != "recordedAt"} \
            == {key: value for key, value in entry.items() if key != "recordedAt"}:
        return
    atomic_write_json(path, entry)


def run_previous(command: list[str], data: bytes) -> None:
    """Become the user's previous status line command, its stdin a memory file holding exactly what Claude Code
    sent. Never returns; a command that cannot start exits 127, as a shell would."""
    try:
        memory = os.memfd_create("claude-status", 0)
        os.write(memory, data)
        os.lseek(memory, 0, os.SEEK_SET)
        os.dup2(memory, 0)
        os.close(memory)
        os.execvp(command[0], command)
    except OSError as exc:
        print(f"claude-statusline: {command[0]}: {exc.strerror or exc}", file=sys.stderr)
        os._exit(127)


def main(argv: list[str]) -> int:
    state_dir, command = parse_arguments(argv)
    try:
        data = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1) if sys.stdin is not None else b""
    except OSError:
        data = b""
    try:
        if len(data) <= MAX_INPUT_BYTES:
            record(json.loads(data), state_dir, time.time())
    except Exception:  # noqa: BLE001 - a status line must never break on what it records.
        pass
    if command:
        sys.stdout.flush()
        run_previous(command, data[:MAX_INPUT_BYTES])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
