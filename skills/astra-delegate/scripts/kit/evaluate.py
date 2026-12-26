"""Sealed predictions, temporal replay and a small workload comparison."""

import hashlib
import json
from datetime import datetime

from .fields import array, enum, identifier, number, require, shape, utc, word
from .memory import get, new_id
from .resolve import lookup


def fingerprint(req):
    question = word(req["question"], 360)
    options = array(req["options"], 2, 12)
    for option in options:
        word(option, 240)
    require(len(set(options)) == len(options), "Options must be distinct.")
    data = json.dumps([question, options], ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def seal(store, req):
    shape(req, "project domain axis context case question options model", "guess")
    signature = fingerprint(req)
    model = word(req["model"], 80)
    case = identifier(req["case"])
    idx = lookup(store["cards"].values(), req)
    history = store["trials"].values()
    require(
        not any(
            t["project"] == req["project"] and (t["case"] == case or t["fingerprint"] == signature)
            for t in history
        ),
        "A trial for this case or question already exists.",
    )
    opts = req["options"]
    selected = idx["prediction"]
    guess = opts.index(selected) + 1 if selected in opts else None
    if "guess" in req:
        guess = req["guess"]
        if guess is not None:
            number(guess, 1, len(opts))
    key = new_id(store, "t")
    store["trials"][key] = dict(
        case=case,
        project=req["project"],
        domain=req["domain"],
        axis=req["axis"],
        model=model,
        fingerprint=signature,
        engine="assistant" if "guess" in req else "rules",
        revision=store["revision"],
        basis=idx["basis"],
        sealed=utc(),
        options=len(opts),
        guess=guess,
        status="open",
        answer=None,
    )
    return {"id": key, "case": case, "saved": "prediction locked", "options": len(opts)}


def mark(store, req):
    shape(req, "id status", "question options answer")
    trial = get(store, "trials", req["id"])
    require(trial["status"] == "open", "This trial is already closed.")
    status = enum(req["status"], "independent exposed skipped")
    if status != "skipped":
        shape(req, "id status question options answer")
        require(fingerprint(req) == trial["fingerprint"], "Question or option order changed.")
        trial["answer"] = number(req["answer"], 1, trial["options"])
    else:
        shape(req, "id status")
    trial.update(status=status, closed=utc())
    if status == "skipped":
        return {"id": req["id"], "status": status}
    return {
        "id": req["id"],
        "status": status,
        "prediction": trial["guess"],
        "answer": trial["answer"],
        "counts": status == "independent",
    }


def count(trials, eligible="independent"):
    valid = [t for t in trials if t["status"] == eligible]
    answered = [t for t in valid if t["guess"] is not None]
    matches = sum(t["guess"] == t["answer"] for t in answered)
    return dict(
        total=len(trials),
        **{eligible: len(valid)},
        predicted=len(answered),
        agreed=matches,
        abstained=len(valid) - len(answered),
        open=sum(t["status"] == "open" for t in trials),
        skipped=sum(t["status"] == "skipped" for t in trials),
        exposed=sum(t["status"] == "exposed" for t in trials),
        coverage=round(len(answered) / len(valid), 4) if valid else None,
        agreement=round(matches / len(answered), 4) if answered else None,
    )


def report(store, req):
    shape(req, "project", "domain axis")
    for val in req.values():
        identifier(val)
    trials = [t for t in store["trials"].values() if all(t[k] == v for k, v in req.items())]
    by_group = {}
    for trial in trials:
        group = (trial["domain"], trial["axis"], trial["model"], trial["engine"])
        by_group.setdefault(group, []).append(trial)
    return {
        "overall": count(trials),
        "groups": [
            dict(domain=k[0], axis=k[1], model=k[2], engine=k[3], **count(batch))
            for k, batch in sorted(by_group.items())
        ],
        "unresolved": [
            {"id": k, "case": t["case"]}
            for k, t in store["trials"].items()
            if t["status"] == "open" and t in trials
        ],
        "disagreements": [
            t["case"]
            for t in trials
            if t["status"] == "independent" and t["guess"] is not None and t["guess"] != t["answer"]
        ],
    }


def replay(req):
    """Read only the past prefix. Deliberately isolated from today's live vault."""
    shape(req, "history")
    rules, results, used = {}, [], set()
    last = None
    for row in array(req["history"], 1, 256):
        shape(row, "time case project domain axis context answer learn")
        moment = datetime.fromisoformat(word(row["time"], 40).replace("Z", "+00:00"))
        require(
            moment.tzinfo and (last is None or moment > last),
            "Use strictly increasing times with offsets.",
        )
        last = moment
        key = identifier(row["case"])
        require(key not in used, "Repeated case. Remove duplicates and answer variants.")
        used.add(key)
        require(type(row["learn"]) is bool and row["context"], "Name the facts known at that time.")
        pred = lookup(rules.values(), row)
        answer = word(row["answer"], 240)
        results.append(
            {
                "case": key,
                "status": "historical",
                "guess": pred["prediction"],
                "answer": answer,
                "basis": pred["basis"],
            }
        )
        if row["learn"]:
            index = (
                row["project"],
                row["domain"],
                row["axis"],
                tuple(sorted(row["context"].items())),
            )
            rules[index] = dict(
                id=key,
                project=row["project"],
                domain=row["domain"],
                axis=row["axis"],
                when=row["context"],
                unless=[],
                choice=answer,
                state="active",
            )
    return {
        "kind": "historical_replay",
        "summary": count(results, "historical"),
        "rows": results,
        "saved": False,
    }


def compare(req):
    """Aggregate observed effort; missing timing remains unknown."""
    shape(req, "rows")
    buckets = {}
    for r in array(req["rows"], 1, 256):
        shape(
            r,
            "method interruptions seconds overhead usable rework overruns false_done",
            "applicable applied",
        )
        if "applicable" in r or "applied" in r:
            require(
                all(type(r.get(k)) is bool for k in ("applicable", "applied")),
                "Provide both applicable and applied as booleans or omit both.",
            )
        method = enum(r["method"], "baseline note delegate")
        for field in ("interruptions", "rework", "overruns", "false_done", "seconds", "overhead"):
            if field in ("seconds", "overhead") and r[field] is None:
                continue
            number(r[field])
        require(
            r["usable"] is None or type(r["usable"]) is bool, "usable must be true, false or null."
        )
        buckets.setdefault(method, []).append(r)
    output = {}
    for name, rows in buckets.items():
        timed = all(t["seconds"] is not None and t["overhead"] is not None for t in rows)
        rated = [t for t in rows if "applicable" in t]
        relevant = [t for t in rated if t["applicable"]]
        unrelated = [t for t in rated if not t["applicable"]]
        output[name] = dict(
            application=dict(
                applicable=len(relevant),
                missed=sum(not t["applied"] for t in relevant),
                inapplicable=len(unrelated),
                misapplied=sum(t["applied"] for t in unrelated),
                unassessed=len(rows) - len(rated),
            ),
            overhead_seconds=sum(t["overhead"] for t in rows)
            if all(t["overhead"] is not None for t in rows)
            else None,
            tasks=len(rows),
            usable=sum(t["usable"] is True for t in rows),
            unrated=sum(t["usable"] is None for t in rows),
            total_seconds=sum(t["seconds"] + t["overhead"] for t in rows) if timed else None,
            **{
                k: sum(t[k] for t in rows)
                for k in ("interruptions", "rework", "overruns", "false_done")
            },
        )
    return {"observations": output, "saved": False}
