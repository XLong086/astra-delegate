# 雨铃 · Rainbell

让 Codex 在新对话里接着做上次的项目。你照常聊天，雨铃负责整理进度。

| 三个核心功能 | 你会看到什么 |
| --- | --- |
| **自动学习历史对话** | 首次授权后，雨铃检查本机可用的 Codex 主对话，包括归档。它从筛选后的文字中提取项目、选择和例外，在本机建立数据库。 |
| **跨对话持续学习** | 换个对话说“继续海岸图鉴”。当 Codex 调用接续技能，并且能唯一匹配到活跃项目时，雨铃会带回目标、上次进展和待核实事项。 |
| **自动识别和推进长期项目** | 雨铃把多次推进的项目和一次性任务分开。定时更新发现新进展后，它最多挑一件值得做的事，在你授权的范围内核对资料或准备本地草稿。 |

**[下载 macOS 安装包 · v0.3.0-alpha.3](https://github.com/XLong086/rainbell/releases/download/v0.3.0-alpha.3/Rainbell-Codex-macOS-0.3.0-alpha.3.zip)** · [安装与隐私说明](codex/README.md) · [查看源码](codex/plugins/rainbell-live) · [English](#english)

> 这是面向 macOS 版 Codex 的试用版。它使用你已登录的 Codex，会消耗模型额度，无需部署本地模型。Windows 目前提供[独立浮台演示](windows/README.md)。

![雨铃本机看板。虚构的海岸图鉴项目汇集四段对话，标出尚待核对的两处坐标。](docs/rainbell-board.png)

*上图来自虚构示例。看板保留长期项目，单次任务单独收纳。*

## 第一次使用

1. 准备好已用 ChatGPT 登录的 Codex 桌面端。需要本机插件、定时任务和 Python 3.9 或更高版本。
2. 完整解压安装包，双击 **安装雨铃.command**。安装器会尝试打开带授权草稿的新对话。没有自动打开时，可从 Codex 的雨铃插件页进入“设置”。
3. 阅读草稿，同意后按一次发送。Codex 会在 **雨铃 · 项目进展** 里完成首次整理，并建立每天北京时间 18 点运行的本机任务。请从首次简报确认研读范围、待处理量和任务状态。

之后照常工作即可。次日更新时，雨铃会检查新增和修改过的内容。没有变化会跳过额外提取，定时对话本身仍可能消耗额度。电脑休眠、离线或 Codex 未运行时，更新可能延后。

## 试着这样说

| 想做什么 | 在 Codex 里说 |
| --- | --- |
| 从另一段对话接续 | “继续海岸图鉴，上次校对到哪里了？” |
| 区分临时要求和长期选择 | “这次印刷版用黑白，后续仍按彩色准备。” |
| 参考同类经验 | “参考以往的排版方法，列出打印前值得检查的地方。” |
| 自己来做 | “这次不用雨铃。” |
| 查看、暂停或遗忘 | “打开雨铃项目看板。” “暂停雨铃学习和每日更新。” “忘记雨铃里的海岸图鉴。” |

## 哪些内容会被读取

- **本机检查。** 读取当前账号开启记忆的 Codex 桌面主对话。跳过工具执行记录、子代理和附件本体。含附件的请求可在本机分析文字，中断轮次不作为用户决定。
- **模型处理。** 项目提取会将筛选后的用户文字、标题、日期、必要的上文和项目索引交给已登录的 Codex。补充分析只发送固定词表里的流程标签。看板分别列出本机检查、模型覆盖和实际留存的对话数。
- **本机保存。** 摘要与索引明文保存在 `~/Library/Application Support/Rainbell`。看板的匿名显示只遮挡屏幕内容。请勿分享数据库、个人看板或真实聊天记录。自动过滤可能漏判，处理敏感资料前请评估是否适合启用。
- **行动范围。** 工作方法只作参考。历史中的同意不会延续成新授权。定时任务不得对外发送、发布、付费或修改正式文件。关闭学习时请同时核对本机任务已暂停，卸载前也请先暂停。

项目归并和下一步建议可能出错。插件依赖 Codex 桌面端的本机数据格式和可用工具，升级后可能需要适配。详见[使用、升级与卸载](codex/README.md)。

## 从源码安装或运行测试

源码安装请在仓库根目录执行 `zsh codex/安装雨铃.command`。只想验证逻辑时，在仓库根目录运行下列命令。测试使用临时数据库和模拟模型，无需真实聊天记录。

~~~sh
cd codex/plugins/rainbell-live/scripts
python3 -B -m unittest discover
~~~

## 旧版与独立演示

- [0.2 离线交互页](preview.html)和[SQLite 判断实验](plugins/rainbell/README.md)使用虚构样本。下载源码后可在浏览器打开交互页。
- [Windows 浮台](windows/README.md)和 [Mac 浮台](macos/README.md)均为独立原型，尚未连接新版的个人数据库。
- [120 段合成对话评测](benchmarks/README.md)可离线复算。评测范围限于给定样本，真实使用效果仍待验证。
- [Astra Delegate 0.1](docs/start.md) 保留原技能、判断卡及[命令说明](skills/astra-delegate/references/commands.md)。根目录的 `install.py` 只安装旧版技能。

## English

**Rainbell** is an experimental plugin for Codex on macOS. It learns from eligible local conversations, carries project context across chats, and identifies a small next step for ongoing projects. The daily check can review materials or draft locally within the permission you grant.

[Download for macOS](https://github.com/XLong086/rainbell/releases/download/v0.3.0-alpha.3/Rainbell-Codex-macOS-0.3.0-alpha.3.zip), extract the archive, and open `安装雨铃.command`. Review the consent draft before sending it. The interface and setup flow are in Chinese. The plugin uses your existing Codex login and model quota. Filtered text is processed by the model. Local summaries are stored in plaintext. The Windows and Mac floating panels remain separate demos.

[Contributing](CONTRIBUTING.md) · [MIT license](LICENSE) · [Releases](https://github.com/XLong086/rainbell/releases)
