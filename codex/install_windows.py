"""Register the bundled local plugin for the current Windows user. Never auto-consent."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import quote

if sys.platform != "win32" or sys.version_info < (3, 9):
    sys.exit("需要 Windows 和 Python 3.9 或更高版本。")

PACKAGE = Path(__file__).resolve().parent
BASE = Path(os.environ["LOCALAPPDATA"]) / "Rainbell-Plugin"
ROOT = BASE / "marketplace"
MARKET = "rainbell-pilot"
PLUGIN = "rainbell-live"
SELECTOR = PLUGIN + "@" + MARKET
BUNDLE = Path("plugins") / PLUGIN
RUNNER = BUNDLE / "scripts" / "rainbell.py"
sys.path.insert(0, str(PACKAGE / RUNNER.parent))
import bank
import host
import source

DRAFT = (
    "[@雨铃](plugin://rainbell-live@rainbell-pilot) 用 $rainbell-live:setup 在新对话「雨铃 · 项目进展」启用。"
    "我同意检查当前账号本机已开记忆的 Codex 主对话和归档，含附件请求文字和中断轮次，不读附件本体。"
    "由已登录的 Codex 研读筛选后文字（可能漏滤隐私），补充分析仅发流程标签，使用模型额度。"
    "本机明文存项目摘要、索引和浮台摘要供跨对话参考。立即整理，创建本对话每天北京时间 18 点增量任务。"
    "只作低风险核对或本地草稿，不对外操作。保留原绑定与暂停。"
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
        source.reject_links(path)
        check(path.is_file() and path.resolve() == path.absolute(), "安装文件缺失或含有链接，请重新解压可信的完整安装包。")
        out[key] = path.read_bytes()
    return out


def snapshot(folder):
    source.reject_links(folder)
    check(folder.is_dir() and folder.resolve() == folder.absolute(), "无法确认旧版来源，停止升级。")
    result = {}
    for f in folder.rglob("*"):
        source.reject_links(f)
        check(not f.is_symlink(), "旧版含有链接，停止升级。")
        if not f.is_dir():
            check(f.is_file() and f.stat().st_size < 1000000, "旧版文件异常，停止升级。")
            result[f.relative_to(folder)] = f.read_bytes()
    return result


def stage_at(folder, files):
    for key, data in files.items():
        (folder / key).parent.mkdir(parents=True, exist_ok=True)
        (folder / key).write_bytes(data)


def install():
    source.reject_links(source.HOME)
    check(source.HOME.is_dir(), "请先在本机用 ChatGPT 登录 Codex 桌面端。")
    cli = str(host.desktop_cli())
    files = content(PACKAGE)
    version = json.loads(files[BUNDLE / "plugin.json"])["version"]
    bank.private_directory(BASE)
    with bank.writer_lock(BASE / "install.lock"):
        source.reject_links(ROOT)
        cache = source.HOME / "plugins/cache" / MARKET / PLUGIN / version
        source.reject_links(cache)
        expected = {k.relative_to(BUNDLE): v for k, v in files.items() if BUNDLE in k.parents}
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
        if record:
            check(old and ROOT.exists(), "现有插件来源缺失，停止操作。")
            validate(record, version)
        if ROOT.exists():
            check(snapshot(ROOT) == files, "现有插件源与发行包不同。已保留原有文件，请先核实版本。")
        if cache.exists():
            check(snapshot(cache) == expected, "插件缓存与发行包不同，请先核实。")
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
        check(snapshot(cache) == expected, "插件缓存核验失败。未开始研读。")
        state = run(sys.executable, "-X", "utf8", "-I", "-B", str(ROOT / RUNNER), "status")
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
        try:
            os.startfile(url)
        except OSError:
            sys.exit("插件已安装。请手动打开 Codex 的雨铃插件页，点“设置”。")
        opened.touch(exist_ok=False)


if __name__ == "__main__":
    try:
        install()
    except host.HostError:
        sys.exit("无法定位 Codex，请使用 Microsoft Store 的 Codex 桌面端。")
    except RuntimeError as exc:
        sys.exit("雨铃安装正在运行。" if str(exc) == "busy" else
                 "请核对本机目录、文件权限和链接。安装器不会更改已有目录权限。")
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        sys.exit("安装或核验未完成。请检查解压目录、Codex 版本和本机插件权限。")
