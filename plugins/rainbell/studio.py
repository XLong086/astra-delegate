"""Build a zero-network replay. Every condition/mode pair uses a fresh SQLite run."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import json
import os
import tempfile

from lab import add, ask, connect, init, inspect, learning, review, sync

CASES = [
    dict(
        topic="lesson",
        ctx="学生",
        other="教师",
        name="数学讲义",
        p="class",
        source="写学生稿时",
        normal="删掉提示",
        exception="保留提示",
        suggest="只给题目",
        task="学生第一次接触折叠证明，卡住两分钟后，该不该给提示？",
        because="这组学生第一次接触折叠。可以先让他们独立画图，两分钟后再单独发一张提示条。",
        draft="请在图上标出折叠后重合的两个点，并说明你的判断。",
        alt="如果还没有思路，试着找一找，折叠前后哪两个点会重合？",
    ),
    dict(
        topic="site",
        ctx="手机",
        other="桌面",
        name="网站首页",
        p="folio",
        source="做手机首页时",
        normal="先展示静态封面",
        exception="先播放动画",
        suggest="先展示目录",
        task="展厅里的手机只访问本地资源，怎么让观众一眼看懂这件动态作品？",
        because="展厅已预载动画。可以直接播放短片，为偏好减少动态效果的访客保留静态封面。",
        draft="首屏放作品静帧，右下角提供「播放演示」。",
        alt="首屏静音播放已预载的演示短片，保留暂停和静态预览。",
    ),
    dict(
        topic="notice",
        ctx="订户",
        other="新读者",
        name="活动预告",
        p="tide",
        source="给订户写预告",
        normal="先讲变化",
        exception="先讲地点",
        suggest="先讲作品",
        task="地址没变，活动提前一小时。订户出发前一刻才会打开通知，第一句怎么写？",
        because="出发前阅读的人需要快速导航。首行可以并列入口和新时间，省去翻找旧通知。",
        draft="本周提前一小时开场。周六上午十点，西楼二层见。",
        alt="西楼二层，周六上午十点。请留意，这次提前一小时开场。",
    ),
]


def collect(case):
    p = case["p"]
    turn = lambda i, line, role="user", origin="direct": (
        json.dumps(dict(id=i, role=role, origin=origin, text=line), ensure_ascii=False)
        + "\n"
    )
    regular = "以后" + case["source"] + "，" + case["normal"] + "。"
    alt = "以后" + case["source"] + "，" + case["exception"] + "。"
    once = "这次" + case["exception"] + "。"
    suggestion = "以后" + case["source"] + "，" + case["suggest"] + "。"
    case["lines"] = [regular, suggestion, once, alt]
    initial = (
        turn("u1", regular)
        + turn("a1", suggestion, "assistant", "assisted")
        + turn("u2", once)
    )
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "demo"
        init(root)
        source = root / (p + ".jsonl")
        source.touch(mode=0o600)
        source.write_text(initial, encoding="utf8")
        book = {}
        with connect(root, True) as c:
            add(c, p, "jsonl")

            def save(name):
                block = {}
                for on in (False, True):
                    if inspect(c, p)["learning"] != on:
                        learning(c, root, p, "current" if on else "off")
                    for mode in ("off", "assist", "draft", "partner"):
                        before = case["exception"] if mode == "partner" else None
                        for same in (False, True):
                            ctx = case["ctx"] if same else case["other"]
                            result = ask(c, p, case["topic"], ctx, mode, before)
                            assert result["authority"] == "none"
                            assert not result.get("prediction") or (
                                same and mode != "off"
                            )
                            block[str(int(on)) + str(int(same)) + mode] = {
                                k: v for k, v in result.items() if k != "basis"
                            }
                book[name] = block

            assert not inspect(c, p)["learning"]
            assert ask(c, p, case["topic"], case["ctx"], "assist")["prediction"] is None
            tally = learning(c, root, p, "current")["counts"]
            assert all(tally.get(k) == 1 for k in ("candidate", "one_off", "non_owner"))
            uid = inspect(c, p)["cards"][0]["id"]
            save("pending")
            review(c, p, uid, "accept")
            save("active")
            c.execute("savepoint early")
            review(c, p, uid, "forget")
            source.write_text(initial + turn("again", regular), encoding="utf8")
            synced = sync(c, root, p)
            assert synced["counts"]["blocked"] == 1
            save("forgotten_early")
            c.execute("rollback to early")
            c.execute("release early")
            source.write_text(initial + turn("u3", alt), encoding="utf8")
            synced = sync(c, root, p)
            assert synced["processed"] == 1
            save("conflict")
            newer = next(
                row["id"] for row in inspect(c, p)["cards"] if row["state"] == "pending"
            )
            review(c, p, newer, "accept")
            save("changed")
            for item in inspect(c, p)["cards"]:
                review(c, p, item["id"], "forget")
            source.write_text(
                initial
                + turn("u3", alt)
                + turn("again", regular)
                + turn("again2", alt),
                encoding="utf8",
            )
            synced = sync(c, root, p)
            assert synced["counts"]["blocked"] == 2
            assert not inspect(c, p)["cards"]
            save("forgotten")
        return dict(case, results=book)


def build():
    cases = [collect(c.copy()) for c in CASES]
    return (
        (HERE / "studio.html.in")
        .read_text(encoding="utf8")
        .replace(
            "/*DATA*/",
            json.dumps(cases, ensure_ascii=False, separators=(",", ":")).replace(
                "<", "\\u003c"
            ),
        )
    )


if __name__ == "__main__":
    os.umask(0o077)
    with open(sys.argv[1], "x", encoding="utf8") as fp:
        fp.write(build())
