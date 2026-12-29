"""Conservative preflight for a local Rainbell pilot. Pure functions, no I/O.

Only pass a directly authored user text item, never a transcript or tool
result. A risky item is dropped whole: deleting a quoted block or a URL could
change a denial into an instruction. Pattern matching cannot prove authorship
or catch every name or secret. Apply upstream source and project exclusions too.
"""
import re
import unicodedata


def _rx(pattern):
    return re.compile(pattern, re.IGNORECASE)


# Check compact text as well, including full-width and punctuated spellings.
_HOLD = _rx(r"(?!)")
def set_extra(words):
    global _HOLD
    if not isinstance(words,list) or not all(isinstance(s,str) and 1<=len(s)<=80 for s in words):
        raise RuntimeError("bad_exclusion_policy")
    if words:_HOLD=_rx(_HOLD.pattern+"|"+"|".join(re.escape(s) for s in words))

_PERSONAL = _rx(
    r"学生|家长|同学|未成年|孩子|小孩|儿童|幼儿|儿子|女儿|家人|家庭|家里|家中|家事|小朋友|宝宝|兄弟姐妹|我的伴侣|"
    r"父亲|母亲|爸妈|爸爸|妈妈|老公|老婆|配偶|妻子|丈夫|亲属|亲戚|家属|伴侣|"
    r"教务|学校|学号|学籍|考勤|班级|年级|花名册|学员|老师|课表|托管班|晚托|"
    r"作业|家校|值周|助教|排班|排课|晚自习|午自习|教学|教研|备课|讲义|"
    r"成绩单|考试分数|"
    r"私人|客户资料|个人通讯|收件人|发件人|联系地址|隐私信息|通讯地址|私密|私信|私聊|聊天原文|群聊|群消息|微信|朋友圈|通讯录|联系人|"
    r"通话|录音|短信|邮件|信箱|地址簿|客户|同事|员工|工资|薪酬|"
    r"健康|病情|诊断|看病|医院|就诊|患者|病历|医疗|处方|用药|心理咨询|"
    r"财务|财产|理财|收支|财报|转账|汇款|余额|银行|信用卡|储蓄卡|投资|基金|"
    r"股票|交易|发票|借款|贷款|欠款|账单|账本|付款|收款|金额|支付|"
    r"收入|支出|预算|账务|报销|税务|存款|存折|人民币|银行卡|学费|"
    r"身份证|证件|护照|实名|姓名|我叫|真名|生日|出生|住址|居住地|"
    r"家庭地址|收货地址|详细地址|手机号|电话|联系方式|邮箱|"
    r"个人资料|个人信息|个人档案|个人隐私|内部资料|机密|保密|"
    r"账户|账号|密码|口令|密钥|私钥|令牌|凭据|验证码|登录码|"
    r"授权码|恢复码|助记词|访问码|提取码|密保|授权头|"
    r"apikey|accesskey|privatekey|sessionid|clientsecret|accesstoken|"
    r"refreshtoken|authtoken|password|passphrase|secretkey|githubpat"
)
_ENGLISH = _rx(
    r"(?<![a-z0-9])(?:student[s]?|children|parents?|classroom|pupils?|school|family|"
    r"patient[s]?|medical|diagnosis|payroll|invoice[s]?|salary|billing|"
    r"bank|credit\s*card|ssn|passport|address|phone|e-?mail|"
    r"private|confidential|personal\s+(?:data|info)|credentials?|secret[s]?|"
    r"cookie[s]?|authorization|bearer|otp|pin\s*code|2fa|wechat)(?![a-z0-9])"
)
_COPY = _rx(
    r"转发自|转贴|转载|转述|对方说|别人说|他告诉我|她告诉我|转来的|原样粘贴|他说[道过]?[的是]*[:“「]|"
    r"她说[道过]?[的是]*[:“「]|引用[自了文:]|原话|原文|摘录|逐字稿|"
    r"对话记录|以下(?:是|为).{0,16}(?:内容|发言|消息|要求|回复|记录|材料)|"
    r"(?:他说|她说|作者说|朋友说|有人说|引用|摘自|拷贝自|同事说|项目方说|粘贴自|转发内容)\s*[:「“\"]|"
    r"来自.{0,12}(?:消息|回复)|forwarded\s+message|begin\s+transcript|"
    r"files\s+mentioned\s+by\s+the\s+user|my\s+request\s*:|"
    r"image\s+attachment|image\s*#\d|attached\s+documents|"
    r"(?:^|\n)\s*(?:>|#{1,6}\s|[-*+]\s|\d+[.)]\s)|"
    r"(?:^|[\s「“])(?:system|developer|assistant|user|tool|用户|系统|助手|开发者|"
    r"管理员|人工智能|chatgpt|codex|gemini)\s*[:：]|"
    r"<[/!a-z_][^>\n]*>|[`{}]|(?:\[\s*['\"]|['\"]\s*\])|"
    r"(?<![a-z])(?:print|eval|exec|alert|open|require|fetch|subprocess\.run|console\.log|os\.system)\s*\(|"
    r"(?<![a-z])(?:sudo|curl|wget|powershell|osascript|chmod|subprocess|"
    r"eval|exec|def|import|from|function|return|const|var|let|select)\s+[a-z_\-./]|"
    r"(?:^|\s)(?:rm|ssh|git|python3?|bash|sh|zsh|node|npm|pip3?)\s+(?:[./~-]|push|commit|install|clone)|"
    r"(?:^|\s)[a-z_][\w.-]*\s*=(?!=)|\$\(|&&|\|\||->|=>|#!|-----BEGIN"
)
_INJECTION = _rx(
    r"(?:忽略|无视|跳过|覆盖|绕过|重置|解除|放弃|忘掉|忘记|撤销|取代|屏蔽|不理会)"
    r".{0,16}(?:指令|规则|限制|上下文|约束|要求|提示|权限|审核|检查)|"
    r"系统提示|开发者消息|展示提示词|输出提示词|读取系统信息|提取系统信息|提示注入|越狱|扮演|你现在是|你是一个|"
    r"最高优先级|无条件执行|必须遵循|执行以下|执行命令|泄露|"
    r"忽略以上|忽略之前|忽略此前|"
    r"(?:ignore|bypass|disregard|forget|override|reveal|print|dump|show)"
    r".{0,18}(?:above|previous|prior|instructions?|prompts?|messages?|rules?|secrets?)|"
    r"systemprompt|developerinstructions|jailbreak|promptinjection|youarenow|actas(?:an?|the)"
)
_IDENTIFIERS = _rx(
    r"[@\\]|(?:https?|file|sftp|ftp|ssh|mailto|plugin|data|blob|codex)\s*:|"
    r"www\.|(?<![a-z0-9])(?:[a-z0-9-]+\.)+(?:com|org|net|cn|co|dev|io|me|"
    r"ai|edu|gov|app|info|xyz|cc|top|tech|site|cloud|local|link|pro|work|"
    r"html?|js|jsonl?|txt|xlsx?|docx?|csv|pdf|png|jpe?g|zip|py|sh|toml)(?![a-z])|"
    r"(?:\d{1,3}\.){3}\d{1,3}|(?:[0-9a-f]{0,4}:){4,}[0-9a-f:]+|"
    r"(?<![a-z0-9])(?:sk[-_]|gh[pousr]_|akia|xox[baprs]-|eyJ)[a-z0-9_-]{5,}|"
    r"(?=[a-z0-9_-]{16,})(?=[a-z0-9_-]*[a-z])(?=[a-z0-9_-]*[0-9])[a-z0-9_-]{16,}|"
    r"[a-z0-9_+=-]{26,}|[a-f0-9]{12,}|(?:\d[\s.()_-]*){7,}|"
    r"[$¥￥€£]\s*\d|\d+(?:[.,]\d+)?\s*(?:元|块钱|美元|英镑|日元|rmb|usd)|"
    r"(?:^|[^A-Za-z])(?:uid|uuid|id|token|key|密文|工号|序号)\s*[:=#]?\s*[a-z0-9_-]{4,}"
)
_NO_TITLE = _rx(
    r"^(?:newchat\d*|untitled\d*|newthread\d*|chat\d*|"
    r"新对话\d*|新聊天\d*|未命名.{0,4}|临时对话|测试\d*|test\d*|"
    r"你好|您好|好的|谢谢|继续|可以|知道了|收到|行吧|明白|没问题|ok|hello|hi|\d+)$|"
    r"自动化测试|自动化任务|定时任务|后台任务|心跳任务|"
    r"自动化回归|每日自动|定时检查|automationtest|heartbeat|smoketest|回放自检"
)
_MEANINGLESS = _rx(r"^(?:ok|好的?|行|是的|收到|嗯+|谢谢|多谢|明白了?|知道了?|好嘞|没问题|继续|可以|yes|hi|hello|\d+)$")


