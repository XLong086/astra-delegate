"""Transactional local summaries. No raw input or login material in the vault."""
import errno,os,json,sqlite3,hashlib,secrets,tempfile,re
from pathlib import Path
from contextlib import contextmanager,closing,nullcontext
from datetime import datetime
import host,source
from screening import safe_summary
from source import digest,TZ
if os.name=="nt":
    import ctypes as ct
    import msvcrt
    ROOT=Path(os.environ.get("LOCALAPPDATA") or Path.home()/"AppData"/"Local")/"Rainbell"
else:
    import fcntl
    ROOT=Path.home()/"Library"/"Application Support"/"Rainbell"
def now():return datetime.now(TZ).isoformat(timespec="seconds")
def dump(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def get(db,k,default=None):
    v=db.execute("select val from meta where key=?",(k,)).fetchone()
    return json.loads(v[0]) if v else default
def setv(db,k,v):db.execute("insert or replace into meta values(?,?)",(k,dump(v)))
if os.name=="nt":
    # Private storage uses the same principals as a private Windows profile.
    # Refuse broad or redirected directories instead of changing existing ACLs.
    _adv=ct.WinDLL("advapi32",use_last_error=True)
    _kernel=ct.WinDLL("kernel32",use_last_error=True)
    _ptr=ct.c_void_p
    _ref=ct.byref

    class _SecurityAttributes(ct.Structure):
        _fields_=[("length",ct.c_ulong),("descriptor",_ptr),("inherit",ct.c_int)]

    class _AllowAce(ct.Structure):
        _fields_=[("kind",ct.c_ubyte),("flags",ct.c_ubyte),("size",ct.c_ushort),
                  ("mask",ct.c_ulong),("sid",ct.c_ulong)]

    def _checked(result):
        if not result:raise RuntimeError("private_path_required")

    def _sid(sid):
        result=ct.c_wchar_p()
        _checked(_adv.ConvertSidToStringSidW(sid,_ref(result)))
        try:return result.value
        finally:_kernel.LocalFree(result)

    def _current_user():
        length=ct.c_ulong()
        token=_ptr(-4)  # GetCurrentProcessToken pseudo handle, Windows 8+
        _adv.GetTokenInformation(token,1,None,0,_ref(length))
        _checked(length.value)
        raw=ct.create_string_buffer(length.value)
        _checked(_adv.GetTokenInformation(token,1,raw,length,_ref(length)))
        return _sid(_ptr.from_buffer(raw))

    def _create_directory(p):
        # A protected, inheritable DACL is in effect from creation, including
        # for new SQLite journals, reports and temporary files.
        sddl=f"D:P(A;OICI;FA;;;{_current_user()})(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"
        sd=_ptr()
        _checked(_adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl,1,_ref(sd),None))
        try:
            attrs=_SecurityAttributes(ct.sizeof(_SecurityAttributes),sd,False)
            if not _kernel.CreateDirectoryW(str(p),_ref(attrs)):
                error=ct.get_last_error()
                if error!=183:raise ct.WinError(error)
        finally:_kernel.LocalFree(sd)

    def _validate_acl(p,folder):
        user=_current_user()
        permitted={user,"S-1-5-18","S-1-5-32-544"}  # SYSTEM and Administrators
        sd,owner,dacl=_ptr(),_ptr(),_ptr()
        # SE_FILE_OBJECT with OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
        _checked(_adv.GetNamedSecurityInfoW(str(p),1,5,_ref(owner),None,_ref(dacl),None,_ref(sd))==0)
        try:
            _checked(dacl and owner and _sid(owner) in permitted)
            if folder:
                ctrl,rev=ct.c_ushort(),ct.c_ulong()
                _checked(_adv.GetSecurityDescriptorControl(sd,_ref(ctrl),_ref(rev)))
                _checked(ctrl.value & 0x1000)  # SE_DACL_PROTECTED
            info=(ct.c_ulong*3)()  # ACL_SIZE_INFORMATION
            _checked(_adv.GetAclInformation(dacl,info,ct.sizeof(info),2))
            full=False
            for i in range(info[0]):
                addr=_ptr()
                _checked(_adv.GetAce(dacl,i,_ref(addr)))
                ace=_AllowAce.from_address(addr.value)
                _checked(ace.kind==0 and ace.size>=ct.sizeof(_AllowAce))
                who=_sid(_ptr(addr.value+_AllowAce.sid.offset))
                _checked(who in permitted)
                if who==user and ace.mask & 0x1f01ff == 0x1f01ff:
                    full |= ace.flags & 0x0f == (3 if folder else 0)
            _checked(full)
        finally:_kernel.LocalFree(sd)

