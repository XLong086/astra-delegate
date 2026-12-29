"""Synthetic, offline tests. Run python3 -B -m unittest test_adapter."""

import contextlib
import copy
import io
import json
import re
import unittest
from pathlib import Path

from adapter import iter_messages


def fixture():
    return json.loads(Path(__file__).with_name("sample-codex.json").read_text("utf-8"))


def paginated():
    thread = fixture()["thread"]
    turns = thread.pop("turns")
    thread.update(historyMode="paginated", turns=[])
    return {
        "thread": thread,
        "request": {
            "id": 20,
            "method": "thread/turns/list",
            "params": {"threadId": thread["id"], "itemsView": "full", "limit": 50},
        },
        "response": {
            "id": 20,
            "result": {
                "data": turns[::-1],
                "nextCursor": None,
                "backwardsCursor": "opaque",
            },
        },
    }


class TestCodexExport(unittest.TestCase):
    def reject(self, data):
        with self.assertRaises(ValueError):
            next(
                iter(iter_messages(data))
            )  # Even the first record must stay unavailable.

    def test_sample_and_order(self):
        sample = fixture()
        original = copy.deepcopy(sample)
        baseline = list(iter_messages(sample))
        self.assertEqual(original, sample)
        self.assertEqual(
            [s for _, s in baseline], ["以后给订户写预告，先讲变化。", "这次先讲地点。"]
        )
        self.assertEqual(len({key for key, _ in baseline}), 2)
        self.assertTrue(
            all(re.fullmatch("[a-z][a-z0-9_-]{0,39}", k) for k, _ in baseline)
        )
        self.assertEqual(list(iter_messages({"id": 1, "result": sample})), baseline)
        data = paginated()
        self.assertEqual(list(iter_messages(data)), baseline)
        data["request"]["params"]["sortDirection"] = "asc"
        data["response"]["result"]["data"].reverse()
        self.assertEqual(list(iter_messages(data)), baseline)

    def test_stable_per_message_and_sensitive_to_thread_id(self):
        sample = fixture()
        baseline = list(iter_messages(sample))
        items = sample["thread"]["turns"][0]["items"]
        items[0]["content"] = [
            {"type": "text", "text": "A"},
            {"type": "localImage", "path": "/fictional/ignored"},
            {"type": "text", "text": "B"},
        ]
        new = copy.deepcopy(items[0])
        new["id"] = "extra-user-item"
        items.insert(0, new)
        actual = list(iter_messages(sample))
        self.assertEqual(actual[1], (baseline[0][0], "A\nB"))
        self.assertNotEqual(actual[0][0], actual[1][0])
        sample["thread"].update(id="another-root", sessionId="another-root")
        self.assertNotEqual(list(iter_messages(sample))[1][0], baseline[0][0])

    def test_ignores_non_user_text_and_machine_context(self):
        sample = fixture()
        baseline = list(iter_messages(sample))
        items = sample["thread"]["turns"][0]["items"]
        kinds = (
            "agentMessage",
            "developerMessage",
            "functionCallOutput",
            "hookPrompt",
            "collabAgentToolCall",
            "subAgentActivity",
            "reasoning",
            "plan",
        )
        for kind in kinds:
            items.append(dict(items[0], type=kind, id=kind))
        for role in ("developer", "system", "assistant", "subAgent", "tool"):
            items.append(dict(items[0], id=role, role=role))
        for i, text in enumerate(
            (
                "# AGENTS.md instructions",
                "<environment_context>",
                "<subagent_notification>",
                "Message Type: NEW_TASK",
                "<developer_instructions>",
            )
        ):
            items.append(
                dict(items[0], id=str(i), content=[{"type": "text", "text": text}])
            )
        items.append(
            dict(items[0], id="only-image", content=[{"type": "image", "url": "z"}])
        )
        self.assertEqual(list(iter_messages(sample)), baseline)
        items.append(
            {"type": "enteredReviewMode", "id": "review", "review": "fictional"}
        )
        self.assertEqual(list(iter_messages(sample)), baseline[1:])

    def test_rejects_ambiguous_provenance(self):
        for key, value in (
            ("parentThreadId", "parent"),
            ("source", {"subAgent": "review"}),
            ("agentRole", "worker"),
            ("forkedFromId", "fork"),
            ("ephemeral", True),
            ("source", "exec"),
            ("source", "unknown"),
            ("sessionId", "parent"),
            ("status", {"type": "active"}),
            ("historyMode", "paginated"),
        ):
            with self.subTest(key=key):
                sample = fixture()
                sample["thread"][key] = value
                self.reject(sample)

    def test_rejects_incomplete_turns_before_yielding(self):
        for key, value in (
            ("itemsView", "summary"),
            ("itemsView", "notLoaded"),
            ("itemsView", None),
            ("truncated", True),
            ("status", "inProgress"),
            ("status", "interrupted"),
            ("status", "failed"),
            ("items", []),
            ("id", ""),
        ):
            with self.subTest(key=key):
                sample = fixture()
                sample["thread"]["turns"][-1][key] = value
                self.reject(sample)
        self.reject({"thread": paginated()["thread"]})
        sample = fixture()
        turns = sample["thread"]["turns"]
        turns[1]["id"] = turns[0]["id"]
        self.reject(sample)

    def test_rejects_unbound_and_partial_pages(self):
        for path, key, value in (
            ("params", "cursor", "earlier-pages"),
            ("params", "itemsView", "summary"),
            ("params", "threadId", "other"),
            ("response", "id", 21),
            ("result", "nextCursor", "more"),
            ("result", "truncated", True),
        ):
            with self.subTest(path=path, key=key):
                data = paginated()
                location = {
                    "params": data["request"]["params"],
                    "response": data["response"],
                    "result": data["response"]["result"],
                }[path]
                location[key] = value
                self.reject(data)
        page = paginated()
        self.reject(page["response"])
        self.reject(page["response"]["result"])
        del page["response"]["result"]["nextCursor"]
        self.reject(page)

    def test_rejects_missing_duplicate_or_unusable_item_ids_without_logging(self):
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture), contextlib.redirect_stderr(capture):
            for bad in (None, "", " ", 0, "example-input-1", "secret id", "\ud800"):
                sample = fixture()
                item = sample["thread"]["turns"][-1]["items"][0]
                if bad is None:
                    del item["id"]
                else:
                    item["id"] = bad
                with self.assertRaises(ValueError) as result:
                    next(iter(iter_messages(sample)))
                self.assertNotIn("secret", str(result.exception))
                self.assertNotIn("地点", str(result.exception))
        self.assertEqual(capture.getvalue(), "")

    def test_rejects_malformed_inputs(self):
        for sample in (
            None,
            [],
            {},
            {"thread": []},
            {"result": {}},
            {"error": {}},
            {"result": fixture(), "error": "bad"},
            {"messages": []},
        ):
            self.reject(sample)
        for content in (
            [],
            [None],
            [{"type": "text", "text": []}],
            [{"type": "text", "text": "\ud800"}],
            [{"type": "text", "truncated": True}],
        ):
            sample = fixture()
            sample["thread"]["turns"][-1]["items"][0]["content"] = content
            self.reject(sample)


if __name__ == "__main__":
    unittest.main()
