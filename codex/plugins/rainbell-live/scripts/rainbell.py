#!/usr/bin/env python3
"""Rainbell local pilot for Codex Desktop. Scope: one user's local account."""
import argparse,json,os,sqlite3,sys,uuid,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bank as b
import source,study

def show(data):print(json.dumps(data,ensure_ascii=False),flush=True)

def status(db):
    c,n=db.execute("select count(distinct tid),coalesce(sum(stop-start),0) from segments").fetchone()
    last=db.execute('select time,outcome from runs order by rowid desc limit 1').fetchone()
    return {"initialized":True,"enabled":b.get(db,"enabled"),"thread":b.get(db,"thread"),
       "task":b.get(db,"task"),"threads":c,"messages":n,"last":last,
       "pending":b.get(db,"pending"),"model":b.get(db,"model"),"task_state":verify_task(db),"local_replies":b.get(db,"replies"),"coverage":b.get(db,"coverage"),"study":b.get(db,"study")}

def bind(db,thread,task):
    for k,v in (("thread",thread),("task",task)):
        if not v or str(uuid.UUID(v))!=v or b.get(db,k) not in (None,v):
            raise RuntimeError('invalid_or_conflicting_binding')
    if thread==task:raise RuntimeError('invalid_binding')
    with db:
        b.setv(db,"thread",thread);b.setv(db,"task",task)

def verify_account(db):
    if not b.get(db,"account"):return
    salt=bytes.fromhex(b.get(db,"salt"))
    with b.closing(source.ro(source.HOME,"state_5")) as meta:
        ids={source.digest(salt,str((r["creator_account_id"],r["creator_user_id"]))) for r in source.catalog(meta)}
    if ids!={b.get(db,"account")}:raise RuntimeError("account_changed")

def verify_task(db):
    # Validate the desktop app's saved target, independently of a tool receipt.
    if not b.get(db,'task'):return None
    path=source.HOME/"sqlite"/"codex.db"
    if os.name=='nt':source.reject_links(path)
    if path.is_symlink() or not path.is_file():return 'unavailable'
    try:
        with b.closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=3)) as c:
            c.execute("PRAGMA query_only=ON")
            r=c.execute("select status,target_thread_id,next_run_nominal_at from automations where id=?",(b.get(db,"task"),)).fetchone()
        if not r or r[1]!=b.get(db,'thread'):return "mismatch"
        return r[0]
    except sqlite3.Error:return "unavailable"

def main():
    if os.name=="nt":
        for stream in (sys.stdin,sys.stdout,sys.stderr):
            if hasattr(stream,"reconfigure"):stream.reconfigure(encoding="utf-8")
    ap=argparse.ArgumentParser(description=__doc__)
    cmds=ap.add_subparsers(dest='command',required=True)
    cmds.add_parser("init").add_argument("--consent",action="store_true",required=True)
    link=cmds.add_parser("bind")
    for k in ['thread','task']:link.add_argument('--'+k,required=True)
    for k in ["status","scan","sync","board","pause","resume","next"]:cmds.add_parser(k)
    for k in ["recall","forget","advance"]:cmds.add_parser(k).add_argument("--project",required=True)
    cmds.add_parser("methods").add_argument("--topic",choices=sorted(study.TOPICS),required=True)
    a=ap.parse_args()
    cmd=a.command
    if cmd not in ('status','pause','init'):
        import screening
        policy=b.ROOT/'exclude.json'
        if policy.exists():
            b.private(policy)
            screening.set_extra(json.loads(policy.read_text(encoding='utf-8')))
    if cmd=='status' and not (b.ROOT/'knowledge.sqlite3').exists() and not (b.ROOT/'knowledge.sqlite3').is_symlink():
        show({"initialized":False,"enabled":False});return
    readonly=cmd in ("status","scan","next","recall","methods")
    with b.vault(create=cmd=='init',lock=not readonly and cmd!='pause',readonly=readonly) as db:
        if cmd in ('status','init','bind','pause','resume'):
            if cmd=='bind':bind(db,a.thread,a.task)
            if cmd in ('pause','resume'):
                with db:b.setv(db,"enabled",cmd=="resume")
                import projects
                projects.publish(db)
            show(status(db));return
        if cmd in ('board','recall','next','advance','sync','forget','methods') and b.get(db,"account"):verify_account(db)
        if cmd in ('next','advance','sync') and verify_task(db) not in (None,"ACTIVE"):raise RuntimeError("task_inactive_or_wrong_target")
        if cmd=='methods':
            show(study.methods(db,a.topic));return
        if cmd=='scan':
            data,stats,_=b.snapshot(db)
            show(dict(stats,eligible=len(data),messages=sum(len(r['messages']) for r in data.values())));return
        if cmd=='sync':
            result=b.sync(db,model=b.host.selected_model(),log=show)
            show(result)
            if not result['pending']:
                show({"study":study.sync(db,model=b.get(db,"model"),log=show)})
            else:
                show({"study_deferred":True})
        import projects
        projects.run(db,cmd,getattr(a,'project',''))

if __name__=='__main__':
    try:main()
    except (RuntimeError,OSError,sqlite3.Error,KeyError,ValueError,TypeError) as e:
        reason=str(e) if isinstance(e,RuntimeError) and re.fullmatch('[a-z_]{1,60}',str(e)) else type(e).__name__
        show({"ok":False,"reason":reason})
        sys.exit(2)
