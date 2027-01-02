"""Another computer over SSH: the reader bundle and its failures (tests/fake-bin/ssh stands in for ssh), and how
usage-fetch.py and cost-fetch.py merge what a computer reads with this computer's readings."""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import quotatank_remote as remote  # noqa: E402


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


usage = load("quotatank_backend_remote", SCRIPTS / "usage-fetch.py")
costs = load("quotatank_costs_remote", SCRIPTS / "cost-fetch.py")
check = load("quotatank_computer_check", SCRIPTS / "computer-check.py")


class FakeSsh(unittest.TestCase):
    """Runs tests/fake-bin/ssh: each destination's HOME is a folder under a temporary directory."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.log = self.root / "ssh.log"
        # Only ssh is replaced: tests/fake-bin also holds a python3 shim for the QML shells.
        bin_folder = self.root / "bin"
        bin_folder.mkdir()
        (bin_folder / "ssh").symlink_to(ROOT / "tests" / "fake-bin" / "ssh")
        environment = mock.patch.dict(os.environ, {
            "PATH": str(bin_folder) + os.pathsep + os.environ["PATH"],
            "FAKE_SSH_HOMES": str(self.root / "homes"), "FAKE_SSH_LOG": str(self.log),
            "XDG_RUNTIME_DIR": str(self.root / "runtime")})
        environment.start()
        self.addCleanup(environment.stop)

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def home(self, host: str) -> Path:
        return self.root / "homes" / host


class BundleTests(FakeSsh):
    def test_the_readers_are_copied_once_and_run_from_their_version(self):
        self.assertEqual(remote.run_reader("devbox", "quotatank_remote.py", ["probe"], 30)["python"],
                         ".".join(map(str, sys.version_info[:3])))
        bundle = self.home("devbox") / ".cache" / "quotatank" / "readers" / remote.bundle_id()
        self.assertEqual(sorted(path.name for path in bundle.iterdir()), sorted([*remote.READER_FILES, ".ok"]))
        self.assertEqual((bundle / "usage-fetch.py").stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(self.calls()), 3, "a missing bundle: the run, the copy, the run again")
        remote.run_reader("devbox", "quotatank_remote.py", ["probe"], 30)
        self.assertEqual(len(self.calls()), 4, "an installed bundle is used as it is")

    def test_a_new_version_replaces_the_old_one(self):
        root = self.home("devbox") / ".cache" / "quotatank"
        old = root / "readers" / "0123456789abcdef"
        old.mkdir(parents=True)
        (old / ".ok").write_text("")
        (root / remote.STATUS_LINE_HOOK).symlink_to(f"readers/0123456789abcdef/{remote.STATUS_LINE_HOOK}")
        remote.run_reader("devbox", "quotatank_remote.py", ["probe"], 30)
        readers = root / "readers"
        self.assertEqual([path.name for path in readers.iterdir()], [remote.bundle_id()])
        self.assertEqual(os.readlink(root / remote.STATUS_LINE_HOOK), f"readers/{remote.bundle_id()}/{remote.STATUS_LINE_HOOK}",
                         "the status line hook's link follows the new version")

    def test_the_status_line_hook_runs_from_its_stable_path(self):
        # The setting the user pastes on that computer names ~/.cache/quotatank/claude-statusline.py.
        remote.install_bundle("devbox", 30)
        home = self.home("devbox")
        report = {"rate_limits": {"five_hour": {"used_percentage": 30, "resets_at": int(time.time()) + 3600}}}
        done = subprocess.run([sys.executable, str(home / ".cache" / "quotatank" / remote.STATUS_LINE_HOOK),
                               "--state-dir", str(home / ".cache" / "quotatank" / "state")],
                              input=json.dumps(report).encode(), env={"HOME": str(home), "PATH": os.environ["PATH"]},
                              capture_output=True, timeout=30)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        records = list((home / ".cache" / "quotatank" / "state" / "claude-status").iterdir())
        self.assertEqual([json.loads(path.read_text())["windows"]["five_hour"]["used"] for path in records], [30])

    def test_a_second_install_leaves_other_staging_folders_alone(self):
        readers = self.home("devbox") / ".cache" / "quotatank" / "readers"
        other = readers / (remote.bundle_id() + ".tmp.123")
        other.mkdir(parents=True)
        (other / "work.txt").write_text("another install")
        remote.install_bundle("devbox", 30)
        remote.install_bundle("devbox", 30)
        self.assertEqual((other / "work.txt").read_text(), "another install")
        self.assertEqual(sorted(path.name for path in readers.iterdir()), sorted([remote.bundle_id(), other.name]))

    def test_remove_deletes_everything_quotatank_put_there(self):
        remote.run_reader("devbox", "quotatank_remote.py", ["probe"], 30)
        (self.home("devbox") / "notes.txt").write_text("mine")
        remote.remove_bundle("devbox", 30)
        self.assertFalse((self.home("devbox") / ".cache" / "quotatank").exists())
        self.assertTrue((self.home("devbox") / "notes.txt").exists(), "nothing else is touched")

    def test_failures_say_what_happened_and_what_fixes_it(self):
        cases = {"offline": ("unreachable", ""), "stranger": ("host-key", "ssh stranger"),
                 "nowhere": ("dns", "Check the name, or add it to ~/.ssh/config."),
                 "nopython": ("python-missing", "Install Python 3.10 or newer there (python3 on its PATH).")}
        with mock.patch.object(remote, "locked_key_without_agent", return_value=False):
            cases_and_auth = {**cases, "refuses": ("auth", "ssh-copy-id refuses")}
            for host, (kind, fix) in cases_and_auth.items():
                with self.subTest(host), self.assertRaises(remote.RemoteFailure) as caught:
                    remote.run_reader(host, "quotatank_remote.py", ["probe"], 30)
                self.assertEqual((caught.exception.kind, caught.exception.fix), (kind, fix))
                self.assertIn(host, caught.exception.message, "the message names the computer")
        with mock.patch.object(remote, "locked_key_without_agent", return_value=True), \
                self.assertRaises(remote.RemoteFailure) as caught:
            remote.run_reader("refuses", "quotatank_remote.py", ["probe"], 30)
        self.assertEqual((caught.exception.kind, caught.exception.fix), ("passphrase", "ssh-add"))

    def test_a_computer_that_does_not_answer_in_time_is_a_timeout(self):
        with self.assertRaises(remote.RemoteFailure) as caught:
            remote.run_reader("slow", "quotatank_remote.py", ["probe"], 1)
        self.assertEqual(caught.exception.kind, "timeout")
        self.assertIn("slow", caught.exception.message)

    def test_a_computer_that_sends_without_end_is_stopped_as_it_reads(self):
        # Bounded while reading: a computer that streams stdout is cut off at the ceiling well before the
        # deadline, and endless stderr keeps only its end, so neither fills this computer's memory.
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        started = time.monotonic()
        with self.assertRaises(remote.RemoteFailure) as caught:
            remote.run_reader("flood", "quotatank_remote.py", ["probe"], 20, max_bytes=1024 * 1024)
        self.assertEqual(caught.exception.kind, "failed")
        self.assertIn("flood sent more than Quotatank reads", caught.exception.message)
        self.assertLess(time.monotonic() - started, 10, "stopped at the ceiling, not at the deadline")
        self.assertLess(tracemalloc.get_traced_memory()[1], 4 * 1024 * 1024)
        tracemalloc.reset_peak()
        with mock.patch.object(remote, "locked_key_without_agent", return_value=False), \
                self.assertRaises(remote.RemoteFailure) as caught:
            remote.run_reader("chatty", "quotatank_remote.py", ["probe"], 30)
        self.assertIn("Permission denied", caught.exception.message, "the end of stderr still explains it")
        self.assertLess(tracemalloc.get_traced_memory()[1], 4 * 1024 * 1024, "50 MB of stderr, kept only its end")

    def test_only_an_ssh_exit_of_255_is_an_ssh_failure(self):
        for host in ("odd", "stalled"):
            with self.subTest(host), self.assertRaises(remote.RemoteFailure) as caught:
                remote.run_reader(host, "quotatank_remote.py", ["probe"], 30)
            self.assertEqual(caught.exception.kind, "failed")
            self.assertIn(host, caught.exception.message)

    def test_a_refused_connection_says_how_to_start_the_server(self):
        with self.assertRaises(remote.RemoteFailure) as caught:
            remote.run_reader("refused", "quotatank_remote.py", ["probe"], 30)
        self.assertEqual((caught.exception.kind, caught.exception.fix),
                         ("refused", "On refused: sudo systemctl enable --now sshd"))

    def test_nothing_but_a_plain_destination_and_plain_arguments_reaches_ssh(self):
        for host in ("-oProxyCommand=touch /tmp/x", "a b", "devbox;true", "", "x" * 256):
            with self.subTest(host), self.assertRaises(remote.RemoteFailure):
                remote.run_reader(host, "quotatank_remote.py", ["probe"], 5)
        for argument in ("$(touch x)", "a b", "'", "a;b"):
            with self.subTest(argument), self.assertRaises(ValueError):
                remote.reader_command("usage-fetch.py", [argument])
        self.assertEqual(self.calls(), [])

    def test_the_remote_script_survives_a_login_shell_that_is_not_posix(self):
        command = remote.reader_command("usage-fetch.py", ["--reader", "--providers=claude"])
        self.assertTrue(command.startswith("sh -c '") and command.endswith("'"))
        self.assertNotIn("'", command[7:-1])
        self.assertNotIn("\\", command)


class ComputerCheckTests(FakeSsh):
    def test_local_history_paths_do_not_leak_into_another_computer(self):
        local = self.root / "local"
        database = local / "data" / "opencode" / "opencode.db"
        database.parent.mkdir(parents=True)
        database.touch()  # Inventory checks metadata only, without opening the database.
        sessions = local / "sessions"
        sessions.mkdir()
        (sessions / "local.jsonl").write_text("{}\n")
        every_override = {"OPENCODE_DB": str(database), "OPENCODE_DATABASE": str(database),
                          "CLAUDE_CONFIG_DIR": str(local / "claude"), "CODEX_HOME": str(local / "codex"),
                          "OMP_SESSIONS_DIR": str(sessions), "PI_CODING_AGENT_SESSION_DIR": str(sessions),
                          "PI_CODING_AGENT_DIR": str(local / "pi"), "GROK_HOME": str(local / "grok"),
                          "KIMI_SHARE_DIR": str(local / "kimi")}
        baseline = dict.fromkeys(every_override, "")
        baseline.update(HOME=str(local), XDG_DATA_HOME=str(local / "empty-data"))
        environments = [{"XDG_DATA_HOME": str(local / "data")}, {"OMP_SESSIONS_DIR": str(sessions)}, every_override]
        for environment in environments:
            with self.subTest(overrides=sorted(environment)), mock.patch.dict(os.environ, {**baseline, **environment}), \
                    mock.patch.object(remote, "machine_id", return_value="this-computer"):
                expected = "opencode" if "OMP_SESSIONS_DIR" not in environment else "omp"
                self.assertIn(expected, {entry["id"] for entry in costs.history_inventory(int(time.time() * 1000))})
                result = check.test("devbox", "", "off")
                self.assertFalse(result["ok"], "local history does not make an empty destination worth adding")
                self.assertEqual(result["found"]["history"], [])
                self.assertEqual((result["steps"][3]["id"], result["steps"][3]["ok"]), ("found", False))
                self.assertEqual((result["steps"][-1]["id"], result["steps"][-1]["ok"]), ("history", False))

    def test_suggestions_are_computers_with_the_users_ssh_connects_as(self):
        ssh = self.root / "home" / ".ssh"
        (ssh / "conf.d").mkdir(parents=True)
        (ssh / "config").write_text("Include conf.d/*\nHost devbox build-*\n  HostName 10.0.0.2\nHost devbox-root 10.0.0.2\n"
                                    "Host *\n  ServerAliveInterval 5\n")
        (ssh / "conf.d" / "work").write_text("Host buildbox !old gitlab.example\nMatch host x\n")
        settings = {"buildbox": {"user": "ci", "hostname": "buildbox.example", "port": "22"},
                    "gitlab.example": {"user": "git", "hostname": "gitlab.example", "port": "2222"},
                    "devbox": {"user": "dev", "hostname": "10.0.0.2", "port": "22"},
                    "devbox-root": {"user": "root", "hostname": "10.0.0.2", "port": "22"},
                    "10.0.0.2": {"user": "dev", "hostname": "10.0.0.2", "port": "22"},
                    "devbox.tail0001.ts.net": {"user": "dev", "hostname": "devbox.tail0001.ts.net", "port": "22"}}
        with mock.patch.dict(os.environ, {"HOME": str(self.root / "home")}), \
                mock.patch.object(check, "resolve", side_effect=lambda host: settings.get(host, {})), \
                mock.patch.object(check, "tailscale_peers", return_value=["devbox.tail0001.ts.net", "aether", "lab"]), \
                mock.patch.object(check.socket, "gethostname", return_value="aether.local"):
            machines = check.suggest()["machines"]
        self.assertEqual(machines, [
            {"name": "buildbox", "via": "ssh-config", "ways": [{"host": "buildbox", "user": "ci"}]},
            {"name": "devbox", "via": "ssh-config", "ways": [{"host": "devbox", "user": "dev"}, {"host": "devbox-root", "user": "root"}]},
            {"name": "lab", "via": "tailscale", "ways": [{"host": "lab", "user": ""}]},
        ], "one computer per address or name, a way per user; patterns, code hosts and this computer are left out")

    def test_a_test_says_what_agent_history_costs_will_read_there(self):
        with mock.patch.object(remote, "machine_id", return_value="this-computer"):
            empty = check.test("devbox", "", "off")
        self.assertEqual((empty["steps"][-1]["id"], empty["steps"][-1]["ok"]), ("history", False))
        self.assertIn("No agent history there", empty["steps"][-1]["text"])
        sessions = self.root / "homes" / "devbox" / ".omp" / "agent" / "sessions" / "-web-shop"
        sessions.mkdir(parents=True)
        (sessions / "2030-01-15T10-00-00-000Z_s1.jsonl").write_text("{}\n")
        with mock.patch.object(remote, "machine_id", return_value="this-computer"):
            found = check.test("devbox", "", "off")
        self.assertEqual(found["steps"][-1], {"id": "history", "ok": True, "text": "Agent history: Oh My Pi (1 transcript)",
                                              "fix": ""})
        self.assertTrue(found["ok"], "history alone is worth adding: Costs counts it")
        self.assertEqual(found["steps"][3]["text"], "No signed-in accounts there; its agent history counts in Costs.")

    def test_a_test_stops_at_the_first_step_that_fails_and_says_how_to_fix_it(self):
        with mock.patch.object(remote, "locked_key_without_agent", return_value=False):
            refused = check.test("refuses", "", "off")
        self.assertEqual([(entry["id"], entry["ok"]) for entry in refused["steps"]], [("ssh", False)])
        self.assertEqual(refused["steps"][0]["fix"], "ssh-copy-id refuses")
        no_python = check.test("nopython", "", "off")
        self.assertEqual([(entry["id"], entry["ok"]) for entry in no_python["steps"]], [("ssh", True), ("python", False)])

    def test_a_computer_that_answers_is_ready_and_says_what_it_found(self):
        with mock.patch.object(remote, "machine_id", return_value="this-computer"):
            result = check.test("devbox", "", "off")
        self.assertEqual([(entry["id"], entry["ok"]) for entry in result["steps"][:4]],
                         [("ssh", True), ("python", True), ("readers", True), ("found", False)])
        self.assertIn("Nothing to read there yet", result["steps"][3]["text"])
        self.assertEqual(result["found"]["python"], ".".join(map(str, sys.version_info[:3])))

    def test_a_computer_that_answers_with_nothing_to_read_says_how_to_fix_it(self):
        with mock.patch.object(remote, "machine_id", return_value="this-computer"):
            result = check.test("devbox", "", "off")
        self.assertEqual(result["steps"][3]["fix"], "Sign in to your agents on devbox, then test again.")

    def test_a_reader_answer_of_the_wrong_shape_counts_as_nothing_read(self):
        for payload in ({"providers": 5, "installed": "claude"}, {"providers": True, "installed": 7},
                        {"providers": "claude", "installed": {"claude": 1}}):
            def answer_for(host, script, args, seconds, payload=payload):
                return {"python": "3.12.0", "machine": "another"} if script == "quotatank_remote.py" else payload
            with self.subTest(payload=payload), mock.patch.object(remote, "run_reader", side_effect=answer_for):
                result = check.test("devbox", "claude", "off")
            self.assertFalse(result["ok"])
            self.assertEqual((result["found"]["accounts"], result["found"]["harnesses"]), (0, []))

    def test_a_test_names_the_monitored_agents_installed_there_that_it_could_not_read(self):
        payload = {"providers": [dict(reading("claude", "me@example.com"), name="Claude"),
                                 usage.error_provider("codex", "no_credentials", "Codex is not signed in.")],
                   "installed": ["claude", "codex", "opencode"]}

        def answer_for(host, script, args, seconds):
            return {"python": "3.12.0", "machine": "another"} if script == "quotatank_remote.py" else payload
        with mock.patch.object(remote, "run_reader", side_effect=answer_for):
            result = check.test("devbox", "claude,codex", "off")
        self.assertEqual([(entry["id"], entry["text"]) for entry in result["steps"][3:]],
                         [("found", "1 account: Claude"),
                          ("harnesses", "Installed there, not signed in or not read: OpenAI Codex")],
                         "OpenCode is not monitored here, so it was not asked for")
        self.assertTrue(result["ok"])

    def test_this_computer_is_not_added_again(self):
        # The same machine id there as here, whether or not the host running the tests has one.
        with mock.patch.object(remote, "machine_id", return_value="0123456789abcdef"), \
                mock.patch.object(remote, "run_reader", return_value={"python": "3.12.0", "machine": "0123456789abcdef"}):
            result = check.test("devbox", "", "off")
        self.assertFalse(result["ok"])
        self.assertIn("is this computer", result["steps"][-1]["text"])

    def test_remove_also_forgets_the_saved_readings_here(self):
        state = self.root / "state"
        (state / "computers").mkdir(parents=True)
        for name in ("c-00000001.json", "c-00000001-costs.json", "c-00000002.json"):
            (state / "computers" / name).write_text("{}")
        with mock.patch.object(check, "state_folder", return_value=state):
            result = check.remove("devbox", "c-00000001")
        self.assertTrue(result["ok"])
        self.assertEqual([path.name for path in (state / "computers").iterdir()], ["c-00000002.json"])



def reading(provider_id: str, account: str = "", used: float = 10, plan: str = "", **fields) -> dict:
    result = usage.base_provider(provider_id)
    result.update(account=account, plan=plan, source="Native reader",
                  windows=[usage.make_window("weekly", "Weekly limit", used, None, usage.SEVEN_DAYS)], **fields)
    return result


def answer(*providers: dict, detected=("claude",), omp=None) -> dict:
    return {"schemaVersion": 1, "providers": list(providers), "installed": ["claude"], "detected": list(detected),
            "omp": omp or {"local": "off", "installed": False}}


class UsageComputerTests(unittest.TestCase):
    """build_payload with this computer's readers and the other computers' answers both stubbed."""
    IDS = {"devbox": "c-00000001", "buildbox": "c-00000002"}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name) / "state"
        for target, value in (("detected_providers", lambda: []), ("installed_providers", lambda: []),
                              ("omp_executable", lambda: None)):
            patcher = mock.patch.object(usage, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def payload(self, mine: dict[str, dict], answers: dict[str, object], ids=("claude", "codex"), proxy=None, **options) -> dict:
        self.read_with_omp = {}

        def run_reader(host, script, args, timeout, **_options):
            self.assertEqual((script, args[0]), ("usage-fetch.py", "--reader"))
            self.read_with_omp[host] = args[args.index("--omp") + 1]
            result = answers[host]
            if isinstance(result, Exception):
                raise result
            return result

        def collect_cliproxy(provider_ids, timeout, url, key_path, healthy):
            # As the real one: accounts read fine here are not asked about, only named by their proxy id.
            self.healthy = healthy
            rows, aliases = json.loads(json.dumps(proxy)), []
            for row in rows:
                skipped = [entry for entry in row["accounts"] if usage.account_email(entry) in healthy.get(row["id"], set())]
                aliases += [{"id": row["id"], "accountId": entry["accountId"], "account": entry["account"]} for entry in skipped]
                row["accounts"] = [entry for entry in row["accounts"] if entry not in skipped]
            return [row for row in rows if row["accounts"]], ["claude"], aliases
        # A provider this computer is not given has no sign-in here.
        mine = {provider_id: mine.get(provider_id) or usage.error_provider(provider_id, "no_credentials", "Not signed in.")
                for provider_id in ids}
        fetchers = {provider_id: (lambda _timeout, value=value, **_: json.loads(json.dumps(value)))
                    for provider_id, value in mine.items()}
        with mock.patch.dict(usage.FETCHERS, fetchers), mock.patch.object(usage.quotatank_remote, "run_reader", run_reader), \
                mock.patch.object(usage, "collect_cliproxy", collect_cliproxy):
            return usage.build_payload(list(ids), 5, self.state,
                                       computers=[(self.IDS[host], host) for host in answers],
                                       proxies=[("p-00000001", "http://127.0.0.1:8317", None)] if proxy is not None else [],
                                       **options)

    def signed_out_of_omp(self, email: str):
        """omp on this computer, signed out of one Claude account."""
        document = {"reports": [], "disabledCredentials": [{"provider": "anthropic", "email": email}]}
        return mock.patch.multiple(usage, omp_executable=lambda: "omp", omp_set_up=lambda: True,
                                   omp_version=lambda *_: "", read_omp_local=lambda *_: ("ok", "", document))

    def proxied(self, *accounts: dict) -> list[dict]:
        """A proxy's result for Claude with these accounts, the way collect_cliproxy lists them."""
        rows = [dict(account, accountId="proxy-" + str(index), origin="proxy") for index, account in enumerate(accounts)]
        return [dict(copy.deepcopy(rows[0]), accounts=rows, accountCount=len(rows))]

    def test_a_proxy_account_read_fine_here_is_shown_once_and_not_queried_again(self):
        payload = self.payload({"claude": reading("claude", "me@example.com", 20, "Max")}, {}, ids=("claude",),
                               proxy=self.proxied(reading("claude", "ME@example.com", 30, "Claude Max")))
        claude = payload["providers"][0]
        self.assertEqual((claude["windows"][0]["used"], claude.get("accounts")), (20, None))
        self.assertEqual(self.healthy, {"claude": {"me@example.com"}})
        self.assertIn("proxy-0", claude["liveIds"], "the proxy's activity names the account shown here")

    def test_a_failed_reading_here_shows_the_proxys_reading_and_a_proxy_only_account_is_added(self):
        expired = dict(reading("claude", "me@example.com", 0), status="error", errorKind="expired", message="Signed out.")
        payload = self.payload({"claude": expired}, {}, ids=("claude",),
                               proxy=self.proxied(reading("claude", "me@example.com", 40), reading("claude", "team@example.com", 5)))
        accounts = payload["providers"][0]["accounts"]
        self.assertEqual([(entry["account"], entry["status"]) for entry in accounts],
                         [("me@example.com", "ok"), ("team@example.com", "ok")])
        self.assertEqual((accounts[0]["standIn"], accounts[0]["notice"]),
                         ({"id": "p-00000001", "name": "CLIProxyAPI", "accountId": "proxy-0"}, "Signed out."),
                         "a reset goes through the proxy under the proxy's id for the account")
        self.assertEqual((accounts[1]["proxy"]["id"], accounts[1]["active"]), ("p-00000001", False))
        self.assertEqual(payload["proxies"][0]["status"], "ok")

    def test_a_failed_reading_here_shows_the_newer_of_its_saved_one_and_the_limits_the_proxy_saw(self):
        self.payload({"codex": reading("codex", "me@example.com", 30)}, {}, ids=("codex",))
        failed = dict(reading("codex", "me@example.com"), status="error", errorKind="network", message="Offline.", windows=[])
        for seen_at, used, stood_in in (("2020-01-01T00:00:00+00:00", 30, False), ("2099-01-01T00:00:00+00:00", 70, True)):
            with self.subTest(seen_at=seen_at):
                seen = dict(reading("codex", "me@example.com", 70), source=usage.CLIPROXY_SEEN_SOURCE, stale=True,
                            readAt=seen_at, fetchedAt=seen_at, errorKind="rate_limited")
                codex = self.payload({"codex": failed}, {}, ids=("codex",), proxy=self.proxied(seen))["providers"][0]
                self.assertEqual((codex["windows"][0]["used"], "standIn" in codex, codex["stale"], codex["notice"]),
                                 (used, stood_in, True, "Offline."))

    def test_limits_a_proxy_saw_keep_their_time_when_the_proxy_stops_answering(self):
        seen_at = "2030-01-15T11:00:00+00:00"
        seen = dict(reading("codex", "me@example.com", 70), source=usage.CLIPROXY_SEEN_SOURCE, stale=True, readAt=seen_at)
        for row, read_at in ((seen, seen_at), (reading("codex", "me@example.com", 20), "2030-01-15T12:00:00Z")):
            marked = usage.mark_computer(row, {"id": "p-00000001", "host": "CLIProxyAPI", "status": "stale", "readAt": "2030-01-15T12:00:00Z"})
            self.assertEqual((marked["stale"], marked["readAt"]), (True, read_at))

    def claude_seen(self, used, seen_at, **extra):
        return dict(reading("claude", "me@example.com", used), source=usage.CLAUDE_PROXY_SOURCE, fetchedAt=seen_at, **extra)

    def test_an_idle_claude_code_gives_way_only_to_limits_the_proxy_saw_later(self):
        saved = reading("claude", "me@example.com", 80, stale=True, readAt="2030-01-15T12:00:00Z", errorKind="idle")
        idle = {"stale": True, "errorKind": "proxy_idle"}
        unused = dict(self.claude_seen(0, "2030-01-15T13:00:00Z"), windows=[], notice="No request yet.")
        for theirs, used in ((self.claude_seen(20, "2030-01-15T11:00:00Z", readAt="2030-01-15T11:00:00Z", **idle), 80),
                             (self.claude_seen(90, "2030-01-15T13:00:00Z", readAt="2030-01-15T13:00:00Z", **idle), 90),
                             (self.claude_seen(95, "2030-01-15T13:30:00Z"), 95), (unused, 80)):
            with self.subTest(used=used, seen=theirs["fetchedAt"]):
                claude = self.payload({"claude": saved}, {}, ids=("claude",), proxy=self.proxied(theirs))["providers"][0]
                self.assertEqual((claude["windows"][0]["used"], "standIn" in claude, bool(claude.get("stale")), claude["notice"]),
                                 (used, used != 80, used != 95, ""))

    def test_the_newer_of_the_status_line_and_the_proxy_is_shown_while_both_are_fresh(self):
        line = reading("claude", "me@example.com", 40, "Claude Pro", fetchedAt="2030-01-15T12:00:00Z")
        for source, seen_at, used in ((usage.CLAUDE_STATUS_SOURCE, "2030-01-15T12:20:00Z", 95), (usage.CLAUDE_STATUS_SOURCE, "2030-01-15T11:50:00Z", 40),
                                      (usage.CLAUDE_PROXY_SOURCE, "2030-01-15T12:20:00Z", 95), (usage.OMP_SOURCE, "2030-01-15T12:20:00Z", 40)):
            with self.subTest(source=source, seen_at=seen_at):
                claude = self.payload({"claude": dict(line, source=source)}, {}, ids=("claude",),
                                      proxy=self.proxied(self.claude_seen(95, seen_at)))["providers"][0]
                self.assertEqual((claude["windows"][0]["used"], claude["plan"]), (used, "Claude Pro"), "a proxy without a plan leaves the plan")
                self.assertEqual(self.healthy, {"claude": {"me@example.com"}} if source == usage.OMP_SOURCE else {})

    def test_a_status_line_reading_keeps_the_fable_limit_the_proxy_saw(self):
        fable = dict(usage.make_window("fable-weekly", "Fable weekly", 95, None, usage.SEVEN_DAYS), seenAt=usage.utc_timestamp("2030-01-15T11:50:00Z"))
        theirs = self.claude_seen(20, "2030-01-15T11:50:00Z")
        theirs["windows"].append(fable)
        other = reading("claude", "work@example.com", 5)
        for source, read_at, used in ((usage.CLAUDE_STATUS_SOURCE, "2030-01-15T12:00:00Z", [40, 95]), (usage.CLAUDE_STATUS_SOURCE, "2030-01-17T12:00:00Z", [40]),
                                      (usage.OMP_SOURCE, "2030-01-15T12:00:00Z", [40])):
            with self.subTest(source=source, read_at=read_at):
                line = dict(reading("claude", "me@example.com", 40, fetchedAt=read_at), source=source)
                claude = self.payload({"claude": line}, {}, ids=("claude",), proxy=self.proxied(theirs, other))["providers"][0]
                self.assertEqual([[window["used"] for window in row["windows"]] for row in (claude, claude["accounts"][0])], [used, used])
                self.assertNotIn("standIn", claude["accounts"][0])
        line = dict(line, source=usage.CLAUDE_STATUS_SOURCE)
        ours = dict(copy.deepcopy(line), accounts=[dict(copy.deepcopy(line), accountId="main", active=True)])
        merged = usage.merge_computer_provider(ours, dict(copy.deepcopy(theirs), proxy={"id": "p-00000001", "name": "CLIProxyAPI"}))
        self.assertEqual([len(row["windows"]) for row in (merged, merged["accounts"][0])], [2, 2], "the summary follows its account")

    def test_a_reset_that_passes_while_the_proxy_is_silent_reads_unused(self):
        seen = self.claude_seen(95, "2020-01-15T11:50:00Z")
        seen["windows"][0]["resetsAt"] = 1579100400
        marked = usage.mark_computer(seen, {"id": "p-00000001", "host": "CLIProxyAPI", "status": "stale", "readAt": "2020-01-15T12:00:00Z"})
        self.assertEqual([(window["used"], window["resetsAt"]) for window in marked["windows"]], [(0, None)])

    def test_a_claude_code_without_limits_shows_the_ones_the_proxy_saw(self):
        silent = dict(reading("claude", "me@example.com"), windows=[], notice="Claude Code reported no usage limits for this account.")
        claude = self.payload({"claude": silent}, {}, ids=("claude",),
                              proxy=self.proxied(self.claude_seen(40, "2030-01-15T13:00:00Z")))["providers"][0]
        self.assertEqual(self.healthy, {}, "the proxy is asked about it")
        self.assertEqual((claude["windows"][0]["used"], claude["standIn"]["name"], claude["notice"]), (40, "CLIProxyAPI", ""))

    def test_a_missing_status_line_is_not_hidden_by_an_unused_proxy_account(self):
        missing = dict(reading("claude", "me@example.com"), status="error", errorKind="statusline", message="Add it.", windows=[])
        unused = dict(self.claude_seen(0, "2030-01-15T13:00:00Z"), windows=[])
        for theirs, status in ((unused, "error"), (self.claude_seen(40, "2030-01-15T13:00:00Z"), "ok")):
            claude = self.payload({"claude": missing}, {}, ids=("claude",), proxy=self.proxied(theirs))["providers"][0]
            self.assertEqual((claude["status"], claude["notice"]), (status, ""), "nothing to set up once the limits are there")

    def test_limits_a_proxy_saw_of_claude_are_no_failure_to_note(self):
        claude = self.payload({}, {"devbox": answer(reading("claude", "me@example.com", 12))}, ids=("claude",),
                              proxy=self.proxied(self.claude_seen(40, "2030-01-15T13:00:00Z")))["providers"][0]
        self.assertEqual((claude["windows"][0]["used"], claude["notice"]), (12, ""))

    def test_claude_limits_a_proxy_saw_go_stale_at_their_own_time(self):
        marked = usage.mark_computer(self.claude_seen(40, "2030-01-15T11:50:00Z"), {
            "id": "p-00000001", "host": "CLIProxyAPI", "status": "stale", "readAt": "2030-01-15T12:00:00Z"})
        self.assertEqual((marked["stale"], marked["readAt"]), (True, "2030-01-15T11:50:00Z"))

    def test_a_proxy_failure_for_an_account_read_fine_elsewhere_is_a_note(self):
        failed = dict(reading("claude", "me@example.com"), status="error", errorKind="http", message="CLIProxyAPI refused it.")
        payload = self.payload({}, {"devbox": answer(reading("claude", "me@example.com", 12))}, ids=("claude",),
                               proxy=self.proxied(failed))
        claude = payload["providers"][0]
        self.assertEqual((claude["status"], claude["computer"]["name"]), ("ok", "devbox"))
        self.assertEqual(claude["notice"], "CLIProxyAPI could not read it: CLIProxyAPI refused it.")

    def test_a_failed_lookup_is_a_note_even_when_the_proxy_saw_limits(self):
        seen = dict(reading("codex", "me@example.com", 70), stale=True, source=usage.CLIPROXY_SEEN_SOURCE, errorKind="http",
                    message="Codex is unavailable.", readAt="2030-01-15T11:00:00+00:00")
        codex = self.payload({}, {"devbox": answer(reading("codex", "me@example.com", 12))}, ids=("codex",),
                             proxy=self.proxied(seen))["providers"][0]
        self.assertEqual((codex["windows"][0]["used"], codex["notice"]), (12, "CLIProxyAPI could not read it: Codex is unavailable."))

    def test_one_account_read_on_two_computers_is_shown_once_from_this_computer(self):
        payload = self.payload({"claude": reading("claude", "me@example.com", 20, "Max")},
                               {"devbox": answer(reading("claude", "ME@example.com", 30, "Max"))}, ids=("claude",))
        claude = payload["providers"][0]
        self.assertNotIn("accounts", claude)
        self.assertEqual(claude["windows"][0]["used"], 20)
        self.assertNotIn("computer", claude)

    def test_requests_on_the_other_computer_name_the_account_shown_here(self):
        there = reading("claude", "me@example.com", 30, "Max", ompAccountId="omp-0123456789ab")
        payload = self.payload({"claude": reading("claude", "me@example.com", 20, "Max")},
                               {"devbox": answer(there)}, ids=("claude",))
        self.assertIn("c-00000001/omp-0123456789ab", payload["providers"][0]["liveIds"])

    def test_another_computers_own_account_is_added_under_its_name(self):
        payload = self.payload({"claude": reading("claude", "me@example.com")},
                               {"devbox": answer(reading("claude", "work@example.com", 55))}, ids=("claude",))
        accounts = payload["providers"][0]["accounts"]
        self.assertEqual([entry["account"] for entry in accounts], ["me@example.com", "work@example.com"])
        self.assertEqual(accounts[1]["computer"], {"id": "c-00000001", "name": "devbox"})
        self.assertEqual(accounts[1]["accountId"], "c-00000001/main", "ids never collide with this computer's")
        self.assertEqual([entry["active"] for entry in accounts], [True, False])

    def test_a_failed_reading_here_shows_the_other_computers_reading_of_that_account(self):
        failed = reading("claude", "me@example.com", status="error", errorKind="network", message="Claude did not answer.")
        payload = self.payload({"claude": failed}, {"devbox": answer(reading("claude", "me@example.com", 42))}, ids=("claude",))
        claude = payload["providers"][0]
        self.assertEqual((claude["status"], claude["windows"][0]["used"]), ("ok", 42))
        self.assertEqual(claude["standIn"], {"id": "c-00000001", "name": "devbox",
                                             "accountId": "c-00000001/" + usage.PRIMARY_ACCOUNT_ID})
        self.assertEqual(claude["notice"], "Claude did not answer.")

    def test_omp_signed_out_here_is_no_notice_while_another_computer_reads_the_account(self):
        with self.signed_out_of_omp("me@example.com"):
            payload = self.payload({}, {"devbox": answer(reading("claude", "me@example.com", 42))}, ids=("claude",), omp_local=True)
        claude = payload["providers"][0]
        self.assertEqual((claude["status"], claude["standIn"]["name"], claude["notice"]), ("ok", "devbox", ""))
        self.assertEqual((payload["omp"]["localAccounts"], payload["omp"]["signedOut"]), (1, 1), "Settings still counts it")

    def test_a_lost_omp_sign_in_names_its_computer(self):
        with self.signed_out_of_omp("me@example.com"):
            here = self.payload({}, {}, ids=("claude",), omp_local=True)
        self.assertEqual(here["providers"][0]["message"], "Signed out of omp on this computer. Sign in again there.")
        there = self.payload({}, {"devbox": answer(here["providers"][0])}, ids=("claude",))
        self.assertEqual(there["providers"][0]["message"], "Signed out of omp on devbox. Sign in again there.")

    def test_omp_is_read_only_on_the_computers_that_name_it(self):
        answers = {"devbox": answer(), "buildbox": answer()}
        self.payload({}, answers, omp_local=True, omp_computers=frozenset({self.IDS["buildbox"]}))
        self.assertEqual(self.read_with_omp, {"devbox": "off", "buildbox": "local"})

    def test_a_stand_in_brings_the_other_readings_subscription_and_drops_this_ones(self):
        failed = reading("claude", "me@example.com", status="error", errorKind="network", message="Claude did not answer.")
        ended = reading("claude", "me@example.com", 42, subscription={"ended": True})
        payload = self.payload({"claude": failed}, {"devbox": answer(ended)}, ids=("claude",))
        self.assertEqual(payload["providers"][0]["subscription"], {"ended": True})
        stale = reading("claude", "me@example.com", 42, stale=True, readAt="2030-01-15T12:00:00Z", subscription={"ended": True})
        payload = self.payload({"claude": stale}, {"devbox": answer(reading("claude", "me@example.com", 42))}, ids=("claude",))
        self.assertNotIn("subscription", payload["providers"][0], "the live reading there is the newer word")

    def test_a_stand_in_is_the_other_reading_whole_apart_from_the_accounts_identity(self):
        # The other computer's reading with every field a reader sets; here a failure with every field a failure sets.
        theirs = usage.mark_subscription_ended(reading("claude", "me@example.com", 42, "Max", credits={
            "label": "Credits", "currency": "USD", "remaining": 5.0, "spendable": 5.0}))
        failed = usage.error_provider("claude", "http", "Claude answered 503.", http_status=503)
        failed["account"] = "me@example.com"
        payload = self.payload({"claude": failed}, {"devbox": answer(copy.deepcopy(theirs))}, ids=("claude",))
        claude = payload["providers"][0]
        for window in claude["windows"]:
            self.assertEqual([used for _stamp, used in window.pop("samples")], [window["used"]], "its use is recorded here")
        fields = (set(theirs) | set(failed)) - {"id", "name", "authCommand", "account", "notice", "history"}
        self.assertEqual({key: claude.get(key) for key in fields}, {key: theirs.get(key) for key in fields})

    def test_two_other_computers_keep_their_own_account_ids_when_this_computer_has_none(self):
        payload = self.payload({}, {"devbox": answer(reading("claude", "me@example.com", 10)),
                                    "buildbox": answer(reading("claude", "work@example.com", 20))}, ids=("claude",))
        accounts = payload["providers"][0]["accounts"]
        self.assertEqual([entry["accountId"] for entry in accounts], ["c-00000001/main", "c-00000002/main"])

    def test_an_account_read_everywhere_keeps_at_most_four_live_ids(self):
        def there(name):
            return answer(reading("claude", "me@example.com", 30, "Max", ompAccountId="omp-" + name))
        payload = self.payload({"claude": reading("claude", "me@example.com", 20, "Max")},
                               {"devbox": there("devbox"), "buildbox": there("buildbox")}, ids=("claude",),
                               proxy=self.proxied(reading("claude", "me@example.com", 30)))
        self.assertEqual(payload["providers"][0]["liveIds"],
                         ["c-00000001/main", "c-00000001/omp-devbox", "c-00000002/main", "c-00000002/omp-buildbox"])

    def test_a_computer_ssh_cannot_even_start_for_costs_only_that_computer(self):
        payload = self.payload({"claude": reading("claude", "me@example.com", 20)},
                               {"devbox": PermissionError("runtime folder")}, ids=("claude",))
        self.assertEqual((payload["providers"][0]["status"], payload["computers"][0]["status"]), ("ok", "error"))
        self.assertEqual(payload["computers"][0]["message"], "Could not start ssh for devbox on this computer.")

    def test_not_set_up_contributes_nothing_when_another_source_has_the_provider(self):
        missing = usage.error_provider("codex", "no_credentials", "Codex is not signed in.")
        payload = self.payload({"codex": missing, "claude": reading("claude", "me@example.com")},
                               {"devbox": answer(reading("codex", "dev@example.com", 5),
                                                 usage.error_provider("claude", "cli_unavailable", "No claude here."))})
        claude, codex = payload["providers"]
        self.assertEqual((codex["status"], codex["computer"]["name"]), ("ok", "devbox"), "devbox's Codex replaces it")
        self.assertEqual(claude["account"], "me@example.com")
        self.assertNotIn("accounts", claude, "devbox without Claude adds no failed row")

    def test_a_computer_that_stops_answering_shows_its_last_readings_as_stale(self):
        self.payload({}, {"devbox": answer(reading("codex", "dev@example.com", 5))}, ids=("codex",))
        down = remote.RemoteFailure("unreachable", "devbox cannot be reached from here: is it on and online?")
        payload = self.payload({}, {"devbox": down}, ids=("codex",))
        codex = payload["providers"][0]
        self.assertTrue(codex["stale"])
        self.assertEqual(codex["status"], "ok", "a stale reading is never a failure")
        computer = payload["computers"][0]
        self.assertEqual((computer["status"], computer["kind"]), ("stale", "unreachable"))
        self.assertEqual(codex["readAt"], computer["readAt"])
        never = self.payload({}, {"buildbox": remote.RemoteFailure("auth", "buildbox did not accept…", "ssh-copy-id buildbox")},
                             ids=("codex",))
        self.assertEqual((never["computers"][0]["status"], never["computers"][0]["fix"]), ("error", "ssh-copy-id buildbox"))
        self.assertEqual([provider["errorKind"] for provider in never["providers"]], ["no_credentials"],
                         "with no other source, this computer's own reading stays")

    def test_omp_switched_off_for_a_computer_that_does_not_answer_drops_what_omp_read_there(self):
        report = lambda provider, email: {"provider": provider, "metadata": {"email": email}, "limits": []}
        document = {"reports": [report("anthropic", "me@example.com"), report("anthropic", "omp@example.com"),
                                report("openai-codex", "dev@example.com")], "disabledCredentials": []}
        down = remote.RemoteFailure("unreachable", "devbox cannot be reached from here: is it on and online?")
        on = frozenset({self.IDS["devbox"]})
        accounts = lambda payload: {provider["id"]: [entry["account"] for entry in usage.readings_of(provider)]
                                    for provider in payload["providers"]}
        failed = reading("claude", "me@example.com", status="error", errorKind="network", message="Claude did not answer.")
        signed_out = usage.error_provider("codex", "no_credentials", "Codex is not signed in.")
        two = [dict(reading("claude", email), accountId=email, active=email.startswith("me"), origin="omarchy")
               for email in ("me@example.com", "work@example.com")]
        for name, claude, own in (("its own sign-in", reading("claude", "me@example.com", 42), ["me@example.com"]),
                                  ("two logins", usage.summarize_accounts(two, 0), ["me@example.com", "work@example.com"]),
                                  ("a failed sign-in omp stood in for", failed, [""])):
            with self.subTest(name):
                providers, _count, read = usage.merge_omp_safely([claude, signed_out], ["claude", "codex"], ("ok", "", document))
                self.assertEqual(read[0], "ok")
                there = answer(*providers, omp={"local": "ok", "installed": True, "localAccounts": 3, "signedOut": 0})
                before = accounts(self.payload({}, {"devbox": there}, omp_computers=on))
                self.assertIn("omp@example.com", before["claude"])
                self.assertEqual(before["codex"], ["dev@example.com"])

                payload = self.payload({}, {"devbox": down})
                self.assertEqual(accounts(payload), {"claude": own, "codex": [""]})
                self.assertNotIn('"omp', json.dumps(payload["providers"]), "no origin, id or source of omp's is left")
                self.assertEqual(payload["computers"][0]["omp"], {"local": "off", "installed": True})
                self.assertEqual(accounts(self.payload({}, {"devbox": down}, omp_computers=on)), before, "on again, they are back")

    def test_a_stand_in_is_recorded_as_the_accounts_use_and_a_stale_reading_is_not(self):
        there = {"id": "c-00000001", "name": "devbox"}
        stamp = 1_900_000_000
        usage.update_and_attach_history([reading("codex", "dev@example.com", 5)], self.state, now=stamp)
        for step, used in ((1, 7), (2, 9)):
            stale = reading("codex", "dev@example.com", 5, stale=True, readAt="2030-01-15T12:00:00Z")
            old = reading("kimi", "me@example.com", 5, stale=True, readAt="2030-01-15T12:00:00Z", standIn=there)
            stood_in = reading("claude", "me@example.com", used, standIn=there)
            usage.update_and_attach_history([stale, old, stood_in], self.state, now=stamp + step * 600)
        history = json.loads((self.state / "history.json").read_text())
        self.assertEqual([row[0] for row in history["providers"]["codex"]], [stamp], "only the fresh reading counts")
        self.assertEqual(history["providers"].get("kimi", []), [], "nor does another computer's last reading")
        self.assertEqual(stood_in["windows"][0]["samples"], [[stamp + 600, 7], [stamp + 1200, 9]])
        self.assertEqual(stood_in["activity"]["lastIncreaseAt"], stamp + 1200)

    def test_a_stand_in_with_another_plan_is_not_the_accounts_use(self):
        """One email, two subscriptions: the failed sign-in does not say which one it is."""
        there = {"id": "c-00000001", "name": "devbox"}
        stamp = 1_900_000_000
        usage.update_and_attach_history([reading("codex", "dev@example.com", 10, "Plus")], self.state, now=stamp)
        for step, plan, used in ((1, "Team", 80), (150, "Team", 85), (151, "Plus", 11)):  # past the saved reading's day
            usage.update_and_attach_history([reading("codex", "dev@example.com", used, plan, standIn=there)], self.state,
                                            now=stamp + step * 600)
        history = json.loads((self.state / "history.json").read_text())
        self.assertEqual([row[1] for row in history["windows"]["codex"]["weekly"]], [10, 11])

    def test_whose_use_a_stand_in_is_after_an_update_and_after_another_login(self):
        there = {"id": "c-00000001", "name": "devbox"}
        stamp = 1_900_000_000
        path = self.state / "history.json"

        def read(minutes, *fields, **named):
            usage.update_and_attach_history([reading("codex", *fields, **named)], self.state, now=stamp + minutes * 60)
            return [row[1] for row in json.loads(path.read_text())["windows"]["codex"]["weekly"]]

        read(0, "dev@example.com", 10, "Plus")
        history = json.loads(path.read_text())
        del history["owners"], history["resets"]  # as 3.4 left it
        path.write_text(json.dumps(history))
        self.assertEqual(read(10, "dev@example.com", 80, "Team", standIn=there), [10])
        self.assertEqual(read(20, "work@example.com", 20), [10, 20], "another login, whose plan is not known")
        self.assertEqual(read(30, "work@example.com", 26, "Pro", standIn=there), [10, 20, 26], "it has not the first one's plan")

    def test_a_saved_reading_omp_made_goes_with_its_switch(self):
        """Offline, with omp off where it made the reading: only the other sources' last readings come back."""
        def here(status, **fields):
            entry = reading("claude", "me@example.com", 20, status=status, accountId="main", origin="signin", **fields)
            return entry
        failure = {"errorKind": "network", "message": "Claude did not answer."}
        for computer, on in (({}, frozenset({"c-00000001"})), ({"computer": {"id": "c-00000001", "name": "devbox"}}, frozenset({""}))):
            for omp_read_on, expected in ((on, ["main"]), (on | {"", "c-00000001"}, ["main", "omp-1"])):
                with self.subTest(computer=computer, on=omp_read_on), tempfile.TemporaryDirectory() as folder:
                    omp = reading("claude", "work@example.com", 30, accountId="omp-1", origin="omp", **computer)
                    usage.update_and_attach_history([usage.summarize_accounts([here("ok", active=True), omp], 0)],
                                                    Path(folder), now=1_900_000_000)
                    failed = usage.error_provider("claude", "network", failure["message"])
                    usage.update_and_attach_history([failed], Path(folder), now=1_900_000_600, omp_read_on=omp_read_on)
                    self.assertEqual([entry["accountId"] for entry in failed["accounts"]], expected)

    def test_detected_providers_include_every_computers(self):
        payload = self.payload({}, {"devbox": answer(detected=("codex", "kimi"))}, ids=("codex",))
        self.assertEqual(payload["detected"], ["codex", "kimi"])

    def test_a_reader_reads_no_history_and_no_other_computer(self):
        with mock.patch.object(usage, "update_and_attach_history") as history, \
                mock.patch.object(usage.quotatank_remote, "run_reader") as reader:
            payload = usage.build_payload(["codex"], 5, self.state, computers=[("c-00000001", "devbox")], reader=True)
        history.assert_not_called()
        reader.assert_not_called()
        self.assertNotIn("computers", payload)


