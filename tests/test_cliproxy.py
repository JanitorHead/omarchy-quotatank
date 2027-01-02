from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from test_backend import BACKEND, fixture, usage


class CliProxyTests(unittest.TestCase):
    def test_antigravity_model_groups_keep_unknown_separate_from_exhausted(self):
        windows = usage.parse_antigravity_usage({"groups": [{"displayName": "Gemini", "buckets": [
            {"window": "Weekly", "remainingFraction": 0.75, "resetTime": "2030-01-01T00:00:00Z"},
            {"window": "Daily", "remainingFraction": 0}, {"window": "Unknown"}]}]})
        self.assertEqual([row["remaining"] for row in windows], [75, 0, None])
        self.assertEqual(windows[0]["resetsAt"], 1893456000)
        self.assertEqual(windows[2]["used"], None)
        client = mock.Mock()
        client.usage.return_value = {"groups": []}
        row = usage.fetch_cliproxy_account("antigravity", {"auth_index": "a", "project_id": "project"}, client, 2)
        self.assertEqual(row["status"], "ok")
        self.assertEqual(client.usage.call_args.kwargs["data"], {"project": "project"})
        missing = usage.fetch_cliproxy_account("antigravity", {"auth_index": "a"}, client, 2)
        self.assertEqual(missing["status"], "error")
        self.assertIn("project ID", missing["message"])

    def test_found_names_the_providers_a_proxy_reads_limits_for_that_have_a_working_account(self):
        entries = [{"provider": "new-provider", "auth_index": "a"},
                   {"provider": "antigravity", "auth_index": "b", "disabled": True},
                   {"provider": "Kimi", "auth_index": "c"},
                   {"provider": "claude", "auth_index": "d"}]
        with mock.patch.object(usage, "read_cliproxy_key", return_value="key"), \
                mock.patch.object(usage.CliProxyClient, "auth_files", return_value=entries), \
                mock.patch.object(usage.CliProxyClient, "usage") as upstream:
            rows, found, _aliases = usage.collect_cliproxy([], 1, "https://proxy.test", Path("key"))
        self.assertEqual((rows, found), ([], ["kimi"]), "nothing is read for a provider that is not monitored")
        upstream.assert_not_called()

    def claude_entry(self, observed_at, shared, models=None, **extra):
        def observation(at, limits):
            return {"observed_at": at, "signals": {f"Anthropic-Ratelimit-Unified-{key}": value for key, value in limits.items()}}
        return {"provider": "claude", "auth_index": "a", "email": "me@example.invalid", "rate_limit_tier": "default_claude_max_20x",
                "organization_type": "claude_max", "quota": observation(observed_at, shared),
                "model_quotas": {name: observation(*value) for name, value in (models or {}).items()}, **extra}

    def read_claude(self, *entries, now=1900000000):
        """The proxy's Claude result, read without any request beyond the account list."""
        with mock.patch.object(usage, "read_cliproxy_key", return_value="key"), \
                mock.patch.object(usage.time, "time", return_value=now), \
                mock.patch.object(usage.CliProxyClient, "auth_files", return_value=list(entries)), \
                mock.patch.object(usage.CliProxyClient, "request") as request:
            rows, _found, _aliases = usage.collect_cliproxy(["claude"], 5, "https://proxy.test", Path("key"))
        request.assert_not_called()
        return rows[0] if rows else None

    def test_claude_limits_are_the_ones_the_proxy_saw_and_cause_no_request(self):
        entry = self.claude_entry("2030-03-17T18:45:20.293873975+01:00", {
            "5h-Utilization": "0.25", "5h-Reset": "1900010000", "7d-Utilization": "0.69", "7d-Reset": "1900300000"}, {
            "claude-fable-5-2": ("2030-03-17T17:00:00Z", {"7d-Utilization": "0.5", "7d-Reset": "1900300000",
                                                          "7d_oi-Utilization": "0.06", "7d_oi-Reset": "1900300000"}),
            "claude-fable-5-1": ("2030-03-16T17:00:00Z", {"7d_oi-Utilization": "0.01", "7d_oi-Reset": "1900300000"})})
        for extra in ({}, {"supports_quota": True, "quota_plugin_id": "claude-quota"}):
            with self.subTest(extra=extra):
                row = self.read_claude({**entry, **extra})
                self.assertEqual([(window["id"], window["label"], window["used"], window["resetsAt"]) for window in row["windows"]],
                                 [("session", "5-hour limit", 25, 1900010000), ("weekly", "Weekly limit", 69, 1900300000),
                                  ("fable-weekly", "Fable weekly", 6, 1900300000)], "the newest figure of each limit")
                self.assertEqual((row["status"], row["plan"], row["account"], row["source"], row.get("stale")),
                                 ("ok", "Claude Max 20x", "me@example.invalid", usage.CLAUDE_PROXY_SOURCE, None))
                self.assertEqual(row["subscription"], {"source": "provider", "ended": False})

    def test_a_claude_account_without_a_5_hour_limit_shows_none(self):
        row = self.read_claude(self.claude_entry("2030-03-17T17:45:00Z", {"7d-Utilization": "0.72", "7d-Reset": "1900300000"}))
        self.assertEqual([(window["id"], window["used"]) for window in row["windows"]], [("weekly", 72)])
        self.assertEqual((row["status"], row["notice"]), ("ok", ""))

    def test_only_the_newest_claude_response_says_which_limits_the_account_has(self):
        weekly = {"7d-Utilization": "0.2", "7d-Reset": "1900300000"}
        before = {**weekly, "5h-Utilization": "0.9", "5h-Reset": "1900010000"}
        fable = {"7d_oi-Utilization": "0.06", "7d_oi-Reset": "1900300000"}
        for seen_at, ids in (("2030-03-17T10:00:00Z", ["weekly", "fable-weekly"]), ("2030-03-16T10:00:00Z", ["weekly"])):
            row = self.read_claude(self.claude_entry("2030-03-17T17:45:00Z", weekly, {"old": (seen_at, {**before, **fable})}))
            self.assertEqual([window["id"] for window in row["windows"]], ids, "an old Fable figure does not pass for a current one")

    def test_a_claude_plan_comes_from_the_tier_or_the_account_type(self):
        for tier, kind, plan in (("default_claude_max_5x", "claude_max", "Claude Max 5x"), ("default_claude_ai", "claude_pro", "Claude Pro"),
                                 ("", "claude_team", "Claude Team"), ("default_claude_max_5x", "claude_team", "Claude Team"),
                                 ("", "claude_max", "Claude Max"), ("default_claude_max_5x", None, "Claude Max 5x"), (None, None, "")):
            entry = {**self.claude_entry("2030-03-17T17:45:00Z", {}), "rate_limit_tier": tier, "organization_type": kind}
            self.assertEqual(self.read_claude(entry)["plan"], plan)

    def test_a_claude_account_without_stored_limits_causes_no_request_either(self):
        plugin = {"supports_quota": True, "quota_plugin_id": "claude-quota"}
        for entry in ({"provider": "claude"}, {"provider": "claude", **plugin}, {"provider": "claude", "quota": None, **plugin}):
            self.assertIsNone(self.read_claude(entry), "a proxy that lists no limits has none to show")
        for quota in ({"signals": {}}, {"observed_at": "soon", "signals": {"Anthropic-Ratelimit-Unified-7d-Utilization": "0.5"}},
                      {"observed_at": "2030-03-17T17:00:00Z", "signals": {"Anthropic-Ratelimit-Unified-7d-Utilization": "nan",
                                                                         "Anthropic-Ratelimit-Unified-5h-Utilization": "0.5"}},
                      {"observed_at": "2030-03-17T17:00:00Z", "signals": "none"}):
            with self.subTest(quota=quota):
                row = self.read_claude({"provider": "claude", "quota": quota, "model_quotas": ["odd"], **plugin})
                self.assertEqual((row["status"], row["windows"]), ("ok", []))
                self.assertIn("No Claude request through the proxy", row["notice"])

    def test_a_claude_account_the_proxy_has_not_used_for_half_an_hour_is_idle(self):
        limits = {"5h-Utilization": "0.9", "5h-Reset": "1899999999", "7d-Utilization": "0.4", "7d-Reset": "1900300000"}
        for seen_at, stale in (("2030-03-17T17:20:00Z", None), ("2030-03-17T17:10:00Z", True)):
            with self.subTest(seen_at=seen_at):
                row = self.read_claude(self.claude_entry(seen_at, limits))
                self.assertEqual((row.get("stale"), row.get("errorKind"), row["fetchedAt"]),
                                 (stale, "proxy_idle" if stale else "", seen_at.replace("Z", "+00:00")))
                self.assertEqual([(window["used"], window["resetsAt"]) for window in row["windows"]], [(0, None), (40, 1900300000)],
                                 "a limit whose reset passed starts again")

    def test_a_used_claude_account_leads_an_idle_and_an_unused_one(self):
        def entry(index, seen_at, used):
            return {**self.claude_entry(seen_at, {"7d-Utilization": used, "7d-Reset": "1900300000"}), "auth_index": index}
        unused = {"provider": "claude", "auth_index": "c", "quota": {"signals": {}}}
        idle, used = entry("a", "2030-03-17T10:00:00Z", "0.1"), entry("b", "2030-03-17T17:45:00Z", "0.8")
        for entries, leads in (((idle, used, unused), 80), ((unused, idle), 10)):
            self.assertEqual(self.read_claude(*entries)["windows"][0]["used"], leads)

    def test_a_sign_in_the_proxy_cannot_renew_is_read_while_it_works(self):
        client = mock.Mock()
        client.usage.return_value = fixture("cliproxy-codex-usage.json")
        entry = {"provider": "codex", "auth_index": "a", "chatgpt_account_id": "account",
                 "requires_sign_in": True, "renewal_state": "sign_in_required"}
        row = usage.fetch_cliproxy_account("codex", entry, client, 2)
        self.assertEqual((row["status"], row.get("stale"), row["credits"]["resetCreditsAvailable"]), ("ok", None, 2))
        client.usage.side_effect = usage.ProviderFailure("expired", "The managed sign-in was rejected.")
        self.assertEqual(usage.fetch_cliproxy_account("codex", entry, client, 2)["errorKind"], "expired")

    def test_a_signed_out_account_past_the_deadline_still_says_so(self):
        quota = {"observed_at": "2030-03-17T17:00:00Z", "signals": self.codex_signals()}
        entry = {"provider": "codex", "auth_index": "a", "renewal_state": "expired_sign_in_required", "quota": quota}
        with mock.patch.object(usage.time, "time", return_value=1900000000):
            row = usage.fetch_cliproxy_account("codex", entry, mock.Mock(), 0)
        self.assertEqual((row["status"], row["errorKind"]), ("error", "expired"))

    def test_an_account_signed_out_of_the_proxy_shows_no_limits_and_causes_no_request(self):
        for provider_id in usage.CLIPROXY_QUOTA_PROVIDERS:
            with self.subTest(provider=provider_id):
                client = mock.Mock()
                entry = {"provider": provider_id, "auth_index": "a", "chatgpt_account_id": "account", "requires_sign_in": True,
                         "renewal_state": "expired_sign_in_required",
                         "quota": {"observed_at": "2030-03-17T17:00:00Z", "signals": self.codex_signals()}}
                row = usage.fetch_cliproxy_account(provider_id, entry, client, 2)
                self.assertEqual((row["status"], row["errorKind"], row["windows"]), ("error", "expired", []))
                self.assertEqual(client.mock_calls, [])

    def read_plugin(self, answer, provider="opencode-go"):
        entry = {"provider": provider, "auth_index": "a b", "supports_quota": True, "quota_plugin_id": "go/plugin", "quota": {"signals": {}}}
        client = mock.Mock()
        client.request.return_value = answer
        row = usage.fetch_cliproxy_account(usage.proxy_provider_id(entry), entry, client, 2)
        self.assertEqual([call.args[0] for call in client.request.call_args_list], ["plugins/go%2Fplugin/quota?auth_index=a+b"])
        client.usage.assert_not_called()
        return row

    def test_any_account_with_a_quota_plugin_is_read_through_the_proxys_quota_endpoint(self):
        row = self.read_plugin({"subscription": {"plan": "Go"}, "groups": [{"displayName": "OpenCode Go", "buckets": [
            {"window": "rolling", "remainingFraction": 0.75, "resetTime": "2030-01-01T00:00:00Z"},
            {"window": "weekly", "remaining_fraction": 0, "reset_time": "2030-01-02T00:00:00Z"},
            {"window": "on_demand", "remainingFraction": 1}]}]})
        self.assertEqual((row["id"], row["status"], row["plan"]), ("opencode", "ok", "Go"))
        self.assertEqual([(window["id"], window["label"], window["used"], window["resetsAt"], window["windowSeconds"]) for window in row["windows"]],
                         [("session", "5-hour limit", 25, 1893456000, usage.FIVE_HOURS),
                          ("weekly", "Weekly limit", 100, 1893542400, usage.SEVEN_DAYS), ("on-demand", "On demand", 0, None, None)])

    def test_quota_plugin_groups_keep_their_limits_apart(self):
        bucket = {"window": "weekly", "remainingFraction": 0.5}
        row = self.read_plugin({"groups": [{"displayName": "Pro", "buckets": [bucket, bucket]}, {"displayName": "Flash", "buckets": [bucket]}]},
                               provider="gemini-cli")
        self.assertEqual([(window["id"], window["label"]) for window in row["windows"]],
                         [("pro-weekly", "Pro · Weekly limit"), ("pro-weekly-2", "Pro · Weekly limit"), ("flash-weekly", "Flash · Weekly limit")])

    def test_a_quota_plugin_answer_without_usable_limits_shows_none(self):
        for answer in ({}, {"groups": "odd"}, {"groups": [None, {"buckets": [7, {"window": "weekly"}, {"window": "weekly", "remainingFraction": 7},
                                                                              {"window": "weekly", "remainingFraction": "nan"}]}]}):
            with self.subTest(answer=answer):
                row = self.read_plugin(answer)
                self.assertEqual((row["status"], row["windows"]), ("ok", []))
                self.assertIn("no subscription limits", row["notice"])
        self.assertEqual(self.read_plugin([])["errorKind"], "malformed")

    def test_a_quota_plugin_answer_with_more_limits_than_shown_says_so(self):
        row = self.read_plugin({"groups": [{"displayName": f"Model {index}", "buckets": [{"window": "weekly", "remainingFraction": 1}]}
                                           for index in range(20)]})
        self.assertEqual(row["notice"], "Only the first 16 of this account's 20 limits are shown.")

    def test_accounts_with_a_lookup_use_it_even_with_a_quota_plugin(self):
        for provider, answer in (("codex", fixture("cliproxy-codex-usage.json")), ("kimi", {"usage": {"used": 1, "limit": 4}}),
                                 ("antigravity", {"groups": [{"displayName": "Gemini", "buckets": [
                                     {"bucketId": "g", "window": "weekly", "remainingFraction": 0.5}]}]})):
            with self.subTest(provider=provider):
                client = mock.Mock()
                client.usage.return_value = answer
                entry = {"provider": provider, "auth_index": "a", "chatgpt_account_id": "account", "project_id": "project",
                         "supports_quota": True, "quota_plugin_id": "p",
                         "quota": {"observed_at": "2030-03-17T17:00:00Z", "signals": self.codex_signals()}}
                row = usage.fetch_cliproxy_account(provider, entry, client, 2)
                client.request.assert_not_called()
                client.usage.assert_called_once()
                self.assertEqual((row["status"], row.get("stale"), bool(row["windows"])), ("ok", None, True))

    def test_kimi_ai_accounts_are_looked_up_at_their_own_host(self):
        for provider, host in (("kimi", "api.kimi.com"), ("kimi-ai", "api.kimi.ai")):
            client = mock.Mock()
            client.usage.return_value = {"usage": {"used": 1, "limit": 4}}
            entry = {"provider": provider, "auth_index": "a"}
            row = usage.fetch_cliproxy_account(usage.proxy_provider_id(entry), entry, client, 2)
            self.assertEqual((row["id"], row["windows"][0]["used"]), ("kimi", 25))
            self.assertEqual(client.usage.call_args.args[1], f"https://{host}/coding/v1/usages")

    def test_a_proxy_adds_every_provider_quotatank_knows_that_has_a_quota_plugin(self):
        plugin = {"supports_quota": True, "quota_plugin_id": "p"}
        entries = [{"provider": "opencode-go", "auth_index": "a", **plugin}, {"provider": "xai", "auth_index": "b", **plugin},
                   {"provider": "gemini-cli", "auth_index": "c"}, {"provider": "unheard-of", "auth_index": "d", **plugin}]
        with mock.patch.object(usage, "read_cliproxy_key", return_value="key"), \
                mock.patch.object(usage.CliProxyClient, "auth_files", return_value=entries), \
                mock.patch.object(usage.CliProxyClient, "request", return_value={"groups": []}):
            rows, found, _aliases = usage.collect_cliproxy(["opencode", "gemini", "grok"], 1, "https://proxy.test", Path("key"))
        self.assertEqual(([row["id"] for row in rows], found), (["opencode", "grok"], ["grok", "opencode"]))

    def test_a_kimi_ai_account_is_read_beside_the_kimi_com_one_with_its_email(self):
        entries = [{"provider": name, "auth_index": name, "email": "me@example.com"} for name in ("kimi", "kimi-ai")]
        with mock.patch.object(usage, "read_cliproxy_key", return_value="key"), \
                mock.patch.object(usage.CliProxyClient, "auth_files", return_value=entries), \
                mock.patch.object(usage.CliProxyClient, "usage", return_value={"usage": {"used": 1, "limit": 4}}) as lookup:
            rows, _found, aliases = usage.collect_cliproxy(["kimi"], 1, "https://proxy.test", Path("key"), {"kimi": {"me@example.com"}})
        self.assertEqual([call.args[1] for call in lookup.call_args_list], ["https://api.kimi.ai/coding/v1/usages"])
        self.assertEqual(len(aliases), 1)
        native = dict(usage.base_provider("kimi"), account="me@example.com")
        theirs = dict(rows[0]["accounts"][0], account="me@example.com")
        self.assertFalse(usage.same_proxy_account(native, theirs))
        self.assertTrue(usage.same_proxy_account(native, dict(native)))
        # A local Kimi Code signed in at kimi.ai (KIMI_CODE_BASE_URL) is that account.
        local = dict(native, status="ok", site="kimi.ai")
        self.assertTrue(usage.same_proxy_account(local, theirs))
        self.assertEqual(usage.healthy_accounts([local]), {"kimi": {"me@example.com kimi.ai"}})

    def test_an_account_named_by_email_only_on_the_proxy_is_matched_by_its_limits(self):
        def reading(account, resets_at):
            return dict(usage.base_provider("opencode"), account=account, windows=[usage.make_window("weekly", "Weekly limit", 20, resets_at, 604800)])
        self.assertTrue(usage.same_proxy_account(reading("", 1900000123), reading("me@example.com", 1900000123)))
        self.assertFalse(usage.same_proxy_account(reading("", 1900000123), reading("me@example.com", 1900007777)))

    def test_claude_accounts_an_older_version_saved_from_the_proxy_are_not_shown(self):
        old = dict(usage.base_provider("claude"), source="CLIProxyAPI management API")
        seen = self.read_claude(self.claude_entry("2030-03-17T17:45:00Z", {"7d-Utilization": "0.4", "7d-Reset": "1900300000"}))
        for claude, ids in ((old, ["codex"]), (seen, ["claude", "codex"]), (None, ["codex"])):
            saved = {"providers": [*([claude] if claude else []), usage.base_provider("codex")], "detected": ["claude", "codex"]}
            answer = usage.proxy_answer(saved, ["claude", "codex"])
            self.assertEqual(([row["id"] for row in answer["providers"]], answer["detected"]), (ids, ["claude", "codex"]),
                             "the proxy still holds the account")

    def test_a_claude_sign_in_the_proxy_lost_is_expired_and_one_it_cannot_renew_is_read(self):
        limits = {"7d-Utilization": "0.4", "7d-Reset": "1900300000"}
        for state, status, kind in (("sign_in_required", "ok", ""), ("expired_sign_in_required", "error", "expired")):
            row = self.read_claude(self.claude_entry("2030-03-17T17:45:00Z", limits, requires_sign_in=True, renewal_state=state))
            self.assertEqual((row["status"], row["errorKind"], len(row["windows"])), (status, kind, 1 if status == "ok" else 0))

    def test_an_older_fable_figure_adds_no_history_sample(self):
        weekly, fable = {"7d-Utilization": "0.4", "7d-Reset": "1900300000"}, {"7d_oi-Utilization": "0.06", "7d_oi-Reset": "1900300000"}
        for at, series in (("2030-03-17T17:30:00Z", {"weekly", "fable-weekly"}), ("2030-03-17T10:00:00Z", {"weekly"})):
            with self.subTest(at=at), tempfile.TemporaryDirectory() as temporary:
                row = self.read_claude(self.claude_entry("2030-03-17T17:45:00Z", weekly, {"m": (at, fable)}))
                self.assertEqual(len(row["windows"]), 2)
                usage.update_and_attach_history([row], Path(temporary), 1900000000)
                self.assertEqual(set(json.loads((Path(temporary) / "history.json").read_text())["windows"]["claude"]), series)

    def test_claude_limits_need_no_time_left_since_they_need_no_request(self):
        entry = self.claude_entry("2030-03-17T17:45:00Z", {"7d-Utilization": "0.4", "7d-Reset": "1900300000"})
        with mock.patch.object(usage.time, "time", return_value=1900000000):
            row = usage.fetch_cliproxy_account("claude", entry, mock.Mock(), 0)
        self.assertEqual((row["status"], len(row["windows"])), ("ok", 1))

    def test_a_last_claude_response_without_usable_limits_does_not_hide_the_ones_seen_before(self):
        weekly = {"7d-Utilization": "0.4", "7d-Reset": "1900300000"}
        for last in ({}, {"7d-Status": "rejected"}, {"7d-Utilization": "nan", "7d-Reset": "1900300000"},
                     {"7d_oi-Utilization": "0.06", "7d_oi-Reset": "1900300000"}):
            with self.subTest(last=last):
                row = self.read_claude(self.claude_entry("2030-03-17T17:45:00Z", last, {"m": ("2030-03-17T17:40:00Z", weekly)}))
                self.assertEqual((row["windows"][0]["id"], row["windows"][0]["used"], row["fetchedAt"]),
                                 ("weekly", 40, "2030-03-17T17:40:00+00:00"))
        row = self.read_claude(self.claude_entry("2030-03-17T17:45:00Z", last))
        self.assertEqual([window["id"] for window in row["windows"]], ["fable-weekly"], "shown when the proxy saw no other")

    def test_what_the_proxy_saw_of_claude_is_not_replaced_by_an_older_saved_reading(self):
        now = 1900000000
        def seen(at, used):
            return self.read_claude(self.claude_entry(at, {"7d-Utilization": used, "7d-Reset": "1900300000"}))
        for at, stale in (("2030-03-17T17:45:00Z", None), ("2030-03-17T17:10:00Z", True)):
            with self.subTest(stale=stale), tempfile.TemporaryDirectory() as temporary:
                usage.update_and_attach_history([dict(seen("2030-03-17T17:40:00Z", "0.2"))], Path(temporary), now - 120)
                shown = seen(at, "0.4")
                usage.update_and_attach_history([shown], Path(temporary), now)
                self.assertEqual([(row["windows"][0]["used"], row.get("stale")) for row in (shown, *shown["accounts"])], [(40, stale)] * 2)

    def test_accounts_read_fine_elsewhere_are_not_queried_again(self):
        entries = [{"provider": "kimi", "auth_index": "a", "email": "Me@example.com"},
                   {"provider": "kimi", "auth_index": "b", "email": "other@example.com"}]
        asked = []
        with mock.patch.object(usage, "read_cliproxy_key", return_value="key"), \
                mock.patch.object(usage.CliProxyClient, "auth_files", return_value=entries), \
                mock.patch.object(usage, "fetch_cliproxy_account",
                                  side_effect=lambda _id, entry, *_: asked.append(entry["auth_index"]) or usage.base_provider("kimi")):
            rows, _found, aliases = usage.collect_cliproxy(["kimi"], 1, "https://proxy.test", Path("key"), {"kimi": {"me@example.com"}})
        self.assertEqual((asked, len(rows[0]["accounts"])), (["b"], 1))
        self.assertEqual([(alias["id"], alias["account"]) for alias in aliases], [("kimi", "Me@example.com")],
                         "the account not asked about is still named by its id on the proxy")

    def test_new_provider_history_survives_reload(self):
        with tempfile.TemporaryDirectory() as temporary:
            provider = usage.base_provider("antigravity")
            provider["windows"] = [usage.make_window("model", "Models", 25)]
            usage.update_and_attach_history([provider], Path(temporary), now=1900000000)
            loaded = usage.load_history(usage.history_path(Path(temporary)))
            self.assertEqual(loaded["providers"]["antigravity"], [[1900000000, 25]])

    def test_urls_accept_dashboard_management_and_reverse_proxy_prefix(self):
        for suffix in ("", "/", "/management.html", "/v0/management", "/v0/management/auth-files",
                       "/v8/management", "/v8/management/credentials"):
            self.assertEqual(usage.normalize_cliproxy_url("https://proxy.test/prefix" + suffix), "https://proxy.test/prefix")
        for address in ("file:///tmp/key", "https://user:secret@proxy.test", "https://proxy.test?key=secret",
                        "https://proxy.test#secret", "https://proxy.test:bad", "https://proxy.test/%2e%2e",
                        "https://proxy.test\n/secret", ""):
            with self.subTest(address=address), self.assertRaises(usage.ProviderFailure) as raised:
                usage.normalize_cliproxy_url(address)
            self.assertEqual(raised.exception.kind, "config")
            self.assertNotIn("secret", raised.exception.message)

    def test_key_file_is_private_bounded_and_regular(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "key"
            path.write_text("management-secret\n")
            path.chmod(0o600)
            self.assertEqual(usage.read_cliproxy_key(path), "management-secret")
            path.chmod(0o644)
            with self.assertRaises(usage.ProviderFailure):
                usage.read_cliproxy_key(path)
            path.chmod(0o600)
            link = Path(temporary) / "link"
            link.symlink_to(path)
            with self.assertRaises(usage.ProviderFailure):
                usage.read_cliproxy_key(link)
            fifo = Path(temporary) / "fifo"
            os.mkfifo(fifo, 0o600)
            with self.assertRaises(usage.ProviderFailure):
                usage.read_cliproxy_key(fifo)
            for raw in (b"", b"secret\nsecond", b"x" * 8193, b"\xff", b"secret\x7f"):
                path.write_bytes(raw)
                with self.assertRaises(usage.ProviderFailure):
                    usage.read_cliproxy_key(path)

    def test_xdg_key_location_and_override(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "/config", "CLIPROXY_API_KEY_FILE": ""}):
            self.assertEqual(usage.cliproxy_key_path(), Path("/config/omarchy/quotatank/cliproxy.key"))
            with mock.patch.dict(os.environ, {"CLIPROXY_API_KEY_FILE": "/private/proxy.key"}):
                self.assertEqual(usage.cliproxy_key_path(), Path("/private/proxy.key"))

    def test_codex_scoped_windows_credits_and_relative_resets(self):
        with mock.patch.object(usage.time, "time", return_value=1_900_000_000):
            windows, credits, plan = usage.parse_cliproxy_codex(fixture("cliproxy-codex-usage.json"))
        self.assertEqual(plan, "ChatGPT Pro")
        by_id = {row["id"]: row for row in windows}
        self.assertEqual(by_id["codex-primary"]["remaining"], 58)
        self.assertEqual(by_id["codex-secondary"]["windowSeconds"], usage.SEVEN_DAYS)
        self.assertEqual(by_id["additional-0-primary"]["used"], 0.5)
        self.assertEqual(by_id["additional-0-primary"]["resetsAt"], 1_900_000_600)
        self.assertEqual(credits["remaining"], 17.5)
        self.assertEqual(credits["resetCreditsAvailable"], 2)
        with self.assertRaises(usage.ProviderFailure):
            usage.parse_cliproxy_codex([])

    def read_codex(self, quota, models=None, now=1900000000, failure=None):
        """A Codex account whose lookup fails, with what the proxy saw of it."""
        client = mock.Mock()
        client.usage.side_effect = failure or usage.ProviderFailure("rate_limited", "Too many requests.", 429)
        entry = {"provider": "codex", "auth_index": "a", "chatgpt_account_id": "account", "email": "me@example.invalid",
                 "id_token": {"plan_type": "pro"}, "quota": quota, "model_quotas": models or {}}
        with mock.patch.object(usage.time, "time", return_value=now):
            row = usage.fetch_cliproxy_account("codex", entry, client, 2)
        client.usage.assert_called_once()
        return row

    def codex_signals(self, **extra):
        return {"X-Codex-Plan-Type": "plus", "X-Codex-Primary-Used-Percent": "42", "X-Codex-Primary-Window-Minutes": "300",
                "X-Codex-Primary-Reset-At": "1900010000", "X-Codex-Secondary-Used-Percent": "39",
                "X-Codex-Secondary-Window-Minutes": "10080", "X-Codex-Secondary-Reset-After-Seconds": "1000",
                "X-Codex-Primary-Over-Secondary-Limit-Percent": "0", "X-Codex-Credits-Has-Credits": "False",
                "X-Codex-Credits-Unlimited": "False", "X-Codex-Credits-Balance": "0E-10", **extra}

    def test_a_failed_codex_lookup_shows_the_limits_the_proxy_last_saw(self):
        seen = "2030-03-17T17:45:00.378624497Z"
        row = self.read_codex({"observed_at": seen, "signals": self.codex_signals()}, {
            "gpt-a": {"observed_at": "2030-03-17T17:00:00Z", "signals": {
                "X-Codex-Bengalfox-Limit-Name": "Spark", "X-Codex-Bengalfox-Primary-Used-Percent": "7",
                "X-Codex-Bengalfox-Primary-Window-Minutes": "300", "X-Codex-Bengalfox-Primary-Reset-At": "1900010000"}},
            "gpt-b": {"observed_at": "2030-03-16T17:00:00Z", "signals": {
                "X-Codex-Bengalfox-Limit-Name": "Spark", "X-Codex-Bengalfox-Primary-Used-Percent": "99"}}})
        windows = {window["label"]: window for window in row["windows"]}
        self.assertEqual({label: window["used"] for label, window in windows.items()},
                         {"5-hour limit": 42, "Weekly limit": 39, "Spark · 5-hour limit": 7})
        self.assertEqual(windows["5-hour limit"]["id"], "codex-primary")
        self.assertEqual(windows["Weekly limit"]["resetsAt"], 1899999900 + 1000, "counted from when the proxy saw it")
        self.assertEqual((row["status"], row["plan"], row["planType"]), ("ok", "ChatGPT Plus", "plus"))
        self.assertIs(row["credits"]["unlimited"], False)
        self.assertEqual(row["credits"]["remaining"], 0)
        self.assertIsNone(row["credits"]["resetCreditsAvailable"], "the headers name no banked resets")
        self.assertEqual((row["stale"], row["errorKind"], row["message"], row["httpStatus"], row["source"]),
                         (True, "rate_limited", "Too many requests.", 429, usage.CLIPROXY_SEEN_SOURCE))

    def test_a_codex_model_limit_seen_over_http_and_websocket_is_one_limit(self):
        def seen(at, part, used):
            return {"observed_at": at, "signals": {f"X-Codex-{part}-Limit-Name": "GPT Spark", f"X-Codex-{part}-Primary-Used-Percent": used,
                                                   f"X-Codex-{part}-Primary-Window-Minutes": "300"}}
        row = self.read_codex({"observed_at": "2030-03-17T17:45:00Z", "signals": self.codex_signals()},
                              {"a": seen("2030-03-17T17:00:00Z", "Bengalfox", "90"), "b": seen("2030-03-17T17:30:00Z", "Additional-Gpt-Spark", "7"),
                               "old": {"observed_at": "2030-03-10T17:00:00Z", "signals": {"X-Codex-Old-Primary-Used-Percent": "5"}}})
        self.assertEqual([(window["label"], window["used"]) for window in row["windows"] if not window["id"].startswith("codex-")],
                         [("GPT Spark · 5-hour limit", 7)], "the newest, and none from before the last day")

    def test_a_codex_limit_sent_as_zeros_is_no_limit(self):
        zeros = {f"X-Codex-Secondary-{name}": "0" for name in ("Used-Percent", "Window-Minutes", "Reset-After-Seconds")}
        row = self.read_codex({"observed_at": "2030-03-17T17:45:00Z", "signals": self.codex_signals(**zeros)})
        self.assertEqual([window["id"] for window in row["windows"]], ["codex-primary"])

    def test_codex_limits_the_proxy_saw_over_a_day_ago_do_not_hide_the_failure(self):
        row = self.read_codex({"observed_at": "2030-03-16T17:00:00Z", "signals": self.codex_signals()})
        self.assertEqual((row["status"], row["errorKind"], row["windows"]), ("error", "rate_limited", []))

    def test_codex_limits_the_proxy_saw_before_a_reset_read_unused(self):
        row = self.read_codex({"observed_at": "2030-03-17T10:00:00Z",
                               "signals": self.codex_signals(**{"X-Codex-Primary-Reset-At": "1899999999"})})
        self.assertEqual((row["fetchedAt"], row["readAt"]), ("2030-03-17T10:00:00+00:00",) * 2)
        self.assertEqual([(window["used"], window["remaining"], window["resetsAt"]) for window in row["windows"]
                          if window["id"] == "codex-primary"], [(0, 100, None)])

    def test_a_last_response_without_limits_does_not_hide_the_ones_seen_before(self):
        bare = {"observed_at": "2030-03-17T17:45:00Z", "signals": {"Retry-After": "30"}}
        row = self.read_codex(bare, {"gpt-a": {"observed_at": "2030-03-17T17:40:00Z", "signals": self.codex_signals()}})
        self.assertEqual((row["status"], row["readAt"]), ("ok", "2030-03-17T17:40:00+00:00"))
        self.assertEqual([window["used"] for window in row["windows"]], [42, 39])
        lengths = {name: value for name, value in self.codex_signals().items() if "Used" not in name}
        row = self.read_codex({"observed_at": "2030-03-17T17:45:00Z", "signals": lengths})
        self.assertEqual((row["status"], row["windows"]), ("error", []), "a length and a reset without a figure is no limit")

    def test_a_model_limit_is_shown_when_the_proxy_saw_no_other(self):
        row = self.read_codex({"observed_at": "2030-03-17T17:45:00Z", "signals": {
            "X-Codex-Bengalfox-Limit-Name": "Spark", "X-Codex-Bengalfox-Primary-Used-Percent": "70",
            "X-Codex-Bengalfox-Primary-Window-Minutes": "300"}})
        self.assertEqual([(window["label"], window["used"]) for window in row["windows"]], [("Spark · 5-hour limit", 70)])

    def test_a_failed_codex_lookup_stays_an_error_without_limits_the_proxy_saw(self):
        for quota in (None, "odd", {"signals": {}}, {"observed_at": "soon", "signals": self.codex_signals()},
                      {"observed_at": "2030-03-17T17:00:00Z", "signals": {"X-Codex-Plan-Type": "plus"}}):
            with self.subTest(quota=quota):
                row = self.read_codex(quota)
                self.assertEqual((row["status"], row["errorKind"], row["windows"]), ("error", "rate_limited", []))

    def test_an_expired_codex_sign_in_is_not_hidden_by_limits_the_proxy_saw(self):
        quota = {"observed_at": "2030-03-17T17:00:00Z", "signals": self.codex_signals()}
        for kind, status in (("expired", "error"), ("config", "error"), ("http", "ok"), ("malformed", "ok"), ("network", "ok")):
            with self.subTest(kind=kind):
                self.assertEqual(self.read_codex(quota, failure=usage.ProviderFailure(kind, "No."))["status"], status)

    def test_a_codex_account_past_the_deadline_shows_the_limits_the_proxy_saw(self):
        entry = {"provider": "codex", "auth_index": "a", "quota": {"observed_at": "2030-03-17T17:00:00Z", "signals": self.codex_signals()}}
        with mock.patch.object(usage, "read_cliproxy_key", return_value="key"), \
                mock.patch.object(usage.CliProxyClient, "auth_files", return_value=[entry]), \
                mock.patch.object(usage.time, "monotonic", side_effect=[0, 2]):
            row = usage.collect_cliproxy(["codex"], 1, "https://proxy.test", Path("key"))[0][0]
        self.assertEqual((row["status"], row["stale"], row["errorKind"]), ("ok", True, "timeout"))

    def test_an_account_read_by_lookup_leads_one_that_shows_what_the_proxy_saw(self):
        quota = {"observed_at": "2030-03-17T17:00:00Z", "signals": self.codex_signals(**{"X-Codex-Primary-Used-Percent": "1",
                                                                                         "X-Codex-Secondary-Used-Percent": "1"})}
        entries = [{"provider": "codex", "auth_index": index, "chatgpt_account_id": "account", "quota": quota} for index in ("a", "b")]
        failure = usage.ProviderFailure("http", "No.", 500)
        for fails, leads, available in (("a", "b", 1), ("ab", "a", 0)):
            def lookup(_client, entry, *_args, **_options):
                if entry["auth_index"] in fails:
                    raise failure
                return fixture("cliproxy-codex-usage.json")
            with self.subTest(fails=fails), mock.patch.object(usage, "read_cliproxy_key", return_value="key"), \
                    mock.patch.object(usage.CliProxyClient, "auth_files", return_value=entries), \
                    mock.patch.object(usage.CliProxyClient, "usage", lookup):
                row = usage.collect_cliproxy(["codex"], 5, "https://proxy.test", Path("key"))[0][0]
                lead = usage.cliproxy_account_record("codex", {"auth_index": leads})["accountId"]
                self.assertEqual((row["accountId"], row["availableCount"], row["accountCount"]), (lead, available, 2))

    def test_the_newer_of_the_saved_reading_and_the_limits_the_proxy_saw_is_shown(self):
        now = 1900000000
        entry = {"provider": "codex", "auth_index": "a", "chatgpt_account_id": "account", "email": "me@example.invalid"}
        client = mock.Mock()
        payload = fixture("cliproxy-codex-usage.json")
        payload["rate_limit"]["primary_window"]["reset_at"] = now + 3600
        client.usage.return_value = payload
        good = usage.fetch_cliproxy_account("codex", entry, client, 2)
        signals = self.codex_signals(**{"X-Codex-Primary-Used-Percent": "77"})
        for seen, minutes, used, resets in (("2030-03-17T17:30:00Z", 5, 42, 2), ("2030-03-17T17:45:30Z", 5, 77, None)):
            with self.subTest(seen=seen), tempfile.TemporaryDirectory() as temporary:
                failed = self.read_codex({"observed_at": seen, "signals": signals}, now=now)
                failed["accountId"] = good["accountId"]
                saved, shown = ([dict(row, accounts=[dict(row)])] for row in (good, failed))
                usage.update_and_attach_history(saved, Path(temporary), now - minutes * 60)
                usage.update_and_attach_history(shown, Path(temporary), now)
                def session(row):
                    return next(window["used"] for window in row["windows"] if window["id"] == "codex-primary")
                for row in (shown[0], shown[0]["accounts"][0]):
                    self.assertEqual((session(row), row["credits"]["resetCreditsAvailable"], row["stale"], row["errorKind"]),
                                     (used, resets, True, "rate_limited"))
                kept = json.loads((Path(temporary) / "readings.json").read_text())["readings"]
                self.assertEqual(session(kept["codex"]["reading"]), 42, "the fallback is not saved as a good reading")

    def test_a_newer_saved_reading_wins_whatever_the_lookup_failed_with(self):
        now = 1900000000
        saved = dict(usage.base_provider("codex"), accountId="a", windows=[usage.make_window("codex-primary", "5-hour limit", 80, None, 1)])
        for kind, code in (("malformed", None), ("http", 404), ("http", 503)):
            with self.subTest(kind=kind, code=code), tempfile.TemporaryDirectory() as temporary:
                failed = self.read_codex({"observed_at": "2030-03-17T12:00:00Z", "signals": self.codex_signals()},
                                         failure=usage.ProviderFailure(kind, "No.", code))
                failed["accountId"] = "a"
                usage.update_and_attach_history([dict(saved, accounts=[dict(saved)])], Path(temporary), now - 300)
                shown = [dict(failed, accounts=[dict(failed)])]
                usage.update_and_attach_history(shown, Path(temporary), now)
                self.assertEqual([row["windows"][0]["used"] for row in (shown[0], *shown[0]["accounts"])], [80, 80])

    def test_codex_banked_resets_are_per_account_and_work_without_paid_credits(self):
        client = mock.Mock()
        for count in (0, 1, 3):
            payload = fixture("cliproxy-codex-usage.json")
            payload.pop("credits")
            payload["rate_limit_reset_credits"] = {"available_count": count, "applicable_available_count": 0}
            client.usage.return_value = payload
            row = usage.fetch_cliproxy_account("codex", {"auth_index": str(count), "chatgpt_account_id": "account"}, client, 2)
            self.assertEqual(row["status"], "ok")
            self.assertEqual(row["credits"]["resetCreditsAvailable"], count)
            self.assertIsNone(row["credits"]["remaining"])

    def test_codex_missing_or_invalid_banked_resets_are_unknown(self):
        for reset_credits in (None, {}, {"applicable_available_count": 1},
                              *({"available_count": count} for count in (None, True, -1, 1.5, "bad"))):
            with self.subTest(reset_credits=reset_credits):
                payload = fixture("cliproxy-codex-usage.json")
                payload["rate_limit_reset_credits"] = reset_credits
                _, credits, _ = usage.parse_cliproxy_codex(payload)
                self.assertIsNone(credits["resetCreditsAvailable"])

    def test_management_errors_are_safe_and_bounded(self):
        # A client keeps the opener its first request builds, so each case gets its own client.
        client = lambda: usage.CliProxyClient("https://proxy.test", "private-key")
        cases = [
            (urllib.error.HTTPError("https://proxy.test", 401, "private-key", {}, None), "config"),
            (urllib.error.HTTPError("https://proxy.test", 403, "private-key", {}, None), "config"),
            (urllib.error.HTTPError("https://proxy.test", 429, "private-key", {}, None), "rate_limited"),
            (urllib.error.HTTPError("https://proxy.test", 500, "private-key", {}, None), "http"),
            (TimeoutError("private-key timed out"), "timeout"),
            (urllib.error.URLError("private-key"), "network"),
        ]
        for error, kind in cases:
            try:
                with mock.patch.object(usage.urllib.request, "build_opener") as opener:
                    opener.return_value.open.side_effect = error
                    with self.assertRaises(usage.ProviderFailure) as raised:
                        client().auth_files(1)
                self.assertEqual(raised.exception.kind, kind)
                self.assertNotIn("private-key", raised.exception.message)
            finally:
                if hasattr(error, "close"):
                    error.close()
        for raw in (b"bad-json", b"{}", b"x" * (usage.MAX_HTTP_RESPONSE_BYTES + 4096)):
            with mock.patch.object(usage.urllib.request, "build_opener") as opener:
                body = opener.return_value.open.return_value.__enter__.return_value = io.BytesIO(raw)
                with self.assertRaises(usage.ProviderFailure) as raised:
                    client().auth_files(1)
                self.assertEqual(raised.exception.kind, "malformed")
                self.assertLessEqual(body.tell(), usage.MAX_HTTP_RESPONSE_BYTES + 1)

    def test_upstream_errors_and_malformed_envelopes(self):
        client = usage.CliProxyClient("https://proxy.test", "private-key")
        for envelope, kind in (({"status_code": 401}, "expired"), ({"statusCode": 429}, "rate_limited"),
                               ({"status_code": 502}, "http"), ({"body": "{}"}, "malformed"),
                               ({"status_code": 200, "body": "secret"}, "malformed"), ([], "malformed")):
            with mock.patch.object(client, "request", return_value=envelope):
                with self.assertRaises(usage.ProviderFailure) as raised:
                    client.usage({"auth_index": "index"}, "https://usage.test", {}, 1)
                self.assertEqual(raised.exception.kind, kind)
                self.assertNotIn("secret", raised.exception.message)

    def test_a_summary_follows_its_accounts_saved_reading_when_another_account_led_before(self):
        now = int(usage.time.time())
        def account(name, used, **extra):
            return dict(usage.base_provider("codex"), accountId=name, windows=[usage.make_window("codex-primary", "Weekly limit", used, None, 1)], **extra)
        def seen(name, used):
            at = usage.datetime.fromtimestamp(now - 7200, usage.timezone.utc).isoformat()
            return account(name, used, stale=True, readAt=at, source=usage.CLIPROXY_SEEN_SOURCE, errorKind="rate_limited", message="No.")
        with tempfile.TemporaryDirectory() as temporary:
            rows = [account("a", 10), account("b", 80)]
            usage.update_and_attach_history([dict(rows[0], accounts=rows)], Path(temporary), now - 300)
            rows = [seen("a", 50), seen("b", 20)]
            summary = dict(rows[1], accounts=rows, accountCount=2, availableCount=0)
            usage.update_and_attach_history([summary], Path(temporary), now)
        self.assertEqual([row["windows"][0]["used"] for row in (summary, *summary["accounts"])], [80, 10, 80])
        self.assertEqual((summary["accountId"], summary["accountCount"], summary["availableCount"]), ("b", 2, 0))

    def test_account_errors_do_not_suggest_local_login(self):
        client = mock.Mock()
        missing = usage.fetch_cliproxy_account("codex", {"auth_index": "index"}, client, 1)
        self.assertEqual(missing["errorKind"], "config")
        self.assertEqual(missing["authCommand"], "")
        client.usage.assert_not_called()
        client.usage.side_effect = RuntimeError("private-key")
        failed = usage.fetch_cliproxy_account("kimi", {}, client, 1)
        self.assertNotIn("private-key", json.dumps(failed))

    def test_a_provider_the_proxy_has_no_account_for_adds_nothing_and_a_bad_key_is_the_proxys_failure(self):
        with mock.patch.object(usage, "read_cliproxy_key", return_value="private-key"), \
                mock.patch.object(usage.CliProxyClient, "auth_files", return_value=[]):
            self.assertEqual(usage.collect_cliproxy(["claude", "kimi"], 1, "https://proxy.test", Path("key")), ([], [], []))
        with tempfile.TemporaryDirectory() as temporary, self.assertRaises(usage.ProviderFailure) as raised:
            usage.collect_cliproxy(["codex"], 1, "https://proxy.test", Path(temporary) / "absent")
        self.assertEqual(raised.exception.kind, "config")

    def test_account_limit_and_shared_deadline(self):
        entries = [{"provider": "kimi", "auth_index": str(i)} for i in range(40)]
        with mock.patch.object(usage, "read_cliproxy_key", return_value="key"), \
                mock.patch.object(usage.CliProxyClient, "auth_files", return_value=entries), \
                mock.patch.object(usage, "fetch_cliproxy_account", side_effect=lambda *args: usage.base_provider("kimi")) as fetch:
            result = usage.collect_cliproxy(["kimi"], 1, "https://proxy.test", Path("key"))[0][0]
        self.assertEqual(fetch.call_count, usage.MAX_CLIPROXY_ACCOUNTS)
        self.assertIn("first 32", result["notice"])
        with mock.patch.object(usage, "read_cliproxy_key", return_value="key"), \
                mock.patch.object(usage.CliProxyClient, "auth_files", return_value=entries[:1]), \
                mock.patch.object(usage.time, "monotonic", side_effect=[0, 2]), \
                mock.patch.object(usage.CliProxyClient, "usage") as lookup:
            result = usage.collect_cliproxy(["kimi"], 1, "https://proxy.test", Path("key"))[0][0]
        self.assertEqual(result["errorKind"], "timeout")
        lookup.assert_not_called()