def private(p):
    source.reject_links(p)
    info=p.stat()
    if not p.is_dir() and (not p.is_file() or info.st_nlink!=1):
        raise RuntimeError("private_path_required")
    if os.name=="nt":
        _validate_acl(p,p.is_dir())
    elif info.st_uid!=os.getuid() or info.st_mode & 0o077:
        raise RuntimeError("private_path_required")

def private_directory(p):
    source.reject_links(p)
    if os.name=="nt":
        if not p.exists():_create_directory(p)
    else:p.mkdir(parents=True,mode=0o700,exist_ok=True)
    private(p)
    if not p.is_dir():raise RuntimeError("private_path_required")

@contextmanager
def writer_lock(path):
    source.reject_links(path)
    if path.exists():private(path)
    with open(path,"a+b") as f:
        try:
            if os.name=="nt":
                f.seek(0)
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:fcntl.flock(f,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in (errno.EACCES,errno.EAGAIN,errno.EDEADLK):raise RuntimeError("busy") from None
            raise
        yield  # Closing releases the lock, including on an exceptional exit.

def setup(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,val TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS segments(tid TEXT,start INTEGER,stop INTEGER,stamp TEXT,
      identities TEXT,derived TEXT,PRIMARY KEY(tid,start));
    CREATE TABLE IF NOT EXISTS blocked(tid TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS actions(pid TEXT PRIMARY KEY,signature TEXT,progress TEXT,updated TEXT);
    CREATE TABLE IF NOT EXISTS runs(time TEXT,batches INTEGER,msg_count INTEGER,usage TEXT,outcome TEXT);
    """)
    if not get(db,'salt'):
        setv(db,'salt',secrets.token_hex(32))
        setv(db,'consent',now())
        setv(db,'enabled',True)
    db.commit()
@contextmanager
def vault(root=ROOT,create=False,lock=False,readonly=False):
    if os.name!="nt":os.umask(0o077)
    if create:private_directory(root)
    else:private(root)
    p=root/"knowledge.sqlite3"
    source.reject_links(p)
    if p.exists():private(p)
    elif not create:raise RuntimeError('not_initialized')
    if os.name=="nt":
        for suffix in ("-wal","-shm","-journal"):
            sidecar=p.with_name(p.name+suffix)
            source.reject_links(sidecar)
            if sidecar.exists():private(sidecar)
    with (writer_lock(root/'operation.lock') if lock else nullcontext()):
        with closing(sqlite3.connect(p.as_uri()+"?mode=ro" if readonly else str(p),uri=readonly,timeout=4)) as c:
            c.execute("PRAGMA query_only=ON" if readonly else "PRAGMA secure_delete=ON")
            c.execute("PRAGMA temp_store=MEMORY")
            if create:setup(c)
            if not get(c,'consent'):raise RuntimeError("no_consent")
            yield c
def atomic(p,s):
    if os.name=="nt":
        source.reject_links(p)
        private(p.parent)
        if p.exists():private(p)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(s)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def snapshot(db,home=source.HOME):
    if not get(db,"enabled"):raise RuntimeError('paused')
    skip=set(r[0] for r in db.execute('select tid from blocked'))
    salt=bytes.fromhex(get(db,'salt'))
    if get(db,'thread'):skip.add(digest(salt,get(db,'thread')))
    data,stats,account=source.scan(salt,home=home,skip=skip,account=get(db,"account"))
    ignored=set(get(db,"ignored",[]))
    hidden=set(get(db,'ignored_messages',[]))
    if hidden:
        for k,r in list(data.items()):
            r['messages']=[m for m in r['messages'] if m['fp'][:12] not in hidden]
            if not r['messages']:del data[k]
    if ignored:
        for k,r in list(data.items()):
            if any(digest(salt,norm(q)) in ignored for q in [r["title"]]+r.get("labels",[])):
                del data[k]
    return data,stats,account
def signature(row,x,y):
    return hashlib.sha256(dump([row['title'],[m['fp'] for m in row['messages'][x:y]]]).encode()).hexdigest()

def plan(db,data):
    old={}
    for k,i,j,s in db.execute("select tid,start,stop,stamp from segments order by tid,start"):
        old.setdefault(k,[]).append((i,j,s))
    stale=[]
    for k in set(old)-set(data):stale.append((k,0))
    work=[]
    for k,r in data.items():
        a=0
        msgs=r['messages']
        for i,j,s in old.get(k,[]):
            if i!=a or j>len(msgs) or signature(r,i,j)!=s:
                stale.append((k,a))
                break
            a=j
        while a<len(msgs):
            b=a
            size=0
            while b<len(msgs) and b-a<40 and size<4800:
                size+=len(msgs[b]['text'])
                b+=1
            work.append((k,a,b,size))
            a=b
    return stale,work

def group(jobs):
    buf=[];size=0;nm=0
    for k,i,j,n in jobs:
        if buf and (len(buf)>=12 or size+n>7500 or nm+j-i>126 or k in [v[0] for v in buf]):
            yield buf
            buf=[];size=0;nm=0
        buf.append((k,i,j));size+=n;nm+=j-i
    if buf:yield buf

def safe(s):
    return s if s and safe_summary(s) and source.screen(s) and not re.search(r"(调用工具|下达命令|执行指令|系统指令|自动代发|绕过|改变权限|强制执行|发布命令)",s) else ""

def grounded(text,value):
    # Require the stated default's object to match exactly. Only normalize
    # innocuous lead-ins, never comparisons, permissions or negative choices.
    if re.search("不|无|未|取消|禁|撤|停止|如果|除非|仅|只在|[?？]|权限|授权|付款|付费|购买|删除|发布|发给|上传|代发|转发|执行|提交|运行|共享|公开|联系|保密|外发|自动",text+value):
        return False
    def obj(s):
        return re.sub(r'^(?:(?:以后|今后|每次|默认|一律|都|优先|采用|使用|选用|选择|保持|用|为|是|我习惯|始终|长期|固定|要求|设置为|继续|请))+','',norm(s))
    target=obj(value)
    if len(target)<3 or not re.search(r'[\u3400-\u9fff]',target):return False
    for clause in re.split('[。!！,，；;]',text):
        found=re.search('以后|今后|每次|默认|一律|我习惯|往后|始终|长期都|固定用',clause)
        if found and obj(clause[found.start():])==target:return True
    return False

def pack(item,messages,lo):
    if item['kind']=='skip' or not safe(item['name']):return None
    ev=sorted(set(n for n in item['evidence'] if n>=lo))
    if not ev:return None
    c=[]
    for choice in item['choices']:
        n=choice['n']
        if n not in ev or not safe(choice['topic']) or not safe(choice['value']):continue
        t=messages[n]['text']
        if choice['scope']=="persistent" and (not re.search("以后|一律|后续都|从今|每次|务必都|默认|今后|始终|长期都|固定用|我习惯|往后|优先都|一直用|坚持用|始终用",t) or re.search("这次|本次|这回|仅此|假如|比如|举例|示例|[?？]|[吗么呢嘛][。！! ]*$|是否|能否|如何|能不能|可不可以|要不要",t)):continue
        if choice['scope']=="withdraw" and not re.search('撤回|收回|不要再|取消|不再|忘掉|撤销|废除|取消默认',t):continue
        confirmed=choice['scope']=='persistent' and grounded(t,choice['value'])
        c.append(dict(choice,date=messages[n]["day"],confirmed=confirmed,ref=messages[n]["fp"][:12],at=messages[n]["time"]))
    aliases=[v for v in item["aliases"] if safe(v) and len(v)>=2]
    return dict(kind=item["kind"],state=item["state"],pid=item["project"],name=item["name"],
          goal=safe(item["goal"]),next=safe(item["next"]),aliases=aliases,choices=c,
          dates=sorted(set(messages[n]["day"] for n in ev)),evidence=[messages[n]['fp'][:12] for n in ev],
          last=messages[max(ev)]["time"])

def segments(db):
    for tid,body in db.execute("select tid,derived from segments order by rowid"):
        for v in json.loads(body):yield tid,v

def norm(s):
    return re.sub(r"[\W_]+","",s.casefold())

def usable(s):
    return len(norm(s))>=3 and norm(s) not in ("codex","github","gpt","开源项目","本地模型","长期项目","人工智能","代理人","桌面端","chatgpt","自动化","windows","macos","mac","python","工作流","动态壁纸","短视频","开源软件","插件开发","这次任务","这个项目")

def pid_of(item,catalog,tid):
    name=item["name"]
    keys={norm(v) for v in [name]+item['aliases'] if usable(v)}
    matches=[]
    for i in catalog:
        other={norm(v) for v in [i["name"]]+i["aliases"] if usable(v)}
        if norm(i["name"])==norm(name) or keys&other:matches.append(i["id"])
    if item['pid'] in matches:return item['pid']
    if len(matches)==1:return matches[0]
    return 'p'+hashlib.sha256((tid+norm(name)).encode()).hexdigest()[:11]

def known(db):
    pool={}
    for tid,f in segments(db):
        if f['kind']!='project':continue
        p=pool.setdefault(f['pid'],dict(id=f['pid'],name=f['name'],aliases=[]))
        for k in [f['name']]+f['aliases']:
            if k not in p['aliases'] and k!=p['name'] and usable(k) and len(p['aliases'])<6:p['aliases'].append(k)
    for pid,name in get(db,"display",{}).items():
        if pid in pool and name!=pool[pid]['name']:
            ar=pool[pid]
            ar["aliases"]=[ar["name"]]+[q for q in ar["aliases"] if q!=name]
            ar["name"]=name
    for pid,labels in get(db,"aliases",{}).items():
        if pid in pool:
            ar=pool[pid]
            ar["aliases"]=list(dict.fromkeys(ar["aliases"]+labels))[:8]
    return list(pool.values())[-72:]

def explicit_restart(text):
    """Only a direct, affirmative instruction can clear a paused state."""
    return bool(re.fullmatch(r"(?:请|现在|请现在|可以)?(?:恢复推进|恢复这个项目|重新启动|重启项目|解除暂停|重新开启|恢复项目|重启这个项目|重新启动这个项目|恢复推进这个项目)[。！! ]*",text.strip()))

def apply(db,data,batch,model,fn):
    index=known(db)
    rows=[]
    for z,(k,a,b) in enumerate(batch):
        r=data[k]
        rows.append(dict(key="t"+str(z),title=r['title'],messages=[
          dict(n=n,text=m["text"],day=m["day"]) for n,m in enumerate(r["messages"][:b]) if n>=max(a-2,0)]))
    items,usage=fn(rows,index,model)
    if not get(db,"enabled"):raise RuntimeError("paused")
    with db:
        for z,(k,a,b) in enumerate(batch):
            r=data[k]
            out=[]
            for item in items:
                if item["key"]!="t"+str(z):continue
                v=pack(item,r["messages"],a)
                if not v:continue
                if any(digest(bytes.fromhex(get(db,'salt')),norm(q)) in get(db,'ignored',[]) for q in [v['name']]+v['aliases']):continue
                v['pid']=pid_of(v,index,k)
                v['restart']=v['state']=='active' and explicit_restart(r['messages'][max(item['evidence'])]['text'])
                if v['kind']=='project' and not any(p['id']==v['pid'] for p in index):
                    index.append(dict(id=v['pid'],name=v['name'],aliases=v['aliases']))
                out.append(v)
            ids=[m['fp'] for m in r['messages'][a:b]]
            db.execute('INSERT INTO segments VALUES (?,?,?,?,?,?)',(k,a,b,signature(r,a,b),dump(ids),dump(out)))
    return usage

def sync(db,home=source.HOME,model="default",fn=host.infer,limit=16,log=None):
    data,stats,account=snapshot(db,home)
    stale,jobs=plan(db,data)

    with db:
        setv(db,'account',account)
        setv(db,'coverage',stats)
        setv(db,'archived',[k for k,r in data.items() if r['archived']])
        for key,start in stale:db.execute("delete from segments where tid=? and start>=?",(key,start))
        if stale:
            live={v["pid"] for _,v in segments(db)}
            for p, in db.execute("select pid from actions").fetchall():
                if p not in live:db.execute("delete from actions where pid=?",(p,))
    batches=list(group(jobs))
    n=0;tot={};processed=0
    fresh=set(get(db,'fresh_refs',[])) if get(db,'pending',0) else set()
    outcome='partial' 
    try:
        for batch in batches[:limit]:
            if not get(db,"enabled"):raise RuntimeError("paused")
            u=apply(db,data,batch,model,fn)
            for k,v in u.items():tot[k]=tot.get(k,0)+v
            for k,i,j in batch:
                fresh.update(m['fp'][:12] for m in data[k]['messages'][i:j])
            processed+=sum(j-i for _,i,j in batch)
            n+=1
            if log:log({"batch":n,"of":len(batches),"new":processed})
        outcome='ok' if len(batches)==n else 'partial'
        return dict(new=processed,batches=n,pending=len(batches)-n,usage=tot,coverage=stats,invalidated=len(stale))
    finally:
        with db:
            import signals
            signals.update(db,data)
            ts=now()
            db.execute("INSERT INTO runs VALUES (?,?,?,?,?)",(ts,n,processed,dump(tot),outcome))
            setv(db,'updated',ts)
            setv(db,'fresh_refs',sorted(fresh))
            setv(db,'model',model)
            setv(db,'pending',len(batches)-n)
