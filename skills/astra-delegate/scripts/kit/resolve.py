"""A small decision aid. Pure functions, no permissions or side effects."""

from .fields import conditions, enum, identifier, require, shape, word


def fits(pattern, context):
    if any(context[k] != v for k, v in pattern.items() if k in context):
        return "different"
    return "yes" if pattern.keys() <= context.keys() else "missing"


def applicable(card, context):
    match = fits(card["when"], context)
    exceptions = {fits(group, context) for group in card["unless"]}
    if match == "different":
        return "no"
    if "yes" in exceptions:
        return "excluded" if match == "yes" else "no"
    if "missing" in exceptions or match == "missing":
        return "missing"
    return "yes"


def lookup(cards, req):
    for name in ("project", "domain", "axis"):
        identifier(req[name])
    facts = conditions(req["context"], empty=True)
    cards = list(cards)
    for scope in (req["project"], "*"):
        pool = [
            c
            for c in cards
            if c["state"] == "active"
            and c["project"] == scope
            and c["domain"] == req["domain"]
            and c["axis"] == req["axis"]
        ]
        matches = [c for c in pool if applicable(c, facts) == "yes"]
        unknown = [c for c in pool if applicable(c, facts) == "missing"]
        if unknown:
            return {
                "prediction": None,
                "reason": "missing_context",
                "basis": [c["id"] for c in unknown + matches],
            }
        excluded = [c for c in pool if applicable(c, facts) == "excluded"]
        if excluded:
            # An explicit local exception must not revive a broader default.
            matches = [
                c
                for c in matches
                if all(
                    (e["when"].items() | pattern.items()) <= c["when"].items()
                    for e in excluded
                    for pattern in e["unless"]
                    if fits(pattern, facts) == "yes"
                )
            ]
            if not matches:
                return {
                    "prediction": None,
                    "reason": "exception",
                    "basis": [c["id"] for c in excluded],
                }
        if not matches:
            continue
        # Extra independent conditions are incomparable. Only a strict superset wins.
        best = [
            c for c in matches if not any(c["when"].items() < d["when"].items() for d in matches)
        ]
        choices = {c["choice"] for c in best}
        return {
            "prediction": best[0]["choice"] if len(choices) == 1 else None,
            "reason": "match" if len(choices) == 1 else "conflict",
            "basis": [c["id"] for c in best],
        }
    return {"prediction": None, "reason": "no_basis", "basis": []}


def decide(cards, req):
    shape(req, "project domain axis context mandate", "reserved instruction best")
    mandate = enum(req["mandate"], "advice choose draft deliver pause")
    reserved = req.get("reserved", False)
    require(type(reserved) is bool, "reserved must be a boolean.")
    for field in ("instruction", "best"):
        if field in req:
            word(req[field], 240)
    for k in ("project", "domain", "axis"):
        identifier(req[k])
    conditions(req["context"], empty=True)
    if mandate == "pause":
        return {
            "outcome": "paused",
            "authority": "none",
            "recommendation": None,
            "prediction": None,
            "basis": [],
            "reason": "paused",
        }
    prediction = lookup(cards, req)
    source = next((name for name in ("instruction", "best") if name in req), "prediction")
    suggestion = req.get(source, prediction["prediction"])
    if mandate == "advice":
        outcome = "advice_only"
    elif reserved:
        outcome = "reserved"
    elif suggestion is None:
        outcome = "needs_context"
    else:
        outcome = {"choose": "choose_only", "draft": "local_draft", "deliver": "verify_local"}[
            mandate
        ]
    return {
        **prediction,
        "recommendation": suggestion,
        "from": source if suggestion else None,
        "outcome": outcome,
        "authority": "none",
    }


def demo():
    base = dict(project="tide", domain="invitation", axis="opening")
    rules = [
        dict(base, when={"purpose": p}, choice=c, state="active", unless=[], id="c" + str(i))
        for i, (p, c) in enumerate((("keepsake", "art"), ("directions", "venue")), 1)
    ]
    tasks = [
        ("keepsake", {}),
        ("directions", {}),
        ("keepsake", {"instruction": "venue"}),
        ("keepsake", {"reserved": True}),
        ("other", {}),
        ("keepsake", {"mandate": "advice"}),
    ]
    outputs = []
    for p, extras in tasks:
        question = {**base, "context": {"purpose": p}, "mandate": "draft", **extras}
        outputs.append({"input": question, "result": decide(rules, question)})
    return {"fictional": True, "writes": False, "cases": outputs}
