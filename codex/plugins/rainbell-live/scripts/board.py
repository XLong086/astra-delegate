"""Offline Rainbell review. Only the supplied snapshot is rendered, never read here."""
import base64
import hashlib
from html import escape

_BELL = '''<svg viewBox="0 0 40 40" width="42" height="42" aria-hidden="true">
<rect width="40" height="40" rx="12" fill="#075b52"/>
<path d="M20 5c-3 5-10 11-10 18l-2 4h24l-2-4C30 16 23 10 20 5Z" fill="#f9f4d7"/>
<path d="M16 29a4 4 0 0 0 8 0Z" fill="#ffbf63"/>
<path d="M14 21q0-4 4-8" fill="none" stroke="#1a7665" stroke-width="2" stroke-linecap="round"/>
</svg>'''
_ARROW = '''<svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 10h13m-6-6 6 6-6 6"/></svg>'''
_EYE = '''<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M2 12Q12 -4 22 12Q12 28 2 12Z"/><circle cx="12" cy="12" r="3"/><path class="slash" d="M3 3l18 18"/></svg>'''
_LABELS = {"active": "进行中", "unknown": "状态待核实", "paused": "已暂停", "done": "已结束"}
_GROUPS = (
    ("persistent", "已确认的长期约定"),
    ("reserved", "由本人决定"),
    ("once", "仅此次"),
    ("withdraw", "已撤回的记录"),
    ("pending", "待核实的线索"),
)


def _text(value):
    # Never insert snapshot values into tags, attributes, script or CSS.
    return escape(str(value) if value is not None else "", quote=True)


def _count(value):
    return str(value) if type(value) is int and value >= 0 else "—"


def _private(value, mask="已隐藏"):
    return ('<span class="private">' + _text(value) + '</span>'
            '<span class="anon">' + _text(mask) + '</span>')


def _name(item, index):
    return _private(item.get("name") or "未命名项目", "项目 %02d" % index)


def _date(item):
    return _text(item.get("updated") or item.get("date") or "日期未知")


def _choices(values):
    if not values:
        return ""
    groups = {key: [] for key, _ in _GROUPS}
    for item in values:
        key = item.get("scope")
        if key not in groups or item.get("confirmed") is not True:
            key = "pending"
        groups[key].append(item)
    parts = ['<details class="choices"><summary>判断记录 <b>', str(len(values)), '</b></summary>',
             '<p class="hint">以下为历史摘要。临时要求只适用于当次，未核实线索不作为长期约定。</p>']
    for key, title in _GROUPS:
        rows = groups[key]
        if not rows:
            continue
        parts.append('<h4 class="' + key + '">' + title + ' <small>' + str(len(rows)) + '</small></h4><ul>')
        for item in sorted(rows, key=_date, reverse=True):
            topic = _text(item.get("topic") or "")
            value = _text(item.get("value") or "")
            lead = '<strong>' + topic + '</strong>　' if topic and topic != value else ""
            parts.append('<li><div><span class="private">' + lead + value +
                         '</span><span class="anon">内容已隐藏</span></div><time>' +
                         _date(item) + '</time></li>')
        parts.append('</ul>')
    return ''.join(parts) + '</details>'


def _project(p, index):
    state = p.get("state")
    if state not in _LABELS:
        state = "unknown"
    parts = [
        '<article id="p%d">' % index,
        '<div class="metadata"><span class="tag ' + state + '">' + _LABELS[state] + '</span>',
        '<span>最近记录 ' + _date(p) + '</span></div>',
        '<h3>' + _name(p, index) + '</h3>',
        '<div class="facts">' + _count(p.get("threads")) + ' 段对话<span></span>' +
        _count(p.get("days")) + ' 天有记录</div>',
    ]
    for key, label in (("goal", "目标"), ("progress", "进展")):
        if p.get(key):
            parts.append('<div class="line"><strong>' + label + '</strong><p>' +
                         _private(p[key]) + '</p></div>')
    if state == "active" and p.get("next"):
        parts.append('<section class="suggestion"><h4>' + _ARROW + '下一步建议</h4><p>' +
                     _private(p["next"]) + '</p></section>')
    if not p.get("goal") and not p.get("progress") and not (p.get("next") and state == "active"):
        parts.append('<p class="hint">暂无可核实的进展。</p>')
    parts.append(_choices(p.get("choices", [])))
    return ''.join(parts) + '</article>'


