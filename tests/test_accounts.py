from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
BACKEND = ROOT / "scripts" / "usage-fetch.py"
HOOK = ROOT / "scripts" / "claude-statusline.py"
sys.path.insert(0, str(BACKEND.parent))
SPEC = importlib.util.spec_from_file_location("quotatank_backend_accounts", BACKEND)
assert SPEC and SPEC.loader
usage = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = usage
SPEC.loader.exec_module(usage)

GROK_SCOPE = "https://auth.x.ai::client-synthetic"
GROK_WEEKLY = {
    "config": {
        "creditUsagePercent": 12.5,
        "currentPeriod": {
            "type": "USAGE_PERIOD_TYPE_WEEKLY",
            "start": "2026-08-06T00:00:00Z",
            "end": "2026-08-13T00:00:00Z",
        },
    }
}
DEEPSEEK_BALANCES = {"env-key": "2.00", "file-key": "1.00", "second-key": "3.00"}
# What `claude auth status` answers for a Claude subscription sign-in, as fetch_claude reads it.
SIGNED_IN = {"loggedIn": True, "authMethod": "claude.ai", "loginExpiresAt": None}


def write_private(path: Path, text: str) -> Path:
    # The backend only trusts secrets in 0600 files owned by the user, so fixtures use the same mode.
    path.write_text(text)
    path.chmod(0o600)
    return path


def grok_auth(bearer: str) -> str:
    return json.dumps({GROK_SCOPE: {"key": bearer, "refresh_token": "refresh-synthetic",
                                    "expires_at": "2099-01-01T00:00:00Z", "email": "dev@example.com"}})


def codex_accounts_check(account_id: str, *, active: bool = True, will_renew: bool | None = True,
                         expires_at: str | None = None, cancels_at: str | None = None, plan_type: str = "pro",
                         subscribed: bool = True) -> dict:
    # Keys as the accounts check nests them: plan_type under "account", the entitlement beside it, and the flag on
    # the last subscription. A missing will_renew leaves that flag out; an account that never subscribed has none.
    entitlement = {"has_active_subscription": active, "expires_at": expires_at, "renews_at": None,
                   "cancels_at": cancels_at}
    account = {"account": {"plan_type": plan_type}, "entitlement": entitlement}
    if subscribed:
        account["last_active_subscription"] = {} if will_renew is None else {"will_renew": will_renew}
    return {"accounts": {account_id: account}}


def recorded_accounts_check(name: str) -> dict:
    return json.loads((FIXTURES / f"codex-accounts-check-{name}.json").read_text(encoding="utf-8"))


def codex_rpc(stream, request_id, method, timeout, params=None) -> dict:
    # Only the account read matters here; the rate limits stay empty so the subscription is what is under test.
    if method == "account/read":
        return {"result": {"account": {"email": "dev@example.com", "planType": "pro"}}}
    return {"result": {}}


