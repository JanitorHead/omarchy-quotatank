from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "scripts" / "usage-fetch.py"
sys.path.insert(0, str(BACKEND.parent))
SPEC = importlib.util.spec_from_file_location("quotatank_backend_account_history", BACKEND)
assert SPEC and SPEC.loader
usage = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = usage
SPEC.loader.exec_module(usage)

NOW = 2_000_000_000
HOUR = 60 * 60
DAY = 24 * HOUR
NO_ACTIVITY = {"lastIncreaseAt": None, "lastDelta": None, "lastReadingAt": None}


def reading(provider_id: str, session: float, weekly: float) -> dict:
    """A successful reading with a 5-hour and a weekly window."""
    result = usage.base_provider(provider_id)
    result["windows"] = [usage.make_window("session", "5-hour limit", session, NOW + HOUR, 18_000),
                         usage.make_window("weekly", "Weekly limit", weekly, NOW + DAY, 604_800)]
    return result


def logins(*accounts: tuple[str, float, float], active: int = 0) -> dict:
    """Claude logins as (id, 5-hour used, weekly used), summarized the way `omarchy_account_result` does it."""
    entries = [dict(reading("claude", session, weekly), accountId=account_id, label=account_id, primary=index == 0,
                    active=index == active)
               for index, (account_id, session, weekly) in enumerate(accounts)]
    return usage.summarize_accounts(entries, active)


def pool(*accounts: tuple[str, dict], best: int = 0) -> dict:
    """Proxy accounts the way `collect_cliproxy` lists them: the summary is a shallow copy of the best account,
    so the two share their window objects."""
    entries = [dict(entry, accountId=account_id) for account_id, entry in accounts]
    summary = dict(entries[best])
    summary["accounts"] = entries
    return summary


def codex_pool(names: list[str], used: float = 10) -> dict:
    return pool(*((name, reading("codex", used, used)) for name in names))


class AccountHistoryTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)

    def refresh(self, provider: dict, at: int) -> dict:
        usage.update_and_attach_history([provider], self.state, at)
        return provider

    def saved(self) -> dict:
        return json.loads((self.state / "history.json").read_text())

    def codex_account_keys(self) -> set[str]:
        return {key for key in self.saved()["windows"] if key.startswith("codex@")}


class AccountSeriesTests(AccountHistoryTestCase):
    def test_each_account_keeps_its_own_series_beside_the_provider(self) -> None:
        claude = self.refresh(logins(("main", 10, 40), ("work", 5, 20), active=1), NOW)

        saved = self.saved()
        self.assertEqual(saved["schemaVersion"], 2)
        self.assertEqual(saved["providers"]["claude"], [[NOW, 20]], "the provider series follows the active login")
        self.assertEqual(saved["providers"]["claude@main"], [[NOW, 40]])
        self.assertEqual(saved["providers"]["claude@work"], [[NOW, 20]])
        self.assertEqual(saved["windows"]["claude@main"], {"session": [[NOW, 10]], "weekly": [[NOW, 40]]})
        self.assertEqual(saved["windows"]["claude@work"], {"session": [[NOW, 5]], "weekly": [[NOW, 20]]})
        main, work = claude["accounts"]
        self.assertEqual([window["samples"] for window in main["windows"]], [[[NOW, 10]], [[NOW, 40]]])
        self.assertEqual([window["samples"] for window in work["windows"]], [[[NOW, 5]], [[NOW, 20]]])
        for account, binding in ((main, 40), (work, 20)):
            self.assertEqual(len(account["history"]["h24"]), 24)
            self.assertEqual(account["history"]["h24"][-1], binding)
        self.assertEqual(claude["history"]["h24"][-1], 20)

    def test_a_summary_sharing_windows_with_an_account_keeps_its_own_samples(self) -> None:
        self.refresh(pool(("a1", reading("codex", 30, 30)), ("a2", reading("codex", 50, 50))), NOW)
        codex = self.refresh(pool(("a1", reading("codex", 60, 60)), ("a2", reading("codex", 50, 50)), best=1), NOW + 900)

        first, second = codex["accounts"]
        self.assertEqual(codex["windows"][0]["samples"], [[NOW, 30], [NOW + 900, 50]])
        self.assertEqual(first["windows"][0]["samples"], [[NOW, 30], [NOW + 900, 60]])
        self.assertEqual(second["windows"][0]["samples"], [[NOW, 50]])
        self.assertIsNot(codex["windows"][0], second["windows"][0])

    def test_accounts_without_an_id_or_with_a_repeated_id_keep_no_series_of_their_own(self) -> None:
        codex = pool(("a1", reading("codex", 10, 10)), ("a1", reading("codex", 20, 20)), ("", reading("codex", 30, 30)))
        codex["accounts"].append(reading("codex", 40, 40))
        self.refresh(codex, NOW)

        self.assertEqual(self.codex_account_keys(), {"codex@a1"})
        self.assertEqual(self.saved()["windows"]["codex@a1"]["session"], [[NOW, 10]])
        for account in codex["accounts"][1:]:
            self.assertNotIn("activity", account)
            self.assertNotIn("samples", account["windows"][0])


