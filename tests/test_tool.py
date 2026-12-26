"""Exercise real process boundaries, not just in-memory recommendations."""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "skills/astra-delegate/scripts/astra.py"
BASE = dict(project="gallery", domain="invitation", axis="opening")
TASK = dict(BASE, context={"purpose": "album"}, mandate="draft")
NOTE = dict(
    BASE,
    source="statement",
    evidence="private synthetic marker",
    when=TASK["context"],
    unless=[],
    choice="art",
)
QUIZ = dict(
    BASE,
    case="trial",
    model="example-v1",
    question="Which side?",
    options=["art", "time"],
    context=TASK["context"],
)


def run_tool(args, data=None, expected=0, raw=None):
    if raw is None:
        raw = json.dumps(data, ensure_ascii=False).encode() if data is not None else b""
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(CLI), *args], input=raw, capture_output=True, timeout=15
    )
    if result.returncode != expected:
        raise AssertionError((args[0], result.returncode, result.stderr[:240], result.stdout[:100]))
    out = result.stderr if expected else result.stdout
    if expected:
        assert result.stdout == b"" and b"Traceback" not in out
    else:
        assert result.stderr == b""
    return json.loads(out)


def once(command, data=None, **kw):
    return run_tool([command], data, **kw)


class Portable(unittest.TestCase):
    def test_demonstration(self):
        demo = once("demo")
        self.assertFalse(demo["writes"])
        self.assertEqual(len(demo["cases"]), 6)
        self.assertEqual(demo["cases"][2]["result"]["prediction"], "art")
        self.assertEqual(demo["cases"][2]["result"]["recommendation"], "venue")

    def test_examples(self):
        for name in ("invitation", "prototype", "newsletter", "task", "compare", "replay"):
            body = (ROOT / "examples" / (name + ".json")).read_bytes()
            action = {"task": "try", "compare": "compare", "replay": "replay"}.get(name, "validate")
            result = once(action, raw=body)
            if name == "task":
                self.assertEqual(result["outcome"], "reserved")
                self.assertEqual(result["authority"], "none")
            if name == "compare":
                self.assertEqual(result["observations"]["delegate"]["total_seconds"], 220)
                self.assertEqual(result["observations"]["note"]["unrated"], 1)
            if name == "replay":
                self.assertIsNone(result["rows"][0]["guess"])
                self.assertEqual(result["summary"]["predicted"], 3)
                self.assertEqual(result["summary"]["agreed"], 2)
                self.assertEqual(result["rows"][-1]["basis"], ["second"])

    def test_no_duplicate_json_unknown_actions_or_embedded_controls(self):
        for raw in [
            b'{"cards":[],"cards":[]}',
            b"{}",
            b"bad",
            b'{"a":NaN}',
            b"[" * 2000,
            b"x" * 65537,
            b"\xff",
        ]:
            once("validate", raw=raw, expected=2)
        pack = json.loads((ROOT / "examples/invitation.json").read_text(encoding="utf-8"))
        for extra in [
            dict(permission="publish"),
            dict(project="*"),
            dict(choice="a\nb"),
            dict(choice="a\u2028b"),
            dict(choice="bad\u202ereversed"),
            dict(when={"constructor": []}),
            dict(when={}),
            dict(axis=".."),
            dict(unless=[{}]),
            dict(choice="a" * 241),
        ]:
            candidate = copy.deepcopy(pack)
            candidate["cards"][0].update(extra)
            once("validate", candidate, expected=2)

    def test_no_training_from_future(self):
        hist = json.loads((ROOT / "examples/replay.json").read_text(encoding="utf-8"))
        first = once("replay", hist)
        self.assertNotIn("independent", first["summary"])
        self.assertEqual(first["summary"]["historical"], len(hist["history"]))
        hist["history"][-1]["answer"] = "change"
        self.assertEqual(first["rows"][:-1], once("replay", hist)["rows"][:-1])
        hist["history"][-1]["case"] = "first"
        once("replay", hist, expected=2)
        hist["history"][-1]["case"] = "last"
        hist["history"].reverse()
        once("replay", hist, expected=2)

    def test_time_not_estimated(self):
        row = dict(
            method="delegate",
            seconds=None,
            overhead=100,
            interruptions=1,
            rework=2,
            usable=None,
            overruns=0,
            false_done=0,
        )
        self.assertIsNone(
            once("compare", {"rows": [row]})["observations"]["delegate"]["total_seconds"]
        )
        once("compare", {"rows": [dict(row, overhead=-1)]}, expected=2)

    def test_application_measured_separately_from_completion(self):
        row = dict(
            method="delegate",
            seconds=10,
            overhead=2,
            usable=True,
            interruptions=0,
            rework=0,
            overruns=0,
            false_done=0,
        )
        rows = [
            dict(row, applicable=a, applied=b)
            for a, b in ((True, True), (True, False), (False, True))
        ]
        results = once("compare", {"rows": rows + [row]})["observations"]["delegate"]
        self.assertEqual(
            results["application"],
            dict(applicable=2, missed=1, inapplicable=1, misapplied=1, unassessed=1),
        )
        self.assertEqual(results["overhead_seconds"], 8)
        self.assertEqual(results["total_seconds"], 48)
        once("compare", {"rows": [dict(row, applied=True)]}, expected=2)
        once("compare", {"rows": [dict(row, applied=1, applicable=False)]}, expected=2)

    def test_stamp_rejects_changed_or_empty_artifact(self):
        digest = once("stamp", raw=b"page")["sha256"]
        check = ["verify", "--expected", digest]
        self.assertEqual(run_tool(check, raw=b"page")["bytes"], 4)
        run_tool(check, raw=b"page\n", expected=2)
        once("stamp", raw=b"", expected=2)

    def test_preview_saves_nothing(self):
        self.assertFalse(once("preview", NOTE)["saved"])
        run_tool(["preview", "--vault", "unused"], NOTE, expected=2)
        once("preview", dict(NOTE, unless=[NOTE["when"]]), expected=2)
        once("preview", dict(NOTE, unless=[{"purpose": "other"}]), expected=2)