def _digest(source):
    return base64.b64encode(hashlib.sha256(source.encode("utf-8")).digest()).decode("ascii")


def render(data: dict) -> str:
    """Return a complete HTML document with no remote assets or network access."""
    projects = data.get("projects") or []
    once = sorted(data.get("oneoffs") or [], key=_date, reverse=True)
    stats = data.get("stats") or {}
    buckets = {key: [] for key in _LABELS}
    for p in sorted(projects, key=_date, reverse=True):
        buckets.get(p.get("state"), buckets["unknown"]).append(p)
    items = [p for group in buckets.values() for p in group]
    enabled = data.get("enabled") is True
    status = ('<span class="status">学习已开启</span>' if enabled else
              '<span class="status stopped">学习已暂停</span>')
    csp = ("default-src 'none'; base-uri 'none'; form-action 'none'; connect-src 'none'; "
           "style-src 'sha256-" + _digest(_STYLE) + "'; script-src 'sha256-" + _digest(_SCRIPT) + "'")
    out = [
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" content="' + csp + '">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="referrer" content="no-referrer">',
        '<title>雨铃 · 项目进展</title><style>' + _STYLE + '</style></head><body>',
        '<header><div class="wrap head"><div class="brand">' + _BELL +
        '<span>雨铃 <small>Rainbell</small></span></div>',
        '<div class="tools">' + status +
        '<button type="button" id="mask" aria-pressed="false" hidden>' + _EYE +
        '<span id="caption">匿名显示</span></button></div></div></header>',
        '<div class="wrap"><div class="intro"><div><div class="eyebrow">本机记录</div>',
        '<h1>项目进展</h1></div><div class="updated">更新于 ' + _text(data.get("updated") or "未知时间") + '</div></div>',
        '<noscript>匿名切换需要 JavaScript。当前显示完整摘要。</noscript>',
        '<div class="layout"><aside><section class="overview"><div class="primary">',
        '<span>进行中</span><b>' + str(len(buckets["active"])) + '</b></div>',
    ]
    for label, number in (("待核实", len(buckets["unknown"])), ("已暂停", len(buckets["paused"])),
                          ("已结束", len(buckets["done"])), ("一次任务", stats.get("once", len(once)))):
        out.append('<div><span>' + label + '</span><b>' + _count(number) + '</b></div>')
    out.append('</section>')
    if items:
        out.append('<nav aria-label="项目索引"><h2>项目索引</h2>')
        for i, p in enumerate(items, 1):
            out.append('<a href="#p%d"><span class="index">%02d</span><span>' % (i, i) +
                       _name(p, i) + '</span></a>')
        out.append('</nav>')
    out.append('</aside><main>')
    num = 0
    for state, group in buckets.items():
        if not group and state != "active":
            continue
        out.append('<section class="collection"><h2>' + _LABELS[state] +
                   '<b>' + str(len(group)) + '</b></h2>')
        if not group:
            out.append('<p class="empty">暂时没有正在推进的长期项目。</p>')
        for p in group:
            num += 1
            out.append(_project(p, num))
        out.append('</section>')
    study=data.get("study") or {}
    if study:
        out.append('<details class="singles"><summary>历史研读范围 <b>'+_count(study.get("reviewed"))+
                   ' / '+_count(study.get("total"))+'</b></summary><ul>')
        for label,k in [('本机逐条检查','reviewed'),('Codex 读取筛选后的文字','direct'),
                 ('Codex 仅收到工作流程标签','summaries_only'),('Codex 合计涉及对话（去重）','model_total'),('仅在本机检查','local_only'),
                 ('未参与研读','excluded'),('有提取记录或工作方法的对话','retained')]:
            out.append('<li><div>'+label+'</div><strong>'+_count(study.get(k,0))+'</strong></li>')
        out.append('</ul><p class="hint">工作方法只供参考，不会自动改成长期偏好或触发项目推进。</p></details>')
    methods=data.get("methods") or {}
    if methods:
        out.append('<details class="singles"><summary>可参考的工作方法 <b>'+str(len(methods))+
                   ' 个主题</b></summary><p class="hint">以下是从流程标签归纳的检查建议，不代表你已确认的要求。</p><ul>')
        for idx,(topic,lines) in enumerate(sorted(methods.items()),1):
            out.append('<li><div><strong>'+_private(topic,"主题 %02d"%idx)+'</strong>')
            for line in lines[:3]:
                out.append('<p>'+_private(line)+'</p>')
            out.append('</div></li>')
        out.append('</ul></details>')
    if once:
        out.append('<details class="singles"><summary>一次任务 <b>' + str(len(once)) + '</b></summary><ul>')
        for i, item in enumerate(once, 1):
            out.append('<li><div>' + _private(item.get("name") or "未命名任务", "任务 %02d" % i) +
                       '</div><time>' + _date(item) + '</time></li>')
        out.append('</ul></details>')
    out.extend([
        '</main></div><footer><div class="stats">',
        '原文提取涉及对话 ' + _count(stats.get("threads")) + '　筛选后消息 ' + _count(stats.get("messages")) +
        '　未直接提取 ' + _count(stats.get("skipped")) + '</div>',
        '<p>记录反映生成时的状态，建议尚未执行。匿名显示只遮住屏幕内容，文件仍含摘要，请勿转发。</p>',
        '</footer></div><script>' + _SCRIPT + '</script></body></html>',
    ])
    return ''.join(out)