class StaleReadingTests(AccountHistoryTestCase):
    def test_rate_limit_after_a_good_reading_shows_that_reading_stale(self) -> None:
        self.refresh(reading("claude", 35, 55), NOW)
        limited = self.refresh(usage.error_provider("claude", "rate_limited", "Too many requests."), NOW + 900)

        self.assertEqual(limited["status"], "ok")
        self.assertTrue(limited["stale"])
        self.assertEqual(limited["errorKind"], "rate_limited")
        self.assertEqual(limited["message"], "Too many requests.")
        self.assertEqual(limited["readAt"], "2033-05-18T03:33:20+00:00")
        self.assertEqual([window["used"] for window in limited["windows"]], [35, 55])

    def test_a_saved_reading_expires_after_a_day(self) -> None:
        self.refresh(reading("claude", 35, 55), NOW)
        last_day = self.refresh(usage.error_provider("claude", "rate_limited", "Too many requests."), NOW + DAY)
        self.assertTrue(last_day["stale"])

        expired = self.refresh(usage.error_provider("claude", "rate_limited", "Too many requests."), NOW + DAY + 1)
        self.assertEqual(expired["status"], "error")
        self.assertNotIn("stale", expired)

    def test_rate_limit_without_a_good_reading_stays_an_error(self) -> None:
        limited = self.refresh(usage.error_provider("claude", "rate_limited", "Too many requests."), NOW)

        self.assertEqual(limited["status"], "error")
        self.assertNotIn("stale", limited)

    def test_http_five_hundred_uses_a_saved_reading_but_client_error_does_not(self) -> None:
        self.refresh(reading("claude", 35, 55), NOW)
        unavailable = usage.error_provider("claude", "http", "HTTP 503.", 503)
        self.refresh(unavailable, NOW + HOUR)
        self.assertTrue(unavailable["stale"])

        failed = usage.error_provider("claude", "http", "HTTP 400.", 400)
        self.refresh(failed, NOW + 2 * HOUR)
        self.assertEqual(failed["status"], "error")
        self.assertNotIn("stale", failed)

    def test_http_request_timeout_uses_a_saved_reading(self) -> None:
        self.refresh(reading("claude", 35, 55), NOW)
        timed_out = self.refresh(usage.error_provider("claude", "http", "HTTP 408.", 408), NOW + 900)

        self.assertTrue(timed_out["stale"])
        self.assertEqual((timed_out["errorKind"], timed_out["httpStatus"]), ("http", 408))
        self.assertEqual([window["used"] for window in timed_out["windows"]], [35, 55])

    def test_a_collector_that_catches_a_five_hundred_keeps_its_status(self) -> None:
        home = self.state / "kimi-home"
        (home / "credentials").mkdir(parents=True)
        (home / "credentials" / "kimi-code.json").write_text(json.dumps({"access_token": "token"}))
        unavailable = urllib.error.HTTPError("https://api.kimi.com/coding/v1/usages", 503, "Service Unavailable", {}, None)
        opener = mock.Mock()
        opener.open.side_effect = unavailable
        with mock.patch.dict(usage.os.environ, {"KIMI_CODE_HOME": str(home)}), \
                mock.patch.object(usage.urllib.request, "build_opener", return_value=opener):
            failed = usage.fetch_kimi(5)

        self.assertEqual((failed["errorKind"], failed["httpStatus"]), ("http", 503))
        self.refresh(reading("kimi", 35, 55), NOW)
        self.assertTrue(self.refresh(failed, NOW + HOUR)["stale"])

    def test_expired_sign_in_does_not_use_a_saved_reading(self) -> None:
        self.refresh(reading("claude", 35, 55), NOW)
        failed = self.refresh(usage.error_provider("claude", "expired", "Sign in again."), NOW + HOUR)

        self.assertEqual(failed["status"], "error")
        self.assertNotIn("stale", failed)

    def test_a_failed_reading_whose_subscription_ended_is_not_replaced_by_a_stale_copy(self) -> None:
        self.refresh(reading("claude", 35, 55), NOW)
        failed = usage.error_provider("claude", "rate_limited", "Too many requests.")
        failed["subscription"] = {"source": "provider", "ended": True}
        ended = self.refresh(failed, NOW + 900)

        self.assertEqual(ended["status"], "error")
        self.assertNotIn("stale", ended)
        self.assertEqual(ended["subscription"], {"source": "provider", "ended": True})

    def test_a_stale_summary_keeps_this_refreshs_accounts(self) -> None:
        self.refresh(logins(("main", 10, 40), ("work", 5, 20)), NOW)
        failed_main = dict(usage.error_provider("claude", "rate_limited", "Too many requests."),
                           accountId="main", label="main", primary=True, active=True)
        fresh_work = dict(reading("claude", 7, 22), accountId="work", label="work", primary=False, active=False)
        claude = self.refresh(usage.summarize_accounts([failed_main, fresh_work], 0), NOW + 900)

        main, work = claude["accounts"]
        self.assertTrue(main["stale"])
        self.assertEqual(main["errorKind"], "rate_limited")
        self.assertNotIn("stale", work)
        self.assertEqual(work["windows"][0]["used"], 7)
        self.assertNotIn("accounts", json.loads((self.state / "readings.json").read_text())["readings"]["claude"]["reading"])

    def test_stale_reading_resets_elapsed_windows(self) -> None:
        self.refresh(reading("claude", 35, 55), NOW)
        stale = self.refresh(usage.error_provider("claude", "timeout", "Timed out."), NOW + HOUR + 1)

        session, weekly = stale["windows"]
        self.assertEqual((session["used"], session["remaining"]), (0, 100))
        self.assertEqual((weekly["used"], weekly["remaining"]), (55, 45))

    def test_an_elapsed_window_without_a_figure_stays_without_one(self) -> None:
        unknown = reading("antigravity", 35, 55)
        unknown["windows"][0].update(used=None, remaining=None)
        self.refresh(unknown, NOW)
        stale = self.refresh(usage.error_provider("antigravity", "timeout", "Timed out."), NOW + HOUR + 1)

        self.assertEqual((stale["windows"][0]["used"], stale["windows"][0]["remaining"]), (None, None))

    def test_a_provider_that_fails_before_listing_accounts_gets_its_saved_accounts_back(self) -> None:
        self.refresh(logins(("main", 10, 40), ("work", 5, 20)), NOW)
        claude = self.refresh(usage.error_provider("claude", "network", "Offline."), NOW + 900)

        self.assertTrue(claude["stale"])
        self.assertEqual([account["accountId"] for account in claude["accounts"]], ["main", "work"])
        for account in claude["accounts"]:
            self.assertTrue(account["stale"])
            self.assertEqual(account["errorKind"], "network")
        self.assertEqual(set(self.saved()["windows"]), {"claude", "claude@main", "claude@work"},
                         "the accounts' series survive the failed refresh")

    def test_readings_older_than_a_day_are_dropped_from_the_file(self) -> None:
        self.refresh(logins(("main", 10, 40), ("work", 5, 20)), NOW)
        self.refresh(reading("codex", 10, 10), NOW + DAY + 1)

        self.assertEqual(set(json.loads((self.state / "readings.json").read_text())["readings"]), {"codex"})

    def test_a_proxy_accounts_five_hundred_uses_a_saved_reading_but_its_client_error_does_not(self) -> None:
        client = usage.CliProxyClient("https://proxy.test", "private-key")
        for status, stale in ((502, True), (404, False)):
            with self.subTest(status=status), \
                    mock.patch.object(client, "request", return_value={"status_code": status, "body": ""}):
                failed = usage.fetch_cliproxy_account("kimi", {"auth_index": "a"}, client, 1)
                self.assertEqual((failed["errorKind"], failed["httpStatus"]), ("http", status))
                self.refresh(reading("kimi", 35, 55), NOW)
                self.assertEqual(self.refresh(failed, NOW + HOUR).get("stale", False), stale)

    def test_safe_fetch_keeps_a_collectors_failure(self) -> None:
        failing = mock.Mock(side_effect=usage.ProviderFailure("http", "HTTP 503.", 503))
        failed = usage.safe_fetch("claude", 1, {"claude": failing})

        self.assertEqual((failed["errorKind"], failed["httpStatus"]), ("http", 503))
        self.refresh(reading("claude", 35, 55), NOW)
        self.assertTrue(self.refresh(failed, NOW + HOUR)["stale"])