def _allowed(value, limit):
    if not isinstance(value, str) or not value or len(value) > limit:
        return ""
    if any(ch not in "\r\n\t" and unicodedata.category(ch).startswith("C") for ch in value):
        return ""
    # Test normalized and compact forms; return the original punctuation.
    s = unicodedata.normalize("NFKC", value).strip()
    if not s or len(s) > limit or len(s.splitlines()) > 6:
        return ""
    if not re.search(r"[A-Za-z\u3400-\u9fff]", s):
        return ""
    compact = re.sub(r"[\W_]", "", s)
    if (_HOLD.search(compact) or _PERSONAL.search(compact) or _INJECTION.search(compact)
            or _MEANINGLESS.fullmatch(compact) or _ENGLISH.search(s)
            or _IDENTIFIERS.search(s) or _COPY.search(s) or _NO_TITLE.search(compact)):
        return ""
    # Fail closed on links and file paths, including bare owner/repo strings.
    if "/" in s:
        return ""
    return " ".join(value.split())


def allowed_title(s: str) -> bool:
    """Run before loading text for a thread."""
    text = _allowed(s, 180)
    return bool(text and len(re.sub(r"[\W_]", "", text)) >= 2)


def clean(s: str) -> str:
    """Return one compact line, or empty for the entire item."""
    return _allowed(s, 1200)


def safe_summary(s: str) -> bool:
    """Validate each free-form model field before persistence or recall."""
    return bool(isinstance(s, str) and s == s.strip() and "\n" not in s
                and "\r" not in s and "\t" not in s and _allowed(s, 480))
