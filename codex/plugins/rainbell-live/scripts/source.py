"""Codex Desktop projection adapter. Read-only, user-authored evidence only."""
import hashlib,hmac,json,os,re,sqlite3,stat
from contextlib import closing
from pathlib import Path
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
from screening import clean,allowed_title
try:
    TZ=ZoneInfo("Asia/Shanghai")
except ZoneInfoNotFoundError:
    # Standard Windows installs often have no IANA database. All Codex
    # histories postdate China's last daylight saving transition.
    TZ=timezone(timedelta(hours=8))
# A configured Windows profile is exclusive. Never search a second profile
# if the selected location is missing, unsafe or has a different schema.
HOME=(Path(os.environ["CODEX_HOME"]) if os.name=="nt" and "CODEX_HOME" in os.environ
      else Path.home()/".codex")
BLOCK=re.compile(r"两个名字|添加名字|加名字|人名|个人名字|个人履历|资料库|周测|试题|加练|复习|备考|周考|题目|考试|考卷|考题|函数|三角形|作业|学业|书签|票据|寒假|暑假|暑期|上课|成绩|英语文章|公司|周报|待办|打印的PDF|采访|家庭|我爸|我妈|临床|一对一|一对二|旅行|机票|酒店|地理位置|照片|回复措辞|回复内容|个人形象|学习建议|日常成长|待办事项|行程|生活|租赁|退租|上课|医院|报名|考勤|聊天内容|食物热量|热量|金融|汇款|询价|出差|保险|信用|老婆|亲友|地址|IP段|收件|网络架构|配对码|设备架构|回顾最近|全量复盘|搜集信息|设备网络|验证码|服务器|家里|家机|播放记录|调查客户|群聊|微信群|跟家|我朋友|稿费|客单|私人|未成年|[0-9]{5}|机位|连接方式|configure device|手机验证|telegram|梯子|vps|token|账号|国外手机号|内部|人民币|续费|银行卡|家教|问卷|一对一|收入|贴现|出价|证书|简历|手机号码|升学|教育|分数|成绩|小学|初中|初[一二三]|高中|学期|数学|课堂|课外|补课|校区|培训|班主任|月考|高考|中考|考勤|练习题|试卷|同事|学科|同学|学员|工资|护士|求医|保险|档案|历史消息|个人资料|审核名单|人事|简历|登录|权限调整|账户|银行卡|理财|体验官|家教|敏感|私事|个人业务|员工|同事|家人|安全审计|信息监控|家长|教室|夜间研读|学费|家庭|我妈|我爸|女朋友|男朋友|朋友圈|社交关系|个人生活|相亲|心理|隐疾|送礼|抑郁|医疗|住院|病历|检查报告|身份证|聊天整理|聊天分析|聊天备份|手机号码|通讯|人名|工作总结|日记|复盘个人|历史对话盘点|代办整理|私人|支付|批改|名单",re.I)
CONTROL=re.compile(r"^(?:请)?(?:暂停|恢复|关闭|忘记|停用|停止|启用|禁用)雨铃(?:学习|记录|本机|记忆|跟进|运行|同步|试验)?[。！!\s]*$|雨铃(?:本机巡检|自动检查|增量同步|本轮巡检|自动推进|记忆中心|专用对话|学习中心|后台更新)|<environment_context>|<send_user|# Files mentioned|# AGENTS|^#\s|^<|(?:^|\n)\s*(?:系统|用户|助手|开发者)\s*[:：]|不要记住|不要记录|不要学习|别记这|不纳入记忆|仅限本次对话|仅本地处理|不要传给|不要外发|不上传|(?:作者|同事|对方|朋友)(?:说|发来)|定时任务执行|^定时执行|自动化测试",re.I)

def digest(salt,s):
    return hmac.new(salt,s.encode(),hashlib.sha256).hexdigest()

def reject_links(path):
    """Do not enter a junction or redirected parent on Windows."""
    if os.name!='nt':
        if path.is_symlink():raise RuntimeError("unexpected_link")
        return
    if not path.is_absolute() or not re.fullmatch(r"[a-zA-Z]:",path.drive) or ".." in path.parts:
        raise RuntimeError("private_path_required")
    import ctypes
    if ctypes.windll.kernel32.GetDriveTypeW(path.anchor)!=3:  # DRIVE_FIXED
        raise RuntimeError("private_path_required")
    for p in (*reversed(path.parents),path):
        try:info=p.lstat()
        except FileNotFoundError:continue
        if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise RuntimeError("unexpected_link")

def ro(home,db):
    path=home/(db+".sqlite")
    if os.name=='nt':
        for suffix in ("","-wal","-shm","-journal"):reject_links(path.with_name(path.name+suffix))
    if path.is_symlink() or not path.is_file():raise RuntimeError("missing_source")
    c=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=4)
    c.execute("PRAGMA query_only=ON")
    c.execute("PRAGMA trusted_schema=OFF")
    c.row_factory=sqlite3.Row
    return c

IGNORE=re.compile(r'不要记住|不要记录|不要学习|别记这|不纳入记忆|仅限本次对话|仅本地处理|不要传给|不要外发|不上传|禁止记录|别记录|不许保存|不要存档|不允许保存|不要存入|别记住|不准保存|不保存这|不要记下|不保留这|不要留存|别保存|不要保存|忘掉这|忘记这|不要纳入|不许记录|不要把.{0,8}(记住|记录)|do not (?:save|remember|record|learn)|don[’\x27]t (?:save|remember|record|learn)',re.I)

def screen(s):
    if not s or IGNORE.search(s) or BLOCK.search(s) or CONTROL.search(s.strip()):return ""
    return clean(s)

