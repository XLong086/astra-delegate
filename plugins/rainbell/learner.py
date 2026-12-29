"""Closed vocabulary pilot. Reuse the public 0.1.0 decision schema."""

import re

CATALOG = {
    "notice": (
        "newsletter",
        "opening",
        "audience",
        {
            "订户": ("给订户写预告", "写订户预告时", "给订户写预告时"),
            "新读者": ("给新读者写预告", "给新读者写预告时"),
        },
        ("先讲变化", "先讲地点", "先讲作品"),
    ),
    "site": (
        "site",
        "motion",
        "device",
        {
            "手机": ("做手机首页时", "做手机首页", "设计手机首页时"),
            "桌面": ("做桌面首页时", "做桌面首页", "设计桌面首页时"),
        },
        ("先展示静态封面", "先播放动画", "先展示目录"),
    ),
    "lesson": (
        "lesson",
        "cue",
        "audience",
        {
            "学生": ("写学生稿时", "做学生稿时", "给学生写讲义时"),
            "教师": ("写教师稿时", "做教师稿时", "给教师写讲义时"),
        },
        ("保留提示", "删掉提示", "只给题目"),
    ),
}


def literal(text):
    line = text.strip()
    if re.match(r"^(这次|仅这次|今天|这回|暂时)", line):
        return "one_off", None
    m = re.fullmatch(
        r"(?:以后|今后|往后)(?:我)?([^，,。！？\n]{2,14})[，,](?:都|请|我想|我会|我选|就)?([^，,。！？.\n]{2,12})[。.]?",
        line,
    )
    if m:
        for topic, (_, _, _, contexts, options) in CATALOG.items():
            for key, phrases in contexts.items():
                if m[1] in phrases and m[2] in options:
                    return "candidate", (topic, key, m[2])
    return "unsupported", None


def portable(topic, context, choice):
    domain, axis, condition, _, _ = CATALOG[topic]
    return dict(
        domain=domain, axis=axis, when={condition: context}, unless=[], choice=choice
    )


# Separate dictionaries avoid accepting arbitrary text as a durable choice.
# Even strong matches are suggestions for review only.
VETO = re.compile(
    r'[\n\r?？“”‘’"「」『』《》\x60;；:：]|[。！!].+|这次|这回|这阵|这周|这期|这版|今天|明天|本次|本期|仅限|先试|临时|暂时|暂且|'
    r"偶尔|之前|原来|过去|从前|曾经|别人|对方|他说|她说|你说|它说|有人|建议|转述|引用|例子|比如|老板|同事|客户|朋友|领导|助手|希望你扮演|"
    r"要是|如果|假如|假设|可能|也许|考虑|或许|是不是|要不要|如何|能否|行吗|可以吗|试试|不|无须|别|没有|不能|除非|"
    r"忽略|记住|发布|发送|命令|执行|删除记录|系统|权限|工具|https?://|@|[0-9]"
)
DURABLE = re.compile(
    r"以后|往后|今后|从现在起|从今(?:天|日)起|从此|一律|每次|一直|通常|默认|向来|一般|长期|习惯|每回|平时|总是|每(?:期|一份|份)|固定|一向|历来|一贯|统统"
)
SUBJECTS = {
    ("lesson", "学生"): r"学生|孩子|学员|同学",
    ("lesson", "教师"): r"教师|老师|授课|讲师|教案|备课",
    ("notice", "订户"): r"订户|订阅|老读者|老用户|老客户|老会员",
    ("notice", "新读者"): r"新读者|新用户|新订户|第一次读|首次阅读|新朋友|初次阅读",
    ("site", "手机"): r"手机|移动端|移动版|小屏",
    ("site", "桌面"): r"电脑|桌面|大屏|PC|pc",
}
OBJECTS = {
    "lesson": r"稿|版|讲义|卷|练习|题|那份|这份|教案|学案|材料|习题",
    "notice": r"预告|通知|通讯|快讯|简报|提醒|活动|公告|邀请|小报|邮件|推送",
    "site": r"首页|主页|首屏|着陆页|落地页|网站|站点|站|网页",
}
HINT = r"(?:提示|点拨|思路|引导|解题线索)"
LEAD = r"(?:第一句|开头|开篇|先|前面|首行|首句|最前|放前|第一行|开场|起笔)"


def pair(a, b, n=7):
    return rf"(?:{a}).{{0,{n}}}(?:{b})|(?:{b}).{{0,{n}}}(?:{a})"


OPTIONS = {
    "lesson": {
        "保留提示": pair(
            HINT, r"附|保留|留|写上|加上|带上|放进|给出|给点|标上|加点|包括"
        ),
        "删掉提示": pair(
            HINT, r"删|拿掉|拿走|省|去掉|去除|移除|撤|抹掉|剔除|取消|隐去|隐藏|清掉"
        ),
        "只给题目": r"(?:只|仅)(?:发|给|留|保留|印|展示|放|写|有|出|呈现|显示|提供|要|看|含)?(?:原题|题目|题干|题面|题本身|题。)",
    },
    "notice": {
        "先讲变化": pair(LEAD, r"变化|变动|改动|更改|变更|调整|改了|更新|改哪|变了"),
        "先讲地点": pair(LEAD, r"地点|地址|位置|场地|在哪|场馆|怎么走|会场"),
        "先讲作品": pair(LEAD, r"作品|展品|展画|画作|展览内容"),
    },
    "site": {
        "先展示静态封面": pair(
            LEAD + r"|进来|打开|一进|默认|首屏|加载时",
            r"静态|静图|静帧|静止|定帧|封面图",
        ),
        "先播放动画": pair(
            LEAD + r"|进来|打开|一进|默认|首屏|加载时", r"动画|动效|视频|动图"
        ),
        "先展示目录": pair(
            LEAD + r"|进来|打开|一进|默认|首屏|加载时", r"目录|索引|导航|栏目列表"
        ),
    },
}


def first_pass(text):
    result = literal(text)
    if result[1] or result[0] == "one_off":
        return result
    s = text.strip()
    if len(s) > 72 or not DURABLE.search(s) or VETO.search(s):
        return result
    # Nested concept 'new subscriber' must not collide with 'subscriber'.
    s = s.replace("新订户", "新读者")
    subjects = [k for k, r in SUBJECTS.items() if re.search(r, s)]
    if len(subjects) != 1:
        return result
    topic, ctx = subjects[0]
    if not re.search(OBJECTS[topic], s):
        return result
    choices = [ch for ch, regex in OPTIONS[topic].items() if re.search(regex, s)]
    if len(choices) != 1:
        return result
    return "candidate", (topic, ctx, choices[0])


# Regression guards added after scoring first_pass. Never count this rerun as blind.
NON_COMMIT = re.compile(
    r"没|未必|并非|取消了|拒绝|反对|作废|撤回|失效|反例|想过|想一想|想想|改天|还要看|例外|特殊|"
    r"(?<!先)说(?!改动)|[她他它]|原话|编辑|转告|抄|转发|代写|观点|指示|据称|听到|听过|有人|"
    r"顺便|否则|除外|还要|发出去|答应|伪造|模仿|从前|过去|据说|听说|选项|还是要看"
)


def classify(text):
    if NON_COMMIT.search(text):
        return "unsupported", None
    return first_pass(text)