class AccountsTestCase(unittest.TestCase):
    """HOME, the XDG folders and the Omarchy registry live in a temporary folder, so no real login is read."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.registry = self.root / "state" / "omarchy" / "agents" / "accounts"
        patcher = mock.patch.dict(os.environ, {
            "HOME": str(self.home),
            "XDG_STATE_HOME": str(self.root / "state"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
        })
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "GROK_HOME", "DEEPSEEK_API_KEY", "DEEPSEEK_API_KEY_FILE"):
            os.environ.pop(name, None)

    def write_registry(self, provider_id: str, accounts: list[dict], active: str | None = None) -> None:
        self.registry.mkdir(parents=True, exist_ok=True)
        payload: dict = {"switch": "manual", "threshold": 95, "accounts": accounts}
        if active is not None:
            payload["active"] = active
        (self.registry / f"{provider_id}.json").write_text(json.dumps(payload))

    def login_folder(self, provider_id: str, name: str) -> Path:
        folder = self.registry / provider_id / name
        folder.mkdir(parents=True)
        return folder

    def active_ids(self, provider_id: str) -> list[str]:
        return [account["id"] for account in usage.omarchy_accounts(provider_id) if account["active"]]


class RegistryTests(AccountsTestCase):
    def test_the_primary_login_comes_first_when_the_registry_does_not_list_it(self) -> None:
        work = self.login_folder("claude", "work")
        self.write_registry("claude", [{"id": "work", "label": "Work", "home": str(work)}], active="work")
        accounts = usage.omarchy_accounts("claude")
        self.assertEqual([account["id"] for account in accounts], ["main", "work"])
        self.assertEqual([account["label"] for account in accounts], ["Main", "Work"])
        self.assertEqual(accounts[0]["home"], self.home / ".claude")
        self.assertEqual(accounts[1]["home"], Path(os.path.realpath(work)))
        self.assertEqual([account["primary"] for account in accounts], [True, False])
        self.assertEqual([account["active"] for account in accounts], [False, True])

    def test_homes_outside_the_provider_folder_are_never_read(self) -> None:
        claude = self.registry / "claude"
        claude.mkdir(parents=True)
        (self.root / "elsewhere").mkdir()
        os.symlink(self.root / "elsewhere", claude / "linked")
        self.write_registry("claude", [
            {"id": "etc", "label": "Etc", "home": "/etc"},
            {"id": "relative", "label": "Relative", "home": "work"},
            {"id": "escape", "label": "Escape", "home": str(claude / ".." / ".." / "elsewhere")},
            {"id": "root", "label": "Root", "home": str(claude)},
            {"id": "linked", "label": "Linked", "home": str(claude / "linked")},
            {"id": "no-home", "label": "No home"},
            {"id": "main", "label": "Foreign primary", "home": "/etc", "primary": True},
        ])
        accounts = usage.omarchy_accounts("claude")
        self.assertEqual([account["id"] for account in accounts], ["main"])
        self.assertEqual(accounts[0]["home"], self.home / ".claude")

    def test_reserved_and_repeated_ids_are_skipped(self) -> None:
        work = self.login_folder("claude", "work")
        other = self.login_folder("claude", "other")
        self.write_registry("claude", [
            {"id": "main-login", "label": "Main login", "home": "", "primary": True},
            {"id": "main", "label": "Impostor", "home": str(other)},
            {"id": "primary", "label": "Reserved", "home": str(other)},
            {"id": "work", "label": "Work", "home": str(work)},
            {"id": "work", "label": "Duplicate", "home": str(other)},
            {"id": "second", "label": "Second primary", "home": str(other), "primary": True},
        ])
        accounts = usage.omarchy_accounts("claude")
        self.assertEqual([account["id"] for account in accounts], ["main-login", "work"])
        self.assertEqual(accounts[0]["home"], self.home / ".claude")
        self.assertEqual(accounts[1]["label"], "Work")

    def test_active_names_a_login_and_falls_back_to_the_first_one(self) -> None:
        work = self.login_folder("claude", "work")
        entries = [{"id": "work", "label": "Work", "home": str(work)}]
        self.write_registry("claude", entries, active="gone")
        self.assertEqual(self.active_ids("claude"), ["main"])
        self.write_registry("claude", entries, active="work")
        self.assertEqual(self.active_ids("claude"), ["work"])
        self.write_registry("claude", entries, active="primary")
        self.assertEqual(self.active_ids("claude"), ["main"])
        self.write_registry("claude", entries)
        self.assertEqual(self.active_ids("claude"), ["main"])

    def test_a_missing_or_broken_registry_means_only_the_primary_login(self) -> None:
        self.assertEqual([(a["id"], a["active"]) for a in usage.omarchy_accounts("claude")], [("main", True)])
        self.registry.mkdir(parents=True)
        for text in ("{not json", "[]"):
            (self.registry / "claude.json").write_text(text)
            self.assertEqual([(a["id"], a["active"]) for a in usage.omarchy_accounts("claude")], [("main", True)])


class ClaudeTestCase(AccountsTestCase):
    """Claude Code as the reader meets it: an account record per login, `claude auth status`, and the records its
    status line hook leaves. Every login keeps a saved sign-in, which must never be opened, and a request fails."""

    def setUp(self) -> None:
        super().setUp()
        (self.home / ".claude").mkdir()
        write_private(self.home / ".claude" / ".credentials.json", '{"claudeAiOauth": {"accessToken": "main-token"}}')
        self.write_account(None, "main@example.com")
        self.sign_ins: dict[Path | None, dict | None] = {}
        for patcher in (
            mock.patch.object(usage, "claude_auth_status", side_effect=lambda timeout, home: self.sign_ins.get(
                None if home is None else Path(os.path.realpath(home)), SIGNED_IN)),
            mock.patch.object(usage, "http_json", side_effect=AssertionError("Claude limits are never requested")),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def sign_in(self, folder: Path | None, status: dict | None) -> None:
        """What `claude auth status` answers for the login in `folder` (None: the main one, without a registry)."""
        self.sign_ins[None if folder is None else Path(os.path.realpath(folder))] = status

    def write_account(self, folder: Path | None, email: str, **details: str) -> None:
        path = self.home / ".claude.json" if folder is None else folder / ".claude.json"
        path.write_text(json.dumps({"oauthAccount": {"emailAddress": email, **details}}))

    def add_work_login(self) -> Path:
        work = self.login_folder("claude", "work")
        write_private(work / ".credentials.json", '{"claudeAiOauth": {"accessToken": "work-token"}}')
        self.write_account(work, "work@example.com")
        self.write_registry("claude", [{"id": "work", "label": "Work", "home": str(work)}], active="work")
        return work

    def report(self, folder: Path | None, five_hour: float, seven_day: float = 0.0,
               resets_at: int | None = None) -> None:
        """Claude Code running the hook as its status line for the login in `folder` (None: the main one)."""
        env = {key: value for key, value in os.environ.items() if key != "CLAUDE_CONFIG_DIR"}
        if folder is not None:
            env["CLAUDE_CONFIG_DIR"] = str(folder)
        resets_at = resets_at or int(time.time()) + 3600
        limits = {"five_hour": {"used_percentage": five_hour, "resets_at": resets_at},
                  "seven_day": {"used_percentage": seven_day, "resets_at": resets_at + 86_400}}
        subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"rate_limits": limits}).encode(), env=env,
                       check=True, capture_output=True, timeout=30)

    def add_status_line(self, **setting: object) -> None:
        (self.home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", **setting}}))


class ClaudeLoginTests(ClaudeTestCase):
    def test_each_login_reads_the_limits_its_own_sessions_reported(self) -> None:
        work = self.add_work_login()
        self.report(None, 12)
        self.report(work, 64)
        result = usage.fetch_claude_accounts(5)
        accounts = result["accounts"]
        self.assertEqual([account["accountId"] for account in accounts], ["main", "work"])
        self.assertEqual([account["label"] for account in accounts], ["Main", "Work"])
        self.assertEqual([account["account"] for account in accounts], ["main@example.com", "work@example.com"])
        self.assertEqual([account["windows"][0]["used"] for account in accounts], [12, 64])
        self.assertEqual([account["primary"] for account in accounts], [True, False])
        self.assertEqual([account["active"] for account in accounts], [False, True])
        self.assertEqual(result["accountCount"], 2)
        self.assertEqual((result["accountId"], result["active"], result["account"]),
                         ("work", True, "work@example.com"))
        self.assertEqual(result["windows"], accounts[1]["windows"])

    def test_no_saved_sign_in_is_opened(self) -> None:
        work = self.add_work_login()
        self.report(None, 12)
        self.report(work, 64)
        opened: list[str] = []
        real_io_open, real_os_open, real_path_open = io.open, os.open, Path.open

        def tracked_io_open(file, *args, **kwargs):
            if not isinstance(file, int):
                opened.append(os.fspath(file))
            return real_io_open(file, *args, **kwargs)

        def tracked_os_open(path, *args, **kwargs):
            opened.append(os.fspath(path))
            return real_os_open(path, *args, **kwargs)

        # Python 3.10's Path.open keeps its own reference to io.open.
        def tracked_path_open(path, *args, **kwargs):
            opened.append(os.fspath(path))
            return real_path_open(path, *args, **kwargs)

        with mock.patch("io.open", tracked_io_open), mock.patch("builtins.open", tracked_io_open), \
                mock.patch("os.open", tracked_os_open), mock.patch.object(Path, "open", tracked_path_open):
            result = usage.fetch_claude_accounts(5)
        self.assertEqual([account["status"] for account in result["accounts"]], ["ok", "ok"])
        self.assertIn(str(work / ".claude.json"), opened)
        self.assertEqual([path for path in opened if path.endswith(".credentials.json")], [])
        self.assertNotIn("-token", json.dumps(result))

    def test_logins_carry_their_origin_and_omarchy_switching_rule(self) -> None:
        work = self.add_work_login()
        self.registry.joinpath("claude.json").write_text(json.dumps({
            "switch": "auto", "threshold": 120, "active": "work",
            "accounts": [{"id": "work", "label": "Work", "home": str(work)}]}))
        result = usage.fetch_claude_accounts(5)
        self.assertEqual([account["origin"] for account in result["accounts"]], ["omarchy", "omarchy"])
        self.assertEqual(result["accountSwitch"], {"mode": "auto", "threshold": 100})
        self.assertEqual(result["source"], "Claude Code status line")

    def test_an_unknown_switching_mode_reads_as_omarchys_default(self) -> None:
        self.assertEqual(usage.registry_switch({"switch": "sometimes"}), {"mode": "manual", "threshold": 95})

    def test_a_signed_out_login_fails_only_itself(self) -> None:
        work = self.add_work_login()
        self.write_registry("claude", [{"id": "work", "label": "Work", "home": str(work)}], active="primary")
        self.sign_in(work, {"loggedIn": False, "authMethod": "none", "loginExpiresAt": None})
        self.report(None, 12)
        self.report(work, 64)
        result = usage.fetch_claude_accounts(5)
        self.assertEqual((result["accountId"], result["status"]), ("main", "ok"))
        self.assertEqual(result["accounts"][1]["errorKind"], "no_credentials")
        self.assertFalse(result["accounts"][1]["active"])

    def test_an_active_login_that_is_signed_out_is_the_summary_error(self) -> None:
        work = self.add_work_login()
        self.sign_in(work, {"loggedIn": False, "authMethod": "none", "loginExpiresAt": None})
        self.report(None, 12)
        result = usage.fetch_claude_accounts(5)
        self.assertEqual((result["accountId"], result["errorKind"]), ("work", "no_credentials"))
        self.assertEqual(result["accounts"][0]["status"], "ok")

    def test_claude_config_dir_never_redirects_the_primary_login(self) -> None:
        custom = self.root / "custom-claude"
        custom.mkdir()
        self.write_account(custom, "custom@example.com")
        self.add_work_login()
        self.report(None, 12)
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(custom)}):
            main = usage.fetch_claude_accounts(5)["accounts"][0]
        self.assertEqual((main["account"], main["windows"][0]["used"]), ("main@example.com", 12))

    def test_a_single_login_reads_exactly_as_before(self) -> None:
        self.report(None, 12)
        for registry in (None, [{"id": "main", "label": "Main", "home": "", "primary": True}]):
            with self.subTest(registry=registry is not None):
                if registry is not None:
                    self.write_registry("claude", registry)
                result = usage.fetch_claude_accounts(5)
                self.assertEqual((result["status"], result["account"]), ("ok", "main@example.com"))
                self.assertEqual(result["windows"][0]["used"], 12)
                self.assertNotIn("accounts", result)
                self.assertNotIn("accountCount", result)


class ClaudeStatusLineTests(ClaudeTestCase):
    def test_without_the_hook_or_a_record_the_reading_asks_for_the_status_line(self) -> None:
        result = usage.fetch_claude(5)
        self.assertEqual((result["status"], result["errorKind"], result["account"]),
                         ("error", "statusline", "main@example.com"))
        self.assertEqual(result["statusLine"],
                         {"present": False, "command": "", "added": False, "extra": {}, "reportedAt": None})

    def test_once_the_hook_is_added_the_reading_waits_for_a_session(self) -> None:
        self.add_status_line(command=f"python3 '{HOOK}'")
        result = usage.fetch_claude(5)
        self.assertEqual((result["status"], result["windows"], result["statusLine"]["added"]), ("ok", [], True))
        self.assertEqual(result["notice"], "No Claude Code session has reported this account's limits yet.")

    def test_a_status_line_already_set_is_kept_for_chaining(self) -> None:
        self.add_status_line(command="~/bin/line.sh", padding=2, refreshInterval=5, hideVimModeIndicator=True,
                             theme="dark")
        line = usage.fetch_claude(5)["statusLine"]
        self.assertEqual((line["present"], line["command"], line["added"]), (True, "~/bin/line.sh", False))
        self.assertEqual(line["extra"], {"padding": 2, "refreshInterval": 5, "hideVimModeIndicator": True})

    def test_a_reported_reading_has_both_limits(self) -> None:
        resets_at = int(time.time()) + 3600
        self.report(None, 42.5, 7, resets_at)
        result = usage.fetch_claude(5)
        self.assertEqual((result["status"], result["source"]), ("ok", "Claude Code status line"))
        self.assertEqual([(row["id"], row["used"], row["resetsAt"], row["windowSeconds"]) for row in result["windows"]],
                         [("session", 42.5, resets_at, 18_000), ("weekly", 7, resets_at + 86_400, 604_800)])
        self.assertNotIn("stale", result)
        self.assertEqual(result["statusLine"]["reportedAt"], result["fetchedAt"])

    def test_a_reading_left_for_half_an_hour_is_stale_because_claude_code_is_idle(self) -> None:
        self.report(None, 42.5, 7, int(time.time()) + 7200)
        recorded = time.time()
        for elapsed, stale in ((usage.CLAUDE_STATUS_FRESH_SECONDS - 60, False),
                               (usage.CLAUDE_STATUS_FRESH_SECONDS + 60, True)):
            with self.subTest(elapsed=elapsed), mock.patch.object(usage.time, "time", return_value=recorded + elapsed):
                result = usage.fetch_claude(5)
                self.assertEqual((result["status"], result.get("stale", False)), ("ok", stale))
                self.assertEqual(result["errorKind"], "idle" if stale else "")
                self.assertEqual(result.get("readAt"), result["fetchedAt"] if stale else None)
                self.assertEqual(result["windows"][0]["used"], 42.5)

    def test_a_limit_whose_reset_has_passed_reads_as_reset(self) -> None:
        resets_at = int(time.time()) + 60
        self.report(None, 80, 50, resets_at)
        with mock.patch.object(usage.time, "time", return_value=resets_at + 1):
            windows = usage.fetch_claude(5)["windows"]
        self.assertEqual([(row["used"], row["resetsAt"]) for row in windows], [(0, resets_at), (50, resets_at + 86_400)])

    def test_a_record_belongs_to_the_account_that_made_it(self) -> None:
        self.report(None, 12)
        self.write_account(None, "other@example.com")
        other = usage.fetch_claude(5)
        self.assertEqual((other["account"], other["errorKind"]), ("other@example.com", "statusline"))
        self.write_account(None, "main@example.com")
        self.assertEqual(usage.fetch_claude(5)["windows"][0]["used"], 12)

    def test_claude_codes_sign_in_decides_over_its_account_record(self) -> None:
        # Claude Code keeps its account record after signing out, so only `claude auth status` tells.
        self.report(None, 12)
        for sign_in, expected in (
            ({"loggedIn": False, "authMethod": "none", "loginExpiresAt": None}, ("no_credentials", "")),
            ({"loggedIn": True, "authMethod": "api_key", "loginExpiresAt": None}, ("unsupported", "main@example.com")),
            ({**SIGNED_IN, "loginExpiresAt": time.time() - 60}, ("expired", "main@example.com")),
            ({**SIGNED_IN, "loginExpiresAt": time.time() + 3600}, ("", "main@example.com")),
            ({**SIGNED_IN, "authMethod": "oauth_token"}, ("", "main@example.com")),
            (None, ("", "main@example.com")),
        ):
            with self.subTest(sign_in=sign_in):
                self.sign_in(None, sign_in)
                result = usage.fetch_claude(5)
                self.assertEqual((result["errorKind"], result["account"]), expected)
        (self.home / ".claude.json").unlink()
        self.assertEqual(usage.fetch_claude(5)["errorKind"], "no_credentials")

    def test_the_plan_and_subscription_come_from_claude_codes_account_record(self) -> None:
        for details, plan, subscription in (
            ({"planDisplayName": "Max", "organizationType": "claude_max"}, "Claude Max",
             {"source": "provider", "ended": False}),
            ({"organizationRateLimitTier": "default_claude_max_20x"}, "Claude Max 20x", None),
            ({"organizationType": "claude_free"}, "", {"source": "provider", "ended": True}),
        ):
            with self.subTest(details=details):
                self.write_account(None, "main@example.com", **details)
                result = usage.fetch_claude(5)
                self.assertEqual((result["plan"], result.get("subscription")), (plan, subscription))


class GrokLoginTests(AccountsTestCase):
    def test_each_login_reads_its_own_auth_file(self) -> None:
        (self.home / ".grok").mkdir()
        write_private(self.home / ".grok" / "auth.json", grok_auth("xai-primary"))
        work = self.login_folder("grok", "work")
        write_private(work / "auth.json", grok_auth("xai-work"))
        self.write_registry("grok", [{"id": "work", "label": "Work", "home": str(work)}], active="work")
        bearers: list[str] = []

        def fake_http(url: str, headers: dict, timeout: float, body: dict | None = None) -> dict:
            bearers.append(headers.get("Authorization", ""))
            return GROK_WEEKLY

        with mock.patch.object(usage, "http_json", side_effect=fake_http):
            result = usage.fetch_grok_accounts(3)
        self.assertEqual(set(bearers), {"Bearer xai-primary", "Bearer xai-work"})
        self.assertEqual([account["accountId"] for account in result["accounts"]], ["main", "work"])
        self.assertEqual((result["accountId"], result["accountCount"]), ("work", 2))
        self.assertNotIn("xai-", json.dumps(result))


class LoginHomeTests(AccountsTestCase):
    """The Codex CLI runs in the folder of the login it serves, never in another login's folder."""

    def setUp(self) -> None:
        super().setUp()
        self.env = {"PATH": ""}
        patchers = [
            mock.patch.object(usage, "runtime_environment", return_value=self.env),
            mock.patch.object(usage.shutil, "which", return_value=None),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_codex_without_a_login_keeps_the_environment(self) -> None:
        usage.fetch_codex(1)
        self.assertNotIn("CODEX_HOME", self.env)

    def test_codex_runs_in_the_login_folder(self) -> None:
        usage.fetch_codex(1, home=self.home / "codex-work")
        self.assertEqual(self.env["CODEX_HOME"], str(self.home / "codex-work"))


class CodexSubscriptionTests(AccountsTestCase):
    """Codex's accounts check gives when the subscription ends: at most one call per account every six hours, silent on failure."""

    ACCOUNT_ID = "acct-synthetic-1"
    NOW = 1799971200  # 2027-01-15T00:00:00Z
    FEB_1 = 1801440000  # 2027-02-01T00:00:00Z

    def setUp(self) -> None:
        super().setUp()
        (self.home / ".codex").mkdir()
        write_private(self.home / ".codex" / "auth.json", json.dumps({"tokens": {
            "access_token": "codex-synthetic-token", "account_id": self.ACCOUNT_ID}}))
        self.now = self.NOW
        self.answer = codex_accounts_check(self.ACCOUNT_ID, expires_at="2027-02-01T00:00:00Z")
        self.failure = None
        self.checks: list[tuple[str, dict]] = []
        for patcher in (
            mock.patch.object(usage.shutil, "which", return_value="/usr/bin/codex"),
            mock.patch.object(usage.subprocess, "Popen", return_value=mock.Mock(stdin=mock.Mock(), stdout=mock.Mock())),
            mock.patch.object(usage, "CodexRpcStream", return_value=mock.Mock()),
            mock.patch.object(usage, "rpc_request", side_effect=codex_rpc),
            mock.patch.object(usage, "http_json", side_effect=self.fake_check),
            mock.patch.object(usage.time, "time", side_effect=lambda: self.now),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def fake_check(self, url: str, headers: dict, timeout: float, body: dict | None = None) -> dict:
        self.checks.append((url, headers))
        if self.failure is not None:
            raise self.failure
        return self.answer

    def test_a_renewing_subscription_has_no_end_date(self) -> None:
        result = usage.fetch_codex(5)
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False})
        url, headers = self.checks[0]
        self.assertEqual(url, "https://chatgpt.com/backend-api/accounts/check/v4-2023-04-27")
        self.assertEqual(headers["Authorization"], "Bearer " + "codex-synthetic-token")
        self.assertEqual(headers["ChatGPT-Account-Id"], self.ACCOUNT_ID)
        self.assertNotIn("codex-synthetic-token", json.dumps(result))

    def test_a_check_with_less_than_two_seconds_is_skipped_and_saves_nothing(self) -> None:
        result = usage.fetch_codex(1)
        self.assertEqual(self.checks, [])
        self.assertNotIn("subscription", result)
        self.assertFalse(usage.subscription_cache_path("codex", self.ACCOUNT_ID).exists())

    def test_the_subscription_cache_follows_the_state_dir(self) -> None:
        state_dir = self.root / "custom-state"
        result = usage.fetch_codex(5, state_dir=state_dir)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False})
        cached = usage.subscription_cache_path("codex", self.ACCOUNT_ID, state_dir)
        self.assertEqual(cached.parent, state_dir / "subscriptions")
        self.assertTrue(cached.exists())
        self.assertFalse(usage.subscription_cache_path("codex", self.ACCOUNT_ID).exists())

    def test_a_cancelled_subscription_ends_at_its_cancellation_date(self) -> None:
        self.answer = codex_accounts_check(self.ACCOUNT_ID, will_renew=False, expires_at="2027-03-01T00:00:00Z",
                                           cancels_at="2027-02-01T00:00:00Z")
        result = usage.fetch_codex(5)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False, "endsAt": self.FEB_1})

    def test_an_expired_subscription_has_ended(self) -> None:
        self.answer = codex_accounts_check(self.ACCOUNT_ID, active=False, will_renew=False,
                                           expires_at="2026-12-01T00:00:00Z")
        result = usage.fetch_codex(5)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": True, "endsAt": 1796083200})

    def test_a_chatgpt_free_account_has_not_ended(self) -> None:
        self.answer = codex_accounts_check(self.ACCOUNT_ID, active=False, plan_type="free", subscribed=False)
        result = usage.fetch_codex(5)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False})

    def test_a_subscribed_chatgpt_free_account_has_not_ended(self) -> None:
        # The recorded shape keeps last_active_subscription on a Free account too, and has_active_subscription is
        # False there; only the plan type says it is Free, so that must win over the ended rule.
        self.answer = codex_accounts_check(self.ACCOUNT_ID, active=False, plan_type="free")
        result = usage.fetch_codex(5)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False})

    def test_a_missing_will_renew_gives_no_end_date(self) -> None:
        self.answer = codex_accounts_check(self.ACCOUNT_ID, will_renew=None, expires_at="2027-02-01T00:00:00Z")
        result = usage.fetch_codex(5)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False})

    def test_the_recorded_renewing_answer_has_no_end_date(self) -> None:
        self.answer = recorded_accounts_check("renewing")
        result = usage.fetch_codex(5)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False})

    def test_the_recorded_cancelled_answer_ends_at_its_cancellation_date(self) -> None:
        self.answer = recorded_accounts_check("cancelled")
        result = usage.fetch_codex(5)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False, "endsAt": self.FEB_1})

    def test_the_recorded_expired_answer_has_ended(self) -> None:
        self.answer = recorded_accounts_check("expired")
        result = usage.fetch_codex(5)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": True, "endsAt": 1796083200})

    def test_the_recorded_chatgpt_free_answer_has_not_ended(self) -> None:
        self.answer = recorded_accounts_check("free")
        result = usage.fetch_codex(5)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False})

    def test_an_answer_without_the_account_keeps_the_last_subscription(self) -> None:
        self.answer = codex_accounts_check(self.ACCOUNT_ID, will_renew=False, expires_at="2027-03-01T00:00:00Z",
                                           cancels_at="2027-02-01T00:00:00Z")
        usage.fetch_codex(5)
        self.now += 6 * 3600
        self.answer = {"accounts": {}}
        result = usage.fetch_codex(5)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False, "endsAt": self.FEB_1})

    def test_an_answer_without_an_entitlement_keeps_the_last_subscription(self) -> None:
        self.answer = codex_accounts_check(self.ACCOUNT_ID, will_renew=False, expires_at="2027-03-01T00:00:00Z",
                                           cancels_at="2027-02-01T00:00:00Z")
        usage.fetch_codex(5)
        self.now += 6 * 3600
        self.answer = {"accounts": {self.ACCOUNT_ID: {"last_active_subscription": {"will_renew": False}}}}
        result = usage.fetch_codex(5)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False, "endsAt": self.FEB_1})

    def test_a_failed_check_keeps_the_last_subscription(self) -> None:
        self.answer = codex_accounts_check(self.ACCOUNT_ID, will_renew=False, expires_at="2027-03-01T00:00:00Z",
                                           cancels_at="2027-02-01T00:00:00Z")
        usage.fetch_codex(5)
        self.now += 6 * 3600
        self.failure = usage.ProviderFailure("http", "accounts check is down", 500)
        result = usage.fetch_codex(5)
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["subscription"], {"source": "provider", "ended": False, "endsAt": self.FEB_1})
        self.assertEqual(len(self.checks), 2)

    def test_the_accounts_check_runs_at_most_once_every_six_hours(self) -> None:
        usage.fetch_codex(5)
        self.now += 6 * 3600 - 1
        usage.fetch_codex(5)
        self.assertEqual(len(self.checks), 1)
        self.now += 1
        usage.fetch_codex(5)
        self.assertEqual(len(self.checks), 2)