class ActivityTests(AccountHistoryTestCase):
    def test_a_rise_reports_its_time_and_the_largest_rise_of_that_refresh(self) -> None:
        self.refresh(reading("claude", 10, 40), NOW)
        claude = self.refresh(reading("claude", 14, 41), NOW + 900)
        self.assertEqual(claude["activity"], {"lastIncreaseAt": NOW + 900, "lastDelta": 4, "lastReadingAt": NOW + 900})

        claude = self.refresh(reading("claude", 14, 42), NOW + 1800)
        self.assertEqual(claude["activity"], {"lastIncreaseAt": NOW + 1800, "lastDelta": 1, "lastReadingAt": NOW + 1800},
                         "the newest rise counts, even when an earlier one was larger")

    def test_a_reset_is_not_a_rise(self) -> None:
        self.refresh(reading("claude", 10, 40), NOW)
        self.refresh(reading("claude", 30, 42), NOW + 900)
        claude = self.refresh(reading("claude", 0, 42), NOW + 1800)
        self.assertEqual(claude["activity"], {"lastIncreaseAt": NOW + 900, "lastDelta": 20, "lastReadingAt": NOW + 1800})

        claude = self.refresh(reading("claude", 3, 42), NOW + 2700)
        self.assertEqual(claude["activity"], {"lastIncreaseAt": NOW + 2700, "lastDelta": 3, "lastReadingAt": NOW + 2700},
                         "use after a reset is a rise again")

    def test_unchanged_readings_have_no_rise(self) -> None:
        claude = self.refresh(reading("claude", 10, 40), NOW)
        self.assertEqual(claude["activity"], {"lastIncreaseAt": None, "lastDelta": None, "lastReadingAt": NOW},
                         "a first reading has nothing to rise from")
        claude = self.refresh(reading("claude", 10, 40), NOW + 900)
        self.assertEqual(claude["activity"], {"lastIncreaseAt": None, "lastDelta": None, "lastReadingAt": NOW + 900})

    def test_a_failed_refresh_keeps_the_last_activity(self) -> None:
        self.refresh(reading("claude", 10, 40), NOW)
        self.refresh(reading("claude", 12, 40), NOW + 900)
        failed = self.refresh(usage.error_provider("claude", "timeout", "Timed out."), NOW + 1800)
        self.assertEqual(failed["activity"], {"lastIncreaseAt": NOW + 900, "lastDelta": 2, "lastReadingAt": NOW + 900})
        self.assertEqual(self.refresh(usage.error_provider("kimi", "timeout", "Timed out."), NOW + 2700)["activity"],
                         NO_ACTIVITY, "never read: nothing is known")

    def test_each_account_reports_its_own_activity(self) -> None:
        self.refresh(logins(("main", 10, 10), ("work", 70, 70)), NOW)
        claude = self.refresh(logins(("main", 10, 10), ("work", 73, 70)), NOW + 900)

        main, work = claude["accounts"]
        self.assertEqual(main["activity"], {"lastIncreaseAt": None, "lastDelta": None, "lastReadingAt": NOW + 900})
        self.assertEqual(work["activity"], {"lastIncreaseAt": NOW + 900, "lastDelta": 3, "lastReadingAt": NOW + 900})
        self.assertEqual(claude["activity"], work["activity"], "the provider reports its latest account activity")

    def test_a_summary_moving_to_another_account_is_not_use(self) -> None:
        self.refresh(logins(("main", 10, 10), ("work", 70, 70)), NOW)
        claude = self.refresh(logins(("main", 10, 10), ("work", 70, 70), active=1), NOW + 900)

        self.assertEqual(claude["windows"][0]["samples"], [[NOW, 10], [NOW + 900, 70]], "the summary follows the login")
        self.assertEqual(claude["activity"], {"lastIncreaseAt": None, "lastDelta": None, "lastReadingAt": NOW + 900})