@contextlib.contextmanager
def proxy_server(redirect=False, api="v8"):
    calls = []
    accounts, api_call = {"v8": ("/v8/management/credentials", "/v8/management/requests/api-call"),
                          "v0": ("/v0/management/auth-files", "/v0/management/api-call")}[api]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            calls.append((self.path, self.headers.get("Authorization"), None))
            if redirect:
                self.send_response(302)
                self.send_header("Location", "/redirected")
                self.end_headers()
                return
            if self.path != accounts:
                self.send_error(404)
                return
            self.reply(fixture("cliproxy-auth-files.json"))

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, self.headers.get("Authorization"), body))
            if self.path != api_call:
                self.send_error(404)
                return
            data = fixture("cliproxy-codex-usage.json" if body["auth_index"] == "codex-account" else "kimi-usage.json")
            self.reply({"status_code": 200, "body": json.dumps(data)})

        def reply(self, payload):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", calls
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


class CliProxyIntegrationTests(unittest.TestCase):
    def test_direct_provider_redirect_does_not_forward_signin_token(self):
        with proxy_server(redirect=True) as (address, calls):
            with self.assertRaises(usage.ProviderFailure) as raised:
                usage.http_json(address + "/usage", {"Authorization": "Bearer synthetic-signin"}, 1)
        self.assertEqual(raised.exception.kind, "http")
        self.assertEqual(len(calls), 1)

    def test_a_proxys_accounts_join_this_computers_readings_over_real_http(self):
        with tempfile.TemporaryDirectory() as temporary, proxy_server() as (address, calls):
            root = Path(temporary)
            key = root / "management.key"
            key.write_text("private-management-key")
            key.chmod(0o600)
            state = root / "state"
            command = [sys.executable, str(BACKEND), "--providers", "claude,codex,kimi,gemini",
                       "--proxy", "p-00000001=" + address + "/management.html", "--proxy-key-file", "p-00000001=" + str(key),
                       "--state-dir", str(state), "--timeout", "2"]
            environment = {**os.environ, "HOME": str(root), "XDG_CONFIG_HOME": str(root / "config"), "PATH": str(root / "bin")}
            process = subprocess.run(command, capture_output=True, text=True, timeout=20, check=True, env=environment)
            payload = json.loads(process.stdout)
            claude, codex, kimi, gemini = payload["providers"]
            self.assertTrue(all(row["status"] == "ok" for row in (codex, kimi)))
            self.assertEqual((claude["errorKind"], gemini["errorKind"]), ("no_credentials", "no_credentials"),
                             "a provider the proxy does not read stays this computer's")
            self.assertNotIn("proxy", claude)
            self.assertEqual(codex["proxy"], {"id": "p-00000001", "name": "CLIProxyAPI"})
            self.assertEqual(codex["plan"], "ChatGPT Pro")
            self.assertEqual(kimi["credits"]["remaining"], 100)
            self.assertEqual(payload["proxies"], [{"id": "p-00000001", "status": "ok", "readAt": payload["proxies"][0]["readAt"],
                                                   "detected": ["codex", "kimi"]}])
            history = state / "history.json"
            self.assertEqual(history.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(history.read_text())["providers"]["claude"], [])
            saved = state / "proxies" / "p-00000001.json"
            for secret in ("private-management-key", "private-client-key", "private-token", "claude-available", "chatgpt-account"):
                self.assertNotIn(secret, process.stdout + process.stderr + history.read_text() + saved.read_text())
            self.assertEqual(len(calls), 3)  # Account list and two quota reads; none for Claude, no model or client-key requests.
            for path, authorization, body in calls:
                self.assertEqual(authorization, "Bearer private-management-key")
                if body:
                    self.assertEqual(path, "/v8/management/requests/api-call")
                    self.assertEqual(body["method"], "GET")
                    self.assertEqual(body["header"]["Authorization"], "Bearer $TOKEN$")
                    if body["auth_index"] == "codex-account":
                        self.assertEqual(body["header"]["ChatGPT-Account-Id"], "chatgpt-account")

    def test_a_proxy_that_stops_answering_shows_its_last_accounts_as_stale(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            key = root / "management.key"
            key.write_text("private-management-key")
            key.chmod(0o600)
            with proxy_server() as (address, _calls):
                first = usage.read_proxy("p-00000001", address, key, ["kimi"], 2, {}, root)
            later = usage.read_proxy("p-00000001", "http://127.0.0.1:9", key, ["kimi"], 1, {}, root)
            gone = usage.read_proxy("p-00000002", "http://127.0.0.1:9", key, ["kimi"], 1, {}, root)
        self.assertEqual((first["status"], later["status"], later["readAt"]), ("ok", "stale", first["readAt"]))
        self.assertEqual(later["providers"], first["providers"])
        self.assertEqual(later["errorKind"], "network")
        self.assertEqual((gone["status"], gone["providers"]), ("error", []))

    def test_a_proxy_without_the_v8_api_is_read_through_v0(self):
        with proxy_server(api="v0") as (address, calls):
            client = usage.CliProxyClient(address, "private-key")
            entry = next(row for row in client.auth_files(2) if row.get("auth_index") == "codex-account")
            self.assertTrue(client.usage(entry, "https://chatgpt.com/backend-api/wham/usage", {}, 2))
        self.assertEqual([path for path, _key, _body in calls],
                         ["/v8/management/credentials", "/v0/management/auth-files", "/v0/management/api-call"])

    def test_only_a_missing_v8_endpoint_falls_back(self):
        for code in (401, 429, 500):
            with self.subTest(code=code):
                client = usage.CliProxyClient("http://127.0.0.1:8317", "private-key")
                error = usage.urllib.error.HTTPError("http://127.0.0.1", code, "error", {}, None)
                with mock.patch.object(client, "key_opener") as opener:
                    opener.return_value.open.side_effect = error
                    with self.assertRaises(usage.ProviderFailure):
                        client.auth_files(1)
                    self.assertEqual(opener.return_value.open.call_count, 1)

    def test_a_v8_proxy_is_never_asked_through_v0(self):
        with proxy_server() as (address, _calls):
            client = usage.CliProxyClient(address, "private-key")
            client.auth_files(2)
            with mock.patch.object(client, "send", side_effect=usage.ProviderFailure("http", "gone", 404)) as send:
                with self.assertRaises(usage.ProviderFailure):
                    client.request("requests/api-call", 2, {})
        self.assertEqual([call.args[0] for call in send.call_args_list], ["/v8/management/requests/api-call"])

    def test_management_redirect_does_not_forward_key(self):
        with proxy_server(redirect=True) as (address, calls):
            client = usage.CliProxyClient(address, "private-key")
            with self.assertRaises(usage.ProviderFailure) as raised:
                client.auth_files(1)
        self.assertEqual(raised.exception.kind, "http")
        self.assertEqual(len(calls), 1)

    def test_the_management_key_crosses_no_network_in_the_clear_and_reaches_no_proxy(self):
        with proxy_server() as (address, calls), proxy_server() as (proxy, proxied), \
                mock.patch.dict(os.environ, {"http_proxy": proxy, "all_proxy": proxy, "no_proxy": "", "NO_PROXY": ""}):
            entries = usage.CliProxyClient(address, "private-key").auth_files(2)
            with self.assertRaises(usage.ProviderFailure) as refused:
                usage.CliProxyClient("http://192.168.1.20:8317", "private-key").auth_files(2)
        self.assertTrue(entries)
        self.assertEqual(([path for path, _key, _body in calls], proxied), (["/v8/management/credentials"], []))
        self.assertEqual((refused.exception.kind, refused.exception.message),
                         ("config", "The proxy management key goes over " + usage.PLAIN_HTTP_SECRET))


if __name__ == "__main__":
    unittest.main()