class ExtraKeyTests(AccountsTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.keys = self.root / "keys"
        self.keys.mkdir()
        self.calls: list[str] = []

    def fake_deepseek(self, url: str, headers: dict, timeout: float, body: dict | None = None) -> dict:
        token = headers["Authorization"].removeprefix("Bearer ")
        self.calls.append(token)
        return {"balance_infos": [{"currency": "USD", "total_balance": DEEPSEEK_BALANCES[token]}]}

    def key_file(self, name: str, text: str) -> Path:
        return write_private(self.keys / name, text)

    def test_an_extra_key_is_read_from_its_own_file_and_never_the_environment(self) -> None:
        extra = self.key_file("extra.key", "file-key")
        with mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "env-key"}), \
                mock.patch.object(usage, "http_json", side_effect=self.fake_deepseek):
            result = usage.collect_providers(["deepseek"], 5,
                                             extra_keys={"deepseek": [("k-0123abcd", extra)]})[0]
        self.assertEqual(sorted(self.calls), ["env-key", "file-key"])
        accounts = result["accounts"]
        self.assertEqual([account["accountId"] for account in accounts], ["primary", "k-0123abcd"])
        self.assertEqual([account["primary"] for account in accounts], [True, False])
        self.assertEqual([account["active"] for account in accounts], [True, False])
        self.assertEqual((result["accountId"], result["accountCount"]), ("primary", 2))
        self.assertEqual(result["credits"], accounts[0]["credits"])
        self.assertEqual(result["credits"]["remaining"], 2.0)
        self.assertEqual(accounts[1]["credits"]["remaining"], 1.0)
        self.assertNotIn("file-key", json.dumps(result))
        self.assertNotIn("env-key", json.dumps(result))

    def test_without_a_primary_key_the_first_working_extra_key_is_the_summary(self) -> None:
        second = self.key_file("second.key", "second-key")
        with mock.patch.object(usage, "http_json", side_effect=self.fake_deepseek):
            result = usage.collect_providers(["deepseek"], 5, extra_keys={"deepseek": [
                ("k-00000001", self.keys / "missing.key"),
                ("k-00000002", second),
            ]})[0]
        self.assertEqual([account["accountId"] for account in result["accounts"]], ["k-00000001", "k-00000002"])
        self.assertEqual([account["active"] for account in result["accounts"]], [False, True])
        self.assertEqual((result["accountId"], result["accountCount"]), ("k-00000002", 2))
        self.assertEqual(result["status"], "ok")
        self.assertEqual(self.calls, ["second-key"])

    def test_a_primary_key_file_that_cannot_be_read_stays_the_summary(self) -> None:
        unreadable = self.keys / "primary.key"
        unreadable.write_text("primary-key")
        unreadable.chmod(0o644)
        extra = self.key_file("extra.key", "file-key")
        with mock.patch.object(usage, "http_json", side_effect=self.fake_deepseek):
            result = usage.collect_providers(["deepseek"], 5, key_files={"deepseek": unreadable},
                                             extra_keys={"deepseek": [("k-0123abcd", extra)]})[0]
        self.assertEqual(result["accountId"], "primary")
        self.assertTrue(result["accounts"][0]["active"])
        self.assertEqual(result["errorKind"], "config")
        self.assertEqual(self.calls, ["file-key"])

    def test_the_command_line_reads_each_extra_key_as_its_own_account(self) -> None:
        extra = self.key_file("extra.key", "file-key")
        (self.root / "history").mkdir()
        output = io.StringIO()
        with mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "env-key"}), \
                mock.patch.object(usage, "http_json", side_effect=self.fake_deepseek), \
                contextlib.redirect_stdout(output):
            code = usage.main(["--providers", "deepseek", "--state-dir", str(self.root / "history"),
                               "--extra-key", f"deepseek=k-0123abcd={extra}"])
        self.assertEqual(code, 0)
        provider = json.loads(output.getvalue())["providers"][0]
        self.assertEqual([account["accountId"] for account in provider["accounts"]], ["primary", "k-0123abcd"])
        self.assertEqual(provider["accountId"], "primary")
        self.assertEqual(sorted(self.calls), ["env-key", "file-key"])


