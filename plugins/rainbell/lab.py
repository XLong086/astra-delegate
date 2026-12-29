"""Rainbell local preview. Intake and decision are separate commands."""

import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
if sys.flags.isolated:
    sys.path.insert(0, str(BASE))
import argparse
import hmac
import io
import json
import os
import secrets
import sqlite3
import stat
import tempfile
import time
from collections import Counter
from contextlib import contextmanager

from kit.fields import (
    PACK,
    enum,
    identifier,
    pack_bytes,
    read,
    require,
    shape,
    validate_rule,
)
from kit.resolve import decide
from learner import CATALOG, classify, portable

MAX_BYTES = 4 * 1024 * 1024
SCHEMA = """
CREATE TABLE settings (salt BLOB NOT NULL);
CREATE TABLE projects(p TEXT PRIMARY KEY, fmt TEXT NOT NULL, learn INTEGER DEFAULT 0, last TEXT, stamp TEXT, binding TEXT);
CREATE TABLE events(p TEXT, ev TEXT, rev TEXT NOT NULL, state TEXT NOT NULL,
    ref TEXT, n INTEGER, PRIMARY KEY(p,ev));
CREATE INDEX by_ref ON events(p,ref);
CREATE TABLE memory(uid TEXT UNIQUE, p TEXT, ref TEXT, topic TEXT NOT NULL, ctx TEXT NOT NULL,
    choice TEXT NOT NULL, state TEXT NOT NULL, PRIMARY KEY(p,ref));
CREATE TABLE blocked(p TEXT, ref TEXT, PRIMARY KEY(p,ref));
PRAGMA user_version=1;
"""


def private(path, folder=False):
    info = path.lstat()
    require(
        path.resolve() == path
        and info.st_uid == os.getuid()
        and not info.st_mode & 0o077,
        "请检查目录 700、文件 600 及符号链接。",
    )
    require(
        stat.S_ISDIR(info.st_mode)
        if folder
        else stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
        "只接受独立的普通文件或目录。",
    )


def init(root):
    require(
        root.is_absolute() and root.resolve() == root, "请提供未使用的本机绝对路径。"
    )
    root.mkdir(mode=0o700)
    private(root, True)
    db = root / "lab.sqlite"
    db.touch(mode=0o600, exist_ok=False)
    c = sqlite3.connect(str(db))
    try:
        c.executescript(SCHEMA)
        c.execute("insert into settings values (?)", (secrets.token_bytes(32),))
        c.commit()
    finally:
        c.close()
    return dict(initialized=True, learning=False, authority="none")


@contextmanager
def connect(root, write=False):
    path = root / "lab.sqlite"
    private(root, True)
    private(path)
    for ext in ("-journal", "-wal", "-shm"):
        aux = root / (path.name + ext)
        if os.path.lexists(aux):
            private(aux)
    c = sqlite3.connect(
        path.as_uri() + ("?mode=rw" if write else "?mode=ro"), uri=True, timeout=4
    )
    c.row_factory = sqlite3.Row
    try:
        c.execute("pragma trusted_schema=off")
        c.execute("pragma temp_store=memory")
        if write:
            c.execute("pragma secure_delete=on")
        c.execute("begin immediate" if write else "begin")
        require(c.execute("pragma user_version").fetchone()[0] == 1, "不支持此库版本。")
        yield c
        c.commit()
    finally:
        c.close()


def project(c, p):
    row = c.execute("select * from projects where p=?", (identifier(p),)).fetchone()
    require(row is not None, "请先登记此项目。")
    return row


def add(c, p, fmt):
    identifier(p)
    enum(fmt, "jsonl codex")
    c.execute("insert into projects(p,fmt) values (?,?)", (p, fmt))
    return {"learning": False, "snapshot": filename(project(c, p))}


def filename(row):
    return row["p"] + (".jsonl" if row["fmt"] == "jsonl" else ".codex.json")


def tag(salt, *items):
    raw = json.dumps(items, ensure_ascii=False, separators=(",", ":")).encode()
    return hmac.digest(salt, raw, "sha256").hex()[:32]


def stamp(st):
    return str((st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns))


