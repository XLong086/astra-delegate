"""Require the same distinctive repository name in two or more replies on each side."""
from collections import defaultdict,Counter
import re
import bank as b

def update(db,data):
    names=defaultdict(set)
    own=defaultdict(set)
    for tid,f in b.segments(db):
        if f['kind']!='project':continue
        own[tid].add(f['pid'])
        for v in [f['name']]+f['aliases']:
            if re.fullmatch(r"[a-z][a-z0-9]{2,30}(?:[-_][a-z0-9]{3,30})+",v.lower(),re.ASCII):
                names[v.lower()].add(f["pid"])
    display={}
    continuity={}
    for tid,f in b.segments(db):
        if f['kind']!='project' or tid not in data:continue
        row=data[tid]
        for label in row.get("labels",[]):
            if label in [f['name']]+f['aliases']:display[f['pid']]=label
        if len(own[tid])==1:
            first=row["messages"][0]["text"].lower().split()[0]
            if re.fullmatch(r"[a-z][a-z0-9]{2,30}(?:[-_][a-z0-9]{3,30})+",first,re.ASCII):
                names[first].add(f['pid'])
        for m in row["messages"]:
            if m['fp'][:12] not in f["evidence"]:continue
            if re.search("长期项目|持续推进|长期推进|长期维护|每周都|持续迭代|定期更新|跟进这个项目|继续这个项目",m['text']):
                continuity[f['pid']]=True
    b.setv(db,'display',display)
    b.setv(db,'continuity',list(continuity))
    n=0
    hits=defaultdict(Counter)
    for k,r in data.items():
        for keys in r.get('signals',[]):
            hits[k].update(names.keys() & keys)
            n+=1
    links=defaultdict(set)
    for term,owners in names.items():
        if len(owners)!=1:continue
        pid=next(iter(owners))
        eligible={tid for tid in own if hits[tid][term]>=2}
        if not any(pid in own[tid] for tid in eligible):continue
        for tid in eligible:
            if len(own[tid])!=1 or pid in own[tid]:continue
            old=next(iter(own[tid]))
            if sum(old in ids for ids in own.values())==1:links[old].add(pid)
    b.setv(db,'links',{p:next(iter(v)) for p,v in links.items() if len(v)==1 and next(iter(v)) not in links})
    also=defaultdict(list)
    for term,owners in names.items():
        if len(owners)==1:
            pid=next(iter(owners))
            if any(pid in own[k] and hits[k][term]>=2 for k in own):
                also[pid].append(term)
    b.setv(db,'aliases',dict(also))
    b.setv(db,'replies',n)