class CostComputerTests(unittest.TestCase):
    NOW = 1_894_708_800_000

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.state = root / "state"
        environment = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(root / "claude"), "CODEX_HOME": str(root / "codex"),
                                                   "OMP_SESSIONS_DIR": str(root / "omp"), "XDG_DATA_HOME": str(root / "data")})
        environment.start()
        self.addCleanup(environment.stop)
        self.rates = ({}, {"status": "notNeeded", "source": "", "fetchedAt": None, "knownModels": 0, "message": ""})

    def record(self, hours_ago: float, key: str) -> list:
        return costs.serialize_record(costs.UsageRecord(
            provider="claude", timestamp_ms=int(self.NOW - hours_ago * 3_600_000), model="claude-sonnet-4-5",
            session_id="s1", uncached_input=100, cached_input=0, cache_creation=0, output=50, reasoning=0,
            reported_cost_usd=None, dedupe_key=key))

    def payload(self, result, days: int = 7) -> dict:
        self.reads = getattr(self, "reads", [])
        def run_reader(host, script, args, timeout, **_options):
            self.assertEqual((script, args[0]), ("cost-fetch.py", "--records"))
            self.reads.append(args)
            if isinstance(result, Exception):
                raise result
            return result
        with mock.patch.object(costs.quotatank_remote, "run_reader", run_reader):
            return costs.build_payload(["claude"], days, 1, self.state, now_ms=self.NOW, zone_name="UTC",
                                       rates_override=self.rates, computers=[("c-00000001", "devbox")])

    def age_saved_reading(self) -> None:
        """As if the next refresh came after the last reading stopped being reused."""
        path = self.state / "computers" / "c-00000001-costs.json"
        saved = json.loads(path.read_text())
        saved["readAt"] -= (costs.COMPUTER_REUSE_SECONDS + 1) * 1000
        path.write_text(json.dumps(saved))

    def test_a_period_switch_reuses_the_last_reading_and_a_later_refresh_reads_again(self):
        answer = {"schemaVersion": 1, "records": [self.record(2, "a"), self.record(24 * 9, "b")]}
        week = self.payload(answer, 7)
        self.assertIn("30", self.reads[0], "one reading serves every period")
        day, month = self.payload(answer, 1), self.payload(answer, 30)
        self.assertEqual(len(self.reads), 1, "switching period does not wait on ssh again")
        self.assertEqual([p["totals"]["records"] for p in (day, week, month)], [1, 1, 2])
        self.age_saved_reading()
        self.payload(answer, 7)
        self.assertEqual(len(self.reads), 2)

    def test_a_computer_still_on_its_first_read_says_so(self):
        message = "Reading this history for the first time: 40% so far. The rest follows over the next refreshes."
        payload = self.payload({"schemaVersion": 1, "records": [self.record(2, "a")],
                                "coverage": [{"id": "omp", "status": "partial", "message": message},
                                             {"id": "claude", "status": "missing", "message": "No local transcript directory was found."}]})
        computer = next(source for source in payload["sources"] if source["id"] == "c-00000001")
        self.assertEqual((computer["status"], computer["included"]), ("partial", True))
        self.assertEqual(computer["message"], "devbox: " + message)
        self.assertEqual(payload["totals"]["records"], 1)

    def test_a_reader_sends_grouped_rows_that_add_up_to_its_records(self):
        def usage(minute: int, key: str | None, model: str = "claude-sonnet-4-5", origin: str = "omp",
                  reported: float | None = None) -> costs.UsageRecord:
            return costs.UsageRecord("claude", self.NOW - 3_600_000 + minute * 60_000, model, "s1", 100, 10, 5, 50, 0,
                                     reported, key, origin=origin, project="web-shop", agent="main")
        records = [usage(0, "a"), usage(1, "b"), usage(1, "a"),  # a copy of "a" counts once
                   usage(2, None, "claude-opus-4-6"), usage(9, "c"),  # another model; the next five minutes
                   usage(3, "d", origin="opencode", reported=0.25), usage(4, "e", origin="opencode", reported=0.5)]
        coverage = [{"id": "omp", "status": "ok", "message": ""}, {"id": "opencode", "status": "ok", "message": ""}]
        with mock.patch.object(costs, "scan_transcripts", return_value=(records, coverage)):
            answer = costs.build_payload(["claude", "opencode"], 30, 1, self.state, now_ms=self.NOW,
                                         zone_name="UTC", records_only=True)
        rows = [costs.deserialize_record(row) for row in answer["records"]]
        self.assertEqual(len(rows), 4)
        rates = {"claude-sonnet-4-5": (1e-6, 2e-6, 1e-7, 3e-6), "claude-opus-4-6": (5e-6, 9e-6, 5e-7, 6e-6)}
        grouped, raw = (costs.aggregate_usage(batch, ["claude"], 30, self.NOW, rates, "UTC")["totals"]
                        for batch in (rows, records))
        for field in ("records", "totalTokens", "pricedRecords", "providerReportedRecords"):
            self.assertEqual(grouped[field], raw[field], field)
        self.assertAlmostEqual(grouped["costUsd"], raw["costUsd"], places=12)
        self.assertEqual(grouped["records"], 6)

    def test_another_computers_records_count_in_totals_the_heatmap_and_the_comparison(self):
        payload = self.payload({"schemaVersion": 1, "records": [self.record(2, "a"), self.record(2, "a"),
                                                                 self.record(24 * 9, "b")]})
        self.assertEqual(payload["totals"]["records"], 1, "a repeated record counts once; an older one is not this period's")
        self.assertEqual(sum(sum(row) for row in payload["heatmap"]["records"]), 1)
        self.assertEqual(payload["previous"]["records"], 1, "the record before the period is compared")
        computer = next(source for source in payload["sources"] if source["id"] == "c-00000001")
        self.assertEqual((computer["kind"], computer["name"], computer["status"], computer["included"]),
                         ("computer", "devbox", "ok", True))

    def test_a_computer_that_stops_answering_still_counts_its_last_records(self):
        self.payload({"schemaVersion": 1, "records": [self.record(2, "a")]})
        self.age_saved_reading()
        payload = self.payload(remote.RemoteFailure("unreachable", "devbox cannot be reached from here."))
        computer = next(source for source in payload["sources"] if source["id"] == "c-00000001")
        self.assertEqual((computer["status"], computer["included"]), ("stale", True))
        self.assertIn("devbox is not answering", computer["message"])
        self.assertEqual(payload["totals"]["records"], 1)

    def test_without_saved_records_a_silent_computer_is_left_out_and_named(self):
        payload = self.payload(remote.RemoteFailure("auth", "devbox did not accept this computer's SSH key."))
        computer = next(source for source in payload["sources"] if source["id"] == "c-00000001")
        self.assertEqual((computer["status"], computer["included"]), ("failed", False))
        self.assertEqual(payload["totals"]["records"], 0)

    def test_a_reader_prints_its_records_for_the_whole_window(self):
        payload = costs.build_payload(["claude"], 7, 1, self.state, now_ms=self.NOW, zone_name="UTC", records_only=True)
        self.assertEqual(set(payload), {"schemaVersion", "records", "coverage"})
        self.assertEqual(payload["records"], [])


if __name__ == "__main__":
    unittest.main()
