"""The Claude Code status line hook, run as Claude Code runs it: what it records, what it leaves alone, and that the
status line the user had before still gets Claude Code's input and still is the status line."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "scripts" / "claude-statusline.py"
sys.path.insert(0, str(HOOK.parent))
from quotatank_common import claude_status_record_name  # noqa: E402


class StatusLineHookTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.state = self.root / "state"
        self.write_account(self.home / ".claude.json", "Dev@Example.com")
        self.resets_at = int(time.time()) + 3600

    @staticmethod
    def write_account(path: Path, email: str) -> None:
        path.write_text(json.dumps({"oauthAccount": {"emailAddress": email, "accountUuid": "uuid-1"}}))

    def status(self, five_hour: object = 42.5, seven_day: object = 7) -> dict:
        return {"session_id": "session-1", "version": "2.1.400", "rate_limits": {
            "five_hour": {"used_percentage": five_hour, "resets_at": self.resets_at},
            "seven_day": {"used_percentage": seven_day, "resets_at": self.resets_at + 86_400}}}

    def run_hook(self, data: bytes | dict, *command: str, env: dict | None = None) -> subprocess.CompletedProcess:
        environment = {"PATH": os.environ["PATH"], "HOME": str(self.home), **(env or {})}
        payload = data if isinstance(data, bytes) else json.dumps(data).encode()
        argv = [sys.executable, str(HOOK), "--state-dir", str(self.state), *(["--", *command] if command else [])]
        return subprocess.run(argv, input=payload, env=environment, capture_output=True, timeout=30)

    def record_path(self, email: str = "Dev@Example.com", folder: str = "") -> Path:
        return self.state / "claude-status" / claude_status_record_name(email, folder)

    def records(self) -> list[Path]:
        folder = self.state / "claude-status"
        return sorted(folder.iterdir()) if folder.exists() else []

    def test_a_report_is_recorded_for_the_signed_in_account(self) -> None:
        done = self.run_hook(self.status(five_hour=130, seven_day=-5))
        self.assertEqual((done.returncode, done.stdout), (0, b""))
        record = json.loads(self.record_path().read_text())
        self.assertLessEqual(abs(record.pop("recordedAt") - time.time()), 30)
        self.assertEqual(record, {
            "schemaVersion": 1, "email": "Dev@Example.com", "accountUuid": "uuid-1",
            "configDir": os.path.realpath(self.home / ".claude"), "claudeVersion": "2.1.400",
            "windows": {"five_hour": {"used": 100, "resetsAt": self.resets_at},
                        "seven_day": {"used": 0, "resetsAt": self.resets_at + 86_400}}})
        self.assertEqual(self.record_path().stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.record_path().parent.stat().st_mode & 0o777, 0o700)

    def test_an_unchanged_report_is_not_rewritten_but_a_change_is(self) -> None:
        self.run_hook(self.status())
        first = json.loads(self.record_path().read_text())["recordedAt"]
        time.sleep(0.05)
        self.run_hook(self.status())
        self.assertEqual(json.loads(self.record_path().read_text())["recordedAt"], first)
        self.run_hook(self.status(five_hour=43))
        changed = json.loads(self.record_path().read_text())
        self.assertGreater(changed["recordedAt"], first)
        self.assertEqual(changed["windows"]["five_hour"]["used"], 43)

    def test_the_previous_status_line_gets_the_same_input_and_stays_the_status_line(self) -> None:
        for data in (json.dumps(self.status()).encode(), b"not json"):
            with self.subTest(data=data[:8]):
                done = self.run_hook(data, "sh", "-c", 'cat; printf "|line"; echo warning >&2; exit 3')
                self.assertEqual((done.returncode, done.stdout, done.stderr), (3, data + b"|line", b"warning\n"))
        self.assertEqual(len(self.records()), 1, "the report was recorded; the text that is not JSON was not")

    def test_a_previous_command_that_cannot_start_fails_as_a_shell_would(self) -> None:
        done = self.run_hook(self.status(), str(self.root / "missing-command"))
        self.assertEqual((done.returncode, done.stdout), (127, b""))
        self.assertTrue(self.record_path().is_file())

    def test_reports_without_usable_limits_record_nothing(self) -> None:
        resets = str(self.resets_at).encode()
        reports = (
            b"{}",  # an API key or a session before its first response: no rate_limits
            json.dumps({"rate_limits": {"five_hour": {"used_percentage": "50", "resets_at": self.resets_at}}}).encode(),
            json.dumps({"rate_limits": {"five_hour": {"used_percentage": True, "resets_at": self.resets_at}}}).encode(),
            json.dumps({"rate_limits": {"five_hour": {"used_percentage": 50, "resets_at": 2 ** 40}}}).encode(),
            json.dumps({"rate_limits": {"five_hour": {"used_percentage": 50, "resets_at": "soon"}}}).encode(),
            b'{"rate_limits": {"five_hour": {"used_percentage": NaN, "resets_at": ' + resets + b"}}}",
            b"[" * 100_000,
            b" " * (4 * 1024 * 1024) + json.dumps(self.status()).encode(),
        )
        for data in reports:
            with self.subTest(data=data[:40]):
                done = self.run_hook(data)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))
        self.assertEqual(self.records(), [])

    def test_claude_config_dir_names_the_folder_and_its_account_file(self) -> None:
        work = self.root / "work"
        work.mkdir()
        self.write_account(work / ".claude.json", "work@example.com")
        self.run_hook(self.status(), env={"CLAUDE_CONFIG_DIR": str(work)})
        record = json.loads(self.record_path("work@example.com").read_text())
        self.assertEqual((record["email"], record["configDir"]), ("work@example.com", os.path.realpath(work)))
        self.run_hook(self.status(), env={"CLAUDE_CONFIG_DIR": ""})
        self.assertEqual(json.loads(self.record_path().read_text())["email"], "Dev@Example.com")

    def test_a_sign_in_that_names_no_email_is_recorded_by_its_folder(self) -> None:
        (self.home / ".claude.json").unlink()
        self.run_hook(self.status())
        record = json.loads(self.record_path("", os.path.realpath(self.home / ".claude")).read_text())
        self.assertEqual((record["email"], record["accountUuid"]), ("", ""))

    def test_an_account_file_that_is_not_a_regular_file_is_never_waited_on(self) -> None:
        (self.home / ".claude.json").unlink()
        os.mkfifo(self.home / ".claude.json")
        done = self.run_hook(self.status())
        self.assertEqual(done.returncode, 0)
        self.assertTrue(self.record_path("", os.path.realpath(self.home / ".claude")).is_file())

    def test_a_link_at_the_record_path_is_replaced_never_followed(self) -> None:
        outside = self.root / "outside.json"
        outside.write_text("keep")
        self.record_path().parent.mkdir(parents=True, mode=0o700)
        self.record_path().symlink_to(outside)
        self.run_hook(self.status())
        self.assertEqual(outside.read_text(), "keep")
        self.assertFalse(self.record_path().is_symlink())
        self.assertEqual(json.loads(self.record_path().read_text())["windows"]["five_hour"]["used"], 42.5)


if __name__ == "__main__":
    unittest.main()