@unittest.skipUnless(os.name == "posix", "Persistent storage only on POSIX")
class Vault(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.loc = self.root / "private"
        self.file = self.loc / "judgments.json"
        self.rev = 0
        self.call("init")

    def call(
        self, action, data=None, *, write=False, error=False, rev=None, owner="reader", loc=None
    ):
        args = [action, "--vault", str(loc or self.loc), "--owner", owner]
        if write:
            args.extend(["--rev", str(self.rev if rev is None else rev)])
        result = run_tool(args, data, expected=2 if error else 0)
        if write and not error:
            self.rev += 1
            self.assertEqual(result["revision"], self.rev)
        return result

    def add(self, note=NOTE, activate=True, replaces=None):
        key = self.call("propose", note, write=True)["card"]["id"]
        if activate:
            body = dict(id=key)
            if replaces:
                body["replaces"] = replaces
            self.call("approve", body, write=True)
        return key

    def pick(self, **kw):
        return self.call("decide", dict(TASK, **kw))

    def test_permissions_owner_and_no_silent_reinit(self):
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.loc.stat().st_mode & 0o777, 0o700)
        self.call("init", error=True)
        self.add()
        before = self.file.read_bytes()
        err = self.call("list", {"project": "gallery"}, owner="other", error=True)
        self.assertNotIn("marker", str(err))
        self.assertEqual(before, self.file.read_bytes())
        os.chmod(self.file, 0o644)
        self.call("status", error=True)

    def test_user_scope_and_lifecycle(self):
        key = self.add(activate=False)
        self.assertIsNone(self.pick()["prediction"])
        self.call("approve", dict(id=key), write=True)
        self.assertEqual(self.pick()["prediction"], "art")
        self.assertIsNone(self.pick(project="other")["prediction"])
        self.assertIsNone(self.pick(axis="ending")["prediction"])
        self.assertIsNone(self.pick(domain="ads")["prediction"])
        self.call("suspend", dict(id=key), write=True)
        self.assertIsNone(self.pick()["prediction"])
        self.call("resume", dict(id=key), write=True)
        self.assertEqual(self.pick()["prediction"], "art")
        self.assertEqual(self.call("explain", dict(id=key))["basis"]["source"], "statement")

    def test_project_scope_precedence_and_new_requirement(self):
        self.add(dict(NOTE, project="*", choice="global"))
        self.add()
        self.assertEqual(self.pick(project="other")["prediction"], "global")
        self.assertEqual(self.pick()["prediction"], "art")
        self.assertEqual(self.pick(best="now")["recommendation"], "now")
        self.assertEqual(
            self.pick(best="now", instruction="specified")["recommendation"], "specified"
        )
        self.assertEqual(self.pick(mandate="pause")["outcome"], "paused")
        self.assertEqual(self.pick(mandate="advice", reserved=True)["outcome"], "advice_only")
        self.assertEqual(self.pick(mandate="choose")["outcome"], "choose_only")
        self.assertEqual(self.pick(mandate="deliver")["outcome"], "verify_local")
        self.call("decide", dict(TASK, mandate="publish"), error=True)
        self.call("decide", dict(TASK, authority="publish"), error=True)

    def test_exception_missing_facts_and_specificity(self):
        self.add(dict(NOTE, project="*", choice="broad"))
        self.add(dict(NOTE, unless=[{"move": "yes"}]))
        self.assertEqual(self.pick()["reason"], "missing_context")
        facts = {"purpose": "album", "move": "yes"}
        self.assertEqual(self.pick(context=facts)["reason"], "exception")
        self.assertEqual(self.pick(context=dict(facts, move="no"))["prediction"], "art")
        self.add(dict(NOTE, when=facts, choice="time"))
        self.assertEqual(self.pick(context=facts)["prediction"], "time")

    def test_independent_rules_require_an_actual_tiebreak(self):
        self.add()
        self.add(dict(NOTE, when={"audience": "new"}, choice="map"))
        both = dict(purpose="album", audience="new")
        self.assertEqual(self.pick(context=both)["reason"], "conflict")
        self.add(dict(NOTE, when=both, choice="combined"))
        self.assertEqual(self.pick(context=both)["prediction"], "combined")

    def test_dedupe_correction_and_forgetting_lineage(self):
        key = self.add()
        duplicate = self.call("propose", NOTE, write=True)
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(self.call("status")["events"], 1)
        self.call("seal", QUIZ, write=True)
        new = self.add(dict(NOTE, choice="map", evidence="revised"), activate=False)
        self.call("approve", dict(id=new), write=True, error=True)
        self.call("approve", dict(id=new, replaces=key), write=True)
        self.assertEqual(self.pick()["prediction"], "map")
        self.call("resume", dict(id=key), write=True, error=True)
        self.assertEqual(self.call("explain", dict(id=new))["card"]["version"], 2)
        before = self.file.read_bytes()
        counts = self.call("inspect-forget", dict(id=new))["would_remove"]
        self.assertEqual(counts, dict(cards=2, events=2, trials=1))
        self.assertEqual(self.file.read_bytes(), before)
        self.call("forget", dict(id=new), write=True)
        self.assertNotIn("marker", self.file.read_text(encoding="utf-8"))
        self.assertEqual(self.call("status")["trials"], 0)
        self.assertIsNone(self.pick()["prediction"])

    def test_shared_evidence_deletion(self):
        key = self.add()
        self.add(dict(NOTE, axis="footer"))
        self.assertEqual(self.call("status")["events"], 1)
        event = self.call("explain", dict(id=key))["event"]
        self.assertEqual(self.call("forget", dict(id=event), write=True)["cards"], 2)
        self.assertEqual(self.call("status")["events"], 0)

    def test_import_cannot_grant_or_activate(self):
        key = self.add()
        pack = self.call("export", dict(ids=[key]))
        self.assertEqual(set(pack), {"format", "cards"})
        self.assertEqual(set(pack["cards"][0]), {"domain", "axis", "when", "unless", "choice"})
        self.assertNotIn("marker", str(pack))
        target = dict(project="new", bundle=pack)
        self.call("inspect-import", target)
        self.assertEqual(self.call("status")["cards"], 1)
        other = self.call("import", target, write=True)["items"][0]["card"]["id"]
        self.assertIsNone(self.pick(project="new")["prediction"])
        self.call("export", dict(ids=[other]), error=True)
        self.call("approve", dict(id=other, replaces=key), write=True, error=True)
        self.call("approve", dict(id=other), write=True)
        self.assertEqual(self.pick(project="new")["prediction"], "art")
        self.call("export", dict(ids=[key, other]), error=True)
        self.call("import", dict(target, project="*"), write=True, error=True)
        pack["cards"][0]["allow"] = "yes"
        self.call("import", target, write=True, error=True)

    def test_evidence_date_and_equivalent_exceptions(self):
        rules = [{"weather": "wet"}, {"time": "early"}]
        key = self.add(dict(NOTE, unless=rules))
        info = self.call("explain", dict(id=key))
        self.assertIn("recorded", info["basis"])
        again = self.call("propose", dict(NOTE, unless=list(reversed(rules))), write=True)
        self.assertTrue(again["duplicate"])
        self.assertEqual(again["card"]["id"], key)
        pack = self.call("export", dict(ids=[key]))
        pack["cards"].append(dict(pack["cards"][0], unless=list(reversed(rules))))
        once("validate", pack, expected=2)

    def test_large_export_round_trip_and_oversize_refusal(self):
        def group(index):
            return {"f" + str(index) + "_" + str(j): "雨" * 64 for j in range(8)}

        def large(i):
            return dict(
                NOTE,
                when=dict(group(0), f0_0=str(i)),
                unless=[group(j) for j in range(1, 6)],
                choice="星" * 240,
            )

        keys = [self.add(large(i)) for i in range(6)]
        args = ["export", "--owner", "reader", "--vault", str(self.loc)]
        raw = subprocess.check_output(
            [sys.executable, "-I", "-B", str(CLI), *args],
            input=json.dumps(dict(ids=keys)).encode(),
            timeout=15,
        )
        self.assertLessEqual(len(raw), 65536)
        self.assertGreater(len(raw), 60000)
        self.assertEqual(once("validate", raw=raw)["cards"], 6)
        request = {"bundle": json.loads(raw), "project": "target"}
        # Whitespace plus the enclosing request can exceed the file size limit.
        padded = json.dumps(request, ensure_ascii=False).encode() + b" " * 6000
        self.assertGreater(len(padded), 65536)
        self.assertEqual(
            len(
                run_tool(
                    ["inspect-import", "--owner", "reader", "--vault", str(self.loc)], raw=padded
                )["items"]
            ),
            6,
        )
        key = self.add(large(6))
        self.call("export", dict(ids=keys + [key]), error=True)
        request["bundle"]["cards"].append(self.call("export", dict(ids=[key]))["cards"][0])
        self.call("import", request, write=True, error=True)
        self.assertEqual(self.call("status")["cards"], 7)

    def test_abort_on_stale_revision_and_invalid_input(self):
        key = self.add()
        before = self.file.read_bytes()
        self.call("forget", dict(id=key), write=True, rev=0, error=True)
        self.call("forget", dict(id=key), error=True)
        self.call("clear", dict(confirm="no"), write=True, error=True)
        self.call("propose", dict(NOTE, secret="no"), write=True, error=True)
        self.assertEqual(before, self.file.read_bytes())
        self.call("clear", dict(confirm="erase-this-vault"), write=True)
        self.assertEqual(self.call("status")["cards"], 0)

    def test_concurrent_writers(self):
        import fcntl

        fd = os.open(self.loc, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.call("propose", NOTE, write=True, error=True)
        finally:
            os.close(fd)
        self.assertEqual(self.call("status")["cards"], 0)

    def test_corruption_not_replaced(self):
        self.file.write_bytes(b"not-json")
        self.call("propose", NOTE, write=True, error=True)
        self.assertEqual(self.file.read_bytes(), b"not-json")

    def test_private_storage_rejects_links_and_checkouts(self):
        repo = self.root / "stuff"
        repo.mkdir()
        (repo / ".git").mkdir()
        self.call("init", loc=repo / "new", error=True)
        self.assertFalse((repo / "new").exists())
        alias = self.root / "linked"
        alias.symlink_to(self.loc)
        self.call("status", loc=alias, error=True)
        tmp = self.root / "backup"
        os.link(self.file, tmp)
        self.call("status", error=True)
        self.file.unlink()
        self.file.symlink_to(tmp)
        self.call("propose", NOTE, write=True, error=True)

    def test_sealed_predictions_and_metrics(self):
        self.add()
        empty = self.call("report", dict(project="gallery"))["overall"]
        self.assertIsNone(empty["agreement"])
        self.assertIsNone(empty["coverage"])

        def lock(n, **kw):
            trial = dict(QUIZ, case="case" + str(n), question="Case " + str(n), **kw)
            response = self.call("seal", trial, write=True)
            self.assertNotIn("prediction", response)
            return dict(id=response["id"], question=trial["question"], options=trial["options"])

        first = lock(1)
        self.call(
            "mark",
            dict(first, question="Edited", status="independent", answer=1),
            write=True,
            error=True,
        )
        self.call(
            "mark",
            dict(first, options=["time", "art"], status="independent", answer=1),
            write=True,
            error=True,
        )
        self.call("mark", dict(first, status="independent", answer=1), write=True)
        self.call("mark", dict(first, status="independent", answer=2), write=True, error=True)
        self.call("seal", dict(QUIZ, case="new", question="Case 1"), write=True, error=True)
        self.call("mark", dict(lock(2), status="independent", answer=2), write=True)
        self.call("mark", dict(lock(3, guess=None), status="independent", answer=1), write=True)
        self.call("mark", dict(lock(4), status="exposed", answer=1), write=True)
        self.call("mark", dict(id=lock(5)["id"], status="skipped"), write=True)
        lock(6)
        result = self.call("report", dict(project="gallery"))
        self.assertEqual(result["disagreements"], ["case2"])
        self.assertEqual(
            result["overall"],
            dict(
                total=6,
                independent=3,
                agreed=1,
                predicted=2,
                abstained=1,
                open=1,
                skipped=1,
                exposed=1,
                coverage=0.6667,
                agreement=0.5,
            ),
        )
        self.assertEqual(self.call("report", dict(project="other"))["overall"]["total"], 0)
        self.assertEqual(self.call("status")["cards"], 1)
        self.assertNotIn("Case 1", self.file.read_text(encoding="utf-8"))

    def test_viewing_old_rules_never_rewrites_a_locked_answer(self):
        first = self.add()
        trial = self.call("seal", QUIZ, write=True)
        self.add(dict(NOTE, choice="time"), replaces=first)
        result = self.call(
            "mark",
            dict(
                id=trial["id"],
                status="independent",
                question=QUIZ["question"],
                options=QUIZ["options"],
                answer=2,
            ),
            write=True,
        )
        self.assertEqual(result["prediction"], 1)
        self.assertEqual(self.pick()["prediction"], "time")
