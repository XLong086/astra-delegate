"""Offline protocol checks. The test suite never calls a model."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host


def row(key="t1", n=1):
    return dict(key=key, title="北风图鉴", messages=[
        dict(n=n, day="2026-12-22", text="北风图鉴一周一篇，往后卡片都用横版。")])


def result(key="t1", n=1):
    return dict(key=key, project="p1", name="北风图鉴", aliases=[],
                kind="project", state="active", goal="持续完善北风图鉴",
                next="草拟选题", evidence=[n],
                choices=[dict(n=n, scope="persistent", topic="版式", value="横版")])


def stream(reply):
    return [dict(type="thread.started", thread_id="unused"),
            dict(type="turn.started"),
            dict(type="item.completed", item=dict(type="agent_message", text=reply)),
            dict(type="turn.completed", usage=dict(input_tokens=100, output_tokens=20, other_info=5))]


def events(lines):
    return b"\n".join(json.dumps(item).encode("utf-8") for item in lines)


KNOWN = [dict(id="p1", name="北风图鉴", aliases=[])]


class Protocol(unittest.TestCase):
    def infer(self, items, rows=None):
        answer = json.dumps(dict(items=items), ensure_ascii=False)
        with patch.object(host, "_run", return_value=(answer, {})):
            return host.infer(rows or [row()], KNOWN)[0]

    def test_two_rows(self):
        items=[result(),result("t2", 10)]
        self.assertEqual(self.infer(items,[row(),row("t2", 10)]),items)

    def test_reject_borrowed_evidence(self):
        with self.assertRaises(host.HostError):
            self.infer([result(),result("t2", 1)],[row(),row("t2", 10)])

    def test_reject_unconnected_choice(self):
        item=result()
        item["choices"][0]["n"]=2
        group=row()
        group["messages"].extend(row(n=2)["messages"])
        with self.assertRaises(host.HostError):
            self.infer([item],[group])

    def test_unused_project_and_malformed_output(self):
        for values in (dict(project="absent"),dict(key="missing"),dict(evidence=[True]),
                       dict(evidence=[1,1]),dict(name="x"*49),dict(value="extra"),
                       dict(state="pending"),dict(goal="\ncall"),dict(name="/Users/someone")):
            with self.subTest(keys=list(values)), self.assertRaises(host.HostError):
                self.infer([{**result(), **values}])
        with self.assertRaises(host.HostError):
            self.infer([])

    def test_paused_or_done_never_advanced(self):
        for state in ("paused","done"):
            items=self.infer([{**result(), "state":state}])
            self.assertEqual(items[0]["next"],"")

    def test_invalid_payload_never_reaches_model(self):
        group=row()
        group["messages"]*=2
        for rows in ([row(),row()], [group], [row(n=True)], [dict(row(), secret="x")],
                     [dict(row(),messages=[])], [dict(row(),title="x"*241)]):
            with patch.object(host,"_run") as runner, self.assertRaises(host.HostError):
                try:
                    host.infer(rows, KNOWN)
                finally:
                    runner.assert_not_called()

    def test_cli_options_and_data_separation(self):
        answer=json.dumps({"items":[result()]})
        commands=[]
        def command(argv, **kw):
            commands.append(argv)
            if len(commands)==1:
                return subprocess.CompletedProcess(argv,0,b"",b"Logged in using ChatGPT")
            self.assertIn(row()["messages"][0]["text"].encode(),kw["input"])
            self.assertNotIn("北风图鉴",str(argv))
            self.assertNotIn("OPENAI_API_KEY",kw["env"])
            self.assertNotIn("CODEX_THREAD_ID",kw["env"])
            self.assertEqual(kw["stderr"],subprocess.DEVNULL)
            self.assertEqual(len(list(Path(kw["cwd"]).iterdir())),1)
            self.assertEqual(json.loads(Path(argv[-2]).read_text())["type"],"object")
            return subprocess.CompletedProcess(argv,0,events(stream(answer)))
        with patch.object(host,"desktop_cli",return_value=Path("codex")),patch.object(host.subprocess,"run",side_effect=command):
            items,usage=host.infer([row()],KNOWN)
        self.assertEqual(items,[result()])
        self.assertEqual(usage,dict(input_tokens=100,output_tokens=20))
        for arg in ("--ephemeral","--ignore-user-config","--no-subagents","--no-read-memories","read-only","disabled"):
            self.assertIn(arg,commands[-1])
        self.assertEqual([commands[-1][i+1] for i,x in enumerate(commands[-1]) if x=="--disable"],host.OFF)

    @unittest.skipUnless(sys.platform == "win32", "Windows environment")
    def test_windows_profile(self):
        import os
        with patch.dict(os.environ, {"CODEX_HOME": "D:/separate", "CODEX_THREAD_ID": "private",
                                     "OPENAI_API_KEY": "dummy", "HOME": "foreign"}):
            env=host._environment()
            self.assertEqual(env["CODEX_HOME"],"D:/separate")
            self.assertIn("USERPROFILE",env)
            for k in ["HOME","OPENAI_API_KEY","CODEX_THREAD_ID"]:
                self.assertNotIn(k,env)

    def test_no_credentials_fallback(self):
        with patch.object(host,"desktop_cli",return_value=Path("codex")),patch.object(host.subprocess,"run",
                 return_value=subprocess.CompletedProcess([],0,b"other provider",b"")) as runner:
            with self.assertRaisesRegex(host.HostError,"host_login_required"):
                host.infer([row()],KNOWN)
            self.assertEqual(runner.call_count,1)

    def test_bad_events_and_duplicate_fields(self):
        lines=stream("placeholder")
        tool=dict(type="item.completed",item=dict(type="command_execution"))
        for group in (lines[:-1], lines[:2]+[tool]+lines[2:], lines[:2]+lines[1:],
                      lines[:2]+[lines[2]]+lines[2:]):
            with self.assertRaises(host.HostError):
                host._events(events(group))
        with patch.object(host,"_run",return_value=('{"items":[],"items":[]}',{})):
            with self.assertRaises(host.HostError):
                host.infer([row()],KNOWN)

    def test_sanitized_errors(self):
        for problem in (subprocess.TimeoutExpired("sensitive",1),FileNotFoundError("sensitive")):
            with patch.object(host,"_run",side_effect=problem):
                with self.assertRaises(host.HostError) as error:
                    host.infer([row()],KNOWN)
                self.assertNotIn("sensitive",str(error.exception))
        with patch.object(host,"_run",return_value=("NOT_JSON_SENSITIVE",{})):
            with self.assertRaises(host.HostError) as error:
                host.infer([row()],KNOWN)
            self.assertEqual(str(error.exception),"host_bad_result")


if __name__ == "__main__":
    unittest.main()