def text_item(row):
    try:
        d=json.loads(row["item_json"])
        if d.get("type")!="userMessage" or d.get("id")!=row["item_id"]:return ""
        if set(d)-{"type","id","clientId","content"}:return ""
        blocks=d["content"]
        if not blocks or any(b.get("type")!="text" or b.get("text_elements") or b.get("textElements")
                             or set(b)-{"text","type","text_elements","textElements"} for b in blocks):return ""
        val=screen(" ".join(b["text"] for b in blocks))
        return val if len(val)>=4 else ""
    except (ValueError,KeyError,TypeError,AttributeError):return ""

def catalog(meta):
    return meta.execute("""SELECT id,coalesce(nullif(name,''),title) as label,updated_at,archived,
        memory_mode,history_mode,creator_account_id,creator_user_id FROM threads
        WHERE thread_source='user' AND source='vscode' AND originator='Codex Desktop'
          AND agent_path IS NULL AND attached_thread_parent_id IS NULL
          ORDER BY updated_at DESC""").fetchall()

def allowed(r):
    s=r["label"] or ""
    return r["memory_mode"]=="enabled" and r["history_mode"]=="paginated" and allowed_title(s) and bool(screen(s))

def scan(salt,home=HOME,skip=(),account=None):
    """Refresh all available main-chat evidence, including archived conversations."""
    scanned={}
    stats=dict(visible=0,archived=0,excluded=0,dropped=0,unavailable=0,empty=0,reviewed=0)
    with closing(ro(home,"state_5")) as m,closing(ro(home,"thread_history_1")) as h:
        has_final=any(f[1]=="final_agent_item_id" for f in h.execute("pragma table_info(thread_turns)"))
        rows=catalog(m)
        if not rows:raise RuntimeError("source_empty")
        identities=set(digest(salt,str((r["creator_account_id"],r["creator_user_id"]))) for r in rows)
        if len(identities)>1:raise RuntimeError("account_ambiguous")
        if account is None:
            if len(identities)!=1:raise RuntimeError("account_ambiguous")
            account=next(iter(identities))
        if account not in identities:raise RuntimeError("account_changed")
        for r in rows:
            if digest(salt,str((r["creator_account_id"],r["creator_user_id"])))!=account:continue
            stats["visible"]+=1
            stats["archived"]+=int(r["archived"])
            token=digest(salt,r["id"])
            if token in skip or not allowed(r):
                stats["excluded"]+=1
                continue
            msg=[];replies={};labels=[]
            sql="""SELECT i.item_id,i.item_json,i.created_at_ms,t.turn_id,t.final_agent_item_id FROM thread_items i
              JOIN thread_turns t ON t.thread_id=i.thread_id AND t.turn_id=i.turn_id
              WHERE i.thread_id=? AND i.item_type='userMessage' AND t.status='completed'
              AND t.completed_at IS NOT NULL
              ORDER BY i.created_at_ms,i.rollout_ordinal"""
            if not has_final:sql=sql.replace(",t.final_agent_item_id","")
            count=0
            for row in h.execute(sql,(r["id"],)):
                count+=1
                stats["reviewed"]+=1
                # Only explicit short names in typed answers, never question text.
                if '<send_user_message_question_reply>' in row['item_json']:
                    try:
                        text=json.loads(row["item_json"])["content"][0]["text"]
                        body=re.fullmatch(r"<send_user_message_question_reply>\s*(\[.*?\])\s*</send_user_message_question_reply>\s*",text,re.S)
                        for pair in json.loads(body.group(1)) if body else []:
                            match=re.match(r'^(?:中文叫|中文名叫|项目就叫|命名为|项目叫|名字叫)([一-龥A-Za-z0-9_-]{2,20})(?:[，。,\s]|$)',pair["answer"])
                            if match and not IGNORE.search(pair["answer"]) and screen(match[1]):labels.append(match[1])
                    except (AttributeError,TypeError,ValueError,IndexError,KeyError):pass
                text=text_item(row)
                if not text or not row["created_at_ms"]:
                    stats["dropped"]+=1
                    continue
                stamp=row["created_at_ms"]
                day=datetime.fromtimestamp(stamp/1000,TZ).date().isoformat()
                msg.append(dict(text=text,day=day,time=stamp,
                        fp=digest(salt,json.dumps([token,row["item_id"],text,stamp],ensure_ascii=False))))
                # Reply text stays local. Match only distinctive repository slugs.
                if has_final and row["final_agent_item_id"] and row["turn_id"] not in replies:
                    a=h.execute("""SELECT item_json FROM thread_items WHERE thread_id=? AND turn_id=?
                        AND item_id=? AND item_type='agentMessage'""",(r["id"],row["turn_id"],row["final_agent_item_id"])).fetchone()
                    if not a:continue
                    try:obj=json.loads(a[0])
                    except (TypeError,ValueError):continue
                    if not isinstance(obj,dict) or obj.get("type")!="agentMessage" or not isinstance(obj.get("text"),str):continue
                    replies[row["turn_id"]]=set(re.findall(r"\b[a-z][a-z0-9]{2,30}(?:[-_][a-z0-9]{3,30})+\b",obj["text"].lower(),re.ASCII))
            if msg:
                scanned[token]=dict(labels=labels,signals=list(replies.values()),title=screen(r["label"]),messages=msg,archived=bool(r["archived"]))
            else:stats["empty" if count else "unavailable"]+=1
    stats['unarchived']=stats['visible']-stats['archived']
    stats['total_including_archived']=stats.pop('visible')
    return scanned,stats,account
