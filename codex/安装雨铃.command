#!/bin/zsh -f
set -eu
umask 077
exec /usr/bin/python3 -I -B - "$0" <<'PY'
"""Install the local Rainbell marketplace and open a draft in Codex Desktop."""
import fcntl
import hashlib
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote

if sys.platform != "darwin" or sys.version_info < (3, 9):
    sys.exit("需要 macOS 和 Python 3.9 或更高版本。")

PACKAGE = Path(sys.argv[1]).resolve().parent
BASE = Path.home() / "Library" / "Application Support" / "Rainbell-Plugin"
ROOT = BASE / "marketplace"
MARKET = "rainbell-pilot"
PLUGIN = "rainbell-live"
SELECTOR = PLUGIN + "@" + MARKET
BUNDLE = Path("plugins") / PLUGIN
RUNNER = BUNDLE / "scripts" / "rainbell.py"
DRAFT = (
    "[@雨铃](plugin://rainbell-live@rainbell-pilot) 使用 $rainbell-live:setup 在这个新对话启用雨铃，把它命名为「雨铃 · 项目进展」。"
    "我同意扫描本机当前账号已开启记忆的 Codex 主对话及归档，自动过滤敏感内容（可能有遗漏），"
    "本机也检查未直接提取的对话、含附件的请求文字和中断轮次，不读取附件本体。由已登录的 Codex 研读筛选后的消息，补充分析只发送固定词表中的流程标签，使用我的模型额度。在本机保存可读的项目摘要与索引，供后续关联对话参考。"
    "请在此对话创建每天北京时间 18 点更新的本机任务，并立即完成首次整理。"
    "仅做低风险核对或本地草稿，禁止对外操作。已有绑定或暂停时保留原状。"
)


def check(ok, reason):
    if not ok:
        sys.exit(reason)


def run(*args):
    result = subprocess.run(args, cwd=BASE, stdin=subprocess.DEVNULL, capture_output=True,
                            encoding="utf-8", check=False, timeout=90)
    check(result.returncode == 0, "安装或状态核验未完成。请检查 Codex 版本、插件安装权限与本机设置。")
    return json.loads(result.stdout)


def content(folder):
    # Only package files needed at runtime, never a database, local config or credentials.
    files = [Path(".agents/plugins/marketplace.json"), BUNDLE / "plugin.json"]
    for skill in ("setup", "recall"):
        directory = BUNDLE / "skills" / skill
        files += [directory / "SKILL.md", directory / "agents/openai.yaml"]
    files += [BUNDLE / "scripts" / (name + ".py") for name in (
        "bank", "board", "host", "projects", "rainbell", "screening", "signals", "source", "study"
    )]
    check(RUNNER in files, "安装包不完整。请先完整解压。")
    out = {}
    for key in files:
        path = folder / key
        check(path.is_file() and path.resolve() == path.absolute(), "安装文件缺失或含有链接，请重新解压可信的完整安装包。")
        out[key] = path.read_bytes()
    return out


PREVIOUS_VERSIONS = {
    "0.3.0-alpha.3": "fc5cb81e08405100b1f79d9d5e9bd9c6060b89758c6f840d371dcb1c1006d761",
    "0.3.0-alpha.1": "ed5852d3860ea2c28ec076dd32ce435ddb6a3592d97040f1739cf4b4c61e1627",
    "0.3.0-alpha.2": "b4f33a03ee4a16d3d645793d605d1117ac33161a1d99c75f05a686d501a33a5d",
}

def signature(files):
    h = hashlib.sha256()
    for key, data in sorted(files.items()):
        h.update(key.as_posix().encode() + bytes([0]) + hashlib.sha256(data).digest())
    return h.hexdigest()


def snapshot(folder):
    check(folder.is_dir() and folder.resolve() == folder.absolute(), "无法确认旧版来源，停止升级。")
    result = {}
    for f in folder.rglob("*"):
        check(not f.is_symlink(), "旧版含有链接，停止升级。")
        if not f.is_dir():
            check(f.is_file() and f.stat().st_size < 1000000, "旧版文件异常，停止升级。")
            result[f.relative_to(folder)] = f.read_bytes()
    return result


def stage_at(folder, files):
    for key, data in files.items():
        (folder / key).parent.mkdir(parents=True, exist_ok=True)
        (folder / key).write_bytes(data)


def swap(first, second):
    # macOS renamex_np(RENAME_SWAP) keeps the marketplace path available.
    lib = ctypes.CDLL(None, use_errno=True)
    check(hasattr(lib, "renamex_np"), "当前系统无法安全切换版本。")
    if lib.renamex_np(os.fsencode(first), os.fsencode(second), 2):
        raise OSError(ctypes.get_errno(), "swap failed")