_SCRIPT = """(function(){
const button=document.getElementById('mask');
button.hidden=false;
button.addEventListener('click',function(){
  const privateMode=document.documentElement.classList.toggle('masked');
  button.setAttribute('aria-pressed',String(privateMode));
  document.getElementById('caption').textContent=privateMode?'显示详情':'匿名显示';
});
})();"""

_STYLE = """
:root{color-scheme:light;--fg:#173931;--muted:#5d726b;--rule:#dce3dc;--pine:#075b52;--ivory:#f7f7f0;--mint:#e2f2e9}
*{box-sizing:border-box}
body,h1,h2,h3,h4,p,ul{margin:0}
body{font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;background:var(--ivory);color:var(--fg);overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.wrap{width:min(1080px,92%);margin:auto}
.head,.tools,.brand,.intro,.metadata,.facts,.overview div,h2,h4,button,li{display:flex;align-items:center;gap:12px}
.head,.intro,.metadata,.overview div,li{justify-content:space-between}
header{background:#fffef9;border-bottom:1px solid var(--rule)}
.head{min-height:78px}
.brand{font-size:21px;font-weight:680;letter-spacing:.04em}
.brand small{font-size:16px;font-weight:520;color:var(--muted);letter-spacing:0}
.tools{gap:22px}
.status{font-size:13px;color:var(--pine)}
.status:before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;vertical-align:.09em;background:#19836b;margin-right:8px}
.stopped{color:#88511c}.stopped:before{background:#c38046}
button,summary,a{cursor:pointer;-webkit-tap-highlight-color:transparent}
button{font:inherit;font-size:14px;line-height:1.2;gap:7px;border:1px solid #bdcec5;border-radius:100px;background:#fff;color:var(--pine);padding:11px 15px}
button:hover,button[aria-pressed=true]{background:var(--mint)}
:focus-visible{outline:3px solid #158562;outline-offset:4px}
[hidden],.anon,.masked .private,.masked .slash{display:none}
.masked .anon{display:inline}
.intro{margin:34px 0 24px;align-items:end;flex-wrap:wrap}
.eyebrow{font-size:12px;letter-spacing:.18em;color:var(--pine);font-weight:620}
h1{font-size:clamp(30px,3.4vw,39px);line-height:1.35;letter-spacing:.035em;margin-top:4px}
.updated,.hint,.facts,.metadata,footer,time{color:var(--muted);font-size:13px}
.updated{padding-bottom:4px}
.layout{display:grid;grid-template-columns:260px minmax(0,1fr);gap:38px}
aside,main{min-width:0}
.overview{background:linear-gradient(140deg,#0a6056,#123b34);color:#e7f5ed;border-radius:21px;padding:14px 22px 19px}
.overview div:not(.primary){padding-top:9px;font-size:14px}
.overview b{font-size:17px;font-weight:550}
.primary{border-bottom:1px solid #ffffff35;margin-bottom:5px;padding-bottom:8px}
.primary b{color:#ffe0a5;font-size:35px;line-height:1.4;font-weight:650}
nav{margin:20px 0;padding:0 8px}
nav h2{font-size:13px;color:var(--muted);margin:0 10px 6px}
a{color:var(--fg);text-decoration:none;display:flex;align-items:baseline;gap:12px;padding:8px 10px;border-radius:9px}
a:hover{background:#e7ede5}
a span{min-width:0}
.index{font-size:12px;color:var(--muted);flex-shrink:0}
h2{font-size:18px;letter-spacing:.02em;font-weight:650;gap:9px}
summary b,h2 b, h4 small{display:inline-block;color:var(--muted);font-weight:500;font-size:13px}
h2 b{border-radius:20px;background:#e4eae1;padding:0 8px}
.collection{margin-bottom:30px}
article,.singles,.empty{padding:24px 27px;background:#fffefa;border-radius:20px;border:1px solid var(--rule);margin-top:12px;box-shadow:0 3px 6px #26392b03,0 10px 24px #26392b03;scroll-margin-top:16px}
article:target{border-color:#589686;box-shadow:0 0 0 3px #c1e1d3}
.tag{font-size:12px;display:inline-block;color:#526660;border-radius:20px;background:#edf0ea;padding:3px 10px;flex-shrink:0;font-weight:550}
.active{background:var(--mint);color:#08624f}
.paused{background:#fbebcd;color:#805212}
.unknown{background:#ece8f2;color:#645679}
h3{font-size:23px;line-height:1.45;margin:11px 0 4px;font-weight:670}
.facts{gap:9px;margin-bottom:16px}
.facts span{display:inline-block;width:3px;height:3px;background:#85978f;border-radius:50%}
.line{display:grid;grid-template-columns:42px minmax(0,1fr);gap:8px;align-items:baseline;margin-top:7px}
.line strong{font-size:14px;color:var(--muted);font-weight:550}
.suggestion{padding:14px 17px 15px;margin-top:19px;background:#edf6ef;border-radius:13px}
h4{font-size:14px;font-weight:630;gap:8px}
.suggestion h4,.persistent{color:var(--pine)}
.suggestion p{margin-top:3px}
.choices{margin-top:18px;padding-top:14px;border-top:1px solid var(--rule)}
summary{font-size:14px;font-weight:600;list-style:none;line-height:1.9}
summary:hover{color:var(--pine)}
summary::-webkit-details-marker{display:none}
summary:after{content:"";display:block;float:right;width:8px;height:8px;margin:7px 4px 0 0;border-right:1.8px solid currentColor;border-bottom:1.8px solid currentColor;transform:rotate(45deg)}
details[open]>summary:after{transform:translateY(4px) rotate(225deg)}
summary b{margin-left:6px}
.hint{margin-top:6px}
.choices h4{margin-top:15px}
.pending,.withdraw{color:var(--muted)}
.reserved{color:#8a5119}
ul{list-style:none;padding:0}
li{align-items:baseline;padding:8px 0;font-size:14px}
li+li{border-top:1px dashed var(--rule)}
time{font-size:12px;flex-shrink:0}
footer{border-top:1px solid var(--rule);margin:32px 0 26px;padding-top:20px}
footer p{margin-top:4px}
.stats{font-weight:600}
@media(max-width:820px){
.layout{grid-template-columns:minmax(0,1fr);gap:22px}
nav{display:none}
.overview{display:grid;grid-template-columns:repeat(5,1fr);padding:15px 3px}
.overview div,.overview div:not(.primary){flex-direction:column;gap:3px;justify-content:start;font-size:12px;padding:0;margin:0;border:0}
.overview b,.overview .primary b{font-size:20px;line-height:1.3}
.intro{margin:24px 0 18px}
.head{min-height:70px}
}
@media(max-width:540px){
body{font-size:14px}
.head{min-height:62px;gap:8px}
.brand{gap:7px;font-size:18px}
.brand svg{width:33px;height:33px}
.brand small{display:none}
.tools{gap:10px}
button{font-size:13px;padding:10px;gap:5px}
.intro{display:block;margin-top:20px}
.updated{margin-top:4px;padding:0}
.eyebrow{display:none}
h1{font-size:27px}h2{font-size:17px}h3{font-size:20px}
article,.singles,.empty{padding:17px;border-radius:17px}
.metadata,.facts,.updated,.status,footer,.hint{font-size:12px}
.line{grid-template-columns:34px minmax(0,1fr)}
.suggestion{padding:12px}
li{display:block;line-height:1.55}
time{display:block;margin-top:4px}
}
@media print{
header,aside{display:none}
.layout{display:block}
article{box-shadow:none;break-inside:avoid}
}
"""
