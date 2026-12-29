"""Offline selection of candidate text from one Codex export. No I/O or logging."""

import hashlib
import json
import re
from typing import Iterator, Tuple

# Known machine-supplied context can appear inside a nominally user-authored item.
# This conservative exclusion is a heuristic. It cannot authenticate an author.
_CONTEXT = re.compile(
    r"AGENTS\.md instructions|Message Type:\s*(?:NEW_TASK|MESSAGE|FINAL_ANSWER)\b"
    r"|</?(?:instructions|environment_context|developer(?:_instructions)?|system"
    r"|permissions|sub_?agent(?:_notification)?|agent_message|turn_aborted|tool"
    r"|user_instructions|skill|collaboration_mode|app-context|ide_selection)\b",
    re.IGNORECASE,
)
_TURN_KEYS = set(
    "id items status itemsView clientTurnId rootTurnId startedAt completedAt durationMs error".split()
)
_PARTIAL = "Expected a complete, single-page export with explicit full items."
_SOURCE = "Expected one persistent root thread from an interactive client."
_INVALID = "Invalid or ambiguous Codex export. See ADAPTER.md."


def _check(ok, reason=_INVALID):
    if not ok:
        raise ValueError(reason)


def _record(value):
    _check(isinstance(value, dict))
    for key in ("truncated", "isTruncated", "partial", "hasMore"):
        _check(value.get(key, False) is False, _PARTIAL)
    for key in ("nextCursor", "itemsNextCursor", "turnsNextCursor"):
        _check(value.get(key) is None, _PARTIAL)
    return value


def _identifier(obj):
    value = _record(obj).get("id")
    _check(isinstance(value, str) and 0 < len(value) <= 512)
    _check(value.isprintable() and not any(c.isspace() for c in value))
    return value


def _result(response):
    if "result" not in response:
        return response
    _check(response.keys() <= {"id", "result", "jsonrpc"})
    return _record(response["result"])


def _history(payload):
    export = _result(_record(payload))
    thread = _record(export.get("thread"))
    thread_id = _identifier(thread)
    _check(
        thread.get("sessionId") == thread_id and thread.get("ephemeral") is False,
        _SOURCE,
    )
    _check(thread.get("source") in ("cli", "vscode", "appServer"), _SOURCE)
    for key in (
        "parentThreadId",
        "forkedFromId",
        "agentRole",
        "agentNickname",
        "subAgent",
    ):
        _check(thread.get(key) is None, _SOURCE)
    source = thread.get("threadSource")
    if source is not None:
        _check(isinstance(source, str), _SOURCE)
        _check(
            not re.search(r"sub[_-]?agent|automation", source, re.IGNORECASE), _SOURCE
        )
    _check(_record(thread.get("status")).get("type") in ("idle", "notLoaded"), _PARTIAL)
    mode = thread.get("historyMode", "legacy")
    if export.keys() == {"thread"}:
        _check(mode == "legacy", _PARTIAL)
        return thread_id, thread.get("turns")

    # A bare turn page carries neither its starting cursor nor thread provenance.
    _check(export.keys() == {"thread", "request", "response"})
    _check(mode in ("legacy", "paginated") and thread.get("turns") == [])
    request = _record(export["request"])
    response = _record(export["response"])
    _check(request.keys() <= {"method", "params", "id", "jsonrpc"})
    _check(request.get("method") == "thread/turns/list")
    _check(
        type(request.get("id")) in (str, int) and request["id"] == response.get("id")
    )
    _check(type(request["id"]) is type(response["id"]))
    params = _record(request.get("params"))
    _check(
        params.keys() <= {"threadId", "limit", "cursor", "itemsView", "sortDirection"}
    )
    limit = params.get("limit")
    _check(limit is None or (type(limit) is int and 1 <= limit <= 2**32 - 1))
    _check(params.get("threadId") == thread_id, _SOURCE)
    _check(params.get("cursor") is None and params.get("itemsView") == "full", _PARTIAL)
    page = _result(response)
    _check(page.keys() <= {"data", "itemsRevision", "nextCursor", "backwardsCursor"})
    _check("nextCursor" in page, _PARTIAL)  # _record has checked that it is null.
    turns = page.get("data")
    direction = params.get("sortDirection", "desc")
    _check(isinstance(turns, list) and direction in ("asc", "desc"))
    _check(limit is None or len(turns) <= limit, _PARTIAL)
    return thread_id, turns if direction == "asc" else turns[::-1]


def _user_text(item):
    content = item.get("content")
    _check(isinstance(content, list) and content)
    if item.keys() - {"type", "id", "content", "clientId"}:
        return None  # Unknown attribution or other extensions.
    parts = []
    for part in content:
        kind = _record(part).get("type")
        _check(isinstance(kind, str))
        if kind in ("image", "localImage", "audio", "localAudio", "mention", "skill"):
            continue
        if kind != "text" or part.keys() - {"type", "text", "text_elements"}:
            return None
        text = part.get("text")
        _check(isinstance(text, str) and not re.search(r"[\ud800-\udfff\x00]", text))
        parts.append(text)
    text = "\n".join(parts)
    return text if text.strip() and not _CONTEXT.search(text) else None


def iter_messages(payload: dict) -> Iterator[Tuple[str, str]]:
    """Validate before returning any candidate. The caller must verify attribution."""
    thread_id, turns = _history(payload)
    _check(isinstance(turns, list) and turns, _PARTIAL)
    seen_turns, seen_users, seen_keys = set(), set(), set()
    selected = []
    for turn in turns:
        turn_id = _identifier(turn)
        _check(turn_id not in seen_turns and turn.keys() <= _TURN_KEYS)
        seen_turns.add(turn_id)
        _check(
            turn.get("itemsView") == "full" and turn.get("status") == "completed",
            _PARTIAL,
        )
        _check(turn.get("error") is None, _PARTIAL)
        items = turn.get("items")
        _check(isinstance(items, list) and items, _PARTIAL)
        review = any(
            _record(i).get("type") in ("enteredReviewMode", "exitedReviewMode")
            for i in items
        )
        for item in items:
            item_id = _identifier(item)
            _check(isinstance(item.get("type"), str) and item["type"])
            if item["type"] != "userMessage":
                continue
            _check(item_id not in seen_users)
            seen_users.add(item_id)
            text = _user_text(item)
            if review or text is None:
                continue
            # No message text, position, client ID or timestamps enter the key.
            identity = json.dumps([thread_id, turn_id, item_id], separators=(",", ":"))
            key = "m_" + hashlib.sha256(identity.encode("ascii")).hexdigest()[:32]
            _check(key not in seen_keys)
            seen_keys.add(key)
            selected.append((key, text))
    return iter(selected)
