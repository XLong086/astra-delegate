"""Strict, bounded JSON values. Never interpret an imported string as a directive."""

import json
import re
import unicodedata
from datetime import datetime, timezone


class Invalid(ValueError):
    """A user-facing failure. Keep messages independent of private input."""


def require(test, message):
    if not test:
        raise Invalid(message)


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def unique(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, "Duplicate JSON key.")
        out[k] = v
    return out


def reject_number(_):
    raise Invalid("Use finite JSON numbers.")


def read(stream, limit=65536):
    block = stream.read(limit + 1)
    require(len(block) <= limit, "Data too large. Use a smaller selection.")
    try:
        return json.loads(
            block.decode("utf-8-sig"), object_pairs_hook=unique, parse_constant=reject_number
        )
    except (ValueError, RecursionError) as error:
        if isinstance(error, Invalid):
            raise
        raise Invalid("Expected one valid UTF-8 JSON object.") from None


def shape(data, required, optional=""):
    require(isinstance(data, dict), "Expected a JSON object.")
    keys = set(required.split())
    require(keys <= data.keys(), "Required field missing. See the command reference.")
    require(
        data.keys() <= keys.union(optional.split()), "Unknown field. See the command reference."
    )


def array(data, lower, upper):
    require(isinstance(data, list) and lower <= len(data) <= upper, "List has the wrong length.")
    return data


def word(value, maximum=100):
    require(isinstance(value, str) and 0 < len(value) <= maximum, "Missing or oversized text.")
    require(
        value == value.strip()
        and not any(unicodedata.category(c).startswith("C") or c in "\u2028\u2029" for c in value),
        "Use one line of plain text with no surrounding spaces.",
    )
    require(unicodedata.normalize("NFC", value) == value, "Use Unicode NFC text.")
    return value


def identifier(value):
    require(
        isinstance(value, str) and re.fullmatch("[a-z][a-z0-9_-]{0,39}", value),
        "Use a short lowercase ID.",
    )
    return value


def project(value):
    return "*" if value == "*" else identifier(value)


def number(value, lo=0, hi=10**9):
    require(type(value) is int and lo <= value <= hi, "Expected an integer in range.")
    return value


def enum(value, options):
    require(
        isinstance(value, str) and value in options.split(),
        "Unknown value. Check the command reference.",
    )
    return value


def conditions(value, empty=False):
    require(
        isinstance(value, dict) and (empty or value) and len(value) <= 8, "Expected 1–8 conditions."
    )
    for k, v in value.items():
        identifier(k)
        word(v, 64)
    return value


# Exact allowlist for a portable rule. No scope, notes, parties or authority.
FIELDS = "domain axis when unless choice"
PACK = "astra-cards/1"


def validate_rule(row):
    identifier(row["domain"])
    identifier(row["axis"])
    conditions(row["when"])
    word(row["choice"], 240)
    exceptions = array(row["unless"], 0, 5)
    for i, exclusion in enumerate(exceptions):
        conditions(exclusion)
        require(exclusion not in exceptions[:i], "Duplicate exception.")
        require(not (exclusion.items() <= row["when"].items()), "Exception always true.")
        require(
            all(k not in row["when"] or row["when"][k] == v for k, v in exclusion.items()),
            "Unreachable exception. Use a separate condition.",
        )


def portable(row):
    return {k: row[k] for k in FIELDS.split()}


def rule_key(row):
    # The order of independent exception groups cannot change a choice.
    def items(group):
        return tuple(sorted(group.items()))

    return (
        row["domain"],
        row["axis"],
        items(row["when"]),
        tuple(sorted(items(g) for g in row["unless"])),
        row["choice"],
    )


def pack_bytes(bundle):
    raw = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    require(len(raw) <= 65536, "Card selection exceeds 64 KiB. Export fewer cards.")
    return raw


def unpack(bundle):
    shape(bundle, "format cards")
    require(bundle["format"] == PACK, "Unsupported card format.")
    cards = array(bundle["cards"], 1, 32)
    seen = set()
    for card in cards:
        shape(card, FIELDS)
        validate_rule(card)
        key = rule_key(card)
        require(key not in seen, "Duplicate card in selection.")
        seen.add(key)
    pack_bytes(bundle)
    return cards
