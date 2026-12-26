"""Evidence, reversible status changes and opt-in portability."""

from .fields import (
    FIELDS,
    PACK,
    array,
    enum,
    identifier,
    portable,
    project,
    require,
    rule_key,
    shape,
    unpack,
    utc,
    validate_rule,
    word,
)

SOURCES = "statement choice inference idea advice quote assistant import"
STATES = "pending active off replaced"


def new_id(store, kind):
    store["serial"] += 1
    return kind + str(store["serial"])


def get(store, table, key):
    identifier(key)
    require(key in store[table], "Unknown record in this vault.")
    return store[table][key]


def snapshot(card):
    return {
        "id": card["id"],
        "project": card["project"],
        "state": card["state"],
        "version": card["version"],
        **portable(card),
    }


def similar(a, b):
    return all(a[k] == b[k] for k in ("domain", "axis", "project", "when"))


def peers(store, item):
    return [x for x in store["cards"].values() if x["state"] != "replaced" and similar(x, item)]


def preview(req):
    shape(req, FIELDS + " project source evidence", "reason")
    validate_rule(req)
    project(req["project"])
    enum(req["source"], SOURCES)
    word(req["evidence"], 300)
    if "reason" in req:
        word(req["reason"], 200)
    return {"proposed": req, "saved": False, "scope": req["project"], "authority": "none"}


def propose(store, req):
    preview(req)
    rule = {"project": req["project"], **portable(req)}
    overlaps = peers(store, rule)
    for old in overlaps:
        if rule_key(old) == rule_key(rule):
            return {"card": snapshot(old), "duplicate": True}
    evidence = {k: req[k] for k in ("project", "source", "evidence")}
    if "reason" in req:
        evidence["reason"] = req["reason"]
    event = next(
        (
            k
            for k, e in store["events"].items()
            if req["source"] != "import"
            and {field: value for field, value in e.items() if field != "recorded"} == evidence
        ),
        None,
    )
    if event is None:
        event = new_id(store, "e")
        store["events"][event] = dict(evidence, recorded=utc())
    key = new_id(store, "c")
    card = dict(rule, id=key, family=key, event=event, version=1, state="pending", updated=utc())
    store["cards"][key] = card
    return {
        "card": snapshot(card),
        "duplicate": False,
        "review_alongside": [r["id"] for r in overlaps],
    }


def change(store, req, action):
    shape(req, "id", "replaces" if action == "approve" else "")
    card = get(store, "cards", req["id"])
    start, end = {
        "approve": ("pending", "active"),
        "suspend": ("active", "off"),
        "resume": ("off", "active"),
    }[action]
    require(card["state"] == start, "That transition is not allowed.")
    if "replaces" in req:
        old = get(store, "cards", req["replaces"])
        require(old["state"] in ("active", "off"), "Only a current card can be replaced.")
        require(
            all(old[k] == card[k] for k in ("domain", "axis", "project")),
            "Cannot replace across scopes or decisions.",
        )
        old.update(state="replaced", updated=utc())
        card.update(family=old["family"], version=old["version"] + 1)
    require(
        not any(
            r["state"] in ("active", "off") and r["id"] != card["id"] for r in peers(store, card)
        ),
        "Conflicting rule. Review it and name the card to replace.",
    )
    card.update(state=end, updated=utc())
    return {"card": snapshot(card), "authority": "none"}


def forget(store, req):
    shape(req, "id")
    key = identifier(req["id"])
    if key.startswith("e"):
        get(store, "events", key)
        families = {r["family"] for r in store["cards"].values() if r["event"] == key}
    else:
        families = {get(store, "cards", key)["family"]}
    # Purge the family so a correction cannot silently reactivate an old version.
    gone = {k for k, r in store["cards"].items() if r["family"] in families}
    old_events = len(store["events"])
    for k in gone:
        del store["cards"][k]
    keep = {r["event"] for r in store["cards"].values()}
    store["events"] = {k: e for k, e in store["events"].items() if k in keep}
    tests = [k for k, r in store["trials"].items() if gone.intersection(r["basis"])]
    for k in tests:
        del store["trials"][k]
    return {"cards": len(gone), "events": old_events - len(keep), "trials": len(tests)}


def list_cards(store, req):
    shape(req, "project", "domain state")
    project(req["project"])
    if "domain" in req:
        identifier(req["domain"])
    if "state" in req:
        enum(req["state"], STATES)
    return {
        "cards": [
            snapshot(c) for c in store["cards"].values() if all(c[k] == v for k, v in req.items())
        ]
    }


def explain(store, req):
    shape(req, "id")
    card = get(store, "cards", req["id"])
    return {
        "card": snapshot(card),
        "event": card["event"],
        "updated": card["updated"],
        "basis": store["events"][card["event"]],
    }


def export_cards(store, req):
    shape(req, "ids")
    ids = array(req["ids"], 1, 32)
    cards = [get(store, "cards", k) for k in ids]
    require(all(c["state"] == "active" for c in cards), "Only active judgments may be exported.")
    require(len({c["project"] for c in cards}) == 1, "Review one scope per export.")
    pack = {"format": PACK, "cards": [portable(c) for c in cards]}
    unpack(pack)
    return pack


def bring(store, req, apply=False):
    shape(req, "project bundle")
    target = identifier(req["project"])
    results = []
    for card in unpack(req["bundle"]):
        proposal = dict(
            card, project=target, source="import", evidence="User-selected portable card"
        )
        if apply:
            results.append(propose(store, proposal))
        else:
            results.append(
                {"incoming": card, "overlap": [snapshot(c) for c in peers(store, proposal)]}
            )
    return {"project": target, "items": results, "authority": "none"}


def route(store, action, req):
    if action in ("approve", "suspend", "resume"):
        return change(store, req, action)
    if action in ("inspect-import", "import"):
        return bring(store, req, action == "import")
    if action == "clear":
        shape(req, "confirm")
        require(req["confirm"] == "erase-this-vault", "Explicit confirmation required.")
        for name in ("events", "cards", "trials"):
            store[name].clear()
        return {"cleared": True}
    return {
        "list": list_cards,
        "explain": explain,
        "propose": propose,
        "export": export_cards,
        "forget": forget,
    }[action](store, req)
