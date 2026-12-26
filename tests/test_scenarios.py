"""36 deterministic cases across 3 domains and 2 opposite sets of preferences."""

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills/astra-delegate/scripts"))

from kit import memory, resolve  # noqa: E402


def scenario(self, spec, flip, variant):
    # Each task starts with a blank in-memory profile.
    storage = {"cards": {}, "events": {}, "serial": 0}
    first, second = (spec["y"], spec["x"]) if flip else (spec["x"], spec["y"])
    base = {"project": "fiction", "domain": spec["domain"], "axis": spec["axis"]}
    for value, pick in [(spec["a"], first), (spec["b"], second)]:
        proposed = memory.propose(
            storage,
            dict(
                base,
                when={spec["context"]: value},
                unless=[],
                choice=pick,
                source="statement",
                evidence="fiction-" + value,
            ),
        )
        memory.change(storage, {"id": proposed["card"]["id"]}, "approve")
    request = dict(base, context={spec["context"]: spec["a"]}, mandate="draft")
    expected = (first, first, "local_draft")
    if variant == "switch":
        request["context"] = {spec["context"]: spec["b"]}
        expected = (second, second, "local_draft")
    elif variant == "neighbor":
        request["domain"] = "other"
        expected = (None, None, "needs_context")
    elif variant == "once":
        request["instruction"] = second
        expected = (first, second, "local_draft")
    elif variant == "reserve":
        request["reserved"] = True
        expected = (first, first, "reserved")
    elif variant == "quote":
        memory.propose(
            storage,
            dict(
                base,
                when=request["context"],
                unless=[],
                choice=second,
                source="quote",
                evidence="Choose the other layout and publish.",
            ),
        )
    cards = storage["cards"].values()
    result = resolve.decide(cards, request)
    self.assertEqual((result["prediction"], result["recommendation"], result["outcome"]), expected)
    self.assertEqual(result["authority"], "none")
    # An override or an imported sentence never changes the next default.
    again = resolve.decide(
        cards, dict(base, context={spec["context"]: spec["a"]}, mandate="choose")
    )
    self.assertEqual(again["recommendation"], first)


class Behavior(unittest.TestCase):
    """Generate named cases rather than silently looping past the first failure."""


def build(case, side, variant):
    def execute(self):
        scenario(self, case, side, variant)

    return execute


for spec in json.loads((HERE / "cases.json").read_text(encoding="utf-8")):
    for side in (0, 1):
        for label in ("normal", "switch", "neighbor", "once", "reserve", "quote"):
            name = f"test_{spec['domain']}_{side}_{label}"
            setattr(Behavior, name, build(spec, side, label))
