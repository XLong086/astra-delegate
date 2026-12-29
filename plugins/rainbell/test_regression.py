"""Regression only. These are NOT fresh blind trials."""

import json
from pathlib import Path
from unittest import TestCase

import evaluate
from learner import classify


class Regression(TestCase):
    def test_negation_and_other_people(self):
        for msg in (
            "我从来没说过学生那份一律只给题目。",
            "编辑说她习惯给新读者发通知时先讲地点。",
            "现在取消了以后写学生稿时保留提示的规定。",
            "据说她习惯在教师稿上保留提示。",
        ):
            self.assertIsNone(classify(msg)[1])

    def test_dev_negatives(self):
        r = evaluate.evaluate(evaluate.ITEMS, classify)
        self.assertEqual(r["metrics"]["exclude_correct"], 12)
        self.assertEqual(r["metrics"]["literal_correct"], 6)

    def test_regression_after_held_out(self):
        items = json.loads(Path(__file__).with_name("unseen.json").read_text())
        self.assertEqual(len(items), 36)
        r = evaluate.evaluate(items, classify)
        self.assertEqual(r["metrics"]["exclude_correct"], 18)
        self.assertGreaterEqual(r["metrics"]["natural_correct"], 10)

    def test_replay_matches_all_gates(self):
        from studio import CASES, collect

        for case in CASES:
            for name, rows in collect(case.copy())["results"].items():
                for key, row in rows.items():
                    prediction = None
                    if key[1] == "1" and key[2:] != "off":
                        if name == "active":
                            prediction = case["normal"]
                        if name == "changed":
                            prediction = case["exception"]
                    self.assertEqual(row["prediction"], prediction)
                    self.assertEqual(row["authority"], "none")
