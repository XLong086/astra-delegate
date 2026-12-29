"""Read models for the private board and narrow, one-project recall."""
import hashlib,json,os,re,sys
from datetime import datetime,timedelta
from collections import defaultdict
import bank as b
import board

def decisions(group):
    # A one-off exception never supersedes a durable preference. A retraction does.
    stable={}
    single=[]
    for c in sorted((c for _,f in group for c in f["choices"]),key=lambda c:c["at"]):
        key=b.norm(c['topic'])
        if c['scope']=='once':
            single.append(c)
        else:
            stable[key]=c
    return [{k:c[k] for k in ('topic','value','scope','date','confirmed')}
            for c in list(stable.values())+single[-5:]]

def collect(db):
    archived=set(b.get(db,'archived',[]))
    links=b.get(db,'links',{})
    titles=b.get(db,'display',{})
    brands=b.get(db,'aliases',{})
    ongoing=set(b.get(db,'continuity',[]))
    groups=defaultdict(list)
    once=[]
    actions={p:(sig,body,at) for p,sig,body,at in db.execute('select * from actions')}
    for tid,f in b.segments(db):
        if f['kind']=='once':
            once.append(dict(name=f['name'],date=max(f['dates'])))
        elif f['kind']=='project':
            groups[links.get(f['pid'],f['pid'])].append((tid,f))
    projects=[]
    fresh=b.get(db,'fresh_refs')
    recent=datetime.now(b.TZ)-timedelta(days=14)
    for pid,group in groups.items():
        group.sort(key=lambda pair:pair[1]['last'])
        latest=group[-1][1]
        sources={t for t,_ in group}
        ids={f['pid'] for _,f in group}
        dates={d for _,f in group for d in f['dates']}
        labels={v for _,f in group for v in [f["name"]]+f["aliases"]+brands.get(f["pid"],[])}
        name=titles.get(pid,latest['name'])
        labels.add(name)
        refs=sorted({fp for _,f in group for fp in f['evidence']})
        signature=hashlib.sha256(b.dump(refs).encode()).hexdigest()
        state='unknown'
        for _,f in group:
            if state in ('paused','done') and not f.get('restart'):continue
            state=f['state']
        durable=len(dates)>1 or len(sources)>1 or bool(ongoing&ids)
        if not durable and state not in ['paused','done']:
            once.append(dict(name=name,date=max(dates)))
            continue
        if state=='active' and (group[-1][0] in archived or latest['last']<recent.timestamp()*1000):
            state='unknown'
        prev,progress,at=actions.get(pid,('','',''))
        pending=latest['next'] if state=='active' and signature!=prev else ''
        choices=decisions(group)
        if pid in titles:
            choices=[c for c in choices if c['scope']!='reserved' or c['topic'] not in ('项目命名','名称选择','项目名字')]
        projects.append(dict(id=pid,name=name,goal=next((f['goal'] for _,f in reversed(group) if f['goal']),""),
            next=pending,state=state,updated=max(dates),threads=len(sources),days=len(dates),
            progress=progress,progress_date=at[:10],choices=choices,
            _fresh=fresh is None or bool(set(fresh).intersection(refs)),_labels=labels,_ids=ids,_sources=sources,_sig=signature,_last=latest['last']))
    projects.sort(key=lambda p:(p['_last'],p['threads']),reverse=True)
    threads,msg=db.execute("select count(distinct tid),coalesce(sum(stop-start),0) from segments").fetchone()
    coverage=b.get(db,'coverage',{})
    methods=defaultdict(list)
    if b.get(db,'enabled'):
        for rec in b.get(db,'review_cache',{}).values():
            if rec.get('topic') and rec.get('note') and rec['note'] not in methods[rec['topic']]:
                methods[rec['topic']].append(rec['note'])
    return dict(methods=dict(methods),updated=b.get(db,'updated','')[:16].replace("T"," "),enabled=b.get(db,'enabled'),
            stats=dict(threads=threads,messages=msg,once=len(once),skipped=coverage.get('dropped',0)),
            projects=projects,oneoffs=once,study=b.get(db,'study',{}))

def choose(data,query):
    if not data["enabled"] or not b.safe(query):return None
    key=b.norm(query)
    if len(key)<2:return None
    candidates=[p for p in data['projects'] if query==p['id'] or any(
        b.norm(v)==key and (v==p['name'] or b.usable(v) or key==b.norm(p['name'])) for v in p['_labels'])]
    if len(candidates)==1 and candidates[0]['state']=='active':return candidates[0]
    return None

def summary(p):
    if not p:return {'matched':False}
    result={k:v for k,v in p.items() if not k.startswith('_') and k!='choices'}
    result['matched']=True
    result['defaults']=[c for c in p["choices"] if c['scope']=='persistent' and c['confirmed']]
    result['check_with_user']=[c['topic'] for c in p['choices'] if c['scope']=='reserved']
    result['unverified']=[c for c in p['choices'] if c['scope']=='persistent' and not c['confirmed']]
    result['advisory_only']=True
    return result

