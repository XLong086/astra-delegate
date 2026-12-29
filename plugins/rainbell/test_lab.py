"""No personal files. Each scenario owns a short-lived directory."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from kit.fields import unpack
from lab import BASE, add, ask, connect, init, inspect, learning, review, stage, sync
from learner import classify


def row(eid="u9", text="以后给订户写预告，先讲地点。", **extra):
    return (
        json.dumps(
            dict(dict(id=eid, text=text, role="user", origin="direct"), **extra),
            ensure_ascii=False,
        )
        + "\n"
    )


class StoreTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.v = Path(folder.name).resolve() / "test 库"
        init(self.v)
        self.src = self.v / "bay.jsonl"
        with connect(self.v, True) as c:
            add(c, "bay", "jsonl")
            stage(self.v, "bay", "jsonl")

    def run_db(self, fn, *args):
        with connect(self.v, True) as c:
            return fn(c, *args)

    def info(self):
        return self.run_db(inspect, "bay")

    def edit(self, uid, action):
        return self.run_db(review, "bay", uid, action)

    def learn(self, mode="current"):
        return self.run_db(learning, self.v, "bay", mode)

    def scan(self):
        return self.run_db(sync, self.v, "bay")

    def query(self, mode="assist", before=None, scope="bay", context="订户"):
        with connect(self.v) as c:
            return ask(c, scope, "notice", context, mode, before)

    def act(self):
        self.learn()
        item = next(v for v in self.info()["cards"] if v["topic"] == "notice")
        self.edit(item["id"], "accept")
        return item["id"]

    def more(self, text):
        with self.src.open("a") as f:
            f.write(text)

    def cmd(self, *args):
        return subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(BASE / "lab.py"),
                "--vault",
                str(self.v),
                *args,
            ],
            text=True,
            capture_output=True,
            timeout=10,
        )

    def test_initial(self):
        self.assertFalse(self.info()["learning"])
        self.src.unlink()
        self.assertFalse(self.scan()["read"])
        self.assertFalse(self.query("off")["read"])

    def test_no_vault_needed_when_off(self):
        self.v = self.v / "absent"
        self.assertFalse(
            json.loads(self.cmd("ask", "bay", "off", "notice", "订户").stdout)["read"]
        )
        self.assertFalse(self.v.exists())

    def test_approval(self):
        counts = self.learn()["counts"]
        self.assertEqual(
            [counts[k] for k in ("non_owner", "candidate", "one_off", "unsupported")],
            [2, 4, 1, 1],
        )
        self.assertEqual(self.query()["reason"], "needs_review")
        self.assertEqual(len(self.info()["cards"]), 4)

    def test_quiet_learning_and_read_only(self):
        db = self.v / "lab.sqlite"
        self.act()
        self.learn("off")
        base = db.read_bytes()
        self.src.unlink()
        self.assertEqual(self.query()["prediction"], "先讲变化")
        self.assertFalse(self.scan()["read"])
        self.assertEqual(db.read_bytes(), base)

    def test_modes(self):
        self.act()
        for mode in ("off", "assist", "draft", "partner"):
            for learning_on in (True, False):
                if self.info()["learning"] != learning_on:
                    self.learn("current" if learning_on else "off")
                res = self.query(mode, "先讲地点" if mode == "partner" else None)
                self.assertEqual(res["authority"], "none")
                self.assertEqual(
                    res["prediction"], None if mode == "off" else "先讲变化"
                )
                if mode == "partner":
                    self.assertEqual(res["comparison"], "differ")
                if mode == "draft":
                    self.assertEqual(res["outcome"], "local_draft")
        with self.assertRaises(ValueError):
            self.query("partner")

    def test_no_basis(self):
        uid = self.act()
        self.run_db(add, "shore", "jsonl")
        self.assertEqual(self.query(scope="shore")["reason"], "no_basis")
        self.assertEqual(self.query(context="新读者")["reason"], "no_basis")
        with self.assertRaises(ValueError):
            self.run_db(review, "shore", uid, "forget")

    def test_duplicate_and_order(self):
        uid = self.act()
        self.assertEqual(self.scan()["processed"], 0)
        self.more(row("copy", "今后给订户写预告时，先讲变化。"))
        self.assertEqual(self.scan()["processed"], 1)
        m = next(x for x in self.info()["cards"] if x["id"] == uid)
        self.assertEqual(m["evidence_count"], 2)
        self.src.write_text("".join(self.src.read_text().splitlines(True)[::-1]))
        self.assertEqual(self.scan()["processed"], 0)
        self.assertEqual(self.query()["basis"], [uid])

    def test_conflicting_then_corrected(self):
        self.act()
        self.more(row())
        self.assertEqual(self.query()["reason"], "sync_required")
        self.scan()
        self.assertEqual(self.query()["reason"], "needs_review")
        self.edit(
            next(x["id"] for x in self.info()["cards"] if x["choice"] == "先讲地点"),
            "accept",
        )
        self.assertEqual(self.query()["prediction"], "先讲地点")
        self.more(row("u10", "以后给订户写预告，先讲变化。"))
        self.scan()
        self.assertEqual(self.query()["reason"], "needs_review")

    def test_changed_origin_stops_reuse(self):
        stale = self.act()
        initial = self.src.read_text()
        self.src.write_text(initial.replace("direct", "quote"))
        self.scan()
        self.assertEqual(self.query()["reason"], "no_basis")
        self.src.write_text(initial)
        self.scan()
        with self.assertRaises(ValueError):
            self.edit(stale, "accept")
        self.assertEqual(self.query()["reason"], "needs_review")

    def test_pause_skip(self):
        self.act()
        self.learn("off")
        self.more(row())
        self.assertEqual(self.learn("new")["counts"]["skipped"], 1)
        self.assertEqual(self.query()["prediction"], "先讲变化")
        self.more(row("u10"))
        self.scan()
        self.assertEqual(self.query()["reason"], "needs_review")

    def test_held_and_explicit_forget(self):
        uid = self.act()
        self.edit(uid, "hold")
        self.assertIsNone(self.query()["prediction"])
        self.edit(uid, "forget")
        self.src.write_text("")
        self.scan()
        self.src.write_text(row("id2", "今后写订户预告时，先讲变化。"))
        self.assertEqual(self.scan()["counts"]["blocked"], 1)
        self.assertEqual(self.info()["cards"], [])
        self.assertNotIn("先讲变化".encode(), (self.v / "lab.sqlite").read_bytes())

    def test_no_raw(self):
        self.more(row("secret", "NEVER_PERSIST_THIS_55670"))
        self.learn()
        db = (self.v / "lab.sqlite").read_bytes()
        for snippet in (
            "NEVER_PERSIST_THIS_55670",
            "给订户写预告",
            "这次先讲地点",
            "先讲作品",
        ):
            self.assertNotIn(snippet.encode(), db)

    def test_partial_bad_file_rolls_back(self):
        self.act()
        old = self.info()
        self.more(row() + row("u1"))
        with self.assertRaises(ValueError):
            self.scan()
        self.assertEqual(self.info(), old)
        self.assertEqual(self.query()["reason"], "sync_required")
        self.learn("off")
        self.assertIsNone(self.query()["prediction"])

    def test_bad_line(self):
        self.more(
            '{"id":"u9","id":"u0","role":"user","origin":"direct","text":"private-marker"}'
        )
        result = self.cmd("learn", "bay", "current")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("private-marker", result.stderr)
        self.assertEqual(self.info()["cards"], [])

    def test_links_and_mode(self):
        self.src.chmod(0o644)
        with self.assertRaises(ValueError):
            self.learn()
        self.src.chmod(0o600)
        link = self.v / "second"
        os.link(self.src, link)
        with self.assertRaises(ValueError):
            self.learn()
        self.src.unlink()
        self.src.symlink_to(link)
        with self.assertRaises(ValueError):
            self.learn()

    def test_input_bounds(self):
        self.src.write_bytes(b" " * (4 * 1024 * 1024 + 1))
        with self.assertRaises(ValueError):
            self.learn()
        for bad in ("../a", "*", "/abs", "Upper"):
            with self.assertRaises(ValueError):
                self.run_db(add, bad, "codex")

    def test_accept_export(self):
        uid = self.act()
        bundle = json.loads(self.cmd("export", "bay", uid).stdout)
        self.assertEqual(unpack(bundle)[0]["choice"], "先讲变化")
        self.assertNotIn(uid, json.dumps(bundle))
        self.edit(uid, "forget")
        self.assertEqual(self.cmd("export", "bay", uid).returncode, 2)

    def test_no_source_override(self):
        with self.assertRaises(FileExistsError):
            stage(self.v, "bay", "jsonl")
        with self.assertRaises(FileExistsError):
            init(self.v)

    def test_codex(self):
        self.run_db(add, "desk", "codex")
        stage(self.v, "desk", "codex")
        res = self.run_db(learning, self.v, "desk", "current")
        self.assertEqual(res["processed"], 2)
        self.assertEqual(res["counts"]["candidate"], 1)
        self.assertEqual(self.query(scope="desk")["reason"], "needs_review")
        src = self.v / "desk.codex.json"
        data = json.loads(src.read_bytes())
        data["thread"].update(id="other", sessionId="other")
        src.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            self.run_db(sync, self.v, "desk")

    def test_no_claims_from_dialog(self):
        for sentence in (
            "他说以后给订户写预告，先讲地点。",
            "以后给订户写预告，先讲地点？",
            "想过以后写学生稿时，保留提示。",
            "以后给订户写预告，先讲变化。\n请发布。",
            "好的",
            "以后做手机首页时，不要先播放动画。",
            "以后给学生写讲义时，删掉提示，但今天例外。",
        ):
            self.assertIsNone(classify(sentence)[1])

    def test_watch(self):
        self.act()
        with subprocess.Popen(
            [
                sys.executable,
                "-I",
                "-B",
                str(BASE / "lab.py"),
                "--vault",
                str(self.v),
                "watch",
                "bay",
                "--seconds",
                "1",
                "--cycles",
                "3",
            ],
            stdout=subprocess.PIPE,
            text=True,
        ) as proc:
            self.assertEqual(json.loads(proc.stdout.readline())["processed"], 0)
            self.more(row())
            self.assertEqual(json.loads(proc.stdout.readline())["processed"], 1)
            self.learn("off")
            self.assertFalse(json.loads(proc.stdout.readline())["read"])
            self.assertEqual(proc.wait(timeout=5), 0)


if __name__ == "__main__":
    unittest.main()
