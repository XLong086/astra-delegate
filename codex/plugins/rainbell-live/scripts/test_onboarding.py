import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch, call

import onboarding as o


class Onboarding(unittest.TestCase):
    def setUp(self):
        out = redirect_stdout(io.StringIO())
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)
        self.open, self.choose, self.apply = [
            self.enter(mock) for mock in (
                patch.object(o, "_open"), patch.object(o.consent, "choose"),
                patch.object(o.global_rules, "apply", return_value={"enabled": True, "target": "AGENTS.md"}))]

    def enter(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def test_independent_choices(self):
        for learn in (False, True):
            for rules in (False, True):
                with self.subTest(learn=learn, rules=rules), tempfile.TemporaryDirectory() as tmp:
                    self.apply.reset_mock()
                    self.open.reset_mock()
                    base = Path(tmp)
                    self.choose.return_value = learn, rules
                    o.start(base, {"initialized": False}, "draft")
                    self.assertEqual(self.apply.call_args_list, [
                        call("enable", consent=True), call("status")] if rules else [])
                    self.assertEqual(self.open.call_args_list, [call("draft", base)] if learn else [])
                    self.assertEqual((base / "setup-opened").exists(), learn)

    def test_prior_setup_never_reconsents(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for enabled in (True, False):
                o.start(base, {"initialized": True, "enabled": enabled}, "draft")
            (base / "setup-opened").touch()
            o.start(base, {"initialized": False}, "draft")
            self.choose.assert_not_called()
            self.apply.assert_not_called()
            self.open.assert_not_called()

    def test_scopes_fail_independently(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.choose.return_value = True, True
            self.apply.side_effect = RuntimeError("conflict")
            self.open.side_effect = OSError("no desktop")
            o.start(Path(tmp), {"initialized": False}, "draft")
            self.open.assert_called_once()
            self.assertFalse((Path(tmp) / "setup-opened").exists())