class EarlyResetTests(AccountHistoryTestCase):
    """A long limit that falls and keeps its reset date was reset ahead of time; its use counts from that fall."""
    HOUR = 3600

    def read(self, hour: float, used: float, resets_at: float | None, seconds: int = usage.SEVEN_DAYS,
             account: str = "", plan: str = "") -> float | None:
        """This reading's `usedSince`, in hours from NOW."""
        provider = usage.base_provider("claude")
        provider.update(account=account, plan=plan)
        provider["windows"] = [usage.make_window("limit", "Limit", used, resets_at, seconds)]
        usage.update_and_attach_history([provider], self.state, int(NOW + hour * self.HOUR))
        since = provider["windows"][0].get("usedSince")
        return None if since is None else (since - NOW) / self.HOUR

    def test_a_fall_with_the_same_reset_date_starts_the_use_again(self) -> None:
        end = NOW + 72 * self.HOUR
        self.assertEqual([self.read(hour, used, end + hour) for hour, used in ((0, 88), (1, 90), (2, 1), (3, 3), (4, 60))],
                         [None, None, 1, 1, 1], "from the last reading before it, and past the confirming one")
        self.assertEqual([self.read(hour, used, end) for hour, used in ((5, 90), (6, 2), (7, 4))], [1, 5, 5], "a second reset")
        self.assertIsNone(self.read(73, 2, end + usage.SEVEN_DAYS), "the next window starts on its own")

    def test_a_reset_during_a_gap_is_seen_however_much_was_used_since(self) -> None:
        end = NOW + 72 * self.HOUR
        self.assertEqual([self.read(0, 90, end), self.read(20, 47, end)], [None, 0])

    def test_a_reset_with_little_used_before_it_is_kept(self) -> None:
        end = NOW + 72 * self.HOUR
        self.assertEqual([self.read(hour, used, end) for hour, used in ((0, 14), (1, 2), (2, 5), (3, 9))], [None, 0, 0, 0])

    def test_another_login_or_plan_with_the_same_date_is_no_reset(self) -> None:
        end = NOW + 72 * self.HOUR
        week = usage.SEVEN_DAYS
        self.assertEqual([self.read(0, 90, end, week, "me@example.com", "Pro"), self.read(1, 30, end, week, "me@example.com", "Max"),
                          self.read(2, 32, end, week, "work@example.com", "Max") and None], [None, None, None])
        self.assertIsNone(self.read(3, 5, end, week, "me@example.com", "Max"))
        self.read(4, 80, end, week, "me@example.com", "Max")
        self.assertEqual(self.read(5, 1, end, week, "", ""), 4, "a reading that names nobody is the same login's")
        self.assertIsNone(self.read(6, 1, end, week, "work@example.com", "Max"), "its reset goes with the login")
        self.assertNotIn("example.com", (self.state / "history.json").read_text())

    def test_a_damaged_mark_costs_nothing(self) -> None:
        end = NOW + 72 * self.HOUR
        self.read(0, 90, end)
        history = json.loads((self.state / "history.json").read_text())
        history["resets"]["claude"]["limit"]["before"] = 90
        (self.state / "history.json").write_text(json.dumps(history))
        self.assertIsNone(self.read(1, 91, end))

    def test_what_is_not_a_reset_keeps_the_windows_start(self) -> None:
        end = NOW + 72 * self.HOUR
        cases = {
            "one wrong reading": [(0, 60, end), (1, 0, end), (2, 60, end), (3, 62, end)],
            "a rolling limit": [(0, 60, end), (1, 25, end + self.HOUR), (2, 20, end + 2 * self.HOUR)],
            "another login": [(0, 95, end), (1, 45, end - 30 * self.HOUR)],
            "a small correction": [(0, 49, end), (1, 48, end)],
            "a limit without a date": [(0, 60, None), (1, 5, None)],
        }
        for name, readings in cases.items():
            with self.subTest(name):
                (self.state / "history.json").unlink(missing_ok=True)
                self.assertIsNone([self.read(*reading) for reading in readings][-1])
        self.assertIsNone([self.read(hour, used, NOW + 4 * self.HOUR, usage.FIVE_HOURS) for hour, used in ((4, 90), (5, 5))][-1])

    def test_a_wrong_reading_after_a_reset_keeps_that_reset(self) -> None:
        end = NOW + 72 * self.HOUR
        self.assertEqual([self.read(hour, used, end) for hour, used in ((0, 90), (1, 2), (2, 50), (3, 0), (4, 51))][-1], 0)

    def test_a_monthly_limit_remembers_its_reset_past_the_samples(self) -> None:
        end = NOW + 20 * 24 * self.HOUR
        for hour in range(0, 15 * 24, 12):
            since = self.read(hour, 90 if hour == 0 else hour / 12, end, usage.THIRTY_DAYS)
        self.assertEqual(since, 0)