class ParseExtraKeysTests(unittest.TestCase):
    def test_valid_triples_are_grouped_by_provider(self) -> None:
        parsed = usage.parse_extra_keys([
            "deepseek=k-0123abcd=/keys/one=two",
            "DeepSeek=k-89abcdef=/keys/three",
            "openrouter=k-00000001=~/keys/router.key",
        ])
        self.assertEqual(parsed, {
            "deepseek": [("k-0123abcd", Path("/keys/one=two")), ("k-89abcdef", Path("/keys/three"))],
            "openrouter": [("k-00000001", Path("~/keys/router.key").expanduser())],
        })

    def test_malformed_unknown_and_repeated_entries_are_ignored(self) -> None:
        self.assertEqual(usage.parse_extra_keys([]), {})
        parsed = usage.parse_extra_keys([
            "deepseek=k-0123abcd=/keys/first",
            "deepseek=k-0123abcd=/keys/second",  # The KEYID is already taken for deepseek.
            "deepseek=K-0123ABCD=/keys/upper",  # Key IDs are lower-case hex.
            "deepseek=k-0123abc=/keys/short",  # Key IDs have exactly eight hex digits.
            "deepseek=k-0123abcd=",  # No path.
            "deepseek=k-0123abcd",  # No path separator.
            "claude=k-0123abcd=/keys/claude",  # Not an API-key provider.
            "nope=k-0123abcd=/keys/nope",  # Unknown provider.
            "",
        ])
        self.assertEqual(parsed, {"deepseek": [("k-0123abcd", Path("/keys/first"))]})


class ReadConcurrentlyTests(unittest.TestCase):
    def test_a_failing_login_keeps_its_own_error_and_the_others_still_read(self) -> None:
        def good(timeout: float) -> dict:
            return {"status": "ok"}

        def broken(timeout: float) -> dict:
            raise ValueError("secret-detail")

        def expired(timeout: float) -> dict:
            raise usage.ProviderFailure("expired", "Sign in again.")

        readings = usage.read_concurrently("claude", [good, broken, expired], 5)
        self.assertEqual([reading.get("errorKind") for reading in readings], [None, "internal", "expired"])
        self.assertEqual(readings[0]["status"], "ok")
        self.assertNotIn("secret-detail", json.dumps(readings))


if __name__ == "__main__":
    unittest.main()
