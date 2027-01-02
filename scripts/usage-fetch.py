#!/usr/bin/env python3
"""Fetch AI subscription usage for the Quotatank Omarchy plugin.

The provider CLIs own authentication. This process only reads their existing
credentials, performs read-only usage calls, and emits a provider-neutral JSON
contract. Access tokens are never printed, persisted, or included in errors.
"""

from __future__ import annotations

import argparse
import base64
import calendar
import concurrent.futures
import contextvars
import copy
import ctypes
import functools
import hashlib
import http.client
import ipaddress
import json
import os
import re
import select
import shutil
import signal
import socket
import sqlite3
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator
from xml.etree import ElementTree

# Nothing may be written beside the scripts: Omarchy reloads every plugin when a file in a plugin's folder changes.
sys.dont_write_bytecode = True

from quotatank_common import (
    CLAUDE_STATUS_FOLDER, FOREIGN_LOCAL_SERVER, OMP_PROVIDERS, PLAIN_HTTP_SECRET, SECRET_LOOKUP_SECONDS,
    ForeignLocalServer, atomic_write_json, claude_status_record_name, clean_message, config_folder,
    foreign_local_server, omp_account_id, open_private_directory, open_tcp, move_legacy_folders, opencode_data_root,
    opencode_database_path, read_capped, secret_opener, state_folder,
)
import quotatank_remote

SCHEMA_VERSION = 1
# Every provider the collector can read, in the order the widget lists them by default. Plan
# limits read from a CLI or IDE sign-in come first, then API-key plans and balances.
PROVIDER_ORDER = (
    "claude", "codex", "kimi", "opencode", "antigravity", "gemini", "copilot", "cursor", "grok",
    "kiro", "jetbrains", "nous", "muse",
    "factory", "amp", "kilo", "codebuff", "huggingface",
    "zai", "minimax", "synthetic", "chutes", "ollama", "warp", "zenmux", "clinepass", "alibaba",
    "commandcode", "devpass", "xkiro", "ibmbob", "umans", "neuralwatt", "aixy", "clawrouter",
    "openrouter", "deepseek", "moonshot", "venice", "deepinfra", "vercel", "poe", "atlascloud",
    "hyper", "sailresearch", "sofya", "v0", "manus", "typesafe", "mimo",
)
PROVIDER_NAMES = {
    "claude": "Claude Code",
    "codex": "OpenAI Codex",
    "kimi": "Kimi Code",
    "opencode": "OpenCode Go",
    "antigravity": "Antigravity",
    "gemini": "Gemini CLI",
    "copilot": "GitHub Copilot",
    "cursor": "Cursor",
    "grok": "Grok CLI",
    "kiro": "Kiro",
    "jetbrains": "JetBrains AI",
    "factory": "Droid",
    "amp": "Amp",
    "kilo": "Kilo Code",
    "codebuff": "Codebuff",
    "huggingface": "Hugging Face",
    "zai": "Z.ai Coding Plan",
    "minimax": "MiniMax Coding Plan",
    "synthetic": "Synthetic",
    "chutes": "Chutes",
    "ollama": "Ollama Cloud",
    "warp": "Warp",
    "zenmux": "ZenMux",
    "clinepass": "Cline",
    "openrouter": "OpenRouter",
    "deepseek": "DeepSeek",
    "moonshot": "Moonshot",
    "venice": "Venice",
    "deepinfra": "DeepInfra",
    "vercel": "Vercel AI Gateway",
    "poe": "Poe",
    "nous": "Nous Portal",
    "muse": "Muse Code",
    "alibaba": "Alibaba Coding Plan",
    "commandcode": "Command Code",
    "devpass": "DevPass",
    "xkiro": "xKiro",
    "ibmbob": "IBM Bob",
    "umans": "Umans",
    "neuralwatt": "Neuralwatt",
    "aixy": "Aixy",
    "clawrouter": "ClawRouter",
    "atlascloud": "Atlas Cloud",
    "hyper": "Charm Hyper",
    "sailresearch": "Sail Research",
    "sofya": "Sofya",
    "v0": "v0",
    "manus": "Manus",
    "typesafe": "TypeSafe",
    "mimo": "Xiaomi MiMo",
    # Names CLIProxyAPI reports for accounts it manages.
    "gemini-cli": "Gemini CLI",
    "qwen": "Qwen",
    "github-copilot": "GitHub Copilot",
    "xai": "xAI",
    "openai": "OpenAI",
}
AUTH_COMMANDS = {
    "claude": "claude auth login",
    "codex": "codex login",
    "kimi": "kimi login",
    "opencode": "opencode auth login opencode",
    "antigravity": "agy",
    "gemini": "gemini",
    "copilot": "gh auth login",
    "cursor": "cursor-agent login",
    "grok": "grok login",
    "kiro": "kiro-cli login",
    "factory": "droid",
    "amp": "amp login",
    "kilo": "kilo auth login",
    "codebuff": "codebuff login",
    "huggingface": "hf auth login",
    "nous": "hermes portal",
    "muse": "muse login",
}

# The executable whose presence means a provider's CLI is installed (see installed_providers).
PROVIDER_CLI: dict[str, str] = {
    "claude": "claude", "codex": "codex", "kimi": "kimi", "opencode": "opencode",
    "antigravity": "agy", "gemini": "gemini", "copilot": "gh", "cursor": "cursor-agent",
    "grok": "grok", "kiro": "kiro-cli", "factory": "droid", "amp": "amp", "kilo": "kilo",
    "codebuff": "codebuff", "huggingface": "hf",
    "nous": "hermes", "muse": "muse",
}

# Environment variables that carry a provider's API key, in precedence order. They win over the
# key saved from widget settings, which lives in a private file (see provider_key).
PROVIDER_KEY_ENV: dict[str, tuple[str, ...]] = {
    "openrouter": ("OPENROUTER_API_KEY",),
    "deepseek": ("DEEPSEEK_API_KEY",),
    "factory": ("FACTORY_API_KEY",),
    "amp": ("AMP_API_KEY",),
    "kilo": ("KILO_API_KEY",),
    "codebuff": ("CODEBUFF_API_KEY",),
    "huggingface": ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"),
    "zai": ("Z_AI_API_KEY", "ZAI_API_KEY"),
    "minimax": ("MINIMAX_CODING_API_KEY", "MINIMAX_API_KEY"),
    "synthetic": ("SYNTHETIC_API_KEY",),
    "chutes": ("CHUTES_API_KEY",),
    "ollama": ("OLLAMA_API_KEY",),
    "warp": ("WARP_API_KEY", "WARP_TOKEN"),
    "zenmux": ("ZENMUX_MANAGEMENT_API_KEY",),
    "clinepass": ("CLINE_API_KEY", "CLINEPASS_API_KEY"),
    "moonshot": ("MOONSHOT_API_KEY",),
    "venice": ("VENICE_API_KEY",),
    "deepinfra": ("DEEPINFRA_API_KEY", "DEEPINFRA_TOKEN"),
    "vercel": ("AI_GATEWAY_API_KEY",),
    "poe": ("POE_API_KEY",),
    "alibaba": ("ALIBABA_CODING_PLAN_API_KEY", "ALIBABA_QWEN_API_KEY", "DASHSCOPE_API_KEY",),
    "commandcode": ("COMMAND_CODE_API_KEY",),
    "devpass": ("DEVPASS_API_KEY",),
    "xkiro": ("XKIRO_API_KEY",),
    "ibmbob": ("BOBSHELL_API_KEY",),
    "umans": ("UMANS_AI_CODING_PLAN_API_KEY",),
    "neuralwatt": ("NEURALWATT_API_KEY",),
    "aixy": ("AIXY_API_KEY",),
    "clawrouter": ("CLAWROUTER_API_KEY",),
    "atlascloud": ("ATLASCLOUD_API_KEY",),
    "hyper": ("HYPER_API_KEY",),
    "sailresearch": ("SAIL_API_KEY",),
    "sofya": ("SOFYA_API_KEY",),
    "v0": ("V0_API_KEY",),
    "manus": ("MANUS_API_KEY",),
    "typesafe": ("TYPESAFE_COOKIE",),
    "mimo": ("MIMO_COOKIE",),
}

ONE_DAY = 24 * 60 * 60
FIVE_HOURS = 5 * 60 * 60
SEVEN_DAYS = 7 * 24 * 60 * 60
THIRTY_DAYS = 30 * 24 * 60 * 60
HISTORY_RETENTION_SECONDS = SEVEN_DAYS
HISTORY_MAX_SAMPLES = 10_080  # One sample/minute/provider for seven days.
HISTORY_MAX_ACCOUNT_SERIES = 64  # per provider: accounts listed now first, then the most recently read ones.
HISTORY_SCHEMA_VERSION = 2  # v1 kept one provider-wide series with no window identity; it is discarded.
WINDOW_HEARTBEAT_SECONDS = 30 * 60  # an unchanged window is re-recorded this often, so flat use is not stale.
MAX_LOCAL_JSON_BYTES = 2 * 1024 * 1024
MAX_HTTP_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_REFUSAL_BYTES = 64 * 1024  # a 401/403 body is kept only to tell refusals apart (ProviderFailure.reply)
MAX_CODEX_RPC_LINE_BYTES = 2 * 1024 * 1024
CODEX_RPC_READ_BYTES = 64 * 1024
MAX_CLIPROXY_ACCOUNTS = 32
MAX_CLIPROXY_PROVIDERS = 32
# The providers whose quota CLIProxyAPI can look up without a quota plugin.
CLIPROXY_QUOTA_PROVIDERS = ("codex", "kimi", "antigravity")


class ProviderFailure(Exception):
    """A display-safe provider failure."""

    def __init__(self, kind: str, message: str, http_status: int | None = None):
        super().__init__(message)
        self.kind = kind
        self.message = clean_message(message)
        self.http_status = http_status
        # The JSON object a refusing server sent (401/403 from http_json), for a reader that tells refusals apart.
        # Never shown: only `message` is display-safe.
        self.reply: dict[str, Any] = {}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, max_bytes: int = MAX_LOCAL_JSON_BYTES) -> Any:
    with path.open("rb") as handle:
        raw = handle.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError(f"JSON input exceeds the {max_bytes}-byte limit")
    return json.loads(raw)


def number(value: Any) -> float | None:
    """A finite number from a JSON number or numeric text (a `%` is ignored), or None. An integer too large
    for a float, as a broken or hostile source can send, is None too."""
    if isinstance(value, bool):
        return None
    try:
        if isinstance(value, (int, float)):
            result = float(value)
        elif isinstance(value, str):
            result = float(value.strip().replace("%", ""))
        else:
            return None
    except (OverflowError, ValueError):
        return None
    return result if result == result and result not in (float("inf"), float("-inf")) else None


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def epoch_seconds(value: Any) -> int | None:
    if value is None or value == "":
        return None
    numeric = number(value)
    if numeric is not None:
        if numeric > 10_000_000_000:
            numeric /= 1000
        return int(numeric) if numeric > 0 else None
    if not isinstance(value, str):
        return None
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def base_provider(provider_id: str) -> dict[str, Any]:
    return {
        "id": provider_id,
        "name": PROVIDER_NAMES.get(provider_id, provider_id.replace("-", " ").title()),
        "status": "ok",
        "errorKind": "",
        "message": "",
        "authCommand": AUTH_COMMANDS.get(provider_id, ""),
        "plan": "",
        "account": "",
        "source": "",
        "windows": [],
        "credits": None,
        "notice": "",
        "fetchedAt": now_iso(),
        "history": {"h24": []},
    }


def mark_subscription_ended(result: dict[str, Any]) -> dict[str, Any]:
    """`result` marked as an account whose provider says its subscription is over, in place (backend contract)."""
    result["subscription"] = {"ended": True}
    return result


def error_provider(provider_id: str, kind: str, message: str, http_status: int | None = None) -> dict[str, Any]:
    result = base_provider(provider_id)
    result.update(status="error", errorKind=kind, message=clean_message(message))
    if http_status is not None:
        result["httpStatus"] = http_status
    return result


def failure_provider(provider_id: str, exc: ProviderFailure) -> dict[str, Any]:
    return error_provider(provider_id, exc.kind, exc.message, exc.http_status)


# Each collector registers itself with @provider_fetcher. A keyed collector also accepts the
# private key file saved from widget settings: fetch(timeout, key_file).
FETCHERS: dict[str, Callable[[float], dict[str, Any]]] = {}
KEYED_FETCHERS: dict[str, Callable[[float, Path | None], dict[str, Any]]] = {}
# Cheap local checks (files, environment, running processes; never the network) that say whether
# a provider is set up on this computer. Settings use them to offer providers worth monitoring.
DETECTORS: dict[str, Callable[[], bool]] = {}


def provider_fetcher(provider_id: str, *, keyed: bool = False) -> Callable[[Callable[..., dict[str, Any]]], Callable[..., dict[str, Any]]]:
    def register(fetch: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
        FETCHERS[provider_id] = fetch
        if keyed:
            KEYED_FETCHERS[provider_id] = fetch
        return fetch
    return register


def provider_detector(provider_id: str) -> Callable[[Callable[[], bool]], Callable[[], bool]]:
    def register(detect: Callable[[], bool]) -> Callable[[], bool]:
        DETECTORS[provider_id] = detect
        return detect
    return register


def config_home() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")).expanduser()


def provider_key_path(provider_id: str) -> Path:
    """Where widget settings save a provider's key; `<ID>_API_KEY_FILE` overrides it."""
    override = os.environ.get(provider_id.upper() + "_API_KEY_FILE")
    if override:
        return Path(override).expanduser()
    return config_folder() / (provider_id + ".key")


# Set while an `--extra-key` file is read. That key's file is its only source, so the environment, which belongs
# to the primary key, is skipped. A context variable keeps the flag to the reading thread.
EXTRA_KEY_READ: contextvars.ContextVar[bool] = contextvars.ContextVar("extra_key_read", default=False)


def key_env_names(provider_id: str) -> tuple[str, ...]:
    """The environment variables that may supply a provider's key. None while an --extra-key file is read."""
    if EXTRA_KEY_READ.get():
        return ()
    return PROVIDER_KEY_ENV.get(provider_id, ())


def provider_env_key(provider_id: str) -> str:
    for name in key_env_names(provider_id):
        value = os.environ.get(name)
        if value and value.strip():
            return value.strip()
    return ""


def provider_key(provider_id: str, key_file: Path | None) -> str:
    """The environment wins, then the private file saved from widget settings. Empty when neither exists."""
    value = provider_env_key(provider_id)
    if value:
        return value
    path = key_file or provider_key_path(provider_id)
    if not path.exists() and key_file is None:
        return ""
    return read_private_key(path, PROVIDER_NAMES.get(provider_id, provider_id) + " key")


def detected_providers() -> list[str]:
    """Providers set up on this computer: a registered detector says so, or a key is available."""
    found = []
    for provider_id in PROVIDER_ORDER:
        try:
            detect = DETECTORS.get(provider_id)
            present = bool(detect()) if detect is not None else False
            if not present and provider_id in PROVIDER_KEY_ENV:
                present = bool(provider_env_key(provider_id)) or provider_key_path(provider_id).exists()
        except Exception:
            present = False
        if present:
            found.append(provider_id)
    return found


def installed_providers() -> list[str]:
    """Providers whose command-line tool is on PATH, so the widget can offer that tool's sign-in."""
    path = runtime_environment().get("PATH")
    installed = []
    for provider_id in PROVIDER_ORDER:
        executable = PROVIDER_CLI.get(provider_id)
        if executable and shutil.which(executable, path=path):
            installed.append(provider_id)
    return installed


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Authenticated requests must never forward credentials to a redirect.
        return None


def http_json(url: str, headers: dict[str, str], timeout: float, body: Any = None) -> Any:
    """GET, or POST `body` as JSON when given. Redirects are refused and responses are size-capped."""
    data = None if body is None else json.dumps(body, separators=(",", ":")).encode("utf-8")
    if data is not None and not any(name.lower() == "content-type" for name in headers):
        headers = {**headers, "Content-Type": "application/json"}
    request = urllib.request.Request(url, data=data, headers=headers, method="GET" if data is None else "POST")
    deadline = time.monotonic() + timeout
    try:
        with urllib.request.build_opener(NoRedirects()).open(request, timeout=timeout) as response:
            raw = read_capped(response, MAX_HTTP_RESPONSE_BYTES, deadline)
            if len(raw) > MAX_HTTP_RESPONSE_BYTES:
                raise ProviderFailure(
                    "malformed", "The provider returned unexpectedly large usage data."
                )
    except urllib.error.HTTPError as exc:
        refused = exc.code in (401, 403)
        reply = b""
        try:
            if refused and exc.fp is not None:
                reply = read_capped(exc, MAX_REFUSAL_BYTES, deadline)
        except (TimeoutError, OSError, AttributeError, ValueError):
            pass  # The status alone still classifies the refusal.
        finally:
            exc.close()
        if refused:
            failure = ProviderFailure("expired", "The saved sign-in is no longer accepted.", exc.code)
            if len(reply) <= MAX_REFUSAL_BYTES:
                failure.reply = json_object(reply.decode("utf-8", errors="replace"))
        elif exc.code == 429:
            failure = ProviderFailure("rate_limited", "The provider is rate limiting usage checks.", exc.code)
        else:
            failure = ProviderFailure("http", f"The usage endpoint returned HTTP {exc.code}.", exc.code)
        raise failure from None
    except (TimeoutError, urllib.error.URLError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower():
            raise ProviderFailure("timeout", "The usage request timed out.") from None
        raise ProviderFailure("network", "Could not reach the usage endpoint. Check the connection and TLS certificate.") from None

    try:
        return json.loads(raw)
    except (ValueError, RecursionError):
        raise ProviderFailure("malformed", "The provider returned unreadable usage data.") from None


def make_window(
    window_id: str,
    label: str,
    used: float,
    resets_at: Any = None,
    window_seconds: int | None = None,
    detail: str = "",
) -> dict[str, Any]:
    normalized = clamp(float(used), 0.0, 100.0)
    return {
        "id": window_id,
        "label": label,
        "used": round(normalized, 2),
        "remaining": round(100.0 - normalized, 2),
        "resetsAt": epoch_seconds(resets_at),
        "windowSeconds": window_seconds,
        "detail": clean_message(detail),
    }


# ---------------------------------------------------------------- Claude
# Claude's limits come from what Claude Code reports to its status line (code.claude.com/docs/en/statusline), which
# claude-statusline.py records once the user adds it as Claude Code's `statusLine` command, from omp, and from the
# response headers a CLIProxyAPI server already saw (claude_seen_reading). Anthropic keeps subscription sign-ins to its
# own apps, so Quotatank sends no request to Anthropic and never opens Claude Code's credentials.

CLAUDE_STATUS_HOOK = "claude-statusline.py"
CLAUDE_STATUS_SCHEMA_VERSION = 1
CLAUDE_STATUS_SOURCE = "Claude Code status line"
# A record older than this says what Claude Code last saw, not what the account has now: the reading is stale.
CLAUDE_STATUS_FRESH_SECONDS = 30 * 60
# Claude Code's account file also holds its history per project, which grows large.
MAX_CLAUDE_ACCOUNT_FILE_BYTES = 32 * 1024 * 1024
MAX_CLAUDE_SETTINGS_BYTES = 1024 * 1024
MAX_CLAUDE_STATUS_RECORD_BYTES = 64 * 1024
MAX_CLAUDE_EMAIL_CHARS = 254
MAX_CLAUDE_PLAN_CHARS = 40
MAX_STATUS_LINE_COMMAND_CHARS = 4096
# The status line's own keys Settings keeps when it adds the hook, with the values Claude Code takes.
STATUS_LINE_EXTRA_KEYS = {"padding": int, "refreshInterval": int, "hideVimModeIndicator": bool}
# The status line's two limits as rows: `rate_limits` key, row id, label, length.
CLAUDE_STATUS_WINDOWS = (("five_hour", "session", "5-hour limit", FIVE_HOURS),
                         ("seven_day", "weekly", "Weekly limit", SEVEN_DAYS))
CLAUDE_AUTH_STATUS_SECONDS = 10.0
# The sign-ins whose sessions have subscription limits (`claude auth status` authMethod): a Claude.ai login, or a
# token from `claude setup-token`. API keys and cloud providers have none.
CLAUDE_SUBSCRIPTION_SIGN_INS = ("claude.ai", "oauth_token")


def claude_plan(account: dict[str, Any]) -> str:
    """The plan Claude Code's account record names: its display name ("Claude Max"), else the Max tier of its rate
    limit ("Claude Max 20x"), else nothing."""
    name = clean_message(account.get("planDisplayName"))[:MAX_CLAUDE_PLAN_CHARS].strip()
    if name:
        return name if name.casefold().startswith("claude") else "Claude " + name
    for key in ("organizationRateLimitTier", "userRateLimitTier"):
        match = re.search(r"max_(\d+x)", str(account.get(key) or ""), re.IGNORECASE)
        if match:
            return "Claude Max " + match.group(1)
    return ""


def claude_account_subscription(account: dict[str, Any]) -> dict[str, Any] | None:
    """Claude's own word on the subscription, as Claude Code saved it from Claude's profile: it has ended only on the
    free plan, since a canceled paid plan still runs to the end of its period and no end date is given. None when the
    record names no organization type."""
    organization_type = account.get("organizationType")
    if not isinstance(organization_type, str) or not organization_type:
        return None
    return {"source": "provider", "ended": organization_type == "claude_free"}


# omp names the Claude limits a banked reset clears; these are the rows' names for them. `seven_day_overage_included`
# is the Fable weekly meter (Claude Code labels it "Fable limit").
CLAUDE_LIMIT_NAMES = {"five_hour": "5-hour", "seven_day": "weekly", "seven_day_opus": "Opus weekly",
                      "seven_day_sonnet": "Sonnet weekly", "seven_day_overage_included": "Fable weekly"}
# omp writes its Claude scopes as `anthropic:` ids (claude-reset.ts normalization).
OMP_RESET_SCOPES = {"anthropic:5h": "five_hour", "anthropic:7d": "seven_day", "anthropic:7d:opus": "seven_day_opus",
                    "anthropic:7d:sonnet": "seven_day_sonnet", "anthropic:7d:fable": "seven_day_overage_included"}


def reset_clear_names(clears: list[str]) -> list[str]:
    """The names of the limits a reset clears, as the rows name them ("Fable weekly"). Scopes no row names are
    left out."""
    names: list[str] = []
    for clear in clears:
        name = CLAUDE_LIMIT_NAMES.get(OMP_RESET_SCOPES.get(clear, clear.removeprefix("anthropic:reset:")))
        if name and name not in names:
            names.append(name)
    return names


def reset_later_groups(waiting: list[tuple[int, list[str], float | None]]) -> list[dict[str, Any]]:
    """The resets that wait (`resetCreditsLaterGroups`): one group per set of limits cleared and expiry, the soonest
    expiry first and an unknown one last. Each entry is (resets left, limit names, expiry)."""
    groups: dict[tuple[tuple[str, ...], float | None], dict[str, Any]] = {}
    for count, clears, expires in waiting:
        if count > 0:
            groups.setdefault((tuple(clears), expires), {"count": 0, "clears": clears, "expiresAt": expires})["count"] += count
    return sorted(groups.values(), key=lambda group: (group["expiresAt"] is None, group["expiresAt"] or 0))


def claude_config_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude")).expanduser()


@provider_detector("claude")
def detect_claude() -> bool:
    """A Claude Code sign-in: its account record names one."""
    return claude_signed_in(claude_oauth_account(None))


def claude_account_file(home: Path | None) -> Path:
    """The Claude Code account record for a login, by Claude Code's own rule: `.claude.json` inside the folder
    `CLAUDE_CONFIG_DIR` names, else `~/.claude.json`. The primary login of an Omarchy registry keeps `~/.claude.json`
    whatever this process's environment says; every other login's record sits inside its folder."""
    if home is None:
        return claude_config_dir() / ".claude.json" if os.environ.get("CLAUDE_CONFIG_DIR") else Path.home() / ".claude.json"
    if home == primary_home("claude"):
        return Path.home() / ".claude.json"
    return home / ".claude.json"


def claude_oauth_account(home: Path | None) -> dict[str, Any]:
    """Claude Code's record of a sign-in (`oauthAccount` in its account file): who is signed in and on which plan, as
    Claude Code last fetched them. Empty when there is none. No network."""
    try:
        data = read_json(claude_account_file(home), MAX_CLAUDE_ACCOUNT_FILE_BYTES)
    except (OSError, ValueError, RecursionError):
        return {}
    account = data.get("oauthAccount") if isinstance(data, dict) else None
    return account if isinstance(account, dict) else {}


def claude_email(account: dict[str, Any]) -> str:
    """The sign-in's email, by the rule claude-statusline.py names its records by."""
    email = account.get("emailAddress")
    return email if isinstance(email, str) and 0 < len(email) <= MAX_CLAUDE_EMAIL_CHARS and email.isprintable() else ""


def claude_signed_in(account: dict[str, Any]) -> bool:
    account_id = account.get("accountUuid")
    return claude_email(account) != "" or (isinstance(account_id, str) and account_id != "")


def claude_auth_status(timeout: float, home: Path | None) -> dict[str, Any] | None:
    """Claude Code's own word on its sign-in, from `claude auth status` (documented, JSON, local): `loggedIn`, the
    `authMethod`, and when the stored login ends (`loginExpiresAt`, seconds or None). None when Claude Code is not
    installed, fails, or answers in a way this reader does not know: the account record then decides.

    It runs without a shell, in an empty working folder, for the login's folder. The primary login stays implicit, as
    Omarchy keeps it: an explicit `~/.claude` makes Claude Code look for its account record inside that folder and
    start a new one there. Omarchy's dispatcher is skipped, since it would pick the selected login instead."""
    env = runtime_environment()
    if home is not None and home != primary_home("claude"):
        env["CLAUDE_CONFIG_DIR"] = str(home)
    elif home is not None:
        env.pop("CLAUDE_CONFIG_DIR", None)
    folders = [folder for folder in env.get("PATH", "").split(os.pathsep)
               if "/omarchy/agent-accounts/bin/" not in folder.rstrip("/") + "/"]
    claude = shutil.which("claude", path=os.pathsep.join(folders))
    if not claude:
        return None
    with tempfile.TemporaryDirectory(prefix="quotatank-claude-") as cwd:
        try:
            _code, output, _errors = run_cli([claude, "auth", "status", "--json"],
                                             min(timeout, CLAUDE_AUTH_STATUS_SECONDS), env=env, cwd=cwd)
            status = json.loads(output)
        except (OSError, TimeoutError, ValueError, RecursionError):
            return None
    if not isinstance(status, dict) or not isinstance(status.get("loggedIn"), bool):
        return None
    method = status.get("authMethod")
    return {"loggedIn": status["loggedIn"], "authMethod": method if isinstance(method, str) else "",
            "loginExpiresAt": epoch_seconds(status.get("loginExpiresAt"))}


def claude_status_line(home: Path | None) -> dict[str, Any]:
    """Claude Code's status line setting, for Settings to show and extend: whether `settings.json` exists, the status
    line command ("" without one), whether it runs Quotatank's hook, and the setting's other keys; `reportedAt`, set
    by fetch_claude, is when the account's last record was made. Omarchy links every login's `settings.json` to the
    main one, so all of them share it."""
    path = (claude_config_dir() if home is None else home) / "settings.json"
    setting: dict[str, Any] = {"present": path.is_file(), "command": "", "added": False, "extra": {}, "reportedAt": None}
    try:
        data = read_json(path, MAX_CLAUDE_SETTINGS_BYTES)
    except (OSError, ValueError, RecursionError):
        return setting
    line = data.get("statusLine") if isinstance(data, dict) else None
    if not isinstance(line, dict) or line.get("type") != "command":
        return setting
    command = line.get("command")
    if isinstance(command, str) and 0 < len(command) <= MAX_STATUS_LINE_COMMAND_CHARS:
        setting.update(command=command, added=CLAUDE_STATUS_HOOK in command)
    for key, kind in STATUS_LINE_EXTRA_KEYS.items():
        value = line.get(key)
        if type(value) is kind and (kind is bool or 0 <= value <= 86_400):
            setting["extra"][key] = value
    return setting


def claude_status_record(state_dir: Path | None, email: str, folder: Path) -> dict[str, Any] | None:
    """The last status line record of this sign-in: the account's own (by email) first, else its config folder's,
    unless that one names another account. None without one."""
    root = (state_dir or state_folder()) / CLAUDE_STATUS_FOLDER
    names = [claude_status_record_name(email, "")] if email else []
    names.append(claude_status_record_name("", os.path.realpath(folder)))
    for name in names:
        try:
            data = read_json(root / name, MAX_CLAUDE_STATUS_RECORD_BYTES)
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(data, dict) or data.get("schemaVersion") != CLAUDE_STATUS_SCHEMA_VERSION:
            continue
        recorded_email = data.get("email") if isinstance(data.get("email"), str) else ""
        if email and recorded_email and recorded_email.casefold() != email.casefold():
            continue
        recorded_at = number(data.get("recordedAt"))
        if recorded_at is None or recorded_at <= 0 or not isinstance(data.get("windows"), dict):
            continue
        return data
    return None


def claude_status_windows(record: dict[str, Any], now: float) -> list[dict[str, Any]]:
    """The limits in a status line record. One whose reset has passed since reads 0% used, as a saved reading does."""
    windows = []
    for key, window_id, label, seconds in CLAUDE_STATUS_WINDOWS:
        raw = record["windows"].get(key)
        used = number(raw.get("used")) if isinstance(raw, dict) else None
        resets_at = epoch_seconds(raw.get("resetsAt")) if isinstance(raw, dict) else None
        if used is not None and resets_at is not None:
            windows.append(make_window(window_id, label, 0 if resets_at <= now else used, resets_at, seconds))
    return windows


SUBSCRIPTION_CHECK_SECONDS = 6 * 3600
SUBSCRIPTION_MIN_BUDGET_SECONDS = 2


def subscription_cache_path(provider_id: str, key: str, state_dir: Path | None = None) -> Path:
    return (state_dir or state_folder()) / "subscriptions" / f"{provider_id}-{hashlib.sha256(key.encode()).hexdigest()}.json"


def subscription_as_of(subscription: Any, now: float) -> dict[str, Any] | None:
    """A subscription judged at `now`: an end date that has passed means it has ended."""
    if not isinstance(subscription, dict):
        return None
    ends_at = subscription.get("endsAt")
    if isinstance(ends_at, (int, float)) and ends_at <= now:
        return {**subscription, "ended": True}
    return subscription


def checked_subscription(path: Path, check: Callable[[], dict[str, Any] | None], budget: float) -> dict[str, Any] | None:
    """A provider's subscription as saved at `path` when it was checked less than six hours ago, else the answer of
    `check`, which raises ProviderFailure when the provider cannot be asked, and is saved. A failed check keeps the last
    saved answer and still waits six hours. With less than SUBSCRIPTION_MIN_BUDGET_SECONDS of `budget` the check is
    skipped and nothing is saved, so the next refresh asks again."""
    now = time.time()
    try:
        saved = read_json(path)
    except (OSError, ValueError, RecursionError):
        saved = None
    if not isinstance(saved, dict):
        saved = {}
    checked_at = saved.get("checkedAt")
    if isinstance(checked_at, (int, float)) and 0 <= now - checked_at < SUBSCRIPTION_CHECK_SECONDS:
        return subscription_as_of(saved.get("subscription"), now)
    if budget < SUBSCRIPTION_MIN_BUDGET_SECONDS:
        return subscription_as_of(saved.get("subscription"), now)
    try:
        subscription = check()
    except ProviderFailure:
        subscription = saved.get("subscription")  # A failed check keeps the last answer and still waits six hours.
    try:
        atomic_write_json(path, {"checkedAt": now, "subscription": subscription})
    except OSError:
        pass  # Without a saved copy the next refresh asks the provider again.
    return subscription_as_of(subscription, now)


@provider_fetcher("claude")
def fetch_claude_accounts(timeout: float, state_dir: Path | None = None) -> dict[str, Any]:
    return omarchy_account_result("claude", functools.partial(fetch_claude, state_dir=state_dir), timeout)


def fetch_claude(timeout: float, home: Path | None = None, state_dir: Path | None = None) -> dict[str, Any]:
    """One Claude Code sign-in's limits, from the last status line record of its account. Claude Code says itself
    whether it is signed in (`claude auth status`); nothing here sends a request."""
    provider_id = "claude"
    account = claude_oauth_account(home)
    sign_in = claude_auth_status(timeout, home)
    # Claude Code keeps its account record after signing out, so its own word decides whenever it can answer.
    if (sign_in is not None and not sign_in["loggedIn"]) or (sign_in is None and not claude_signed_in(account)):
        return error_provider(provider_id, "no_credentials", "No Claude Code sign-in was found.")
    email = claude_email(account)
    if sign_in is not None and sign_in["authMethod"] not in CLAUDE_SUBSCRIPTION_SIGN_INS:
        return dict(error_provider(provider_id, "unsupported",
                                   "Claude Code is signed in without a Claude subscription, which has no usage limits."),
                    account=email)
    if sign_in is not None and sign_in["loginExpiresAt"] is not None and sign_in["loginExpiresAt"] <= time.time():
        return dict(error_provider(provider_id, "expired", "Claude Code's sign-in has ended. Sign in again."), account=email)
    status_line = claude_status_line(home)
    record = claude_status_record(state_dir, email, claude_config_dir() if home is None else home)
    if record is None and not status_line["added"]:
        result = error_provider(provider_id, "statusline", "Add Quotatank to Claude Code's status line to read its limits.")
    else:
        result = base_provider(provider_id)
    result.update(plan=claude_plan(account), account=email, source=CLAUDE_STATUS_SOURCE, statusLine=status_line)
    subscription = claude_account_subscription(account)
    if subscription is not None:
        result["subscription"] = subscription
    if record is None:
        if result["status"] == "ok":
            result["notice"] = "No Claude Code session has reported this account's limits yet."
        return result
    now = time.time()
    recorded_at = min(number(record["recordedAt"]) or now, now)
    stamp = datetime.fromtimestamp(recorded_at, timezone.utc).isoformat()
    status_line["reportedAt"] = stamp
    result.update(windows=claude_status_windows(record, now), fetchedAt=stamp)
    # A stale reading sends no notice or history sample, and the bar fades it.
    if now - recorded_at > CLAUDE_STATUS_FRESH_SECONDS:
        result.update(stale=True, readAt=stamp, errorKind="idle")
    if not result["windows"]:
        result["notice"] = "Claude Code reported no usage limits for this account."
    return result


# ---------------------------------------------------------------- Codex


CODEX_PLAN_LABELS = {
    "free": "ChatGPT Free",
    "go": "ChatGPT Go",
    "plus": "ChatGPT Plus",
    "pro": "ChatGPT Pro",
    "prolite": "ChatGPT Pro Lite",
    "team": "ChatGPT Team",
    "business": "ChatGPT Business",
    "self_serve_business_prolite": "ChatGPT Business Pro Lite",
    "self_serve_business_usage_based": "ChatGPT Business",
    "enterprise": "ChatGPT Enterprise",
    "ent26": "ChatGPT Enterprise",
    "enterprise_cbp_automation": "ChatGPT Enterprise",
    "enterprise_cbp_usage_based": "ChatGPT Enterprise",
    "edu": "ChatGPT Edu",
    "edu_plus": "ChatGPT Edu Plus",
    "edu_pro": "ChatGPT Edu Pro",
}


def runtime_environment() -> dict[str, str]:
    env = os.environ.copy()
    home = Path.home()
    extras = (
        home / ".local" / "bin",
        home / ".npm-global" / "bin",
        home / ".local" / "share" / "mise" / "shims",
    )
    existing = env.get("PATH", "")
    env["PATH"] = os.pathsep.join([existing, *(str(path) for path in extras if path.is_dir())])
    return env


class CodexRpcStream:
    """Incrementally read newline-delimited RPC without unbounded readline buffers."""

    def __init__(
        self,
        process: subprocess.Popen[bytes],
        max_line_bytes: int = MAX_CODEX_RPC_LINE_BYTES,
    ) -> None:
        if process.stdin is None or process.stdout is None:
            raise ProviderFailure("rpc", "Codex app-server did not expose its RPC streams.")
        self.process = process
        self.stdin = process.stdin
        self.stdout = process.stdout
        self.max_line_bytes = max_line_bytes
        self.buffer = bytearray()

    def send(self, message: dict[str, Any]) -> None:
        encoded = json.dumps(message, separators=(",", ":")).encode("utf-8") + b"\n"
        self.stdin.write(encoded)
        self.stdin.flush()

    def read_line(self, deadline: float, method: str) -> bytes:
        while True:
            newline = self.buffer.find(b"\n")
            if newline >= 0:
                if newline > self.max_line_bytes:
                    raise ProviderFailure("malformed", "Codex returned oversized RPC data.")
                line = bytes(self.buffer[:newline])
                del self.buffer[: newline + 1]
                return line
            if len(self.buffer) > self.max_line_bytes:
                raise ProviderFailure("malformed", "Codex returned oversized RPC data.")

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProviderFailure("timeout", f"Codex app-server timed out during {method}.")
            ready, _, _ = select.select([self.stdout], [], [], min(0.25, remaining))
            if not ready:
                if self.process.poll() is not None:
                    raise ProviderFailure("rpc", f"Codex app-server stopped during {method}.")
                continue

            read_size = min(
                CODEX_RPC_READ_BYTES,
                self.max_line_bytes + 1 - len(self.buffer),
            )
            chunk = os.read(self.stdout.fileno(), max(1, read_size))
            if not chunk:
                if self.buffer:
                    line = bytes(self.buffer)
                    self.buffer.clear()
                    return line
                raise ProviderFailure("rpc", f"Codex app-server stopped during {method}.")
            self.buffer.extend(chunk)

    def receive(self, request_id: int, method: str, timeout: float) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while True:
            line = self.read_line(deadline, method)
            try:
                message = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if not isinstance(message, dict) or message.get("id") != request_id:
                continue
            if message.get("error"):
                raw_error = message["error"]
                detail = raw_error.get("message") if isinstance(raw_error, dict) else raw_error
                raise ProviderFailure("rpc", f"Codex RPC failed: {detail}")
            return message


def rpc_request(
    stream: CodexRpcStream,
    request_id: int,
    method: str,
    timeout: float,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    stream.send({"id": request_id, "method": method, "params": params or {}})
    return stream.receive(request_id, method, timeout)


def duration_label(minutes: int | None) -> tuple[str, int | None]:
    if not minutes:
        return "Usage limit", None
    seconds = minutes * 60
    if minutes == 10_080:
        return "Weekly limit", seconds
    if minutes % (24 * 60) == 0:
        days = minutes // (24 * 60)
        return f"{days}-day limit", seconds
    if minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours}-hour limit", seconds
    return f"{minutes}-minute limit", seconds


def parse_codex_rate_limits(
    limits_result: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str, str]:
    if not isinstance(limits_result, dict):
        raise ProviderFailure("malformed", "Codex returned an unexpected rate-limit payload.")

    by_limit = limits_result.get("rateLimitsByLimitId")
    snapshots: list[tuple[str, dict[str, Any]]] = []
    if isinstance(by_limit, dict) and by_limit:
        for key in sorted(by_limit):
            value = by_limit[key]
            if isinstance(value, dict):
                snapshots.append((str(key), value))
    else:
        fallback = limits_result.get("rateLimits")
        if isinstance(fallback, dict):
            snapshots.append((str(fallback.get("limitId") or "codex"), fallback))

    windows: list[dict[str, Any]] = []
    credits: dict[str, Any] | None = None
    plan = ""
    reached = ""
    for bucket_id, snapshot in snapshots:
        raw_name = str(snapshot.get("limitName") or "").strip()
        scoped = raw_name or (bucket_id.replace("_", " ").title() if bucket_id not in ("", "codex") else "")
        raw_plan = str(snapshot.get("planType") or "")
        if not plan and raw_plan:
            plan = CODEX_PLAN_LABELS.get(raw_plan, raw_plan.replace("_", " ").title())
        if snapshot.get("rateLimitReachedType") and not reached:
            reached = str(snapshot["rateLimitReachedType"])

        for role in ("primary", "secondary"):
            raw_window = snapshot.get(role)
            if not isinstance(raw_window, dict):
                continue
            used = number(raw_window.get("usedPercent"))
            if used is None:
                continue
            duration_minutes_value = number(raw_window.get("windowDurationMins"))
            duration_minutes = int(duration_minutes_value) if duration_minutes_value is not None else None
            label, seconds = duration_label(duration_minutes)
            if scoped:
                label = f"{scoped} · {label}"
            windows.append(
                make_window(
                    f"{bucket_id}-{role}",
                    label,
                    used,
                    raw_window.get("resetsAt"),
                    seconds,
                )
            )

        individual = snapshot.get("individualLimit")
        if isinstance(individual, dict):
            remaining = number(individual.get("remainingPercent"))
            if remaining is not None:
                label = (scoped + " · " if scoped else "") + "Spend limit"
                used_text = str(individual.get("used") or "")
                limit_text = str(individual.get("limit") or "")
                detail = f"{used_text} used of {limit_text}" if used_text and limit_text else ""
                windows.append(
                    make_window(
                        f"{bucket_id}-spend",
                        label,
                        100 - remaining,
                        individual.get("resetsAt"),
                        None,
                        detail,
                    )
                )

        raw_credits = snapshot.get("credits")
        if credits is None and isinstance(raw_credits, dict):
            balance = number(raw_credits.get("balance"))
            if raw_credits.get("hasCredits") is True or raw_credits.get("unlimited") is True or balance is not None:
                credits = {
                    "label": "Credits",
                    "currency": "",
                    "used": None,
                    "limit": None,
                    "remaining": balance,
                    "total": None,
                    "unlimited": bool(raw_credits.get("unlimited")),
                    "resetCreditsAvailable": None,
                }

    reset_credits = limits_result.get("rateLimitResetCredits")
    if isinstance(reset_credits, dict):
        available = number(reset_credits.get("availableCount"))
        if available is not None and available >= 0 and available.is_integer():
            if credits is None:
                credits = {
                    "label": "Credits",
                    "currency": "",
                    "used": None,
                    "limit": None,
                    "remaining": None,
                    "total": None,
                    "unlimited": False,
                    "resetCreditsAvailable": int(available),
                }
            else:
                credits["resetCreditsAvailable"] = int(available)

    return windows, credits, plan, reached


def codex_home(home: Path | None = None) -> Path:
    """A Codex login's folder: `home` for an Omarchy login, else `$CODEX_HOME` or `~/.codex`."""
    return home if home is not None else Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex")).expanduser()


def codex_signed_in_email(home: Path | None) -> str:
    """The email in a Codex login's saved ID token (no network), so a failed reading still names its account and
    omp's reading of it is not listed as a second account; "" when it names none."""
    try:
        auth = read_json(codex_home(home) / "auth.json")
    except (OSError, ValueError, RecursionError):
        return ""
    tokens = auth.get("tokens") if isinstance(auth, dict) else None
    id_token = tokens.get("id_token") if isinstance(tokens, dict) else None
    email = jwt_claims(id_token).get("email") if isinstance(id_token, str) else None
    return email.strip() if isinstance(email, str) else ""


CODEX_ACCOUNTS_CHECK_URL = "https://chatgpt.com/backend-api/accounts/check/v4-2023-04-27"


def codex_subscription_from_check(answer: Any, account_id: str) -> dict[str, Any]:
    """The subscription Codex's accounts check gives `account_id`: whether it has ended, and when it ends if it is set
    not to renew. A ChatGPT Free account has no subscription to end. Raises ProviderFailure when the answer has no
    entitlement for the account, so the last saved answer stays."""
    accounts = answer.get("accounts") if isinstance(answer, dict) else None
    account = accounts.get(account_id) if isinstance(accounts, dict) else None
    entitlement = account.get("entitlement") if isinstance(account, dict) else None
    if not isinstance(entitlement, dict):
        raise ProviderFailure("malformed", "Codex's accounts check did not describe this account.")
    detail = account.get("account") if isinstance(account.get("account"), dict) else {}
    if detail.get("plan_type") == "free":
        return {"source": "provider", "ended": False}
    last = account.get("last_active_subscription") if isinstance(account.get("last_active_subscription"), dict) else None
    subscription = {"source": "provider", "ended": last is not None and entitlement.get("has_active_subscription") is False}
    if last is None or last.get("will_renew") is not False:
        return subscription
    ends_at = utc_timestamp(entitlement.get("cancels_at")) or utc_timestamp(entitlement.get("expires_at"))
    if ends_at is not None:
        subscription["endsAt"] = ends_at
    return subscription


def codex_subscription(home: Path | None, timeout: float, state_dir: Path | None = None) -> dict[str, Any] | None:
    """Codex's own word on the subscription, from its accounts check with the login's token. At most one call per
    account every six hours; a failed call keeps the last saved answer. None when the login names no token or account,
    so no call is made."""
    try:
        auth = read_json(codex_home(home) / "auth.json")
    except (OSError, ValueError, RecursionError):
        return None
    tokens = auth.get("tokens") if isinstance(auth, dict) else None
    token = tokens.get("access_token") if isinstance(tokens, dict) else None
    account_id = tokens.get("account_id") if isinstance(tokens, dict) else None
    if not isinstance(token, str) or not token or not isinstance(account_id, str) or not account_id:
        return None
    headers = {"Authorization": f"Bearer {token}", "ChatGPT-Account-Id": account_id, "User-Agent": SIGNIN_USER_AGENT}
    return checked_subscription(
        subscription_cache_path("codex", account_id, state_dir),
        lambda: codex_subscription_from_check(http_json(CODEX_ACCOUNTS_CHECK_URL, headers, timeout), account_id),
        timeout,
    )


@provider_detector("codex")
def detect_codex() -> bool:
    return (codex_home() / "auth.json").is_file()


@provider_fetcher("codex")
def fetch_codex_accounts(timeout: float, state_dir: Path | None = None) -> dict[str, Any]:
    return omarchy_account_result("codex", functools.partial(fetch_codex, state_dir=state_dir), timeout)


def fetch_codex(timeout: float, home: Path | None = None, state_dir: Path | None = None) -> dict[str, Any]:
    provider_id = "codex"
    env = runtime_environment()
    if home is not None:
        env["CODEX_HOME"] = str(home)
    codex = shutil.which("codex", path=env.get("PATH"))
    if not codex:
        return error_provider(provider_id, "cli_unavailable", "The Codex CLI was not found in PATH.")

    try:
        process = subprocess.Popen(
            # `never` is accepted by both the older four-state and current
            # two-state Codex approval-policy parsers. Combined with the
            # read-only sandbox, this RPC probe cannot request or perform a
            # workspace mutation.
            [codex, "-s", "read-only", "-a", "never", "app-server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
        )
    except OSError as exc:
        return error_provider(provider_id, "cli_unavailable", f"Could not start Codex: {exc}")

    try:
        rpc = CodexRpcStream(process)
        # Behind a slow connection the account calls run long (account/rateLimits/read
        # measured 6.5 s through a proxy), so each may spend the full timeout rather
        # than a 6 s slice. The three RPCs share two timeouts, which keeps the worst
        # case inside the widget's 35 s process budget instead of being killed with it.
        session_deadline = time.monotonic() + 2 * timeout

        def budget() -> float:
            return max(0.0, min(timeout, session_deadline - time.monotonic()))

        initialize = {"clientInfo": {"name": "quotatank", "version": "2"}}
        rpc_request(rpc, 1, "initialize", budget(), initialize)
        rpc.send({"method": "initialized", "params": {}})

        account_message = rpc_request(rpc, 2, "account/read", budget())
        account_result = account_message.get("result") or {}
        account = account_result.get("account") if isinstance(account_result, dict) else None
        if not isinstance(account, dict):
            return error_provider(provider_id, "no_credentials", "Codex is not signed in.")

        # Rate limits are optional detail: losing them must cost the windows and a
        # notice, not the provider the account and plan it already has.
        try:
            limits_message = rpc_request(rpc, 3, "account/rateLimits/read", budget())
            windows, credits, limits_plan, reached = parse_codex_rate_limits(
                limits_message.get("result") or {})
            limits_error = ""
        except ProviderFailure as exc:
            windows, credits, limits_plan, reached, limits_error = [], None, "", "", exc.message
        raw_plan = str(account.get("planType") or "")
        plan = limits_plan or CODEX_PLAN_LABELS.get(raw_plan, raw_plan.replace("_", " ").title())
        if account.get("type") == "apiKey" and not plan:
            plan = "API key"

        result = base_provider(provider_id)
        result.update(
            plan=plan,
            account=str(account.get("email") or ""),
            source="Codex app-server RPC",
            windows=windows,
            credits=credits,
        )
        if limits_error:
            result["notice"] = clean_message("Rate limits unavailable: " + limits_error)
        elif reached:
            result["notice"] = clean_message(reached.replace("_", " ").capitalize() + ".")
        elif not windows and credits is None:
            result["notice"] = "Codex returned no subscription rate limits."
        subscription = codex_subscription(home, budget(), state_dir)
        if subscription is not None:
            result["subscription"] = subscription
        return result
    except ProviderFailure as exc:
        return dict(failure_provider(provider_id, exc), account=codex_signed_in_email(home))
    except (OSError, BrokenPipeError) as exc:
        return dict(error_provider(provider_id, "rpc", f"Codex app-server stopped unexpectedly: {exc}"),
                    account=codex_signed_in_email(home))
    finally:
        try:
            process.terminate()
            process.wait(timeout=1)
        except Exception:
            try:
                process.kill()
                process.wait(timeout=1)
            except Exception:
                pass


# ---------------------------------------------------------------- Kimi


KIMI_TIME_UNITS = {
    "TIME_UNIT_SECOND": 1,
    "TIME_UNIT_MINUTE": 60,
    "TIME_UNIT_HOUR": 60 * 60,
    "TIME_UNIT_DAY": 24 * 60 * 60,
    "TIME_UNIT_WEEK": SEVEN_DAYS,
}


def kimi_window_seconds(raw: Any) -> int | None:
    if not isinstance(raw, dict):
        return None
    duration = number(raw.get("duration"))
    scale = KIMI_TIME_UNITS.get(str(raw.get("timeUnit") or "").upper())
    return int(duration * scale) if duration is not None and scale else None


def friendly_window_label(seconds: int | None) -> str:
    if seconds == SEVEN_DAYS:
        return "Weekly limit"
    if seconds and seconds % (24 * 60 * 60) == 0:
        return f"{seconds // (24 * 60 * 60)}-day limit"
    if seconds and seconds % (60 * 60) == 0:
        return f"{seconds // (60 * 60)}-hour limit"
    if seconds and seconds % 60 == 0:
        return f"{seconds // 60}-minute limit"
    return "Usage limit"


def kimi_usage_row(raw: Any, row_id: str, seconds: int | None, fallback_label: str) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    used = number(raw.get("used"))
    limit = number(raw.get("limit"))
    remaining = number(raw.get("remaining"))
    if used is None and limit is not None and remaining is not None:
        used = limit - remaining
    elif used is None and limit is not None:
        # The current Kimi parser treats an omitted `used` as a fresh window.
        used = 0
    if used is None or limit is None or limit <= 0:
        return None
    # A known period gets the same name as every other provider's window ("5-hour limit");
    # Kimi's own name is kept only when the period is unknown.
    label = fallback_label if seconds else str(raw.get("name") or raw.get("title") or fallback_label)
    reset = raw.get("resetTime") or raw.get("reset_time") or raw.get("reset_at") or raw.get("resetAt")
    if epoch_seconds(reset) is None:
        reset_in = number(raw.get("reset_in") or raw.get("resetIn") or raw.get("ttl"))
        if reset_in is not None and reset_in > 0:
            reset = time.time() + reset_in
    return make_window(row_id, label, used / limit * 100, reset, seconds)


def parse_kimi_usage(payload: Any) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Kimi returned an unexpected usage payload.")

    windows: list[dict[str, Any]] = []
    summary = kimi_usage_row(payload.get("usage"), "weekly", SEVEN_DAYS, "Weekly limit")
    if summary:
        windows.append(summary)
    limits = payload.get("limits")
    if isinstance(limits, list):
        for index, raw in enumerate(limits):
            if not isinstance(raw, dict):
                continue
            detail = raw.get("detail") if isinstance(raw.get("detail"), dict) else raw
            seconds = kimi_window_seconds(raw.get("window"))
            fallback = friendly_window_label(seconds) if seconds else str(raw.get("name") or friendly_window_label(seconds))
            row = kimi_usage_row(detail, f"limit-{index}", seconds, fallback)
            if row:
                windows.append(row)

    credits = None
    wallet = payload.get("boosterWallet")
    if isinstance(wallet, dict):
        balance = wallet.get("balance")
        if isinstance(balance, dict) and balance.get("type") in (None, "BOOSTER"):
            total_raw = number(balance.get("amount"))
            left_raw = number(balance.get("amountLeft"))
            # Kimi stores balance amounts as fixed-point cents (1e6 units/cent).
            total = total_raw / 100_000_000 if total_raw is not None else None
            remaining = left_raw / 100_000_000 if left_raw is not None else None
            monthly_used = wallet.get("monthlyUsed")
            monthly_limit = wallet.get("monthlyChargeLimit")
            used_cents = number(monthly_used.get("priceInCents")) if isinstance(monthly_used, dict) else None
            limit_cents = number(monthly_limit.get("priceInCents")) if isinstance(monthly_limit, dict) else None
            currency = "USD"
            for money in (monthly_limit, monthly_used):
                if isinstance(money, dict) and money.get("currency"):
                    currency = str(money["currency"]).upper()
                    break
            if any(value is not None for value in (total, remaining, used_cents, limit_cents)):
                limit_enabled = wallet.get("monthlyChargeLimitEnabled") is True
                credits = {
                    "label": "Extra usage",
                    "currency": currency,
                    "used": used_cents / 100 if used_cents is not None else None,
                    "limit": limit_cents / 100 if limit_enabled and limit_cents is not None else None,
                    "remaining": remaining,
                    "total": total,
                    "unlimited": not limit_enabled,
                    "resetCreditsAvailable": None,
                }

    plan = ""
    user = payload.get("user")
    membership = user.get("membership") if isinstance(user, dict) else None
    if isinstance(membership, dict):
        level = str(membership.get("level") or membership.get("name") or "").strip()
        if level:
            plan = "Kimi " + level.replace("LEVEL_", "").replace("_", " ").title()
    return windows, credits, plan


def parse_kimi_profile(payload: Any) -> tuple[str, str]:
    if not isinstance(payload, dict):
        return "", ""
    level = str(payload.get("user_level_name") or "").strip()
    plan = "Kimi " + level if level else ""
    account = str(payload.get("email") or payload.get("username") or payload.get("nickname") or "")
    return plan, account


def kimi_credentials_path() -> Path:
    kimi_home = Path(os.environ.get("KIMI_CODE_HOME") or (Path.home() / ".kimi-code")).expanduser()
    return kimi_home / "credentials" / "kimi-code.json"


KIMI_DEFAULT_BASE_URL = "https://api.kimi.com/coding/v1"
# kimi.ai has its own accounts: one there is not the kimi.com account with the same email. Its readings name it in `site`.
KIMI_AI = "kimi.ai"


def kimi_api_base() -> str:
    """KIMI_CODE_BASE_URL when set, as Kimi Code reads it, else the public API. The sign-in goes there, so
    only an https address without credentials, a query or a fragment is used."""
    base = ((os.environ.get("KIMI_CODE_BASE_URL") or "").strip() or KIMI_DEFAULT_BASE_URL).rstrip("/")
    try:
        parts = urllib.parse.urlsplit(base)
        _ = parts.port  # Raises ValueError for a malformed or out-of-range port.
    except ValueError:
        parts = None
    if (parts is None or parts.scheme != "https" or not parts.hostname or parts.username or parts.password
            or parts.query or parts.fragment):
        raise ProviderFailure(
            "config", "KIMI_CODE_BASE_URL must be an https address; the Kimi Code sign-in is never sent elsewhere."
        )
    return base


@provider_detector("kimi")
def detect_kimi() -> bool:
    return kimi_credentials_path().is_file()


@provider_fetcher("kimi")
def fetch_kimi(timeout: float) -> dict[str, Any]:
    provider_id = "kimi"
    credentials_path = kimi_credentials_path()
    if not credentials_path.is_file():
        return error_provider(provider_id, "no_credentials", "No Kimi Code sign-in was found.")
    try:
        credentials = read_json(credentials_path)
        token = credentials.get("access_token") if isinstance(credentials, dict) else None
        if not isinstance(token, str) or not token:
            raise ValueError("missing access token")
    except (OSError, ValueError, json.JSONDecodeError):
        return error_provider(provider_id, "no_credentials", "Kimi Code credentials could not be read.")

    expires_at = epoch_seconds(credentials.get("expires_at"))
    if expires_at is not None and expires_at <= int(time.time()):
        return error_provider(provider_id, "expired", "The Kimi Code sign-in has expired.")

    headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
    try:
        base_url = kimi_api_base()
        payload = http_json(base_url + "/usages", headers, timeout)
        windows, credits, fallback_plan = parse_kimi_usage(payload)
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)

    plan = fallback_plan
    account = ""
    try:
        profile = http_json(base_url + "/me", headers, timeout)
        profile_plan, account = parse_kimi_profile(profile)
        plan = profile_plan or plan
    except ProviderFailure:
        # Profile metadata is optional; a successful usage response remains useful.
        pass

    result = base_provider(provider_id)
    result.update(
        plan=plan,
        account=account,
        source="Kimi Code usage API",
        windows=windows,
        credits=credits,
    )
    if urllib.parse.urlsplit(base_url).hostname == "api." + KIMI_AI:
        result["site"] = KIMI_AI
    if not windows and credits is None:
        result["notice"] = "Kimi returned no active usage limits."
    return result


# --------------------------------------------------------------- OpenCode
#
# The Go plan meters come from the endpoint the OpenCode ecosystem reads, with a sign-in the
# OpenCode CLI owns and Quotatank never writes back or refreshes. OpenCode 2 keeps sign-ins in the
# `credential` table of its SQLite store, one active account per integration; it imported the
# older auth.json once and no longer writes it. Two integrations reach the Go plan: `opencode`,
# an OpenCode account (a device sign-in that OpenCode refreshes itself, or a service-account key),
# and `opencode-go`, a Go API key. The account goes first because a key expires for good: signing
# in again does not renew it. OpenCode 2.5's picker preselects OpenCode Go, which asks for a new
# key, so the sign-in command names the `opencode` integration. An account request names its
# organization in `x-org-id`, as OpenCode's own (packages/core/src/plugin/provider/opencode.ts).
# The edge in front of opencode.ai answers 403 to Python's default User-Agent, so the probe
# identifies itself.

OPENCODE_DEFAULT_API_BASE = "https://opencode.ai"
OPENCODE_USAGE_PATH = "/zen/go/v1/usage"
OPENCODE_USER_AGENT = "quotatank/2 (+https://github.com/JanitorHead/omarchy-quotatank)"
OPENCODE_WINDOWS = (
    ("rolling", "session", "5-hour limit", FIVE_HOURS),
    ("weekly", "weekly", "Weekly limit", SEVEN_DAYS),
    ("monthly", "monthly", "Monthly limit", THIRTY_DAYS),
)
OPENCODE_INTEGRATIONS = ("opencode", "opencode-go")
# The account OpenCode uses for an integration: the active one, else the newest.
OPENCODE_ACTIVE_CREDENTIAL = (
    "SELECT value FROM credential WHERE integration_id = ? ORDER BY active IS 1 DESC, time_updated DESC LIMIT 1"
)
OPENCODE_SIGN_IN = "Run `opencode auth login opencode` and choose OpenCode account."
OPENCODE_KEY_REJECTED = "OpenCode Go rejected the saved key: it has expired, or its account has no Go plan."
OPENCODE_REJECTED = {
    "console": "OpenCode no longer accepts the OpenCode account sign-in. " + OPENCODE_SIGN_IN,
    "key": OPENCODE_KEY_REJECTED + " Signing in again does not renew a key. " + OPENCODE_SIGN_IN,
}
OPENCODE_CONSOLE_EXPIRED = ("The OpenCode account sign-in has expired. Open OpenCode to renew it, or run "
                            "`opencode auth login opencode` and choose OpenCode account.")
# Both gone at once: the key's rejection shows too, since signing in to the account is then the only way back.
OPENCODE_BOTH_EXPIRED = ("The OpenCode account sign-in has expired, and " + OPENCODE_KEY_REJECTED
                         + " Signing in again does not renew a key. " + OPENCODE_SIGN_IN)


def opencode_saved_login(integration: str, value: Any, now_ms: float) -> dict[str, str] | None:
    """One saved OpenCode credential as a login to try, None when it holds no usable token.

    An expired Console sign-in comes back with an empty token: OpenCode renews it the next time it runs."""
    saved = json_object(sqlite_text(value)) if not isinstance(value, dict) else value
    if saved.get("type") == "oauth":
        token = saved.get("access")
        if not isinstance(token, str) or not token.strip():
            return None
        metadata = saved.get("metadata") if isinstance(saved.get("metadata"), dict) else {}
        org, email = metadata.get("orgID"), metadata.get("email")
        expires = number(saved.get("expires"))
        return {
            "kind": "console",
            "token": "" if expires is not None and expires <= now_ms else token.strip(),
            "org": org if isinstance(org, str) else "",
            "account": email if isinstance(email, str) else "",
        }
    key = saved.get("key")
    if not isinstance(key, str) or not key.strip():
        return None
    return {"kind": "console" if integration == "opencode" else "key", "token": key.strip(), "org": "", "account": ""}


def opencode_logins() -> list[dict[str, str]]:
    """The sign-ins to try, in order: an environment key alone, else OpenCode's saved Console sign-in,
    its Go key, and the Go key in the auth.json that OpenCode 1 wrote."""
    for name in ("OPENCODE_GO_API_KEY", "OPENCODE_API_KEY"):
        value = os.environ.get(name)
        if value and value.strip():
            return [{"kind": "key", "token": value.strip(), "org": "", "account": ""}]
    now_ms = time.time() * 1000
    saved: list[tuple[str, Any]] = []
    database = opencode_database_path()
    if database.is_file():
        try:
            rows = read_sqlite(database, *((OPENCODE_ACTIVE_CREDENTIAL, (name,)) for name in OPENCODE_INTEGRATIONS))
            saved.extend(zip(OPENCODE_INTEGRATIONS, rows))
        except sqlite3.Error:
            pass  # An OpenCode 1 store has no credential table.
    try:
        legacy = read_json(opencode_data_root() / "auth.json")
        saved.append(("opencode-go", legacy.get("opencode-go") if isinstance(legacy, dict) else None))
    except (OSError, ValueError, RecursionError):
        pass
    logins: list[dict[str, str]] = []
    for integration, value in saved:
        login = opencode_saved_login(integration, value, now_ms) if value else None
        if login and not any(login["token"] and login["token"] == known["token"] for known in logins):
            logins.append(login)
    return logins


def opencode_api_base() -> str:
    base = (os.environ.get("OPENCODE_API_BASE_URL") or OPENCODE_DEFAULT_API_BASE).strip().rstrip("/")
    if urllib.parse.urlsplit(base).scheme != "https":
        raise ProviderFailure(
            "config", "OpenCode's API base must use https; the key is never sent over plain HTTP."
        )
    return base


def parse_opencode_usage(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "OpenCode returned an unexpected usage payload.")
    usage = payload.get("usage")
    if not isinstance(usage, dict):
        raise ProviderFailure("malformed", "OpenCode returned no plan windows.")

    windows: list[dict[str, Any]] = []
    for key, window_id, label, seconds in OPENCODE_WINDOWS:
        bucket = usage.get(key)
        if not isinstance(bucket, dict):
            continue
        # `percent` is the share of the window already used; a window that has
        # just rolled over reports 0, so a missing value stays missing.
        used = number(bucket.get("percent"))
        if used is None or used < 0:
            continue
        windows.append(
            make_window(
                window_id,
                label,
                used,
                bucket.get("resetsAt") or bucket.get("resets_at"),
                seconds,
            )
        )
    if not windows:
        raise ProviderFailure("malformed", "OpenCode returned no plan windows.")
    return windows


def opencode_go_ended(failure: ProviderFailure) -> bool:
    """Whether OpenCode refused the read because the workspace's Go subscription is over (a 403
    `EntitlementError` whose metadata says `reason: "ended"` for `product: "go"`), not the sign-in."""
    error, metadata = failure.reply.get("error"), failure.reply.get("metadata")
    return (isinstance(error, dict) and error.get("type") == "EntitlementError" and isinstance(metadata, dict)
            and metadata.get("reason") == "ended" and metadata.get("product") == "go")


@provider_detector("opencode")
def detect_opencode() -> bool:
    return bool(opencode_logins())


@provider_fetcher("opencode")
def fetch_opencode(timeout: float) -> dict[str, Any]:
    provider_id = "opencode"
    logins = opencode_logins()
    usable = [login for login in logins if login["token"]]
    console_expired = len(usable) < len(logins)
    if not usable:
        if console_expired:
            return error_provider(provider_id, "expired", OPENCODE_CONSOLE_EXPIRED)
        return error_provider(provider_id, "no_credentials", "No OpenCode Go sign-in was found. " + OPENCODE_SIGN_IN)
    deadline = time.monotonic() + timeout
    rejected: list[str] = []
    ended: dict[str, str] | None = None
    try:
        url = opencode_api_base() + OPENCODE_USAGE_PATH
        for login in usable:
            headers = {
                "Authorization": "Bearer " + login["token"],
                "Accept": "application/json",
                "User-Agent": OPENCODE_USER_AGENT,
            }
            if login["org"]:
                headers["x-org-id"] = login["org"]
            try:
                payload = http_json(url, headers, time_left(deadline))
            except ProviderFailure as exc:
                if exc.kind != "expired":
                    raise
                # The next saved sign-in may still be accepted, or reach a workspace whose plan is live.
                if opencode_go_ended(exc):
                    ended = ended or login
                else:
                    rejected.append(login["kind"])
                continue
            result = base_provider(provider_id)
            result.update(
                plan="OpenCode Go",
                account=login["account"],
                source="OpenCode Go usage API",
                windows=parse_opencode_usage(payload),
            )
            return result
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    if ended:
        result = base_provider(provider_id)
        result.update(plan="OpenCode Go", account=ended["account"], source="OpenCode Go usage API")
        return mark_subscription_ended(result)
    if console_expired:
        message = OPENCODE_BOTH_EXPIRED if "key" in rejected else OPENCODE_CONSOLE_EXPIRED
    else:
        message = OPENCODE_REJECTED[rejected[0]]
    return error_provider(provider_id, "expired", message)


# --------------------------------------------------------------- Sign-in helpers
#
# The collectors from here to OpenRouter read sign-ins that other tools own: CLI login files,
# IDE state databases, and running language servers. Every read is size-bounded and read-only;
# nothing is refreshed and saved (Gemini refreshes in memory only), and no token reaches a
# message.

MAX_LOCAL_TEXT_BYTES = 64 * 1024
MAX_CLI_OUTPUT_BYTES = 1024 * 1024
# The edges in front of several of these APIs refuse Python's default User-Agent.
SIGNIN_USER_AGENT = OPENCODE_USER_AGENT


def time_left(deadline: float) -> float:
    """Seconds left before `deadline`: collectors that make several calls share one budget."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ProviderFailure("timeout", "The usage request timed out.")
    return remaining


def utc_timestamp(value: Any) -> int | None:
    """Epoch seconds from an epoch number or ISO-8601 text; text without an offset is UTC.

    `epoch_seconds` reads naive text on the local clock, but these providers send UTC without
    saying so (date-only resets, older agy builds). Fractions finer than microseconds are cut."""
    if not isinstance(value, str) or number(value) is not None:
        return epoch_seconds(value)
    text = re.sub(r"\.(\d+)", lambda match: "." + (match.group(1) + "00000")[:6], value.strip())
    try:
        parsed = datetime.fromisoformat(re.sub(r"[Zz]$", "+00:00", text))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    stamp = int(parsed.timestamp())
    return stamp if stamp > 0 else None


def first_number(mapping: dict[str, Any], *keys: str) -> float | None:
    """The first of `keys` that holds a number."""
    return next((value for key in keys if (value := number(mapping.get(key))) is not None), None)


def unknown_window(window_id: str, label: str, resets_at: Any = None,
                   window_seconds: int | None = None, detail: str = "") -> dict[str, Any]:
    """A limit the provider names but does not measure: listed, never shown as a percentage."""
    window = make_window(window_id, label, 0, resets_at, window_seconds, detail)
    window.update(used=None, remaining=None)
    return window


def read_text(path: Path, max_bytes: int = MAX_LOCAL_TEXT_BYTES) -> str:
    """A small text file another tool owns, size-bounded like `read_json`."""
    with path.open("rb") as handle:
        raw = handle.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError(f"Text input exceeds the {max_bytes}-byte limit")
    return raw.decode("utf-8")


def data_home() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")).expanduser()


def cache_home() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")).expanduser()


def read_sqlite(path: Path, *queries: tuple[str, tuple[Any, ...]]) -> list[Any]:
    """The first column of each query's first row in another app's SQLite store.

    It is opened read-only (`mode=ro`; never `immutable`, since the app may be writing) with a
    short busy timeout, so a poll can neither change the store nor keep it locked."""
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.25)
    try:
        values = []
        for query, parameters in queries:
            row = connection.execute(query, parameters).fetchone()
            values.append(row[0] if row else None)
        return values
    finally:
        connection.close()


def sqlite_text(value: Any) -> str:
    """A stored string: TEXT, or a UTF-8 or UTF-16LE BLOB as VS Code-style state databases keep them."""
    if isinstance(value, bytes):
        utf16 = len(value) % 2 == 0 and value[1::2].count(0) == len(value) // 2
        value = value.decode("utf-16-le" if utf16 else "utf-8", "ignore")
    return value.strip() if isinstance(value, str) else ""


def json_object(text: str) -> dict[str, Any]:
    try:
        parsed = json.loads(text) if text else None
    except (ValueError, RecursionError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def jwt_claims(token: str) -> dict[str, Any]:
    """A JWT's payload, unverified: read only to name the account and to spot expiry before a call."""
    parts = token.split(".")
    if len(parts) < 2:
        return {}
    try:
        payload = base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)).decode("utf-8")
    except ValueError:
        return {}
    return json_object(payload)


def key_or_cli_token(provider_id: str, key_file: Path | None,
                     cli_token: Callable[[], str]) -> tuple[str, str]:
    """The environment or saved key, else the token the provider's own CLI keeps, with its origin
    ("key" or "cli"); ("", "") when neither exists."""
    token = provider_key(provider_id, key_file)
    if token:
        return token, "key"
    token = cli_token()
    return (token, "cli") if token else ("", "")


# The process group of every CLI running now. Each CLI runs in a session of its own, out of reach of a signal
# aimed at this process; Quickshell stops a helper with SIGTERM to the helper alone, so stop_on_signals ends
# them first. SPAWN_LOCK is held while one starts, so a signal handler finds each started CLI registered.
RUNNING_GROUPS: set[int] = set()
SPAWN_LOCK = threading.Lock()
PR_SET_PDEATHSIG = 1
try:
    PRCTL = ctypes.CDLL(None, use_errno=True).prctl
except (OSError, AttributeError):  # No Linux prctl: a CLI is ended by stop_on_signals alone.
    PRCTL = None


def end_with_parent(parent: int) -> None:
    """Runs in a CLI's process between fork and exec, so it stays trivial: the kernel kills the CLI when this
    process dies, even of SIGKILL, which no handler sees (Quickshell's Process sends it when the shell
    reloads). A CLI whose parent is already gone stops at once."""
    if PRCTL is not None:
        PRCTL(PR_SET_PDEATHSIG, int(signal.SIGKILL))
    if os.getppid() != parent:
        os._exit(1)


def end_running_clis() -> None:
    """Kill every CLI still running, with everything in its process group."""
    for group in list(RUNNING_GROUPS):
        try:
            os.killpg(group, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


def stop_on_signals() -> None:
    """Make SIGTERM, SIGHUP and SIGINT end the running CLIs before this process exits (128 + the signal)."""
    def stop(signum: int, _frame: Any) -> None:
        SPAWN_LOCK.acquire(timeout=2)  # A CLI starting now gets registered; none starts afterwards.
        end_running_clis()
        os._exit(128 + signum)

    for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(signum, stop)


def stop_process_group(process: subprocess.Popen[bytes]) -> None:
    """End everything a CLI started: TERM, a short grace period, then KILL for what remains."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except (ProcessLookupError, PermissionError):
            break
        grace = time.monotonic() + 1
        while time.monotonic() < grace:
            process.poll()  # A reaped leader lets an emptied group read as gone.
            try:
                os.killpg(process.pid, 0)
            except (ProcessLookupError, PermissionError):
                return
            time.sleep(0.05)
    process.poll()


def run_cli(argv: list[str], timeout: float, *, env: dict[str, str] | None = None,
            cwd: str | None = None, max_bytes: int = MAX_CLI_OUTPUT_BYTES) -> tuple[int, bytes, bytes]:
    """Run a CLI without a shell or stdin and return (exit code, stdout, stderr).

    It gets its own process group, stopped afterwards: CLIs such as agy start helpers (a language
    server) that would otherwise outlive the poll. The group is also ended when this process is
    (stop_on_signals, end_with_parent). Raises TimeoutError at the deadline, ValueError when a stream
    outgrows `max_bytes`, and OSError when the CLI cannot start."""
    with SPAWN_LOCK:
        process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env=env, cwd=cwd, start_new_session=True,
                                   preexec_fn=functools.partial(end_with_parent, os.getpid()))
        RUNNING_GROUPS.add(process.pid)
    deadline = time.monotonic() + timeout
    output = {process.stdout: bytearray(), process.stderr: bytearray()}
    pending = list(output)
    try:
        while pending:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            ready, _, _ = select.select(pending, [], [], min(0.25, remaining))
            for stream in ready:
                chunk = os.read(stream.fileno(), 65536)
                if not chunk:
                    pending.remove(stream)
                elif len(output[stream]) + len(chunk) > max_bytes:
                    raise ValueError("CLI output exceeds the size limit")
                else:
                    output[stream].extend(chunk)
        code = process.wait(timeout=max(0.0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        raise TimeoutError from None
    finally:
        stop_process_group(process)
        RUNNING_GROUPS.discard(process.pid)
        for stream in output:
            stream.close()
    return code, bytes(output[process.stdout]), bytes(output[process.stderr])


# --------------------------------------------------------------- Antigravity
#
# The quota comes from Antigravity's own processes, never from a token Quotatank holds. First the
# language server of the running app or IDE: it accepts local calls that carry the CSRF token it
# was started with (in its command line, which the same user can read). Then `agy -p /usage`,
# which answers from agy's own sign-in. Google's FAQ forbids third-party software from using an
# Antigravity login; both paths only ask Antigravity for the numbers it already shows its user.

PROC_ROOT = Path("/proc")
ANTIGRAVITY_RPC_PATH = "/exa.language_server_pb.LanguageServerService/"
ANTIGRAVITY_STATUS_REQUEST = {"metadata": {"ideName": "antigravity", "extensionName": "antigravity",
                                           "ideVersion": "unknown", "locale": "en"}}
ANTIGRAVITY_SERVER_BINARY = re.compile(r"language[_-]server(?:[_-][a-z0-9]+)*(?:\.exe)?", re.IGNORECASE)
ANTIGRAVITY_IDE_MARKERS = ("--app_data_dir antigravity-ide", "--app_data_dir=antigravity-ide",
                           "/extensions/antigravity/bin/language_server")
ANTIGRAVITY_SESSION_ALIASES = frozenset({"session", "5h", "5-hour", "five hour", "five-hour"})
ANTIGRAVITY_CADENCES = {"session": ("5-hour limit", FIVE_HOURS), "weekly": ("Weekly limit", SEVEN_DAYS),
                        "daily": ("Daily limit", ONE_DAY)}
ANTIGRAVITY_GROUP_ORDER = {"Gemini": 0, "Claude/GPT": 1}
MAX_ANTIGRAVITY_SERVERS = 4
MAX_ANTIGRAVITY_PORTS = 8
MAX_PROC_READ_BYTES = 1024 * 1024
ANTIGRAVITY_ATTEMPT_SECONDS = 2.0
AGY_MIN_VERSION = (1, 1, 11)
AGY_MIN_SECONDS = 3.0
# A failed `agy -p` run is classified from its stderr (CodexBar AntigravityCLIPrintFailure.swift,
# AntigravityCLISession.swift L32-53). The text itself never reaches a message: it can hold
# profile URLs, proxy details, and paths.
AGY_SIGNED_OUT = re.compile(r"select\s+login\s+method|not\s+logged\s+into\s+antigravity|keyring\s*auth\s*:\s*timed\s+out"
                            r"|not\s+(?:logged|signed)\s+in|unauthenticated|(?:authentication|login)\s+required"
                            r"|please\s+(?:log|sign)\s+in", re.IGNORECASE)
AGY_INELIGIBLE = re.compile(r"eligibility\s+check\s+failed|not\s+eligible|does\s+not\s+support\s+google\s+tos"
                            r"|unsupported\s+(?:country|region)", re.IGNORECASE)
AGY_NETWORK = re.compile(r"\b(?:eof|timed\s+out|timeout|deadline\s+exceeded|no\s+such\s+host|dns|connection\s+refused"
                         r"|connection\s+reset|unreachable|proxy|certificate|tls|ssl)\b", re.IGNORECASE)


def antigravity_code_ok(code: Any) -> bool:
    """Antigravity reports some failures in the body, as a `code` other than 0, "ok", or "success"."""
    return code is None or str(code).strip().lower() in ("0", "ok", "success")


def antigravity_cadence(bucket: dict[str, Any]) -> str:
    """"session", "weekly", "daily", or "" for a quota bucket: from its `window` when given, else
    from its id and name (CodexBar AntigravityStatusProbe.swift L356-404)."""
    explicit = str(bucket.get("window") or "").strip()
    values = [explicit] if explicit else [bucket.get("bucketId") or bucket.get("id"),
                                          bucket.get("displayName") or bucket.get("name")]
    candidates: set[str] = set()
    for raw in values:
        value = str(raw or "").strip().lower().replace("_", "-")
        for variant in filter(None, (value, value[:-len(" limit")] if value.endswith(" limit") else "")):
            candidates.add(variant)
            candidates.update(alias for alias in (*ANTIGRAVITY_SESSION_ALIASES, "weekly", "daily")
                              if variant.endswith("-" + alias))
    if candidates & ANTIGRAVITY_SESSION_ALIASES:
        return "session"
    return "weekly" if "weekly" in candidates else "daily" if "daily" in candidates else ""


def antigravity_fraction(bucket: dict[str, Any]) -> float | None:
    """A bucket's remaining fraction in any shape Antigravity sends; None when it has none."""
    value = bucket.get("remainingFraction", bucket.get("remaining_fraction"))
    remaining = bucket.get("remaining")
    if value is None and isinstance(remaining, dict):
        value = remaining.get("remainingFraction")
        if value is None and remaining.get("case") == "remainingFraction":
            value = remaining.get("value")
    return number(value)


def antigravity_group_title(group: dict[str, Any]) -> str:
    name = clean_message(group.get("displayName") or group.get("display_name") or group.get("name") or "")
    lowered = name.lower()
    if "gemini" in lowered:
        return "Gemini"
    if "claude" in lowered or "gpt" in lowered:
        return "Claude/GPT"
    return name or "Models"


def require_measured(windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not any(window["used"] is not None for window in windows):
        raise ProviderFailure("malformed", "Antigravity reported no measured quota.")
    return windows


def antigravity_identity(payload: dict[str, Any]) -> tuple[str, str]:
    """(plan, account) from GetUserStatus. The tier name comes first: planInfo says Pro for Ultra."""
    status = payload.get("userStatus")
    if not isinstance(status, dict):
        raise ProviderFailure("malformed", "Antigravity returned no account status.")
    tier = status.get("userTier") if isinstance(status.get("userTier"), dict) else {}
    plan_status = status.get("planStatus") if isinstance(status.get("planStatus"), dict) else {}
    info = plan_status.get("planInfo") if isinstance(plan_status.get("planInfo"), dict) else {}
    names = [tier.get("name"), *(info.get(key) for key in ("planDisplayName", "displayName", "productName",
                                                            "planName", "planShortName"))]
    plan = next((clean_message(name) for name in names if isinstance(name, str) and name.strip()), "")
    email = status.get("email")
    return plan, clean_message(email) if isinstance(email, str) else ""


def antigravity_pool(text: str) -> str:
    if "claude" in text or "gpt" in text or "openai" in text:
        return "claude-gpt"
    if "gemini" in text and ("pro" in text or "flash" in text):
        return "gemini"
    return ""


def antigravity_model_windows(configs: Any) -> list[dict[str, Any]]:
    """Per-model quotas (IDE language servers have no summary) as one window per pool: its most
    constrained text model, the earlier reset on ties. Lite, autocomplete, and image models draw
    on other allowances. The rows carry no period, so none is assumed."""
    pools: dict[str, list[tuple[float | None, int | None]]] = {"gemini": [], "claude-gpt": []}
    for config in configs if isinstance(configs, list) else []:
        quota = config.get("quotaInfo") if isinstance(config, dict) else None
        if not isinstance(quota, dict):
            continue
        alias = config.get("modelOrAlias")
        model = str(alias.get("model") or "").lower() if isinstance(alias, dict) else ""
        label = str(config.get("label") or "").lower()
        if model.startswith("tab_") or any(word in model + " " + label for word in ("lite", "autocomplete", "image")):
            continue
        pool = antigravity_pool(model) or antigravity_pool(label)
        if pool:
            pools[pool].append((number(quota.get("remainingFraction")), utc_timestamp(quota.get("resetTime"))))
    windows = []
    for pool, title in (("gemini", "Gemini models"), ("claude-gpt", "Claude and GPT models")):
        measured = [row for row in pools[pool] if row[0] is not None]
        resets = [reset for _, reset in pools[pool] if reset]
        if measured:
            fraction, reset = min(measured, key=lambda row: (row[0], row[1] or float("inf")))
            windows.append(make_window("antigravity-" + pool, title, 100 * (1 - fraction), reset))
        elif resets:
            windows.append(unknown_window("antigravity-" + pool, title, min(resets), None, "Quota amount unavailable"))
    return windows


def parse_antigravity_status(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], str, str]:
    """Model quotas with the plan and account from GetUserStatus; GetCommandModelConfigs has only quotas."""
    if isinstance(payload.get("userStatus"), dict):
        plan, account = antigravity_identity(payload)
        data = payload["userStatus"].get("cascadeModelConfigData")
        configs = data.get("clientModelConfigs") if isinstance(data, dict) else None
    else:
        plan = account = ""
        configs = payload.get("clientModelConfigs")
    windows = antigravity_model_windows(configs)
    if not windows:
        raise ProviderFailure("malformed", "Antigravity reported no model quotas.")
    return windows, plan, account


def argv_flag(argv: list[str], flag: str) -> str:
    """`--flag value` or `--flag=value` from an argument vector; empty when absent."""
    for index, argument in enumerate(argv):
        lowered = argument.lower()
        if lowered == flag:
            return argv[index + 1] if index + 1 < len(argv) else ""
        if lowered.startswith(flag + "="):
            return argument[len(flag) + 1:]
    return ""


def antigravity_server(pid: int, argv: list[str]) -> dict[str, Any] | None:
    """The language server of an Antigravity app or IDE, from its command line; None for anything else."""
    if not argv or not ANTIGRAVITY_SERVER_BINARY.fullmatch(os.path.basename(argv[0])):
        return None
    command = " ".join(argv).lower()
    if not (("--app_data_dir" in command and "antigravity" in command) or "/antigravity/" in command
            or "antigravity.app/" in command or "/gemini.app/" in command):
        return None
    token = argv_flag(argv, "--csrf_token")
    # The server refuses calls without its token, and a token that could break a header is no token.
    if not re.fullmatch(r"[!-~]{1,512}", token):
        return None
    kind = "ide" if any(marker in command for marker in ANTIGRAVITY_IDE_MARKERS) else "app"
    return {"pid": pid, "kind": kind, "csrf": token}


def antigravity_servers(proc_root: Path = PROC_ROOT) -> list[dict[str, Any]]:
    """This user's Antigravity language servers, the desktop app's before the IDE's.

    Read from /proc rather than `ps`: a process's command line needs no subprocess to read."""
    try:
        names = os.listdir(proc_root)
    except OSError:
        return []
    uid = os.getuid()
    servers = []
    for name in names:
        if not name.isdigit():
            continue
        try:
            if os.stat(proc_root / name).st_uid != uid:
                continue
            with open(proc_root / name / "cmdline", "rb") as handle:
                raw = handle.read(MAX_PROC_READ_BYTES)
        except OSError:
            continue
        server = antigravity_server(int(name), [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part])
        if server:
            servers.append(server)
    servers.sort(key=lambda server: (server["kind"] != "app", server["pid"]))
    return servers[:MAX_ANTIGRAVITY_SERVERS]


def listening_ports(pid: int, proc_root: Path = PROC_ROOT) -> list[int]:
    """TCP ports `pid` listens on: its socket inodes matched against its own tcp tables, so a port
    that another process opened is never sent the token."""
    fd_dir = proc_root / str(pid) / "fd"
    try:
        entries = os.listdir(fd_dir)
    except OSError:
        return []
    inodes = set()
    for entry in entries[:4096]:
        try:
            target = os.readlink(fd_dir / entry)
        except OSError:
            continue
        if target.startswith("socket:[") and target.endswith("]"):
            inodes.add(target[8:-1])
    ports = set()
    for table in ("tcp", "tcp6") if inodes else ():
        try:
            with open(proc_root / str(pid) / "net" / table, "rb") as handle:
                rows = handle.read(MAX_PROC_READ_BYTES).decode("ascii", "replace").splitlines()
        except OSError:
            continue
        for row in rows:
            columns = row.split()
            # Column 4 is the socket state (0A is LISTEN) and column 10 its inode.
            if len(columns) > 9 and columns[3] == "0A" and columns[9] in inodes:
                try:
                    port = int(columns[1].rsplit(":", 1)[1], 16)
                except (IndexError, ValueError):
                    continue
                if 0 < port < 65536:
                    ports.add(port)
    return sorted(ports)[:MAX_ANTIGRAVITY_PORTS]


def antigravity_rpc(scheme: str, port: int, csrf: str, method: str, body: dict[str, Any],
                    timeout: float) -> dict[str, Any]:
    """One Connect call to a language server port on 127.0.0.1.

    The connection is made by open_tcp, which refuses a port whose server end belongs to another account:
    the scan in listening_ports is a moment old, and another account can take a port the language server left,
    or hold 127.0.0.1 while the server listens on ::1 alone. Only then does the token go out, and never through
    a proxy. The server's certificate is self-signed for loopback; verification is off for this pinned
    address only."""
    deadline = time.monotonic() + timeout
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        sock = open_tcp(ipaddress.ip_address("127.0.0.1"), port, timeout, None)
        if scheme == "https":
            context = ssl.create_default_context()
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            try:
                sock = context.wrap_socket(sock)
            except BaseException:
                sock.close()
                raise
        connection.sock = sock
        connection.request("POST", ANTIGRAVITY_RPC_PATH + method,
                           body=json.dumps(body, separators=(",", ":")).encode("utf-8"),
                           headers={"Content-Type": "application/json", "Connect-Protocol-Version": "1",
                                    "X-Codeium-Csrf-Token": csrf})
        response = connection.getresponse()
        status, raw = response.status, read_capped(response, MAX_HTTP_RESPONSE_BYTES, deadline)
    except ForeignLocalServer:
        raise ProviderFailure("config", "A port Antigravity's language server listed belongs to another account "
                                        "on this computer, so its session token was not sent.") from None
    except (OSError, http.client.HTTPException) as exc:
        kind = "timeout" if isinstance(exc, TimeoutError) else "network"
        raise ProviderFailure(kind, "Antigravity's language server did not answer.") from None
    finally:
        connection.close()
    if status in (401, 403):
        raise ProviderFailure("expired", "Antigravity refused the local quota request. Restart Antigravity, then refresh.")
    if status != 200:
        raise ProviderFailure("http", f"Antigravity's language server answered HTTP {status}.", status)
    try:
        payload = json.loads(raw) if len(raw) <= MAX_HTTP_RESPONSE_BYTES else None
    except (ValueError, RecursionError):
        payload = None
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Antigravity returned unreadable quota data.")
    if not antigravity_code_ok(payload.get("code")):
        raise ProviderFailure("http", "Antigravity's language server reported an error.")
    return payload


def antigravity_call(endpoints: list[tuple[str, int, str]], method: str, body: dict[str, Any],
                     deadline: float, parse: Callable[[dict[str, Any]], Any]) -> Any:
    """`parse` of the first answer it accepts; a refusal outranks plain failures in the error."""
    refused = last = None
    for scheme, port, csrf in endpoints:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            return parse(antigravity_rpc(scheme, port, csrf, method, body,
                                         min(remaining, ANTIGRAVITY_ATTEMPT_SECONDS)))
        except ProviderFailure as exc:
            refused = refused or (exc if exc.kind == "expired" else None)
            last = exc
    raise refused or last or ProviderFailure("timeout", "Antigravity's language server did not answer in time.")


def read_antigravity_server(server: dict[str, Any], deadline: float,
                            proc_root: Path = PROC_ROOT) -> tuple[list[dict[str, Any]], str, str]:
    """Windows, plan, and account from one language server, trying each of its ports over https,
    then plain http: each port speaks only one of them."""
    ports = listening_ports(server["pid"], proc_root)
    if not ports:
        raise ProviderFailure("network", "Antigravity is still starting. Try again in a few seconds.")
    endpoints = [(scheme, port, server["csrf"]) for port in ports for scheme in ("https", "http")]
    # The summary gets half the budget, leaving the rest for an IDE's per-model fallback.
    summary_deadline = time.monotonic() + (deadline - time.monotonic()) / 2
    try:
        windows = antigravity_call(endpoints, "RetrieveUserQuotaSummary", {"forceRefresh": True}, summary_deadline,
                                   lambda payload: require_measured(
                                       parse_antigravity_usage(payload, untouched_is_unknown=False)))
    except ProviderFailure:
        # IDE language servers have no summary (they answer 404); their model quotas follow.
        windows = None
    if windows is not None:
        try:
            plan, account = antigravity_call(endpoints, "GetUserStatus", ANTIGRAVITY_STATUS_REQUEST,
                                             min(deadline, time.monotonic() + 1), antigravity_identity)
        except ProviderFailure:
            plan = account = ""
        return windows, plan, account
    try:
        return antigravity_call(endpoints, "GetUserStatus", ANTIGRAVITY_STATUS_REQUEST, deadline,
                                parse_antigravity_status)
    except ProviderFailure as failure:
        if failure.kind == "expired":
            raise
    return antigravity_call(endpoints, "GetCommandModelConfigs", ANTIGRAVITY_STATUS_REQUEST, deadline,
                            parse_antigravity_status)


def antigravity_from_servers(servers: list[dict[str, Any]], deadline: float,
                             proc_root: Path = PROC_ROOT) -> tuple[list[dict[str, Any]], str, str]:
    failure = None
    for server in servers:
        if deadline - time.monotonic() <= 0:
            break
        try:
            return read_antigravity_server(server, deadline, proc_root)
        except ProviderFailure as exc:
            failure = failure or exc
    raise failure or ProviderFailure("timeout", "Antigravity's language server did not answer in time.")


def agy_binary(env: dict[str, str]) -> str:
    """agy as ANTIGRAVITY_CLI_PATH names it, else as PATH finds it; empty when there is none."""
    override = os.environ.get("ANTIGRAVITY_CLI_PATH", "").strip()
    if override:
        path = Path(override).expanduser()
        return str(path) if path.is_file() and os.access(path, os.X_OK) else ""
    return shutil.which("agy", path=env.get("PATH")) or ""


def agy_version(output: bytes) -> tuple[int, ...] | None:
    match = re.fullmatch(rb"\s*(\d+)\.(\d+)\.(\d+)\s*", output)
    return tuple(int(part) for part in match.groups()) if match else None


def agy_failure(code: int, stderr: bytes) -> ProviderFailure:
    text = stderr.decode("utf-8", "replace")
    if AGY_SIGNED_OUT.search(text):
        return ProviderFailure("expired", "agy is signed out. Run `agy` in a terminal to sign in, then refresh.")
    if AGY_INELIGIBLE.search(text):
        if AGY_NETWORK.search(text):
            return ProviderFailure("network", "agy could not reach Google to check eligibility. Check the network or proxy.")
        return ProviderFailure("config", "agy reports that this Google account is not eligible for Antigravity.")
    if AGY_NETWORK.search(text):
        return ProviderFailure("network", "agy could not reach Google. Check the network or proxy.")
    return ProviderFailure("cli_unavailable", f"agy exited with status {code} while reading the quota.")


def parse_agy_usage_report(output: bytes) -> list[dict[str, Any]]:
    try:
        report = json.loads(output)
    except (ValueError, RecursionError):
        raise ProviderFailure("malformed", "agy printed an unreadable usage report.") from None
    command = report.get("command") if isinstance(report, dict) else None
    # The status is case-sensitive; CodexBar's fixtures carry a report only with "SUCCESS".
    if not isinstance(command, dict) or report.get("status") != "SUCCESS" or command.get("name") != "usage":
        raise ProviderFailure("malformed", "agy did not return a usage report.")
    return require_measured(parse_antigravity_usage(command.get("data"), untouched_is_unknown=False))


def agy_usage(agy: str, env: dict[str, str], deadline: float) -> list[dict[str, Any]]:
    """`agy -p /usage`, from agy 1.1.11 on: it answers without starting an agent turn or spending
    quota (agy CHANGELOG 1.1.11), while older builds could turn the slash command into a prompt.

    agy may open a browser to sign in again, so `open`, `xdg-open`, and $BROWSER are stubs that
    fail; it runs without stdin in an empty private directory. Its own print timeout is the time
    this poll has left."""
    with tempfile.TemporaryDirectory(prefix="quotatank-agy-") as scratch:
        for name in ("open", "xdg-open"):
            stub = Path(scratch) / name
            stub.write_text("#!/bin/sh\nexit 1\n")
            stub.chmod(0o700)
        child_env = {**env, "PATH": scratch + os.pathsep + env.get("PATH", ""), "BROWSER": str(Path(scratch) / "open")}
        try:
            code, version, _ = run_cli([agy, "--version"], min(3.0, time_left(deadline)), env=child_env,
                                       cwd=scratch, max_bytes=4096)
            parsed = agy_version(version) if code == 0 else None
            if parsed is None or parsed < AGY_MIN_VERSION:
                raise ProviderFailure("cli_unavailable",
                                      "Update agy to 1.1.11 or later to read Antigravity quota without the app.")
            budget = time_left(deadline)
            code, report, errors = run_cli(
                [agy, "-p", "/usage", "--output-format", "json", "--print-timeout", f"{max(1, int(budget))}s"],
                budget, env=child_env, cwd=scratch)
        except TimeoutError:
            raise ProviderFailure("timeout", "agy did not report the quota in time. Open Antigravity for a faster reading.") from None
        except ValueError:
            raise ProviderFailure("malformed", "agy printed more than a usage report.") from None
        except OSError:
            raise ProviderFailure("cli_unavailable", "agy could not be started.") from None
    if code != 0:
        raise agy_failure(code, errors)
    return parse_agy_usage_report(report)


def antigravity_installed() -> bool:
    gemini_dir = Path.home() / ".gemini"
    return (gemini_dir / "antigravity").is_dir() or (gemini_dir / "antigravity-cli").is_dir()


@provider_detector("antigravity")
def detect_antigravity() -> bool:
    return antigravity_installed() or bool(antigravity_servers()) or bool(agy_binary(runtime_environment()))


@provider_fetcher("antigravity")
def fetch_antigravity(timeout: float) -> dict[str, Any]:
    provider_id = "antigravity"
    deadline = time.monotonic() + timeout
    failure: ProviderFailure | None = None
    servers = antigravity_servers()
    if servers:
        try:
            windows, plan, account = antigravity_from_servers(servers, deadline)
        except ProviderFailure as exc:
            failure = exc
        else:
            result = base_provider(provider_id)
            result.update(plan=plan, account=account, source="Antigravity language server", windows=windows)
            return result
    env = runtime_environment()
    agy = agy_binary(env)
    if agy and deadline - time.monotonic() >= AGY_MIN_SECONDS:
        try:
            windows = agy_usage(agy, env, deadline)
        except ProviderFailure as exc:
            failure = failure or exc
        else:
            result = base_provider(provider_id)
            result.update(source="agy usage report", windows=windows)
            return result
    if failure is not None:
        return error_provider(provider_id, failure.kind, failure.message)
    if agy or antigravity_installed():
        return error_provider(provider_id, "cli_unavailable", "Antigravity is not running. Open it to read the quota.")
    return error_provider(provider_id, "no_credentials",
                          "No Antigravity sign-in was found. Open Antigravity, or sign in with `agy`.")


# --------------------------------------------------------------- Gemini CLI
#
# Gemini CLI keeps its Google sign-in in ~/.gemini/oauth_creds.json and refreshes the one-hour
# access token only while it runs, so the stored token is usually stale. When a refresh is needed,
# Quotatank exchanges the refresh token for an access token held in memory only. The exchange uses
# the installed-app OAuth client of the Gemini CLI on this computer (its oauth2 module; Google treats
# an installed app's client secret as public). That client is read from the local install at refresh
# time and is never stored here. Nothing is written back, and Google does not rotate the refresh
# token, so Gemini CLI's own sign-in keeps working. Without a local install the sign-in is expired.

GEMINI_CLIENT_FILES = ("bundle/gemini.js", "node_modules/@google/gemini-cli-core/dist/src/code_assist/oauth2.js",
                       "dist/src/code_assist/oauth2.js")
GEMINI_CLIENT_MAX_BYTES = 64 * 1024 * 1024
GEMINI_CLIENT_ID_RE = re.compile(rb"[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com")
GEMINI_CLIENT_SECRET_RE = re.compile(rb"GOCSPX-[A-Za-z0-9_-]+")
GEMINI_TOKEN_URL = "https://oauth2.googleapis.com/token"
GEMINI_CODE_ASSIST_URL = "https://cloudcode-pa.googleapis.com/v1internal:"
# Matched in this order: every Flash-Lite model id also contains "flash".
GEMINI_MODEL_FAMILIES = (("flash-lite", "Flash-Lite"), ("flash", "Flash"), ("pro", "Pro"))
GEMINI_FAMILY_ORDER = ("pro", "flash", "flash-lite")
GEMINI_SHUTDOWN = ("Google stopped serving Gemini CLI quotas for personal Google accounts in June 2026. "
                   "Use the Antigravity provider instead.")
GEMINI_EXPIRED = "The Gemini CLI sign-in is no longer accepted. Run `gemini` to sign in again."
GEMINI_NO_CLIENT_EXPIRED = "Gemini CLI's sign-in has expired. Run gemini to refresh it."


def gemini_home() -> Path:
    """Gemini CLI's directory; GEMINI_CLI_HOME stands in for the home directory that holds it."""
    return Path(os.environ.get("GEMINI_CLI_HOME") or Path.home()).expanduser() / ".gemini"


def gemini_auth_type(home: Path) -> str:
    try:
        settings = read_json(home / "settings.json")
    except (OSError, ValueError, RecursionError):
        return ""
    security = settings.get("security") if isinstance(settings, dict) else None
    auth = security.get("auth") if isinstance(security, dict) else None
    selected = auth.get("selectedType") if isinstance(auth, dict) else None
    return selected if isinstance(selected, str) else ""


def http_form_json(url: str, fields: dict[str, str], timeout: float) -> Any:
    """POST a form the way http_json posts JSON (no redirects, a size cap): OAuth token endpoints
    take forms. A failure carries `http_status`, so a revoked grant is told apart from an outage."""
    request = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode("ascii"), method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded",
                                              "Accept": "application/json"})
    deadline = time.monotonic() + timeout
    try:
        with urllib.request.build_opener(NoRedirects()).open(request, timeout=timeout) as response:
            raw = read_capped(response, MAX_HTTP_RESPONSE_BYTES, deadline)
    except urllib.error.HTTPError as exc:
        exc.close()
        raise ProviderFailure("rate_limited" if exc.code == 429 else "http",
                              f"The sign-in endpoint returned HTTP {exc.code}.", exc.code) from None
    except (TimeoutError, urllib.error.URLError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower():
            raise ProviderFailure("timeout", "The sign-in request timed out.") from None
        raise ProviderFailure("network", "Could not reach the sign-in endpoint. Check the connection and TLS certificate.") from None
    if len(raw) > MAX_HTTP_RESPONSE_BYTES:
        raise ProviderFailure("malformed", "The sign-in endpoint returned unexpectedly large data.")
    try:
        return json.loads(raw)
    except (ValueError, RecursionError):
        raise ProviderFailure("malformed", "The sign-in endpoint returned unreadable data.") from None


def gemini_package_dir(entry: Path) -> Path | None:
    """The package directory behind a resolved `gemini` entry point: the nearest ancestor with a package.json."""
    for directory in entry.parents[:4]:
        if (directory / "package.json").is_file():
            return directory
    return None


def gemini_glob_dirs(base: Path, pattern: str) -> list[Path]:
    try:
        return sorted(path for path in base.glob(pattern) if path.is_dir())
    except OSError:
        return []


def gemini_install_roots() -> list[Path]:
    """Directories that may hold Gemini CLI's package. Nothing is run: the `gemini` on PATH is resolved
    through its symlinks, then the usual global install locations are matched by name."""
    roots: list[Path] = []
    executable = shutil.which("gemini", path=runtime_environment().get("PATH"))
    if executable:
        try:
            package = gemini_package_dir(Path(executable).resolve())
        except (OSError, RuntimeError):
            package = None
        if package is not None:
            roots.append(package)
            # npm may hoist @google/gemini-cli-core beside the package rather than inside it.
            roots.extend(gemini_glob_dirs(package.parent, "gemini-cli*"))
    home = Path.home()
    # mise keeps one directory per version; its npm backend nests the package under lib/node_modules.
    for version in gemini_glob_dirs(home / ".local" / "share" / "mise" / "installs", "*gemini*/*"):
        roots.append(version)
        roots.extend(gemini_glob_dirs(version, "lib/node_modules/@google/gemini-cli*"))
    for base in (home / ".bun" / "install" / "global" / "node_modules", Path("/usr/lib/node_modules"),
                 Path("/usr/local/lib/node_modules"), home / ".npm-global" / "lib" / "node_modules",
                 home / ".local" / "lib" / "node_modules"):
        roots.extend(gemini_glob_dirs(base, "@google/gemini-cli*"))
    return list(dict.fromkeys(roots))


@functools.cache
def gemini_oauth_client() -> tuple[str, str] | None:
    """Gemini CLI's installed-app client id and secret from the first local install that has both.
    Read once per process; each candidate file is read up to GEMINI_CLIENT_MAX_BYTES."""
    for root in gemini_install_roots():
        for relative in GEMINI_CLIENT_FILES:
            path = root / relative
            try:
                if not path.is_file():
                    continue
                with path.open("rb") as handle:
                    text = handle.read(GEMINI_CLIENT_MAX_BYTES)
            except OSError:
                continue
            client_id, secret = GEMINI_CLIENT_ID_RE.search(text), GEMINI_CLIENT_SECRET_RE.search(text)
            if client_id and secret:
                return client_id.group(0).decode("ascii"), secret.group(0).decode("ascii")
    return None


def gemini_access_token(credentials: dict[str, Any], timeout: float) -> tuple[str, str]:
    """An access token and id token: the stored pair while the token has a minute left, otherwise
    a fresh pair that lives only in this process."""
    token, id_token = credentials.get("access_token"), credentials.get("id_token")
    id_token = id_token if isinstance(id_token, str) else ""
    expires = epoch_seconds(credentials.get("expiry_date"))
    if isinstance(token, str) and token and (expires is None or expires > time.time() + 60):
        return token, id_token
    refresh = credentials.get("refresh_token")
    if not isinstance(refresh, str) or not refresh:
        raise ProviderFailure("expired", GEMINI_EXPIRED)
    client = gemini_oauth_client()
    if client is None:
        raise ProviderFailure("expired", GEMINI_NO_CLIENT_EXPIRED)
    try:
        response = http_form_json(GEMINI_TOKEN_URL, {
            "client_id": client[0], "client_secret": client[1],
            "refresh_token": refresh, "grant_type": "refresh_token"}, timeout)
    except ProviderFailure as exc:
        # 400 is invalid_grant: the refresh token was revoked or has lapsed.
        if getattr(exc, "http_status", None) in (400, 401):
            raise ProviderFailure("expired", GEMINI_EXPIRED) from None
        raise
    fresh = response.get("access_token") if isinstance(response, dict) else None
    if not isinstance(fresh, str) or not fresh:
        raise ProviderFailure("malformed", "Google returned an unreadable sign-in response.")
    fresh_id = response.get("id_token")
    return fresh, fresh_id if isinstance(fresh_id, str) and fresh_id else id_token


def gemini_shutdown_signal(text: Any) -> bool:
    """Google's wording for the June 2026 consumer shutdown (CodexBar GeminiStatusProbe.swift L135-150)."""
    lowered = str(text or "").lower()
    return ("unsupported_client" in lowered or "ineligibletiererror" in lowered
            or ("no longer supported" in lowered and "gemini code assist" in lowered)
            or ("migrate" in lowered and "antigravity" in lowered and "gemini" in lowered))


def parse_gemini_code_assist(payload: Any, hosted_domain: str) -> tuple[str, str, str, bool]:
    """(project, plan, tier id, consumer shutdown) from loadCodeAssist.

    A named paid tier or a Workspace domain is outside the consumer shutdown, so only accounts with
    neither read Google's UNSUPPORTED_CLIENT listing as the shutdown (CodexBar docs/gemini.md)."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Gemini returned an unexpected account status.")
    project = payload.get("cloudaicompanionProject")
    if isinstance(project, dict):
        project = project.get("id") or project.get("projectId")
    current = payload.get("currentTier")
    tier = str(current.get("id") or "") if isinstance(current, dict) else ""
    paid = payload.get("paidTier")
    paid_name = str(paid.get("name") or "").strip() if isinstance(paid, dict) else ""
    ineligible = payload.get("ineligibleTiers") if isinstance(payload.get("ineligibleTiers"), list) else []
    shutdown = not paid_name and not hosted_domain and any(
        isinstance(entry, dict) and (gemini_shutdown_signal(entry.get("reasonCode"))
                                     or gemini_shutdown_signal(entry.get("reasonMessage")))
        for entry in ineligible)
    if shutdown and not tier:
        raise ProviderFailure("config", GEMINI_SHUTDOWN)
    if paid_name:
        plan = paid_name
    elif tier == "free-tier":
        plan = "Workspace" if hosted_domain else "Free"
    else:
        plan = {"standard-tier": "Paid", "legacy-tier": "Legacy"}.get(tier, "")
    return (project.strip() if isinstance(project, str) else ""), clean_message(plan), tier, shutdown


def parse_gemini_quota(payload: Any) -> list[dict[str, Any]]:
    """Daily quotas per model family (Pro, Flash, Flash-Lite), each its most used model."""
    if not isinstance(payload, dict) or not isinstance(payload.get("buckets"), list):
        raise ProviderFailure("malformed", "Gemini returned an unexpected quota payload.")
    lowest: dict[str, tuple[float, Any]] = {}
    for bucket in payload["buckets"]:
        if not isinstance(bucket, dict):
            continue
        model = str(bucket.get("modelId") or "").lower()
        fraction = number(bucket.get("remainingFraction"))
        family = next((key for key, _ in GEMINI_MODEL_FAMILIES if key in model), "")
        if family and fraction is not None and (family not in lowest or fraction < lowest[family][0]):
            lowest[family] = (fraction, bucket.get("resetTime"))
    names = dict(GEMINI_MODEL_FAMILIES)
    windows = [make_window(family, names[family] + " · Daily limit", 100 * (1 - lowest[family][0]),
                           utc_timestamp(lowest[family][1]), ONE_DAY)
               for family in GEMINI_FAMILY_ORDER if family in lowest]
    if not windows:
        raise ProviderFailure("malformed", "Gemini returned no model quotas.")
    return windows


@provider_detector("gemini")
def detect_gemini() -> bool:
    return (gemini_home() / "oauth_creds.json").is_file()


@provider_fetcher("gemini")
def fetch_gemini(timeout: float) -> dict[str, Any]:
    provider_id = "gemini"
    home = gemini_home()
    if gemini_auth_type(home) in ("api-key", "gemini-api-key", "vertex-ai"):
        return error_provider(provider_id, "no_credentials",
                              "Gemini CLI uses an API key or Vertex AI here; only a Google sign-in has a quota to show.")
    path = home / "oauth_creds.json"
    if not path.is_file():
        return error_provider(provider_id, "no_credentials",
                              "No Gemini CLI sign-in was found. Run `gemini` and sign in with Google.")
    try:
        credentials = read_json(path)
        if not isinstance(credentials, dict):
            raise ValueError("credentials are not an object")
    except (OSError, ValueError, RecursionError):
        return error_provider(provider_id, "no_credentials", "Gemini CLI credentials could not be read.")

    deadline = time.monotonic() + timeout
    try:
        token, id_token = gemini_access_token(credentials, time_left(deadline))
        claims = jwt_claims(id_token)
        hosted_domain = claims.get("hd") if isinstance(claims.get("hd"), str) else ""
        headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
        # The request Gemini CLI itself sends at startup (packages/core/src/code_assist/setup.ts L167-185).
        project = os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("GOOGLE_CLOUD_PROJECT_ID") or ""
        metadata = {"ideType": "IDE_UNSPECIFIED", "platform": "PLATFORM_UNSPECIFIED", "pluginType": "GEMINI"}
        body: dict[str, Any] = {"metadata": metadata}
        if project:
            body = {"cloudaicompanionProject": project, "metadata": {**metadata, "duetProject": project}}
        assigned, plan, tier, shutdown = parse_gemini_code_assist(
            http_json(GEMINI_CODE_ASSIST_URL + "loadCodeAssist", headers, time_left(deadline), body), hosted_domain)
        project = assigned or project
        try:
            quota = http_json(GEMINI_CODE_ASSIST_URL + "retrieveUserQuota", headers, time_left(deadline),
                              {"project": project} if project else {})
        except ProviderFailure as exc:
            # The shutdown's quota refusal carries no wording of its own; only the account status tells.
            if exc.kind == "expired" and shutdown and tier != "standard-tier":
                raise ProviderFailure("config", GEMINI_SHUTDOWN) from None
            raise
        windows = parse_gemini_quota(quota)
    except ProviderFailure as exc:
        if exc.kind == "expired":
            message = GEMINI_NO_CLIENT_EXPIRED if exc.message == GEMINI_NO_CLIENT_EXPIRED else GEMINI_EXPIRED
            return error_provider(provider_id, "expired", message)
        return failure_provider(provider_id, exc)

    email = claims.get("email")
    result = base_provider(provider_id)
    result.update(plan=plan, account=clean_message(email) if isinstance(email, str) else "",
                  source="Gemini Code Assist quota API", windows=windows)
    return result


# --------------------------------------------------------------- GitHub Copilot
#
# Copilot quotas come from the endpoint Copilot's editor clients read; `gh api
# /copilot_internal/user` returns the same document. Any GitHub OAuth token of the account works,
# so the candidates below are tried in order. None is stored.

COPILOT_USER_URL = "https://api.github.com/copilot_internal/user"
COPILOT_TOKEN_ENV = ("COPILOT_API_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")
COPILOT_QUOTAS = (("premium_interactions", "premium", "Premium requests"), ("chat", "chat", "Chat"),
                  ("completions", "completions", "Completions"))


def copilot_editor_tokens() -> list[str]:
    """github.com tokens that Copilot's editor plugins saved in apps.json or hosts.json."""
    tokens = []
    for name in ("apps.json", "hosts.json"):
        try:
            saved = read_json(config_home() / "github-copilot" / name)
        except (OSError, ValueError, RecursionError):
            continue
        for host, entry in saved.items() if isinstance(saved, dict) else ():
            token = entry.get("oauth_token") if isinstance(entry, dict) else None
            if str(host).split(":", 1)[0] == "github.com" and isinstance(token, str) and token.strip():
                tokens.append(token.strip())
    return tokens


def gh_config_dir() -> Path:
    override = os.environ.get("GH_CONFIG_DIR", "").strip()
    return Path(override).expanduser() if override else config_home() / "gh"


def gh_hosts_token() -> str:
    """The `oauth_token` directly under `github.com:` in gh's hosts.yml, read without a YAML
    parser. gh keeps it there only when the system keyring is unavailable."""
    try:
        lines = read_text(gh_config_dir() / "hosts.yml").splitlines()
    except (OSError, ValueError):
        return ""
    in_host, child_indent = False, None
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if indent == 0:
            in_host = stripped.endswith(":") and stripped[:-1].strip("'\"") == "github.com"
            child_indent = None
            continue
        if not in_host:
            continue
        child_indent = indent if child_indent is None else child_indent
        key, _, value = stripped.partition(":")
        if indent == child_indent and key.strip() == "oauth_token" and value.strip():
            return value.strip().strip("'\"")
    return ""


def gh_cli_token(timeout: float) -> str:
    """`gh auth token`, the only way to a token gh keeps in the system keyring."""
    env = runtime_environment()
    gh = shutil.which("gh", path=env.get("PATH"))
    if not gh:
        return ""
    try:
        code, output, _ = run_cli([gh, "auth", "token", "--hostname", "github.com"], min(timeout, 5.0),
                                  env=env, max_bytes=4096)
    except (OSError, TimeoutError, ValueError):
        return ""
    token = output.decode("utf-8", "replace").strip()
    return token if code == 0 and re.fullmatch(r"[!-~]{1,1024}", token) else ""


def copilot_tokens(deadline: float) -> Iterator[str]:
    """GitHub tokens in order: the environment, Copilot's editor sign-ins, gh's hosts.yml, and last
    `gh auth token`, a subprocess that runs only when the cheaper sources had none that worked."""
    for name in COPILOT_TOKEN_ENV:
        value = os.environ.get(name, "").strip()
        if value:
            yield value
    yield from copilot_editor_tokens()
    hosts_token = gh_hosts_token()
    if hosts_token:
        yield hosts_token
    if deadline > time.monotonic():
        cli_token = gh_cli_token(deadline - time.monotonic())
        if cli_token:
            yield cli_token


def copilot_plan(payload: dict[str, Any]) -> str:
    """Copilot Free by its SKU; any other seat by GitHub's plan name."""
    if "free_limited" in str(payload.get("access_type_sku") or "").lower():
        return "Copilot Free"
    plan = str(payload.get("copilot_plan") or "").strip().replace("_", " ")
    return clean_message("Copilot " + plan.title()) if plan else ""


def copilot_period_seconds(reset: int | None) -> int:
    """Copilot quotas renew monthly on a calendar date: the length of the month ending at `reset`."""
    if reset is None:
        return THIRTY_DAYS
    end = datetime.fromtimestamp(reset, timezone.utc)
    year, month = (end.year - 1, 12) if end.month == 1 else (end.year, end.month - 1)
    start = end.replace(year=year, month=month, day=min(end.day, calendar.monthrange(year, month)[1]))
    return int((end - start).total_seconds())


def copilot_window(window_id: str, name: str, used: float, total: float | None, left: float | None,
                   reset: int | None) -> dict[str, Any]:
    detail = f"{max(0.0, total - left):g} of {total:g} used" if total and left is not None else ""
    return make_window(window_id, name + " · Monthly limit", used, reset, copilot_period_seconds(reset), detail)


def parse_copilot_user(payload: Any) -> tuple[list[dict[str, Any]], str, bool]:
    """Windows for each Copilot quota, the plan, and whether the account has Copilot at all.

    A quota GitHub marks as absent (`has_quota: false` or a zero entitlement, as Copilot Free does
    for premium requests) is no window rather than 100% used, and an unlimited one is none either.
    A `quota_reset_at` of 0 means unknown, so the account's monthly reset date applies."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "GitHub returned an unexpected Copilot payload.")
    account_reset = utc_timestamp(payload.get("quota_reset_date_utc")) or utc_timestamp(payload.get("quota_reset_date"))
    snapshots = payload.get("quota_snapshots") if isinstance(payload.get("quota_snapshots"), dict) else {}
    windows = []
    for key, window_id, name in COPILOT_QUOTAS:
        snapshot = snapshots.get(key)
        if not isinstance(snapshot, dict) or snapshot.get("unlimited") is True or snapshot.get("has_quota") is False:
            continue
        total = number(snapshot.get("entitlement"))
        left = first_number(snapshot, "remaining", "quota_remaining")
        share_left = number(snapshot.get("percent_remaining"))
        if total is not None and total <= 0:
            continue
        if share_left is None and total and left is not None:
            share_left = left / total * 100
        if share_left is not None:
            reset = utc_timestamp(snapshot.get("quota_reset_at")) or account_reset
            windows.append(copilot_window(window_id, name, 100 - share_left, total, left, reset))
    # Older Copilot Free documents give allowances in `monthly_quotas` and what is left in
    # `limited_user_quotas`.
    monthly, limited = payload.get("monthly_quotas"), payload.get("limited_user_quotas")
    if isinstance(monthly, dict) and isinstance(limited, dict):
        reset = utc_timestamp(payload.get("limited_user_reset_date")) or account_reset
        present = {window["id"] for window in windows}
        for key, window_id, name in COPILOT_QUOTAS[1:]:
            total, left = number(monthly.get(key)), number(limited.get(key))
            if window_id not in present and total is not None and total > 0 and left is not None:
                windows.append(copilot_window(window_id, name, (total - left) / total * 100, total, left, reset))
    has_copilot = bool(windows or snapshots or payload.get("copilot_plan"))
    return windows, copilot_plan(payload), has_copilot


@provider_detector("copilot")
def detect_copilot() -> bool:
    copilot_dir = config_home() / "github-copilot"
    return (bool(os.environ.get("COPILOT_API_TOKEN", "").strip()) or (copilot_dir / "apps.json").is_file()
            or (copilot_dir / "hosts.json").is_file() or (gh_config_dir() / "hosts.yml").is_file())


@provider_fetcher("copilot")
def fetch_copilot(timeout: float) -> dict[str, Any]:
    provider_id = "copilot"
    deadline = time.monotonic() + timeout
    tried: set[str] = set()
    rejected = without_copilot = False
    for token in copilot_tokens(deadline):
        if token in tried:
            continue
        tried.add(token)
        try:
            payload = http_json(COPILOT_USER_URL, {"Authorization": "token " + token, "Accept": "application/json",
                                                   "User-Agent": SIGNIN_USER_AGENT}, time_left(deadline))
            windows, plan, has_copilot = parse_copilot_user(payload)
        except ProviderFailure as exc:
            # A refused token, or one whose account has no Copilot (http_json names the status in
            # its message), moves on: another sign-in may belong to the account with the seat.
            if exc.kind == "expired" or (exc.kind == "http" and "HTTP 404" in exc.message):
                rejected = rejected or exc.kind == "expired"
                without_copilot = without_copilot or exc.kind == "http"
                continue
            return failure_provider(provider_id, exc)
        if not has_copilot:
            without_copilot = True
            continue
        result = base_provider(provider_id)
        result.update(plan=plan, source="GitHub Copilot usage API", windows=windows)
        if not windows:
            result["notice"] = "GitHub reports no metered Copilot limits for this plan."
        return result
    if without_copilot:
        return error_provider(provider_id, "no_credentials", "This GitHub account has no Copilot plan.")
    if rejected:
        return error_provider(provider_id, "expired", "GitHub rejected the saved sign-in. Run `gh auth login` again.")
    return error_provider(provider_id, "no_credentials", "No GitHub sign-in was found. Run `gh auth login`.")


# --------------------------------------------------------------- Cursor
#
# Cursor's usage summary is a dashboard route that authenticates with the dashboard's session
# cookie, which is made of the Cursor app's own access token (a JWT) and the user id in its `sub`
# claim. The token comes from the app's state database or cursor-agent's login file, both read
# read-only; nothing is taken from a browser.

CURSOR_SUMMARY_URL = "https://cursor.com/api/usage-summary"


def cursor_state_db() -> Path:
    return config_home() / "Cursor" / "User" / "globalStorage" / "state.vscdb"


def cursor_agent_auth() -> Path:
    return config_home() / "cursor" / "auth.json"


def cursor_tokens() -> list[str]:
    """Access tokens the Cursor app and cursor-agent keep, the app's first."""
    tokens = []
    if cursor_state_db().is_file():
        try:
            value = sqlite_text(read_sqlite(cursor_state_db(), ("SELECT value FROM ItemTable WHERE key = ?",
                                                                ("cursorAuth/accessToken",)))[0])
        except sqlite3.Error:
            value = ""
        if value:
            tokens.append(value)
    try:
        saved = read_json(cursor_agent_auth())
    except (OSError, ValueError, RecursionError):
        saved = None
    token = saved.get("accessToken") if isinstance(saved, dict) else None
    if isinstance(token, str) and token.strip():
        tokens.append(token.strip())
    return tokens


def cursor_session_cookie(token: str) -> str:
    """The dashboard cookie for a token with a user id and more than a minute left; empty otherwise."""
    claims = jwt_claims(token)
    user = str(claims.get("sub") or "").split("|")[-1]
    expires = number(claims.get("exp"))
    if (not re.fullmatch(r"[A-Za-z0-9._-]+", user) or not re.fullmatch(r"[A-Za-z0-9._-]+", token)
            or expires is None or expires <= time.time() + 60):
        return ""
    return f"WorkosCursorSessionToken={user}%3A%3A{token}"


def cents_to_usd(value: Any) -> float | None:
    amount = number(value)
    return None if amount is None else amount / 100


def parse_cursor_summary(payload: Any, now: float) -> tuple[list[dict[str, Any]], str]:
    """Windows for the billing cycle: the plan's included usage (with its Auto and named-model pools
    when Cursor splits them) and an on-demand budget that has a cap."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Cursor returned an unexpected usage summary.")
    start, end = utc_timestamp(payload.get("billingCycleStart")), utc_timestamp(payload.get("billingCycleEnd"))
    seconds = end - start if start and end and end > start else None
    individual = payload.get("individualUsage") if isinstance(payload.get("individualUsage"), dict) else {}
    plan_usage = individual.get("plan") if isinstance(individual.get("plan"), dict) else {}
    team = payload.get("teamUsage") if isinstance(payload.get("teamUsage"), dict) else {}
    # Percent fields are already percentages, even below 1 (0.36 means 0.36%).
    total, detail, label = number(plan_usage.get("totalPercentUsed")), "", "Monthly limit"
    for source, name in ((plan_usage, "Monthly limit"), (individual.get("overall"), "Monthly limit"),
                         (team.get("pooled"), "Team pool · Monthly limit")):
        used = cents_to_usd(source.get("used")) if isinstance(source, dict) else None
        limit = cents_to_usd(source.get("limit")) if isinstance(source, dict) else None
        if used is not None and limit is not None and limit > 0:
            detail = f"${used:.2f} of ${limit:.2f}"
            if total is None:
                total, label = used / limit * 100, name
            break
    windows = []
    if total is not None:
        windows.append(make_window("plan", label, total, end, seconds, detail))
    for key, window_id, name in (("autoPercentUsed", "auto", "Auto"), ("apiPercentUsed", "named", "Named models")):
        share = number(plan_usage.get(key))
        if share is not None:
            windows.append(make_window(window_id, name + " · Monthly limit", share, end, seconds))
    on_demand = individual.get("onDemand")
    if isinstance(on_demand, dict) and on_demand.get("enabled") is not False:
        used, limit = cents_to_usd(on_demand.get("used")), cents_to_usd(on_demand.get("limit"))
        if used is not None and limit is not None and limit > 0:
            window = money_window("on-demand", "On-demand · Monthly limit", used, limit, None, end, now)
            window["windowSeconds"] = seconds
            windows.append(window)
    membership = str(payload.get("membershipType") or "").strip().replace("_", " ")
    return windows, clean_message("Cursor " + membership.title()) if membership else ""


@provider_detector("cursor")
def detect_cursor() -> bool:
    return cursor_state_db().is_file() or cursor_agent_auth().is_file()


@provider_fetcher("cursor")
def fetch_cursor(timeout: float) -> dict[str, Any]:
    provider_id = "cursor"
    tokens = cursor_tokens()
    if not tokens:
        return error_provider(provider_id, "no_credentials",
                              "No Cursor sign-in was found. Sign in to Cursor or run `cursor-agent login`.")
    usable = next(((token, cookie) for token in tokens if (cookie := cursor_session_cookie(token))), None)
    if usable is None:
        return error_provider(provider_id, "expired",
                              "The Cursor sign-in has expired. Open Cursor or run `cursor-agent login`.")
    token, cookie = usable
    try:
        payload = http_json(CURSOR_SUMMARY_URL, {"Cookie": cookie, "Accept": "application/json",
                                                 "User-Agent": SIGNIN_USER_AGENT}, timeout)
        windows, plan = parse_cursor_summary(payload, time.time())
    except ProviderFailure as exc:
        if exc.kind == "expired":
            return error_provider(provider_id, "expired",
                                  "Cursor rejected the saved sign-in. Sign in to Cursor again or run `cursor-agent login`.")
        return failure_provider(provider_id, exc)
    email = jwt_claims(token).get("email")
    result = base_provider(provider_id)
    result.update(plan=plan, account=clean_message(email) if isinstance(email, str) else "",
                  source="Cursor usage summary", windows=windows)
    if not windows:
        result["notice"] = "Cursor reported no plan usage for this billing cycle."
    return result


# --------------------------------------------------------------- Grok CLI
#
# SuperGrok credits come from the billing route the Grok CLI calls, with the bearer `grok login`
# saved. The CLI renews that token itself; Quotatank only reads it.

GROK_BILLING_URL = "https://cli-chat-proxy.grok.com/v1/billing?format=credits"
GROK_SETTINGS_URL = "https://cli-chat-proxy.grok.com/v1/settings"


def grok_auth_path() -> Path:
    return Path(os.environ.get("GROK_HOME") or (Path.home() / ".grok")).expanduser() / "auth.json"


def grok_login(saved: Any) -> dict[str, Any] | None:
    """The auth.json entry to use: the SuperGrok sign-in (an `https://auth.x.ai::` scope) over the
    legacy session, and only an entry that holds a bearer key."""
    preferred = legacy = None
    for scope, entry in saved.items() if isinstance(saved, dict) else ():
        if not isinstance(entry, dict) or not isinstance(entry.get("key"), str) or not entry["key"].strip():
            continue
        if str(scope).startswith("https://auth.x.ai::"):
            preferred = preferred or entry
        elif "/sign-in" in str(scope):
            legacy = legacy or entry
    return preferred or legacy


def grok_plan_name(raw: Any) -> str:
    text = clean_message(raw).strip()
    compact = re.sub(r"[^a-z]", "", text.lower())
    return {"supergrokheavy": "SuperGrok Heavy", "heavy": "SuperGrok Heavy", "supergrok": "SuperGrok"}.get(compact, text)


def grok_amount(value: Any) -> float | None:
    return number(value.get("val")) if isinstance(value, dict) else None


def parse_grok_billing(payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    """The credit window of the current billing period, the prepaid wallet, and the plan."""
    config = payload.get("config") if isinstance(payload, dict) else None
    if not isinstance(config, dict):
        raise ProviderFailure("malformed", "Grok returned an unexpected billing payload.")
    period = config.get("currentPeriod") if isinstance(config.get("currentPeriod"), dict) else {}
    kind = str(period.get("type") or "").upper()
    end = utc_timestamp(period.get("end"))
    # A start measures only the period whose end it belongs to.
    start = utc_timestamp(period.get("start")) if end else utc_timestamp(config.get("billingPeriodStart"))
    end = end or utc_timestamp(config.get("billingPeriodEnd"))
    seconds = end - start if start and end and start <= now < end else None
    if seconds is None and kind.endswith("WEEKLY"):
        seconds = SEVEN_DAYS
    if kind.endswith("WEEKLY"):
        label = "Weekly limit"
    elif kind.endswith("MONTHLY"):
        label = "Monthly limit"
    else:
        label = friendly_window_label(seconds) if seconds else "Credits"
    used = number(config.get("creditUsagePercent"))
    if used is None:
        cap, spent = grok_amount(config.get("onDemandCap")), grok_amount(config.get("onDemandUsed"))
        used = spent / cap * 100 if cap and spent is not None else None
    windows = []
    if used is not None:
        windows.append(make_window("credits", label, used, end, seconds))
    elif end:
        # SuperGrok Heavy can omit the share: the period is known, its use is not.
        windows.append(unknown_window("credits", label, end, seconds, "Credit use not reported"))
    credits = None
    wallet = config.get("prepaidBalance")
    # Proto3 JSON drops a zero amount, so an empty wallet object is a confirmed $0.
    cents = (0.0 if not wallet else number(wallet.get("val"))) if isinstance(wallet, dict) else None
    if cents is not None and cents >= 0:
        balance = round(cents / 100, 2)
        credits = {"label": "Prepaid balance", "currency": "USD", "used": None, "limit": None,
                   "remaining": balance, "total": None, "unlimited": False, "resetCreditsAvailable": None,
                   "spendable": balance, "spend": {}}
    if not windows and credits is None:
        raise ProviderFailure("malformed", "Grok returned no credit usage.")
    return windows, credits, grok_plan_name(config.get("subscriptionTier") or payload.get("subscriptionTier"))


@provider_detector("grok")
def detect_grok() -> bool:
    return grok_auth_path().is_file()


@provider_fetcher("grok")
def fetch_grok_accounts(timeout: float) -> dict[str, Any]:
    return omarchy_account_result("grok", fetch_grok, timeout)


def fetch_grok(timeout: float, home: Path | None = None) -> dict[str, Any]:
    provider_id = "grok"
    path = grok_auth_path() if home is None else home / "auth.json"
    if not path.is_file():
        return error_provider(provider_id, "no_credentials", "No Grok CLI sign-in was found. Run `grok login`.")
    try:
        login = grok_login(read_json(path))
    except (OSError, ValueError, RecursionError):
        return error_provider(provider_id, "no_credentials", "Grok CLI credentials could not be read.")
    if login is None:
        return error_provider(provider_id, "no_credentials", "The Grok CLI sign-in holds no token. Run `grok login`.")
    expires = utc_timestamp(login.get("expires_at"))
    if expires is not None and expires <= time.time():
        return error_provider(provider_id, "expired",
                              "The Grok CLI sign-in has expired. Run `grok` to renew it, or `grok login`.")

    deadline = time.monotonic() + timeout
    headers = {"Authorization": "Bearer " + login["key"].strip(), "x-xai-token-auth": "xai-grok-cli",
               "Accept": "application/json", "User-Agent": SIGNIN_USER_AGENT}
    try:
        windows, credits, plan = parse_grok_billing(http_json(GROK_BILLING_URL, headers, time_left(deadline)),
                                                    time.time())
    except ProviderFailure as exc:
        if exc.kind == "expired":
            return error_provider(provider_id, "expired", "Grok rejected the CLI sign-in. Run `grok login` again.")
        return failure_provider(provider_id, exc)
    if not plan:
        try:
            settings = http_json(GROK_SETTINGS_URL, headers, min(2.0, time_left(deadline)))
            plan = grok_plan_name(settings.get("subscription_tier_display")) if isinstance(settings, dict) else ""
        except ProviderFailure:
            pass  # The plan name is optional; the credits stand on their own.
    email = login.get("email")
    result = base_provider(provider_id)
    result.update(plan=plan, account=clean_message(email) if isinstance(email, str) else "",
                  source="Grok CLI billing API", windows=windows, credits=credits)
    return result


# --------------------------------------------------------------- Kiro
#
# Kiro credits come from GetUsageLimits, the AWS call kiro-cli itself makes, with the token and
# optional IAM Identity Center profile kiro-cli keeps in its SQLite store (AWS Builder ID sign-ins
# have no profile ARN and use the token's region with an empty request body). The store is
# read-only to Quotatank: kiro-cli owns the token and renews it. `kiro-cli chat` is never run.

KIRO_ENDPOINTS = {"us-east-1": "https://codewhisperer.us-east-1.amazonaws.com/",
                  "eu-central-1": "https://q.eu-central-1.amazonaws.com/"}


def kiro_store() -> Path:
    override = os.environ.get("KIRO_DATA_DIR", "").strip()
    return (Path(override).expanduser() if override else data_home() / "kiro-cli") / "data.sqlite3"


def kiro_identity(store: Path) -> tuple[dict[str, Any], str]:
    """kiro-cli's token record and the ARN of its CodeWhisperer profile."""
    token, profile = read_sqlite(store, ("SELECT value FROM auth_kv WHERE key = ?", ("kirocli:odic:token",)),
                                 ("SELECT value FROM state WHERE key = ?", ("api.codewhisperer.profile",)))
    arn = json_object(sqlite_text(profile)).get("arn")
    return json_object(sqlite_text(token)), arn.strip() if isinstance(arn, str) else ""


def kiro_amount(row: dict[str, Any], key: str) -> float | None:
    """A credit amount, preferring the `…WithPrecision` field Kiro sends beside the rounded one."""
    return first_number(row, key + "WithPrecision", key)


def parse_kiro_usage(payload: Any) -> tuple[list[dict[str, Any]], str]:
    """The month's plan credits, without the overage that `currentUsage` includes, and the overage
    allowance when it is enabled (CodexBar KiroUsageLimitsAPI.swift L187-247)."""
    rows = payload.get("usageBreakdownList") if isinstance(payload, dict) else None
    credits = [row for row in rows if isinstance(row, dict) and row.get("resourceType") == "CREDIT"] if isinstance(rows, list) else []
    if len(credits) != 1:
        raise ProviderFailure("malformed", "Kiro returned no single credit balance.")
    credit = credits[0]
    limit, total = kiro_amount(credit, "usageLimit"), kiro_amount(credit, "currentUsage")
    overage = kiro_amount(credit, "currentOverages") or 0.0
    if limit is None or total is None or min(limit, total, overage) < 0 or overage > total:
        raise ProviderFailure("malformed", "Kiro returned inconsistent credit usage.")
    reset = number(credit.get("nextDateReset") or payload.get("nextDateReset"))
    # Anything outside plausible Unix seconds would be a change of unit, not a date.
    reset = reset if reset is not None and 1_000_000_000 <= reset <= 4_102_444_800 else None
    plan_used = total - overage
    windows = []
    if limit > 0:
        bonus = " (bonus credits included)" if credit.get("bonuses") else ""
        windows.append(make_window("credits", "Monthly limit", plan_used / limit * 100, reset, THIRTY_DAYS,
                                   f"{plan_used:,.2f} of {limit:,.0f} credits{bonus}"))
    overage_config = payload.get("overageConfiguration")
    cap = kiro_amount(credit, "overageCap")
    if (isinstance(overage_config, dict) and str(overage_config.get("overageStatus") or "").upper() == "ENABLED"
            and cap is not None and cap > 0):
        charges = number(credit.get("overageCharges"))
        currency = str(credit.get("currency") or "USD").upper()
        charged = f" · {charges:,.2f} {currency}" if charges is not None and charges >= 0 else ""
        windows.append(make_window("overage", "Overage · Monthly limit", overage / cap * 100, reset, THIRTY_DAYS,
                                   f"{overage:,.2f} of {cap:,.0f} credits{charged}"))
    info = payload.get("subscriptionInfo") if isinstance(payload.get("subscriptionInfo"), dict) else {}
    title = str(info.get("subscriptionTitle") or "").strip()
    return windows, clean_message(title.title())


@provider_detector("kiro")
def detect_kiro() -> bool:
    return kiro_store().is_file()


@provider_fetcher("kiro")
def fetch_kiro(timeout: float) -> dict[str, Any]:
    provider_id = "kiro"
    store = kiro_store()
    if not store.is_file():
        return error_provider(provider_id, "no_credentials", "No kiro-cli sign-in was found. Run `kiro-cli login`.")
    try:
        token, arn = kiro_identity(store)
    except sqlite3.Error:
        return error_provider(provider_id, "no_credentials", "kiro-cli's sign-in store could not be read.")
    access = token.get("access_token")
    if not isinstance(access, str) or not access.strip():
        return error_provider(provider_id, "no_credentials", "kiro-cli is not signed in. Run `kiro-cli login`.")
    expires = utc_timestamp(token.get("expires_at"))
    if expires is not None and expires <= time.time():
        return error_provider(provider_id, "expired",
                              "kiro-cli's access token has expired; it renews the next time you use kiro-cli.")
    if arn:
        match = re.fullmatch(r"arn:aws:codewhisperer:([a-z0-9-]+):[^:\s]*:profile/\S+", arn)
        region = match.group(1) if match else ""
        body: dict[str, Any] = {"profileArn": arn}
    else:
        region = token.get("region").strip() if isinstance(token.get("region"), str) else ""
        body = {}
    endpoint = KIRO_ENDPOINTS.get(region)
    if endpoint is None:
        if region and not arn:
            # An IAM Identity Center sign-in also lands here until kiro-cli saves its profile.
            return error_provider(provider_id, "config",
                                  f"Kiro usage cannot be read for a sign-in in {region}. "
                                  "With a company account, run `kiro-cli` once, then refresh.")
        return error_provider(provider_id, "config",
                              "kiro-cli has no supported usage profile yet. Run `kiro-cli` once, then refresh.")
    try:
        payload = http_json(endpoint, {"Content-Type": "application/x-amz-json-1.0",
                                       "X-Amz-Target": "AmazonCodeWhispererService.GetUsageLimits",
                                       "Authorization": "Bearer " + access.strip(), "Accept": "application/json",
                                       "User-Agent": SIGNIN_USER_AGENT}, timeout, body)
        windows, plan = parse_kiro_usage(payload)
    except ProviderFailure as exc:
        if exc.kind == "expired":
            return error_provider(provider_id, "expired", "Kiro refused kiro-cli's token. Run `kiro-cli login` again.")
        return failure_provider(provider_id, exc)
    result = base_provider(provider_id)
    result.update(plan=plan, source="Kiro usage limits API", windows=windows)
    if not windows:
        result["notice"] = "Kiro reported no credit allowance for this plan."
    return result


# --------------------------------------------------------------- JetBrains AI
#
# JetBrains IDEs keep the AI Assistant quota in a local options file and log every refresh to
# idea.log, where it is often fresher than the file. Both are only read: nothing is sent anywhere
# and no IDE file changes.

JETBRAINS_PRODUCTS = (
    ("IntelliJIdea", "IntelliJ IDEA"), ("IdeaIC", "IntelliJ IDEA Community"), ("PyCharm", "PyCharm"),
    ("WebStorm", "WebStorm"), ("GoLand", "GoLand"), ("CLion", "CLion"), ("DataGrip", "DataGrip"),
    ("RubyMine", "RubyMine"), ("Rider", "Rider"), ("PhpStorm", "PhpStorm"), ("AppCode", "AppCode"),
    ("Fleet", "Fleet"), ("AndroidStudio", "Android Studio"), ("RustRover", "RustRover"), ("Aqua", "Aqua"),
    ("DataSpell", "DataSpell"),
)
JETBRAINS_QUOTA_FILE = "AIAssistantQuotaManager2.xml"
JETBRAINS_LOG_TAIL_BYTES = 4 * 1024 * 1024
# The IDE counts one displayed credit as 100,000 quota units.
JETBRAINS_UNITS_PER_CREDIT = 100_000
JETBRAINS_STATE_MARKER = "QuotaManager2Impl - New quota state is: "
JETBRAINS_REFILL_MARKER = "QuotaManager2Impl - New quota refill state is: "
_JB_NUMBER = r"([0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)"
_JB_DETAILS = r"QuotaDetails\(current=" + _JB_NUMBER + r", maximum=" + _JB_NUMBER + r", available=" + _JB_NUMBER + r"\)"
JETBRAINS_STATE = re.compile(r"Available\(current=" + _JB_NUMBER + r", maximum=" + _JB_NUMBER
                             + r", until=([^,)\s]+), tariffQuota=" + _JB_DETAILS
                             + r"(?:, topUpQuota=" + _JB_DETAILS + r")?\)")
JETBRAINS_REFILL = re.compile(r"Known\(next=([^,)\s]+), tariff=QuotaRefillInfoTariff\(amount=" + _JB_NUMBER
                              + r", duration=([^,)\s]+)\)\)")


def jetbrains_installations() -> list[tuple[Path, str]]:
    """IDE configuration directories of products with AI Assistant, with their display names."""
    found = []
    for base in (config_home() / "JetBrains", data_home() / "JetBrains", config_home() / "Google"):
        try:
            names = sorted(os.listdir(base))
        except OSError:
            continue
        for name in names:
            product = next(((prefix, title) for prefix, title in JETBRAINS_PRODUCTS
                            if name.lower().startswith(prefix.lower())), None)
            if product and (base / name).is_dir():
                found.append((base / name, f"{product[1]} {name[len(product[0]):]}".strip()))
    return found


def jetbrains_duration(text: Any) -> int | None:
    """Seconds in an ISO-8601 duration ("PT720H") or the log's short form ("30d")."""
    raw = str(text or "").strip()
    short = re.fullmatch(r"(\d+)([dhms])", raw)
    if short:
        return int(short.group(1)) * {"d": ONE_DAY, "h": 3600, "m": 60, "s": 1}[short.group(2)] or None
    iso = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", raw)
    if not iso or not any(iso.groups()):
        return None
    days, hours, minutes, seconds = (int(part or 0) for part in iso.groups())
    return days * ONE_DAY + hours * 3600 + minutes * 60 + seconds or None


def jetbrains_quota(info: dict[str, Any]) -> dict[str, float | None]:
    """The month's credits, kept apart from purchased top-ups: a total that includes top-ups never
    pairs with monthly figures (CodexBar JetBrainsStatusProbe.swift L306-326)."""
    tariff = info.get("tariffQuota")
    monthly = tariff if isinstance(tariff, dict) and number(tariff.get("current")) is not None \
        and number(tariff.get("maximum")) is not None else info
    top_up = info.get("topUpQuota") if isinstance(info.get("topUpQuota"), dict) else {}
    return {"used": number(monthly.get("current")), "maximum": number(monthly.get("maximum")),
            "topUpMaximum": number(top_up.get("maximum")), "topUpAvailable": number(top_up.get("available"))}


def parse_jetbrains_quota_file(text: str) -> tuple[dict[str, float | None], dict[str, Any]]:
    """The quota and the next refill from AIAssistantQuotaManager2.xml, whose values are JSON
    held in XML attributes."""
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        raise ProviderFailure("malformed", "The JetBrains AI quota file could not be read.") from None
    component = next((node for node in root.iter("component") if node.get("name") == "AIAssistantQuotaManager2"), None)
    options = {option.get("name"): option.get("value") or "" for option in component.iter("option")} \
        if component is not None else {}
    info, refill = json_object(options.get("quotaInfo", "")), json_object(options.get("nextRefill", ""))
    if not info:
        raise ProviderFailure("malformed", "The JetBrains AI quota file holds no quota.")
    tariff = refill.get("tariff") if isinstance(refill.get("tariff"), dict) else {}
    return jetbrains_quota(info), {"next": utc_timestamp(refill.get("next")),
                                   "duration": jetbrains_duration(refill.get("duration") or tariff.get("duration"))}


def jetbrains_log_time(line: str) -> float | None:
    """The local time an idea.log line was written ("2026-10-05 15:27:49,811 …")."""
    try:
        return datetime.strptime(line[:23], "%Y-%m-%d %H:%M:%S,%f").timestamp()
    except ValueError:
        return None


def parse_jetbrains_log(text: str) -> tuple[float, dict[str, float | None], dict[str, Any]] | None:
    """(time, quota, refill) from the newest quota state in an idea.log tail.

    A newest state that does not parse invalidates the log, so an older account's quota never
    stands in for it. A missing refill leaves the reset unknown rather than borrowing one."""
    quota: tuple[float, dict[str, float | None]] | None = None
    refill: dict[str, Any] | None = None
    for line in reversed(text.splitlines()):
        if quota is None and JETBRAINS_STATE_MARKER in line:
            match = JETBRAINS_STATE.fullmatch(line.split(JETBRAINS_STATE_MARKER, 1)[1].strip())
            stamp = jetbrains_log_time(line)
            if not match or stamp is None or not number(match.group(5)):
                return None
            values = [number(value) for value in match.groups()]
            quota = (stamp, {"used": values[3], "maximum": values[4], "topUpMaximum": values[7],
                             "topUpAvailable": values[8]})
        elif refill is None and JETBRAINS_REFILL_MARKER in line:
            match = JETBRAINS_REFILL.fullmatch(line.split(JETBRAINS_REFILL_MARKER, 1)[1].strip())
            refill = {"next": utc_timestamp(match.group(1)), "duration": jetbrains_duration(match.group(3))} \
                if match else {"next": None, "duration": None}
        if quota is not None and refill is not None:
            break
    if quota is None:
        return None
    return quota[0], quota[1], refill or {"next": None, "duration": None}


def read_log_tail(path: Path, max_bytes: int = JETBRAINS_LOG_TAIL_BYTES) -> str:
    """The last `max_bytes` of a log as whole lines: a cut first line is dropped, and a file that
    ends mid-line (still being written) yields nothing."""
    try:
        with path.open("rb") as handle:
            size = handle.seek(0, os.SEEK_END)
            start = max(0, size - max_bytes)
            handle.seek(start)
            data = handle.read(size - start)
    except OSError:
        return ""
    if not data.endswith(b"\n"):
        return ""
    return data[data.find(b"\n") + 1 if start else 0:].decode("utf-8", "replace")


def jetbrains_log(installation: Path) -> tuple[float, dict[str, float | None], dict[str, Any]] | None:
    log = cache_home() / installation.parent.name / installation.name / "log" / "idea.log"
    return parse_jetbrains_log(read_log_tail(log))


def jetbrains_reading() -> tuple[dict[str, float | None], dict[str, Any], str, str] | None:
    """(quota, refill, IDE, origin) of the freshest reading: the most recently written quota file,
    replaced by its own IDE's log when that is newer. The IDEs may be signed in to different
    accounts, so another IDE's log never replaces it; without any file, the newest log wins."""
    installations = jetbrains_installations()
    files = []
    for path, name in installations:
        try:
            files.append(((path / "options" / JETBRAINS_QUOTA_FILE).stat().st_mtime, path, name))
        except OSError:
            continue
    if files:
        modified, path, name = max(files)
        logged = jetbrains_log(path)
        if logged and logged[0] > modified:
            return logged[1], logged[2], name, "idea.log"
        try:
            quota, refill = parse_jetbrains_quota_file(read_text(path / "options" / JETBRAINS_QUOTA_FILE,
                                                                 MAX_LOCAL_JSON_BYTES))
        except (OSError, ValueError, ProviderFailure):
            if logged:
                return logged[1], logged[2], name, "idea.log"
            raise ProviderFailure("malformed", "The JetBrains AI quota file could not be read.") from None
        return quota, refill, name, "quota file"
    logs = [(logged, name) for path, name in installations if (logged := jetbrains_log(path))]
    if not logs:
        return None
    logged, name = max(logs, key=lambda entry: entry[0][0])
    return logged[1], logged[2], name, "idea.log"


def jetbrains_usage(quota: dict[str, float | None], refill: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """The month's credits as a window that resets at the next refill (not at `until`, the
    subscription's end), and purchased top-ups as a separate balance."""
    windows = []
    used, maximum, seconds = quota["used"], quota["maximum"], refill.get("duration")
    if used is not None and maximum is not None and maximum > 0:
        label = "Monthly limit" if seconds is None or 27 * ONE_DAY <= seconds <= 31 * ONE_DAY \
            else friendly_window_label(seconds)
        windows.append(make_window("monthly", label, used / maximum * 100, refill.get("next"), seconds,
                                   f"{used / JETBRAINS_UNITS_PER_CREDIT:,.2f} of "
                                   f"{maximum / JETBRAINS_UNITS_PER_CREDIT:,.2f} credits"))
    credits = None
    top_up, available = quota["topUpMaximum"], quota["topUpAvailable"]
    if top_up is not None and top_up > 0 and available is not None and available >= 0:
        left = round(min(available, top_up) / JETBRAINS_UNITS_PER_CREDIT, 2)
        credits = {"label": "Top-up credits", "currency": "CREDITS", "used": None, "limit": None, "remaining": left,
                   "total": round(top_up / JETBRAINS_UNITS_PER_CREDIT, 2), "unlimited": False,
                   "resetCreditsAvailable": None, "spendable": left, "spend": {}}
    return windows, credits


@provider_detector("jetbrains")
def detect_jetbrains() -> bool:
    return any((path / "options" / JETBRAINS_QUOTA_FILE).is_file() for path, _ in jetbrains_installations())


@provider_fetcher("jetbrains")
def fetch_jetbrains(timeout: float) -> dict[str, Any]:
    provider_id = "jetbrains"
    try:
        reading = jetbrains_reading()
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    if reading is None:
        return error_provider(provider_id, "no_credentials",
                              "No JetBrains AI quota was found. Use AI Assistant in a JetBrains IDE.")
    quota, refill, ide, origin = reading
    windows, credits = jetbrains_usage(quota, refill)
    result = base_provider(provider_id)
    result.update(source=f"{ide} AI Assistant ({origin})", windows=windows, credits=credits)
    if not windows:
        result["notice"] = "JetBrains AI reported no monthly credit allowance."
    return result


# --------------------------------------------------------------- Droid
#
# Factory's Droid limits come from its API with a Factory API key: the environment or saved key,
# else the FACTORY_API_KEY line Droid users keep in ~/.factory/.env. Droid's own encrypted login
# store is never read.

FACTORY_API_BASE = "https://api.factory.ai"
# The API serves Factory's web app, whose identifying headers CodexBar sends as well.
FACTORY_HEADERS = {"Accept": "application/json", "Origin": "https://app.factory.ai",
                   "Referer": "https://app.factory.ai/", "x-factory-client": "web-app",
                   "User-Agent": SIGNIN_USER_AGENT}
FACTORY_WINDOWS = (("fiveHour", "5h", "5-hour limit", FIVE_HOURS), ("weekly", "weekly", "Weekly limit", SEVEN_DAYS),
                   ("monthly", "monthly", "Monthly limit", THIRTY_DAYS))
# Allowances above this are Factory's way of saying unlimited; they have no percentage.
FACTORY_UNLIMITED_TOKENS = 1_000_000_000_000


def factory_env_key() -> str:
    """FACTORY_API_KEY from ~/.factory/.env (an `export ` prefix and quotes allowed)."""
    try:
        lines = read_text(Path.home() / ".factory" / ".env").splitlines()
    except (OSError, ValueError):
        return ""
    for line in lines:
        line = line.strip()
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, separator, value = line.partition("=")
        if separator and key.strip() == "FACTORY_API_KEY":
            return value.strip().strip("'\"").strip()
    return ""


def factory_identity(payload: Any) -> tuple[str, str, str]:
    """(plan, account, user id) from /api/app/auth/me."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Factory returned an unexpected account payload.")
    organization = payload.get("organization") if isinstance(payload.get("organization"), dict) else {}
    subscription = organization.get("subscription") if isinstance(organization.get("subscription"), dict) else {}
    orb = subscription.get("orbSubscription") if isinstance(subscription.get("orbSubscription"), dict) else {}
    plan_info = orb.get("plan") if isinstance(orb.get("plan"), dict) else {}
    name = str(plan_info.get("name") or "").strip() or str(subscription.get("factoryTier") or "").strip().title()
    plan = name if not name or "factory" in name.lower() else "Factory " + name
    profile = payload.get("userProfile") if isinstance(payload.get("userProfile"), dict) else {}
    account = profile.get("email") or organization.get("name") or ""
    return clean_message(plan), clean_message(account), str(profile.get("id") or "")


def factory_window(raw: Any, window_id: str, label: str, seconds: int | None, now: float) -> dict[str, Any] | None:
    used = number(raw.get("usedPercent")) if isinstance(raw, dict) else None
    if used is None:
        return None
    left, end = number(raw.get("secondsRemaining")), utc_timestamp(raw.get("windowEnd"))
    if left is not None and left > 0:
        reset: float | None = now + left
    elif end is not None and end > now:
        reset = end
    else:
        reset = None
        # A rolling window whose end has passed has reset; Factory leaves the old figure behind.
        if end is not None and left is None:
            used = 0.0
    return make_window(window_id, label, used, reset, seconds)


def parse_factory_limits(payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None] | None:
    """Token-rate-limit billing: 5-hour, weekly, and monthly windows for the standard pool (and the
    core pool once it is in use), and the extra-usage balance. None on the older billing."""
    if not isinstance(payload, dict) or payload.get("usesTokenRateLimitsBilling") is not True \
            or not isinstance(payload.get("limits"), dict):
        return None
    windows = []
    for pool, prefix in (("standard", ""), ("core", "Core · ")):
        raw = payload["limits"].get(pool)
        rows = [factory_window(raw.get(key), (pool + "-" + suffix) if prefix else suffix, prefix + label, seconds, now)
                for key, suffix, label, seconds in FACTORY_WINDOWS] if isinstance(raw, dict) else []
        rows = [row for row in rows if row]
        if prefix and not any(row["used"] or row["resetsAt"] for row in rows):
            continue
        windows += rows
    cents = number(payload.get("extraUsageBalanceCents"))
    credits = None
    if cents is not None and cents >= 0 and (cents > 0 or payload.get("extraUsageAllowed") is True):
        balance = round(cents / 100, 2)
        credits = {"label": "Extra usage", "currency": "USD", "used": None, "limit": None, "remaining": balance,
                   "total": None, "unlimited": False, "resetCreditsAvailable": None, "spendable": balance, "spend": {}}
    return windows, credits


def factory_legacy_percent(row: dict[str, Any]) -> float | None:
    """The share of a standard or premium token allowance used: the server's 0-1 ratio when it is
    usable, else tokens over allowance; None for an unlimited allowance."""
    used, allowance, ratio = number(row.get("userTokens")), number(row.get("totalAllowance")), number(row.get("usedRatio"))
    allowance_known = allowance is not None and 0 < allowance <= FACTORY_UNLIMITED_TOKENS
    if ratio is not None and 0 <= ratio <= 1.001 and not (ratio == 0 and used and allowance_known):
        return ratio * 100
    if allowance_known and used is not None:
        return used / allowance * 100
    return None


def parse_factory_usage(payload: Any) -> list[dict[str, Any]]:
    """The older token billing: standard and premium allowances for the subscription period."""
    usage = payload.get("usage") if isinstance(payload, dict) else None
    if not isinstance(usage, dict):
        raise ProviderFailure("malformed", "Factory returned an unexpected usage payload.")
    start, end = utc_timestamp(usage.get("startDate")), utc_timestamp(usage.get("endDate"))
    seconds = end - start if start and end and end > start else None
    windows = []
    for key, name in (("standard", "Standard"), ("premium", "Premium")):
        percent = factory_legacy_percent(usage[key]) if isinstance(usage.get(key), dict) else None
        if percent is not None:
            windows.append(make_window(key, name + " · Monthly limit", percent, end, seconds))
    return windows


@provider_detector("factory")
def detect_factory() -> bool:
    return (Path.home() / ".factory").is_dir()


@provider_fetcher("factory", keyed=True)
def fetch_factory(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "factory"
    try:
        token, origin = key_or_cli_token(provider_id, key_file, factory_env_key)
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    if not token:
        return error_provider(provider_id, "no_credentials",
                              "No Factory API key was found. Add one under Settings → Providers.")
    deadline = time.monotonic() + timeout
    headers = {**FACTORY_HEADERS, "Authorization": "Bearer " + token}
    try:
        plan, account, user = factory_identity(http_json(FACTORY_API_BASE + "/api/app/auth/me", headers,
                                                         time_left(deadline)))
        try:
            limits = parse_factory_limits(http_json(FACTORY_API_BASE + "/api/billing/limits", headers,
                                                    time_left(deadline)), time.time())
        except ProviderFailure:
            limits = None  # Older accounts have no token rate limits; their usage follows.
        if limits is None:
            query = urllib.parse.urlencode({"useCache": "true", **({"userId": user} if user else {})})
            windows, credits = parse_factory_usage(http_json(
                FACTORY_API_BASE + "/api/organization/subscription/usage?" + query, headers, time_left(deadline))), None
        else:
            windows, credits = limits
    except ProviderFailure as exc:
        if exc.kind == "expired":
            message = ("Factory rejected the saved key. Enter a new one under Settings → Providers." if origin == "key"
                       else "Factory rejected the key in ~/.factory/.env. Replace it with a current key.")
            return error_provider(provider_id, "expired", message)
        return failure_provider(provider_id, exc)
    result = base_provider(provider_id)
    result.update(plan=plan, account=account, source="Factory API", windows=windows, credits=credits)
    if not windows and credits is None:
        result["notice"] = "Factory reported no usage limits for this account."
    return result


# --------------------------------------------------------------- Amp
#
# Amp reports balances as the text `amp usage` prints, through the internal API call the CLI
# makes, so the windows are parsed from that text (CodexBar AmpUsageParser.swift). The token is
# the environment or saved key, else the one `amp login` keeps in Amp's secrets file.

AMP_USAGE_URL = "https://ampcode.com/api/internal?userDisplayBalanceInfo"
AMP_SECRETS_KEY = "apiKey@https://ampcode.com/"
AMP_AMOUNT = r"([0-9][0-9,]*(?:\.[0-9]+)?)"
AMP_RENEWAL = r"resets\s+upon\s+renewal\s+in\s+([0-9][0-9,]*)\s+(days?|months?)"
AMP_IDENTITY = re.compile(r"(?im)^[ \t]*Signed in as\s+([^\s(]+)(?:\s+\(([^\r\n)]+)\))?\s*$")
AMP_FREE = re.compile(r"(?im)^[ \t]*Amp Free:\s*\$?" + AMP_AMOUNT + r"\s*/\s*\$?" + AMP_AMOUNT
                      + r"\s+remaining(?:\s*\(replenishes\s*\+\$?" + AMP_AMOUNT + r"\s*/\s*hour\))?")
AMP_FREE_SHARE = re.compile(r"(?im)^[ \t]*Amp Free:\s*" + AMP_AMOUNT + r"\s*%\s+remaining")
AMP_TIER = re.compile(r"(?im)^[ \t]*Amp[ \t]+(\S[^\r\n]*?)\s+Tier:\s*agent\s+usage\s+\$" + AMP_AMOUNT + r"\s+of\s+\$"
                      + AMP_AMOUNT + r"\s+remaining\b([^\r\n]*?)" + AMP_RENEWAL + r"\b")
AMP_SUBSCRIPTION = re.compile(r"(?im)^[ \t]*(?:Subscription[ \t]+(\S.*?)|Amp[ \t]+(\S.*?)\s+Subscription):\s*" + AMP_AMOUNT
                              + r"\s*%\s+other\s+usage\s+and\s+" + AMP_AMOUNT
                              + r"\s*%\s+orb\s+usage\s+remaining\s*-\s*" + AMP_RENEWAL)
AMP_ORB = re.compile(r"(?i)\borb\s+usage\s+" + AMP_AMOUNT + r"h\s+of\s+" + AMP_AMOUNT
                     + r"h\s+a1\.small\s+orb\s+hours\s+remaining\b")
AMP_PERIOD = re.compile(r"\bperiod\s+(\d{4}-\d{2}-\d{2})\s+to\s+(\d{4}-\d{2}-\d{2})\b")
AMP_CREDITS = re.compile(r"(?im)^[ \t]*Individual credits:\s*\$?" + AMP_AMOUNT + r"\s+remaining")
# Amp's usage text is a few short lines. The patterns above backtrack within a line, so only that much of the
# text is read, and a longer line is no line of it: the time they take stays a few milliseconds whatever comes.
AMP_MAX_LINES = 64
AMP_MAX_LINE = 320
ANSI_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def amp_amount(text: str | None) -> float | None:
    return number(text.replace(",", "")) if text else None


def amp_renewal(count: str, unit: str, now: float) -> int | None:
    """When a "renews in N days/months" countdown ends: as close as the text allows."""
    value = int(count.replace(",", ""))
    if unit.lower().startswith("month"):
        if value > 1200:
            return None
        start = datetime.fromtimestamp(now, timezone.utc)
        months = start.month - 1 + value
        year, month = start.year + months // 12, months % 12 + 1
        return int(start.replace(year=year, month=month,
                                 day=min(start.day, calendar.monthrange(year, month)[1])).timestamp())
    return int(now) + value * ONE_DAY if value <= 36_500 else None


def amp_credits(balance: float) -> dict[str, Any]:
    return {"label": "Credits", "currency": "USD", "used": None, "limit": None, "remaining": round(balance, 2),
            "total": None, "unlimited": False, "resetCreditsAvailable": None, "spendable": round(max(0.0, balance), 2),
            "spend": {}}


def parse_amp_display(text: str, now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str, str]:
    """Windows, prepaid credits, plan, and account from Amp's usage text."""
    text = ANSI_ESCAPE.sub("", text[:AMP_MAX_LINES * (AMP_MAX_LINE + 1) * 2]).replace("**", "")
    text = "\n".join(line for line in text.splitlines()[:AMP_MAX_LINES] if len(line) <= AMP_MAX_LINE)
    identity = AMP_IDENTITY.search(text)
    windows, plan = [], ""
    tier, subscription = AMP_TIER.search(text), AMP_SUBSCRIPTION.search(text)
    limit = amp_amount(tier.group(3)) if tier else None
    left = amp_amount(tier.group(2)) if tier else None
    if tier and limit and limit > 0 and left is not None:
        # The agent dollars are exact; the percentages next to them are rounded.
        period = AMP_PERIOD.search(tier.group(4))
        start, end = (utc_timestamp(period.group(1)), utc_timestamp(period.group(2))) if period else (None, None)
        reset = end or amp_renewal(tier.group(5), tier.group(6), now)
        seconds = end - start if start and end and end > start else None
        agent = money_window("agent", "Agent · Monthly limit", max(0.0, limit - left), limit, None, reset, now)
        agent["windowSeconds"] = seconds
        windows.append(agent)
        orb = AMP_ORB.search(tier.group(4))
        hours, hours_left = (amp_amount(orb.group(2)), amp_amount(orb.group(1))) if orb else (None, None)
        if hours and hours > 0 and hours_left is not None:
            windows.append(make_window("orb", "Orb hours · Monthly limit", (hours - hours_left) / hours * 100,
                                       reset, seconds, f"{hours_left:g}h of {hours:g}h left"))
        plan = tier.group(1).strip()
    elif subscription:
        reset = amp_renewal(subscription.group(5), subscription.group(6), now)
        for window_id, name, share in (("agent", "Agent", subscription.group(3)), ("orb", "Orb hours", subscription.group(4))):
            share_left = amp_amount(share)
            if share_left is not None:
                windows.append(make_window(window_id, name + " · Monthly limit", 100 - share_left, reset))
        plan = (subscription.group(1) or subscription.group(2) or "").strip()
    free, free_share = AMP_FREE.search(text), AMP_FREE_SHARE.search(text)
    quota = amp_amount(free.group(2)) if free else None
    free_left = amp_amount(free.group(1)) if free else None
    if free and quota and quota > 0 and free_left is not None:
        rate, spent = amp_amount(free.group(3)), max(0.0, quota - free_left)
        # Amp Free refills continuously: it is full again once the spent amount has refilled.
        refilled = now + spent / rate * 3600 if rate and spent else None
        window = money_window("free", "Amp Free", spent, quota, None, refilled, now)
        if rate:
            window["detail"] = clean_message(f"{window['detail']} · refills ${rate:.2f}/hour")
        windows.append(window)
    elif free_share and (share_left := amp_amount(free_share.group(1))) is not None:
        windows.append(make_window("free", "Amp Free · Daily limit", 100 - share_left, None, ONE_DAY))
    balance = amp_amount(match.group(1)) if (match := AMP_CREDITS.search(text)) else None
    credits = amp_credits(balance) if balance is not None else None
    if not windows and credits is None:
        lowered = text.lower()
        if identity is None and any(word in lowered for word in ("sign in", "log in", "login")):
            raise ProviderFailure("expired", "Amp reports that it is signed out.")
        raise ProviderFailure("malformed", "Amp returned no usage figures.")
    plan = "Amp " + plan if plan else ("Amp Free" if free or free_share else "")
    return windows, credits, clean_message(plan), clean_message(identity.group(1)) if identity else ""


def amp_secrets() -> Path:
    return data_home() / "amp" / "secrets.json"


def amp_cli_token() -> str:
    try:
        saved = read_json(amp_secrets())
    except (OSError, ValueError, RecursionError):
        return ""
    token = saved.get(AMP_SECRETS_KEY) if isinstance(saved, dict) else None
    return token.strip() if isinstance(token, str) else ""


@provider_detector("amp")
def detect_amp() -> bool:
    return amp_secrets().is_file()


@provider_fetcher("amp", keyed=True)
def fetch_amp(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "amp"
    try:
        token, origin = key_or_cli_token(provider_id, key_file, amp_cli_token)
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    if not token:
        return error_provider(provider_id, "no_credentials",
                              "No Amp sign-in was found. Run `amp login` or add a key under Settings → Providers.")
    try:
        payload = http_json(AMP_USAGE_URL, {"Authorization": "Bearer " + token, "Accept": "application/json",
                                            "User-Agent": SIGNIN_USER_AGENT}, timeout,
                            {"method": "userDisplayBalanceInfo", "params": {}})
        if not isinstance(payload, dict):
            raise ProviderFailure("malformed", "Amp returned an unexpected usage payload.")
        if payload.get("ok") is not True:
            error = payload.get("error") if isinstance(payload.get("error"), dict) else {}
            if error.get("code") == "auth-required":
                raise ProviderFailure("expired", "Amp rejected the token.")
            raise ProviderFailure("http", "Amp could not report usage.")
        reply = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        text = reply.get("displayText")
        if not isinstance(text, str) or not text.strip():
            raise ProviderFailure("malformed", "Amp returned no usage text.")
        windows, credits, plan, account = parse_amp_display(text, time.time())
    except ProviderFailure as exc:
        if exc.kind == "expired":
            message = ("Amp rejected the saved key. Enter a new one under Settings → Providers." if origin == "key"
                       else "Amp rejected the CLI sign-in. Run `amp login` again.")
            return error_provider(provider_id, "expired", message)
        return failure_provider(provider_id, exc)
    result = base_provider(provider_id)
    result.update(plan=plan, account=account, source="Amp usage API", windows=windows, credits=credits)
    return result


# --------------------------------------------------------------- Kilo Code
#
# Kilo's prepaid credits and Kilo Pass come from the tRPC batch its web app calls. The token is the
# environment or saved key, else the one `kilo auth login` keeps.

KILO_PROCEDURES = ("user.getCreditBlocks", "kiloPass.getState")
KILO_PASS_TIERS = {"tier_19": "Starter", "tier_49": "Pro", "tier_199": "Expert"}
# Kilo keeps a pass after it is cancelled; its own client counts only these statuses as a live pass.
KILO_LIVE_PASS_STATUSES = ("active", "past_due", "trialing")


def kilo_usage_url() -> str:
    batch = json.dumps({str(index): {"json": None} for index in range(len(KILO_PROCEDURES))}, separators=(",", ":"))
    return ("https://app.kilo.ai/api/trpc/" + ",".join(KILO_PROCEDURES) + "?"
            + urllib.parse.urlencode({"batch": "1", "input": batch}))


def kilo_auth() -> Path:
    return data_home() / "kilo" / "auth.json"


def kilo_cli_token() -> str:
    """The access token in the Kilo CLI's auth.json, an OpenCode-style store under the data home."""
    try:
        saved = read_json(kilo_auth())
    except (OSError, ValueError, RecursionError):
        return ""
    entry = saved.get("kilo") if isinstance(saved, dict) else None
    token = entry.get("access") if isinstance(entry, dict) else None
    return token.strip() if isinstance(token, str) else ""


def kilo_result(entry: Any) -> Any:
    """One procedure's data from the batch; a refused or failed procedure raises."""
    if not isinstance(entry, dict):
        return None
    if isinstance(entry.get("error"), dict):
        text = json.dumps(entry["error"]).lower()
        if "unauthorized" in text or "forbidden" in text:
            raise ProviderFailure("expired", "Kilo rejected the token.")
        raise ProviderFailure("http", "Kilo could not report usage.")
    result = entry.get("result") if isinstance(entry.get("result"), dict) else {}
    data = result.get("data")
    if isinstance(data, dict) and "json" in data:
        return data["json"]
    return data if data is not None else result.get("json")


def parse_kilo_usage(payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str, bool]:
    """The prepaid credit balance (amounts are millionths of a dollar), the Kilo Pass month, and whether the pass
    has ended. An ended pass gives no month: its last one is not usable."""
    if isinstance(payload, dict):
        entries = [payload] if "result" in payload or "error" in payload \
            else [payload.get(str(index)) for index in range(len(KILO_PROCEDURES))]
    elif isinstance(payload, list):
        entries = payload
    else:
        raise ProviderFailure("malformed", "Kilo returned an unexpected usage payload.")
    blocks_data, pass_data = (kilo_result(entry) for entry in (list(entries) + [None, None])[:2])
    credits = None
    if isinstance(blocks_data, dict):
        blocks = [block for block in blocks_data.get("creditBlocks") or [] if isinstance(block, dict)] \
            if isinstance(blocks_data.get("creditBlocks"), list) else []
        amounts = [value for block in blocks if (value := number(block.get("amount_mUsd"))) is not None]
        balances = [value for block in blocks if (value := number(block.get("balance_mUsd"))) is not None]
        total = sum(amounts) / 1e6 if amounts else None
        remaining = sum(balances) / 1e6 if balances else None
        if remaining is None and (balance := number(blocks_data.get("totalBalance_mUsd"))) is not None:
            remaining = balance / 1e6
        if remaining is not None:
            remaining = max(0.0, remaining)
            credits = {"label": "Credits", "currency": "USD",
                       "used": round(max(0.0, total - remaining), 2) if total is not None else None, "limit": None,
                       "remaining": round(remaining, 2), "total": round(total, 2) if total is not None else None,
                       "unlimited": False, "resetCreditsAvailable": None, "spendable": round(remaining, 2), "spend": {}}
    windows, plan, ended = [], "", False
    subscription = pass_data.get("subscription") if isinstance(pass_data, dict) else None
    if isinstance(subscription, dict):
        status = subscription.get("status")
        status = status.strip().lower() if isinstance(status, str) else ""
        ended = status != "" and status not in KILO_LIVE_PASS_STATUSES
        base = number(subscription.get("currentPeriodBaseCreditsUsd"))
        bonus = max(0.0, number(subscription.get("currentPeriodBonusCreditsUsd")) or 0.0)
        spent = number(subscription.get("currentPeriodUsageUsd"))
        reset = next((stamp for key in ("nextBillingAt", "nextRenewalAt", "renewsAt", "renewAt")
                      if (stamp := utc_timestamp(subscription.get(key)))), None)
        if not ended and base is not None and spent is not None and base + bonus > 0:
            window = money_window("pass", "Kilo Pass · Monthly limit", max(0.0, spent), base + bonus, None, reset, now)
            window["windowSeconds"] = THIRTY_DAYS
            if bonus:
                window["detail"] = clean_message(f"{window['detail']} (includes ${bonus:.2f} bonus)")
            windows.append(window)
        tier = str(subscription.get("tier") or "").strip()
        plan = clean_message("Kilo Pass " + KILO_PASS_TIERS.get(tier, tier)) if tier else "Kilo Pass"
    if not windows and credits is None and not ended:
        raise ProviderFailure("malformed", "Kilo returned no credit balance.")
    return windows, credits, plan, ended


@provider_detector("kilo")
def detect_kilo() -> bool:
    return kilo_auth().is_file()


@provider_fetcher("kilo", keyed=True)
def fetch_kilo(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "kilo"
    try:
        token, origin = key_or_cli_token(provider_id, key_file, kilo_cli_token)
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    if not token:
        return error_provider(provider_id, "no_credentials",
                              "No Kilo sign-in was found. Run `kilo auth login` or add a key under Settings → Providers.")
    try:
        payload = http_json(kilo_usage_url(), {"Authorization": "Bearer " + token, "Accept": "application/json",
                                               "User-Agent": SIGNIN_USER_AGENT}, timeout)
        windows, credits, plan, ended = parse_kilo_usage(payload, time.time())
    except ProviderFailure as exc:
        if exc.kind == "expired":
            message = ("Kilo rejected the saved key. Enter a new one under Settings → Providers." if origin == "key"
                       else "Kilo rejected the CLI sign-in. Run `kilo auth login` again.")
            return error_provider(provider_id, "expired", message)
        return failure_provider(provider_id, exc)
    result = base_provider(provider_id)
    result.update(plan=plan, source="Kilo API", windows=windows, credits=credits)
    return mark_subscription_ended(result) if ended else result


# --------------------------------------------------------------- Codebuff
#
# Codebuff's credits come from its usage API. An API key reads only the credit balance; the session
# `codebuff login` saves also reads the subscription and its weekly limit.

CODEBUFF_API_BASE = "https://www.codebuff.com"


def codebuff_credentials() -> Path:
    # Codebuff was called Manicode, and the CLI still keeps its login under that name.
    return Path.home() / ".config" / "manicode" / "credentials.json"


def codebuff_cli_token() -> str:
    try:
        saved = read_json(codebuff_credentials())
    except (OSError, ValueError, RecursionError):
        return ""
    for entry in ((saved.get("default"), saved) if isinstance(saved, dict) else ()):
        token = entry.get("authToken") if isinstance(entry, dict) else None
        if isinstance(token, str) and token.strip():
            return token.strip()
    return ""


def parse_codebuff_usage(payload: Any) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """The credit quota as a window resetting at `next_quota_reset`; a balance without a quota as
    credits counted in Codebuff's own unit."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Codebuff returned an unexpected usage payload.")
    used, quota = first_number(payload, "usage", "used"), first_number(payload, "quota", "limit")
    left = first_number(payload, "remainingBalance", "remaining")
    if used is None and quota is not None and left is not None:
        used = quota - left
    if quota is not None and quota > 0 and used is not None:
        window = make_window("credits", "Credits", used / quota * 100, utc_timestamp(payload.get("next_quota_reset")),
                             None, f"{used:,.0f} of {quota:,.0f} credits")
        return [window], None
    if left is not None:
        return [], {"label": "Credits", "currency": "CREDITS", "used": used, "limit": None, "remaining": left,
                    "total": None, "unlimited": False, "resetCreditsAvailable": None,
                    "spendable": max(0.0, left), "spend": {}}
    raise ProviderFailure("malformed", "Codebuff returned no credit balance.")


def parse_codebuff_subscription(payload: Any) -> tuple[list[dict[str, Any]], str, str]:
    """The weekly limit, plan, and account from the subscription a CLI session can read."""
    if not isinstance(payload, dict):
        return [], "", ""
    subscription = payload.get("subscription") if isinstance(payload.get("subscription"), dict) else {}
    limits = payload.get("rateLimit") if isinstance(payload.get("rateLimit"), dict) else {}
    used, limit = first_number(limits, "weeklyUsed", "used"), first_number(limits, "weeklyLimit", "limit")
    windows = []
    if limit is not None and limit > 0:
        windows.append(make_window("weekly", "Weekly limit", max(0.0, used or 0.0) / limit * 100,
                                   utc_timestamp(limits.get("weeklyResetsAt")), SEVEN_DAYS))
    tier = next((value.strip() for value in (subscription.get("displayName"), payload.get("displayName"),
                                             subscription.get("tier"), payload.get("tier"))
                 if isinstance(value, str) and value.strip()), "")
    plan = tier if not tier or "codebuff" in tier.lower() else "Codebuff " + tier[:1].upper() + tier[1:]
    user = payload.get("user") if isinstance(payload.get("user"), dict) else {}
    email = payload.get("email") or user.get("email")
    return windows, clean_message(plan), clean_message(email) if isinstance(email, str) else ""


@provider_detector("codebuff")
def detect_codebuff() -> bool:
    return codebuff_credentials().is_file()


@provider_fetcher("codebuff", keyed=True)
def fetch_codebuff(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "codebuff"
    try:
        token, origin = key_or_cli_token(provider_id, key_file, codebuff_cli_token)
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    if not token:
        return error_provider(provider_id, "no_credentials",
                              "No Codebuff sign-in was found. Run `codebuff login` or add a key under Settings → Providers.")
    deadline = time.monotonic() + timeout
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json", "User-Agent": SIGNIN_USER_AGENT}
    try:
        # The API requires a client fingerprint; this one names the probe, as CodexBar's does.
        windows, credits = parse_codebuff_usage(http_json(CODEBUFF_API_BASE + "/api/v1/usage", headers,
                                                          time_left(deadline), {"fingerprintId": "quotatank-usage"}))
    except ProviderFailure as exc:
        if exc.kind == "expired":
            message = ("Codebuff rejected the saved key. Enter a new one under Settings → Providers." if origin == "key"
                       else "Codebuff rejected the CLI sign-in. Run `codebuff login` again.")
            return error_provider(provider_id, "expired", message)
        return failure_provider(provider_id, exc)
    plan = account = ""
    if origin == "cli":
        try:
            weekly, plan, account = parse_codebuff_subscription(http_json(
                CODEBUFF_API_BASE + "/api/user/subscription", headers, min(5.0, time_left(deadline))))
            windows += weekly
        except ProviderFailure:
            pass  # The subscription adds detail; the credits stand on their own.
    result = base_provider(provider_id)
    result.update(plan=plan, account=account, source="Codebuff API", windows=windows, credits=credits)
    return result


# --------------------------------------------------------------- Hugging Face
#
# Hugging Face reports this month's Inference Providers spend and, for accounts that have it, the
# ZeroGPU time quota. The token is the environment or saved key, else the one `hf auth login`
# saved; it needs Billing read access.

HF_API_BASE = "https://huggingface.co/api"


def huggingface_token_path() -> Path:
    """Where `hf auth login` saves the token: HF_TOKEN_PATH, else HF_HOME, else the XDG cache home."""
    override = os.environ.get("HF_TOKEN_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    hf_home = os.environ.get("HF_HOME", "").strip()
    return (Path(hf_home).expanduser() if hf_home else cache_home() / "huggingface") / "token"


def huggingface_cli_token() -> str:
    try:
        lines = read_text(huggingface_token_path()).splitlines()
    except (OSError, ValueError):
        return ""
    return lines[0].strip().strip("'\"").strip() if lines else ""


def parse_huggingface_usage(payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """This month's billed inference spend (what exceeds the included credit) as `credits`, and a
    window when a spending limit is set. Neither has a reset: the report's end date is only the
    end of the query (CodexBar huggingface.ts L221-222)."""
    usage = payload.get("usage") if isinstance(payload, dict) else None
    inference = usage.get("inferenceProviders") if isinstance(usage, dict) else None
    gross = number(inference.get("usedNanoUsd")) if isinstance(inference, dict) else None
    included = number(inference.get("includedNanoUsd")) if isinstance(inference, dict) else None
    if gross is None or included is None or gross < 0 or included < 0:
        raise ProviderFailure("malformed", "Hugging Face returned an unexpected billing report.")
    billed = round(max(0.0, gross - included) / 1e9, 2)
    limit = number(inference.get("limitNanoUsd"))
    limit = round(limit / 1e9, 2) if limit is not None and limit > 0 else None
    windows = [money_window("inference-limit", "Inference spending limit", billed, limit, None, None, now)] if limit else []
    credits = {"label": "Inference spend", "currency": "USD", "used": billed, "limit": limit, "remaining": None,
               "total": None, "unlimited": False, "resetCreditsAvailable": None, "spendable": None,
               "spend": {"monthly": billed}}
    return windows, credits


def parse_zero_gpu(payload: Any) -> dict[str, Any] | None:
    """ZeroGPU time (in seconds) used of the account's quota, with the quota's own reset."""
    total = number(payload.get("base")) if isinstance(payload, dict) else None
    left = number(payload.get("current")) if isinstance(payload, dict) else None
    if total is None or left is None or total <= 0 or left < 0:
        return None
    used = max(0.0, total - left)
    return make_window("zerogpu", "ZeroGPU", used / total * 100, utc_timestamp(payload.get("resetsAt")), None,
                       f"{used / 60:,.1f} of {total / 60:,.1f} GPU minutes")


@provider_detector("huggingface")
def detect_huggingface() -> bool:
    return huggingface_token_path().is_file()


@provider_fetcher("huggingface", keyed=True)
def fetch_huggingface(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "huggingface"
    try:
        token, origin = key_or_cli_token(provider_id, key_file, huggingface_cli_token)
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    if not token:
        return error_provider(provider_id, "no_credentials",
                              "No Hugging Face token was found. Run `hf auth login` or add one under Settings → Providers.")
    now = time.time()
    deadline = time.monotonic() + timeout
    month_start = datetime.fromtimestamp(now, timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    query = urllib.parse.urlencode({"startDate": int(month_start.timestamp()), "endDate": int(now)})
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json", "User-Agent": SIGNIN_USER_AGENT}
    try:
        windows, credits = parse_huggingface_usage(http_json(f"{HF_API_BASE}/settings/billing/usage-v2?{query}",
                                                             headers, time_left(deadline)), now)
    except ProviderFailure as exc:
        if exc.kind == "expired":
            message = ("Hugging Face rejected the saved token, or it lacks Billing read access. Enter a new one "
                       "under Settings → Providers." if origin == "key" else
                       "Hugging Face rejected the `hf auth login` token, or it lacks Billing read access. "
                       "Run `hf auth login` with a token that can read billing.")
            return error_provider(provider_id, "expired", message)
        return failure_provider(provider_id, exc)
    try:
        zero_gpu = parse_zero_gpu(http_json(HF_API_BASE + "/spaces/zero-gpu/quota", headers,
                                            min(2.0, time_left(deadline))))
    except ProviderFailure:
        zero_gpu = None  # ZeroGPU is optional; the billing report stands on its own.
    result = base_provider(provider_id)
    result.update(source="Hugging Face billing API", windows=windows + ([zero_gpu] if zero_gpu else []),
                  credits=credits)
    return result


# --------------------------------------------------------------- OpenRouter


OPENROUTER_API_BASE = "https://openrouter.ai/api/v1"
OPENROUTER_INTERVALS = {"daily": ONE_DAY, "weekly": SEVEN_DAYS, "monthly": THIRTY_DAYS}
OPENROUTER_INTERVAL_NAMES = {"daily": "Daily", "weekly": "Weekly", "monthly": "Monthly"}
OPENROUTER_BUDGET_NAMES = {
    "workspace_default_member": "member budget",
    "workspace_default_key": "key budget",
    "member": "member budget",
    "api_key": "key guardrail",
    "workspace": "workspace budget",
}
MAX_OPENROUTER_BUDGETS = 4


def next_utc_reset(interval: str, now: float) -> int | None:
    """Start of the next UTC day, week (Monday), or month: when OpenRouter's counters return to zero."""
    current = datetime.fromtimestamp(now, timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    if interval == "daily":
        return int(current.timestamp()) + ONE_DAY
    if interval == "weekly":
        return int(current.timestamp()) + (7 - current.weekday()) * ONE_DAY
    if interval == "monthly":
        year, month = (current.year + 1, 1) if current.month == 12 else (current.year, current.month + 1)
        return int(current.replace(year=year, month=month, day=1).timestamp())
    return None


def usd(value: Any) -> float | None:
    amount = number(value)
    return None if amount is None else round(amount, 2)


def money_window(window_id: str, label: str, spent: float, limit: float, interval: Any,
                 resets_at: Any, now: float) -> dict[str, Any]:
    interval = interval if isinstance(interval, str) else None
    seconds = OPENROUTER_INTERVALS.get(interval or "")
    resets = resets_at or (next_utc_reset(interval, now) if seconds else None)
    window = make_window(window_id, label, clamp(spent, 0.0, limit) / limit * 100.0, resets, seconds,
                         f"${clamp(spent, 0.0, limit):.2f} of ${limit:.2f}")
    window["unit"] = "usd"
    window["remainingAmount"] = round(max(0.0, limit - spent), 2)
    window["limitAmount"] = round(limit, 2)
    return window


def parse_openrouter(key_payload: Any, credits_payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    """Limits that reset become windows; the prepaid balance and spend become `credits` in USD."""
    data = key_payload.get("data") if isinstance(key_payload, dict) else None
    if key_payload is not None and not isinstance(data, dict):
        raise ProviderFailure("malformed", "OpenRouter returned unreadable key data.")
    data = data or {}
    windows: list[dict[str, Any]] = []
    limits_left: list[float] = []

    limit, left = number(data.get("limit")), number(data.get("limit_remaining"))
    if limit is not None and limit > 0 and left is not None:
        interval = data.get("limit_reset")
        prefix = OPENROUTER_INTERVAL_NAMES.get(interval if isinstance(interval, str) else "", "")
        windows.append(money_window("key", (prefix + " key limit").strip().capitalize(), limit - left, limit,
                                    interval, None, now))
        limits_left.append(max(0.0, left))

    budgets = data.get("budgets") if isinstance(data.get("budgets"), list) else []
    for budget in budgets[:MAX_OPENROUTER_BUDGETS]:
        if not isinstance(budget, dict) or budget.get("scope") == "key_limit":
            continue
        cap, spent = number(budget.get("limit_usd")), number(budget.get("spend_usd"))
        if cap is None or cap <= 0 or spent is None:
            continue
        interval = budget.get("reset_interval")
        prefix = OPENROUTER_INTERVAL_NAMES.get(interval if isinstance(interval, str) else "", "")
        name = OPENROUTER_BUDGET_NAMES.get(str(budget.get("scope")), "budget")
        windows.append(money_window("budget-" + str(budget.get("scope") or len(windows)),
                                    (prefix + " " + name).strip().capitalize(), spent, cap, interval,
                                    budget.get("resets_at"), now))
        limits_left.append(max(0.0, cap - spent))

    free = data.get("free_model_daily_requests")
    if isinstance(free, dict):
        cap, used = number(free.get("limit")), number(free.get("used"))
        if cap is not None and cap > 0 and used is not None and (used > 0 or data.get("is_free_tier") is True):
            windows.append(make_window("free", "Free model requests", clamp(used, 0.0, cap) / cap * 100.0,
                                       next_utc_reset("daily", now), ONE_DAY, f"{int(used)} of {int(cap)} today"))

    balance = total = spent_total = None
    credit_data = credits_payload.get("data") if isinstance(credits_payload, dict) else None
    if isinstance(credit_data, dict):
        total, spent_total = usd(credit_data.get("total_credits")), usd(credit_data.get("total_usage"))
        if total is not None and spent_total is not None:
            balance = round(total - spent_total, 2)
            limits_left.append(max(0.0, balance))

    spend = {name: usd(data.get("usage_" + name)) for name in ("daily", "weekly", "monthly")}
    credits = None
    if balance is not None or limits_left or any(value is not None for value in spend.values()):
        credits = {
            "label": "Balance",
            "currency": "USD",
            "used": spent_total,
            "limit": None,
            "remaining": balance,
            "total": total,
            "unlimited": False,
            "resetCreditsAvailable": None,
            # What can still be spent now: the lowest of the balance and every limit's allowance.
            "spendable": round(min(limits_left), 2) if limits_left else None,
            "spend": spend,
        }
    if data.get("is_management_key") is True or (key_payload is None and credits_payload is not None):
        plan = "Management key"
    elif data.get("is_free_tier") is True:
        plan = "Free tier"
    else:
        plan = "API key"
    return windows, credits, plan


@provider_fetcher("openrouter", keyed=True)
def fetch_openrouter(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "openrouter"
    try:
        token = provider_key("openrouter", key_file)
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    if not token:
        return error_provider(provider_id, "no_credentials",
                              "No OpenRouter key was found. Add one under Settings → Providers.")
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
    key_payload = credits_payload = None
    try:
        try:
            key_payload = http_json(OPENROUTER_API_BASE + "/key", headers, timeout)
        except ProviderFailure as exc:
            if exc.kind != "expired":
                raise
        # OpenRouter documents /credits as management-key only, but regular keys can read it too.
        # Always ask; a refusal (401/403) leaves the key's own limits and spend.
        try:
            credits_payload = http_json(OPENROUTER_API_BASE + "/credits", headers, timeout)
        except ProviderFailure as exc:
            if key_payload is not None and exc.kind == "expired":
                credits_payload = None
            else:
                raise
        windows, credits, plan = parse_openrouter(key_payload, credits_payload, time.time())
    except ProviderFailure as exc:
        if exc.kind == "expired":
            return error_provider(provider_id, "expired", "OpenRouter rejected the saved key. Enter a new one under Settings → Providers.")
        return failure_provider(provider_id, exc)

    result = base_provider(provider_id)
    result.update(plan=plan, source="OpenRouter API", windows=windows, credits=credits)
    if credits is None or credits.get("spendable") is None:
        result["notice"] = "OpenRouter did not share the account balance with this key, and the key has no spending limit. Save a management key to see the balance."
    return result

# ------------------------------------------------------------------ DeepSeek

DEEPSEEK_API_BASE = "https://api.deepseek.com"


def parse_deepseek(payload: Any) -> tuple[dict[str, Any], str]:
    """The platform balance becomes `credits`: prepaid money with no limits and no spend history.

    DeepSeek reports one balance per currency; the USD one is preferred, else the first. The
    amounts are strings in the API. A notice explains when the platform has stopped serving calls."""
    if not isinstance(payload, dict) or not isinstance(payload.get("balance_infos"), list):
        raise ProviderFailure("malformed", "DeepSeek returned unreadable balance data.")
    infos = [info for info in payload["balance_infos"] if isinstance(info, dict)]
    chosen = next((info for info in infos if str(info.get("currency") or "").upper() == "USD"), infos[0] if infos else None)
    balance = usd(chosen.get("total_balance")) if chosen else None
    if balance is None:
        raise ProviderFailure("malformed", "DeepSeek returned no balance for this key.")
    credits = {
        "label": "Balance",
        "currency": str(chosen.get("currency") or "USD").upper(),
        "used": None,
        "limit": None,
        "remaining": balance,
        "total": None,
        "unlimited": False,
        "resetCreditsAvailable": None,
        "spendable": max(0.0, balance),
        "spend": {},
        "granted": usd(chosen.get("granted_balance")),
        "toppedUp": usd(chosen.get("topped_up_balance")),
    }
    notice = "" if payload.get("is_available") is not False else "DeepSeek is refusing API calls until the balance is topped up."
    return credits, notice


@provider_fetcher("deepseek", keyed=True)
def fetch_deepseek(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "deepseek"
    try:
        token = provider_key("deepseek", key_file)
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    if not token:
        return error_provider(provider_id, "no_credentials",
                              "No DeepSeek key was found. Add one under Settings → Providers.")
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
    try:
        credits, notice = parse_deepseek(http_json(DEEPSEEK_API_BASE + "/user/balance", headers, timeout))
    except ProviderFailure as exc:
        if exc.kind == "expired":
            return error_provider(provider_id, "expired", "DeepSeek rejected the saved key. Enter a new one under Settings → Providers.")
        return failure_provider(provider_id, exc)
    result = base_provider(provider_id)
    result.update(plan="API key", source="DeepSeek API", credits=credits, notice=notice)
    return result


# --------------------------------------------------------------- API-key providers
#
# Helpers shared by the plan and balance collectors that follow. Each collector sends its key
# only to its own provider. A provider with separate international and China-mainland platforms
# (one company, two account systems, a key valid on only one) is asked internationally first.

KEYED_PERIODS = {
    300: ("session", "5-hour limit"),
    1440: ("daily", "Daily limit"),
    10080: ("weekly", "Weekly limit"),
    43200: ("monthly", "Monthly limit"),
}


def key_or_error(provider_id: str, key_file: Path | None, name: str) -> tuple[str, dict[str, Any] | None]:
    """The provider's key, or the result to return instead when the key is unreadable or missing."""
    try:
        token = provider_key(provider_id, key_file)
    except ProviderFailure as exc:
        return "", failure_provider(provider_id, exc)
    if not token:
        return "", error_provider(provider_id, "no_credentials",
                                  f"No {name} key was found. Add one under Settings → Providers.")
    return token, None


def keyed_error(provider_id: str, exc: ProviderFailure, name: str,
                fix: str = "Enter a new one under Settings → Providers.") -> dict[str, Any]:
    """A failed read as a result. A rejected key says which key to save, not how to sign in."""
    if exc.kind == "expired":
        return error_provider(provider_id, "expired", f"{name} rejected the saved key. {fix}")
    return failure_provider(provider_id, exc)


def bearer_headers(token: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + token, "Accept": "application/json"}


# A Cookie header as pasted from a browser's developer tools: the bare header, `Cookie: …`, or a
# whole "Copy as cURL" command (`-H 'Cookie: …'`, `-b '…'`). TypeSafe and Xiaomi MiMo take one.
COOKIE_PASTE_PATTERNS = (
    re.compile(r"-H\s*'Cookie:\s*([^']+)'", re.IGNORECASE),
    re.compile(r'-H\s*"Cookie:\s*([^"]+)"', re.IGNORECASE),
    re.compile(r"\bcookie:\s*'([^']+)'", re.IGNORECASE),
    re.compile(r'\bcookie:\s*"([^"]+)"', re.IGNORECASE),
    re.compile(r"\bcookie:\s*([^\r\n]+)", re.IGNORECASE),
    re.compile(r"(?:^|\s)(?:--cookie|-b)\s*'([^']+)'", re.IGNORECASE),
    re.compile(r'(?:^|\s)(?:--cookie|-b)\s*"([^"]+)"', re.IGNORECASE),
    re.compile(r"(?:^|\s)-b([^\s=]+=[^\s]+)", re.IGNORECASE),
    re.compile(r"(?:^|\s)(?:--cookie|-b)\s+([^\s]+)", re.IGNORECASE),
)


def pasted_cookie(token: str, name: str, page: str) -> str:
    """The Cookie header from a paste. curl commands, a `Cookie:` prefix, and wrapping quotes are accepted;
    `name` and `page` say whose header it is and where it is copied from when nothing usable is left."""
    value = token.strip()
    for pattern in COOKIE_PASTE_PATTERNS:
        match = pattern.search(value)
        if match and match.group(1).strip():
            value = match.group(1).strip()
            break
    if value[:7].lower() == "cookie:":
        value = value[7:].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    value = value.strip()
    if not value or any(ch < " " or ch > "~" for ch in value):
        raise ProviderFailure("no_credentials", f"{name} needs a nonempty single-line Cookie header from {page}.")
    return value


def first_accepting_host(hosts: tuple[str, ...], read: Callable[[str], Any]) -> tuple[str, Any]:
    """`read(host)` from the first host that accepts the key.

    Only a rejected key moves on to the next host. Any other failure is reported as it is, so a
    key that works is never sent to a platform it does not belong to."""
    for host in hosts[:-1]:
        try:
            return host, read(host)
        except ProviderFailure as exc:
            if exc.kind != "expired":
                raise
    return hosts[-1], read(hosts[-1])


def dict_list(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def amount_text(value: float) -> str:
    """1,234.5 rather than 1234.50: counts and flows read as quantities, not money."""
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def period_identity(minutes: int | None) -> tuple[str, str, int | None]:
    """Window id, label and length in seconds for a limit period given in minutes."""
    if minutes in KEYED_PERIODS:
        window_id, label = KEYED_PERIODS[minutes]
        return window_id, label, minutes * 60
    label, seconds = duration_label(minutes)
    return (f"limit-{minutes}m" if minutes else "limit"), label, seconds


def balance_credits(label: str, currency: str, remaining: float | None, spendable: float | None,
                    **extra: Any) -> dict[str, Any]:
    """`credits` shaped like parse_deepseek's. Plan providers pass spendable=None, so a side balance
    never turns their percentage chip into a money chip."""
    return {
        "label": label,
        "currency": currency,
        "used": None,
        "limit": None,
        "remaining": remaining,
        "total": None,
        "unlimited": False,
        "resetCreditsAvailable": None,
        "spendable": spendable,
        "spend": {},
        **extra,
    }


# --------------------------------------------------------------- Z.ai
#
# GLM Coding Plan meters from the monitor endpoint behind the Z.ai and BigModel usage dashboards.
# It has no public reference; CodexBar's zai.js and several Omarchy plugins read it. Z.ai
# (api.z.ai) and BigModel (open.bigmodel.cn) are the international and China-mainland platforms
# of the same company, Zhipu, and a key belongs to one of them.

ZAI_HOSTS = ("https://api.z.ai", "https://open.bigmodel.cn")
ZAI_QUOTA_PATH = "/api/monitor/usage/quota/limit"
# A limit's period is `number` × `unit`; the unit codes in minutes: day, hour, minute, week.
ZAI_UNIT_MINUTES = {1: 1440, 3: 60, 5: 1, 6: 10080}
ZAI_LIMIT_UNITS = {"TOKENS_LIMIT": "tokens", "CREDIT_LIMIT": "credits", "TIME_LIMIT": "tool calls"}
# Codes of a missing, invalid or expired key (docs.z.ai/api-reference/api-code). The monitor
# endpoint can also return them, or 401, inside an HTTP 200 body.
ZAI_REJECTED_CODES = (401, 403, 1000, 1001, 1003)


def zai_limit_usage(raw: dict[str, Any]) -> tuple[float | None, str]:
    """Used percent of one limit, and a count detail when the counts are given.

    `percentage` is a whole number. The limit size (`usage`) with the spent (`currentValue`) or
    left (`remaining`) count is more precise, so it wins when present."""
    size, spent, left = number(raw.get("usage")), number(raw.get("currentValue")), number(raw.get("remaining"))
    if size is not None and size > 0:
        if left is not None:
            spent = max(size - left, spent if spent is not None else size - left)
        if spent is not None:
            spent = clamp(spent, 0.0, size)
            return spent / size * 100.0, f"{amount_text(spent)} of {amount_text(size)} {ZAI_LIMIT_UNITS[raw['type']]}"
    return number(raw.get("percentage")), ""


def parse_zai(payload: Any, now: float) -> tuple[list[dict[str, Any]], str]:
    """The 5-hour and weekly token (or credit) windows, the monthly MCP tool allowance, and the plan.

    Each window's length comes from its unit and number rather than from its position."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Z.ai returned unreadable quota data.")
    code = number(payload.get("code"))
    if payload.get("success") is not True or code not in (None, 0, 200):
        if code in ZAI_REJECTED_CODES:
            raise ProviderFailure("expired", "Z.ai rejected the key.")
        raise ProviderFailure("http", "Z.ai could not report the Coding Plan quota.")
    data = payload.get("data")
    limits = data.get("limits") if isinstance(data, dict) else None
    if not isinstance(limits, list):
        raise ProviderFailure("malformed", "Z.ai returned unreadable quota data.")

    windows: list[dict[str, Any]] = []
    for raw in dict_list(limits):
        if not isinstance(raw.get("type"), str) or raw["type"] not in ZAI_LIMIT_UNITS:
            continue
        used, detail = zai_limit_usage(raw)
        if used is None:
            continue
        unit, count = number(raw.get("unit")), number(raw.get("number"))
        scale = ZAI_UNIT_MINUTES.get(int(unit)) if unit is not None and unit.is_integer() else None
        minutes = int(count) * scale if scale and count is not None and count > 0 and count.is_integer() else None
        reset = epoch_seconds(raw.get("nextResetTime"))
        if raw["type"] == "TIME_LIMIT":
            # The MCP tools (web search, web reader) have a monthly allowance, marked as unit 5, number 1.
            window_id, label, seconds = period_identity(43200 if (unit, count) == (5, 1) else minutes)
            window_id, label = "mcp", "MCP tools · " + label
        else:
            window_id, label, seconds = period_identity(minutes)
            # A 5-hour window cannot reset more than five hours from now; a later time is not trusted.
            if minutes == 300 and reset is not None and reset > now + FIVE_HOURS + 60:
                reset = None
        if any(window["id"] == window_id for window in windows):
            window_id = f"{window_id}-{len(windows)}"
        windows.append(make_window(window_id, label, used, reset, seconds, detail))

    names = (data.get(key) for key in ("planName", "plan", "plan_type", "packageName", "level"))
    plan = next((name.strip() for name in names if isinstance(name, str) and name.strip()), "")
    return windows, plan.capitalize() if plan.islower() else plan


@provider_fetcher("zai", keyed=True)
def fetch_zai(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "zai"
    token, missing = key_or_error(provider_id, key_file, "Z.ai")
    if missing:
        return missing
    now = time.time()
    try:
        host, (windows, plan) = first_accepting_host(
            ZAI_HOSTS, lambda host: parse_zai(http_json(host + ZAI_QUOTA_PATH, bearer_headers(token), timeout), now))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Z.ai")
    result = base_provider(provider_id)
    result.update(plan=plan, source="BigModel quota API" if host == ZAI_HOSTS[1] else "Z.ai quota API", windows=windows)
    if not windows:
        result["notice"] = "Z.ai reported no Coding Plan limits for this key."
    return result


# --------------------------------------------------------------- MiniMax
#
# Token Plan (formerly Coding Plan) quota, readable only with the plan's Subscription Key
# (`sk-cp-…`); pay-as-you-go keys (`sk-api-…`) cannot read it. Global and China-mainland accounts
# live on separate MiniMax hosts. Every answer is HTTP 200: failures, a rejected key included,
# are told by `base_resp.status_code`.

MINIMAX_HOSTS = ("https://api.minimax.io", "https://api.minimaxi.com")
MINIMAX_REMAINS_PATH = "/v1/token_plan/remains"
# 1004: no key; 2049: a key this host does not know, which a global key gets from the China host.
MINIMAX_REJECTED_CODES = (1004, 2049)
MINIMAX_LANES = (
    # remaining-percent prefix, window bounds, milliseconds left, id, label when the bounds are missing
    ("current_interval", "start_time", "end_time", "remains_time", "session", "5-hour limit"),
    ("current_weekly", "weekly_start_time", "weekly_end_time", "weekly_remains_time", "weekly", "Weekly limit"),
)


def minimax_subscription_key(key_file: Path | None) -> tuple[str, bool]:
    """The first Subscription Key among the environment and the saved key, and whether any key exists.

    Other tools read a pay-as-you-go key from MINIMAX_API_KEY; it must not hide a Subscription Key
    saved in widget settings, so every candidate is checked rather than only the first."""
    found = False
    for name in key_env_names("minimax"):
        value = os.environ.get(name, "").strip()
        if value.startswith("sk-cp-"):
            return value, True
        found = found or bool(value)
    path = key_file or provider_key_path("minimax")
    if key_file is not None or path.exists():
        value = read_private_key(path, "MiniMax key")
        if value.startswith("sk-cp-"):
            return value, True
        found = True
    return "", found


def parse_minimax(payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    """The 5-hour and weekly windows of the text bucket (`general`), the credit packs, and the plan.

    MiniMax reports the share that REMAINS, with window bounds in epoch milliseconds. A lane the
    plan does not include comes back as status 3 with 100% left and is skipped."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "MiniMax returned unreadable quota data.")
    data = payload["data"] if isinstance(payload.get("data"), dict) else payload
    base = payload.get("base_resp") if isinstance(payload.get("base_resp"), dict) else data.get("base_resp")
    status = number(base.get("status_code")) if isinstance(base, dict) else None
    if status:
        if status in MINIMAX_REJECTED_CODES or str(base.get("status_msg") or "").strip().lower() == "invalid api key":
            raise ProviderFailure("expired", "MiniMax rejected the key.")
        raise ProviderFailure("http", f"MiniMax reported error {status:.0f} for the quota request.")

    rows = dict_list(data.get("model_remains"))
    names = [str(row.get("model_name") or "").strip().lower() for row in rows]
    # The text bucket drives coding tools; video has its own lanes and is left out.
    text = next((row for row, name in zip(rows, names) if name == "general"), None) \
        or next((row for row, name in zip(rows, names) if name != "video"), None)
    if text is None:
        raise ProviderFailure("malformed", "MiniMax returned no Token Plan quota.")

    windows: list[dict[str, Any]] = []
    for prefix, start_key, end_key, left_key, window_id, fallback in MINIMAX_LANES:
        left = number(text.get(prefix + "_remaining_percent"))
        if left is None or (number(text.get(prefix + "_status")) == 3 and left >= 100):
            continue
        start, end = epoch_seconds(text.get(start_key)), epoch_seconds(text.get(end_key))
        seconds = end - start if start is not None and end is not None and end > start else None
        label = period_identity(seconds // 60)[1] if seconds and seconds % 60 == 0 else fallback
        reset = end if end is not None and end > now else None
        left_ms = number(text.get(left_key))
        if reset is None and left_ms is not None and left_ms > 0:
            reset = now + left_ms / 1000
        windows.append(make_window(window_id, label, 100.0 - left, reset, seconds))

    balances = (number(data.get(key)) for key in ("points_balance", "point_balance", "credits_balance", "credit_balance"))
    packs = next((value for value in balances if value is not None), None)
    credits = balance_credits("Credit packs", "CREDITS", packs, None) if packs is not None else None
    card = data.get("current_combo_card")
    titles = (data.get("current_subscribe_title"), data.get("plan_name"), data.get("combo_title"),
              data.get("current_plan_title"), card.get("title") if isinstance(card, dict) else None)
    plan = next((title.strip() for title in titles if isinstance(title, str) and title.strip()), "")
    return windows, credits, plan


@provider_fetcher("minimax", keyed=True)
def fetch_minimax(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "minimax"
    try:
        token, found = minimax_subscription_key(key_file)
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    if not found:
        return error_provider(provider_id, "no_credentials",
                              "No MiniMax key was found. Add one under Settings → Providers.")
    if not token:
        return error_provider(provider_id, "config",
                              "MiniMax limits need the Token Plan Subscription Key (sk-cp-…); a pay-as-you-go "
                              "API key cannot read them. Save it under Settings → Providers.")
    now = time.time()
    try:
        host, (windows, credits, plan) = first_accepting_host(
            MINIMAX_HOSTS,
            lambda host: parse_minimax(http_json(host + MINIMAX_REMAINS_PATH, bearer_headers(token), timeout), now))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "MiniMax", "Save the current Subscription Key under Settings → Providers.")
    result = base_provider(provider_id)
    result.update(plan=plan, source="MiniMax China API" if host == MINIMAX_HOSTS[1] else "MiniMax API",
                  windows=windows, credits=credits)
    if not windows:
        result["notice"] = "MiniMax reported no Token Plan limits for this key."
    return result


# --------------------------------------------------------------- Synthetic
#
# Synthetic's limits refill gradually instead of resetting at a set time: the 5-hour limit gets a
# few percent back at each tick and the weekly budget regenerates through the week. Their windows
# carry no reset time, so the next tick is never mistaken for a reset by pace estimates. Older
# accounts report a single `subscription` request limit with a renewal time instead.

SYNTHETIC_QUOTAS_URL = "https://api.synthetic.new/v2/quotas"


def synthetic_dollars(value: Any) -> float | None:
    return number(value.replace("$", "").replace(",", "")) if isinstance(value, str) else number(value)


def synthetic_used(raw: Any) -> float | None:
    """Used percent of one quota: from its remaining percent, else from its counts."""
    if not isinstance(raw, dict):
        return None
    left = number(raw.get("percentRemaining"))
    if left is not None:
        return 100.0 - left
    size = number(raw.get("max"))
    if size is None:
        size = number(raw.get("limit"))
    spent, remaining = number(raw.get("requests")), number(raw.get("remaining"))
    if spent is None and size is not None and remaining is not None:
        spent = size - remaining
    if size is None or size <= 0 or spent is None:
        return None
    return clamp(spent, 0.0, size) / size * 100.0


def parse_synthetic(payload: Any) -> tuple[list[dict[str, Any]], str, str]:
    """The rolling 5-hour and weekly windows (or the legacy request limit), the plan, and a notice."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Synthetic returned unreadable quota data.")
    root = payload["data"] if isinstance(payload.get("data"), dict) else payload
    windows: list[dict[str, Any]] = []
    rolling, weekly = root.get("rollingFiveHourLimit"), root.get("weeklyTokenLimit")
    used = synthetic_used(rolling)
    if used is not None:
        windows.append(make_window("session", "5-hour limit", used, None, FIVE_HOURS, "Refills gradually"))
    used = synthetic_used(weekly)
    if used is not None:
        size, left = synthetic_dollars(weekly.get("maxCredits")), synthetic_dollars(weekly.get("remainingCredits"))
        detail = "Refills gradually"
        if size is not None and size > 0 and left is not None:
            detail = f"${clamp(size - left, 0.0, size):.2f} of ${size:.2f} · refills gradually"
        windows.append(make_window("weekly", "Weekly limit", used, None, SEVEN_DAYS, detail))
    if not windows:
        legacy = root.get("subscription")
        used = synthetic_used(legacy)
        if used is not None:
            windows.append(make_window("subscription", "Request limit", used, legacy.get("renewsAt")))
    if not windows:
        raise ProviderFailure("malformed", "Synthetic returned no quota data.")
    names = (root.get(key) for key in ("plan", "planName"))
    plan = next((name.strip() for name in names if isinstance(name, str) and name.strip()), "")
    limited = isinstance(rolling, dict) and rolling.get("limited") is True
    return windows, plan, "Synthetic is holding requests until the 5-hour limit refills." if limited else ""


@provider_fetcher("synthetic", keyed=True)
def fetch_synthetic(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "synthetic"
    token, missing = key_or_error(provider_id, key_file, "Synthetic")
    if missing:
        return missing
    try:
        windows, plan, notice = parse_synthetic(http_json(SYNTHETIC_QUOTAS_URL, bearer_headers(token), timeout))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Synthetic")
    result = base_provider(provider_id)
    result.update(plan=plan, source="Synthetic API", windows=windows, notice=notice)
    return result


# --------------------------------------------------------------- Chutes
#
# Subscription caps as Chutes computes them (chutesai/chutes-api, `_get_subscription_usage`): a
# fixed 4-hour bucket aligned to UTC, and a monthly cycle from the subscription anchor. Usage and
# caps are measured at pay-as-you-go prices rather than charged, so only their share is shown.

CHUTES_USAGE_URL = "https://api.chutes.ai/users/me/subscription_usage"
CHUTES_PLANS = {10.0: "Plus", 20.0: "Pro"}


def chutes_time(value: Any) -> int | None:
    """Chutes stores subscription anchors in UTC and may send them without an offset."""
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return epoch_seconds(value)
        return int((parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).timestamp())
    return epoch_seconds(value)


def chutes_window(raw: Any, window_id: str, label: str, seconds: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    spent, cap = number(raw.get("usage")), number(raw.get("cap"))
    if spent is None or cap is None or cap <= 0:
        return None
    return make_window(window_id, label, clamp(spent, 0.0, cap) / cap * 100.0, chutes_time(raw.get("reset_at")), seconds)


def parse_chutes(payload: Any) -> tuple[list[dict[str, Any]], str, str]:
    """The 4-hour and monthly subscription windows, the plan, and a notice."""
    if not isinstance(payload, dict) or not isinstance(payload.get("subscription"), bool):
        raise ProviderFailure("malformed", "Chutes returned unreadable subscription usage.")
    if not payload["subscription"]:
        return [], "", "This Chutes account has no subscription, so it has no plan limits."
    windows: list[dict[str, Any]] = []
    four_hour = chutes_window(payload.get("four_hour"), "four-hour", "4-hour limit", 4 * 60 * 60)
    if four_hour:
        windows.append(four_hour)
    monthly = payload.get("monthly")
    if isinstance(monthly, dict):
        # The cycle runs from the anchor to the same day next month: 28 to 31 days.
        anchor, reset = chutes_time(payload.get("anchor_date")), chutes_time(monthly.get("reset_at"))
        period = reset - anchor if anchor is not None and reset is not None else 0
        window = chutes_window(monthly, "monthly", "Monthly limit",
                               period if 28 * ONE_DAY <= period <= 31 * ONE_DAY else THIRTY_DAYS)
        if window:
            windows.append(window)
    price = number(payload.get("monthly_price"))
    if payload.get("custom") is True:
        plan = "Custom plan"
    elif price is not None and price > 0:
        plan = CHUTES_PLANS.get(price, f"${price:g}/month plan")
    else:
        plan = ""
    return windows, plan, "" if windows else "Chutes reported no subscription limits for this account."


@provider_fetcher("chutes", keyed=True)
def fetch_chutes(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "chutes"
    token, missing = key_or_error(provider_id, key_file, "Chutes")
    if missing:
        return missing
    try:
        windows, plan, notice = parse_chutes(http_json(CHUTES_USAGE_URL, bearer_headers(token), timeout))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Chutes")
    result = base_provider(provider_id)
    result.update(plan=plan, source="Chutes API", windows=windows, notice=notice)
    return result


# --------------------------------------------------------------- Ollama Cloud
#
# docs.ollama.com/api/balance. Current plans include monthly credits in USD for a period with
# explicit bounds; legacy plans report session and weekly limits as the share remaining.
# Purchased credits are a separate balance that never resets.

OLLAMA_BALANCE_URL = "https://ollama.com/api/balance"


def parse_ollama(payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """The included-credit window (or the legacy limits) and the purchased balance."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Ollama returned unreadable balance data.")
    included, purchased = payload.get("included"), payload.get("purchased")
    windows: list[dict[str, Any]] = []
    if isinstance(included, dict):
        allowance, balance = usd(included.get("allowance_usd")), usd(included.get("balance_usd"))
        if allowance is not None and allowance > 0 and balance is not None:
            period = included.get("period") if isinstance(included.get("period"), dict) else {}
            start, end = epoch_seconds(period.get("from")), epoch_seconds(period.get("until"))
            window = money_window("monthly", "Monthly limit", allowance - balance, allowance, None, end, now)
            window["windowSeconds"] = end - start if start is not None and end is not None and end > start else THIRTY_DAYS
            windows.append(window)
        for key, label, seconds in (("session", "Session limit", None), ("weekly", "Weekly limit", SEVEN_DAYS)):
            legacy = included.get(key)
            left = number(legacy.get("remaining_percent")) if isinstance(legacy, dict) else None
            if left is not None:
                windows.append(make_window(key, label, 100.0 - left, legacy.get("resets_at"), seconds))
    bought = usd(purchased.get("balance_usd")) if isinstance(purchased, dict) else None
    credits = balance_credits("Purchased credits", "USD", bought, None) if bought is not None else None
    if not windows and credits is None:
        raise ProviderFailure("malformed", "Ollama returned unreadable balance data.")
    return windows, credits


@provider_fetcher("ollama", keyed=True)
def fetch_ollama(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "ollama"
    token, missing = key_or_error(provider_id, key_file, "Ollama")
    if missing:
        return missing
    try:
        windows, credits = parse_ollama(http_json(OLLAMA_BALANCE_URL, bearer_headers(token), timeout), time.time())
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Ollama")
    result = base_provider(provider_id)
    result.update(source="Ollama API", windows=windows, credits=credits)
    return result


# --------------------------------------------------------------- Warp
#
# The credit limit comes from the GraphQL operation the Warp app runs. The edge in front of it
# answers 429 unless the User-Agent looks like Warp's own client, so the request identifies as one.

WARP_GRAPHQL_URL = "https://app.warp.dev/graphql/v2?op=GetRequestLimitInfo"
WARP_USER_AGENT = "Warp/1.0"
WARP_QUERY = (
    "query GetRequestLimitInfo($requestContext: RequestContext!) {"
    " user(requestContext: $requestContext) { __typename ... on UserOutput { user {"
    " requestLimitInfo { isUnlimited nextRefreshTime requestLimit requestsUsedSinceLastRefresh }"
    " bonusGrants { requestCreditsGranted requestCreditsRemaining expiration }"
    " workspaces { bonusGrantsInfo { grants { requestCreditsGranted requestCreditsRemaining expiration } } }"
    " } } } }"
)


def parse_warp(payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    """The monthly credit window, add-on credits that have not expired, and a notice."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Warp returned unreadable credit data.")
    errors = dict_list(payload.get("errors"))
    if errors or payload.get("errors"):
        text = " ".join(str(error.get("message") or "") for error in errors).lower()
        if "unauthorized" in text or "unauthenticated" in text:
            raise ProviderFailure("expired", "Warp rejected the key.")
        raise ProviderFailure("http", "Warp could not report the credit limit.")
    data = payload.get("data")
    user = data.get("user") if isinstance(data, dict) else None
    account = user.get("user") if isinstance(user, dict) else None
    info = account.get("requestLimitInfo") if isinstance(account, dict) else None
    if not isinstance(info, dict):
        raise ProviderFailure("malformed", "Warp did not return the credit limit. "
                                           "Check that the saved key is a personal Warp API key.")

    windows: list[dict[str, Any]] = []
    notice = ""
    limit, used = number(info.get("requestLimit")), number(info.get("requestsUsedSinceLastRefresh"))
    if info.get("isUnlimited") is True:
        notice = "Warp reports unlimited credits on this plan."
    elif limit is not None and limit > 0 and used is not None:
        windows.append(make_window("monthly", "Monthly limit", clamp(used, 0.0, limit) / limit * 100.0,
                                   info.get("nextRefreshTime"), THIRTY_DAYS,
                                   f"{amount_text(used)} of {amount_text(limit)} credits"))
    else:
        notice = "Warp reported no credit limit for this key."

    # Add-on credits are spent after the monthly ones and expire instead of resetting.
    grants = dict_list(account.get("bonusGrants"))
    for workspace in dict_list(account.get("workspaces")):
        shared = workspace.get("bonusGrantsInfo")
        grants += dict_list(shared.get("grants") if isinstance(shared, dict) else None)
    counted = [(number(grant.get("requestCreditsGranted")), number(grant.get("requestCreditsRemaining")))
               for grant in grants if (epoch_seconds(grant.get("expiration")) or now + 1) > now]
    counted = [(granted, left) for granted, left in counted if left is not None]
    credits = None
    if counted:
        granted = [amount for amount, _ in counted]
        credits = balance_credits("Add-on credits", "CREDITS", sum(left for _, left in counted), None,
                                  total=None if None in granted else sum(granted))
    return windows, credits, notice


@provider_fetcher("warp", keyed=True)
def fetch_warp(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "warp"
    token, missing = key_or_error(provider_id, key_file, "Warp")
    if missing:
        return missing
    release = os.uname().release
    headers = {**bearer_headers(token), "User-Agent": WARP_USER_AGENT, "x-warp-client-id": "warp-app",
               "x-warp-os-category": "Linux", "x-warp-os-name": "Linux", "x-warp-os-version": release}
    body = {
        "query": WARP_QUERY,
        "variables": {"requestContext": {"clientContext": {},
                                         "osContext": {"category": "Linux", "name": "Linux", "version": release}}},
        "operationName": "GetRequestLimitInfo",
    }
    try:
        windows, credits, notice = parse_warp(http_json(WARP_GRAPHQL_URL, headers, timeout, body), time.time())
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Warp", "Create a personal API key in Warp and save it under Settings → Providers.")
    result = base_provider(provider_id)
    result.update(source="Warp API", windows=windows, credits=credits, notice=notice)
    return result


# --------------------------------------------------------------- ZenMux
#
# Subscription quota and pay-as-you-go balance from ZenMux's documented Management API, which
# accepts only Management API keys. The 5-hour and 7-day windows roll, with reset times given;
# the monthly cap has no usage figure, so it is not shown.

ZENMUX_API_BASE = "https://zenmux.ai/api/v1/management"
ZENMUX_WINDOWS = (
    ("quota_5_hour", "session", "5-hour limit", FIVE_HOURS),
    ("quota_7_day", "weekly", "Weekly limit", SEVEN_DAYS),
)


def zenmux_data(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict) or payload.get("success") is not True or not isinstance(payload.get("data"), dict):
        raise ProviderFailure("malformed", "ZenMux returned unreadable usage data.")
    return payload["data"]


def parse_zenmux(payload: Any) -> tuple[list[dict[str, Any]], str, str]:
    """The rolling windows, the plan tier, and a notice when the account is not in good standing."""
    data = zenmux_data(payload)
    windows: list[dict[str, Any]] = []
    for key, window_id, label, seconds in ZENMUX_WINDOWS:
        quota = data.get(key)
        fraction = number(quota.get("usage_percentage")) if isinstance(quota, dict) else None
        if fraction is None:
            continue
        spent, size = number(quota.get("used_flows")), number(quota.get("max_flows"))
        detail = f"{amount_text(spent)} of {amount_text(size)} flows" if spent is not None and size is not None else ""
        windows.append(make_window(window_id, label, fraction * 100.0, quota.get("resets_at"), seconds, detail))
    plan_info = data.get("plan")
    tier = plan_info.get("tier") if isinstance(plan_info, dict) else None
    plan = tier.strip().title() if isinstance(tier, str) else ""
    status = data.get("account_status")
    notice = ""
    if isinstance(status, str) and status.strip() and status.strip().lower() != "healthy":
        notice = clean_message(f"ZenMux reports this account as {status.strip().lower()}.")
    return windows, plan, notice


def parse_zenmux_balance(payload: Any) -> dict[str, Any] | None:
    data = zenmux_data(payload)
    total = usd(data.get("total_credits"))
    if total is None or str(data.get("currency") or "usd").lower() != "usd":
        return None
    return balance_credits("Pay-as-you-go credits", "USD", total, None)


@provider_fetcher("zenmux", keyed=True)
def fetch_zenmux(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "zenmux"
    token, missing = key_or_error(provider_id, key_file, "ZenMux")
    if missing:
        return missing
    headers = bearer_headers(token)
    try:
        windows, plan, notice = parse_zenmux(http_json(ZENMUX_API_BASE + "/subscription/detail", headers, timeout))
        try:
            credits = parse_zenmux_balance(http_json(ZENMUX_API_BASE + "/payg/balance", headers, timeout))
        except ProviderFailure as exc:
            # The balance is extra; only a rejected key outranks the quota already read.
            if exc.kind == "expired":
                raise
            credits = None
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "ZenMux",
                           "It needs a Management API key from the ZenMux console, saved under Settings → Providers.")
    result = base_provider(provider_id)
    result.update(plan=plan, source="ZenMux Management API", windows=windows, credits=credits, notice=notice)
    return result


# --------------------------------------------------------------- Cline
#
# ClinePass subscription limits: a rolling 5-hour window, the calendar week, and the calendar
# month (docs.cline.bot/getting-started/clinepass). Pay-as-you-go Cline credits are not part of it.

CLINE_USAGE_URL = "https://api.cline.bot/api/v1/users/me/plan/usage-limits"
CLINE_LIMITS = {
    "five_hour": ("session", "5-hour limit", FIVE_HOURS),
    "weekly": ("weekly", "Weekly limit", SEVEN_DAYS),
    "monthly": ("monthly", "Monthly limit", None),
}


def calendar_month_seconds(resets_at: int | None) -> int:
    """Length of the calendar month that ends at `resets_at` (UTC); 30 days when it is unknown."""
    if resets_at is None:
        return THIRTY_DAYS
    end = datetime.fromtimestamp(resets_at, timezone.utc)
    first = end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    previous = datetime.fromtimestamp(first.timestamp() - ONE_DAY, timezone.utc)
    start = end.replace(year=previous.year, month=previous.month, day=min(end.day, previous.day))
    return int(end.timestamp() - start.timestamp())


def parse_clinepass(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or payload.get("success") is not True:
        raise ProviderFailure("malformed", "Cline returned unreadable usage limits.")
    data = payload.get("data")
    limits = data.get("limits") if isinstance(data, dict) else None
    if not isinstance(limits, list):
        raise ProviderFailure("malformed", "Cline returned unreadable usage limits.")
    windows: list[dict[str, Any]] = []
    for raw in dict_list(limits):
        known = CLINE_LIMITS.get(raw["type"]) if isinstance(raw.get("type"), str) else None
        used = number(raw.get("percentUsed"))
        if known is None or used is None:
            continue
        window_id, label, seconds = known
        reset = epoch_seconds(raw.get("resetsAt"))
        windows.append(make_window(window_id, label, used, reset, seconds or calendar_month_seconds(reset)))
    return windows


@provider_fetcher("clinepass", keyed=True)
def fetch_clinepass(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "clinepass"
    token, missing = key_or_error(provider_id, key_file, "Cline")
    if missing:
        return missing
    try:
        windows = parse_clinepass(http_json(CLINE_USAGE_URL, bearer_headers(token), timeout))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Cline")
    result = base_provider(provider_id)
    result.update(plan="ClinePass" if windows else "", source="Cline API", windows=windows)
    if not windows:
        result["notice"] = "Cline reported no ClinePass limits; the account may not have a ClinePass subscription."
    return result


# --------------------------------------------------------------- Moonshot
#
# Account balance of the Kimi (Moonshot) open platform. International accounts (USD) and
# China-mainland accounts (CNY) are separate platforms of the same company; a key is valid on one.

MOONSHOT_HOSTS = ("https://api.moonshot.ai", "https://api.moonshot.cn")
MOONSHOT_BALANCE_PATH = "/v1/users/me/balance"


def parse_moonshot(payload: Any, currency: str) -> tuple[dict[str, Any], str]:
    """Available balance as spendable money; vouchers and cash are its two parts.

    Cash can go negative (owed); calls then run on vouchers, and stop once nothing is available."""
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise ProviderFailure("malformed", "Moonshot returned unreadable balance data.")
    if number(payload.get("code")) != 0 or payload.get("status") is not True:
        raise ProviderFailure("http", "Moonshot could not report the balance.")
    data = payload["data"]
    available, voucher, cash = (usd(data.get(key)) for key in ("available_balance", "voucher_balance", "cash_balance"))
    if available is None:
        raise ProviderFailure("malformed", "Moonshot returned no balance for this key.")
    credits = balance_credits("Balance", currency, available, max(0.0, available), granted=voucher, toppedUp=cash)
    notice = ""
    if available <= 0:
        notice = "Moonshot is refusing API calls until the balance is topped up."
    elif cash is not None and cash < 0:
        notice = f"Moonshot reports {abs(cash):.2f} {currency} owed; vouchers pay for calls until it is settled."
    return credits, notice


@provider_fetcher("moonshot", keyed=True)
def fetch_moonshot(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "moonshot"
    token, missing = key_or_error(provider_id, key_file, "Moonshot")
    if missing:
        return missing
    try:
        host, (credits, notice) = first_accepting_host(
            MOONSHOT_HOSTS,
            lambda host: parse_moonshot(http_json(host + MOONSHOT_BALANCE_PATH, bearer_headers(token), timeout),
                                        "CNY" if host == MOONSHOT_HOSTS[1] else "USD"))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Moonshot")
    result = base_provider(provider_id)
    result.update(plan="API key", source="Moonshot China API" if host == MOONSHOT_HOSTS[1] else "Moonshot API",
                  credits=credits, notice=notice)
    return result


# --------------------------------------------------------------- Venice
#
# docs.venice.ai billing balance, readable only with an Admin API key. Staked DIEM is a daily
# allowance that refreshes at 00:00 UTC and is spent first; earned, bundled (subscription) and
# prepaid USD credits are dollar balances spent after it, in that order.

VENICE_BALANCE_URL = "https://api.venice.ai/api/v1/billing/balance"


def parse_venice(payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    """Today's DIEM allowance as a daily window and the dollar credits as spendable money."""
    if not isinstance(payload, dict) or not isinstance(payload.get("canConsume"), bool) \
            or not isinstance(payload.get("balances"), dict):
        raise ProviderFailure("malformed", "Venice returned unreadable balance data.")
    balances = payload["balances"]
    windows: list[dict[str, Any]] = []
    diem, allocation = number(balances.get("diem")), number(payload.get("diemEpochAllocation"))
    if diem is not None and allocation is not None and allocation > 0:
        spent = clamp(allocation - diem, 0.0, allocation)
        windows.append(make_window("daily", "DIEM · Daily limit", spent / allocation * 100.0, next_utc_reset("daily", now),
                                   ONE_DAY, f"{amount_text(spent)} of {amount_text(allocation)} DIEM"))
    # Each dollar balance is null unless positive.
    dollars = {key: usd(balances.get(key)) for key in ("usd", "bundledCredits", "earnedCredits")}
    credits = None
    if any(value is not None for value in dollars.values()) or not windows:
        remaining = round(sum(value or 0.0 for value in dollars.values()), 2)
        granted = None if dollars["bundledCredits"] is None and dollars["earnedCredits"] is None \
            else round((dollars["bundledCredits"] or 0.0) + (dollars["earnedCredits"] or 0.0), 2)
        credits = balance_credits("Balance", "USD", remaining, remaining, granted=granted, toppedUp=dollars["usd"])
    notice = "" if payload["canConsume"] else "Venice has no balance left for API calls."
    return windows, credits, notice


@provider_fetcher("venice", keyed=True)
def fetch_venice(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "venice"
    token, missing = key_or_error(provider_id, key_file, "Venice")
    if missing:
        return missing
    try:
        windows, credits, notice = parse_venice(http_json(VENICE_BALANCE_URL, bearer_headers(token), timeout), time.time())
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Venice",
                           "The balance needs an Admin API key from venice.ai/settings/api, saved under Settings → Providers.")
    result = base_provider(provider_id)
    result.update(plan="API key", source="Venice API", windows=windows, credits=credits, notice=notice)
    return result


# --------------------------------------------------------------- DeepInfra
#
# Documented billing endpoints. A negative Stripe balance is prepaid money and a positive one is
# owed; usage since the last invoice (`recent`) is not yet deducted from it. The optional spending
# limit (USD) is set against that usage; DeepInfra does not say when it resets.

DEEPINFRA_API_BASE = "https://api.deepinfra.com"


def parse_deepinfra(checklist: Any, usage_payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any], str]:
    """The spending-limit window, the balance as spendable money, this month's spend, and a notice."""
    stripe = number(checklist.get("stripe_balance")) if isinstance(checklist, dict) else None
    recent = number(checklist.get("recent")) if isinstance(checklist, dict) else None
    if stripe is None or recent is None:
        raise ProviderFailure("malformed", "DeepInfra returned unreadable billing data.")
    recent = max(0.0, recent)
    available = round(-(stripe + recent), 2)
    windows: list[dict[str, Any]] = []
    allowances = [max(0.0, available)]
    limit = number(checklist.get("limit"))
    if limit is not None and limit > 0:
        windows.append(money_window("limit", "Spending limit", recent, limit, None, None, now))
        allowances.append(max(0.0, limit - recent))
    suspended = checklist.get("suspended") is True
    if suspended:
        allowances.append(0.0)
    # `total_cost` is in cents; with from=current the latest period is this month.
    months = [(str(month.get("period") or ""), number(month.get("total_cost")))
              for month in dict_list(usage_payload.get("months") if isinstance(usage_payload, dict) else None)]
    months = [month for month in months if month[1] is not None]
    spend = {"monthly": round(max(months)[1] / 100, 2)} if months else {}
    credits = balance_credits("Balance", "USD", available, round(min(allowances), 2), spend=spend)
    notice = ""
    if suspended:
        reason = checklist.get("suspend_reason")
        notice = clean_message("DeepInfra has suspended this account" +
                               (f" ({reason.replace('-', ' ')})." if isinstance(reason, str) and reason else "."))
    elif available < 0:
        notice = f"DeepInfra shows ${-available:.2f} owed."
    return windows, credits, notice


@provider_fetcher("deepinfra", keyed=True)
def fetch_deepinfra(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "deepinfra"
    token, missing = key_or_error(provider_id, key_file, "DeepInfra")
    if missing:
        return missing
    headers = bearer_headers(token)
    try:
        checklist = http_json(DEEPINFRA_API_BASE + "/payment/checklist?compute_owed=true", headers, timeout)
        try:
            usage_payload = http_json(DEEPINFRA_API_BASE + "/payment/usage?from=current", headers, timeout)
        except ProviderFailure:
            # Month-to-date spend is extra; the balance already read stands without it.
            usage_payload = None
        windows, credits, notice = parse_deepinfra(checklist, usage_payload, time.time())
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "DeepInfra")
    result = base_provider(provider_id)
    result.update(plan="API key", source="DeepInfra API", windows=windows, credits=credits, notice=notice)
    return result


# --------------------------------------------------------------- Vercel AI Gateway
#
# The team's AI Gateway credits (vercel.com/docs/ai-gateway/sdks-and-apis/rest-api): the
# remaining balance and lifetime spend, both decimal strings in USD. No limit or reset applies.

VERCEL_CREDITS_URL = "https://ai-gateway.vercel.sh/v1/credits"


def parse_vercel(payload: Any) -> dict[str, Any]:
    balance = usd(payload.get("balance")) if isinstance(payload, dict) else None
    if balance is None:
        raise ProviderFailure("malformed", "Vercel AI Gateway returned unreadable credit data.")
    spent = usd(payload.get("total_used"))
    return balance_credits("Balance", "USD", balance, max(0.0, balance),
                           used=spent if spent is not None and spent >= 0 else None)


@provider_fetcher("vercel", keyed=True)
def fetch_vercel(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "vercel"
    token, missing = key_or_error(provider_id, key_file, "Vercel AI Gateway")
    if missing:
        return missing
    try:
        credits = parse_vercel(http_json(VERCEL_CREDITS_URL, bearer_headers(token), timeout))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Vercel AI Gateway")
    result = base_provider(provider_id)
    result.update(plan="API key", source="Vercel AI Gateway API", credits=credits)
    return result


# --------------------------------------------------------------- Poe
#
# creator.poe.com Usage API: the current point balance, plan and add-on points together.

POE_BALANCE_URL = "https://api.poe.com/usage/current_balance"


def parse_poe(payload: Any) -> dict[str, Any]:
    points = number(payload.get("current_point_balance")) if isinstance(payload, dict) else None
    if points is None:
        raise ProviderFailure("malformed", "Poe returned unreadable balance data.")
    return balance_credits("Points", "POINTS", points, max(0.0, points))


@provider_fetcher("poe", keyed=True)
def fetch_poe(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "poe"
    token, missing = key_or_error(provider_id, key_file, "Poe")
    if missing:
        return missing
    try:
        credits = parse_poe(http_json(POE_BALANCE_URL, bearer_headers(token), timeout))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Poe")
    result = base_provider(provider_id)
    result.update(plan="API key", source="Poe API", credits=credits)
    return result


# --------------------------------------------------------------- Nous Portal
#
# Nous Portal account, read with the access token that Hermes Agent keeps for its Nous login
# (`hermes portal` signs in). Quotatank only reads that token. It never refreshes or writes
# it, because Hermes Agent owns the login.
# Source: CodexBar's nous.ts, NousSettingsReader.swift and NousUsageError.swift.

NOUS_ACCOUNT_PATH = "/api/oauth/account"
NOUS_DEFAULT_PORTAL = "https://portal.nousresearch.com"
NOUS_TRUSTED_DOMAIN = "nousresearch.com"
NOUS_TOKEN_ENV = "NOUS_PORTAL_ACCESS_TOKEN"
NOUS_PORTAL_ENVS = ("NOUS_PORTAL_BASE_URL", "HERMES_PORTAL_BASE_URL")
# A token this close to expiry counts as expired, so a request never races the portal's clock.
NOUS_EXPIRY_MARGIN_SECONDS = 60
NOUS_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def json_number(value: Any) -> float | None:
    """`number` for a JSON number. Booleans, text and integers too large for a float give None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return number(value)
    except OverflowError:
        return None


def reset_epoch(seconds: float | None) -> int | None:
    """Epoch seconds usable as a reset time, or None. Larger values are dropped, since `epoch_seconds`
    reads numbers above 1e10 as milliseconds. The Muse Code section uses this too."""
    if seconds is None or not 0 < seconds <= 10_000_000_000:
        return None
    return int(seconds)


def unquoted(raw: str | None) -> str:
    """Trimmed text with one matching pair of quotes removed, as Hermes writes them."""
    text = (raw or "").strip()
    if text[:1] in ("'", '"') and text[-1:] == text[:1]:
        text = text[1:-1].strip()
    return text


def hermes_home() -> Path:
    override = os.environ.get("HERMES_HOME", "").strip()
    return Path(override).expanduser() if override else Path.home() / ".hermes"


def nous_auth_files() -> list[Path]:
    """Hermes Agent's auth file for this home, then the copy it shares across profiles."""
    home = hermes_home()
    return [home / "auth.json", home / "shared" / "nous_auth.json"]


def nous_origin(raw: str) -> str:
    """`raw` as an https origin with no trailing slash, or "" for anything else: credentials, a path,
    a query, a fragment, or a scheme other than https."""
    text = raw.strip().rstrip("/")
    try:
        parts = urllib.parse.urlsplit(text)
        _ = parts.port  # Raises ValueError for a malformed or out-of-range port.
    except ValueError:
        return ""
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        return ""
    if parts.path or parts.query or parts.fragment:
        return ""
    return f"https://{parts.netloc}"


def nous_portal(stored: str | None) -> tuple[str, str]:
    """The origin to send the token to, and the stored host the trusted-domain rule refused (or "").
    An https environment override wins; then the stored portal when it sits on nousresearch.com."""
    for name in NOUS_PORTAL_ENVS:
        origin = nous_origin(os.environ.get(name, ""))
        if origin:
            return origin, ""
    origin = nous_origin(stored) if isinstance(stored, str) else ""
    if not origin:
        return NOUS_DEFAULT_PORTAL, ""
    host = urllib.parse.urlsplit(origin).hostname or ""
    if host == NOUS_TRUSTED_DOMAIN or host.endswith("." + NOUS_TRUSTED_DOMAIN):
        return origin, ""
    return NOUS_DEFAULT_PORTAL, host


def nous_time(value: Any) -> int | None:
    """Epoch seconds from an ISO-8601 string in a Hermes file; anything else is unknown."""
    return utc_timestamp(value) if isinstance(value, str) else None


def nous_jwt_expiry(token: str) -> int | None:
    """The `exp` claim of a JWT access token, read without checking its signature."""
    exp = json_number(jwt_claims(token).get("exp"))
    return None if exp is None else int(exp)


def nous_stored(state: Any) -> dict[str, Any] | None:
    """The token and its metadata from one Hermes state object; None when it holds no token."""
    if not isinstance(state, dict) or not isinstance(state.get("access_token"), str):
        return None
    token = state["access_token"].strip()
    if not token:
        return None
    portal = state.get("portal_base_url")
    expires = nous_time(state.get("expires_at"))
    return {
        "token": token,
        "portal": portal if isinstance(portal, str) else None,
        "expires": expires if expires is not None else nous_jwt_expiry(token),
    }


def nous_file_credential(path: Path) -> dict[str, Any] | None:
    """The Nous token in one Hermes auth file. Hermes writes three shapes, and the first that holds a
    token wins: `providers.nous`; then the `credential_pool.nous` entry Hermes uses (latest agent-key
    expiry, then latest access expiry, then lowest priority number); then the root object itself."""
    root = read_json(path)
    if not isinstance(root, dict):
        return None
    providers = root.get("providers")
    stored = nous_stored(providers.get("nous")) if isinstance(providers, dict) else None
    if stored:
        return stored
    pool = root.get("credential_pool")
    entries = pool.get("nous") if isinstance(pool, dict) else None
    ranked = []
    for entry in entries if isinstance(entries, list) else []:
        stored = nous_stored(entry)
        if stored:
            priority = json_number(entry.get("priority")) or 0.0
            key = (nous_time(entry.get("agent_key_expires_at")) or 0, stored["expires"] or 0, -priority)
            ranked.append((key, stored))
    if ranked:
        return max(ranked, key=lambda item: item[0])[1]
    return nous_stored(root)


@provider_detector("nous")
def detect_nous() -> bool:
    if unquoted(os.environ.get(NOUS_TOKEN_ENV)):
        return True
    for path in nous_auth_files():
        try:
            if path.is_file() and nous_file_credential(path):
                return True
        except (OSError, ValueError, RecursionError):
            continue
    return False


def resolve_nous_token(now: float) -> dict[str, Any]:
    """The token to send, with the portal recorded beside it. The environment wins; otherwise the first
    Hermes auth file holding a live token. An expired token is refused here, before any request."""
    token = unquoted(os.environ.get(NOUS_TOKEN_ENV))
    if token:
        expires = nous_jwt_expiry(token)
        if expires is not None and expires - NOUS_EXPIRY_MARGIN_SECONDS <= now:
            raise ProviderFailure(
                "expired",
                f"{NOUS_TOKEN_ENV} has expired. Export a fresh token or unset it to use the Hermes Agent login.",
            )
        return {"token": token, "portal": None, "expires": expires}
    files = nous_auth_files()
    found_file = False
    expired_path: Path | None = None
    for path in files:
        if not path.is_file():
            continue
        found_file = True
        try:
            stored = nous_file_credential(path)
        except (OSError, ValueError, RecursionError):
            continue
        if stored is None:
            continue
        if stored["expires"] is not None and stored["expires"] - NOUS_EXPIRY_MARGIN_SECONDS <= now:
            expired_path = expired_path or path
            continue
        return stored
    if expired_path is not None:
        raise ProviderFailure(
            "expired",
            f"Nous Portal access token in {expired_path} has expired. Run `hermes` so Hermes Agent refreshes it.",
        )
    if found_file:
        raise ProviderFailure(
            "no_credentials",
            f"Hermes auth file at {files[0]} has no Nous Portal access token. Run `hermes portal` to sign in.",
        )
    raise ProviderFailure(
        "no_credentials",
        "Nous Portal login not found. Run `hermes portal` to sign in, or set NOUS_PORTAL_ACCESS_TOKEN.",
    )


@provider_fetcher("nous")
def fetch_nous(timeout: float) -> dict[str, Any]:
    provider_id = "nous"
    try:
        credential = resolve_nous_token(time.time())
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    origin, rejected_host = nous_portal(credential["portal"])
    headers = {**bearer_headers(credential["token"]), "User-Agent": SIGNIN_USER_AGENT}
    try:
        parsed = parse_nous_account(http_json(origin + NOUS_ACCOUNT_PATH, headers, timeout))
    except ProviderFailure as exc:
        if exc.kind == "expired":
            return error_provider(
                provider_id,
                "expired",
                "Nous Portal rejected the access token. Run `hermes portal` to sign in again.",
            )
        return failure_provider(provider_id, exc)
    result = base_provider(provider_id)
    result.update(parsed, source="Nous Portal account API")
    if rejected_host:
        note = f"Ignored the stored Nous Portal address on {rejected_host}; using {NOUS_DEFAULT_PORTAL}."
        result["notice"] = f"{note} {result['notice']}".strip()
    return result


def nous_object(value: Any, field: str) -> dict[str, Any]:
    """A JSON object field: null is an empty object; any other type is a malformed response."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ProviderFailure("malformed", f"Invalid Nous Portal account response: {field}")
    return value


def nous_amount(value: Any, field: str) -> float | None:
    """A credit amount: a JSON number or a decimal string. Null or absent is unknown."""
    if value is None:
        return None
    if isinstance(value, str) and NOUS_DECIMAL.fullmatch(value.strip()):
        amount = number(float(value.strip()))
    else:
        amount = json_number(value)
    if amount is None:
        raise ProviderFailure("malformed", f"Invalid Nous Portal account response: {field}")
    return amount


def nous_text(value: Any) -> str:
    """Trimmed display text; anything that is not text reads as empty."""
    return clean_message(value).strip() if isinstance(value, str) else ""


def parse_nous_account(root: Any) -> dict[str, Any]:
    """Plan, account, the monthly-credits window and the balance from the Nous Portal account response."""
    root = nous_object(root, "expected an object")
    if root.get("error"):
        raise ProviderFailure("http", "Nous Portal account endpoint reported an error.")
    subscription = nous_object(root.get("subscription"), "subscription")
    access = nous_object(root.get("paid_service_access"), "paid_service_access")
    user = nous_object(root.get("user"), "user")
    monthly = nous_amount(subscription.get("monthly_credits"), "monthly_credits")
    if monthly is not None and monthly < 0:
        raise ProviderFailure("malformed", "Invalid Nous Portal account response: monthly_credits")
    remaining = nous_amount(subscription.get("credits_remaining"), "credits_remaining")
    if remaining is None:
        remaining = nous_amount(access.get("subscription_credits_remaining"), "subscription_credits_remaining")
    rollover = nous_amount(subscription.get("rollover_credits"), "rollover_credits")
    purchased = nous_amount(root.get("purchased_credits_remaining"), "purchased_credits_remaining")
    if purchased is None:
        purchased = nous_amount(access.get("purchased_credits_remaining"), "purchased_credits_remaining")
    total = nous_amount(access.get("total_usable_credits"), "total_usable_credits")
    if all(amount is None for amount in (monthly, remaining, rollover, purchased, total)):
        raise ProviderFailure("malformed", "Invalid Nous Portal account response: no credit amounts")
    ends = subscription.get("current_period_end")
    reset = None
    if ends is not None:
        ends_at = utc_timestamp(ends) if isinstance(ends, str) else None
        if ends_at is None:
            raise ProviderFailure("malformed", "Invalid Nous Portal account response: current_period_end")
        reset = reset_epoch(ends_at)
    windows = []
    if monthly is not None and monthly > 0 and remaining is not None:
        left = max(0.0, remaining)
        used = max(0.0, monthly - left) / monthly * 100
        detail = f"${left:,.2f} of ${monthly:,.2f} left"
        if rollover is not None and rollover > 0:
            detail += f", ${rollover:,.2f} rollover"
        windows.append(make_window("monthly", "Monthly credits", used, reset, None, detail))
    balance = total if total is not None else purchased
    credits = None
    if balance is not None:
        amount = round(max(0.0, balance), 2)
        label = "Total usable credits" if total is not None else "Top-up credits"
        credits = balance_credits(label, "USD", amount, None if windows else amount)
    plan = nous_text(subscription.get("plan"))
    if not plan and access.get("has_active_subscription") is True:
        plan = "Subscription"
    notice = "" if windows or credits else "Nous Portal reports no credits to show on this login."
    return {
        "plan": plan,
        "account": nous_text(user.get("email")),
        "windows": windows,
        "credits": credits,
        "notice": notice,
    }

# --------------------------------------------------------------- Muse Code
#
# Muse Code subscription quota, read with the device-code login that `muse login` saves in
# ~/.config/muse/auth.json. Quotatank only reads that token; it never signs in or refreshes it.
# Source: CodexBar's muse.ts, MuseCredentials.swift and MuseUsageError.swift. CodexBar also reads a
# macOS Keychain copy of the login; Linux has no such store, so only the file is read.

MUSE_KEY_URL = "https://api.meta.ai/muse-code/key"
MUSE_API_VERSION = "1.0.0"
# Device-code logins. Any other token is refused as needing a new login, as CodexBar does.
MUSE_DEVICE_TOKEN_PREFIX = "dca:"
MUSE_WEEK_MINUTES = 10080
MUSE_MAX_SAFE_INTEGER = 9_007_199_254_740_991


def muse_auth_path() -> Path:
    """Muse Code 1.4's config root is `$XDG_CONFIG_HOME/muse`, else `~/.config/muse` (from the CLI's
    own help text); `MUSE_AUTH_PATH` names the file directly."""
    override = os.environ.get("MUSE_AUTH_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    config = os.environ.get("XDG_CONFIG_HOME", "").strip()
    return (Path(config).expanduser() if config else Path.home() / ".config") / "muse" / "auth.json"


def muse_login(path: Path) -> tuple[str, bool]:
    """The inline access token and whether the login uses OAuth, read from Muse Code's auth file."""
    root = read_json(path)
    providers = root.get("providers") if isinstance(root, dict) else None
    meta = providers.get("meta") if isinstance(providers, dict) else None
    if not isinstance(meta, dict):
        return "", False
    token = meta.get("access_token")
    mechanism = meta.get("mechanism")
    oauth = isinstance(mechanism, str) and mechanism.lower() == "oauth"
    return (token.strip() if isinstance(token, str) else ""), oauth


@provider_detector("muse")
def detect_muse() -> bool:
    try:
        token, oauth = muse_login(muse_auth_path())
    except (OSError, ValueError, RecursionError):
        return False
    return bool(token or oauth)


def muse_object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ProviderFailure("malformed", f"Invalid Muse Code subscription response: {field}")
    return value


def muse_text(value: Any, field: str) -> str:
    """Trimmed text; null or absent is "", and any other type is a malformed response."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ProviderFailure("malformed", f"Invalid Muse Code subscription response: {field}")
    return clean_message(value).strip()


def muse_number(value: Any, field: str) -> float:
    """A finite JSON number; text and booleans are malformed."""
    amount = json_number(value)
    if amount is None:
        raise ProviderFailure("malformed", f"Invalid Muse Code subscription response: {field}")
    return amount


def muse_reset(value: Any) -> int | None:
    return None if value is None else reset_epoch(muse_number(value, "resets_at"))


def parse_muse_key(root: Any) -> dict[str, Any]:
    """Plan, account and the primary and weekly windows from the Muse Code key response. A login with
    no quota figures is kept with a notice. Payment and subscription problems are config failures: the
    login works, but the account needs setting up."""
    root = muse_object(root, "expected a response object")
    for key in ("require_payment", "is_subs_active"):
        if root.get(key) is not None and not isinstance(root[key], bool):
            raise ProviderFailure("malformed", f"Invalid Muse Code subscription response: {key}")
    if root.get("require_payment") is True:
        raise ProviderFailure(
            "config", "Muse Code requires a payment method. Finish billing at https://dev.meta.ai"
        )
    if root.get("is_subs_active") is not True:
        raise ProviderFailure("config", "No Muse Code subscription is active on this login.")
    plan = muse_text(root.get("subs_tier_name"), "subs_tier_name")
    account = muse_text(root.get("user_email"), "user_email")
    if root.get("subs_usage") is None:
        return {
            "plan": plan,
            "account": account,
            "windows": [],
            "notice": "Muse Code's login response has no quota figures; browser quota is not read here.",
        }
    usage = muse_object(root["subs_usage"], "subs_usage")
    window = muse_object(usage.get("window"), "missing subscription window")
    # Muse's plan page lists a weekly limit only for some tiers, and oh-my-pi reads it as optional.
    weekly = None if usage.get("weekly") is None else muse_object(usage["weekly"], "weekly window")
    # Rounded half up, as CodexBar's Math.round does; only a positive whole length is a window.
    minutes = int(muse_number(window.get("window_duration_mins"), "window_duration_mins") + 0.5)
    if not 0 < minutes <= MUSE_MAX_SAFE_INTEGER:
        raise ProviderFailure("malformed", "Invalid Muse Code subscription response: window_duration_mins")
    primary_id, primary_label, primary_seconds = period_identity(minutes)
    weekly_id, weekly_label, weekly_seconds = period_identity(MUSE_WEEK_MINUTES)
    windows = [
        make_window(
            primary_id,
            primary_label,
            muse_number(window.get("used_percent"), "window.used_percent"),
            muse_reset(window.get("resets_at")),
            primary_seconds,
        ),
    ]
    if weekly is not None:
        windows.append(make_window(
            weekly_id,
            weekly_label,
            muse_number(weekly.get("used_percent"), "weekly.used_percent"),
            muse_reset(weekly.get("resets_at")),
            weekly_seconds,
        ))
    return {"plan": plan, "account": account, "windows": windows, "notice": ""}


@provider_fetcher("muse")
def fetch_muse(timeout: float) -> dict[str, Any]:
    provider_id = "muse"
    try:
        token, oauth = muse_login(muse_auth_path())
    except FileNotFoundError:
        return error_provider(provider_id, "no_credentials", "Muse Code login not found. Run `muse login`.")
    except (OSError, ValueError, RecursionError):
        return error_provider(
            provider_id, "no_credentials", "The Muse Code login file could not be read. Run `muse login` again."
        )
    if not token:
        message = (
            "Muse Code's login has no token in the auth file Quotatank reads. Run `muse login` again."
            if oauth
            else "Muse Code login not found. Run `muse login`."
        )
        return error_provider(provider_id, "no_credentials", message)
    if not token.startswith(MUSE_DEVICE_TOKEN_PREFIX):
        return error_provider(provider_id, "expired", "Muse Code requires a device-code login. Run `muse login` again.")
    headers = {**bearer_headers(token), "x-api-version": MUSE_API_VERSION, "User-Agent": SIGNIN_USER_AGENT}
    try:
        parsed = parse_muse_key(http_json(MUSE_KEY_URL, headers, timeout, body={}))
    except ProviderFailure as exc:
        if exc.kind == "expired":
            return error_provider(provider_id, "expired", "Muse Code login was rejected. Run `muse login` again.")
        return failure_provider(provider_id, exc)
    result = base_provider(provider_id)
    result.update(parsed, source="Muse Code API")
    return result

# --------------------------------------------------------------- Alibaba Coding Plan
#
# Coding Plan quota from the instance query CodexBar sends with an API key (Sources/CodexBarCore/Providers/
# Alibaba/AlibabaCodingPlanUsageFetcher.swift, AlibabaCodingPlanAPIRegion.swift). The international gateway is
# asked first; the China gateway only when the first rejects the key. CodexBar's console-cookie path is not ported.

ALIBABA_ACTION = "zeldaEasy.broadscope-bailian.codingPlan.queryCodingPlanInstanceInfoV2"
# gateway: (currentRegionId, commodityCode, dashboard referer, source label)
ALIBABA_GATEWAYS = {
    "https://modelstudio.console.alibabacloud.com": (
        "ap-southeast-1",
        "sfm_codingplan_public_intl",
        "https://modelstudio.console.alibabacloud.com/ap-southeast-1/?tab=coding-plan#/efm/coding_plan",
        "Model Studio API",
    ),
    "https://bailian.console.aliyun.com": (
        "cn-beijing",
        "sfm_codingplan_public_cn",
        "https://bailian.console.aliyun.com/cn-beijing/?tab=model#/efm/coding_plan",
        "Bailian China API",
    ),
}
# CodexBar's browser-like agent for these console calls.
ALIBABA_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/143.0.0.0 Safari/537.36"
)
ALIBABA_FIVE_HOURS = 5 * 60 * 60
ALIBABA_INSTANCE_KEYS = ("codingPlanInstanceInfos", "coding_plan_instance_infos")
ALIBABA_QUOTA_KEYS = ("codingPlanQuotaInfo", "coding_plan_quota_info")
ALIBABA_PLAN_KEYS = ("planName", "plan_name", "instanceName", "instance_name", "packageName", "package_name")
ALIBABA_ACTIVE_STATUSES = ("VALID", "ACTIVE")
ALIBABA_DEAD_STATUSES = ("EXPIRED", "INVALID", "INACTIVE", "DISABLED", "TERMINATED", "STOPPED")
# (window id, label, seconds, used keys, total keys, next-refresh keys) inside codingPlanQuotaInfo.
ALIBABA_QUOTA_WINDOWS = (
    (
        "session",
        "5-hour limit",
        ALIBABA_FIVE_HOURS,
        ("per5HourUsedQuota", "perFiveHourUsedQuota"),
        ("per5HourTotalQuota", "perFiveHourTotalQuota"),
        ("per5HourQuotaNextRefreshTime", "perFiveHourQuotaNextRefreshTime"),
    ),
    (
        "weekly",
        "Weekly limit",
        7 * 24 * 60 * 60,
        ("perWeekUsedQuota",),
        ("perWeekTotalQuota",),
        ("perWeekQuotaNextRefreshTime",),
    ),
    (
        "monthly",
        "Monthly limit",
        30 * 24 * 60 * 60,
        ("perBillMonthUsedQuota", "perMonthUsedQuota"),
        ("perBillMonthTotalQuota", "perMonthTotalQuota"),
        ("perBillMonthQuotaNextRefreshTime", "perMonthQuotaNextRefreshTime"),
    ),
)
ALIBABA_WINDOW_KEYS = tuple(key for window in ALIBABA_QUOTA_WINDOWS for key in window[3] + window[4])


def alibaba_text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    return value.strip() or None


def alibaba_int(value: Any) -> int | None:
    numeric = number(value)
    return None if numeric is None else int(numeric)


def alibaba_flag(value: Any) -> bool | None:
    text = alibaba_text(value)
    if text is None:
        return value if isinstance(value, bool) else None
    return {"true": True, "false": False}.get(text.lower())


def alibaba_dict(value: Any) -> dict[str, Any] | None:
    return value if isinstance(value, dict) else None


def alibaba_list(value: Any) -> list[Any] | None:
    return value if isinstance(value, list) else None


def alibaba_expand(value: Any) -> Any:
    """Decode JSON the API wrapped in a string, at any depth."""
    if isinstance(value, str) and value.strip().startswith(("{", "[")):
        try:
            return alibaba_expand(json.loads(value))
        except (ValueError, RecursionError):
            return value
    if isinstance(value, dict):
        return {key: alibaba_expand(item) for key, item in value.items()}
    if isinstance(value, list):
        return [alibaba_expand(item) for item in value]
    return value


def alibaba_direct(keys: tuple[str, ...], node: dict[str, Any], transform: Callable[[Any], Any]) -> Any:
    """The first of `keys` on this object whose value `transform` accepts."""
    for key in keys:
        found = transform(node.get(key))
        if found is not None:
            return found
    return None


def alibaba_find_dict(
    value: Any, accept: Callable[[dict[str, Any]], bool], arrays: bool = True
) -> dict[str, Any] | None:
    """The outermost object, depth first, that `accept` takes; arrays are searched only when `arrays`."""
    if isinstance(value, dict):
        if accept(value):
            return value
        children: list[Any] = list(value.values())
    elif arrays and isinstance(value, list):
        children = value
    else:
        return None
    for child in children:
        found = alibaba_find_dict(child, accept, arrays)
        if found is not None:
            return found
    return None


def alibaba_nested(keys: tuple[str, ...], value: Any, transform: Callable[[Any], Any], arrays: bool = True) -> Any:
    """`alibaba_direct` on the first object, depth first, that has a usable value under `keys`."""
    hits: list[Any] = []

    def accept(node: dict[str, Any]) -> bool:
        found = alibaba_direct(keys, node, transform)
        if found is not None:
            hits.append(found)
        return found is not None

    alibaba_find_dict(value, accept, arrays)
    return hits[0] if hits else None


def alibaba_check_status(data: dict[str, Any]) -> None:
    code = alibaba_nested(("statusCode", "status_code", "code"), data, alibaba_int)
    if code in (None, 0, 200):
        return
    message = (alibaba_nested(("statusMessage", "status_msg", "message", "msg"), data, alibaba_text) or "").lower()
    if code in (401, 403) or "api key" in message or "unauthorized" in message:
        raise ProviderFailure("expired", "Alibaba Coding Plan rejected the key.")
    raise ProviderFailure("http", f"Alibaba Coding Plan reported status {code}.")


def alibaba_login_required(data: dict[str, Any]) -> bool:
    """CodexBar's 'login required' answer, given to a Coding Plan key that cannot read quota here."""
    code = (alibaba_nested(("code", "status"), data, alibaba_text) or "").lower()
    message = (alibaba_nested(("message", "msg", "statusMessage"), data, alibaba_text) or "").lower()
    return (
        "login" in code
        or "log in" in message
        or "login" in message
        or "console session" in message
        or "api key mode may be unavailable" in message
    )


def alibaba_active_signal(node: dict[str, Any], now: float) -> int:
    """How strongly an instance shows it is live: 3 active, -1 dead, 1 end time still ahead, 0 no evidence."""
    status = alibaba_direct(("status", "instanceStatus"), node, alibaba_text)
    if status is not None:
        status = status.upper()
        if status in ALIBABA_ACTIVE_STATUSES:
            return 3
        if status in ALIBABA_DEAD_STATUSES:
            return -1
    active = alibaba_direct(("isActive", "active"), node, alibaba_flag)
    if active is not None:
        return 3 if active else -1
    end = alibaba_direct(("endTime", "periodEndTime", "expireTime", "expirationTime"), node, epoch_seconds)
    return 1 if end is not None and end > now else 0


def alibaba_active_instance(instances: list[dict[str, Any]], now: float) -> dict[str, Any] | None:
    """The instance with the strongest live signal; the first one when none shows a live signal."""
    if not instances:
        return None
    best = max(instances, key=lambda info: alibaba_active_signal(info, now))
    return best if alibaba_active_signal(best, now) > 0 else instances[0]


def alibaba_plan(instance: dict[str, Any] | None, data: dict[str, Any]) -> str:
    if instance is not None:
        plan = alibaba_direct(ALIBABA_PLAN_KEYS, instance, alibaba_text)
    else:
        plan = alibaba_nested(ALIBABA_PLAN_KEYS, data, alibaba_text)
    return plan or ""


def alibaba_quota_in(node: Any) -> dict[str, Any] | None:
    """`codingPlanQuotaInfo` as a named object (not through arrays), else the first object carrying window figures."""
    named = alibaba_nested(ALIBABA_QUOTA_KEYS, node, alibaba_dict, arrays=False)
    if named is not None:
        return named
    return alibaba_find_dict(node, lambda item: any(key in item for key in ALIBABA_WINDOW_KEYS))


def alibaba_session_reset(raw: int | None, now: float) -> int | None:
    """CodexBar's 5-hour reset rule: a stale time moves forward one period, else is set five hours out."""
    if raw is None:
        return None
    if raw - now >= 60:
        return raw
    if raw + ALIBABA_FIVE_HOURS - now >= 60:
        return raw + ALIBABA_FIVE_HOURS
    return int(now) + ALIBABA_FIVE_HOURS


def alibaba_windows(quota: dict[str, Any], now: float) -> tuple[list[dict[str, Any]], bool]:
    """The windows with a usable limit, and whether the quota carried any limit figure at all."""
    windows: list[dict[str, Any]] = []
    figures = False
    for window_id, label, seconds, used_keys, total_keys, reset_keys in ALIBABA_QUOTA_WINDOWS:
        used = alibaba_direct(used_keys, quota, alibaba_int)
        total = alibaba_direct(total_keys, quota, alibaba_int)
        figures = figures or total is not None
        if used is None or total is None or total <= 0:
            continue
        reset = alibaba_direct(reset_keys, quota, epoch_seconds)
        if window_id == "session":
            reset = alibaba_session_reset(reset, now)
        windows.append(
            make_window(window_id, label, used / total * 100.0, reset, seconds, f"{used} / {total} used")
        )
    return windows, figures


def parse_alibaba(payload: Any, now: float) -> tuple[list[dict[str, Any]], str, str, bool]:
    """Windows, plan, a notice, and whether the plan has ended, from the instance query. A rejected key raises
    `expired`."""
    data = alibaba_expand(payload)
    if not isinstance(data, dict):
        raise ProviderFailure("malformed", "Alibaba Coding Plan returned unreadable quota data.")
    alibaba_check_status(data)
    instances = dict_list(alibaba_nested(ALIBABA_INSTANCE_KEYS, data, alibaba_list))
    instance = alibaba_active_instance(instances, now)
    plan = alibaba_plan(instance, data)
    # Every instance dead (or the plan itself, without instances): it has ended, and its last quota is no use.
    if all(alibaba_active_signal(node, now) < 0 for node in instances or [data]):
        return [], plan, "", True
    # With several instances, a live one owns the quota; another instance's numbers are never borrowed.
    scoped = len(instances) > 1 and instance is not None and alibaba_active_signal(instance, now) > 0
    quota = alibaba_quota_in(instance) if instance is not None else None
    if quota is None and not scoped:
        quota = alibaba_quota_in(data)
    windows, figures = alibaba_windows(quota, now) if quota is not None else ([], False)
    if figures:
        notice = "" if windows else "Alibaba Coding Plan reported no usable quota for this key."
        return windows, plan, notice, False
    if alibaba_login_required(data):
        raise ProviderFailure(
            "unsupported",
            "This Coding Plan key cannot read quota in this region. Alibaba does not return quota for "
            "Coding Plan API keys on this account or region; the widget does not use a console session.",
        )
    live = instance if instance is not None else data
    if alibaba_active_signal(live, now) > 0:
        return [], plan, "Alibaba Coding Plan reports an active plan but no quota figures for this key.", False
    raise ProviderFailure("malformed", "Alibaba Coding Plan returned no quota data.")


def alibaba_headers(token: str, gateway: str) -> dict[str, str]:
    # CodexBar sends the key in all three headers.
    return {
        "Authorization": "Bearer " + token,
        "x-api-key": token,
        "X-DashScope-API-Key": token,
        "Accept": "application/json",
        "Origin": gateway,
        "Referer": ALIBABA_GATEWAYS[gateway][2],
        "User-Agent": ALIBABA_USER_AGENT,
    }


def alibaba_quota_url(gateway: str) -> str:
    query = urllib.parse.urlencode(
        {
            "action": ALIBABA_ACTION,
            "product": "broadscope-bailian",
            "api": "queryCodingPlanInstanceInfoV2",
            "currentRegionId": ALIBABA_GATEWAYS[gateway][0],
        }
    )
    return f"{gateway}/data/api.json?{query}"


@provider_fetcher("alibaba", keyed=True)
def fetch_alibaba(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "alibaba"
    token, missing = key_or_error(provider_id, key_file, "Alibaba Coding Plan")
    if missing:
        return missing
    now = time.time()

    def read(gateway: str) -> tuple[list[dict[str, Any]], str, str, bool]:
        body = {"queryCodingPlanInstanceInfoRequest": {"commodityCode": ALIBABA_GATEWAYS[gateway][1]}}
        payload = http_json(alibaba_quota_url(gateway), alibaba_headers(token, gateway), timeout, body)
        return parse_alibaba(payload, now)

    try:
        gateway, (windows, plan, notice, ended) = first_accepting_host(tuple(ALIBABA_GATEWAYS), read)
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Alibaba Coding Plan")
    result = base_provider(provider_id)
    result.update(plan=plan, source=ALIBABA_GATEWAYS[gateway][3], windows=windows)
    if notice:
        result["notice"] = notice
    return mark_subscription_ended(result) if ended else result

# --------------------------------------------------------------- Command Code
#
# CodexBar's CommandCodeUsageFetcher.swift, CommandCodePlanCatalog.swift and docs/command-code.md
# (plan allowances from https://commandcode.ai/pricing). The API key first reads /alpha/whoami for the
# organisation a team key belongs to. /alpha/billing/credits then gives the monthly USD grant still
# unspent, the purchased balance and the 5-hour and weekly limits, scoped with ?orgId= for a team.
# /alpha/billing/subscriptions only adds the plan name and billing-period end; its failure leaves the
# credits reading intact. A whoami failure is not swallowed: the wrong credit pool would be shown.

COMMANDCODE_BILLING_URL = "https://api.commandcode.ai/alpha/billing"
COMMANDCODE_WHOAMI_URL = "https://api.commandcode.ai/alpha/whoami"
# CodexBar's plan catalog: display name and monthly USD grant, keyed by subscription planId.
COMMANDCODE_PLANS = {
    "individual-go": ("Go", 10.0),
    "individual-go-v1": ("Go", 10.0),
    "individual-goat": ("GOAT", 70.0),
    "individual-pro": ("Pro", 30.0),
    "individual-pro-v1": ("Pro", 80.0),
    "individual-max": ("Max", 150.0),
    "individual-ultra": ("Ultra", 300.0),
}
COMMANDCODE_WINDOWS = (
    ("fiveHour", "session", "5-hour limit", FIVE_HOURS),
    ("weekly", "weekly", "Weekly limit", SEVEN_DAYS),
)


def commandcode_window(limits: Any, key: str, window_id: str, label: str, seconds: int) -> dict[str, Any] | None:
    """A rolling limit as a share of its cap; a missing or zero cap means the limit does not apply."""
    row = limits.get(key) if isinstance(limits, dict) else None
    cap = number(row.get("cap")) if isinstance(row, dict) else None
    if cap is None or cap <= 0:
        return None
    used = number(row.get("used")) or 0.0
    return make_window(window_id, label, used / cap * 100.0, epoch_seconds(row.get("resetAt")), seconds)


def parse_commandcode_credits(payload: Any) -> tuple[list[dict[str, Any]], float, float | None, float | None]:
    """The rolling windows, the monthly credits left, the monthly grant size, and the purchased balance."""
    credits = payload.get("credits") if isinstance(payload, dict) else None
    remaining = number(credits.get("monthlyCredits")) if isinstance(credits, dict) else None
    if remaining is None:
        raise ProviderFailure("malformed", "Command Code returned unreadable credits data.")
    limits = payload.get("windowLimits")
    if not isinstance(limits, dict):
        limits = credits.get("windowLimits")
    windows = [window for window in (commandcode_window(limits, key, window_id, label, seconds)
                                     for key, window_id, label, seconds in COMMANDCODE_WINDOWS) if window]
    return windows, remaining, number(credits.get("monthlyCreditsGranted")), number(credits.get("purchasedCredits"))


def parse_commandcode_subscription(payload: Any) -> tuple[str, float | None, int | None]:
    """The plan name, its catalog grant, and the billing-period end. The free tier has no plan or grant."""
    if not isinstance(payload, dict) or payload.get("success") is not True:
        raise ProviderFailure("malformed", "Command Code returned an unreadable subscription.")
    data = payload.get("data")
    if data is None:
        return "Free tier", None, None
    plan_id = data.get("planId") if isinstance(data, dict) else None
    if not isinstance(plan_id, str) or not plan_id.strip():
        raise ProviderFailure("malformed", "Command Code returned a subscription without a plan.")
    plan_id = plan_id.strip().lower()
    name, total = COMMANDCODE_PLANS.get(plan_id, (plan_id, None))
    return name, total, epoch_seconds(data.get("currentPeriodEnd"))


def parse_commandcode(credits_payload: Any, subscription: tuple[str, float | None, int | None],
                      now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    """Rolling windows, the monthly grant as a money window, the purchased balance, and a notice."""
    windows, remaining, granted, purchased = parse_commandcode_credits(credits_payload)
    _, catalog_total, period_end = subscription
    total = granted if granted is not None and granted > 0 else catalog_total
    notice = ""
    if total is not None:
        spent = clamp(total - remaining, 0.0, total)
        monthly = money_window("monthly", "Monthly limit", spent, total, None, period_end, now)
        monthly["windowSeconds"] = THIRTY_DAYS  # The billing month is about 30 days; the API gives only its end.
        windows.append(monthly)
    else:
        notice = f"${remaining:.2f} of monthly credits left. The grant size is unknown, so no monthly limit is shown."
    credits = balance_credits("Purchased credits", "USD", max(0.0, purchased), None) if purchased is not None else None
    return windows, credits, notice


def parse_commandcode_org(payload: Any) -> str | None:
    """The organisation id a team key belongs to, or None for a personal key (no org, or org null)."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Command Code returned unreadable account data.")
    org = payload.get("org")
    if org is None:
        return None
    org_id = org.get("id") if isinstance(org, dict) else None
    if not isinstance(org_id, str) or not org_id.strip():
        raise ProviderFailure("malformed", "Command Code returned an unreadable organisation.")
    return org_id.strip()


@provider_fetcher("commandcode", keyed=True)
def fetch_commandcode(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "commandcode"
    token, missing = key_or_error(provider_id, key_file, "Command Code")
    if missing:
        return missing
    headers = bearer_headers(token)
    try:
        org_id = parse_commandcode_org(http_json(COMMANDCODE_WHOAMI_URL, headers, timeout))
        credits_url = COMMANDCODE_BILLING_URL + "/credits"
        if org_id:
            credits_url += "?orgId=" + urllib.parse.quote(org_id, safe="")
        credits_payload = http_json(credits_url, headers, timeout)
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Command Code")
    try:
        subscription = parse_commandcode_subscription(http_json(COMMANDCODE_BILLING_URL + "/subscriptions", headers, timeout))
    except ProviderFailure:
        subscription = ("", None, None)  # The plan name is optional; the credits reading stands without it.
    try:
        windows, credits, notice = parse_commandcode(credits_payload, subscription, time.time())
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Command Code")
    result = base_provider(provider_id)
    result.update(plan=subscription[0], source="Command Code API", windows=windows, credits=credits, notice=notice)
    return result

# --------------------------------------------------------------- DevPass
#
# CodexBar's devpass.ts and https://docs.llmgateway.io/developers/devpass-usage: GET /v1/key with the
# LLM Gateway API key. Money fields are decimal USD strings; an unreadable amount is malformed, not zero.
# The plan's credit cycle has no reset time in the response, so none is shown.

DEVPASS_KEY_URL = "https://api.llmgateway.io/v1/key"
DEVPASS_PLANS = {"lite": "DevPass Lite", "pro": "DevPass Pro", "max": "DevPass Max"}
DEVPASS_AMOUNT = re.compile(r"^\d+(?:\.\d+)?$")


def devpass_amount(value: Any) -> float | None:
    """A decimal USD string as a number; null or absent is None, anything else is malformed."""
    if value is None:
        return None
    if not isinstance(value, str) or not DEVPASS_AMOUNT.match(value):
        raise ProviderFailure("malformed", "DevPass returned an unreadable amount.")
    return float(value)


def parse_devpass(payload: Any, now: float) -> tuple[str, list[dict[str, Any]], str]:
    """The plan label, the plan's credit cycle and premium weekly window, and a notice."""
    data = payload.get("data") if isinstance(payload, dict) else None
    plan_id = data.get("devPlan") if isinstance(data, dict) else None
    if plan_id not in ("none", "lite", "pro", "max"):
        raise ProviderFailure("malformed", "DevPass returned an unknown plan.")
    spent_key = devpass_amount(data.get("usage"))
    key_limit = devpass_amount(data.get("limit"))
    if spent_key is None:
        raise ProviderFailure("malformed", "DevPass did not report key usage.")
    key_text = f"All-time key spend: ${spent_key:.2f}" + (f" of a ${key_limit:.2f} key limit" if key_limit is not None else "")
    if plan_id == "none":
        return "Pay as you go", [], key_text
    cycle_used, cycle_limit, cycle_left = (devpass_amount(data.get(key))
                                           for key in ("devPlanCreditsUsed", "devPlanCreditsLimit", "devPlanCreditsRemaining"))
    if cycle_used is None or cycle_limit is None or cycle_left is None:
        raise ProviderFailure("malformed", "DevPass did not report its plan credits.")
    weekly_used = devpass_amount(data.get("devPlanPremiumCreditsUsed"))
    weekly_limit = devpass_amount(data.get("devPlanPremiumWeeklyLimit"))
    reset_raw = data.get("devPlanPremiumWeekResetsAt")
    weekly_reset = epoch_seconds(reset_raw)
    if reset_raw is not None and weekly_reset is None:
        raise ProviderFailure("malformed", "DevPass returned an unreadable premium reset time.")
    windows: list[dict[str, Any]] = []
    if cycle_limit > 0:
        windows.append(money_window("cycle", "Plan credits", cycle_used, cycle_limit, None, None, now))
    if weekly_limit is not None and weekly_limit > 0:
        weekly = money_window("weekly", "Premium weekly limit", weekly_used or 0.0, weekly_limit, None, weekly_reset, now)
        weekly["windowSeconds"] = SEVEN_DAYS
        windows.append(weekly)
    return DEVPASS_PLANS[plan_id], windows, f"Plan credits left: ${cycle_left:.2f}. {key_text}."


@provider_fetcher("devpass", keyed=True)
def fetch_devpass(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "devpass"
    token, missing = key_or_error(provider_id, key_file, "DevPass")
    if missing:
        return missing
    try:
        plan, windows, notice = parse_devpass(http_json(DEVPASS_KEY_URL, bearer_headers(token), timeout), time.time())
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "DevPass")
    result = base_provider(provider_id)
    result.update(plan=plan, source="DevPass API", windows=windows, notice=notice)
    return result

# --------------------------------------------------------------- xKiro
#
# https://docs.xkiro.com/api/usage/: GET /v1/usage with the xKiro API key. It documents three things:
# the plan's spend windows (windows[]: USD spent and cap, seconds until reset), today's free-token
# allowance (free_tokens, which resets at 00:00 UTC), and the wallet balance in USD (wallet, null until
# the first top-up). Windows show as limits; the wallet is a side balance with no spendable amount, as
# the plan's spend windows are the limit that holds back paid requests. A null daily cap means none is reported.

XKIRO_USAGE_URL = "https://api.xkiro.com/v1/usage"


def xkiro_count(value: Any) -> int | None:
    """A non-negative whole number of tokens, or None when the field is null or absent."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ProviderFailure("malformed", "xKiro returned an unreadable token count.")
    return value


def xkiro_usd(value: Any) -> float | None:
    """A non-negative USD amount from the six-decimal string the API sends ("200.000000"), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    if isinstance(value, str) and not re.fullmatch(r"\s*\d+(\.\d+)?\s*", value):
        return None
    amount = number(value)
    return amount if amount is not None and amount >= 0 else None


def xkiro_spend_windows(raw: Any, now: float) -> list[dict[str, Any]]:
    """The plan's spend windows as USD limits. A window with no readable cap or spend is skipped."""
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(entry, dict) for entry in raw):
        raise ProviderFailure("malformed", "xKiro returned unreadable spend windows.")
    windows: list[dict[str, Any]] = []
    for entry in raw:
        seconds = xkiro_count(entry.get("window_sec"))
        spent, cap = xkiro_usd(entry.get("spent_usd")), xkiro_usd(entry.get("cap_usd"))
        if not seconds or spent is None or cap is None or cap <= 0:
            continue
        window_id, label, _ = period_identity(seconds // 60) if seconds % 60 == 0 else ("limit", "Usage limit", None)
        resets_in = number(entry.get("resets_in_sec"))
        resets_at = int(now) + int(resets_in) if resets_in is not None and resets_in >= 0 else None
        window = money_window(window_id, label, spent, cap, None, resets_at, now)
        window["windowSeconds"] = seconds
        windows.append(window)
    return windows


def parse_xkiro(payload: Any, now: float) -> tuple[str, str, list[dict[str, Any]], dict[str, Any] | None, str]:
    """The plan label, the account email, the limit windows, the wallet balance, and a notice."""
    if not isinstance(payload, dict) or payload.get("object") != "usage":
        raise ProviderFailure("malformed", "xKiro returned unreadable usage data.")
    free = payload.get("free_tokens")
    if not isinstance(free, dict):
        raise ProviderFailure("malformed", "xKiro returned unreadable usage data.")
    used = xkiro_count(free.get("used_today"))
    limit = xkiro_count(free.get("limit_per_day"))
    left = xkiro_count(free.get("remaining"))
    if used is None and limit is None and left is None and "limit_per_day" not in free:
        raise ProviderFailure("malformed", "xKiro did not report token counts.")
    windows = xkiro_spend_windows(payload.get("windows"), now)
    daily = None
    if used is not None and limit is not None:
        percent = 100.0 if limit == 0 else used / limit * 100.0
        daily = make_window("daily", "Daily limit", percent, next_utc_reset("daily", now), ONE_DAY,
                            f"{used:,} of {limit:,} tokens")
        windows.append(daily)
    if daily is not None:
        notice = ""
    elif used is not None:
        notice = f"{used:,} tokens used today. No daily cap is reported."
    elif limit is not None:
        notice = "Tokens used today are not reported."
    else:
        notice = "No daily cap is reported."
    wallet = payload.get("wallet")
    if wallet is not None and not isinstance(wallet, dict):
        raise ProviderFailure("malformed", "xKiro returned an unreadable wallet.")
    balance = xkiro_usd(wallet.get("balance_usd")) if isinstance(wallet, dict) else None
    credits = balance_credits("Wallet", "USD", balance, None) if balance is not None else None
    plan = payload.get("plan", "")
    plan_label = "Pay as you go" if plan is None else (plan.strip() if isinstance(plan, str) else "")
    user = payload.get("user")
    email = user.get("email") if isinstance(user, dict) else None
    return plan_label, email.strip() if isinstance(email, str) else "", windows, credits, notice


@provider_fetcher("xkiro", keyed=True)
def fetch_xkiro(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "xkiro"
    token, missing = key_or_error(provider_id, key_file, "xKiro")
    if missing:
        return missing
    try:
        plan, account, windows, credits, notice = parse_xkiro(
            http_json(XKIRO_USAGE_URL, bearer_headers(token), timeout), time.time())
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "xKiro")
    result = base_provider(provider_id)
    result.update(plan=plan, account=account, source="xKiro API", windows=windows, credits=credits, notice=notice)
    return result

# --------------------------------------------------------------- IBM Bob
#
# IBM Bob's admin API (bob.ibm.com; no public API docs). Shape read from CodexBar's
# IBMBobUsageFetcher.swift: GET admin/v1/profile lists the instances and teams the key can see;
# then each team user record, on that instance's regional host (always under bob.ibm.com), gives
# that user's Bobcoin usage and budget. Bobcoins are a credit unit, not money: the monthly limit is
# a window and the amounts a credits row in BOBCOINS. Usage sums across teams; the limit only when
# every team has one.

IBMBOB_API_BASE = "https://api.us-east.bob.ibm.com"
IBMBOB_PROFILE_URL = IBMBOB_API_BASE + "/admin/v1/profile"
IBMBOB_TEAM_REQUEST_LIMIT = 8
IBMBOB_HOST_PATTERN = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*")


def ibmbob_unquote(token: str) -> str:
    """The key without the quotes an env file may wrap around it."""
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
        token = token[1:-1]
    return token.strip()


def ibmbob_is_jwt(token: str) -> bool:
    """Three dot-separated parts whose middle part is a base64url JSON object."""
    parts = token.split(".")
    if len(parts) != 3:
        return False
    segment = parts[1].replace("-", "+").replace("_", "/")
    segment += "=" * (-len(segment) % 4)
    try:
        claims = json.loads(base64.b64decode(segment, validate=True))
    except (ValueError, RecursionError):
        return False
    return isinstance(claims, dict)


def ibmbob_headers(token: str, instance_id: str | None = None, team_id: str | None = None) -> dict[str, str]:
    headers = {
        "Accept": "application/json",
        "User-Agent": SIGNIN_USER_AGENT,
        "Authorization": ("Bearer " if ibmbob_is_jwt(token) else "Apikey ") + token,
    }
    if instance_id is not None:
        headers["x-instance-id"] = instance_id
    if team_id is not None:
        headers["x-team-id"] = team_id
    return headers


def ibmbob_regional_base(region_domain: Any) -> str:
    """The api. host for an instance's region. The key is only sent to https hosts under bob.ibm.com."""
    domain = region_domain.strip().lower() if isinstance(region_domain, str) else ""
    if not domain:
        return IBMBOB_API_BASE
    host = domain if domain.startswith("api.") else "api." + domain
    if not IBMBOB_HOST_PATTERN.fullmatch(host) or not (host == "bob.ibm.com" or host.endswith(".bob.ibm.com")):
        raise ProviderFailure("malformed", f"IBM Bob returned an untrusted regional API host: {host}.")
    return "https://" + host


def ibmbob_id(value: Any) -> str:
    """An instance or team id that is safe in an HTTP header."""
    text = value.strip() if isinstance(value, str) else ""
    if not text or len(text) > 200 or not all(33 <= ord(char) <= 126 for char in text):
        raise ProviderFailure("malformed", "IBM Bob returned an unreadable identifier.")
    return text


def ibmbob_amount(value: Any) -> float | None:
    """A Bobcoin amount: None when absent, malformed when present but not a number."""
    if value is None:
        return None
    amount = number(value)
    if amount is None:
        raise ProviderFailure("malformed", "IBM Bob returned an unreadable Bobcoin amount.")
    return amount


def parse_ibmbob_profile(payload: Any) -> list[dict[str, Any]]:
    """One target per instance that has a user: regional base URL, plan, reset time and teams."""
    instances = payload.get("instances") if isinstance(payload, dict) else None
    if not isinstance(instances, list):
        raise ProviderFailure("malformed", "IBM Bob returned unreadable profile data.")
    targets: list[dict[str, Any]] = []
    for instance in instances:
        if not isinstance(instance, dict) or not isinstance(instance.get("teams"), list):
            raise ProviderFailure("malformed", "IBM Bob returned unreadable profile data.")
        instance_id = ibmbob_id(instance.get("instance_id"))
        user_id = instance.get("user_id")
        if not isinstance(user_id, str) or not user_id.strip():
            continue
        base = ibmbob_regional_base(instance.get("region_domain"))
        teams = []
        for team in instance["teams"]:
            if not isinstance(team, dict) or not isinstance(team.get("id"), str):
                raise ProviderFailure("malformed", "IBM Bob returned unreadable team data.")
            if not team["id"].strip():
                continue
            teams.append({"id": ibmbob_id(team["id"]), "budgetLimit": ibmbob_amount(team.get("budget_limit"))})
        plan = instance.get("plan_name")
        targets.append({
            "instanceId": instance_id,
            "userId": user_id.strip(),
            "base": base,
            "plan": plan.strip() if isinstance(plan, str) else "",
            "resetsAt": epoch_seconds(instance.get("refresh_at")),
            "teams": teams,
        })
    return targets


def parse_ibmbob_budget(payload: Any, profile_limit: float | None) -> tuple[float, float | None]:
    """A team user's usage and budget in Bobcoins. A negative budget means no limit."""
    usage = number(payload.get("usage")) if isinstance(payload, dict) else None
    if usage is None:
        raise ProviderFailure("malformed", "IBM Bob returned unreadable budget data.")
    limit = ibmbob_amount(payload.get("budget_limit"))
    if limit is None:
        limit = profile_limit
    return max(0.0, usage), (limit if limit is not None and limit >= 0 else None)


def summarize_ibmbob(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any], str]:
    """The monthly Bobcoin window, the credits row and the plan names across the teams read."""
    if not rows:
        raise ProviderFailure("unsupported", "IBM Bob returned no subscription instances or teams for this API key.")
    used = sum(row["used"] for row in rows)
    limits = [row["limit"] for row in rows]
    limit = sum(limits) if all(value is not None for value in limits) else None
    resets = [row["resetsAt"] for row in rows if row["resetsAt"]]
    plans = sorted({row["plan"] for row in rows if row["plan"]})
    plan = ", ".join(plans) or "API key"
    windows: list[dict[str, Any]] = []
    if limit is not None and limit > 0:
        windows.append(make_window(
            "monthly", "Monthly limit", used / limit * 100.0, min(resets) if resets else None,
            THIRTY_DAYS, f"{amount_text(used)} of {amount_text(limit)} Bobcoins",
        ))
    remaining = None if limit is None else round(max(0.0, limit - used), 2)
    credits = balance_credits(
        "Bobcoins", "BOBCOINS", remaining, None,
        used=round(used, 2), limit=None if limit is None else round(limit, 2),
    )
    return windows, credits, plan


@provider_fetcher("ibmbob", keyed=True)
def fetch_ibmbob(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "ibmbob"
    token, missing = key_or_error(provider_id, key_file, "IBM Bob")
    if missing:
        return missing
    token = ibmbob_unquote(token)
    if not token:
        return error_provider(provider_id, "no_credentials", "IBM Bob key is empty. Enter it again under Settings → Providers.")
    try:
        targets = parse_ibmbob_profile(http_json(IBMBOB_PROFILE_URL, ibmbob_headers(token), timeout))
        pairs = [(target, team) for target in targets for team in target["teams"]]
        truncated = len(pairs) > IBMBOB_TEAM_REQUEST_LIMIT
        rows = []
        for target, team in pairs[:IBMBOB_TEAM_REQUEST_LIMIT]:
            user = urllib.parse.quote(target["userId"], safe="")
            url = f"{target['base']}/admin/v1/teams/{urllib.parse.quote(team['id'], safe='')}/users/{user}"
            budget = http_json(url, ibmbob_headers(token, target["instanceId"], team["id"]), timeout)
            used, limit = parse_ibmbob_budget(budget, team["budgetLimit"])
            rows.append({"used": used, "limit": limit, "plan": target["plan"], "resetsAt": target["resetsAt"]})
        windows, credits, plan = summarize_ibmbob(rows)
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "IBM Bob")
    notice = (
        f"Only the first {IBMBOB_TEAM_REQUEST_LIMIT} teams were read, so the totals cover those teams."
        if truncated else ""
    )
    result = base_provider(provider_id)
    result.update(plan=plan, source="IBM Bob API", windows=windows, credits=credits, notice=notice)
    return result

# ---------------------------------------------------------------- Umans
# Source: oh-my-pi packages/ai/src/usage/umans.ts (can1357/oh-my-pi, MIT). Endpoint GET
# https://api.code.umans.ai/v1/usage with a Bearer key. The soft cap reads the model-weighted
# counter against limits.requests.limit; the burst ceiling reads the raw counter against
# limits.requests.hard_cap. Concurrency and priority are instantaneous, so they are notes,
# not windows. Live behaviour is not verified here.

UMANS_USAGE_URL = "https://api.code.umans.ai/v1/usage"


def umans_count(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProviderFailure("malformed", "Umans returned an unreadable count.")
    count = float(value)
    if not (0.0 <= count < 1e300):
        raise ProviderFailure("malformed", "Umans returned an unreadable count.")
    return count


def umans_section(source: dict[str, Any], key: str) -> dict[str, Any]:
    value = source.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ProviderFailure("malformed", "Umans returned unreadable usage data.")
    return value


def umans_share(used: float | None, cap: float | None) -> float | None:
    if used is None or cap is None:
        return None
    return 100.0 if cap == 0 else used / cap * 100.0


def parse_umans(payload: Any, now: float) -> tuple[str, list[dict[str, Any]], str]:
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Umans returned unreadable usage data.")
    plan = umans_section(payload, "plan")
    limits = umans_section(payload, "limits")
    requests_limit = umans_section(limits, "requests")
    concurrency = umans_section(limits, "concurrency")
    window = umans_section(payload, "window")
    usage_block = umans_section(payload, "usage")
    priority = umans_section(usage_block, "priority")

    plan_name = plan.get("display_name")
    plan_name = plan_name.strip() if isinstance(plan_name, str) else ""

    limit = umans_count(requests_limit.get("limit"))
    hard_cap = umans_count(requests_limit.get("hard_cap"))
    window_seconds = int(umans_count(requests_limit.get("window_seconds")) or FIVE_HOURS)
    raw_used = umans_count(usage_block.get("requests_in_window"))
    weighted_used = umans_count(usage_block.get("weighted_in_window"))
    concurrent = umans_count(usage_block.get("concurrent_sessions"))
    concurrency_limit = umans_count(concurrency.get("limit"))
    if limit is None and raw_used is None and weighted_used is None:
        raise ProviderFailure("malformed", "Umans did not report any request counts.")

    if window_seconds % 60 == 0:
        window_id, label, _ = period_identity(window_seconds // 60)
    else:
        window_id, label = "limit", "Usage limit"
    resets_at = epoch_seconds(window.get("resets_at"))

    def request_window(id_: str, title: str, used: float | None, cap: float | None, unit: str) -> dict[str, Any] | None:
        percent = umans_share(used, cap)
        if percent is None:
            return None
        detail = f"{amount_text(used)} of {amount_text(cap)} {unit}"
        return make_window(id_, title, percent, resets_at, window_seconds, detail)

    windows: list[dict[str, Any]] = []
    notes: list[str] = []
    if weighted_used is not None and hard_cap is not None:
        soft = request_window(window_id, label, weighted_used, limit, "effective requests")
        if soft is not None:
            windows.append(soft)
        if raw_used is not None:
            burst = request_window("burst", "Burst ceiling", raw_used, hard_cap, "requests")
            if burst is not None:
                windows.append(burst)
    else:
        used = weighted_used if weighted_used is not None else raw_used
        unit = "effective requests" if weighted_used is not None else "requests"
        single = request_window(window_id, label, used, limit, unit)
        if single is not None:
            windows.append(single)
        elif used is not None:
            notes.append(f"{amount_text(used)} requests used in the window. No request limit is reported.")

    if concurrent is not None:
        if concurrency_limit is not None:
            notes.append(f"Concurrent sessions: {amount_text(concurrent)} of {amount_text(concurrency_limit)}.")
        else:
            notes.append(f"Concurrent sessions: {amount_text(concurrent)}.")
    if priority.get("low") is True:
        notes.append("Requests deprioritized after a rate-limit burst.")
    return plan_name, windows, " ".join(notes)


@provider_fetcher("umans", keyed=True)
def fetch_umans(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "umans"
    token, missing = key_or_error(provider_id, key_file, "Umans")
    if missing:
        return missing
    try:
        payload = http_json(UMANS_USAGE_URL, bearer_headers(token), timeout)
        plan, windows, notice = parse_umans(payload, time.time())
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Umans")
    result = base_provider(provider_id)
    result.update(plan=plan, source="Umans API", windows=windows, notice=notice)
    return result

# --------------------------------------------------------------- NeuralWatt
#
# NeuralWatt's GET /v1/quota (docs.neuralwatt.com/api/quota; CodexBar's neuralwatt.js). The
# subscription's kWh allowance is the primary window, resetting at the period end; the prepaid USD
# balance is the credits side with this month's spend; a per-key USD allowance is a window.

NEURALWATT_QUOTA_URL = "https://api.neuralwatt.com/v1/quota"


def neuralwatt_nonnegative(value: Any) -> float | None:
    amount = number(value)
    return amount if amount is not None and amount >= 0 else None


def neuralwatt_positive(value: Any) -> float | None:
    amount = number(value)
    return amount if amount is not None and amount > 0 else None


def parse_neuralwatt(payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    """The kWh window, the prepaid balance, the key allowance, and the plan name."""
    if not isinstance(payload, dict) or not isinstance(payload.get("balance"), dict):
        raise ProviderFailure("malformed", "Neuralwatt returned unreadable quota data.")
    balance = payload["balance"]
    subscription = payload.get("subscription") if isinstance(payload.get("subscription"), dict) else {}
    key = payload.get("key") if isinstance(payload.get("key"), dict) else {}
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    month = usage.get("current_month") if isinstance(usage.get("current_month"), dict) else {}

    total = neuralwatt_positive(balance.get("total_credits_usd"))
    used = neuralwatt_nonnegative(balance.get("credits_used_usd"))
    left = neuralwatt_nonnegative(balance.get("credits_remaining_usd"))
    if left is None and total is not None and used is not None:
        left = max(0.0, total - used)
    if used is None and total is not None and left is not None:
        used = max(0.0, total - left)
    if left is None and used is None and total is None:
        raise ProviderFailure("malformed", "Neuralwatt returned no credit balance.")
    cost = neuralwatt_nonnegative(month.get("cost_usd"))
    credits = None
    if left is not None:
        credits = balance_credits("Prepaid balance", "USD", round(left, 2), None,
                                  spend={"monthly": round(cost, 2)} if cost is not None else {})

    windows: list[dict[str, Any]] = []
    included = neuralwatt_positive(subscription.get("kwh_included"))
    kwh_used = neuralwatt_nonnegative(subscription.get("kwh_used"))
    kwh_left = neuralwatt_nonnegative(subscription.get("kwh_remaining"))
    if included is None and kwh_used is not None and kwh_left is not None and kwh_used + kwh_left > 0:
        included = kwh_used + kwh_left
    consumed = kwh_used
    if consumed is None and included is not None and kwh_left is not None:
        consumed = max(0.0, included - kwh_left)
    if included is not None and consumed is not None:
        start = epoch_seconds(subscription.get("current_period_start"))
        end = epoch_seconds(subscription.get("current_period_end"))
        seconds = end - start if start is not None and end is not None and end > start else None
        windows.append(make_window("kwh", "Energy allowance", consumed / included * 100.0, end, seconds,
                                   f"{amount_text(consumed)} / {amount_text(included)} kWh"))

    plan_name = subscription.get("plan")
    accounting = balance.get("accounting_method")
    if isinstance(plan_name, str) and plan_name.strip():
        plan = plan_name.strip().replace("_", " ").title() + " plan"
    elif isinstance(accounting, str) and accounting.strip():
        plan = accounting.strip().replace("_", " ").title()
    else:
        plan = "API key"

    allowance = key.get("allowance") if isinstance(key.get("allowance"), dict) else {}
    period = allowance.get("period")
    name = f"Key {period.strip().title()} allowance" if isinstance(period, str) and period.strip() else "Key allowance"
    if allowance.get("blocked") is True:
        windows.append(make_window("key-allowance", name, 100.0, None, None, "Blocked for this key"))
    else:
        limit = neuralwatt_positive(allowance.get("limit_usd"))
        spent = neuralwatt_nonnegative(allowance.get("spent_usd"))
        if limit is not None and spent is not None:
            windows.append(money_window("key-allowance", name, spent, limit, None, None, now))
    return windows, credits, plan


@provider_fetcher("neuralwatt", keyed=True)
def fetch_neuralwatt(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "neuralwatt"
    token, missing = key_or_error(provider_id, key_file, "Neuralwatt")
    if missing:
        return missing
    try:
        windows, credits, plan = parse_neuralwatt(http_json(NEURALWATT_QUOTA_URL, bearer_headers(token), timeout),
                                                  time.time())
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Neuralwatt")
    result = base_provider(provider_id)
    result.update(plan=plan, source="Neuralwatt API", windows=windows, credits=credits)
    return result

# --------------------------------------------------------------- Aixy
#
# Aixy's GET /v1/usage (docs.aixy-gateway.com/observe/usage; CodexBar's aixy.ts). Each budget that
# applies to this key is a USD window. Hard budgets count settled spend plus reservations; monitor
# budgets count recorded spend. A budget whose balance Aixy does not report is left out and counted
# in the notice, never shown as zero.

AIXY_USAGE_URL = "https://api.aixy-gateway.com/v1/usage"
AIXY_SCOPES = {"organization": "Organization", "project": "Project", "team": "Team", "user": "User",
               "api_key": "API key"}
AIXY_INTERVALS = {"daily": "Daily", "weekly": "Weekly", "monthly": "Monthly", "lifetime": "Lifetime"}
AIXY_MAX_BUDGETS = 64


def aixy_text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def parse_aixy(payload: Any, now: float) -> tuple[list[dict[str, Any]], str]:
    """One USD window per budget that reports its balance, and a notice about the rest."""
    if not isinstance(payload, dict) or payload.get("object") != "key.usage" or payload.get("currency") != "USD":
        raise ProviderFailure("malformed", "Aixy returned an unexpected usage contract.")
    key = payload.get("key") if isinstance(payload.get("key"), dict) else {}
    key_id = aixy_text(key.get("id"))
    budgets = payload.get("budgets")
    if key_id is None or not isinstance(budgets, list) or len(budgets) > AIXY_MAX_BUDGETS:
        raise ProviderFailure("malformed", "Aixy returned unreadable budgets.")

    rows: list[tuple[bool, dict[str, Any]]] = []
    unknown = 0
    seen: set[str] = set()
    for raw in budgets:
        budget = raw if isinstance(raw, dict) else {}
        budget_id = aixy_text(budget.get("id"))
        if budget_id is None or budget_id in seen:
            raise ProviderFailure("malformed", "Aixy returned an unreadable budget.")
        seen.add(budget_id)
        scope, interval, enforcement = budget.get("scope"), budget.get("interval"), budget.get("enforcement")
        limit = number(budget.get("limit_usd"))
        applies = budget.get("applies_to")
        if scope not in AIXY_SCOPES or interval not in AIXY_INTERVALS or enforcement not in ("hard", "monitor") \
                or not isinstance(budget.get("shared"), bool) or limit is None or limit <= 0 \
                or not isinstance(applies, list) or not applies:
            raise ProviderFailure("malformed", "Aixy returned an unreadable budget.")
        for item in applies:
            if not isinstance(item, dict) or item.get("api_key_id") != key_id \
                    or item.get("project_id") != key.get("project_id"):
                raise ProviderFailure("malformed", "Aixy returned a budget that does not apply to this key.")
        starts, resets = epoch_seconds(budget.get("starts_at")), epoch_seconds(budget.get("resets_at"))
        if starts is not None and resets is not None and resets <= starts:
            raise ProviderFailure("malformed", "Aixy returned an impossible budget period.")
        seconds = resets - starts if starts is not None and resets is not None else None

        hard = enforcement == "hard"
        if hard:
            state = budget.get("availability") if isinstance(budget.get("availability"), dict) else {}
            known = state.get("status") == "available"
            spent, reserved = number(state.get("spent_usd")), number(state.get("reserved_usd"))
            used = spent + reserved if known and spent is not None and reserved is not None else None
        else:
            known = budget.get("spend_status") == "available"
            used = number(budget.get("spend_usd")) if known else None
        if not known:
            unknown += 1
            continue
        if used is None:
            raise ProviderFailure("malformed", "Aixy returned an incomplete budget balance.")
        title = (f"{AIXY_SCOPES[scope]} · {AIXY_INTERVALS[interval]} · "
                 f"{'Shared' if budget['shared'] else 'Personal'} · {'Hard' if hard else 'Monitor'}")
        window = money_window("aixy-" + budget_id, title, used, limit, None, resets, now)
        window["windowSeconds"] = seconds
        rows.append((hard, window))

    # Hard budgets first, then the most used, so the primary and secondary meters are the binding ones.
    rows.sort(key=lambda row: (not row[0], -row[1]["used"], row[1]["id"]))
    notice = ""
    if not budgets:
        notice = "No Aixy budgets apply to this key."
    elif unknown:
        notice = f"Aixy reports no balance for {unknown} budget{'s' if unknown != 1 else ''} on this key."
    return [window for _, window in rows], notice


@provider_fetcher("aixy", keyed=True)
def fetch_aixy(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "aixy"
    token, missing = key_or_error(provider_id, key_file, "Aixy")
    if missing:
        return missing
    try:
        windows, notice = parse_aixy(http_json(AIXY_USAGE_URL, bearer_headers(token), timeout), time.time())
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Aixy")
    result = base_provider(provider_id)
    result.update(plan="API key", source="Aixy API", windows=windows, notice=notice)
    return result

# --------------------------------------------------------------- ClawRouter
#
# ClawRouter's GET /v1/usage (CodexBar's clawrouter.js; the hosted service's own API docs were not
# checked). The key's monthly budget is a USD window that resets at the start of the next UTC month,
# and this month's spend is the credits side. Micro-dollar amounts are converted to dollars.

CLAWROUTER_USAGE_URL = "https://clawrouter.openclaw.ai/v1/usage"


def clawrouter_micros(value: Any, field: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not float(value).is_integer():
        raise ProviderFailure("malformed", f"ClawRouter returned an invalid {field}.")
    return int(value) / 1_000_000


def clawrouter_month(window_key: Any) -> tuple[int | None, int | None]:
    """The start of the UTC month after a `YYYY-MM` ledger key, and the length of that month."""
    match = re.fullmatch(r"(\d{4})-(\d{2})", window_key) if isinstance(window_key, str) else None
    if match is None:
        return None, None
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        return None, None
    try:
        start = datetime(year, month, 1, tzinfo=timezone.utc)
        end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone.utc)
    except ValueError:
        return None, None
    return int(end.timestamp()), int((end - start).total_seconds())


def parse_clawrouter(payload: Any, now: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    """The monthly budget window, this month's spend, and the plan name."""
    budget = payload.get("budget") if isinstance(payload, dict) else None
    usage = payload.get("usage") if isinstance(payload, dict) else None
    summary = usage.get("summary") if isinstance(usage, dict) else None
    providers = usage.get("providers") if isinstance(usage, dict) else None
    if not isinstance(budget, dict) or not isinstance(summary, dict) or not isinstance(providers, list) \
            or not isinstance(budget.get("configured"), bool) or not isinstance(budget.get("ledger"), str):
        raise ProviderFailure("malformed", "ClawRouter returned unreadable usage data.")
    limit = clawrouter_micros(budget.get("limitMicros"), "budget limit")
    spent = clawrouter_micros(budget.get("spentMicros"), "budget spend")
    cost = clawrouter_micros(summary.get("actualCostMicros"), "usage cost")
    if cost is None:
        raise ProviderFailure("malformed", "ClawRouter returned no usage cost.")
    resets, seconds = clawrouter_month(budget.get("windowKey"))
    windows: list[dict[str, Any]] = []
    if limit is not None and limit > 0 and spent is not None:
        window = money_window("monthly", "Monthly limit", spent, limit, None, resets, now)
        window["windowSeconds"] = seconds
        windows.append(window)
    credits = balance_credits("Spend", "USD", None, None, spend={"monthly": round(cost, 2)})
    plan = "Managed monthly budget" if budget["configured"] else "Unmetered"
    return windows, credits, plan


@provider_fetcher("clawrouter", keyed=True)
def fetch_clawrouter(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "clawrouter"
    token, missing = key_or_error(provider_id, key_file, "ClawRouter")
    if missing:
        return missing
    try:
        windows, credits, plan = parse_clawrouter(http_json(CLAWROUTER_USAGE_URL, bearer_headers(token), timeout),
                                                  time.time())
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "ClawRouter")
    result = base_provider(provider_id)
    result.update(plan=plan, source="ClawRouter API", windows=windows, credits=credits)
    return result

# --------------------------------------------------------------- Atlas Cloud
#
# Atlas Cloud public billing API: the account-wide available USD balance (CodexBar's atlascloud.js).
# Source: https://www.atlascloud.ai/docs/public-api/balance

ATLASCLOUD_BALANCE_URL = "https://api.atlascloud.ai/public/v1/balance"
ATLASCLOUD_AMOUNT = re.compile(r"-?\d+(\.\d+)?")


def parse_atlascloud(payload: Any) -> dict[str, Any]:
    available = payload.get("available") if isinstance(payload, dict) else None
    if not isinstance(payload, dict) or payload.get("object") != "balance" or payload.get("scope") != "account" \
            or not isinstance(available, dict) or available.get("currency") != "usd" \
            or not isinstance(available.get("value"), str) or not ATLASCLOUD_AMOUNT.fullmatch(available["value"]):
        raise ProviderFailure("malformed", "Atlas Cloud returned unreadable balance data.")
    balance = number(available["value"])
    if balance is None:
        raise ProviderFailure("malformed", "Atlas Cloud returned unreadable balance data.")
    # Zero and negative balances are real account states, so they stay visible.
    return balance_credits("Available balance", "USD", balance, max(0.0, balance))


@provider_fetcher("atlascloud", keyed=True)
def fetch_atlascloud(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "atlascloud"
    token, missing = key_or_error(provider_id, key_file, "Atlas Cloud")
    if missing:
        return missing
    try:
        credits = parse_atlascloud(http_json(ATLASCLOUD_BALANCE_URL, bearer_headers(token), timeout))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Atlas Cloud",
                           "Balance reads need an account owner, Account Admin, or Finance key; a public ak_ key ID cannot sign in.")
    result = base_provider(provider_id)
    result.update(plan="API key", source="Atlas Cloud API", credits=credits)
    return result

# --------------------------------------------------------------- Charm Hyper
#
# Charm Hyper credits API: the team's Hypercredit balance (https://hyper.charm.land/docs/api/credits.html).
# Only the API key is read here; CodexBar's browser-session path is not used.

HYPER_CREDITS_URL = "https://hyper.charm.land/v1/credits"


def parse_hyper(payload: Any) -> dict[str, Any]:
    raw = payload.get("balance") if isinstance(payload, dict) else None
    balance = number(raw) if isinstance(raw, (int, float)) and not isinstance(raw, bool) else None
    if balance is None or balance < 0:
        raise ProviderFailure("malformed", "Charm Hyper returned unreadable balance data.")
    return balance_credits("Hypercredits", "HYPERCREDITS", balance, balance)


@provider_fetcher("hyper", keyed=True)
def fetch_hyper(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "hyper"
    token, missing = key_or_error(provider_id, key_file, "Charm Hyper")
    if missing:
        return missing
    try:
        credits = parse_hyper(http_json(HYPER_CREDITS_URL, bearer_headers(token), timeout))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Charm Hyper")
    result = base_provider(provider_id)
    result.update(plan="API key", source="Charm Hyper API", credits=credits)
    return result

# --------------------------------------------------------------- Sail Research
#
# Sail Research Usage API, billing summary: the organization's net credit balance and period spend
# (https://docs.sailresearch.com/usage-endpoints). Both money fields are fractional USD cents.

SAIL_SUMMARY_URL = "https://api.sailresearch.com/v2/usage/summary?range=30d"
SAIL_RANGES = {
    "1h": "the last hour", "6h": "the last 6 hours", "24h": "the last 24 hours",
    "7d": "the last 7 days", "30d": "the last 30 days", "period": "the billing period",
}


def sail_dollars(cents: Any) -> float | None:
    value = number(cents) if isinstance(cents, (int, float)) and not isinstance(cents, bool) else None
    return None if value is None else value / 100.0


def parse_sailresearch(payload: Any) -> tuple[dict[str, Any], str]:
    if not isinstance(payload, dict) or payload.get("object") != "usage.summary" \
            or not isinstance(payload.get("available"), bool) \
            or not isinstance(payload.get("has_metronome_customer"), bool) \
            or not isinstance(payload.get("balance_unavailable"), bool) \
            or not isinstance(payload.get("effective_range"), str) or payload["effective_range"] not in SAIL_RANGES:
        raise ProviderFailure("malformed", "Sail Research returned unreadable usage data.")
    if not payload["available"]:
        raise ProviderFailure("http", "Sail Research's usage summary is unavailable right now.")
    if not payload["has_metronome_customer"]:
        raise ProviderFailure("unsupported", "This Sail Research organization has no billing account yet.")
    spend = sail_dollars(payload.get("period_spend"))
    if spend is None or spend < 0:
        raise ProviderFailure("malformed", "Sail Research returned unreadable spend data.")
    notes: list[str] = []
    balance = None
    if payload["balance_unavailable"]:
        notes.append("Sail Research's credit balance is unavailable; spend is still shown.")
    else:
        balance = sail_dollars(payload.get("balance"))
        if balance is None:
            raise ProviderFailure("malformed", "Sail Research returned unreadable balance data.")
    # Only a billing-period total is a monthly figure; a rolling range is named in the notice instead.
    range_name = payload["effective_range"]
    spend_map = {"monthly": round(spend, 2)} if range_name == "period" else {}
    if range_name != "period":
        notes.append(f"Spent ${spend:,.2f} in {SAIL_RANGES[range_name]}.")
    # A negative balance is preserved; only the spendable part is floored at zero.
    credits = balance_credits("Credit balance", "USD", balance,
                              None if balance is None else max(0.0, balance), spend=spend_map)
    return credits, " ".join(notes)


@provider_fetcher("sailresearch", keyed=True)
def fetch_sailresearch(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "sailresearch"
    token, missing = key_or_error(provider_id, key_file, "Sail Research")
    if missing:
        return missing
    try:
        credits, notice = parse_sailresearch(http_json(SAIL_SUMMARY_URL, bearer_headers(token), timeout))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Sail Research")
    result = base_provider(provider_id)
    result.update(plan="API key", source="Sail Research API", credits=credits, notice=notice)
    return result

# --------------------------------------------------------------- Sofya
#
# Sofya account API: available, plan and purchased credits, and the free-tier reset
# (https://sofya.co/docs; CodexBar's sofya.ts). Credits are Sofya's own unit, not dollars.

SOFYA_ME_URL = "https://sofya.co/v1/auth/me"
SOFYA_POOLS = ("credits", "plan_credits", "purchased_credits")


def sofya_reset_text(value: Any) -> str:
    """`2026-11-04 12:00 UTC` for an ISO timestamp with an offset; "" when the reset is null."""
    if value is None:
        return ""
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else None
    except ValueError:
        moment = None
    if moment is None or moment.tzinfo is None:
        raise ProviderFailure("malformed", "Sofya returned an unreadable credit reset time.")
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def parse_sofya(payload: Any) -> tuple[dict[str, Any], str, str]:
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Sofya returned unreadable account data.")
    free = payload.get("is_free_tier")
    pools: dict[str, float | None] = {}
    for key in SOFYA_POOLS:
        raw = payload.get(key)
        if raw is None:
            pools[key] = None  # Null is unknown, not zero.
            continue
        value = number(raw) if isinstance(raw, (int, float)) and not isinstance(raw, bool) else None
        if value is None or value < 0:
            raise ProviderFailure("malformed", "Sofya returned unreadable credit data.")
        pools[key] = value
    if all(value is None for value in pools.values()) or (free is not None and not isinstance(free, bool)):
        raise ProviderFailure("malformed", "Sofya returned unreadable credit data.")
    reset = sofya_reset_text(payload.get("credits_reset_at"))
    plan = "Free tier" if free is True else "Pay as you go" if free is False else "API key"
    notice = f"Free credits reset {reset}; purchased credits never reset." if free is True and reset else ""
    credits = balance_credits("Available credits", "CREDITS", pools["credits"], pools["credits"],
                              granted=pools["plan_credits"], toppedUp=pools["purchased_credits"])
    return credits, plan, notice


@provider_fetcher("sofya", keyed=True)
def fetch_sofya(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "sofya"
    token, missing = key_or_error(provider_id, key_file, "Sofya")
    if missing:
        return missing
    try:
        credits, plan, notice = parse_sofya(http_json(SOFYA_ME_URL, bearer_headers(token), timeout))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Sofya")
    result = base_provider(provider_id)
    result.update(plan=plan, source="Sofya API", credits=credits, notice=notice)
    return result

# --------------------------------------------------------------- v0
#
# v0's billing endpoint (https://v0.app/docs/api/v1/reference/user/get-billing): the documented
# allowance (`limit`, optional `remaining` and `reset`) becomes a credit window. CodexBar's v0.js
# also reads a token balance (`balance.total`, `balance.remaining`, `billingCycle.end`,
# `onDemand.balance`) that the reference does not describe; it becomes spendable credits, with the
# cycle end and on-demand balance as the notice. CodexBar's /rate-limits call is undocumented and
# is not made.

V0_BILLING_URL = "https://api.v0.dev/v1/user/billing"


def parse_v0(payload: Any) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    """(windows, credits, notice) from v0's billing response."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise ProviderFailure("malformed", "v0 returned unreadable billing data.")
    kind = payload.get("billingType", "legacy")
    if kind == "token":
        return parse_v0_token(data)
    if kind == "legacy":
        return parse_v0_legacy(data), None, ""
    raise ProviderFailure("malformed", "v0 returned an unknown billing type.")


def v0_number(data: dict[str, Any], key: str) -> float | None:
    """A numeric field that may be absent; present but unreadable is malformed, not absent."""
    if data.get(key) is None:
        return None
    parsed = number(data[key])
    if parsed is None:
        raise ProviderFailure("malformed", f"v0 returned an unreadable {key} value.")
    return parsed


def parse_v0_legacy(data: dict[str, Any]) -> list[dict[str, Any]]:
    limit = v0_number(data, "limit")
    if limit is None or limit < 0:
        raise ProviderFailure("malformed", "v0 returned no readable credit limit.")
    remaining = v0_number(data, "remaining")
    if limit == 0 or remaining is None:
        return []
    left = clamp(remaining, 0.0, limit)
    used = (limit - left) / limit * 100
    detail = f"{amount_text(left)} of {amount_text(limit)} credits left"
    return [make_window("credits", "Credit limit", used, data.get("reset"), detail=detail)]


def parse_v0_token(data: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any], str]:
    balance = data.get("balance")
    total = number(balance.get("total")) if isinstance(balance, dict) else None
    remaining = number(balance.get("remaining")) if isinstance(balance, dict) else None
    if total is None or remaining is None:
        raise ProviderFailure("malformed", "v0 returned unreadable balance data.")
    notes = []
    cycle = data.get("billingCycle")
    ends = epoch_seconds(cycle.get("end")) if isinstance(cycle, dict) else None
    if ends:
        notes.append("Billing cycle ends " + datetime.fromtimestamp(ends, timezone.utc).strftime("%b %d, %Y %H:%M UTC") + ".")
    on_demand = data.get("onDemand")
    on_demand_balance = number(on_demand.get("balance")) if isinstance(on_demand, dict) else None
    if on_demand_balance is not None:
        notes.append(f"On-demand balance {amount_text(on_demand_balance)} credits.")
    credits = balance_credits("Balance", "CREDITS", remaining, max(0.0, remaining), total=total)
    return [], credits, " ".join(notes)


@provider_fetcher("v0", keyed=True)
def fetch_v0(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "v0"
    token, missing = key_or_error(provider_id, key_file, "v0")
    if missing:
        return missing
    try:
        windows, credits, notice = parse_v0(http_json(V0_BILLING_URL, bearer_headers(token), timeout))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "v0")
    result = base_provider(provider_id)
    result.update(plan="API key", source="v0 API", windows=windows, credits=credits, notice=notice)
    return result

# --------------------------------------------------------------- Manus
#
# Manus's documented v2 API (https://open.manus.ai/docs/v2/usage.availableCredits): the key is sent
# in `x-manus-api-key`. `total_credits` is the spendable balance the reference names as
# authoritative. The next automatic refresh is shown as the notice. CodexBar's cookie-based web RPC
# is not used.

MANUS_CREDITS_URL = "https://api.manus.ai/v2/usage.availableCredits"


def parse_manus(payload: Any) -> tuple[dict[str, Any], str]:
    """(credits, notice) from Manus's available-credits response."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict) or payload.get("ok") is False:
        raise ProviderFailure("malformed", "Manus returned unreadable credit data.")
    total = number(data.get("total_credits"))
    if total is None:
        raise ProviderFailure("malformed", "Manus returned no readable credit total.")
    notice = ""
    refresh = epoch_seconds(data.get("next_refresh_time"))
    if refresh:
        interval = data.get("refresh_interval")
        cadence = f" ({interval})" if interval in ("daily", "weekly") else ""
        notice = "Next refresh " + datetime.fromtimestamp(refresh, timezone.utc).strftime("%b %d, %Y %H:%M UTC") + cadence + "."
    return balance_credits("Credits", "CREDITS", total, max(0.0, total)), notice


@provider_fetcher("manus", keyed=True)
def fetch_manus(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "manus"
    token, missing = key_or_error(provider_id, key_file, "Manus")
    if missing:
        return missing
    headers = {"x-manus-api-key": token, "Accept": "application/json"}
    try:
        credits, notice = parse_manus(http_json(MANUS_CREDITS_URL, headers, timeout))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Manus")
    result = base_provider(provider_id)
    result.update(plan="API key", source="Manus API", credits=credits, notice=notice)
    return result

# --------------------------------------------------------------- TypeSafe
#
# Ported from CodexBar's Resources/Plugins/typesafe.ts and docs/typesafe.md. The prepaid balance
# comes from the billing page's Next.js server action, so the pasted Cookie header is the credential.
TYPESAFE_ORIGIN = "https://console.typesafe.ai"
TYPESAFE_BILLING_URL = TYPESAFE_ORIGIN + "/settings/billing"
TYPESAFE_ACTION_TTL_SECONDS = 12 * 60 * 60
TYPESAFE_MAX_CHUNKS = 60
TYPESAFE_NOTICE_LOTS = 3
TYPESAFE_PAGE_CAP_SECONDS = 6.0
TYPESAFE_CHUNK_CAP_SECONDS = 2.0
TYPESAFE_ACTION_CAP_SECONDS = 6.0
TYPESAFE_SESSION_EXPIRED = "TypeSafe session expired."
TYPESAFE_LOGIN_RE = re.compile(r'\\?"\(auth\)\\?",\{\\?"children\\?":\[\\?"login\\?"')
# A <script> tag and its src. The tags are found by script_sources in one pass over the page; the src pattern only
# ever reads one tag of at most TYPESAFE_MAX_TAG characters, so no page makes it backtrack across the page.
TYPESAFE_SCRIPT_TAG_RE = re.compile(r"<script\b", re.IGNORECASE)
TYPESAFE_SCRIPT_SRC_RE = re.compile(r"""<script\b[^>]*?\bsrc=["']([^"']+)["']""", re.IGNORECASE)
TYPESAFE_MAX_TAG = 4096
TYPESAFE_CHUNK_RE = re.compile(r"\.js(?:$|\?)", re.IGNORECASE)
TYPESAFE_ACTION_RE = re.compile(r'"([0-9a-f]{40,})"[^)]{0,150}"getBillingOverviewResult"', re.IGNORECASE)
TYPESAFE_ACTION_ID_RE = re.compile(r"[0-9a-fA-F]{40,}")


def typesafe_request(
    method: str, url: str, headers: dict[str, str], timeout: float, body: bytes | None = None
) -> tuple[int, dict[str, str], str]:
    """One request with redirects refused. Error statuses are returned, so callers can classify them."""
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    response: Any = None
    deadline = time.monotonic() + timeout
    try:
        try:
            response = urllib.request.build_opener(NoRedirects()).open(request, timeout=timeout)
            status = response.status
        except urllib.error.HTTPError as exc:
            response, status = exc, exc.code
        raw = read_capped(response, MAX_HTTP_RESPONSE_BYTES, deadline)
        reply_headers = {name.lower(): value for name, value in response.headers.items()}
    except (TimeoutError, urllib.error.URLError, OSError, http.client.HTTPException) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower():
            raise ProviderFailure("timeout", "The usage request timed out.") from None
        raise ProviderFailure(
            "network", "Could not reach the usage endpoint. Check the connection and TLS certificate."
        ) from None
    finally:
        if response is not None:
            response.close()
    if len(raw) > MAX_HTTP_RESPONSE_BYTES:
        raise ProviderFailure("malformed", "The provider returned unexpectedly large usage data.")
    return status, reply_headers, raw.decode("utf-8", errors="replace")


def script_sources(page: str) -> list[str]:
    """The src of each <script> tag in `page`, which runs to the next ">"; longer tags are skipped. The search
    resumes after that ">", so the page is read once however many tags it leaves unclosed."""
    sources: list[str] = []
    position = 0
    while (tag := TYPESAFE_SCRIPT_TAG_RE.search(page, position)) is not None:
        end = page.find(">", tag.start())
        if end < 0:
            break
        if end + 1 - tag.start() <= TYPESAFE_MAX_TAG and (match := TYPESAFE_SCRIPT_SRC_RE.match(page, tag.start(), end + 1)):
            sources.append(match.group(1))
        position = end + 1
    return sources


def typesafe_check(status: int, text: str) -> None:
    """Classify a billing or discovery reply. A sign-in page served with HTTP 200 counts as an expired session."""
    if status in (401, 403) or 300 <= status < 400:
        raise ProviderFailure("expired", TYPESAFE_SESSION_EXPIRED)
    if status == 429:
        raise ProviderFailure("rate_limited", "TypeSafe rate limit reached.")
    if status == 408 or status >= 500:
        raise ProviderFailure("http", "TypeSafe billing is unavailable.", status)
    if not 200 <= status < 300:
        raise ProviderFailure("http", f"TypeSafe returned HTTP {status}.", status)
    if TYPESAFE_LOGIN_RE.search(text):
        raise ProviderFailure("expired", TYPESAFE_SESSION_EXPIRED)


def discover_typesafe_action(cookie: str, deadline: float) -> str:
    """The billing server action id, found in the script chunks the billing page loads."""
    status, _, page = typesafe_request(
        "GET", TYPESAFE_BILLING_URL,
        {"Cookie": cookie, "Accept": "text/html", "User-Agent": SIGNIN_USER_AGENT},
        min(TYPESAFE_PAGE_CAP_SECONDS, time_left(deadline)),
    )
    typesafe_check(status, page)
    chunks: list[str] = []
    for source in script_sources(page):
        if source.startswith("/"):
            source = TYPESAFE_ORIGIN + source
        if source.startswith(TYPESAFE_ORIGIN + "/") and TYPESAFE_CHUNK_RE.search(source):
            chunks.append(source)
    failure: ProviderFailure | None = None
    for url in list(dict.fromkeys(chunks))[:TYPESAFE_MAX_CHUNKS]:
        try:
            status, _, chunk = typesafe_request(
                "GET", url, {"Accept": "*/*", "User-Agent": SIGNIN_USER_AGENT},
                min(TYPESAFE_CHUNK_CAP_SECONDS, time_left(deadline)),
            )
            if status in (408, 429) or status >= 500:
                typesafe_check(status, chunk)
        except ProviderFailure as exc:
            if failure is None:
                failure = exc
            continue
        match = TYPESAFE_ACTION_RE.search(chunk) if 200 <= status < 300 else None
        if match:
            return match.group(1)
    if failure is not None:
        raise failure
    raise ProviderFailure("malformed", "TypeSafe billing page format changed: action id not found.")


def typesafe_cache_path() -> Path:
    return history_path().parent / "typesafe-action.json"


def cached_typesafe_action(now: float) -> str:
    """The cached action id while it is fresh. Only the id is ever stored, never the cookie."""
    try:
        cached = read_json(typesafe_cache_path(), 4096)
    except (OSError, ValueError, RecursionError):
        return ""
    if not isinstance(cached, dict):
        return ""
    action, expires = cached.get("actionId"), number(cached.get("expiresAt"))
    if isinstance(action, str) and TYPESAFE_ACTION_ID_RE.fullmatch(action) and expires is not None and expires > now:
        return action
    return ""


def remember_typesafe_action(action: str, now: float) -> None:
    try:
        atomic_write_json(typesafe_cache_path(),
                          {"actionId": action, "expiresAt": int(now) + TYPESAFE_ACTION_TTL_SECONDS})
    except OSError:
        pass  # Losing the cache only means rediscovering the id on the next refresh.


def forget_typesafe_action() -> None:
    try:
        typesafe_cache_path().unlink(missing_ok=True)
    except OSError:
        pass


def post_typesafe_billing(cookie: str, action: str, deadline: float) -> tuple[int, dict[str, str], str]:
    return typesafe_request(
        "POST", TYPESAFE_BILLING_URL,
        {
            "Cookie": cookie,
            "Origin": TYPESAFE_ORIGIN,
            "Next-Action": action,
            "Accept": "text/x-component",
            "Content-Type": "application/json",
            "User-Agent": SIGNIN_USER_AGENT,
        },
        min(TYPESAFE_ACTION_CAP_SECONDS, time_left(deadline)),
        body=b"[]",
    )


def typesafe_billing_reply(cookie: str, deadline: float) -> str:
    action = cached_typesafe_action(time.time())
    if not action:
        action = discover_typesafe_action(cookie, deadline)
        remember_typesafe_action(action, time.time())
    status, headers, text = post_typesafe_billing(cookie, action, deadline)
    if status == 404 and headers.get("x-nextjs-action-not-found") == "1":
        # The cached id went stale, so rediscover once and retry once.
        forget_typesafe_action()
        action = discover_typesafe_action(cookie, deadline)
        remember_typesafe_action(action, time.time())
        status, headers, text = post_typesafe_billing(cookie, action, deadline)
    typesafe_check(status, text)
    return text


def typesafe_plan(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    plan = value.strip()
    if plan == "free_plan":
        return "Free"
    return " ".join(part[:1].upper() + part[1:].lower() for part in re.split(r"[_-]+", plan) if part)


def typesafe_lots(value: Any) -> list[tuple[float, float, datetime]]:
    """Credit lots with a balance left and a readable expiry, as (amount, remaining, local expiry)."""
    lots: list[tuple[float, float, datetime]] = []
    items = value if isinstance(value, list) else []
    for item in items:
        if not isinstance(item, dict):
            continue
        amount, remaining = number(item.get("amount")), number(item.get("remaining"))
        expires = item.get("expiresAt")
        stamp = utc_timestamp(expires) if isinstance(expires, str) else None
        if amount is None or remaining is None or remaining <= 0 or stamp is None:
            continue
        try:
            lots.append((amount, remaining, datetime.fromtimestamp(stamp)))
        except (OverflowError, OSError, ValueError):
            continue
    return lots


def typesafe_notice(lots: list[tuple[float, float, datetime]]) -> str:
    parts = [
        f"${remaining:,.2f} of ${amount:,.2f} expires {when:%b} {when.day}"
        for amount, remaining, when in lots[:TYPESAFE_NOTICE_LOTS]
    ]
    if len(lots) > TYPESAFE_NOTICE_LOTS:
        parts.append(f"and {len(lots) - TYPESAFE_NOTICE_LOTS} more")
    return "; ".join(parts)


def parse_typesafe_billing(text: str) -> dict[str, Any]:
    """The billing numbers from the action's reply, which is a few `id:JSON` lines."""
    reply: dict[str, Any] | None = None
    for line in re.split(r"\r?\n", text):
        separator = line.find(":")
        if separator < 1:
            continue
        try:
            candidate = json.loads(line[separator + 1:])
        except (ValueError, RecursionError):
            continue
        if isinstance(candidate, dict) and "ok" in candidate:
            reply = candidate
            break
    if reply is None:
        raise ProviderFailure("malformed", "TypeSafe billing response format changed: missing result.")
    if reply["ok"] is not True:
        raise ProviderFailure("http", "TypeSafe billing request failed.")
    data = reply.get("data")
    billing = data.get("billing") if isinstance(data, dict) else None
    if not isinstance(billing, dict):
        raise ProviderFailure("malformed", "TypeSafe billing response format changed: missing billing.")
    spent, balance = number(billing.get("spent")), number(billing.get("balance"))
    if spent is None or balance is None:
        raise ProviderFailure("malformed", "TypeSafe billing response format changed: missing billing numbers.")
    return {
        "plan": typesafe_plan(billing.get("plan")),
        "credits": balance_credits("Balance", "USD", balance, max(0.0, balance), spend={"monthly": usd(spent)}),
        "notice": typesafe_notice(typesafe_lots(billing.get("credits"))),
    }


@provider_fetcher("typesafe", keyed=True)
def fetch_typesafe(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "typesafe"
    token, missing = key_or_error(provider_id, key_file, "TypeSafe")
    if missing:
        if missing["errorKind"] == "no_credentials":
            missing["message"] = ("No TypeSafe Cookie header was found. Paste the one from "
                                  "console.typesafe.ai/settings/billing under Settings → Providers.")
        return missing
    deadline = time.monotonic() + timeout
    try:
        cookie = pasted_cookie(token, "TypeSafe", "the billing page")
        fields = parse_typesafe_billing(typesafe_billing_reply(cookie, deadline))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "TypeSafe",
                           fix="Paste a fresh Cookie header under Settings → Providers.")
    result = base_provider(provider_id)
    result.update(source="TypeSafe billing page", **fields)
    return result


# --------------------------------------------------------------- Xiaomi MiMo
#
# Ported from CodexBar's MiMoUsageFetcher.swift and docs/mimo.md. MiMo serves the balance and the
# Token Plan only to its signed-in console, not to API keys (sk-… or tp-…), so the pasted Cookie
# header is the credential, as for TypeSafe. Every reply is a `{code, message, data}` envelope.
MIMO_ORIGIN = "https://platform.xiaomimimo.com"
MIMO_API = MIMO_ORIGIN + "/api/v1"
MIMO_CONSOLE = MIMO_ORIGIN + "/#/console/balance"
# The console session itself; CodexBar refuses a header without them too.
MIMO_SESSION_COOKIES = ("api-platform_serviceToken", "userId")
MIMO_PAY_AS_YOU_GO = "Pay as you go"


def mimo_headers(token: str) -> dict[str, str]:
    """The console's request headers around the pasted session. The console names the browser's zone
    in x-timeZone; UTC is asked for here because `currentPeriodEnd` is read as UTC."""
    cookie = pasted_cookie(token, "Xiaomi MiMo", "the balance console")
    names = {part.split("=", 1)[0].strip() for part in cookie.split(";")}
    absent = [name for name in MIMO_SESSION_COOKIES if name not in names]
    if absent:
        raise ProviderFailure("expired", f"The saved Cookie header has no {' or '.join(absent)} cookie. "
                              "Copy it again from the balance console while signed in.")
    return {"Cookie": cookie, "Accept": "application/json", "Origin": MIMO_ORIGIN, "Referer": MIMO_CONSOLE,
            "x-timeZone": "UTC+00:00", "User-Agent": SIGNIN_USER_AGENT}


def mimo_data(path: str, headers: dict[str, str], deadline: float) -> Any:
    """`data` from one console reply. A redirect to the sign-in page, HTTP 401/403, or code 401/403
    means the session is over; any other nonzero code is the console's own refusal."""
    try:
        payload = http_json(MIMO_API + path, headers, time_left(deadline))
    except ProviderFailure as exc:
        if getattr(exc, "http_status", None) in range(300, 400):
            raise ProviderFailure("expired", "Xiaomi MiMo sent the request to its sign-in page.") from None
        raise
    code = number(payload.get("code")) if isinstance(payload, dict) else None
    if code is None:
        raise ProviderFailure("malformed", "Xiaomi MiMo returned unreadable account data.")
    if code in (401, 403):
        raise ProviderFailure("expired", "Xiaomi MiMo rejected the console session.")
    if code != 0:
        raise ProviderFailure("http", f"Xiaomi MiMo refused the request (code {code:.0f}).")
    return payload.get("data")


def parse_mimo_balance(data: Any) -> dict[str, Any]:
    """The prepaid balance with its paid (`cashBalance`) and granted (`giftBalance`) parts. The
    amounts are numeric text, and a part the console leaves blank is unknown."""
    fields = data if isinstance(data, dict) else {}
    balance = usd(fields.get("balance"))
    currency = str(fields.get("currency") or "").strip().upper()
    if balance is None or not currency:
        raise ProviderFailure("malformed", "Xiaomi MiMo returned no balance.")
    return balance_credits("Balance", currency, balance, max(0.0, balance),
                           granted=usd(fields.get("giftBalance")), toppedUp=usd(fields.get("cashBalance")))


def parse_mimo_plan(data: Any) -> tuple[str, int | None, bool]:
    """The plan's name, when its month ends, and whether it has ended (`expired`). An account without a Token
    Plan pays as it goes. The code can carry the billing period (`lite:year`); `currentPeriodEnd` is UTC wall time."""
    fields = data if isinstance(data, dict) else {}
    code = str(fields.get("planCode") or "").split(":")[0].strip()
    if not code:
        return MIMO_PAY_AS_YOU_GO, None, False
    plan = "Token Plan " + code.title()
    if fields.get("expired") is True:
        return plan, None, True
    return plan, utc_timestamp(fields.get("currentPeriodEnd")), False


def parse_mimo_usage(data: Any, resets_at: int | None) -> list[dict[str, Any]]:
    """The month's credit allowance from its first item, the month's total (`month_total_token`).
    The share comes from the counts: the reported `percent` is a fraction, 0.0505 for 5.05%."""
    month = data.get("monthUsage") if isinstance(data, dict) else None
    items = dict_list(month.get("items")) if isinstance(month, dict) else []
    used, limit = (number(items[0].get(key)) for key in ("used", "limit")) if items else (None, None)
    if used is None or limit is None or limit <= 0:
        return []
    return [make_window("monthly", "Monthly credits", used / limit * 100.0, resets_at, None,
                        f"{amount_text(used)} of {amount_text(limit)} credits")]


@provider_fetcher("mimo", keyed=True)
def fetch_mimo(timeout: float, key_file: Path | None = None) -> dict[str, Any]:
    provider_id = "mimo"
    token, missing = key_or_error(provider_id, key_file, "Xiaomi MiMo")
    if missing:
        if missing["errorKind"] == "no_credentials":
            missing["message"] = ("No Xiaomi MiMo Cookie header was found. Paste the one from "
                                  "platform.xiaomimimo.com/#/console/balance under Settings → Providers.")
        return missing
    try:
        headers = mimo_headers(token)
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    deadline = time.monotonic() + timeout
    try:
        credits = parse_mimo_balance(mimo_data("/balance", headers, deadline))
    except ProviderFailure as exc:
        return keyed_error(provider_id, exc, "Xiaomi MiMo",
                           fix="Paste a fresh Cookie header under Settings → Providers.")
    plan, windows, ended = "", [], False
    # The Token Plan adds to the balance: a failed plan request never hides what was read.
    try:
        plan, resets_at, ended = parse_mimo_plan(mimo_data("/tokenPlan/detail", headers, deadline))
        if plan != MIMO_PAY_AS_YOU_GO and not ended:
            windows = parse_mimo_usage(mimo_data("/tokenPlan/usage", headers, deadline), resets_at)
    except ProviderFailure:
        pass
    result = base_provider(provider_id)
    result.update(plan=plan, source="Xiaomi MiMo console", windows=windows, credits=credits)
    return mark_subscription_ended(result) if ended else result


# --------------------------------------------------------------- CLIProxyAPI


def cliproxy_key_path() -> Path:
    override = os.environ.get("CLIPROXY_API_KEY_FILE")
    if override:
        return Path(override).expanduser()
    return config_folder() / "cliproxy.key"


def read_private_key(path: Path, name: str, page: str = "Providers") -> str:
    """One ASCII secret from a regular 0600 file owned by the user; the error names `name` and the Settings `page`
    that saves it, never the secret."""
    try:
        # NONBLOCK also prevents a misconfigured FIFO from stalling the poll.
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ProviderFailure("config", f"{name} file must be a regular file owned by you with mode 0600.")
            raw = os.read(fd, 8193)
        finally:
            os.close(fd)
    except OSError:
        raise ProviderFailure("config", f"{name} could not be read. Enter it again under Settings → {page}.") from None
    try:
        key = raw.decode("utf-8").strip()
    except UnicodeDecodeError:
        key = ""
    if len(raw) > 8192 or not key or any(ord(char) < 32 or ord(char) > 126 for char in key):
        raise ProviderFailure("config", f"{name} file must contain one nonempty ASCII key.")
    return key


def read_cliproxy_key(path: Path) -> str:
    return read_private_key(path, "Proxy management key", "Sources")


def normalize_cliproxy_url(address: str) -> str:
    try:
        if any(ord(char) < 32 or ord(char) == 127 for char in address):
            raise ValueError
        parts = urllib.parse.urlsplit(address.strip())
        parts.port  # Validate the port without echoing a possibly secret URL.
        if (parts.scheme not in ("http", "https") or not parts.hostname
                or parts.username is not None or parts.password is not None
                or parts.query or parts.fragment):
            raise ValueError
        path = parts.path.rstrip("/")
        for suffix in ("/management.html", "/v8/management/credentials", "/v8/management",
                       "/v0/management/auth-files", "/v0/management"):
            if path.endswith(suffix):
                path = path[:-len(suffix)].rstrip("/")
                break
        if any(segment in (".", "..") for segment in urllib.parse.unquote(path).split("/")):
            raise ValueError
        return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, "", ""))
    except (TypeError, ValueError):
        raise ProviderFailure("config", "Proxy URL must be an HTTP(S) server or management URL without credentials, query, or fragment.") from None


# Management API path -> the v0 path of proxies older than the v8 API; CLIProxyAPI 8.2.0 removed v0.
CLIPROXY_V0_PATHS = {"credentials": "auth-files", "requests/api-call": "api-call"}


class CliProxyClient:
    def __init__(self, address: str, key: str):
        self.base_url = normalize_cliproxy_url(address)
        self.key = key
        self.v0: bool | None = None  # Unknown until the first answer.
        self.opener: urllib.request.OpenerDirector | None = None

    def key_opener(self) -> urllib.request.OpenerDirector:
        """One opener for this client's requests (secret_opener): the management key reaches HTTPS with a verified
        certificate, or plain HTTP only on this computer or through Tailscale."""
        if self.opener is None:
            self.opener = secret_opener(self.base_url, SECRET_LOOKUP_SECONDS, NoRedirects())
            if self.opener is None:
                raise ProviderFailure("config", "The proxy management key goes over " + PLAIN_HTTP_SECRET)
        return self.opener

    def request(self, path: str, timeout: float, payload: dict[str, Any] | None = None) -> Any:
        deadline = time.monotonic() + timeout
        if not self.v0:
            try:
                answer = self.send("/v8/management/" + path, timeout, payload)
                self.v0 = False
                return answer
            except ProviderFailure as failure:
                if failure.http_status != 404 or self.v0 is False:
                    raise
        answer = self.send("/v0/management/" + CLIPROXY_V0_PATHS[path], max(0.1, deadline - time.monotonic()), payload)
        self.v0 = True
        return answer

    def send(self, path: str, timeout: float, payload: dict[str, Any] | None) -> Any:
        headers = {"Authorization": "Bearer " + self.key, "Accept": "application/json"}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=body, headers=headers)
        opener = self.key_opener()
        deadline = time.monotonic() + timeout
        try:
            with opener.open(request, timeout=timeout) as response:
                raw = read_capped(response, MAX_HTTP_RESPONSE_BYTES, deadline)
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code in (401, 403):
                raise ProviderFailure("config", "CLIProxyAPI rejected the management key or remote management access.") from None
            if exc.code == 429:
                raise ProviderFailure("rate_limited", "CLIProxyAPI is rate limiting management requests.") from None
            raise ProviderFailure("http", f"CLIProxyAPI management endpoint returned HTTP {exc.code}.", exc.code) from None
        except (TimeoutError, urllib.error.URLError, OSError) as exc:
            if foreign_local_server(exc):
                raise ProviderFailure("config", FOREIGN_LOCAL_SERVER) from None
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower():
                raise ProviderFailure("timeout", "CLIProxyAPI usage request timed out.") from None
            raise ProviderFailure("network", "Could not reach CLIProxyAPI. Check the server URL, network, and TLS certificate.") from None
        if len(raw) > MAX_HTTP_RESPONSE_BYTES:
            raise ProviderFailure("malformed", "CLIProxyAPI returned unexpectedly large usage data.")
        try:
            return json.loads(raw)
        except (ValueError, UnicodeDecodeError, RecursionError):
            raise ProviderFailure("malformed", "CLIProxyAPI returned unreadable JSON.") from None

    def auth_files(self, timeout: float) -> list[dict[str, Any]]:
        payload = self.request("credentials", timeout)
        if not isinstance(payload, dict) or not isinstance(payload.get("files"), list):
            raise ProviderFailure("malformed", "CLIProxyAPI returned an invalid account list.")
        return [entry for entry in payload["files"] if isinstance(entry, dict)]

    def usage(self, entry: dict[str, Any], url: str, headers: dict[str, str], timeout: float,
              data: dict[str, Any] | None = None) -> Any:
        index = entry.get("auth_index") or entry.get("authIndex")
        if not isinstance(index, str) or not index.strip():
            raise ProviderFailure("config", "CLIProxyAPI account has no auth_index. Check the account in its management panel.")
        request = {
            "auth_index": index, "method": "POST" if data is not None else "GET", "url": url,
            "header": {"Authorization": "Bearer $TOKEN$", "Accept": "application/json", **headers},
        }
        if data is not None:
            request["data"] = json.dumps(data)
        payload = self.request("requests/api-call", timeout, request)
        if not isinstance(payload, dict):
            raise ProviderFailure("malformed", "CLIProxyAPI returned an invalid usage response.")
        status = number(payload.get("status_code", payload.get("statusCode")))
        if status is None or status != int(status):
            raise ProviderFailure("malformed", "CLIProxyAPI omitted the upstream HTTP status.")
        if status in (401, 403):
            raise ProviderFailure("expired", "The managed sign-in was rejected. Sign in again through CLIProxyAPI, then refresh.")
        if status == 429:
            raise ProviderFailure("rate_limited", "The managed provider is rate limiting usage checks.")
        if not 200 <= status < 300:
            raise ProviderFailure("http", f"The managed usage endpoint returned HTTP {int(status)}.", int(status))
        body = payload.get("body")
        if isinstance(body, dict):
            return body
        try:
            return json.loads(body)
        except (TypeError, ValueError):
            raise ProviderFailure("malformed", "The managed provider returned unreadable usage data.") from None


CLIPROXY_CODEX_HEADER = "x-codex-"
CLIPROXY_SEEN_SOURCE = "Last response through CLIProxyAPI"
# Not CLIPROXY_SEEN_SOURCE, which marks what stands in for a failed lookup: Claude has none.
CLAUDE_PROXY_SOURCE = "Claude's last response through CLIProxyAPI"


def cliproxy_observation(raw: Any, prefix: str) -> tuple[int, dict[str, Any]] | None:
    """When the proxy saw a response and what its headers under `prefix` said of the limits, or None without both."""
    signals = raw.get("signals") if isinstance(raw, dict) else None
    observed_at = utc_timestamp(raw.get("observed_at")) if isinstance(signals, dict) else None
    if observed_at is None:
        return None
    return observed_at, {name.lower().removeprefix(prefix): value for name, value in signals.items()
                         if name.lower().startswith(prefix)}


CODEX_WINDOW_HEADER = re.compile(r"(?:(?P<limit>.+)-)?(?P<role>primary|secondary)-used-percent")


def cliproxy_codex_limit(observed_at: int, signals: dict[str, Any], limit: str) -> dict[str, Any]:
    """One limit of a Codex response's headers, in the shape Codex's usage endpoint gives it."""
    windows: dict[str, Any] = {}
    for role in ("primary", "secondary"):
        header = f"{limit}-{role}-" if limit else role + "-"
        minutes, reset_in = number(signals.get(header + "window-minutes")), number(signals.get(header + "reset-after-seconds"))
        reset = epoch_seconds(signals.get(header + "reset-at"))
        if not any((number(signals.get(header + "used-percent")), minutes, reset, reset_in)):
            continue  # A limit the plan does not have comes as zeros.
        windows[role + "_window"] = {
            "used_percent": signals.get(header + "used-percent"),
            "limit_window_seconds": minutes * 60 if minutes is not None else None,
            "reset_at": reset if reset is not None or reset_in is None else observed_at + reset_in}
    return windows


def codex_seen_limits(entry: dict[str, Any], since: float) -> tuple[int, dict[str, Any]] | None:
    """When the proxy last saw the account's own limits after `since` (or a model's, when it saw no other), and those
    limits with the model limits in the last response of each model; None when no response named any. The last response
    of all may name no limits (a bare Retry-After). The headers name no banked resets, so there is no count of them."""
    models = entry.get("model_quotas")
    rows = [cliproxy_observation(raw, CLIPROXY_CODEX_HEADER)
            for raw in (entry.get("quota"), *(models.values() if isinstance(models, dict) else ()))]
    seen = sorted((row for row in rows if row and row[0] >= since), key=lambda row: row[0], reverse=True)
    def measures(row: tuple[int, dict[str, Any]], of_account: bool) -> bool:
        return any((match := CODEX_WINDOW_HEADER.fullmatch(header)) and (match.group("limit") is None) is of_account
                   and number(used) is not None for header, used in row[1].items())

    latest = next((row for of_account in (True, False) for row in seen if measures(row, of_account)), None)
    if latest is None:
        return None
    claims = entry.get("id_token") if isinstance(entry.get("id_token"), dict) else {}
    observed_at, signals = latest
    payload: dict[str, Any] = {"plan_type": signals.get("plan-type") or claims.get("plan_type"),
                               "rate_limit": cliproxy_codex_limit(observed_at, signals, "")}
    if "credits-balance" in signals:
        payload["credits"] = {"balance": signals["credits-balance"], **{
            key: str(signals.get("credits-" + key.replace("_", "-"))).lower() == "true" for key in ("has_credits", "unlimited")}}
    extra: dict[str, Any] = {}
    for observed_at, signals in seen:
        for header in signals:
            match = CODEX_WINDOW_HEADER.fullmatch(header)
            limit = match.group("limit") if match else None
            if not limit:
                continue
            name = str(signals.get(limit + "-limit-name") or limit.removeprefix("additional-").replace("-", " ").title())
            # One limit has other header names over HTTP than over a websocket; only its own name is the same.
            extra.setdefault(re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
                             {"limit_name": name, "rate_limit": cliproxy_codex_limit(observed_at, signals, limit)})
    payload["code_review_rate_limit"] = extra.pop("code-review", {}).get("rate_limit")
    payload["additional_rate_limits"] = [extra[limit] for limit in sorted(extra)]
    windows, credits, plan = parse_cliproxy_codex(payload)
    raw_plan = str(payload["plan_type"] or "")
    return latest[0], {"windows": windows, "credits": credits, "planType": clean_message(raw_plan),
                       "plan": clean_message(plan or CODEX_PLAN_LABELS.get(raw_plan, raw_plan.replace("_", " ").title()))}


def past_resets_unused(windows: list[dict[str, Any]], now: float) -> list[dict[str, Any]]:
    """Limits seen earlier, with the ones whose reset has passed since as unused."""
    return [dict(window, used=0.0, remaining=100.0, resetsAt=None)
            if window["resetsAt"] is not None and window["resetsAt"] <= now else window for window in windows]


CLIPROXY_CLAUDE_HEADER = "anthropic-ratelimit-unified-"
# Max accounts have no 5-hour limit, and only Fable responses name the Fable one.
CLIPROXY_CLAUDE_WINDOWS = (("5h", "session", "5-hour limit", FIVE_HOURS), ("7d", "weekly", "Weekly limit", SEVEN_DAYS),
                           ("7d_oi", "fable-weekly", "Fable weekly", SEVEN_DAYS))


def claude_seen_limits(raw: Any) -> tuple[int, dict[str, dict[str, Any]]] | None:
    """When the proxy saw a Claude response, and the limits it named by row id; None when it named none."""
    observation = cliproxy_observation(raw, CLIPROXY_CLAUDE_HEADER)
    limits = {}
    for part, window_id, label, seconds in CLIPROXY_CLAUDE_WINDOWS if observation else ():
        used = number(observation[1].get(part + "-utilization"))
        resets_at = epoch_seconds(observation[1].get(part + "-reset"))
        if used is not None and resets_at is not None:
            limits[window_id] = make_window(window_id, label, used * 100, resets_at, seconds)
    return (observation[0], limits) if limits else None


def claude_seen_reading(entry: dict[str, Any]) -> dict[str, Any]:
    """A Claude account's limits as Anthropic named them in the last responses the proxy passed on. Nothing here sends
    a request. Like a status line record, a reading older than CLAUDE_STATUS_FRESH_SECONDS is stale. The Fable limit
    counts while its response is at most STALE_READING_SECONDS older than the last one with the account's own limits."""
    kind = str(entry.get("organization_type") or "").removeprefix("claude_").replace("_", " ").title()
    # A Team seat can have a Max tier, so the tier only tells the Max plans apart.
    reading: dict[str, Any] = {"plan": claude_plan({"planDisplayName": "" if kind == "Max" else kind,
                                                    "organizationRateLimitTier": entry.get("rate_limit_tier")})
                               or claude_plan({"planDisplayName": kind})}
    subscription = claude_account_subscription({"organizationType": entry.get("organization_type")})
    if subscription is not None:
        reading["subscription"] = subscription
    models = entry.get("model_quotas")
    rows = [claude_seen_limits(raw) for raw in (entry.get("quota"), *(models.values() if isinstance(models, dict) else ()))]
    seen = sorted((row for row in rows if row), key=lambda row: row[0], reverse=True)
    if not seen:
        return {**reading, "notice": "No Claude request through the proxy has reported this account's limits yet."}
    last_at, last = next((row for row in seen if row[1].keys() - {"fable-weekly"}), seen[0])
    fable = next((dict(limits["fable-weekly"], seenAt=at) for at, limits in seen
                  if "fable-weekly" in limits and last_at - at <= STALE_READING_SECONDS), None)
    windows = [window for window_id, window in last.items() if window_id != "fable-weekly"] + ([fable] if fable else [])
    now = time.time()
    seen_at = min(last_at, now)
    stamp = datetime.fromtimestamp(seen_at, timezone.utc).isoformat()
    reading.update(windows=past_resets_unused(windows, now), fetchedAt=stamp)
    if now - seen_at > CLAUDE_STATUS_FRESH_SECONDS:
        reading.update(stale=True, readAt=stamp, errorKind="proxy_idle")
    return reading


def codex_seen_instead(entry: dict[str, Any], failed: dict[str, Any]) -> dict[str, Any]:
    """A Codex account whose lookup failed, with the limits the proxy last saw in a response it passed on: a stale
    reading from that time. `failed` itself when the proxy saw none within STALE_READING_SECONDS, or when the account
    needs the user."""
    now = time.time()
    if failed.get("errorKind") not in STALE_READING_ERROR_KINDS | {"malformed"}:
        return failed
    seen = codex_seen_limits(entry, now - STALE_READING_SECONDS)
    if seen is None or not seen[1]["windows"]:  # A limit sent as zeros is no limit.
        return failed
    observed_at, limits = seen
    limits["windows"] = past_resets_unused(limits["windows"], now)
    seen_at = datetime.fromtimestamp(min(observed_at, now), timezone.utc).isoformat()
    return {**failed, **limits, "status": "ok", "stale": True, "source": CLIPROXY_SEEN_SOURCE, "fetchedAt": seen_at, "readAt": seen_at}


# The names quota plugins give the usual limits -> row id, label and length. Others keep their own name.
CLIPROXY_PLUGIN_WINDOWS = {
    **dict.fromkeys(("5h", "five_hour", "session"), ("session", "5-hour limit", FIVE_HOURS)),
    **dict.fromkeys(("7d", "seven_day", "weekly"), ("weekly", "Weekly limit", SEVEN_DAYS)),
    "monthly": ("monthly", "Monthly limit", THIRTY_DAYS)}


def has_quota_plugin(entry: dict[str, Any]) -> bool:
    return entry.get("supports_quota") is True and isinstance(entry.get("quota_plugin_id"), str) and bool(entry["quota_plugin_id"])


def parse_cliproxy_plugin(provider_id: str, payload: Any) -> tuple[list[dict[str, Any]], str]:
    """The limits and plan in the answer every quota plugin of CLIProxyAPI gives (QuotaFetchResponse in its SDK)."""
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "The proxy's quota plugin returned an unexpected answer.")
    names = {**CLIPROXY_PLUGIN_WINDOWS, **({row[0]: row[1:] for row in OPENCODE_WINDOWS} if provider_id == "opencode" else {})}
    groups = dict_list(payload.get("groups"))
    windows: list[dict[str, Any]] = []
    taken: dict[str, int] = {}
    for group in groups:
        title = clean_message(group.get("displayName") or group.get("display_name") or "") if len(groups) > 1 else ""
        for bucket in dict_list(group.get("buckets")):
            left = number(bucket.get("remainingFraction", bucket.get("remaining_fraction")))
            if left is None or not 0 <= left <= 1:
                continue
            raw = clean_message(bucket.get("window") or "")
            window_id, label, seconds = names.get(raw.lower()) or (raw, raw.replace("_", " ").capitalize() or "Limit", None)
            window_id = re.sub(r"[^a-z0-9]+", "-", f"{title} {window_id}".lower()).strip("-") or "limit"
            taken[window_id] = taken.get(window_id, 0) + 1
            if taken[window_id] > 1:
                window_id += f"-{taken[window_id]}"
            windows.append(make_window(window_id, f"{title} · {label}" if title else label, 100 * (1 - left),
                                       bucket.get("resetTime") or bucket.get("reset_time"), seconds))
    subscription = payload.get("subscription") if isinstance(payload.get("subscription"), dict) else {}
    return windows, str(subscription.get("tierName") or subscription.get("tier_name") or subscription.get("plan") or "")


def parse_cliproxy_codex(payload: Any) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str]:
    if not isinstance(payload, dict):
        raise ProviderFailure("malformed", "Codex returned an unexpected usage payload.")
    # Translate the proxy's upstream snake_case shape to the existing RPC
    # normalizer, preserving all model-scoped windows and credit semantics.
    snapshots = {}
    extra = payload.get("additional_rate_limits")
    limits = [("codex", "", payload.get("rate_limit"))]
    if isinstance(payload.get("code_review_rate_limit"), dict):
        limits.append(("code-review", "Code review", payload["code_review_rate_limit"]))
    if isinstance(extra, list):
        limits.extend((f"additional-{i}", str(row.get("limit_name") or "Additional limit"), row.get("rate_limit"))
                      for i, row in enumerate(extra) if isinstance(row, dict))
    for bucket_id, label, limit in limits:
        snapshot: dict[str, Any] = {"limitName": label, "planType": payload.get("plan_type")}
        if isinstance(limit, dict):
            for role in ("primary", "secondary"):
                window = limit.get(role + "_window")
                if isinstance(window, dict):
                    seconds = number(window.get("limit_window_seconds"))
                    reset = window.get("reset_at")
                    if epoch_seconds(reset) is None:
                        reset_in = number(window.get("reset_after_seconds"))
                        reset = time.time() + reset_in if reset_in is not None and reset_in >= 0 else None
                    snapshot[role] = {
                        "usedPercent": window.get("used_percent"), "resetsAt": reset,
                        "windowDurationMins": seconds / 60 if seconds is not None else None,
                    }
        if bucket_id == "codex" and isinstance(payload.get("credits"), dict):
            credit = payload["credits"]
            snapshot["credits"] = {"hasCredits": credit.get("has_credits"),
                                   "unlimited": credit.get("unlimited"), "balance": credit.get("balance")}
        snapshots[bucket_id] = snapshot
    normalized: dict[str, Any] = {"rateLimitsByLimitId": snapshots}
    reset_credits = payload.get("rate_limit_reset_credits")
    if isinstance(reset_credits, dict):
        normalized["rateLimitResetCredits"] = {"availableCount": reset_credits.get("available_count")}
    windows, credits, plan, _ = parse_codex_rate_limits(normalized)
    return windows, credits, plan


def parse_antigravity_usage(payload: Any, *, untouched_is_unknown: bool = True) -> list[dict[str, Any]]:
    """Quota buckets as windows, Gemini before Claude/GPT and 5-hour before weekly.

    A bucket without a fraction, or a disabled one, is unknown rather than exhausted: proto3 JSON
    drops a zero fraction. CLIProxyAPI signs in with a third-party OAuth client, which Cloud Code
    can answer with a placeholder of untouched limits (CodexBar AntigravityRemoteUsageFetcher.swift
    L139-142), so there a summary with every limit untouched is unknown. Antigravity's own
    processes pass `untouched_is_unknown=False`: untouched is their normal state after a reset."""
    body = payload
    if isinstance(payload, dict) and not isinstance(payload.get("groups"), list):
        body = next((payload[key] for key in ("response", "summary") if isinstance(payload.get(key), dict)), payload)
    if not isinstance(body, dict) or not isinstance(body.get("groups"), list):
        raise ProviderFailure("malformed", "Antigravity returned an unexpected quota summary.")
    if not antigravity_code_ok(payload.get("code")):
        raise ProviderFailure("http", "Antigravity reported a quota error.")
    rows = []
    for group_index, group in enumerate(body["groups"]):
        if not isinstance(group, dict) or not isinstance(group.get("buckets"), list):
            continue
        title = antigravity_group_title(group)
        for bucket_index, bucket in enumerate(group["buckets"]):
            if not isinstance(bucket, dict):
                continue
            cadence = antigravity_cadence(bucket)
            order = (ANTIGRAVITY_GROUP_ORDER.get(title, 2), group_index, {"session": 0, "weekly": 1}.get(cadence, 2),
                     bucket_index)
            fraction = None if bucket.get("disabled") is True else antigravity_fraction(bucket)
            rows.append((order, title, cadence, bucket, fraction))
    rows.sort(key=lambda row: row[0])
    untouched = untouched_is_unknown and bool(rows) and all(row[4] is not None and row[4] >= 0.999 for row in rows)
    windows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for _, title, cadence, bucket, fraction in rows:
        window_id = re.sub(r"[^a-z0-9]+", "-", str(bucket.get("bucketId") or bucket.get("id") or "").lower()).strip("-")
        window_id = window_id if window_id and window_id not in seen else f"antigravity-{len(windows)}"
        seen.add(window_id)
        fallback = bucket.get("window") or bucket.get("displayName") or bucket.get("display_name") or bucket.get("name")
        name, seconds = ANTIGRAVITY_CADENCES.get(cadence, (clean_message(fallback or "Quota"), None))
        label, reset = f"{title} · {name}", utc_timestamp(bucket.get("resetTime", bucket.get("reset_time")))
        if fraction is None:
            windows.append(unknown_window(window_id, label, reset, seconds, "Quota amount unavailable"))
        elif untouched:
            windows.append(unknown_window(window_id, label, reset, seconds,
                                          "Unverified: every limit was reported untouched"))
        else:
            windows.append(make_window(window_id, label, 100 * (1 - fraction), reset, seconds))
    return windows


def cliproxy_account_record(provider_id: str, entry: dict[str, Any]) -> dict[str, Any]:
    result = base_provider(provider_id)
    identity = str(entry.get("id") or entry.get("name") or entry.get("auth_index") or entry.get("authIndex") or "")
    result.update(source=CLAUDE_PROXY_SOURCE if provider_id == "claude" else "CLIProxyAPI management API", authCommand="", origin="proxy",
                  accountId=hashlib.sha256((provider_id + ":" + identity).encode()).hexdigest()[:16],
                  account=clean_message(entry.get("email") or entry.get("label") or entry.get("account") or "Managed account"))
    if cliproxy_provider(entry) == "kimi-ai":
        result["site"] = KIMI_AI
    return result


def fetch_cliproxy_account(provider_id: str, entry: dict[str, Any], client: CliProxyClient, timeout: float) -> dict[str, Any]:
    result = cliproxy_account_record(provider_id, entry)
    if entry.get("disabled") is True or entry.get("status") == "disabled":
        result.update(status="disabled", notice="This account is paused in CLIProxyAPI.")
        return result
    try:
        # `requires_sign_in` alone only says the proxy cannot renew the sign-in: it works until the token expires.
        if entry.get("renewal_state") == "expired_sign_in_required":
            raise ProviderFailure("expired", "Signed out of CLIProxyAPI. Sign in to this account again there.")
        if provider_id == "claude":
            result.update(claude_seen_reading(entry))
            return result
        if timeout <= 0:
            raise ProviderFailure("timeout", "CLIProxyAPI account checks timed out.")
        if provider_id == "codex":
            claims = entry.get("id_token") if isinstance(entry.get("id_token"), dict) else {}
            account_id = entry.get("chatgpt_account_id") or claims.get("chatgpt_account_id")
            if not isinstance(account_id, str) or not account_id:
                raise ProviderFailure("config", "CLIProxyAPI Codex account has no ChatGPT account ID. Sign in again through CLIProxyAPI.")
            payload = client.usage(entry, "https://chatgpt.com/backend-api/wham/usage",
                                   {"ChatGPT-Account-Id": account_id, "User-Agent": "codex-cli"}, timeout)
            windows, credits, plan = parse_cliproxy_codex(payload)
            raw_plan = str(payload.get("plan_type") or claims.get("plan_type") or entry.get("plan_type") or "")
            result["planType"] = clean_message(raw_plan)
            plan = plan or CODEX_PLAN_LABELS.get(raw_plan, raw_plan.replace("_", " ").title())
        elif provider_id == "kimi":
            host = "api.kimi.ai" if result.get("site") == KIMI_AI else "api.kimi.com"
            payload = client.usage(entry, f"https://{host}/coding/v1/usages", {}, timeout)
            windows, credits, plan = parse_kimi_usage(payload)
        elif provider_id != "antigravity":
            index = str(entry.get("auth_index") or entry.get("authIndex") or "")
            windows, plan = parse_cliproxy_plugin(provider_id, client.request(
                f"plugins/{urllib.parse.quote(entry['quota_plugin_id'], safe='')}/quota?{urllib.parse.urlencode({'auth_index': index})}",
                timeout))
            credits = None
        else:
            project = entry.get("project_id")
            if not isinstance(project, str) or not project:
                raise ProviderFailure("config", "Antigravity quota lookup needs a project ID on this CLIProxyAPI account.")
            payload = client.usage(entry, "https://daily-cloudcode-pa.googleapis.com/v1internal:retrieveUserQuotaSummary",
                                   {"Content-Type": "application/json", "User-Agent": "antigravity/cli/1.0.13 (aidev_client; os_type=linux; arch=amd64)"},
                                   timeout, data={"project": project})
            windows, credits, plan = parse_antigravity_usage(payload), None, ""
        result.update(windows=windows, credits=credits, plan=clean_message(plan),
                      account=clean_message(entry.get("email") or entry.get("label") or entry.get("account") or ""))
        if not windows and credits is None:
            result["notice"] = "The managed account returned no subscription limits."
        elif len(windows) > MAX_READING_WINDOWS:
            result["notice"] = f"Only the first {MAX_READING_WINDOWS} of this account's {len(windows)} limits are shown."
    except ProviderFailure as exc:
        result.update(status="error", errorKind=exc.kind, message=exc.message)
        if exc.http_status is not None:
            result["httpStatus"] = exc.http_status
    except Exception:
        # Arbitrary proxy metadata/exception text must not expose credentials.
        result.update(status="error", errorKind="malformed", message="Could not read this CLIProxyAPI account's usage.")
    return codex_seen_instead(entry, result) if provider_id == "codex" and result["status"] == "error" else result


def cliproxy_provider(entry: dict[str, Any]) -> str:
    return str(entry.get("provider") or entry.get("type") or "").strip().lower()


# CLIProxyAPI's provider names that are not Quotatank's ids.
CLIPROXY_PROVIDER_IDS = {"gemini-cli": "gemini", "kimi-ai": "kimi", "opencode-go": "opencode", "xai": "grok"}


def proxy_provider_id(entry: dict[str, Any]) -> str:
    """Quotatank's id for the provider of a proxy account."""
    return CLIPROXY_PROVIDER_IDS.get(cliproxy_provider(entry), cliproxy_provider(entry))


def proxy_entry_readable(entry: dict[str, Any]) -> bool:
    """Whether the proxy can tell this account's limits, and Quotatank knows its provider. A Claude account is never
    asked about, not even with a quota plugin: it has only the limits the proxy saw, which a v8 proxy lists."""
    provider_id = proxy_provider_id(entry)
    if provider_id == "claude":
        return isinstance(entry.get("quota"), dict)
    return provider_id in CLIPROXY_QUOTA_PROVIDERS or (provider_id in PROVIDER_ORDER and has_quota_plugin(entry))


def proxy_entry_enabled(entry: dict[str, Any]) -> bool:
    return entry.get("disabled") is not True and entry.get("status") != "disabled"


def collect_cliproxy(provider_ids: list[str], timeout: float, address: str, key_path: Path,
                     healthy: dict[str, set[str]] | None = None
                     ) -> tuple[list[dict[str, Any]], list[str], list[dict[str, str]]]:
    """The proxy's accounts for `provider_ids` (one result per provider it has accounts for, each listed under
    `accounts`), the providers it has a working account for, and the accounts it was not asked about: an account
    `healthy` names (provider id → account_key read fine from another source this refresh) is not queried again, but
    its id on the proxy is returned (`{"id", "accountId", "account"}`, and `site`), since the proxy's live activity names it
    so. Raises ProviderFailure when the proxy cannot be listed."""
    deadline = time.monotonic() + timeout
    client = CliProxyClient(address, read_cliproxy_key(key_path))
    entries = [entry for entry in client.auth_files(timeout) if proxy_entry_readable(entry)]
    found = sorted({proxy_provider_id(entry) for entry in entries if proxy_entry_enabled(entry)})
    skip = healthy or {}
    held = {proxy_provider_id(entry) for entry in entries}
    wanted = [provider_id for provider_id in provider_ids if provider_id in held]

    def skipped(entry: dict[str, Any], provider_id: str) -> bool:
        return account_key(dict(cliproxy_account_record(provider_id, entry), account=entry.get("email"))) in skip.get(provider_id, set())

    aliases = []
    for entry in entries:
        if (provider_id := proxy_provider_id(entry)) in wanted and skipped(entry, provider_id):
            record = cliproxy_account_record(provider_id, entry)
            aliases.append({key: record[key] for key in ("id", "accountId", "account", "site") if key in record})

    def fetch(provider_id: str) -> dict[str, Any] | None:
        matching = [entry for entry in entries if proxy_provider_id(entry) == provider_id
                    and not skipped(entry, provider_id)]
        if not matching:
            return None

        def account(entry: dict[str, Any]) -> dict[str, Any]:
            return fetch_cliproxy_account(provider_id, entry, client, deadline - time.monotonic())

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            readings = list(pool.map(account, matching[:MAX_CLIPROXY_ACCOUNTS]))
        successful = [reading for reading in readings if not unusable(reading)]
        shown = [reading for reading in readings if reading["status"] == "ok"]

        def rank(reading: dict[str, Any]) -> tuple[bool, bool, float]:
            used = dynamic_window_used(reading)
            return used is not None, not reading.get("stale"), 100 - (used or 0)
        # A rotating pool still has capacity when one account is exhausted.
        # Select by the binding window, never sum unrelated percentages.
        active = [reading for reading in readings if reading["status"] != "disabled"]
        best = dict(max(shown, key=rank) if shown else (active or readings)[0])
        best["accounts"] = readings
        best["accountCount"] = len(matching)
        best["availableCount"] = len(successful)
        notes = [best["notice"]] if best["notice"] else []
        if len(matching) > MAX_CLIPROXY_ACCOUNTS:
            notes.append(f"Only the first {MAX_CLIPROXY_ACCOUNTS} accounts were checked.")
        best["notice"] = " ".join(notes)
        return best

    if not wanted:
        return [], found, aliases
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(wanted))) as pool:
        results = list(pool.map(fetch, wanted))
    return [result for result in results if result is not None], found, aliases


# --------------------------------------------------------------- History
# A provider keeps its binding series under its id in `providers` and one series per window under its id in
# `windows`. Each account listed under a provider keeps the same two series under `<providerId>@<accountId>`.


def history_path(state_dir: Path | None = None) -> Path:
    if state_dir is None:
        state_dir = state_folder()
    return state_dir / "history.json"


def empty_history() -> dict[str, Any]:
    return {
        "schemaVersion": HISTORY_SCHEMA_VERSION,
        "providers": {provider_id: [] for provider_id in PROVIDER_ORDER},
        "windows": {},
        "resets": {},
        "owners": {},
    }


def good_readings_path(state_dir: Path | None = None) -> Path:
    return history_path(state_dir).with_name("readings.json")


def refresh_state_path(state_dir: Path | None = None) -> Path:
    return history_path(state_dir).with_name("refresh.json")


# The widget reads at most this much of the reader's output (UsageBackend.qml, maxBodyChars); a larger reading is
# not saved for its next start either.
MAX_SAVED_READING_CHARS = 2 * 1024 * 1024


def save_refresh_state(path: Path, key: str, attempted_ms: int, payload: dict[str, Any]) -> None:
    """`refresh.json`, which the widget reads when it starts (UsageBackend.qml): the reading of the check that started
    at `attempted_ms`, with the widget's settings `key` it was read for. Saved only when a check returns a reading,
    so the time always goes with its reading: a check that fails or is stopped leaves the file as it was, and the
    widget checks as soon as that older reading is due. A reading too large for the widget is saved as none, so the
    widget checks when it starts. A failed save is ignored."""
    if payload.get("backendError"):
        return
    fits = len(json.dumps(payload, separators=(",", ":"))) <= MAX_SAVED_READING_CHARS
    try:
        atomic_write_json(path, {"lastAttemptAt": attempted_ms,
                                 "reading": {"key": key, "payload": payload} if fits else None})
    except OSError:
        pass


def load_good_readings(path: Path, stamp: int) -> tuple[dict[str, dict[str, Any]], bool]:
    """The saved readings still young enough to stand in, and whether any saved entry was dropped."""
    try:
        raw = read_json(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return {}, False
    readings = raw.get("readings") if isinstance(raw, dict) and raw.get("schemaVersion") == 1 else None
    if not isinstance(readings, dict):
        return {}, False
    result = {}
    for key, saved in readings.items():
        if not isinstance(key, str) or not isinstance(saved, dict):
            continue
        read_at = number(saved.get("readAt"))
        reading = saved.get("reading")
        if (read_at is None or stamp - read_at > STALE_READING_SECONDS
                or not isinstance(reading, dict) or reading.get("status") != "ok"):
            continue
        result[key] = {"readAt": int(read_at), "reading": reading}
        account_ids = saved.get("accountIds")
        if isinstance(account_ids, list) and all(isinstance(account_id, str) for account_id in account_ids):
            result[key]["accountIds"] = account_ids
    return result, len(result) != len(readings)


def read_series(rows: Any) -> list[list[float]]:
    if not isinstance(rows, list):
        return []
    valid: list[list[float]] = []
    for row in rows:
        if not isinstance(row, list) or len(row) != 2:
            continue
        stamp = number(row[0])
        used = number(row[1])
        if stamp is not None and used is not None:
            valid.append([int(stamp), round(clamp(used, 0, 100), 2)])
    valid.sort(key=lambda row: row[0])
    return valid[-HISTORY_MAX_SAMPLES:]


def account_series_provider(key: str) -> str | None:
    """The provider of an account's history key, or None for a provider's own key."""
    provider_id, separator, _account_id = key.partition("@")
    return provider_id if separator else None


def load_history(path: Path) -> dict[str, Any]:
    try:
        raw = read_json(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return empty_history()
    if (
        not isinstance(raw, dict)
        or raw.get("schemaVersion") != HISTORY_SCHEMA_VERSION
        or not isinstance(raw.get("providers"), dict)
        or not isinstance(raw.get("windows"), dict)
    ):
        return empty_history()
    result = empty_history()
    provider_ids = [key for key in raw["providers"] if account_series_provider(key) is None]
    for provider_id in list(dict.fromkeys([*PROVIDER_ORDER, *provider_ids]))[:len(PROVIDER_ORDER) + MAX_CLIPROXY_PROVIDERS]:
        result["providers"][provider_id] = read_series(raw["providers"].get(provider_id))
    for key, rows in raw["providers"].items():
        if account_series_provider(key) is not None and (series := read_series(rows)):
            result["providers"][key] = series
    for provider_id, windows in raw["windows"].items():
        if not isinstance(windows, dict):
            continue
        series_by_window = {str(window_id): read_series(rows) for window_id, rows in windows.items()}
        series_by_window = {window_id: series for window_id, series in series_by_window.items() if series}
        if series_by_window:
            result["windows"][str(provider_id)] = series_by_window
    resets = raw.get("resets")
    for key, marks in (resets.items() if isinstance(resets, dict) else ()):
        # Whole numbers and percentages, by name; anything else in the file is dropped.
        checked = {str(window_id): {name: value for name in RESET_MARK_FIELDS if (value := number(mark.get(name))) is not None}
                   for window_id, mark in (marks.items() if isinstance(marks, dict) else ()) if isinstance(mark, dict)}
        checked = {window_id: mark for window_id, mark in checked.items() if "resetsAt" in mark}
        if checked:
            result["resets"][key] = checked
    owners = raw.get("owners")
    for key, owner in (owners.items() if isinstance(owners, dict) else ()):
        if isinstance(owner, dict) and all(isinstance(owner.get(name), str) for name in ("account", "plan")):
            result["owners"][key] = {name: owner[name] for name in ("account", "plan")}
    return result


def dynamic_window_used(provider: dict[str, Any]) -> float | None:
    windows = provider.get("windows")
    if provider.get("status") != "ok" or not isinstance(windows, list) or not windows:
        return None
    used_values = [
        clamp(value, 0, 100)
        for row in windows
        if isinstance(row, dict) and (value := number(row.get("used"))) is not None
    ]
    if not used_values:
        return None
    return max(used_values)


def bucket_history(samples: list[list[float]], now: int, buckets: int, span: int) -> list[float]:
    if not samples:
        return []
    start = now - span
    width = span / buckets
    output: list[float | None] = [None] * buckets
    prior = 0.0
    for stamp, used in samples:
        if stamp < start:
            prior = used
            continue
        if stamp > now:
            continue
        index = min(buckets - 1, max(0, int((stamp - start) / width)))
        output[index] = max(output[index] if output[index] is not None else 0, used)
    last = prior
    final: list[float] = []
    for value in output:
        if value is not None:
            last = value
        final.append(round(last, 2))
    return final


def record_window_sample(series: list[list[float]], stamp: int, used: float) -> bool:
    # A changed value is recorded at once. An unchanged one is recorded only as a heartbeat, so a
    # window that stays flat is still known to be observed (idle), not missing (stale).
    if series and stamp - series[-1][0] < 60:
        if series[-1][1] == used:
            return False
        series[-1] = [stamp, used]
        return True
    if series and series[-1][1] == used and stamp - series[-1][0] < WINDOW_HEARTBEAT_SECONDS:
        return False
    series.append([stamp, used])
    return True


def trim_series(series: list[list[float]], cutoff: int, stamp: int) -> list[list[float]]:
    return [row for row in series if cutoff <= row[0] <= stamp + 300][-HISTORY_MAX_SAMPLES:]


def window_sample(window: Any) -> tuple[str, float] | None:
    """A window's id and the used figure its series records, or None when it has no id or no figure."""
    if not isinstance(window, dict):
        return None
    window_id = window.get("id")
    used = number(window.get("used"))
    if not isinstance(window_id, str) or not window_id or used is None:
        return None
    return window_id, round(clamp(used, 0, 100), 2)


# A limit longer than a day that is reset ahead of time (a banked reset) falls and keeps its reset date. A rolling limit
# that lets old use go moves the date with it, and another login brings its own.
EARLY_RESET_MIN_FALL = 10
RESET_UNDONE_POINTS = 2  # a reading this close to the use before the fall: the low one was wrong
RESET_DATE_TOLERANCE_SECONDS = 120
# What history keeps of a long window, under `resets`: its reset date, when its use began again (`usedSince`) and,
# until the reading after the fall confirms it, the use before the fall and the start it replaced.
RESET_MARK_FIELDS = ("resetsAt", "usedSince", "before", "earlier")


def same_reset_date(mark: dict[str, float] | None, window: dict[str, Any]) -> bool:
    resets_at = number(window.get("resetsAt"))
    return mark is not None and resets_at is not None and abs(mark["resetsAt"] - resets_at) <= RESET_DATE_TOLERANCE_SECONDS


def reading_owner(reading: dict[str, Any]) -> dict[str, str]:
    """Whose use a reading is, "" for what it does not say. The account is kept as a digest: it is only compared."""
    account = str(reading.get("account") or "").strip().lower()
    return {"account": hashlib.sha256(account.encode()).hexdigest()[:12] if account else "",
            "plan": str(reading.get("plan") or "").strip().lower()}


def differs(name: str, one: dict[str, str], other: dict[str, str]) -> bool:
    return bool(one.get(name) and other.get(name)) and one[name] != other[name]


def note_owner(history: dict[str, Any], key: str, reading: dict[str, Any]) -> tuple[bool, bool]:
    """Keep whose use the series under `key` is, as this side's own readings say it. Another login takes the marks of
    early resets with it. Returns whether the owner is still the same (login and plan), and whether anything changed."""
    known = history["owners"].get(key, {})
    if reading.get("standIn"):
        return True, False
    owner = reading_owner(reading)
    same = not differs("account", known, owner) and not differs("plan", known, owner)
    if differs("account", known, owner):
        history["resets"].pop(key, None)
    else:
        owner = {name: owner[name] or known.get(name, "") for name in owner}
    history["owners"][key] = owner
    return same, owner != known


def mark_early_reset(marks: dict[str, dict[str, float]], window: dict[str, Any], series: list[list[float]],
                     used: float, same_owner: bool) -> bool:
    """Note in `marks` whether this reading, not yet in `series`, shows the window reset ahead of time. Its use then
    counts from the last reading before the fall, the earliest the reset can have been. A fall with another login or
    plan is not one. True when a mark changed."""
    window_id = window["id"]
    old = marks.get(window_id)
    resets_at, seconds = number(window.get("resetsAt")), number(window.get("windowSeconds"))
    if resets_at is None or seconds is None or seconds <= ONE_DAY:
        return marks.pop(window_id, None) is not None
    if not same_reset_date(old, window):
        marks[window_id] = {"resetsAt": int(resets_at)}
        return True
    mark = {name: old[name] for name in ("resetsAt", "usedSince") if name in old}
    if "before" in old and used >= old["before"] - RESET_UNDONE_POINTS:
        # The next reading is back where it was: the low one was wrong.
        mark.pop("usedSince", None)
        if "earlier" in old:
            mark["usedSince"] = old["earlier"]
    elif (same_owner and series and series[-1][1] - used >= EARLY_RESET_MIN_FALL
            and series[-1][0] > resets_at - seconds):
        if "usedSince" in mark:
            mark["earlier"] = mark["usedSince"]
        mark.update(usedSince=series[-1][0], before=series[-1][1])
    marks[window_id] = mark
    return mark != old


def series_readings(providers: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The readings that keep series, by history key: each provider under its id, then the first
    HISTORY_MAX_ACCOUNT_SERIES of its accounts that have an `accountId`, under `<providerId>@<accountId>`."""
    readings = {provider["id"]: provider for provider in providers}
    for provider in providers:
        accounts = provider.get("accounts")
        tracked = 0
        for account in accounts if isinstance(accounts, list) else []:
            if tracked == HISTORY_MAX_ACCOUNT_SERIES:
                break
            account_id = account.get("accountId") if isinstance(account, dict) else None
            key = f"{provider['id']}@{account_id}"
            if isinstance(account_id, str) and account_id and key not in readings:
                readings[key] = account
                tracked += 1
    return readings


def record_history(history: dict[str, Any], readings: dict[str, dict[str, Any]], stamp: int) -> bool:
    """Trim every series to the retention period and add this refresh's samples. True when the file must be saved."""
    cutoff = stamp - HISTORY_RETENTION_SECONDS
    changed = False
    for key in dict.fromkeys([*history["providers"], *readings]):
        samples = [row for row in history["providers"].get(key, []) if cutoff <= row[0] <= stamp + 300]
        reading = readings.get(key)
        used = dynamic_window_used(reading) if reading else None
        if used is not None:
            if samples and stamp - samples[-1][0] < 60:
                samples[-1] = [stamp, round(used, 2)]
            else:
                samples.append([stamp, round(used, 2)])
            changed = True
        history["providers"][key] = samples[-HISTORY_MAX_SAMPLES:]
    for key in list(history["windows"]):
        kept = {}
        for window_id, series in history["windows"][key].items():
            trimmed = trim_series(series, cutoff, stamp)
            if trimmed != series:
                changed = True
            if trimmed:
                kept[window_id] = trimmed
        if kept:
            history["windows"][key] = kept
        else:
            del history["windows"][key]
            changed = True
    # Each window keeps its own series: pacing never mixes a window with its siblings.
    for key, reading in readings.items():
        windows = reading.get("windows")
        if reading.get("status") != "ok" or not isinstance(windows, list):
            continue
        same_owner, owner_changed = note_owner(history, key, reading)
        changed = changed or owner_changed
        for window in windows:
            sample = window_sample(window)
            if sample is None or stamp - (number(window.get("seenAt")) or stamp) > CLAUDE_STATUS_FRESH_SECONDS:
                continue
            series = history["windows"].setdefault(key, {}).setdefault(sample[0], [])
            if mark_early_reset(history["resets"].setdefault(key, {}), window, series, sample[1], same_owner):
                changed = True
            if record_window_sample(series, stamp, sample[1]):
                changed = True
    return changed


def newest_sample_at(history: dict[str, Any], key: str) -> int | None:
    series = [history["providers"].get(key), *history["windows"].get(key, {}).values()]
    return max((rows[-1][0] for rows in series if rows), default=None)


def encoded_size(value: Any) -> int:
    """The length of `value` as `atomic_write_json` writes it; the text is ASCII, so this is also its size in bytes."""
    return len(json.dumps(value, separators=(",", ":")))


def drop_series(history: dict[str, Any], key: str) -> int:
    """Remove every series under `key`. Returns at most the number of bytes this takes off the saved file."""
    saved = 0
    for section in (history["providers"], history["windows"], history["resets"], history["owners"]):
        if key in section:
            saved += encoded_size({key: section.pop(key)}) - 2
    return saved


def prune_account_series(history: dict[str, Any], readings: dict[str, dict[str, Any]]) -> bool:
    """Drop account series that hold no sample any more (the account was not read for the retention period), keep
    at most HISTORY_MAX_ACCOUNT_SERIES per provider, and keep the saved file within what `load_history` reads back.
    Accounts listed in this refresh rank first, then by their newest sample, then in payload order. True when
    series that still held samples were dropped."""
    keys = [key for key in dict.fromkeys([*history["providers"], *history["windows"]])
            if account_series_provider(key) is not None]
    newest = {key: newest_sample_at(history, key) for key in keys}
    position = {key: index for index, key in enumerate(readings)}
    ranked = sorted((key for key in keys if newest[key] is not None),
                    key=lambda key: (key in position, newest[key], -position.get(key, 0)), reverse=True)
    kept: list[str] = []
    per_provider: dict[str, int] = {}
    for key in ranked:
        provider_id = account_series_provider(key)
        per_provider[provider_id] = per_provider.get(provider_id, 0) + 1
        if per_provider[provider_id] <= HISTORY_MAX_ACCOUNT_SERIES:
            kept.append(key)
    for key in set(keys).difference(kept):
        drop_series(history, key)
    if kept:
        # A file over the read ceiling would be discarded whole, provider series included. The +1 is the final newline.
        excess = encoded_size(history) + 1 - MAX_LOCAL_JSON_BYTES
        while excess > 0 and kept:
            excess -= drop_series(history, kept.pop())
    return len(kept) < len(ranked)


def last_rise(series: list[list[float]]) -> tuple[int, float] | None:
    """When a window's series last rose, and by how many points. A fall is a reset, not use."""
    for index in range(len(series) - 1, 0, -1):
        rise = series[index][1] - series[index - 1][1]
        if rise > 0:
            return series[index][0], round(rise, 2)
    return None


def series_activity(history: dict[str, Any], keys: list[str]) -> dict[str, Any]:
    """When any window under these keys last rose (the largest rise when several rose in that refresh), and when the
    newest successful reading was taken."""
    rises = [rise for key in keys for series in history["windows"].get(key, {}).values() if (rise := last_rise(series))]
    read_at = [history["providers"][key][-1][0] for key in keys if history["providers"].get(key)]
    rise_at, delta = max(rises, default=(None, None))
    return {"lastIncreaseAt": rise_at, "lastDelta": delta, "lastReadingAt": max(read_at, default=None)}


def attach_history(history: dict[str, Any], key: str, reading: dict[str, Any], stamp: int) -> None:
    """Give a reading its 24-hour trend buckets and, when it succeeded, each of its windows its own series."""
    samples = history["providers"].get(key, [])
    reading["history"] = {"h24": bucket_history(samples, stamp, 24, 24 * 60 * 60)}
    windows = reading.get("windows")
    if reading.get("status") != "ok" or not isinstance(windows, list):
        return
    series_by_window = history["windows"].get(key, {})
    marks = history["resets"].get(key, {})
    attached = []
    for window in windows:
        sample = window_sample(window)
        series = series_by_window.get(sample[0]) if sample else None
        # Copied, not changed in place: a provider's summary can share window objects with one of its accounts.
        if series is not None:
            window = dict(window, samples=series)
            mark = marks.get(sample[0])
            if same_reset_date(mark, window) and "usedSince" in mark:
                window["usedSince"] = int(mark["usedSince"])
        attached.append(window)
    reading["windows"] = attached


STALE_READING_SECONDS = 24 * 60 * 60
STALE_READING_ERROR_KINDS = frozenset({"http", "network", "rate_limited", "timeout"})
# HTTP answers that say the server could not answer for now, not that the request or sign-in is wrong.
REQUEST_TIMEOUT_STATUS = 408


def temporary_http_status(status: Any) -> bool:
    code = number(status)
    return code is not None and (code == REQUEST_TIMEOUT_STATUS or code >= 500)


def temporary_failure(failed: dict[str, Any]) -> bool:
    return (failed.get("status") == "error" and failed.get("errorKind") in STALE_READING_ERROR_KINDS
            and (failed.get("errorKind") != "http" or temporary_http_status(failed.get("httpStatus"))))


def stale_reading(saved: dict[str, Any], failed: dict[str, Any], stamp: int) -> dict[str, Any] | None:
    """The saved reading to show instead of a temporary failure, or of older limits a proxy saw whatever the failure
    was; None when there is none from the last day."""
    read_at = saved.get("readAt")
    reading = saved.get("reading")
    if (
        not (failed.get("source") == CLIPROXY_SEEN_SOURCE or temporary_failure(failed))
        or (isinstance(failed.get("subscription"), dict) and failed["subscription"].get("ended") is True)
        or not isinstance(read_at, int)
        or stamp - read_at > STALE_READING_SECONDS
        or not isinstance(reading, dict)
    ):
        return None
    result = copy.deepcopy(reading)
    result.pop("accounts", None)
    result.update(stale=True, readAt=datetime.fromtimestamp(read_at, timezone.utc).isoformat(),
                  errorKind=failed["errorKind"], message=failed.get("message", ""))
    if failed.get("httpStatus") is not None:
        result["httpStatus"] = failed["httpStatus"]
    for window in result.get("windows", []):
        if not isinstance(window, dict):
            continue
        resets_at = number(window.get("resetsAt"))
        if resets_at is None or resets_at > stamp:
            continue
        if number(window.get("used")) is not None:
            window["used"] = 0
        if number(window.get("remaining")) is not None:
            window["remaining"] = 100
    return result


def apply_stale_readings(good_readings: dict[str, dict[str, Any]], readings: dict[str, dict[str, Any]], stamp: int) -> None:
    """Replace each temporary failure in `readings` with its saved reading, in place. A provider that failed before
    listing any account gets its saved accounts back, which are then added to `readings` as well. Limits a proxy saw
    instead of a failed lookup give way to a newer saved reading of the same account."""
    restored: dict[str, dict[str, Any]] = {}
    for key, failed in readings.items():
        saved = good_readings.get(key, {})
        seen = failed.get("source") == CLIPROXY_SEEN_SOURCE
        if seen:  # A provider's summary may have been another account's when it was saved.
            saved = good_readings.get(f"{key}@{failed.get('accountId')}", saved)
        replacement = stale_reading(saved, failed, stamp)
        if replacement is None:
            continue
        if seen:
            if replacement.get("accountId") != failed.get("accountId") or saved["readAt"] <= (utc_timestamp(failed.get("readAt")) or 0):
                continue
            failed.pop("standIn", None)
            failed.update({name: value for name, value in replacement.items()
                           if name not in ("notice", "active", "accountCount", "availableCount", "liveIds")})
            continue
        accounts = failed.get("accounts")
        if accounts is None and saved.get("accountIds"):
            accounts = []
            for account_id in saved["accountIds"]:
                account_key = f"{key}@{account_id}"
                account = stale_reading(good_readings.get(account_key, {}), failed, stamp)
                if account is not None and account_key not in readings:
                    accounts.append(account)
                    restored[account_key] = account
        failed.clear()
        failed.update(replacement)
        # The accounts listed now are the ones whose own stale replacements follow in `readings`.
        if accounts:
            failed["accounts"] = accounts
    readings.update(restored)


def remember_good_readings(good_readings: dict[str, dict[str, Any]], readings: dict[str, dict[str, Any]], stamp: int) -> bool:
    """Save each fresh reading of this refresh; True when any was saved."""
    remembered = False
    for key, reading in readings.items():
        if reading.get("status") != "ok" or reading.get("stale") or reading.get("standIn"):
            continue
        saved = {"readAt": stamp, "reading": copy.deepcopy({k: v for k, v in reading.items() if k != "accounts"})}
        accounts = reading.get("accounts")
        if account_series_provider(key) is None and isinstance(accounts, list):
            saved["accountIds"] = [account["accountId"] for account in accounts
                                   if isinstance(account, dict) and isinstance(account.get("accountId"), str)
                                   and f"{key}@{account['accountId']}" in readings]
        good_readings[key] = saved
        remembered = True
    return remembered


def records_use(reading: dict[str, Any], owner: dict[str, str]) -> bool:
    """Whether a reading adds to its account's history. A stale one repeats an old answer. Another computer's stand-in
    is the same account's use, read elsewhere, unless its plan is not the one the account had here: one email can have
    two subscriptions (a personal and a team one), and a failed sign-in does not say which is its own."""
    if reading.get("stale"):
        return False
    stand_in_from = reading.get("standIn")
    if not stand_in_from or str(stand_in_from.get("id")).startswith("p-"):
        return True  # A proxy names plans its own way.
    return not differs("plan", reading_owner(reading), owner)


def read_by_omp(reading: dict[str, Any]) -> bool:
    return reading.get("origin") == "omp" or reading.get("source") == OMP_SOURCE


def update_and_attach_history(
    providers: list[dict[str, Any]], state_dir: Path | None = None, now: int | None = None,
    omp_read_on: frozenset[str] | None = None,
) -> None:
    """Add this refresh to the history and attach what each reading's trend and pace need. A temporary failure shows
    its saved reading, except one omp made where it is no longer read: `omp_read_on` has the ids of the computers where
    it is ("" is this one); None asks nothing."""
    stamp = int(time.time()) if now is None else int(now)
    path = history_path(state_dir)
    history = load_history(path)
    good_path = good_readings_path(state_dir)
    good_readings, good_readings_dropped = load_good_readings(good_path, stamp)
    if omp_read_on is not None:
        off = [key for key, saved in good_readings.items() if read_by_omp(saved["reading"])
               and (saved["reading"].get("computer") or {}).get("id", "") not in omp_read_on]
        for key in off:
            del good_readings[key]
        good_readings_dropped = good_readings_dropped or bool(off)
    readings = series_readings(providers)
    apply_stale_readings(good_readings, readings, stamp)
    good_readings_changed = remember_good_readings(good_readings, readings, stamp) or good_readings_dropped
    # A history from before 3.5 names no owners: the saved reading does.
    owners = {**{key: reading_owner(saved["reading"]) for key, saved in good_readings.items()}, **history["owners"]}
    changed = record_history(history, {key: reading for key, reading in readings.items()
                                       if records_use(reading, owners.get(key, {}))}, stamp)
    if prune_account_series(history, readings):
        changed = True
    accounts_of: dict[str, list[str]] = {}
    for key in readings:
        provider_id = account_series_provider(key)
        if provider_id is not None:
            accounts_of.setdefault(provider_id, []).append(key)
    for key, reading in readings.items():
        attach_history(history, key, reading, stamp)
        # A provider's summary moves between its accounts (the active login, the pool's best account), and such a
        # move is not use: a provider with accounts reports the activity of its accounts.
        reading["activity"] = series_activity(history, accounts_of.get(key, [key]))
    if changed:
        try:
            atomic_write_json(path, history)
        except OSError:
            # History persistence must never suppress otherwise valid live data.
            pass
    if good_readings_changed:
        try:
            atomic_write_json(good_path, {"schemaVersion": 1, "readings": good_readings})
        except OSError:
            pass


# --------------------------------------------------------------- Accounts
# A provider can have several logins: Omarchy's registry of subscription accounts (Claude, Codex, Grok) and
# extra API keys from `--extra-key`. Each login is read on its own. The summary is the active login's reading,
# and every login's reading is listed under `accounts`.
ACCOUNT_READ_WORKERS = 4
MAX_ACCOUNT_LABEL_CHARS = 40
PRIMARY_ACCOUNT_ID = "main"
# `main` is Omarchy's id for the primary login and `primary` the accountId of the primary API key (see
# `key_account_result`). Neither may name a second account, or two readings would share one id.
RESERVED_ACCOUNT_IDS = frozenset({PRIMARY_ACCOUNT_ID, "primary"})
EXTRA_KEY_ID = re.compile(r"k-[0-9a-f]{8}")
MAX_EXTRA_KEYS = 8  # per provider, as Settings allows (EXTRA_KEY_LIMIT in UsageLogic.js)


def accounts_root() -> Path:
    """Omarchy's account registry folder, resolved on each call the way Omarchy resolves it."""
    return Path(os.environ.get("XDG_STATE_HOME") or (Path.home() / ".local" / "state")) / "omarchy" / "agents" / "accounts"


def primary_home(provider_id: str) -> Path:
    """Where Omarchy keeps the primary login: the provider's usual folder, whatever its environment variable says."""
    return Path.home() / f".{provider_id}"


def registry_home(provider_id: str, raw: object) -> Path | None:
    """A registry account's folder, only when it lies strictly inside that provider's folder in the registry.
    Anything else is never read: a registry entry must not point the reader at arbitrary folders."""
    if not isinstance(raw, str) or not os.path.isabs(raw):
        return None
    root = Path(os.path.realpath(accounts_root() / provider_id))
    home = Path(os.path.realpath(raw))
    return home if home != root and home.is_relative_to(root) else None


def registry_account(provider_id: str, entry: object) -> dict[str, Any] | None:
    """One registry entry as a login to read, or None when it is malformed or has no usable folder."""
    if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"]:
        return None
    account_id = entry["id"]
    primary = bool(entry.get("primary"))
    if primary and not entry.get("home"):
        home: Path | None = primary_home(provider_id)
    else:
        home = registry_home(provider_id, entry.get("home"))
    if home is None or (not primary and account_id in RESERVED_ACCOUNT_IDS):
        return None
    raw_label = entry.get("label")
    label = clean_message(raw_label)[:MAX_ACCOUNT_LABEL_CHARS].strip() if isinstance(raw_label, str) else ""
    return {"id": account_id, "label": label or account_id, "home": home, "primary": primary}


def read_registry(provider_id: str) -> dict[str, Any]:
    """Omarchy's registry for this provider, or an empty one when it is missing or unreadable."""
    try:
        data = read_json(accounts_root() / f"{provider_id}.json")
    except (OSError, ValueError, RecursionError):
        data = None
    return data if isinstance(data, dict) else {}


def registry_switch(data: dict[str, Any]) -> dict[str, Any]:
    """How Omarchy moves new sessions between logins: `auto` switches at the threshold, `manual` only notifies.
    Omarchy's own defaults and bounds apply to a missing or odd value."""
    mode = data.get("switch") if data.get("switch") in ("manual", "auto") else "manual"
    threshold = number(data.get("threshold"))
    threshold = 95 if threshold is None else int(clamp(threshold, 50, 100))
    return {"mode": mode, "threshold": threshold}


def omarchy_accounts(provider_id: str, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Every login in Omarchy's registry for this provider, with the active one marked. A missing or unreadable
    registry means the primary login alone, exactly as before accounts existed."""
    if data is None:
        data = read_registry(provider_id)
    entries = data.get("accounts")
    accounts: list[dict[str, Any]] = []
    for entry in (entries if isinstance(entries, list) else []):
        # One short of the ceiling, so a built-in primary login still fits (bound_providers).
        if len(accounts) >= MAX_READING_ACCOUNTS - 1:
            break
        account = registry_account(provider_id, entry)
        if account is None or any(known["id"] == account["id"] for known in accounts):
            continue
        if account["primary"] and any(known["primary"] for known in accounts):
            continue
        accounts.append(account)
    if not any(account["primary"] for account in accounts):
        accounts.insert(0, {"id": PRIMARY_ACCOUNT_ID, "label": "Main", "home": primary_home(provider_id), "primary": True})
    active = find_account(accounts, data.get("active"))
    for account in accounts:
        account["active"] = account is active
    return accounts


def find_account(accounts: list[dict[str, Any]], name: object) -> dict[str, Any]:
    """The login Omarchy marks active: the one with that id, where `primary` names the primary login. Omarchy
    falls back to the first login when none matches."""
    for account in accounts:
        if (name == "primary" and account["primary"]) or name == account["id"]:
            return account
    return accounts[0]


def read_concurrently(provider_id: str, reads: list[Callable[[float], dict[str, Any]]], timeout: float) -> list[dict[str, Any]]:
    """Read up to ACCOUNT_READ_WORKERS logins at a time. They share one deadline, so the whole set takes no longer
    than `timeout`, and one login's failure stays that login's error."""
    deadline = time.monotonic() + timeout

    def run(read: Callable[[float], dict[str, Any]]) -> dict[str, Any]:
        try:
            return read(max(0.0, deadline - time.monotonic()))
        except ProviderFailure as exc:
            return failure_provider(provider_id, exc)
        except Exception:
            return error_provider(provider_id, "internal", "The provider collector could not read usage data.")

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(ACCOUNT_READ_WORKERS, len(reads))) as pool:
        return list(pool.map(run, reads))


def summarize_accounts(entries: list[dict[str, Any]], index: int) -> dict[str, Any]:
    """The reading of the login at `index`, with every login's reading listed under `accounts`."""
    for entry in entries:
        entry["accountCount"] = len(entries)
    summary = copy.deepcopy(entries[index])
    summary["accounts"] = entries
    return summary


def omarchy_account_result(provider_id: str, fetch: Callable[..., dict[str, Any]], timeout: float) -> dict[str, Any]:
    """The active login's reading. With two or more Omarchy logins, each login is read and listed under `accounts`;
    with one, the reading is exactly what `fetch` gives on its own, as before accounts existed."""
    registry = read_registry(provider_id)
    accounts = omarchy_accounts(provider_id, registry)
    if len(accounts) < 2:
        return fetch(timeout)
    reads = [functools.partial(fetch, home=account["home"]) for account in accounts]
    readings = read_concurrently(provider_id, reads, timeout)
    entries = [dict(reading, accountId=account["id"], label=account["label"], primary=account["primary"],
                    active=account["active"], origin="omarchy") for account, reading in zip(accounts, readings)]
    summary = summarize_accounts(entries, [account["active"] for account in accounts].index(True))
    summary["accountSwitch"] = registry_switch(registry)
    return summary


def key_account_result(provider_id: str, primary: Callable[[float], dict[str, Any]],
                       keyed: Callable[[float, Path | None], dict[str, Any]],
                       extras: list[tuple[str, Path]], timeout: float) -> dict[str, Any]:
    """The primary API key's reading, with one reading per `--extra-key` key listed under `accounts`. When the
    primary has no key at all, the summary is the first extra key that reads, and the primary is left out."""
    reads = [primary] + [functools.partial(read_extra_key, keyed, path) for _key_id, path in extras]
    readings = read_concurrently(provider_id, reads, timeout)
    logins = [("primary", True, readings[0])]
    logins += [(key_id, False, reading) for (key_id, _path), reading in zip(extras, readings[1:])]
    index = 0
    if readings[0].get("errorKind") == "no_credentials":
        logins = logins[1:]
        readable = [position for position, (_key_id, _primary, reading) in enumerate(logins) if reading.get("status") == "ok"]
        index = readable[0] if readable else 0
    entries = [dict(reading, accountId=key_id, primary=is_primary, active=position == index, origin="key")
               for position, (key_id, is_primary, reading) in enumerate(logins)]
    return summarize_accounts(entries, index)


def read_extra_key(keyed: Callable[[float, Path | None], dict[str, Any]], path: Path, timeout: float) -> dict[str, Any]:
    """One extra key's reading. The environment belongs to the primary key, so it is hidden while this key is read."""
    token = EXTRA_KEY_READ.set(True)
    try:
        return keyed(timeout, path)
    finally:
        EXTRA_KEY_READ.reset(token)


def parse_extra_keys(values: list[str]) -> dict[str, list[tuple[str, Path]]]:
    """`--extra-key PROVIDER=KEYID=PATH` triples for API-key providers, grouped by provider. Unknown providers and
    malformed KEYIDs are ignored, and a KEYID given twice keeps its first path."""
    extra_keys: dict[str, list[tuple[str, Path]]] = {}
    for value in values:
        provider_text, separator, rest = str(value).partition("=")
        key_id, path_separator, path = rest.partition("=")
        provider_id = provider_text.strip().lower()
        key_id = key_id.strip()
        path = path.strip()
        if not separator or not path_separator or not path or provider_id not in KEYED_FETCHERS:
            continue
        if not EXTRA_KEY_ID.fullmatch(key_id):
            continue
        entries = extra_keys.setdefault(provider_id, [])
        if len(entries) >= MAX_EXTRA_KEYS or any(known == key_id for known, _path in entries):
            continue
        entries.append((key_id, Path(path).expanduser()))
    return extra_keys


# --------------------------------------------------------------- omp
# omp (Oh My Pi) keeps its own subscription sign-ins and reports their limits on this computer with
# `omp usage --json`. Each omp account joins the provider it belongs to as an `accounts` entry; omp is a source,
# never a provider of its own. omp runs only where it has set itself up already (omp_set_up): its first run
# creates omp's state, which is the user's to start.
OMP_USAGE_ARGUMENTS = ("usage", "--json", "--no-extensions")
OMP_USAGE_TIMEOUT = 45.0
OMP_VERSION_TIMEOUT = 5.0
# The folder omp runs in, inside Quotatank's state folder.
OMP_WORKDIR = "omp-workdir"
# `omp --version` prints "omp/18.11.0".
OMP_VERSION_OUTPUT = re.compile(rb"omp/(\d+(?:\.\d+){1,3})")
MAX_OMP_OUTPUT_BYTES = 2 * 1024 * 1024
MAX_OMP_REPORTS = 64
MAX_OMP_LIMITS = 32
MAX_OMP_POOL_WINDOWS = 16
# The Claude reader's ids, labels and lengths for the windows omp calls anthropic:5h and anthropic:7d.
OMP_CLAUDE_WINDOWS = {"5h": ("session", "5-hour limit", FIVE_HOURS), "7d": ("weekly", "Weekly limit", SEVEN_DAYS)}
# Lengths of omp's window ids, for windows it gives no length (Kimi's weekly, the monthly allowances).
OMP_WINDOW_SECONDS = {"5h": FIVE_HOURS, "1d": ONE_DAY, "7d": SEVEN_DAYS, "1w": SEVEN_DAYS,
                      "1mo": THIRTY_DAYS, "monthly": THIRTY_DAYS}
# A native reading that failed this way has no account to show beside omp's.
OMP_UNREAD_KINDS = frozenset({"no_credentials", "cli_unavailable"})
OMP_SIGN_IN_AGAIN = "Signed out of omp on this computer. Sign in again there."
# The `source` of a reading omp made, also of an account whose own failed reading it stands in for.
OMP_SOURCE = "omp usage report"
OMP_NOT_SET_UP = "omp is installed but not set up on this computer."
# What omp reports when its data cannot be read, or cannot be merged (merge_omp_safely).
OMP_UNREADABLE = "omp usage returned unreadable data."
# (email in lower case, omp's account id, omp's org id), each "" when omp gives none.
OmpIdentity = tuple[str, str, str]
# The result of reading omp: (status, message, document); the document is None unless the status is "ok".
OmpRead = tuple[str, str, dict[str, Any] | None]


def omp_executable() -> str | None:
    return shutil.which("omp", path=runtime_environment().get("PATH"))


def omp_set_up() -> bool:
    """Whether omp keeps its own state on this computer: `agent.db` in its agent folder (omp's
    PI_CODING_AGENT_DIR, else ~/.omp/agent) is a regular file. The file is never opened."""
    try:
        override = os.environ.get("PI_CODING_AGENT_DIR")
        folder = Path(override).expanduser() if override else Path.home() / ".omp" / "agent"
        return stat.S_ISREG(os.stat(folder / "agent.db").st_mode)
    except (OSError, ValueError, RuntimeError):
        return False


def omp_workdir(state_dir: Path | None = None) -> str:
    """The folder omp runs in: `omp-workdir` in Quotatank's state folder, private (0700) and empty, so that no
    project's omp settings apply and a stopped run leaves nothing elsewhere. Raises OSError when the folder
    cannot be made private."""
    path = history_path(state_dir).parent / OMP_WORKDIR
    os.close(open_private_directory(path, create=True, tighten=True))
    return str(path)


def run_omp(omp: str, arguments: tuple[str, ...], timeout: float, max_bytes: int,
            state_dir: Path | None = None) -> tuple[int, bytes]:
    """omp's exit code and standard output, run in omp_workdir. Raises like run_cli. omp's error output is
    dropped: it can name accounts."""
    code, output, _ = run_cli([omp, *arguments], timeout, env=runtime_environment(), cwd=omp_workdir(state_dir),
                              max_bytes=max_bytes)
    return code, output


def omp_version(omp: str, state_dir: Path | None = None) -> str:
    """omp's version, such as "18.11.0", or "" when the program does not answer `--version` as omp does."""
    try:
        code, output = run_omp(omp, ("--version",), OMP_VERSION_TIMEOUT, 4096, state_dir)
    except (OSError, TimeoutError, ValueError):
        return ""
    match = OMP_VERSION_OUTPUT.match(output.strip()) if code == 0 else None
    return match.group(1).decode("ascii") if match else ""


def omp_document(output: bytes) -> dict[str, Any]:
    """The omp usage document in the CLI's output: an object listing `reports`."""
    try:
        document = json.loads(output)
    except (ValueError, RecursionError):
        raise ProviderFailure("malformed", OMP_UNREADABLE) from None
    if not isinstance(document, dict) or not isinstance(document.get("reports"), list):
        raise ProviderFailure("malformed", OMP_UNREADABLE)
    return document


def read_omp_local(omp: str, state_dir: Path | None = None) -> OmpRead:
    """("ok", "", document) from `omp usage --json` on this computer, else ("error", message, None)."""
    try:
        code, output = run_omp(omp, OMP_USAGE_ARGUMENTS, OMP_USAGE_TIMEOUT, MAX_OMP_OUTPUT_BYTES, state_dir)
        if code != 0:
            return "error", f"omp usage exited with status {code}.", None
        return "ok", "", omp_document(output)
    except TimeoutError:
        return "error", "omp usage did not finish in time.", None
    except ValueError:
        return "error", "omp usage returned too much data.", None
    except OSError:
        return "error", "omp could not be started.", None
    except ProviderFailure as exc:
        return "error", exc.message, None
    except Exception:
        return "error", "omp usage could not be read.", None


def omp_text(value: Any, limit: int = 120) -> str:
    """A display-safe string omp gave, or "" for anything else."""
    return clean_message(value)[:limit].strip() if isinstance(value, str) else ""


def omp_slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:64] or "limit"


def omp_seconds(duration_ms: Any, window_id: Any) -> int | None:
    """A window's length in seconds: omp's milliseconds, else what its window id says."""
    duration = number(duration_ms)
    if duration is not None and duration >= 1000:
        return int(duration // 1000)
    return OMP_WINDOW_SECONDS.get(str(window_id))


def omp_scope_name(title: str, scope: dict[str, Any], fallback: str) -> str:
    """The model or meter a limit counts: omp's model id, else the name in its label's parentheses
    ("Claude 7 Day (Fable)"), else `fallback` from its id."""
    named = re.search(r"\(([^()]+)\)$", title)
    return (omp_text(scope.get("modelId"), 64) or (named.group(1).strip() if named else "")
            or omp_text(fallback.replace("-", " ").title(), 64))


def omp_period_label(title: str, window: dict[str, Any], seconds: int | None) -> str:
    """omp's label for a limit, followed by its period when the label does not name it already."""
    window_label = omp_text(window.get("label"), 40)
    period = period_identity(seconds // 60)[1] if seconds else window_label
    if not title:
        return period or "Usage limit"
    if period and not any(text.casefold() in title.casefold() for text in (window_label, period) if text):
        return f"{title} · {period}"
    return title


def omp_window(provider_id: str, limit: dict[str, Any]) -> dict[str, Any] | None:
    """One omp limit as a window with the id, label and length that Quotatank's own reader of the provider uses.

    None when omp gives no used share or no window; Claude's extra usage, for one, is spend rather than a limit."""
    amount, window, scope = (limit.get(key) if isinstance(limit.get(key), dict) else {}
                             for key in ("amount", "window", "scope"))
    fraction = number(amount.get("usedFraction"))
    limit_id = limit.get("id")
    if fraction is None or not window or not isinstance(limit_id, str) or not limit_id:
        return None
    seconds = omp_seconds(window.get("durationMs"), window.get("id"))
    title = omp_text(limit.get("label"))
    parts = limit_id.split(":")
    if provider_id == "claude" and parts[0] == "anthropic" and len(parts) in (2, 3) and parts[1] in OMP_CLAUDE_WINDOWS:
        window_id, label, seconds = OMP_CLAUDE_WINDOWS[parts[1]]
        if len(parts) == 3 and parts[2]:
            window_id, label = f"{omp_slug(parts[2])}-{window_id}", f"{omp_scope_name(title, scope, parts[2])} {window_id}"
    elif provider_id == "codex" and parts[0] == "openai-codex" and len(parts) in (2, 3) and parts[-1] in ("primary", "secondary"):
        label, seconds = duration_label(seconds // 60 if seconds else None)
        window_id = "codex-" + parts[-1]
        if len(parts) == 3 and parts[1]:
            window_id, label = f"{omp_slug(parts[1])}-{parts[-1]}", f"{omp_scope_name(title, scope, parts[1])} · {label}"
    else:
        # omp lists a quota that several model families share once per family; its group names it once.
        window_id = omp_slug(str(scope.get("sharedGroup") or limit_id))
        label = omp_period_label(title, window, seconds)
    return make_window(window_id, label, fraction * 100, window.get("resetsAt"), seconds)


def omp_plan(provider_id: str, plan_type: Any) -> str:
    """The plan as the provider's own reader names it: ChatGPT tiers for Codex, omp's name otherwise."""
    raw = omp_text(plan_type, 64)
    return CODEX_PLAN_LABELS.get(raw, raw.replace("_", " ").title()) if provider_id == "codex" and raw else raw


def omp_time(value: Any) -> str:
    """ISO time from omp's epoch milliseconds, or "" when it is missing or out of range."""
    stamp = epoch_seconds(value)
    try:
        return datetime.fromtimestamp(stamp, timezone.utc).isoformat() if stamp else ""
    except (OverflowError, OSError, ValueError):
        return ""


def omp_entry(provider_id: str, account_id: str, email: Any) -> dict[str, Any]:
    entry = base_provider(provider_id)
    entry.update(source=OMP_SOURCE, origin="omp", authCommand="", accountId=account_id, label="",
                 account=omp_text(email, 254), active=False, primary=False)
    return entry


def omp_reset_credit_count(credit: dict[str, Any]) -> int:
    """The resets a credit has left: a whole number of zero or more, else none."""
    count = credit.get("remainingCount")
    return count if type(count) is int and count >= 0 else 0


def omp_reset_usage(reset_credits: dict[str, Any]) -> dict[str, Any]:
    """What omp's banked resets do now, as the Claude reader counts them. omp spends one credit at a time: the resets
    usable now are those left in the next credit when it is usable, and only that credit sets when they expire and
    the limits they clear. Every other live reset waits, grouped by the limits it clears and its expiry. Expired and
    redeemed resets count for nothing."""
    def clear_names(credit: dict[str, Any]) -> list[str]:
        clears = credit.get("clears")
        return reset_clear_names([clear for clear in clears if isinstance(clear, str)]) if isinstance(clears, list) else []

    live = [credit for credit in dict_list(reset_credits.get("credits")) if credit.get("status") not in ("expired", "redeemed")]
    following = next((credit for credit in live if credit.get("id") == reset_credits.get("nextCreditId")), None)
    usable = following is not None and following.get("usable") is True
    usable_now = omp_reset_credit_count(following) if following is not None and usable else 0
    waiting = [(omp_reset_credit_count(credit), clear_names(credit), epoch_seconds(credit.get("expiresAt")))
               for credit in live if credit is not following or not usable]
    return {"resetCreditsUsableNow": usable_now,
            "resetCreditsLater": sum(omp_reset_credit_count(credit) for credit in live) - usable_now,
            "resetCreditsLaterGroups": reset_later_groups(waiting),
            "resetCreditsUsableExpiresAt": epoch_seconds(following.get("expiresAt")) if following is not None and usable else None,
            "resetCreditsClears": clear_names(following) if following is not None and usable else []}


OMP_POLICY_NUMBERS = ("priority", "reservePct", "reclaimAbovePct", "remainingPct")
OMP_POLICY_WORDS = {"reserveSource": ("global", "override"),
                    "state": ("unknown", "exhausted", "eligible", "inside-reserve")}


def omp_policy(policy: Any) -> dict[str, Any] | None:
    """omp's policy for an account (its priority and reserve), keeping only the fields it names with values this
    reader knows. None when omp sends none."""
    if not isinstance(policy, dict):
        return None
    kept: dict[str, Any] = {}
    for key in OMP_POLICY_NUMBERS:
        value = policy.get(key)
        if isinstance(value, (int, float)) and number(value) is not None:
            kept[key] = value
    for key, words in OMP_POLICY_WORDS.items():
        if isinstance(policy.get(key), str) and policy[key] in words:
            kept[key] = policy[key]
    return kept or None


def omp_report_entry(provider_id: str, account_id: str, report: dict[str, Any]) -> dict[str, Any]:
    """One omp usage report as an account entry."""
    metadata = report.get("metadata") if isinstance(report.get("metadata"), dict) else {}
    entry = omp_entry(provider_id, account_id, metadata.get("email"))
    for limit in dict_list(report.get("limits"))[:MAX_OMP_LIMITS]:
        window = omp_window(provider_id, limit)
        if window is not None and all(known["id"] != window["id"] for known in entry["windows"]):
            entry["windows"].append(window)
    # The banked-reset balance, shaped as the Codex reader shapes it, and the expiry of the reset omp spends next.
    reset_credits = report.get("resetCredits") if isinstance(report.get("resetCredits"), dict) else {}
    credits = parse_codex_rate_limits({"rateLimitResetCredits": reset_credits or None})[1]
    following = next((credit for credit in dict_list(reset_credits.get("credits"))
                      if credit.get("id") == reset_credits.get("nextCreditId")), None)
    if credits is not None and following is not None:
        credits["resetCreditsExpiresAt"] = epoch_seconds(following.get("expiresAt"))
    if credits is not None:
        credits.update(omp_reset_usage(reset_credits))
        if isinstance(reset_credits.get("credits"), list):
            credits["resetCreditsAvailable"] = credits["resetCreditsUsableNow"] + credits["resetCreditsLater"]
    entry.update(plan=omp_plan(provider_id, metadata.get("planType")), credits=credits,
                 fetchedAt=omp_time(report.get("fetchedAt")) or entry["fetchedAt"])
    if not entry["windows"]:
        entry["notice"] = "omp reported no usage limits for this account."
    policy = omp_policy(report.get("policy"))
    if policy is not None:
        entry["policy"] = policy
    return entry


def omp_disabled_entry(provider_id: str, account_id: str, credential: dict[str, Any]) -> dict[str, Any]:
    """A sign-in omp has disabled. Its cause is left out: the text can carry account details."""
    entry = omp_entry(provider_id, account_id, credential.get("email"))
    entry.update(status="error", errorKind="expired", message=OMP_SIGN_IN_AGAIN)
    return entry


def omp_identity(details: dict[str, Any]) -> OmpIdentity:
    email, account, org = (details.get(key).strip() if isinstance(details.get(key), str) else ""
                           for key in ("email", "accountId", "orgId"))
    return email.lower(), account, org


def same_omp_account(first: OmpIdentity, second: OmpIdentity) -> bool:
    """Whether two identities name one account: the same email or omp account id, in the same org when both
    name an org (one person can belong to two)."""
    (email, account, org), (other_email, other_account, other_org) = first, second
    same_person = bool(email and email == other_email) or bool(account and account == other_account)
    return same_person and (not org or not other_org or org == other_org)


def omp_rows(document: dict[str, Any], key: str, provider_ids: list[str]) -> Iterator[tuple[int, str, str, dict[str, Any]]]:
    """(position, omp provider id, Quotatank provider id, row) for the rows under `key` of requested providers."""
    for index, row in enumerate(dict_list(document.get(key))[:MAX_OMP_REPORTS]):
        omp_provider = row.get("provider")
        provider_id = OMP_PROVIDERS.get(omp_provider) if isinstance(omp_provider, str) else None
        if provider_id in provider_ids:
            yield index, omp_provider, provider_id, row


def omp_accounts(documents: list[dict[str, Any]],
                 provider_ids: list[str]) -> list[tuple[str, OmpIdentity, dict[str, Any]]]:
    """(provider id, identity, entry) for each omp account of a requested provider: the reports of every document,
    then their disabled sign-ins. An account listed twice is kept once.

    `accountId` is omp_account_id of the omp provider and the email, else omp's account id, else the row's
    position. A later account with the same id (one email in two orgs) gets `-2`, `-3`, … in that order."""
    accounts: list[tuple[str, OmpIdentity, dict[str, Any]]] = []
    repeats: dict[str, int] = {}
    for key in ("reports", "disabledCredentials"):
        for document in documents:
            for index, omp_provider, provider_id, row in omp_rows(document, key, provider_ids):
                details = row if key == "disabledCredentials" else row.get("metadata")
                identity = omp_identity(details if isinstance(details, dict) else {})
                if any(known == provider_id and same_omp_account(identity, other) for known, other, _ in accounts):
                    continue
                base = omp_account_id(omp_provider, identity[0] or identity[1] or str(index))
                repeats[base] = repeats.get(base, 0) + 1
                account_id = base if repeats[base] == 1 else f"{base}-{repeats[base]}"
                entry = (omp_disabled_entry if key == "disabledCredentials" else omp_report_entry)(provider_id, account_id, row)
                accounts.append((provider_id, identity, entry))
    return accounts


def omp_account_counts(document: dict[str, Any] | None, provider_ids: list[str]) -> dict[str, int]:
    """The accounts of requested providers one omp has, as Limits lists them, and how many of them it can no longer use
    until someone signs in again."""
    entries = omp_accounts([document], provider_ids) if document is not None else []
    return {"localAccounts": len(entries),
            "signedOut": sum(1 for _provider, _identity, entry in entries if entry["errorKind"] == "expired")}


def omp_pool(capacity: Any, provider_id: str) -> dict[str, Any] | None:
    """omp's pooled capacity of the provider's accounts per window, in account-equivalents; None without any."""
    rows = [row for omp_provider, windows in (capacity.items() if isinstance(capacity, dict) else ())
            if OMP_PROVIDERS.get(omp_provider) == provider_id for row in dict_list(windows)]
    windows = []
    for row in rows[:MAX_OMP_POOL_WINDOWS]:
        total, used, left = (number(row.get(key)) for key in ("accounts", "usedAccounts", "remainingAccounts"))
        if total is None or used is None or left is None or min(total, used, left) < 0:
            continue
        windows.append({"windowSeconds": omp_seconds(row.get("durationMs"), row.get("window")),
                        "meter": omp_text(row.get("meter"), 64) or None, "accounts": int(total),
                        "usedAccounts": round(used, 2), "remainingAccounts": round(left, 2)})
    return {"source": "omp", "windows": windows} if windows else None


def native_origin(provider: dict[str, Any], reading: dict[str, Any]) -> str:
    """The `origin` of a native reading: its own, else the kind of reading the provider made."""
    if reading.get("origin"):
        return reading["origin"]
    if provider["id"] in KEYED_FETCHERS:
        return "key"
    return "omarchy" if "accounts" in provider else "signin"


def stand_in_omp_reading(native: dict[str, Any], entry: dict[str, Any]) -> None:
    """A failed native reading takes omp's reading of the same account, in place: the account keeps its identity
    and its own failure becomes the notice, so a reader that could not reach its provider (at login, before the
    network is up) shows omp's figures instead of an error beside a second copy of the account. A Claude Code
    status line reading takes them too: omp reads Claude live and in full, the status line only what Claude Code's
    last session saw."""
    # Under omp's figures, the status line has nothing to ask: omp reads the account without it.
    failure = "" if native.get("source") == CLAUDE_STATUS_SOURCE else native.get("message") or ""
    plan = native.get("plan")
    for key in READING_FIELDS:
        if key in entry:
            native[key] = copy.deepcopy(entry[key])
        else:
            native.pop(key, None)
    native.pop("stale", None)
    native.pop("readAt", None)
    native["plan"] = plan or entry["plan"]
    native["notice"] = failure or entry["notice"]


def anchored_resets(reading: dict[str, Any]) -> list[dict[str, Any]]:
    """The reading's windows whose reset belongs to the account. A rolling window nobody has started yet resets one
    window length after the moment it was read, so its reset says when the reading was taken, not whose it is."""
    fetched = utc_timestamp(reading.get("fetchedAt"))
    return [window for window in dict_list(reading.get("windows")) if isinstance(window.get("resetsAt"), int)
            and not (fetched and window.get("windowSeconds")
                     and abs(window["resetsAt"] - fetched - window["windowSeconds"]) <= 2)]


def same_limits(native: dict[str, Any], entry: dict[str, Any]) -> bool:
    """Whether an omp account that names no email (an API key) is the native reading itself.

    Both read fine, every limit omp reports resets within a second of a native limit of the same length, and at
    least one of those resets is off the hour: a reset on the hour can be a calendar boundary that every account
    shares, while one at an odd second is anchored to this account's own use. Rolling windows not started yet on
    either side are left out (anchored_resets)."""
    if native.get("status") != "ok" or entry.get("status") != "ok":
        return False
    ours = anchored_resets(native)
    own_reset = False
    for window in anchored_resets(entry):
        twin = next((mine for mine in ours if abs(mine["resetsAt"] - window["resetsAt"]) <= 1
                     and (not mine.get("windowSeconds") or not window.get("windowSeconds")
                          or mine["windowSeconds"] == window["windowSeconds"])), None)
        if twin is None:
            return False
        own_reset = own_reset or twin["resetsAt"] % 3600 != 0
    return own_reset


def merge_omp_provider(provider: dict[str, Any] | None, provider_id: str,
                       accounts: list[tuple[OmpIdentity, dict[str, Any]]]) -> dict[str, Any] | None:
    """The provider's result with its omp accounts merged in (backend contract, "omp accounts")."""
    entries = [entry for _identity, entry in accounts]
    if provider is None or (provider.get("errorKind") in OMP_UNREAD_KINDS and "accounts" not in provider):
        if not entries:
            return provider
        index = next((position for position, entry in enumerate(entries) if entry["status"] == "ok"), 0)
        entries[index]["active"] = True
        return summarize_accounts(entries, index)
    natives = [provider, *dict_list(provider.get("accounts"))]
    added = []
    for (email, _account, _org), entry in accounts:
        # A native reading of the same account is the more reliable one and stays. It lists both origins, and
        # keeps the id the omp account would have had, which live omp requests name (scripts/omp-live.py).
        # An omp account without an email (an API key) is matched by its resets instead.
        matches = [native for native in natives if email and str(native.get("account") or "").strip().lower() == email]
        if not email:
            twin = next((native for native in natives if same_limits(native, entry)), None)
            # The provider-level reading and its entry under `accounts` are one account: both note omp.
            matches = [native for native in natives if twin is not None and (native is twin or (
                twin.get("accountId") and native.get("accountId") == twin.get("accountId")))]
        for native in matches:
            native["origins"] = [native_origin(provider, native), "omp"]
            native.setdefault("ompAccountId", entry["accountId"])
            if "policy" in entry:
                native["policy"] = copy.deepcopy(entry["policy"])
            if entry["status"] == "ok" and (native["status"] != "ok" or native.get("source") == CLAUDE_STATUS_SOURCE):
                stand_in_omp_reading(native, entry)
        if not matches:
            added.append(entry)
    return add_accounts(provider, provider_id, added) if added else provider


def add_accounts(provider: dict[str, Any], provider_id: str, added: list[dict[str, Any]]) -> dict[str, Any]:
    """`provider` with the readings of other accounts listed after its own, in place where it can be."""
    single_native = "accounts" not in provider
    if single_native:
        # A reading from another computer keeps its prefixed id: no two computers share an account id.
        provider.update(accountId=provider.get("accountId") or ("primary" if provider_id in KEYED_FETCHERS
                                                                else PRIMARY_ACCOUNT_ID),
                        active=True, primary=True, origin=native_origin(provider, provider))
        provider["accounts"] = [copy.deepcopy(provider)]
    provider["accounts"].extend(added)
    healthy = next((position for position, entry in enumerate(provider["accounts"]) if entry["status"] == "ok"), None)
    # A broken single sign-in (expired, signed out) should not hide other accounts that work: the first healthy
    # one leads. Omarchy's in-use login keeps the lead even when it fails, since that is what new sessions use.
    if single_native and provider["status"] != "ok" and healthy is not None:
        for position, entry in enumerate(provider["accounts"]):
            entry["active"] = position == healthy
        return summarize_accounts(provider["accounts"], healthy)
    for entry in (provider, *provider["accounts"]):
        entry["accountCount"] = len(provider["accounts"])
    return provider


def merge_omp(providers: list[dict[str, Any]], provider_ids: list[str], documents: list[dict[str, Any]],
              capacity: Any) -> int:
    """Merge omp's accounts and pools into the requested providers, in place; returns how many accounts merged.
    A requested provider without a result of its own is made of its omp accounts."""
    accounts = omp_accounts(documents, provider_ids)
    for provider_id in provider_ids:
        position = next((index for index, provider in enumerate(providers) if provider.get("id") == provider_id), None)
        mine = [(identity, entry) for owner, identity, entry in accounts if owner == provider_id]
        merged = merge_omp_provider(providers[position] if position is not None else None, provider_id, mine)
        if merged is None:
            continue
        pool = omp_pool(capacity, provider_id)
        if pool:
            merged["pool"] = pool
        if position is None:
            providers.append(merged)
        else:
            providers[position] = merged
    return len(accounts)


def merge_omp_safely(providers: list[dict[str, Any]], provider_ids: list[str],
                     read: OmpRead) -> tuple[list[dict[str, Any]], int, OmpRead]:
    """merge_omp on a copy of `providers`, so that omp data the merge cannot take never costs a native reading.

    `read` is omp's (status, message, document). When the merge fails, the read becomes an error: omp's data was
    unreadable. Returns the providers, how many omp accounts merged, and the read."""
    document = read[2]
    if document is None:
        return providers, 0, read
    candidate = copy.deepcopy(providers)
    try:
        count = merge_omp(candidate, provider_ids, [document], document.get("capacity"))
    except Exception:
        return providers, 0, ("error", OMP_UNREADABLE, None)
    return candidate, count, read


# --------------------------------------------------------------- Other computers
# Another computer is read over SSH by this same collector, run there as a reader (scripts/quotatank_remote.py),
# and its readings merge with this computer's (backend contract, "Other computers"). Each computer's last good
# answer is kept, so one that stops answering shows its last readings as stale instead of an error.
COMPUTER_ID = re.compile(r"c-[0-9a-f]{8}")
MAX_COMPUTERS = 16
PROXY_ID = re.compile(r"p-[0-9a-f]{8}")
MAX_PROXIES = 4
NOT_SET_UP_KINDS = frozenset({"no_credentials", "cli_unavailable"})
# What describes a reading rather than the account: a stand-in (another computer's, a proxy's or omp's reading of the
# same account) takes each of these, and drops the ones the other reading lacks. A field a reader sets on its reading
# belongs here; test_remote checks that a stand-in is the other reading whole.
READING_FIELDS = ("status", "errorKind", "message", "httpStatus", "windows", "credits", "source", "fetchedAt", "plan",
                  "subscription")


def parse_computers(values: list[str]) -> list[tuple[str, str]]:
    """`--computer ID=HOST` pairs, in order; malformed ids or destinations and repeated ids are ignored."""
    computers: list[tuple[str, str]] = []
    for value in values:
        computer_id, separator, host = str(value).partition("=")
        if (separator and COMPUTER_ID.fullmatch(computer_id) and quotatank_remote.valid_destination(host)
                and all(known != computer_id for known, _host in computers)):
            computers.append((computer_id, host))
    return computers[:MAX_COMPUTERS]


def computer_cache_path(state_dir: Path | None, computer_id: str) -> Path:
    return (state_dir or state_folder()) / "computers" / f"{computer_id}.json"


def computer_answer(payload: Any, provider_ids: list[str]) -> dict[str, Any]:
    """The parts of a reader's payload this computer uses, checked: unknown providers and odd shapes are left out."""
    if not isinstance(payload, dict) or payload.get("backendError") or not isinstance(payload.get("providers"), list):
        raise quotatank_remote.RemoteFailure("failed", clean_message(payload.get("backendError") if isinstance(
            payload, dict) else "") or "Quotatank's reader there sent an answer this version cannot read.")
    wanted = set(provider_ids)
    providers = [provider for provider in payload["providers"] if isinstance(provider, dict)
                 and provider.get("id") in wanted and isinstance(provider.get("status"), str)]
    names = lambda key: [item for item in payload.get(key) or [] if isinstance(item, str) and item in PROVIDER_ORDER]
    omp = payload.get("omp") if isinstance(payload.get("omp"), dict) else {}
    return {"providers": providers, "installed": names("installed"), "detected": names("detected"),
            "omp": {key: omp[key] for key in ("local", "installed", "localAccounts", "signedOut") if key in omp}}


def provider_without_omp(provider: dict[str, Any]) -> dict[str, Any] | None:
    """The provider's result from its own readings alone, without what omp read or added; None when omp read it all."""
    readings = [reading for reading in readings_of(provider) if not read_by_omp(reading)]
    if not readings:
        return None
    for reading in readings:
        for key in ("origins", "ompAccountId", "policy", "pool"):
            reading.pop(key, None)
    if len(readings) == 1:
        for key in ("active", "primary", "accountCount"):
            readings[0].pop(key, None)
        return readings[0]
    lead = next((index for index, reading in enumerate(readings) if reading.get("active")), None)
    if lead is None:
        lead = next((index for index, reading in enumerate(readings) if reading.get("status") == "ok"), 0)
        readings[lead]["active"] = True
    summary = summarize_accounts(readings, lead)
    if "accountSwitch" in provider:
        summary["accountSwitch"] = provider["accountSwitch"]
    return summary


def answer_without_omp(answer: dict[str, Any]) -> dict[str, Any]:
    """A saved answer from when omp was read there, now that it is not."""
    providers = [own for own in map(provider_without_omp, answer["providers"]) if own is not None]
    omp = {"local": "off"}
    if "installed" in answer["omp"]:
        omp["installed"] = answer["omp"]["installed"]
    return {**answer, "providers": providers, "omp": omp}


def read_computer(computer_id: str, host: str, provider_ids: list[str], timeout: float, omp_local: bool,
                  state_dir: Path | None) -> dict[str, Any]:
    """One computer's answer: fresh, else its last good one marked stale, else the failure alone."""
    args = ["--reader", "--providers=" + ",".join(provider_ids), "--timeout", str(round(timeout)),
            "--omp", "local" if omp_local else "off"]
    path = computer_cache_path(state_dir, computer_id)
    # omp usage there may take up to 45 s, as here; the connection itself gets 8 s.
    seconds = 55.0 if omp_local else timeout + 20.0
    try:
        try:
            answer = computer_answer(quotatank_remote.run_reader(host, "usage-fetch.py", args, seconds), provider_ids)
        except (OSError, ValueError) as exc:
            # Failing here (the runtime folder, the readers' files, starting ssh) must not cost the other sources.
            raise quotatank_remote.RemoteFailure("failed", f"Could not start ssh for {host} on this computer.", "") from exc
    except quotatank_remote.RemoteFailure as failure:
        state = {"id": computer_id, "host": host, "status": "error", **failure.as_dict()}
        try:
            saved = json.loads(path.read_text("utf-8"))
            answer = computer_answer(saved["answer"], provider_ids)
            state.update(status="stale", readAt=str(saved["readAt"]))
        except (OSError, ValueError, KeyError, TypeError, quotatank_remote.RemoteFailure):
            return {**state, "providers": [], "installed": [], "detected": [], "omp": {}}
        return {**state, **(answer if omp_local else answer_without_omp(answer))}
    read_at = now_iso()
    try:
        atomic_write_json(path, {"readAt": read_at, "answer": answer})
    except OSError:
        pass  # Without a saved copy the computer is only an error the next time it does not answer.
    return {"id": computer_id, "host": host, "status": "ok", "readAt": read_at, **answer}


def readings_of(provider: dict[str, Any]) -> list[dict[str, Any]]:
    accounts = provider.get("accounts")
    return [entry for entry in accounts if isinstance(entry, dict)] if isinstance(accounts, list) else [provider]


def mark_computer(provider: dict[str, Any], computer: dict[str, Any]) -> dict[str, Any]:
    """Name the source on every reading of `provider`: another computer (`computer`), whose accounts get ids no
    other computer shares, or a proxy (`proxy`, ids from "p-"), whose account ids are its own already."""
    proxy = computer["id"].startswith("p-")
    single = "accounts" not in provider
    for reading in [provider, *([] if single else readings_of(provider))]:
        reading["proxy" if proxy else "computer"] = {"id": computer["id"], "name": computer["host"]}
        if reading.get("message") == OMP_SIGN_IN_AGAIN:
            reading["message"] = OMP_SIGN_IN_AGAIN.replace("this computer", computer["host"])
        if computer["status"] == "stale":
            seen = reading.get("source") in (CLIPROXY_SEEN_SOURCE, CLAUDE_PROXY_SOURCE)
            reading.update(stale=True, readAt=(reading.get("readAt") or reading["fetchedAt"]) if seen else computer["readAt"])
            if seen:
                reading["windows"] = past_resets_unused(reading["windows"], time.time())
        if proxy:
            continue
        for key in ("accountId", "ompAccountId"):
            if isinstance(reading.get(key), str) and reading[key]:
                reading[key] = computer["id"] + "/" + reading[key]
    if single and not proxy:
        provider["accountId"] = computer["id"] + "/" + (
            "primary" if provider["id"] in KEYED_FETCHERS else PRIMARY_ACCOUNT_ID)
    return provider


def not_set_up(provider: dict[str, Any]) -> bool:
    return provider.get("errorKind") in NOT_SET_UP_KINDS and "accounts" not in provider


def same_account(native: dict[str, Any], entry: dict[str, Any]) -> bool:
    """Two readings of one account: the same email and plan (or the same email when a plan is missing); readings
    without an email match by their limits (same_limits), or, for API keys, by the same balance and limits to
    the cent: one key set on two computers."""
    email = str(native.get("account") or "").strip().lower()
    other = str(entry.get("account") or "").strip().lower()
    if email or other:
        plans = {str(reading.get("plan") or "").strip().lower() for reading in (native, entry)}
        return email == other and (len(plans) == 1 or "" in plans)
    return same_limits(native, entry) or same_key_reading(native, entry)


def account_email(reading: dict[str, Any]) -> str:
    """The reading's email, lowercased; "" when its account names no email (a label, a key)."""
    account = str(reading.get("account") or "").strip().lower()
    return account if "@" in account else ""


def account_key(reading: dict[str, Any]) -> str:
    """What tells the reading's account from the provider's others: its email, and its site when it names one (KIMI_AI);
    "" without an email."""
    email = account_email(reading)
    return f"{email} {reading['site']}" if email and reading.get("site") else email


def same_proxy_account(native: dict[str, Any], entry: dict[str, Any]) -> bool:
    """A proxy's reading of an account read elsewhere: the same email and site (a proxy names plans its own way), else,
    when either names no email, the same limits."""
    mine, theirs = account_key(native), account_key(entry)
    return mine == theirs if mine and theirs else same_limits(native, entry)


def same_key_reading(native: dict[str, Any], entry: dict[str, Any]) -> bool:
    if native.get("status") != "ok" or entry.get("status") != "ok" or entry.get("id") not in KEYED_FETCHERS:
        return False
    def figures(reading: dict[str, Any]) -> Any:
        windows = [(window.get("id"), window.get("used"), window.get("limit"), window.get("resetsAt"))
                   for window in dict_list(reading.get("windows"))]
        return reading.get("plan"), reading.get("credits"), windows
    mine = figures(native)
    return (bool(mine[1]) or bool(mine[2])) and mine == figures(entry)


def unusable(reading: dict[str, Any]) -> bool:
    return reading.get("status") != "ok" or bool(reading.get("stale"))


# What these read of a Claude account is as old as the last response they saw.
CLAUDE_PASSIVE_SOURCES = (CLAUDE_STATUS_SOURCE, CLAUDE_PROXY_SOURCE)


def stands_in(entry: dict[str, Any], native: dict[str, Any]) -> bool:
    """Whether another source's reading of an account replaces the preferred one. The limits a proxy saw of a Claude
    account are as old as its last response, like a status line record: the newer of the two counts. omp asks Anthropic
    itself, so its fresh reading stays."""
    if entry.get("status") != "ok":
        return False
    if entry.get("source") != CLAUDE_PROXY_SOURCE:
        return unusable(native) and not (entry.get("stale") and native.get("stale"))
    if not entry.get("windows"):
        return False
    if native.get("status") != "ok" or not native.get("windows"):
        return True
    if not native.get("stale") and native.get("source") not in CLAUDE_PASSIVE_SOURCES:
        return False
    return (utc_timestamp(entry.get("fetchedAt")) or 0) > (utc_timestamp(native.get("readAt") or native.get("fetchedAt")) or 0)


def add_fable_limit(native: dict[str, Any], entry: dict[str, Any]) -> bool:
    """Give a status line reading, which never has the Fable limit, the one a proxy saw at most STALE_READING_SECONDS
    before it. True when it did."""
    if native.get("source") != CLAUDE_STATUS_SOURCE or native.get("status") != "ok" or entry.get("source") != CLAUDE_PROXY_SOURCE:
        return False
    read_at = utc_timestamp(native.get("readAt") or native.get("fetchedAt")) or 0
    fable = [copy.deepcopy(window) for window in dict_list(entry.get("windows"))
             if window.get("id") == "fable-weekly" and read_at - (number(window.get("seenAt")) or 0) <= STALE_READING_SECONDS]
    native["windows"] = [*native["windows"], *fable]
    return bool(fable)


def stand_in(native: dict[str, Any], entry: dict[str, Any]) -> None:
    """A preferred reading that failed (or went stale) shows another source's reading of the same account, which
    names where it came from; the preferred one's failure becomes the notice. An omp that is signed out of an account
    another source reads is no failure to mention: omp's row under Settings → Sources counts it. Nor is a status line
    not set up, when a proxy has the limits it would give."""
    unmentioned = (native.get("origin") == "omp" and native.get("errorKind") == "expired") or (
        native.get("errorKind") == "statusline" and entry.get("source") == CLAUDE_PROXY_SOURCE)
    failure = native.get("message") if native.get("status") != "ok" and not unmentioned else ""
    for key in READING_FIELDS:
        if key == "plan" and not entry.get("plan"):
            continue
        if key in entry:
            native[key] = copy.deepcopy(entry[key])
        elif key != "plan":
            native.pop(key, None)
    # The source, and its id for the account: a reset through a proxy names the account that way.
    native["standIn"] = {**(entry.get("computer") or entry["proxy"]), "accountId": str(entry.get("accountId") or "")}
    native["notice"] = failure or entry.get("notice") or ""
    for key in ("stale", "readAt"):
        if key in entry:
            native[key] = entry[key]
        else:
            native.pop(key, None)


def merge_computer_provider(ours: dict[str, Any] | None, theirs: dict[str, Any]) -> dict[str, Any]:
    """This side's result for one provider with another source's (a computer's or a proxy's) merged in. This
    side is preferred."""
    if not_set_up(theirs):
        return ours if ours is not None else theirs
    if ours is None or not_set_up(ours):
        return theirs
    natives = readings_of(ours)
    added = []
    changed = False
    match_rule = same_proxy_account if "proxy" in theirs else same_account
    for entry in readings_of(theirs):
        match = next((native for native in natives if match_rule(native, entry)), None)
        if match is None:
            entry["active"] = False
            added.append(entry)
            continue
        # Live requests there (omp on that computer, the proxy's activity) name the account by its ids there.
        add_live_ids(match, [entry.get("accountId"), entry.get("ompAccountId")])
        if stands_in(entry, match):
            stand_in(match, entry)
            changed = True
        elif add_fable_limit(match, entry):
            changed = True
        elif "proxy" in entry and not unusable(match) and (
                entry.get("status") == "error" or entry.get("source") == CLIPROXY_SEEN_SOURCE):
            # Read fine elsewhere: the proxy's failure is a note, not the account's state.
            note = "CLIProxyAPI could not read it: " + str(entry.get("message") or "no answer.")
            match["notice"] = " ".join(part for part in (str(match.get("notice") or ""), note) if part)
    if changed and "accounts" in ours:
        # The summary is a copy of the leading account: it follows what changed there.
        lead = next((entry for entry in ours["accounts"] if entry.get("active")), ours["accounts"][0])
        for key in (*READING_FIELDS, "standIn", "notice", "stale", "readAt", "errorKind"):
            if key in lead:
                ours[key] = copy.deepcopy(lead[key])
            else:
                ours.pop(key, None)
    return add_accounts(ours, ours["id"], added) if added else ours


MAX_LIVE_IDS = 4


def add_live_ids(reading: dict[str, Any], ids: list[Any]) -> None:
    """Note on `reading` the ids another source knows its account by (`liveIds`), at most MAX_LIVE_IDS."""
    known = reading.setdefault("liveIds", [])
    for value in ids:
        if isinstance(value, str) and value and value not in known and len(known) < MAX_LIVE_IDS:
            known.append(value)


def merge_computers(providers: list[dict[str, Any]], provider_ids: list[str], computers: list[dict[str, Any]]) -> None:
    """Merge every other source's readings into `providers`, in place, in order: computers, then proxies."""
    for computer in computers:
        for theirs in computer["providers"]:
            if theirs["id"] not in provider_ids:
                continue
            theirs = mark_computer(copy.deepcopy(theirs), computer)
            position = next((index for index, provider in enumerate(providers) if provider.get("id") == theirs["id"]), None)
            merged = merge_computer_provider(providers[position] if position is not None else None, theirs)
            if position is None:
                providers.append(merged)
            else:
                providers[position] = merged
        # A proxy was not asked about accounts read fine here, but its live activity still names them by its ids.
        for alias in computer.get("aliases") or []:
            provider = next((row for row in providers if row.get("id") == alias["id"]), None)
            key = account_key(alias)
            reading = next((reading for reading in readings_of(provider) if account_key(reading) == key),
                           None) if provider is not None and key else None
            if reading is not None:
                add_live_ids(reading, [alias["accountId"]])


def computer_state(computer: dict[str, Any]) -> dict[str, Any]:
    """What the payload says about a computer (`computers` in the backend contract)."""
    keys = ("id", "host", "status", "readAt", "kind", "message", "fix", "installed", "detected", "omp")
    return {key: computer[key] for key in keys if key in computer}


def parse_proxies(urls: list[str], key_files: list[str]) -> list[tuple[str, str, Path | None]]:
    """`--proxy ID=URL` and `--proxy-key-file ID=PATH` as (id, url, key file), in order; malformed or repeated
    ids are ignored."""
    keys: dict[str, Path] = {}
    for value in key_files:
        proxy_id, separator, path = str(value).partition("=")
        if separator and PROXY_ID.fullmatch(proxy_id) and path.strip():
            keys[proxy_id] = Path(path.strip()).expanduser()
    proxies: list[tuple[str, str, Path | None]] = []
    for value in urls:
        proxy_id, separator, url = str(value).partition("=")
        if separator and PROXY_ID.fullmatch(proxy_id) and url.strip() and all(known != proxy_id for known, *_ in proxies):
            proxies.append((proxy_id, url.strip(), keys.get(proxy_id)))
    return proxies[:MAX_PROXIES]


def proxy_cache_path(state_dir: Path | None, proxy_id: str) -> Path:
    return (state_dir or state_folder()) / "proxies" / f"{proxy_id}.json"


def proxy_answer(saved: Any, provider_ids: list[str]) -> dict[str, Any]:
    if not isinstance(saved, dict) or not isinstance(saved.get("providers"), list):
        raise ValueError("not a saved proxy answer")
    wanted = set(provider_ids)
    # Quotatank 3.2 saved Claude accounts it had asked Anthropic about; those are not shown.
    providers = [provider for provider in saved["providers"] if isinstance(provider, dict)
                 and provider.get("id") in wanted and isinstance(provider.get("status"), str)
                 and (provider["id"] != "claude" or provider.get("source") == CLAUDE_PROXY_SOURCE)]
    return {"providers": providers, "detected": [item for item in saved.get("detected") or [] if item in PROVIDER_ORDER]}


def read_proxy(proxy_id: str, url: str, key_file: Path | None, provider_ids: list[str], timeout: float,
               healthy: dict[str, set[str]], state_dir: Path | None) -> dict[str, Any]:
    """One proxy's answer, shaped like another computer's: fresh, else its last good one marked stale, else the
    failure alone. Accounts `healthy` names are read elsewhere already and are not queried."""
    path = proxy_cache_path(state_dir, proxy_id)
    state = {"id": proxy_id, "host": "CLIProxyAPI", "kind": "proxy"}
    try:
        providers, found, aliases = collect_cliproxy(provider_ids, timeout, url, key_file or cliproxy_key_path(), healthy)
    except Exception as exc:
        failure = exc if isinstance(exc, ProviderFailure) else ProviderFailure("internal", "Could not read CLIProxyAPI's accounts.")
        state.update(status="error", errorKind=failure.kind, message=failure.message)
        try:
            saved = json.loads(path.read_text("utf-8"))
            answer = proxy_answer(saved["answer"], provider_ids)
            state.update(status="stale", readAt=str(saved["readAt"]))
        except (OSError, ValueError, KeyError, TypeError):
            return {**state, "providers": [], "detected": []}
        return {**state, **answer}
    read_at = now_iso()
    answer = {"providers": providers, "detected": found}
    try:
        atomic_write_json(path, {"readAt": read_at, "answer": answer})
    except OSError:
        pass  # Without a saved copy the proxy is only an error the next time it does not answer.
    return {**state, "status": "ok", "readAt": read_at, **answer, "aliases": aliases}


def healthy_accounts(providers: list[dict[str, Any]]) -> dict[str, set[str]]:
    """Provider id → account_key of the accounts read fine: a proxy need not query them again. What a proxy saw of a Claude
    account costs no query, so it is left out only for a reading that always wins (see stands_in)."""
    healthy: dict[str, set[str]] = {}
    for provider in providers:
        for reading in readings_of(provider):
            if (not unusable(reading) and (provider.get("id") != "claude" or (
                    reading.get("windows") and reading.get("source") not in CLAUDE_PASSIVE_SOURCES))
                    and (key := account_key(reading))):
                healthy.setdefault(str(provider.get("id")), set()).add(key)
    return healthy


def proxy_state(proxy: dict[str, Any]) -> dict[str, Any]:
    """What the payload says about a proxy (`proxies` in the backend contract)."""
    keys = ("id", "status", "readAt", "errorKind", "message", "detected")
    return {key: proxy[key] for key in keys if key in proxy}


# --------------------------------------------------------------- Orchestration


def safe_fetch(provider_id: str, timeout: float,
               fetchers: dict[str, Callable[[float], dict[str, Any]]] | None = None) -> dict[str, Any]:
    try:
        result = (fetchers or FETCHERS)[provider_id](timeout)
        if not isinstance(result, dict) or result.get("id") != provider_id:
            raise ValueError("invalid normalized result")
        return result
    except ProviderFailure as exc:
        return failure_provider(provider_id, exc)
    except Exception:
        return error_provider(provider_id, "internal", "The provider collector could not read usage data.")


def collect_providers(provider_ids: list[str], timeout: float,
                      key_files: dict[str, Path] | None = None,
                      extra_keys: dict[str, list[tuple[str, Path]]] | None = None,
                      state_dir: Path | None = None) -> list[dict[str, Any]]:
    if not provider_ids:
        return []
    fetchers = dict(FETCHERS)
    for provider_id in ("claude", "codex"):
        fetchers[provider_id] = functools.partial(fetchers[provider_id], state_dir=state_dir)
    for provider_id, path in (key_files or {}).items():
        keyed = KEYED_FETCHERS.get(provider_id)
        if keyed is not None and FETCHERS.get(provider_id) is keyed:
            fetchers[provider_id] = (lambda seconds, fetch=keyed, file=path: fetch(seconds, file))
    for provider_id, extras in (extra_keys or {}).items():
        keyed = KEYED_FETCHERS.get(provider_id)
        if keyed is not None and FETCHERS.get(provider_id) is keyed:
            fetchers[provider_id] = functools.partial(key_account_result, provider_id, fetchers[provider_id], keyed, extras)
    results: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(provider_ids)) as executor:
        futures = {executor.submit(safe_fetch, provider_id, timeout, fetchers): provider_id for provider_id in provider_ids}
        for future in concurrent.futures.as_completed(futures):
            provider_id = futures[future]
            try:
                results[provider_id] = future.result()
            except Exception:
                results[provider_id] = error_provider(provider_id, "internal", "The provider collector could not read usage data.")
    return [results[provider_id] for provider_id in provider_ids]


def parse_provider_ids(value: str) -> list[str]:
    requested = {item.strip().lower() for item in value.split(",") if item.strip()}
    return [provider_id for provider_id in PROVIDER_ORDER if provider_id in requested]


def parse_key_files(values: list[str]) -> dict[str, Path]:
    """`--key-file PROVIDER=PATH` pairs for API-key providers; unknown providers are ignored."""
    key_files: dict[str, Path] = {}
    for value in values:
        provider_id, separator, path = str(value).partition("=")
        provider_id = provider_id.strip().lower()
        if separator and path.strip() and provider_id in PROVIDER_KEY_ENV:
            key_files[provider_id] = Path(path.strip()).expanduser()
    return key_files


# How much of one reading the shell is given (backend contract, "Resource ceilings"). Every result passes through
# bound_providers after omp is merged and before history is recorded, so no provider answer, omp report or login
# registry can make the shell build more limit cards, account rows or bar dots than this, however many items fit
# in the 2 MiB it reads. The readers' own order decides what is kept: they list their main windows first.
MAX_PROVIDER_RESULTS = 64
MAX_READING_ACCOUNTS = 64
MAX_READING_WINDOWS = 16
MAX_WINDOW_TEXT_CHARS = 80
MAX_READING_TEXT_CHARS = 120
READING_TEXT_FIELDS = ("name", "plan", "account", "label", "source")


def bound_reading(reading: dict[str, Any]) -> dict[str, Any]:
    """`reading` (a provider result or one of its accounts) with at most MAX_READING_WINDOWS windows and short
    text, in place."""
    for field in READING_TEXT_FIELDS:
        if isinstance(reading.get(field), str):
            reading[field] = reading[field][:MAX_READING_TEXT_CHARS]
    windows = reading.get("windows")
    if isinstance(windows, list):
        kept = []
        for window in windows[:MAX_READING_WINDOWS]:
            if isinstance(window, dict):
                for field in ("id", "label"):
                    if isinstance(window.get(field), str):
                        window[field] = window[field][:MAX_WINDOW_TEXT_CHARS]
            kept.append(window)
        reading["windows"] = kept
    return reading


def bound_providers(providers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """At most MAX_PROVIDER_RESULTS results, each with at most MAX_READING_ACCOUNTS accounts, all bounded."""
    kept = []
    for provider in providers[:MAX_PROVIDER_RESULTS]:
        if not isinstance(provider, dict):
            continue
        bound_reading(provider)
        accounts = provider.get("accounts")
        if isinstance(accounts, list):
            provider["accounts"] = [bound_reading(account) for account in accounts[:MAX_READING_ACCOUNTS]
                                    if isinstance(account, dict)]
        kept.append(provider)
    return kept


def build_payload(
    provider_ids: list[str], timeout: float, state_dir: Path | None,
    key_files: dict[str, Path] | None = None,
    extra_keys: dict[str, list[tuple[str, Path]]] | None = None,
    omp_local: bool = False, computers: list[tuple[str, str]] | None = None, reader: bool = False,
    proxies: list[tuple[str, str, Path | None]] | None = None, omp_computers: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """The widget's payload. `omp_local` reads omp on this computer, `omp_computers` names the other computers
    where it is read."""
    omp = omp_executable()
    reads_local = omp_local and omp is not None and omp_set_up()
    computers = [] if reader else (computers or [])
    proxies = [] if reader else (proxies or [])
    base_state = history_path(state_dir).parent
    # omp and other computers take longer than most providers, so they are read while the providers are. A
    # proxy is read once this computer's providers are, so it skips the accounts read fine here.
    with concurrent.futures.ThreadPoolExecutor(max_workers=2 + len(computers) + len(proxies)) as pool:
        local = pool.submit(read_omp_local, omp, state_dir) if reads_local else None
        remote = [pool.submit(read_computer, computer_id, host, provider_ids, timeout, computer_id in omp_computers, base_state)
                  for computer_id, host in computers]
        providers = collect_providers(provider_ids, timeout, key_files, extra_keys, state_dir)
        healthy = healthy_accounts(providers)
        proxied = [pool.submit(read_proxy, proxy_id, url, key_file, provider_ids, timeout, healthy, base_state)
                   for proxy_id, url, key_file in proxies]
        if local:
            local_read = local.result()
        elif not omp_local:
            local_read = ("off", "", None)
        elif omp is None:
            local_read = ("missing", "omp was not found on this computer.", None)
        else:
            local_read = ("unused", OMP_NOT_SET_UP, None)
        answers = [future.result() for future in remote]
        proxy_answers = [future.result() for future in proxied]
    providers, merged, local_read = merge_omp_safely(providers, provider_ids, local_read)
    # Proxies are the least preferred source.
    merge_computers(providers, provider_ids, [*answers, *proxy_answers])
    providers = bound_providers(providers)
    if not reader:
        update_and_attach_history(providers, state_dir, omp_read_on=omp_computers | ({""} if omp_local else set()))
    omp_summary = {
        "local": local_read[0], "message": clean_message(local_read[1]), "accounts": merged,
        **omp_account_counts(local_read[2], provider_ids), "installed": omp is not None,
    }
    payload = {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": now_iso(),
        "providers": providers,
        "detected": list(dict.fromkeys([*detected_providers(),
                                        *(item for answer in [*answers, *proxy_answers] for item in answer["detected"])])),
        "installed": installed_providers(),
        "omp": omp_summary,
    }
    if computers:
        payload["computers"] = [computer_state(answer) for answer in answers]
    if proxies:
        payload["proxies"] = [proxy_state(answer) for answer in proxy_answers]
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--providers", default=",".join(PROVIDER_ORDER))
    parser.add_argument("--timeout", type=float, default=12.0)
    parser.add_argument("--state-dir", type=Path)
    parser.add_argument("--proxy", action="append", default=[], metavar="ID=URL",
                        help="A CLIProxyAPI server whose accounts are read too (p- and eight hex digits, then its URL).")
    parser.add_argument("--proxy-key-file", action="append", default=[], metavar="ID=PATH",
                        help="The file holding that proxy's management key.")
    parser.add_argument("--key-file", action="append", default=[], metavar="PROVIDER=PATH",
                        help="Private key file saved from widget settings for an API-key provider.")
    parser.add_argument("--extra-key", action="append", default=[], metavar="PROVIDER=KEYID=PATH",
                        help="Another private key for an API-key provider, read as its own account. "
                             "KEYID is the id of a key saved in widget settings (k- and eight hex digits).")
    parser.add_argument("--omp", choices=("off", "local"), default="off",
                        help="local: add the accounts omp (Oh My Pi) signs in to, from `omp usage --json`.")
    parser.add_argument("--computer", action="append", default=[], metavar="ID=HOST",
                        help="Another computer to read over SSH (c- and eight hex digits, then its SSH destination).")
    parser.add_argument("--computer-omp", action="append", default=[], metavar="ID",
                        help="Read omp's accounts on that --computer too.")
    parser.add_argument("--reader", action="store_true",
                        help="Run as another computer's reader: no history is read or written.")
    parser.add_argument("--refresh-key", metavar="KEY",
                        help="Save refresh.json for the widget's next start, its reading marked with KEY (the widget's "
                             "providers and sources).")
    args = parser.parse_args(argv)

    provider_ids = parse_provider_ids(args.providers)
    timeout = clamp(args.timeout, 1.0, 30.0)
    refresh_path = refresh_state_path(args.state_dir) if args.refresh_key is not None and not args.reader else None
    attempted_ms = int(time.time() * 1000)
    try:
        key_files = parse_key_files(args.key_file)
        extra_keys = parse_extra_keys(args.extra_key)
        payload = build_payload(provider_ids, timeout, args.state_dir, key_files, extra_keys, omp_local=args.omp == "local",
                                computers=parse_computers(args.computer), reader=args.reader,
                                proxies=parse_proxies(args.proxy, args.proxy_key_file),
                                omp_computers=frozenset(args.computer_omp))
    except Exception as exc:
        payload = {
            "schemaVersion": SCHEMA_VERSION,
            "generatedAt": now_iso(),
            "providers": [],
            "backendError": clean_message(exc),
        }
    if refresh_path is not None:
        save_refresh_state(refresh_path, args.refresh_key, attempted_ms, payload)
    json.dump(payload, sys.stdout, separators=(",", ":"))
    sys.stdout.write("\n")
    return 0


def answer_signals_while(work: Callable[[], int]) -> int:
    """Run `work` on a thread of its own while the main thread waits for it in short slices. The kernel may
    hand a stop signal to any thread, but Python runs the handler in the main thread only, once that thread
    next runs Python code; blocked on a reader (a future, an executor closing), it would not stop the CLIs
    until they finished on their own."""
    outcome: dict[str, Any] = {}

    def run() -> None:
        try:
            outcome["code"] = work()
        except BaseException as exc:  # Re-raised below: argparse exits with SystemExit, for instance.
            outcome["error"] = exc

    worker = threading.Thread(target=run, name="collector", daemon=True)
    worker.start()
    while worker.is_alive():
        worker.join(0.25)
    if "error" in outcome:
        raise outcome["error"]
    return outcome["code"]


if __name__ == "__main__":
    stop_on_signals()
    move_legacy_folders()
    raise SystemExit(answer_signals_while(main))
