"""Exercise only synthetic profiles and private, disposable backup folders."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import bank
import global_rules as rules
import source


class GlobalRulesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.home = root / ".codex"
        self.home.mkdir(mode=0o700)
        self.p = self.home / "AGENTS.md"
        self.override = self.home / "AGENTS.override.md"
        self.base = root / "Rainbell-Plugin"
        self.backups = self.base / "rules-backups"
        for ctx in (patch.object(source, "HOME", self.home),
                    patch.object(bank, "ROOT", root / "Rainbell"),
                    patch.dict(os.environ, {"CODEX_HOME": str(self.home)})):
            ctx.start()
            self.addCleanup(ctx.stop)

    def enable(self):
        return rules.apply("enable", consent=True)

    def disable(self):
        return rules.apply("disable", consent=True)

    def test_explicit_consent_only(self):
        self.assertFalse(rules.apply("status")["enabled"])
        for action in ("enable", "disable"):
            for value in (False, None, 1, "yes"):
                with self.assertRaisesRegex(RuntimeError, "consent_required"):
                    rules.apply(action, value)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertFalse(self.base.exists())

    def test_empty_and_missing_restored_exactly(self):
        for initial in (None, b""):
            if initial is not None:
                self.p.write_bytes(initial)
            self.assertTrue(self.enable()["changed"])
            self.assertFalse(self.enable()["changed"])
            self.assertTrue(rules.apply("status")["enabled"])
            text = self.p.read_text(encoding="utf-8")
            self.assertIn("rainbell-live:recall", text)
            self.assertIn("task_state=ACTIVE", text)
            self.assertTrue(self.disable()["changed"])
            self.assertFalse(self.disable()["changed"])
            self.assertEqual(self.p.read_bytes() if self.p.exists() else None, initial)
        self.assertFalse(bank.ROOT.exists())

    def test_existing_bytes_backup_permissions_later_edits(self):
        data = b"\xef\xbb\xbf# Test\r\n" + "原有规则".encode()
        self.p.write_bytes(data)
        if os.name != "nt":
            self.p.chmod(0o640)
        self.enable()
        body = self.p.read_bytes()
        self.assertTrue(body.startswith(data))
        self.assertNotIn(b"\n", body.replace(b"\r\n", b""))
        self.assertFalse(self.enable()["changed"])
        backups = list(self.backups.glob("*.bak"))
        self.assertEqual(len(backups), 1)
        bank.private(backups[0])
        self.assertEqual(backups[0].read_bytes(), data)
        self.p.write_bytes(body.replace(b"Test", b"Edited") + b"\r\n# Added\r\n")
        self.disable()
        self.assertEqual(self.p.read_bytes(), data.replace(b"Test", b"Edited") + b"\r\n# Added\r\n")
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.p.stat().st_mode), 0o640)

    def test_override_and_shadowed_cleanup(self):
        self.p.write_bytes(b"original")
        self.override.write_bytes(b"override")
        self.assertEqual(self.enable()["target"], "AGENTS.override.md")
        self.assertEqual(self.p.read_bytes(), b"original")
        self.disable()
        self.assertEqual(self.override.read_bytes(), b"override")
        self.override.write_bytes(b"  \n")
        self.assertEqual(self.enable()["target"], "AGENTS.md")
        self.override.write_bytes(b"new override")
        self.assertEqual(rules.apply("status")["status"], "shadowed")
        with self.assertRaisesRegex(RuntimeError, "rules_shadowed"):
            self.enable()
        self.disable()
        self.assertEqual(self.override.read_bytes(), b"new override")
        self.assertEqual(self.p.read_bytes(), b"original")

    def test_no_overwrite_of_custom_or_damaged_rules(self):
        self.p.write_bytes(b"already uses rainbell-live:recall")
        self.assertEqual(rules.apply("status")["status"], "custom")
        with self.assertRaisesRegex(RuntimeError, "custom_rules"):
            self.enable()
        self.assertFalse(self.disable()["changed"])
        self.p.write_bytes(b"# global")
        self.enable()
        approved = self.p.read_bytes()
        for edited in (approved.replace(b"ACTIVE", b"other"), approved * 2, approved[:-12]):
            self.p.write_bytes(edited)
            for fn in (self.enable, self.disable):
                with self.assertRaisesRegex(RuntimeError, "rules_conflict"):
                    fn()
                self.assertEqual(self.p.read_bytes(), edited)

    def test_unsupported_content(self):
        for blob in (b"\xff", b"abc\x00", b"x" * 32768):
            self.p.write_bytes(blob)
            with self.assertRaises(RuntimeError):
                self.enable()
            self.assertEqual(self.p.read_bytes(), blob)

    def test_hard_link_and_directory(self):
        self.p.mkdir()
        with self.assertRaises(RuntimeError):
            self.enable()
        self.p.rmdir()
        other = self.home / "source"
        other.write_bytes(b"untouched")
        os.link(other, self.p)
        with self.assertRaises(RuntimeError):
            self.enable()
        self.assertEqual(other.read_bytes(), b"untouched")

    @unittest.skipIf(os.name == "nt", "Windows symlink creation requires a privilege")
    def test_symlink_and_read_only(self):
        self.p.symlink_to(self.home / "missing")
        with self.assertRaises(RuntimeError):
            self.enable()
        self.p.unlink()
        self.p.write_bytes(b"mine")
        self.p.chmod(0o400)
        with self.assertRaises(RuntimeError):
            self.enable()
        self.assertEqual(self.p.read_bytes(), b"mine")

    def test_racing_user_edit(self):
        self.p.write_bytes(b"draft")

        def edited(*args):
            self.p.write_bytes(b"newer")

        with patch.object(rules, "_backup", side_effect=edited):
            with self.assertRaisesRegex(RuntimeError, "rules_changed"):
                self.enable()
        self.assertEqual(self.p.read_bytes(), b"newer")

    def test_cli(self):
        root = str(self.home.parent)
        env = dict(os.environ, HOME=root, USERPROFILE=root, LOCALAPPDATA=root)
        if os.name != "nt":
            # open the same synthetic default profile as source.HOME
            (self.home.parent / "Library/Application Support").mkdir(parents=True)
        cmd = [sys.executable, "-X", "utf8", "-I", "-B", str(Path(rules.__file__).resolve())]
        for args, code, expected in [
            (["enable"], 2, None),
            (["enable", "--consent"], 0, True),
            (["status"], 0, True),
            (["disable", "--consent"], 0, False)
        ]:
            result = subprocess.run(cmd + args, env=env, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
            self.assertIs(json.loads(result.stdout).get("enabled"), expected)
        self.assertFalse(self.p.exists())


if __name__ == "__main__":
    unittest.main()
