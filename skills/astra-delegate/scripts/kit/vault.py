"""Private JSON vault outside repositories. Cooperative locking and revision checks."""

import json
import os
import secrets
import stat
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .fields import (
    FIELDS,
    enum,
    identifier,
    number,
    project,
    read,
    require,
    shape,
    validate_rule,
    word,
)
from .memory import SOURCES, STATES

FORMAT = "astra-vault/1"
FILENAME = "judgments.json"
LIMIT = 4 * 1024 * 1024


def validate(data, owner):
    shape(data, "format owner revision serial events cards trials")
    require(data["format"] == FORMAT, "Incompatible vault version.")
    require(
        identifier(data["owner"]) == identifier(owner), "Wrong owner. This vault was not opened."
    )
    number(data["revision"])
    number(data["serial"])
    for table, prefix in (("events", "e"), ("cards", "c"), ("trials", "t")):
        require(isinstance(data[table], dict), "Bad vault structure.")
        for key in data[table]:
            require(
                identifier(key).startswith(prefix)
                and key[1:].isdigit()
                and 0 < int(key[1:]) <= data["serial"],
                "Malformed record ID.",
            )
    for event in data["events"].values():
        shape(event, "project source evidence", "reason recorded")
        if "recorded" in event:
            datetime.fromisoformat(word(event["recorded"], 50))
        project(event["project"])
        word(event["evidence"], 300)
        enum(event["source"], SOURCES)
        if "reason" in event:
            word(event["reason"], 200)
    for key, card in data["cards"].items():
        shape(card, FIELDS + " id family version project event state updated")
        validate_rule(card)
        enum(card["state"], STATES)
        project(card["project"])
        number(card["version"], 1)
        datetime.fromisoformat(word(card["updated"], 50))
        require(
            card["id"] == key
            and identifier(card["event"]) in data["events"]
            and identifier(card["family"]) in data["cards"]
            and data["events"][card["event"]]["project"] == card["project"],
            "Inconsistent card.",
        )
    generations = {}
    live = set()
    for c in data["cards"].values():
        root = data["cards"][c["family"]]
        require(
            all(c[k] == root[k] for k in ("domain", "axis", "project", "family")),
            "Card family mismatch.",
        )
        generations.setdefault(c["family"], []).append((c["version"], c["state"]))
        if c["state"] in ("active", "off"):
            slot = (c["project"], c["domain"], c["axis"], tuple(sorted(c["when"].items())))
            require(slot not in live, "Duplicate active decision.")
            live.add(slot)
    for lineage in generations.values():
        ordered = sorted(lineage)
        require(
            all(
                version == i + 1 and (state == "replaced") == (i + 1 < len(ordered))
                for i, (version, state) in enumerate(ordered)
            ),
            "Inconsistent version history.",
        )
    require(set(data["events"]) == {c["event"] for c in data["cards"].values()}, "Orphan evidence.")
    for t in data["trials"].values():
        shape(
            t,
            "case project domain axis model engine revision fingerprint basis sealed options guess status answer",
            "closed",
        )
        for k in ("case", "project", "domain", "axis"):
            identifier(t[k])
        word(t["model"], 80)
        enum(t["engine"], "assistant rules")
        number(t["revision"])
        require(len(word(t["fingerprint"])) == 64, "Bad question fingerprint.")
        enum(t["status"], "open skipped independent exposed")
        number(t["options"], 2, 12)
        for k in ("guess", "answer"):
            if t[k] is not None:
                number(t[k], 1, t["options"])
        require(
            isinstance(t["basis"], list)
            and all(identifier(k) in data["cards"] for k in t["basis"]),
            "Orphaned trial.",
        )
        require(
            (t["status"] == "open") == ("closed" not in t)
            and (t["status"] in ("open", "skipped")) == (t["answer"] is None),
            "Incomplete trial.",
        )
        for k in ("sealed", "closed"):
            if k in t:
                datetime.fromisoformat(word(t[k], 50))


def check_private(st, directory=False):
    require(
        st.st_uid == os.getuid() and st.st_mode & 0o077 == 0,
        "Require private owner-only permissions.",
    )
    if not directory:
        require(
            stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "Expected one ordinary private file."
        )


def location(raw):
    p = Path(raw)
    require(
        p.is_absolute() and ".." not in p.parts and p.name not in ("", ".", ".git"),
        "Choose a new absolute path outside all Git and skill directories.",
    )
    parent = p.parent.resolve(strict=True)
    path = parent / p.name
    require(not path.is_symlink(), "Vault cannot be a symlink.")
    for folder in (path, *path.parents):
        require(
            folder.name.lower() not in (".git", ".agents", ".claude", ".codex")
            and not os.path.lexists(folder / ".git")
            and not (folder / "SKILL.md").exists(),
            "Keep the vault outside Git and installed skill directories.",
        )
    return path


def write_atomic(folder, data):
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    require(len(raw) <= LIMIT, "Storage limit reached. No change was made.")
    tmp = ".write-" + secrets.token_hex(12)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, FILENAME, src_dir_fd=folder, dst_dir_fd=folder)
    finally:
        try:
            os.unlink(tmp, dir_fd=folder)
        except FileNotFoundError:
            pass


@contextmanager
def transaction(path, owner, init=False, revision=None):
    require(
        os.name == "posix" and hasattr(os, "O_NOFOLLOW"),
        "Persistent storage requires a local POSIX filesystem. Portable cards work without a vault.",
    )
    import fcntl

    owner = identifier(owner)
    target = location(path)
    if init:
        target.mkdir(mode=0o700, exist_ok=False)
    folder = os.open(target, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        check_private(os.fstat(folder), directory=True)
        fcntl.flock(folder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if init:
            data = dict(
                format=FORMAT, owner=owner, revision=0, serial=0, events={}, cards={}, trials={}
            )
        else:
            check_private(os.stat(FILENAME, dir_fd=folder, follow_symlinks=False))
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            fd = os.open(FILENAME, flags, dir_fd=folder)
            with os.fdopen(fd, "rb") as f:
                check_private(os.fstat(f.fileno()))
                data = read(f, LIMIT)
            validate(data, owner)
            if revision is not None:
                require(
                    data["revision"] == number(revision),
                    "Revision conflict. Re-read status and review changes.",
                )
        yield data
        if init or revision is not None:
            if not init:
                data["revision"] += 1
            validate(data, owner)
            write_atomic(folder, data)
    finally:
        os.close(folder)
