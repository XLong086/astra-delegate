"""Distribution boundary, clean upgrades, two host layouts and offline entry."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import install  # noqa: E402


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name).resolve() / "fresh room"
        self.project.mkdir()

    def invoke(self, host, *args, status=0):
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(ROOT / "install.py"),
                host,
                "--project",
                str(self.project),
                *args,
            ],
            timeout=10,
            capture_output=True,
        )
        self.assertEqual(result.returncode, status, result.stderr[:100])
        if status == 0:
            return json.loads(result.stdout)["result"]
        return None

    def test_explicit_layout_idempotence_and_uninstall(self):
        for host, folder in (("codex", ".agents"), ("claude", ".claude")):
            self.assertEqual(self.invoke(host, "--dry-run"), "ready")
            self.assertFalse((self.project / folder).exists())
            self.assertEqual(self.invoke(host), "installed")
            target = self.project / folder / "skills" / "astra-delegate"
            self.assertEqual(self.invoke(host), "already installed")
            actual = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
            self.assertEqual(actual, set(install.FILES))
            sample = subprocess.check_output(
                [sys.executable, "-I", "-B", str(target / "scripts/astra.py"), "demo"],
                timeout=10,
                cwd=self.project,
            )
            self.assertEqual(len(json.loads(sample)["cases"]), 6)
            shutil.rmtree(target)
            self.assertFalse(target.exists())

    def test_preserve_edits_and_unknown_neighbors(self):
        self.invoke("codex")
        path = self.project / ".agents/skills/astra-delegate/SKILL.md"
        path.write_text("local draft", encoding="utf-8")
        self.invoke("codex", status=2)
        self.assertEqual(path.read_text(encoding="utf-8"), "local draft")
        self.invoke("claude")
        extra = self.project / ".claude/skills/astra-delegate/notes.md"
        extra.write_text("notes", encoding="utf-8")
        self.invoke("claude", status=2)
        self.assertEqual(extra.read_text(encoding="utf-8"), "notes")

    @unittest.skipUnless(os.name == "posix", "POSIX link check")
    def test_no_link_install(self):
        other = self.project / "other"
        other.mkdir()
        (self.project / ".claude").symlink_to(other)
        self.invoke("claude", status=2)
        self.assertFalse(list(other.iterdir()))

    def test_payload_completeness(self):
        root = ROOT / "skills/astra-delegate"
        files = {
            p.relative_to(root).as_posix()
            for p in root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        }
        self.assertEqual(files, set(install.FILES))
        for f in install.FILES:
            self.assertFalse((root / f).is_symlink())
        manifest = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], root.name)
        version = (
            subprocess.check_output(
                [sys.executable, "-I", "-B", str(root / "scripts/astra.py"), "--version"],
                timeout=10,
            )
            .decode()
            .strip()
        )
        self.assertEqual(manifest["version"], version)

    def test_offline_markup(self):
        class Audit(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids = set()
                self.remote = []
                self.sources = []
                self.csp = ""

            def handle_starttag(self, tag, attrs):
                values = dict(attrs)
                if "id" in values:
                    if values["id"] in self.ids:
                        raise AssertionError("duplicate identifier")
                    self.ids.add(values["id"])
                if values.get("http-equiv", "").lower() == "content-security-policy":
                    self.csp = values["content"]
                for key in ("src", "href", "action"):
                    if values.get(key):
                        self.sources.append(values[key])

        parser = Audit()
        parser.feed((ROOT / "start.html").read_text(encoding="utf-8"))
        self.assertEqual(parser.sources, [])
        self.assertIn("connect-src 'none'", parser.csp)
        self.assertIn("form-action 'none'", parser.csp)
        self.assertTrue({"write", "carry", "studio"} <= parser.ids)