def install():
    cli = next((str(p) for p in (
        Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"),
        Path("/Applications/Codex.app/Contents/Resources/codex"),
        Path(shutil.which("codex") or "/nonexistent"),
    ) if p.is_file() and os.access(p, os.X_OK)), None)
    check(cli, "未找到 Codex。请安装支持本机插件的 Codex 桌面端并用 ChatGPT 登录。")
    check(Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve() ==
          (Path.home() / ".codex").resolve(), "此试用版只支持 Codex 默认数据目录。")
    files = content(PACKAGE)
    version = json.loads(files[BUNDLE / "plugin.json"])["version"]
    BASE.mkdir(mode=0o700, parents=True, exist_ok=True)
    check(not BASE.is_symlink() and BASE.stat().st_uid == os.getuid() and
          not BASE.stat().st_mode & 0o077, "请检查雨铃安装目录权限。")
    with (BASE / "install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        markets = run(cli, "plugin", "marketplace", "list", "--json")["marketplaces"]
        old = [m for m in markets if m["name"] == MARKET]
        check(not old or len(old) == 1 and Path(old[0]["root"]).resolve() == ROOT.resolve(),
              "已存在来自其他位置的同名雨铃插件源。为避免覆盖，已停止安装。")
        check(not ROOT.is_symlink(), "安装目标不能是链接。")
        def installed():
            matches = [p for p in run(cli, "plugin", "list", "--marketplace", MARKET, "--json")["installed"]
                       if p["pluginId"] == SELECTOR]
            check(len(matches) <= 1, "存在多个相同插件，未继续。")
            return matches[0] if matches else None

        def validate(record, expected):
            check(record and record["installed"] and record["enabled"] and record["version"] == expected
                  and Path(record["source"]["path"]).resolve() == (ROOT / BUNDLE).resolve(),
                  "插件已停用或版本、来源不符，已停止操作。")

        def activate(expected):
            result = run(cli, "plugin", "add", SELECTOR, "--json")
            check(result["pluginId"] == SELECTOR and result["version"] == expected, "插件安装结果不符。")
            validate(installed(), expected)

        record = installed()
        if ROOT.exists() and snapshot(ROOT) != files:
            check(old, "找不到原插件源，保留原文件。")
            previous = (record or {}).get("version")
            check(previous in PREVIOUS_VERSIONS, "旧版本来源无法验证，已停止升级。")
            validate(record, previous)
            before = snapshot(ROOT)
            check(signature(before) == PREVIOUS_VERSIONS[previous], "旧版插件源与发行版不同，保留原文件。")
            cache = Path.home() / ".codex/plugins/cache" / MARKET / PLUGIN
            expected_cache = {p.relative_to(BUNDLE): data for p, data in before.items() if BUNDLE in p.parents}
            check(snapshot(cache / previous) == expected_cache, "旧版插件缓存有变动，已停止升级。")
            check(not (cache / version).exists() and not (cache / version).is_symlink(), "新版缓存已存在，先核实版本。")
            with tempfile.TemporaryDirectory(dir=BASE) as temp:
                stage = Path(temp) / "marketplace"
                stage_at(stage, files)
                validate(installed(), previous)
                check(snapshot(ROOT) == before, "插件源已变动，已停止升级。")
                swap(ROOT, stage)
                try:
                    activate(version)
                    check(snapshot(cache / version) == {k.relative_to(BUNDLE): v for k, v in files.items() if BUNDLE in k.parents},
                          "新版文件核验失败。")
                except BaseException:
                    swap(ROOT, stage)
                    sys.exit("升级未完成。原插件源已恢复，请核对 Codex 插件缓存和启停状态。")
            print("雨铃已升级。原数据库、任务和启停设置保留。")
        else:
            if record:
                check(old and ROOT.exists(), "现有插件来源缺失，停止操作。")
                validate(record, version)
            if not ROOT.exists():
                with tempfile.TemporaryDirectory(dir=BASE) as temp:
                    stage = Path(temp) / "marketplace"
                    stage_at(stage, files)
                    stage.rename(ROOT)
            if not old:
                run(cli, "plugin", "marketplace", "add", str(ROOT), "--json")
            if not record:
                activate(version)
            validate(installed(), version)
        state = run(sys.executable, "-I", "-B", str(ROOT / RUNNER), "status")
        if state["initialized"]:
            if state.get("thread") and state.get("task"):
                print("已安装并绑定，保留原有对话、每日任务和启停状态。")
            else:
                print("已安装。此前设置尚未绑定，请在原来的雨铃设置对话中继续，不重复开启。")
            return
        opened = BASE / "setup-opened"
        if opened.exists():
            print("已打开过设置草稿。请在雨铃设置对话中继续。若已关闭，可在 Codex 的雨铃插件页点“设置”。")
            return
        print("雨铃已安装。请在新对话中阅读授权说明，同意后按一次发送。未发送就不会开始研读。", flush=True)
        url = "codex://new?prompt=" + quote(DRAFT, safe="")
        result = subprocess.run(["/usr/bin/open", url], cwd=BASE, stdin=subprocess.DEVNULL, timeout=15)
        check(result.returncode == 0, "未能打开 Codex。请在桌面端的雨铃插件页点“设置”。")
        opened.touch(mode=0o600, exist_ok=False)


try:
    install()
except BlockingIOError:
    sys.exit("雨铃正在安装，请等本次安装结束。")
except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
    sys.exit("安装或核验遇到问题。请检查文件是否完整及 Codex 版本，保留现有安装与任务。")
PY
