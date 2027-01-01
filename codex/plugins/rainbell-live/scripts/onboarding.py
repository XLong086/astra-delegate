"""One first-run choice, two independent scopes. No model or history access here."""
import os
import subprocess
from urllib.parse import quote

import consent
import global_rules


def _open(draft, base):
    url = "codex://new?prompt=" + quote(draft, safe="")
    if os.name == "nt":
        os.startfile(url)
    else:
        subprocess.run(["/usr/bin/open", url], cwd=base, stdin=subprocess.DEVNULL,
                       timeout=15, check=True)


def start(base, state, draft):
    if state["initialized"] is True:
        print("保留原有学习、对话和任务状态。如需单独接入全局规则，请在雨铃插件页打开「设置」。")
        if not (state.get("thread") and state.get("task")):
            print("原设置尚未绑定。请在原设置对话中继续。")
        return
    if state["initialized"] is not False:
        raise ValueError("unknown initialization state")
    opened = base / "setup-opened"
    if opened.exists() or opened.is_symlink():
        print("已请求打开过授权草稿。请回到原对话，或从雨铃插件页打开「设置」。")
        return

    learn, rules = consent.choose()
    if rules is True:
        try:
            result = global_rules.apply("enable", consent=True)
            verified = global_rules.apply("status")
            if not (result["enabled"] and verified["enabled"] and result["target"] == verified["target"]):
                raise RuntimeError("global_rules_inactive")
        except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError):
            print("未能确认全局接续已开启。请在雨铃「设置」检查规则状态，勿覆盖已有指令。")
        else:
            print("已核对全局接续规则（" + verified["target"] + "）。新对话按需使用，未开启学习时不查历史。")
    else:
        print("未更改 Codex 全局规则。")

    if learn is not True:
        print("未启动学习或定时任务。以后可在雨铃插件页打开「设置」。")
        return
    print("请在 Codex 新对话审阅历史学习授权，同意后发送。未发送不会开始学习。", flush=True)
    try:
        _open(draft, base)
    except (OSError, subprocess.SubprocessError):
        print("未能打开授权草稿。请在 Codex 的雨铃插件页点「设置」。")
        return
    opened.touch(mode=0o600, exist_ok=False)