def next_project(db,data):
    if not data["enabled"] or b.get(db,'pending',0):return None
    cutoff=(datetime.now(b.TZ)-timedelta(hours=48)).timestamp()*1000
    return next((p for p in data["projects"] if p["_fresh"] and p["state"]=="active" and p['next'] and p['_last']>=cutoff),None)

def progress(db,p,text):
    text=text.strip()
    if not b.get(db,'enabled') or not p or not p['next'] or p['state']!='active' or b.get(db,'pending',0):
        raise RuntimeError("no_open_step")
    if not b.safe(text) or len(text)>160:raise RuntimeError("unsafe_update")
    with db:
        db.execute('INSERT OR REPLACE INTO actions VALUES (?,?,?,?)',(p['id'],p['_sig'],text,b.now()))

def forget(db,p):
    if not p:raise RuntimeError("exact_id_required")
    salt=bytes.fromhex(b.get(db,'salt'))
    ignored=set(b.get(db,'ignored',[]))
    ignored.update(b.digest(salt,b.norm(label)) for label in p['_labels'])
    hidden=set(b.get(db,'ignored_messages',[]))
    with db:
        shared=set()
        for tid in p['_sources']:
            for idx,body in db.execute('SELECT start,derived FROM segments WHERE tid=?',(tid,)).fetchall():
                rows=json.loads(body)
                for v in rows:
                    if v['pid'] in p['_ids']:hidden.update(v['evidence'])
                keep=[v for v in rows if v['pid'] not in p['_ids']]
                if keep:shared.add(tid)
                db.execute('UPDATE segments SET derived=? WHERE tid=? AND start=?',(b.dump(keep),tid,idx))
        for tid in p['_sources']-shared:
            db.execute('INSERT OR IGNORE INTO blocked VALUES (?)',(tid,))
            db.execute('DELETE FROM segments WHERE tid=?',(tid,))
        for pid in p['_ids']:
            db.execute('DELETE FROM actions WHERE pid=?',(pid,))
        # A method note belongs to one conversation. Conservatively drop the whole
        # supplemental note for a shared thread while preserving unrelated projects.
        b.setv(db,'no_study',sorted(set(b.get(db,'no_study',[]))|p['_sources']))
        b.setv(db,'review_cache',{k:v for k,v in b.get(db,'review_cache',{}).items() if k not in p['_sources']})
        b.setv(db,'study',{})
        b.setv(db,'ignored',sorted(ignored))
        b.setv(db,'ignored_messages',sorted(hidden))
        b.setv(db,'fresh_refs',[r for r in b.get(db,'fresh_refs',[]) if r not in hidden])
        for k in ('links','display','aliases'):
            b.setv(db,k,{x:y for x,y in b.get(db,k,{}).items() if x not in p['_ids']})
        b.setv(db,'continuity',[x for x in b.get(db,'continuity',[]) if x not in p['_ids']])

def panel(data):
    """A small local snapshot for Windows. No aliases, IDs or evidence."""
    if data.get('enabled') is not True:return {'enabled':False}
    cards=[]
    for p in data['projects'][:100]:  # collect returns newest first
        card={k:p[k] for k in ('name','state','updated','threads')}
        card['next']=p['next'] if p['state']=='active' else ''
        cards.append(card)
    recent=sorted(data['oneoffs'],key=lambda p:p['date'],reverse=True)[:100]
    return dict(enabled=True,updated=data['updated'],projects=cards,
                oneoffs=[dict(name=p['name'],date=p['date']) for p in recent])

def _remove_view(path):
    b.source.reject_links(path)
    if path.exists():
        b.private(path)
        path.unlink()

def write(data):
    path=b.ROOT/'项目看板.html'
    if os.name=='nt':
        view=b.ROOT/'panel.json'
        if data.get('enabled') is not True:data={'enabled':False}
        try:
            b.atomic(view,b.dump(panel(data)))
            b.atomic(path,board.render(data))
        except Exception:
            # A stale snapshot could surface an item the user just removed.
            try:_remove_view(view)
            finally:_remove_view(path)
            raise
    else:b.atomic(path,board.render(data))
    return str(path)

def publish(db):
    # Pause may interrupt learning even while the long-running writer lock
    # is held. Serialize only the final re-read and snapshot replacement.
    if os.name!='nt' or db.in_transaction:return write(collect(db))
    with db:
        db.execute('BEGIN IMMEDIATE')
        return write(collect(db) if b.get(db,'enabled') else {'enabled':False})

def run(db,cmd,query):
    data=collect(db)
    if cmd in ('recall','next'):
        p=choose(data,query) if cmd=='recall' else next_project(db,data)
        print(b.dump(summary(p)))
        return
    if cmd in ('advance','forget'):
        p=next((p for p in data['projects'] if p['id']==query),None)
        if cmd=='forget':
            if os.name=='nt' and p:write({'enabled':False})
            forget(db,p)
        else:progress(db,p,sys.stdin.read(512))
        data=collect(db)
    location=publish(db) if os.name=='nt' else write(data)
    cards=data["projects"]
    print(b.dump(dict(ok=True,projects=len(cards),active=sum(p['state']=='active' for p in cards),
              cross_thread=sum(p['threads']>=2 for p in cards),once=len(data["oneoffs"]),
              local_replies=b.get(db,"replies"),board=location)))