def snapshot(root, row):
    path = root / filename(row)
    private(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(fd)
        require(
            stat.S_ISREG(st.st_mode)
            and st.st_nlink == 1
            and st.st_uid == os.getuid()
            and not st.st_mode & 0o077,
            "输入不合规。",
        )
        blob = f.read(MAX_BYTES + 1)
        after = os.fstat(fd)
        require(
            len(blob) <= MAX_BYTES
            and st.st_size == after.st_size == len(blob)
            and stamp(st) == stamp(after),
            "快照过大或读取时发生变化。",
        )
    return blob, stamp(after)


def turns(data, fmt, payload=None):
    if fmt == "codex":
        from adapter import iter_messages

        for eid, text in iter_messages(payload):
            yield eid, "user", "unverified", text
        return
    for line in data.splitlines():
        if not line.strip():
            continue
        r = read(io.BytesIO(line))
        shape(r, "id role origin text")
        require(isinstance(r["text"], str) and len(r["text"]) <= 16000, "记录不合规。")
        yield (
            identifier(r["id"]),
            enum(r["role"], "user assistant tool system agent developer"),
            enum(r["origin"], "direct assisted unknown quote"),
            r["text"],
        )


def sync(c, root, p, enable=None):
    row = project(c, p)
    if enable is None and not row["learn"]:
        return {"learning": False, "read": False}
    data, token = snapshot(root, row)
    salt = c.execute("select salt from settings").fetchone()[0]
    digest = hmac.digest(salt, data, "sha256").hex()
    if row["last"] == digest and enable is None:
        if token != row["stamp"]:
            c.execute("update projects set stamp=? where p=?", (token, p))
        return {"learning": True, "changed": False, "processed": 0}
    payload = binding = None
    if row["fmt"] == "codex":
        payload = read(io.BytesIO(data), MAX_BYTES)
        require(isinstance(payload, dict), "需要会话快照。")
        envelope = payload.get("result", payload)
        require(
            isinstance(envelope, dict) and isinstance(envelope.get("thread"), dict),
            "缺少主会话。",
        )
        binding = tag(salt, p, "thread", envelope["thread"].get("id"))
        require(row["binding"] in (None, binding), "不能替换已绑定的会话。")
    old = {e["ev"]: e for e in c.execute("select * from events where p=?", (p,))}
    seen = set()
    count = Counter()
    changed = []
    for n, (eid, role, origin, text) in enumerate(turns(data, row["fmt"], payload), 1):
        require(n <= 10000, "请分小批次验证。")
        ev = tag(salt, p, "event", eid)
        require(ev not in seen, "同一批次存在重复标识，已回滚。")
        seen.add(ev)
        rev = tag(salt, p, "rev", role, origin, text)
        prev = old.get(ev)
        if prev and prev["rev"] == rev:
            count["unchanged"] += 1
            c.execute(
                "update events set n=? where p=? and ev=? and n<>?", (n, p, ev, n)
            )
            continue
        changed.append((ev, rev, role, origin, text, n))
        c.execute("delete from events where p=? and ev=?", (p, ev))
    for ev in set(old) - seen:
        c.execute("delete from events where p=? and ev=?", (p, ev))
        count["removed"] += 1
    # If the final source disappeared, later matches need fresh review.
    count["withdrawn"] = c.execute(
        "delete from memory where p=? and not exists "
        "(select 1 from events where events.p=memory.p and events.ref=memory.ref)",
        (p,),
    ).rowcount
    for ev, rev, role, origin, text, n in changed:
        ref = None
        if enable == "new":
            state = "skipped"
        elif role != "user" or origin not in ("direct", "unverified"):
            state = "non_owner"
        else:
            state, rule = classify(text)
            if rule:
                topic, ctx, choice = rule
                ref = tag(salt, p, "rule", topic, ctx, choice)
                if c.execute(
                    "select 1 from blocked where p=? and ref=?", (p, ref)
                ).fetchone():
                    state = "blocked"
                    ref = None
                else:
                    validate_rule(portable(*rule))
                    # New contrary evidence requires review again, even for a retired choice.
                    if c.execute(
                        "select 1 from memory where p=? and topic=? and ctx=? and ref<>? and state='active'",
                        (p, topic, ctx, ref),
                    ).fetchone():
                        c.execute(
                            "update memory set state='pending',uid=? where p=? and ref=? and state in ('superseded','held')",
                            (secrets.token_hex(10), p, ref),
                        )
                    c.execute(
                        "insert or ignore into memory values(?,?,?,?,?,?,'pending')",
                        (secrets.token_hex(10), p, ref, topic, ctx, choice),
                    )
        count[state] += 1
        c.execute("insert into events values(?,?,?,?,?,?)", (p, ev, rev, state, ref, n))
    c.execute(
        "update projects set learn=1,last=?,stamp=?,binding=? where p=?",
        (digest, token, binding, p),
    )
    return dict(learning=True, changed=True, processed=len(changed), counts=dict(count))


def learning(c, root, p, mode):
    row = project(c, p)
    if mode == "off":
        if row["learn"] and not fresh(c, p):
            c.execute(
                "update memory set state='held' where p=? and state='active'", (p,)
            )
        c.execute("update projects set learn=0 where p=?", (p,))
        return {"learning": False, "read": False}
    require(not row["learn"], "学习已经开启。请使用 sync。")
    return sync(c, root, p, enum(mode, "new current"))


def inspect(c, p):
    row = project(c, p)
    out = []
    for m in c.execute(
        "select * from memory where p=? order by topic,ctx,choice", (p,)
    ):
        loc = [
            x[0]
            for x in c.execute(
                "select n from events where p=? and ref=? order by n", (p, m["ref"])
            )
        ]
        out.append(
            dict(
                id=m["uid"],
                topic=m["topic"],
                context=m["ctx"],
                choice=m["choice"],
                state=m["state"],
                evidence_count=len(loc),
                positions=loc[:10],
            )
        )
    return dict(
        attribution="unverified",
        project=p,
        learning=bool(row["learn"]),
        snapshot=filename(row),
        cards=out,
        blocked=c.execute("select count(*) from blocked where p=?", (p,)).fetchone()[0],
    )


def fresh(c, p):
    row = project(c, p)
    if not row["learn"]:
        return True  # no source access while paused
    path = Path(c.execute("pragma database_list").fetchone()[2]).parent / filename(row)
    try:
        return stamp(path.lstat()) == row["stamp"]
    except OSError:
        return False


def review(c, p, uid, action):
    project(c, p)
    m = c.execute("select * from memory where p=? and uid=?", (p, uid)).fetchone()
    require(m is not None, "此记录不存在或已改变。请重新查看。")
    ref = m["ref"]
    if action == "forget":
        c.execute("insert or ignore into blocked values(?,?)", (p, ref))
        c.execute(
            "update events set ref=null,state='blocked' where p=? and ref=?", (p, ref)
        )
        c.execute("delete from memory where p=? and ref=?", (p, ref))
        return dict(forgotten=True, block_reimport=True)
    enum(action, "accept hold")
    if action == "accept":
        require(fresh(c, p), "先同步变化的来源。")
        c.execute(
            "update memory set state='superseded' where p=? and topic=? and ctx=? "
            "and ref<>? and state in ('active','pending')",
            (p, m["topic"], m["ctx"], ref),
        )
    c.execute(
        "update memory set state=? where p=? and ref=?",
        ("active" if action == "accept" else "held", p, ref),
    )
    return {"updated": True, "action": action}


def quiet():
    return dict(mode="off", read=False, authority="none", prediction=None)


def ask(c, p, topic, ctx, mode, before=None):
    if mode == "off":
        return quiet()
    enum(mode, "assist draft partner")
    require(topic in CATALOG, "未支持的事项。")
    domain, axis, key, contexts, choices = CATALOG[topic]
    if mode == "partner":
        require(
            before in choices + ("unknown",), "先给出独立判断或 unknown，才可调取偏好。"
        )
    else:
        require(before is None, "独立建议只适用于 partner。")
    project(c, p)
    items = c.execute(
        "select * from memory where p=? and topic=? and ctx=? and state in ('active','pending')",
        (p, topic, ctx),
    ).fetchall()
    cards = [
        dict(
            portable(topic, ctx, m["choice"]), project=p, state=m["state"], id=m["uid"]
        )
        for m in items
        if m["state"] == "active"
    ]
    if not fresh(c, p):
        result = dict(
            prediction=None,
            reason="sync_required",
            authority="none",
            basis=[],
            outcome="abstain",
        )
    elif any(m["state"] == "pending" for m in items):
        result = dict(
            prediction=None,
            reason="needs_review",
            authority="none",
            basis=[],
            outcome="abstain",
        )
    elif ctx not in contexts:
        result = dict(
            prediction=None,
            reason="no_basis",
            authority="none",
            basis=[],
            outcome="abstain",
        )
    else:
        result = decide(
            cards,
            dict(
                project=p,
                domain=domain,
                axis=axis,
                context={key: ctx},
                mandate="draft" if mode == "draft" else "advice",
            ),
        )
        result.pop("recommendation", None)
        result.pop("from", None)
        if not result["prediction"]:
            result["outcome"] = "abstain"
    result["mode"] = mode
    if mode == "partner":
        result.update(
            independent=before,
            comparison=(
                "unknown"
                if not result["prediction"] or before == "unknown"
                else "agree"
                if before == result["prediction"]
                else "differ"
            ),
        )
    return result


def stage(root, p, fmt):
    target = root / (identifier(p) + (".jsonl" if fmt == "jsonl" else ".codex.json"))
    data = (
        BASE / ("sample.jsonl" if fmt == "jsonl" else "sample-codex.json")
    ).read_bytes()
    private(root, True)
    with os.fdopen(
        os.open(target, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), "wb"
    ) as f:
        f.write(data)


def emit(x):
    print(json.dumps(x, ensure_ascii=False, sort_keys=True), flush=True)


def demo():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve() / "lab"
        init(root)
        p = "tide"
        with connect(root, True) as c:
            add(c, p, "jsonl")
            stage(root, p, "jsonl")
            q = (c, p, "notice", "订户")
            emit(ask(*q, "off"))
            emit(learning(c, root, p, "current"))
            emit(ask(*q, "assist"))
            item = next(x for x in inspect(c, p)["cards"] if x["topic"] == "notice")
            review(c, p, item["id"], "accept")
            emit(learning(c, root, p, "off"))
            emit(ask(*q, "partner", "先讲地点"))
            emit(review(c, p, item["id"], "forget"))
            emit(learning(c, root, p, "current"))
            emit(ask(*q, "assist"))


def cli():
    parser = argparse.ArgumentParser(description="Rainbell 雨铃 · 本机判断实验")
    parser.add_argument("--vault", type=Path, help="新建或已指定的独立本机库绝对路径")
    cmds = parser.add_subparsers(dest="cmd", required=True)
    for name in ("init", "demo"):
        cmds.add_parser(name)

    def scoped(name):
        sub = cmds.add_parser(name)
        sub.add_argument("project")
        return sub

    scoped("new").add_argument("--format", default="jsonl", choices=["jsonl", "codex"])
    scoped("sample")
    scoped("learn").add_argument("switch", choices=["current", "new", "off"])
    scoped("sync")
    watch = scoped("watch")
    watch.add_argument("--seconds", type=int, default=60)
    watch.add_argument("--cycles", type=int, default=3)
    scoped("list")
    edit = scoped("review")
    edit.add_argument("action", choices=["accept", "hold", "forget"])
    edit.add_argument("id")
    q = scoped("ask")
    q.add_argument("mode", choices=["off", "assist", "draft", "partner"])
    q.add_argument("topic", choices=list(CATALOG))
    q.add_argument("context")
    q.add_argument("--before")
    scoped("export").add_argument("id")
    args = parser.parse_args()
    cmd = args.cmd
    if cmd == "demo":
        return demo()
    if cmd == "ask" and args.mode == "off":
        return emit(quiet())
    root = args.vault
    require(root and root.is_absolute(), "先指定本地库。")
    if cmd == "init":
        return emit(init(root))
    p = identifier(args.project)
    if cmd == "watch":
        require(
            1 <= args.seconds <= 86400 and 1 <= args.cycles <= 1440,
            "请指定合理间隔和次数。",
        )
        for i in range(args.cycles):
            if i:
                time.sleep(args.seconds)
            with connect(root, True) as c:
                result = sync(c, root, p)
            emit(result)
            if not result["learning"]:
                break
        return
    with connect(root, cmd not in ("ask", "list", "sample", "export")) as c:
        if cmd == "new":
            result = add(c, p, args.format)
        elif cmd == "sample":
            stage(root, p, project(c, p)["fmt"])
            result = {"sample": True}
        elif cmd == "learn":
            result = learning(c, root, p, args.switch)
        elif cmd == "sync":
            result = sync(c, root, p)
        elif cmd == "list":
            result = inspect(c, p)
        elif cmd == "review":
            result = review(c, p, args.id, args.action)
        elif cmd == "ask":
            result = ask(c, p, args.topic, args.context, args.mode, args.before)
        elif cmd == "export":
            m = c.execute(
                "select * from memory where uid=? and p=? and state='active'",
                (args.id, p),
            ).fetchone()
            require(
                m
                and ask(c, p, m["topic"], m["ctx"], "assist")["prediction"]
                == m["choice"],
                "不能导出。",
            )
            result = dict(
                format=PACK, cards=[portable(m["topic"], m["ctx"], m["choice"])]
            )
            pack_bytes(result)
    emit(result)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        cli()
    except (OSError, ValueError, RecursionError, sqlite3.Error, OverflowError) as ex:
        from kit.fields import Invalid

        print(
            str(ex)
            if isinstance(ex, Invalid)
            else "操作未完成，请核对快照格式、权限、库路径和项目。",
            file=sys.stderr,
        )
        sys.exit(2)