class RetentionTests(AccountHistoryTestCase):
    def test_an_unseen_account_keeps_its_series_until_it_goes_seven_days_unread(self) -> None:
        self.refresh(logins(("main", 10, 10), ("work", 20, 20)), NOW)
        self.refresh(logins(("main", 11, 11), ("home", 30, 30)), NOW + DAY)
        saved = self.saved()
        self.assertEqual(saved["providers"]["claude@work"], [[NOW, 20]])
        self.assertEqual(saved["windows"]["claude@work"], {"session": [[NOW, 20]], "weekly": [[NOW, 20]]})

        self.refresh(logins(("main", 12, 12), ("home", 30, 30)), NOW + 7 * DAY + HOUR)
        saved = self.saved()
        self.assertNotIn("claude@work", saved["providers"])
        self.assertNotIn("claude@work", saved["windows"])
        self.assertIn("claude@main", saved["windows"])

    def test_a_returning_account_continues_its_series(self) -> None:
        self.refresh(codex_pool(["a1", "a2"], 10), NOW)
        self.refresh(codex_pool(["a1"], 10), NOW + HOUR)
        codex = self.refresh(codex_pool(["a1", "a2"], 15), NOW + 2 * HOUR)
        self.assertEqual(codex["accounts"][1]["windows"][0]["samples"], [[NOW, 10], [NOW + 2 * HOUR, 15]])
        self.assertEqual(codex["accounts"][1]["activity"]["lastIncreaseAt"], NOW + 2 * HOUR)


