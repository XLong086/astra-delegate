"""Interactive trial: synthetic input only, no account, no plugin installation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import json
import os
import tempfile

from lab import add, ask, connect, init, inspect, learning, review, stage, sync
from studio import CASES

P = "test"


def play(root):
    init(root)
    with connect(root, True) as db:
        add(db, P, "jsonl")
        stage(root, P, "jsonl")
    src = root / "test.jsonl"
    print(
        "Rainbell · 雨铃  /  个人判断实验\n仅在临时库操作虚构内容。退出清理，不会安装插件。"
    )
    print("案例：" + CASES[0]["task"])
    print("推荐试一遍 1 → 2 → 4 → 1 → 3 → 1 → 5 → 2 → 6 → 0")
    while True:
        with connect(root) as db:
            info = inspect(db, P)
        relevant = [
            r
            for r in info["cards"]
            if r["topic"] == "lesson" and r["context"] == "学生"
        ]
        status = {
            "active": "已确认",
            "pending": "待审核",
            "superseded": "已替代",
            "held": "已暂停",
        }
        print(
            "\n学习"
            + ("开" if info["learning"] else "关")
            + " · 学生稿 · "
            + (
                " / ".join(
                    status[r["state"]] + "『" + r["choice"] + "』" for r in relevant
                )
                or "没有可用习惯"
            )
        )
        print("1 切换学习　2 确认候选　3 仅查已有习惯　4 对照独立建议")
        print("5 加入相反的选择　6 忘记本例并重导　7 换成教师稿　0 退出")
        cmd = input("请选择 › ").strip()
        if cmd == "0":
            return
        if cmd not in list("1234567"):
            continue
        with connect(root, cmd in ("1", "2", "5", "6")) as db:
            if cmd == "1":
                res = learning(db, root, P, "off" if info["learning"] else "current")
                print(
                    "已整理虚构快照，启用前需确认。"
                    if res["learning"]
                    else "暂停整理。原有的已确认习惯可按需查询。"
                )
            elif cmd == "2":
                pending = [r for r in relevant if r["state"] == "pending"]
                if len(pending) == 1:
                    review(db, P, pending[0]["id"], "accept")
                    print("已确认。只在当前临时项目里生效。")
                else:
                    print(
                        "没有唯一待审项。先按 1 开启学习，并在新选择之前确认初始习惯。"
                    )
            elif cmd in ("3", "4", "7"):
                ctx = "教师" if cmd == "7" else "学生"
                if cmd == "4":
                    print("预设独立建议：保留提示。" + CASES[0]["because"])
                a = ask(
                    db,
                    P,
                    "lesson",
                    ctx,
                    "partner" if cmd == "4" else "assist",
                    "保留提示" if cmd == "4" else None,
                )
                print("确认过的习惯：" + (a["prediction"] or "未知，本轮不代选。"))
                if a.get("comparison") == "differ":
                    print("习惯和建议有分歧。请本人决定。")
            elif not info["learning"]:
                print("请先开启此虚构案例的学习。")
            elif cmd == "5":
                if not any(r["state"] == "active" for r in relevant):
                    print("先确认原选择。")
                    continue
                if "switch" not in src.read_text():
                    with src.open("a") as f:
                        print(
                            json.dumps(
                                dict(
                                    id="switch",
                                    role="user",
                                    origin="direct",
                                    text="以后写学生稿时，保留提示。",
                                ),
                                ensure_ascii=False,
                            ),
                            file=f,
                        )
                print("新增处理数", sync(db, root, P)["processed"])
            elif relevant:
                for r in relevant:
                    review(db, P, r["id"], "forget")
                old = src.read_bytes()
                src.write_bytes(b"")
                sync(db, root, P)
                src.write_bytes(old)
                print(
                    "已将原快照清空后重导，拦截条数",
                    sync(db, root, P)["counts"].get("blocked", 0),
                )


if __name__ == "__main__":
    os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory() as d:
            play(Path(d).resolve() / "trial")
    except (KeyboardInterrupt, EOFError):
        print("体验结束。")
