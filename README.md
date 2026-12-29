# 雨铃 · Rainbell

**记得你的习惯，也听得懂「只改这一次」。**

[离线体验](preview.html) · [本机插件](plugins/rainbell/README.md) · [Windows 浮台](windows/README.md) · [Mac 浮台](macos/README.md) · [120 段测评](benchmarks/README.md) · [English](#english)

> 「平时手机首页先播动画。这次素材没到，先用一张封面救急。」

今天用封面，下次仍然用动画。雨铃把你确认过的长期选择、临时例外和这次想自己决定的事分开。你可以暂停学习，仍然查阅已确认的习惯。也可以完全自己做，不让代理人介入。

## 试试 0.2.0-alpha.2

**Windows 项目浮台**　[下载便携版 ZIP](https://github.com/XLong086/rainbell/releases/download/v0.2.0-alpha.2/Rainbell-Windows-0.2.0-alpha.2.zip)，解压后双击 `Rainbell.exe`。预览版未签名，使用虚构示例，退出重置。[查看截图、校验值和源码](windows/README.md)。本次新增 Windows 浮台，插件与离线体验沿用 alpha.1。

<img src="windows/compact.png" width="300" alt="Windows 版收起后仅显示长期项目和一次任务的数量">

**离线体验**　点 **Code → Download ZIP**，解压后先双击 **preview.html**。选一个虚构案例，开启学习，确认一条习惯。关掉学习，切到「合伙人」，看看建议和习惯是否一致。最后试试改口、遗忘和重新导入。网页在本地回放预先生成的结果，不保存输入，不调用模型。

| 想试什么 | 从仓库根目录开始 |
| --- | --- |
| 用真正的临时 SQLite 库走一遍审核流程 | 运行 `python3 -I -B plugins/rainbell/try_lab.py`，按提示输入数字。退出后自动清理 |
| 在隔离环境中让 Codex 发现插件 | 阅读[插件装载步骤](plugins/rainbell/README.md)。默认不主动调用 |
| 区分长期项目与一次任务 | 试用 [Windows 浮台](windows/README.md) 或编译 [Mac 浮台](macos/README.md)。完成一轮，项目保留。完成一次任务，它从活跃区退出 |
| 复核同题结果 | 运行 `python3 -I -B benchmarks/score.py`，无需模型和账号 |

**实验边界**　请只用虚构材料。插件用规则从单份指定的离线快照中找候选，按项目确认、暂停或遗忘。只支持讲义、预告与网站首页三个示例主题。本地数据库为明文。插件不会扫描聊天历史、常驻后台、代发消息或自动安装模型。原生浮台独立运行，尚未与数据库同步。

### 为什么保留用户确认

在同一批 120 段合成短对话中，按最终选择完全一致计分，规则答对 59 段，Qwen3-VL 4B 答对 109 段，Codex 本轮答对 120 段。题目和可选答案都有限制。该结果来自单独的提取实验，不能推断真实长期准确率。当前插件没有接入在线提取。参见[原题、判据与离线复算](benchmarks/README.md)。

## 继续使用 Astra Delegate 0.1

雨铃延续原项目。已安装的技能沿用 `astra-delegate` 和 `astra-cards/1` 格式，无需改名或迁移。下面的安装器和 `start.html` 属于 0.1 版，和上面的新插件分开使用。

[English quick start](docs/english.md) · [离线练习室](start.html) · [从零开始](docs/start.md) · [隐私与删除](docs/privacy.md) · [验证记录](docs/validation.md)

同一张展览邀请页，给熟客留念时，你想把作品放在第一屏。给第一次来的人，要先让他们找到地址。今天场馆临时变了，你让助手先讲新地点，封面仍想自己挑。

Astra Delegate 会把这个决定拆开。**原有习惯**保留，**这次的稿子**突出换馆，**选图**留给你。下次做收藏版，不会因为今天改过一次，就永远把地址排在前面。

![离线练习室。选择留念和我来拍板，两张邀请页同时保留。](docs/studio.png)

## 先拿一件小事试试

**不用账号就能做一张卡。** 在 GitHub 点击绿色 **Code → Download ZIP**，解压后双击 `start.html`。切换展览、编辑或产品案例，试试“我来拍板”。也可以直接进入“做判断卡”，把一个真实决定改写成不含身份的短句。

- 写下什么情况下你通常怎样选。换掉一个条件，看看要不要做第二张卡。
- 勾选想带走的内容，复制进对话，或下载一份 JSON。文件内容由你自己检查与保管。
- 页面不调用模型，也不自动保存。关掉或刷新前记得导出。GitHub 文件页只展示源码，需要下载到本地打开。

**已在用编程助手？** 安装后可以直接说出委托，不用先建人物档案。

> 用 $astra-delegate 帮我做一版书展预告。我给订户写消息时习惯先说变化，最后一句用“岸上见。”这次活动改到西楼二层，周六十点，下雨照常。请顺手写一行给印厂的制作要求，30 张双面彩印。封面由我挑。只给草稿，先别记住。

预期是两份能用的文字。订户收到的口吻和印厂需要的信息分别处理。预告保留约定的结尾，制作说明不加这句话。两份都不自动发出。

## 安装 Skill

从解压后的根目录运行，选择自己的宿主。将下面的路径换成一个已存在的工作目录。建议先用空白项目体验，项目内的技能目录只放公共程序。

```sh
python3 -I -B install.py codex --project "/path/to/project"
# 或
python3 -I -B install.py claude --project "/path/to/project"
```

安装器使用 Python 3.9+ 标准库。只复制列明的技能文件，不下载依赖，不覆盖不同版本。加 `--dry-run` 可预检。也可手动复制整个 [技能目录](skills/astra-delegate)。

| 宿主 | 项目内位置 | 开启新的会话 |
|---|---|---|
| Codex | `.agents/skills/astra-delegate/` | 输入 `$astra-delegate` 再写任务 |
| Claude Code | `.claude/skills/astra-delegate/` | 输入 `/astra-delegate` 再写任务 |
| 普通聊天工具 | 无需安装 | 用离线页面复制自己选中的参考文字，明确本次任务 |

Codex 已做虚构工作实测。Claude Code 已验证安装和技能发现，尚未测试其模型回答。也可直接阅读 [英文安装与更新说明](docs/english.md)。

## 从第一次交办到下一次复用

| 你可以直接说 | 助手应该做什么 |
|---|---|
| “先帮我做完，告诉我值得记住的一条。” | 交可用草稿，提炼一条带条件的候选，不自动存档 |
| “只看我选的这段材料，分清我的决定和别人的意见。” | 找本人实际决定、理由与反例，推测单独标明 |
| “以后这个栏目都这样，其他项目别照搬。” | 在你指定的本地档案中按项目保存，无法写入时明确说明 |
| “我通常会怎么选？这次有没有更好的办法？” | 分开给出惯常选择和当前建议，缺证据就说不知道 |
| “封面我挑，剩下的交给你到能用为止。” | 推进独立部分，核对实际成果，保留最终选图 |
| “这条暂停。把另外两条带去新项目。” | 停用指定记录，只导出选中判断。导入不继承权限 |

## 本地工具

```sh
# 六个虚构情境，不建档
python3 -I -B skills/astra-delegate/scripts/astra.py demo

# 用历史时点之前的信息回放，再比较包含维护成本的实际用时
python3 -I -B skills/astra-delegate/scripts/astra.py replay < examples/replay.json
python3 -I -B skills/astra-delegate/scripts/astra.py compare < examples/compare.json

# 运行离线测试
python3 -I -B -m unittest discover -s tests
```

[判断卡与档案命令](skills/astra-delegate/references/commands.md) · [盲测方法](skills/astra-delegate/references/evaluation.md) · [案例判据](tests/field-guide.md)

本地工具做条件匹配、版本检查、选取导出和统计。自然语言提炼与写稿由你选择的助手完成。个人档案可选，持久化工具目前要求支持文件锁和用户权限的本地 POSIX 文件系统。缺少工具时可继续用本轮短卡。

## 使用边界

- **偏好不产生授权。** 选得准也无权替你付款、发信或公开内容。Skill 不能代替宿主权限隔离。
- **默认只在本次使用。** 只有明确要求保存时才建档。档案为明文，必须留在仓库、同步盘和共享目录之外。
- **先决定要交给模型什么。** 把原文交给云端助手，原文就会被该服务处理。可以只使用自己先改写的摘要。
- **目前为实验版本。** 虚构测试能帮助发现行为错误。长期是否节省时间，还需要比较实际任务和维护成本。

## English

**Rainbell** is the new name for Astra Delegate. Open **preview.html** locally for a guided demo in Chinese. The 0.2 alpha includes a project-scoped SQLite lab, an explicit Codex skill, standalone floating panels for [Windows](windows/README.md) and [macOS](macos/README.md) and a [replayable benchmark](benchmarks/README.md). For Windows, extract the [portable ZIP](https://github.com/XLong086/rainbell/releases/download/v0.2.0-alpha.2/Rainbell-Windows-0.2.0-alpha.2.zip) and launch `Rainbell.exe`. It is unsigned and uses fictional examples that reset on exit. Run `python3 -I -B plugins/rainbell/try_lab.py` on macOS with Python 3.9+ for the local trial. Use fictional inputs only. No model, login or background process is needed for the trial. Online extraction was evaluated separately. The older skill below still uses its original identifiers.

Astra Delegate is a portable Agent Skill for people who repeatedly make similar choices. Capture a decision with its conditions and exceptions, try it on a new task and keep final approvals with the person who owns them. The offline workshop runs in a browser. The optional local tools use Python's standard library. No account or API key is required for the workshop and the rule engine. Model use depends on your host.

[Quick start](docs/english.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)