class OldHistoryFileTests(AccountHistoryTestCase):
    def test_a_history_file_from_before_accounts_loads_and_gains_account_series(self) -> None:
        path = self.state / "history.json"
        path.write_text(json.dumps({
            "schemaVersion": 2,
            "providers": {"claude": [[NOW - HOUR, 30]], "codex": []},
            "windows": {"claude": {"session": [[NOW - HOUR, 25]], "weekly": [[NOW - HOUR, 30]]}},
        }, sort_keys=True))
        loaded = usage.load_history(path)
        self.assertEqual(loaded["providers"]["claude"], [[NOW - HOUR, 30]])
        self.assertEqual(loaded["windows"], {"claude": {"session": [[NOW - HOUR, 25]], "weekly": [[NOW - HOUR, 30]]}})

        claude = self.refresh(logins(("main", 26, 31), ("work", 5, 5)), NOW)
        saved = self.saved()
        self.assertEqual(saved["providers"]["claude"], [[NOW - HOUR, 30], [NOW, 31]])
        self.assertEqual(saved["windows"]["claude"]["session"], [[NOW - HOUR, 25], [NOW, 26]])
        self.assertEqual(saved["windows"]["claude@work"], {"session": [[NOW, 5]], "weekly": [[NOW, 5]]})
        self.assertEqual(claude["activity"], {"lastIncreaseAt": None, "lastDelta": None, "lastReadingAt": NOW},
                         "the accounts have one reading each, so no rise yet")

    def test_account_series_never_take_the_place_of_provider_series(self) -> None:
        extra_providers = {f"zz{index:02d}": [[NOW, index]] for index in range(usage.MAX_CLIPROXY_PROVIDERS)}
        accounts = {f"claude@a{index:02d}": [[NOW, index]] for index in range(40)}
        path = self.state / "history.json"
        path.write_text(json.dumps({"schemaVersion": 2, "providers": {**extra_providers, **accounts,
                                                                      "claude@empty": [], "claude@bad": [["x", 1]]},
                                    "windows": {}}, sort_keys=True))

        loaded = usage.load_history(path)["providers"]
        self.assertTrue(set(extra_providers) <= set(loaded), "account keys sort first but use no provider slot")
        self.assertTrue(set(accounts) <= set(loaded))
        self.assertNotIn("claude@empty", loaded)
        self.assertNotIn("claude@bad", loaded)


