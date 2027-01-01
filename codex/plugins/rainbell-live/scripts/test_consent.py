"""Offline first-run permission checks. Never display a dialog or invoke setup."""
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import consent


class Consent(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    @patch.object(sys, "stdout")
    @patch.object(sys, "stdin")
    def test_independent_and_fail_closed(self, inp, out):
        out.isatty.return_value = inp.isatty.return_value = True
        for platform in ("darwin", "win32"):
            for token, expected in ((b"10\n", (True, False)), (b"01\r\n", (False, True)),
                                    (b"11", (True, True)), (b"00", (False, False)),
                                    (b"1", (False, False)), (b"true", (False, False)),
                                    (b"01\n11", (False, False)), (b"\xff", (False, False))):
                with self.subTest(platform=platform, token=token), patch.object(sys, "platform", platform), \
                        patch.object(consent, "_native", return_value=subprocess.CompletedProcess([], 0, token)), \
                        patch.object(consent, "_terminal") as backup:
                    self.assertEqual(consent.choose(), expected)
                    backup.assert_not_called()

    @patch.dict(os.environ, {}, clear=True)
    @patch.object(consent, "_native")
    @patch.object(sys, "stdout")
    @patch.object(sys, "stdin")
    def test_no_redirected_or_ssh_consent(self, inp, out, ui):
        for platform in ("darwin", "win32"):
            with patch.object(sys, "platform", platform):
                out.isatty.return_value = False
                self.assertEqual(consent.choose(), (False, False))
                out.isatty.return_value = True
                with patch.dict(os.environ, {"SSH_CONNECTION": "example"}):
                    self.assertEqual(consent.choose(), (False, False))
                if platform == "win32":
                    inp.isatty.return_value = False
                    self.assertEqual(consent.choose(), (False, False))
        ui.assert_not_called()

    @patch.dict(os.environ, {}, clear=True)
    @patch.object(sys, "platform", "win32")
    @patch.object(consent, "_native")
    @patch.object(sys, "stdout")
    @patch.object(sys, "stdin")
    def test_terminal_and_cancel(self, inp, out, ui):
        out.isatty.return_value = inp.isatty.return_value = True
        ui.side_effect = FileNotFoundError()
        for response, expected in (("1", (True, False)), ("2", (False, True)), ("3", (True, True)),
                                    ("0", (False, False)), ("", (False, False)), ("y", (False, False))):
            inp.readline.return_value = response
            self.assertEqual(consent.choose(), expected)
        inp.reset_mock()
        for error in (KeyboardInterrupt(), subprocess.TimeoutExpired("ui", 600)):
            ui.side_effect = error
            self.assertEqual(consent.choose(), (False, False))
        inp.readline.assert_not_called()

    @unittest.skipUnless(sys.platform in ("darwin", "win32"), "Native desktop controls")
    def test_controls_offscreen(self):
        # Exercise production command construction, replacing only the modal show call.
        if sys.platform == "darwin":
            key = "_MAC_SHOW"
            script = """
var first = selection();
learn.state = 0; rules.state = 1;
var second = selection();
learn.state = 1;
var both = selection();
learn.state = 0; rules.state = 0;
[first, second, both, selection()].join(",");
"""
        else:
            key = "_WIN_SHOW"
            script = """
$first = Get-Selection
$learn.Checked = $false
$rules.Checked = $true
$second = Get-Selection
$learn.Checked = $true
$both = Get-Selection
$learn.Checked = $false
$rules.Checked = $false
@($first, $second, $both, (Get-Selection)) -join ','
$form.Dispose()
"""
        with patch.object(consent, key, script):
            result = consent._native()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), b"10,01,11,00")


if __name__ == "__main__":
    unittest.main()
