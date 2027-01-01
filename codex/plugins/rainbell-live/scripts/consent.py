"""Local first-run choices. This module never edits rules, opens chats or reads history."""
import json
import os
from pathlib import Path
import subprocess
import sys


_TEXT = {
    "title": "欢迎使用雨铃",
    "intro": "按需选择，也可以稍后在 Codex 里设置。",
    "learn": "学习历史对话，每天更新",
    "study": "在 Codex 发送授权草稿后，才会检查本机已开记忆的主对话和归档。"
             "筛选后的文字由 Codex 分析，可能漏滤隐私并消耗模型额度。"
             "摘要与索引在本机明文保存，每天北京时间 18:00 增量更新。",
    "rules": "接入 Codex 全局规则",
    "scope": "确认后立即备份并更新 AGENTS.md 或生效的 AGENTS.override.md。"
             "接续明确项目时按需参考摘要，普通问答跳过。仅选此项不会读取聊天历史。",
    "yes": "同意所选并继续",
    "no": "暂不启用",
}
_SKIP = (False, False)
_OPTIONS = {"00": _SKIP, "10": (True, False), "01": (False, True), "11": (True, True)}

# Only static product text enters the OS-native scripts. Never send a path, draft or
# configuration value. Construct the views separately so tests need not display UI.
_MAC_VIEW = "var t = " + json.dumps(_TEXT, ensure_ascii=False) + r""";
ObjC.import("AppKit");
var app = $.NSApplication.sharedApplication;
var dialog = $.NSAlert.alloc.init;
dialog.messageText = t.title;
dialog.informativeText = t.intro;
dialog.addButtonWithTitle(t.yes);
dialog.addButtonWithTitle(t.no);
var panel = $.NSView.alloc.initWithFrame($.NSMakeRect(0, 0, 450, 235));
function option(title, detail, top, initial) {
    var box = $.NSButton.checkboxWithTitleTargetAction(title, null, null);
    box.font = $.NSFont.boldSystemFontOfSize(14);
    box.frame = $.NSMakeRect(0, top - 24, 448, 24);
    box.state = initial;
    panel.addSubview(box);
    var note = $.NSTextField.wrappingLabelWithString(detail);
    note.font = $.NSFont.systemFontOfSize(13);
    note.textColor = $.NSColor.secondaryLabelColor;
    note.frame = $.NSMakeRect(20, top - 113, 428, 85);
    panel.addSubview(note);
    return box;
}
var learn = option(t.learn, t.study, 235, 1);
var rules = option(t.rules, t.scope, 114, 0);
dialog.accessoryView = panel;
function selection() {
    return String(Number(learn.state)) + String(Number(rules.state));
}
"""
_MAC_SHOW = """
app.activateIgnoringOtherApps(true);
Number(dialog.runModal) === 1000 ? selection() : "00";
"""

_WIN_VIEW = "$ErrorActionPreference = 'Stop'\n$t = ConvertFrom-Json '" + (
    json.dumps(_TEXT, ensure_ascii=False).replace("'", "''")
) + r"""'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$form = [Windows.Forms.Form]::new()
$form.Text = '雨铃 · Rainbell'
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MinimizeBox = $false
$form.MaximizeBox = $false
$form.BackColor = [Drawing.Color]::White
$form.Font = [Drawing.Font]::new('Microsoft YaHei UI', 10)
$form.AutoScaleDimensions = [Drawing.SizeF]::new(96, 96)
$form.AutoScaleMode = 'Dpi'
$form.ClientSize = [Drawing.Size]::new(576, 422)
$form.SuspendLayout()
function Add-ItemControl($item, $text, $x, $y, $w, $h) {
    $item.Text = $text
    $item.SetBounds($x, $y, $w, $h)
    $form.Controls.Add($item)
    return $item
}
$title = Add-ItemControl ([Windows.Forms.Label]::new()) $t.title 24 20 524 36
$title.Font = [Drawing.Font]::new($form.Font.Name, 16, [Drawing.FontStyle]::Bold)
$intro = Add-ItemControl ([Windows.Forms.Label]::new()) $t.intro 25 60 524 26
function New-Option($label, $description, $y, $initial) {
    $box = Add-ItemControl ([Windows.Forms.CheckBox]::new()) $label 28 $y 520 28
    $box.Checked = $initial
    $box.Font = [Drawing.Font]::new($form.Font, [Drawing.FontStyle]::Bold)
    $note = Add-ItemControl ([Windows.Forms.Label]::new()) $description 46 ($y+32) 501 90
    $note.ForeColor = [Drawing.Color]::FromArgb(67, 80, 90)
    return $box
}
$learn = New-Option $t.learn $t.study 100 $true
$rules = New-Option $t.rules $t.scope 232 $false
$skip = Add-ItemControl ([Windows.Forms.Button]::new()) $t.no 300 363 104 36
$skip.DialogResult = 'Cancel'
$ok = Add-ItemControl ([Windows.Forms.Button]::new()) $t.yes 416 363 130 36
$ok.DialogResult = 'OK'
$ok.FlatStyle = 'Flat'
$ok.BackColor = [Drawing.Color]::FromArgb(17, 101, 97)
$ok.ForeColor = [Drawing.Color]::White
$form.CancelButton = $skip
$form.ResumeLayout($true)
function Get-Selection {
    return ('{0}{1}' -f [int]$learn.Checked, [int]$rules.Checked)
}
"""
_WIN_SHOW = """
try {
    if ($form.ShowDialog() -eq [Windows.Forms.DialogResult]::OK) { Get-Selection }
    else { '00' }
} finally { $form.Dispose() }
"""


def _native():
    if sys.platform == "darwin":
        return subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", _MAC_VIEW + _MAC_SHOW],
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.run([str(ps), "-NoLogo", "-NoProfile", "-NonInteractive", "-STA",
                           "-Command", _WIN_VIEW + _WIN_SHOW], cwd=ps.parent,
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=600,
                          creationflags=subprocess.CREATE_NO_WINDOW)


def _terminal():
    print("{title}\n{learn}\n{study}\n\n{rules}\n{scope}\n".format(**_TEXT))
    print("1 仅学习    2 仅全局规则    3 两项都选    0 暂不启用（默认）")
    print("输入数字并回车确认所选授权 ", end="", flush=True)
    if sys.platform == "darwin":
        # The .command launcher supplies Python source on stdin.
        with open("/dev/tty", encoding="utf-8") as tty:
            answer = tty.readline()
    else:
        answer = sys.stdin.readline()
    return {"1": (True, False), "2": (False, True), "3": (True, True)}.get(answer.strip(), _SKIP)


def choose() -> tuple[bool, bool]:
    """Return (request history draft, consent to rules). No implicit or unattended grants."""
    if sys.platform not in ("darwin", "win32") or not sys.stdout or not sys.stdout.isatty():
        return _SKIP
    if any(os.environ.get(k) for k in ("SSH_CONNECTION", "SSH_CLIENT", "SSH_TTY")):
        return _SKIP
    if sys.platform == "win32" and not (sys.stdin and sys.stdin.isatty()):
        return _SKIP
    try:
        try:
            result = _native()
        except OSError:
            return _terminal()
        if result.returncode:
            return _terminal()
        return _OPTIONS.get(result.stdout.decode("ascii").strip(), _SKIP)
    except (EOFError, KeyboardInterrupt, OSError, UnicodeError, subprocess.SubprocessError):
        return _SKIP