class CapTests(AccountHistoryTestCase):
    def test_at_most_64_accounts_per_provider_keep_series_in_payload_order(self) -> None:
        names = [f"a{index:02d}" for index in range(70)]
        codex = self.refresh(codex_pool(names), NOW)

        self.assertEqual(self.codex_account_keys(), {f"codex@{name}" for name in names[:usage.HISTORY_MAX_ACCOUNT_SERIES]})
        tracked, untracked = codex["accounts"][63], codex["accounts"][64]
        self.assertEqual(tracked["windows"][0]["samples"], [[NOW, 10]])
        self.assertIn("activity", tracked)
        self.assertNotIn("samples", untracked["windows"][0])
        self.assertNotIn("activity", untracked)
        self.assertEqual(untracked["history"], {"h24": []})

    def test_unseen_accounts_fill_the_remaining_places_most_recent_first(self) -> None:
        self.refresh(codex_pool([f"old{index}" for index in range(5)]), NOW - 2 * HOUR)
        self.refresh(codex_pool([f"recent{index}" for index in range(5)]), NOW - HOUR)
        self.refresh(codex_pool([f"now{index:02d}" for index in range(60)]), NOW)

        keys = self.codex_account_keys()
        self.assertEqual(len(keys), usage.HISTORY_MAX_ACCOUNT_SERIES)
        self.assertEqual(len([key for key in keys if key.startswith("codex@now")]), 60)
        self.assertEqual(len([key for key in keys if key.startswith("codex@recent")]), 4)
        self.assertFalse([key for key in keys if key.startswith("codex@old")])

    def test_account_series_give_way_before_the_file_outgrows_its_read_ceiling(self) -> None:
        self.refresh(codex_pool(["oldest"]), NOW - 2 * HOUR)
        self.refresh(codex_pool(["older"]), NOW - HOUR)
        with tempfile.TemporaryDirectory() as scratch:
            shutil.copy2(self.state / "history.json", Path(scratch) / "history.json")
            usage.update_and_attach_history([codex_pool(["a1", "a2"])], Path(scratch), NOW)
            ceiling = (Path(scratch) / "history.json").stat().st_size - 1

        with mock.patch.object(usage, "MAX_LOCAL_JSON_BYTES", ceiling):
            self.refresh(codex_pool(["a1", "a2"]), NOW)
        self.assertLessEqual((self.state / "history.json").stat().st_size, ceiling)
        self.assertEqual(self.codex_account_keys(), {"codex@older", "codex@a1", "codex@a2"},
                         "the least recently read goes first")
        self.assertEqual(usage.load_history(self.state / "history.json")["providers"]["codex"],
                         [[NOW - 2 * HOUR, 10], [NOW - HOUR, 10], [NOW, 10]])

        with mock.patch.object(usage, "MAX_LOCAL_JSON_BYTES", 1500):
            codex = self.refresh(codex_pool([f"a{index}" for index in range(1, 9)]), NOW + 900)
        self.assertLessEqual((self.state / "history.json").stat().st_size, 1500)
        kept = self.codex_account_keys()
        self.assertTrue(kept and "codex@older" not in kept, "unseen accounts go before accounts read now")
        self.assertEqual(kept, {f"codex@a{index}" for index in range(1, len(kept) + 1)}, "then the last in payload order")
        dropped = codex["accounts"][len(kept)]
        self.assertNotIn("samples", dropped["windows"][0])
        self.assertEqual(dropped["history"], {"h24": []})
        self.assertEqual(dropped["activity"], NO_ACTIVITY)
        self.assertEqual(self.saved()["providers"]["codex"][-1], [NOW + 900, 10], "provider history is kept")


if __name__ == "__main__":
    unittest.main()
