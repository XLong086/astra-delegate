# 第一次使用

[回到首页](../README.md)

## 路线一　先体验，不安装

1. 在解压后的文件夹打开 `start.html`，选择“展览邀请”。在“留念”和“指路”之间切换，再改变一次“我来拍板”。
2. 勾选“临时换馆”。两张稿子都提醒新地址，原有偏好仍保留。切回“只给建议”，页面不再展示候选稿。
3. 点“以这条习惯为起点”，按实际情况改写。比如，工作为日常写稿，读者是熟客时用口语。点“这次会改”，增加另一种读者和语气。不要写姓名或实际工作记录。
4. 选择“暂存到本页”。只勾选想带走的卡。选择“复制文字”可放入已有助手，补充具体任务。若剪贴板不可用，手动复制文本框中的文字。
5. 也可下载 JSON。再打开页面，从“带走卡片”读入这个文件。新导入的卡没有勾选，复核内容后再用。复杂条件可保留、选择和移除，需要在源文件修改。

练习室只支持本机交互。刷新清空当前列表，不删除下载文件。页面不会主动访问网络。在现代浏览器打开下载文件，聊天软件内置的文件预览器可能不运行脚本。

## 路线二　用现有助手

安装前先看 [技能入口](../skills/astra-delegate/SKILL.md)。在项目目录安装后重新开启会话。若工具无法运行，手动把 `skills/astra-delegate` 整个目录复制到项目的 `.agents/skills/` 或 `.claude/skills/`，确保 `SKILL.md` 只嵌套在一层 `astra-delegate` 中。选择一个宿主即可。目录已有修改时先备份再升级。

若希望当前系统用户在所有项目中都能发现该技能，在解压后的项目根目录使用 `python3 -I -B install.py codex --user`，或把 codex 换成 claude。全局可发现不意味着同一偏好适用所有项目。卸载时只移走当初安装的 `astra-delegate` 子目录，另行管理独立档案。

### 让助手了解你

一次给一个具体的选择。可以从下面任意一种方式开始。

> 帮我认识自己的取舍。拿一个我最近做过的决定开始，最多追问一次，不要保存。

> 这是我主动挑选、去掉身份的几段记录。找出我真正作出的选择、一次例外和仍不确定的部分。只给两张候选卡，不写档。

> 先帮我完成草稿。你的建议和我过去的选择不一样时，给一个你认为更合适的方案，说清哪个条件变了。预算和发布我来定。

### 在新会话复用

不想留本地档案时，粘贴自己的短卡，再说本次任务和明确限制。长期使用则选择一个**仓库外**、未创建的新目录，父目录必须存在。取一个别名和一个简短项目代号。不要用真名、邮箱或单位名称。

> 在我指定的新目录创建个人档案，别名为 editor，项目代号 harbor。只记住这个项目的一条偏好。给订户的通知以“岸上见。”收尾，给其他人不套用。请核对保存结果。

下一次指明相同位置、别名和项目，或沿用本人已设置的私有约定。不要为方便把地址与档案写进公开项目。

> 继续用我指定的档案和 harbor 项目。按我的习惯写一条订户通知，周日更新，主题是夏天。给印厂补一行，12 页双面印。只要文字。

常用修改有三种。“只改这次”不更新档案。“以后改为……”创建新版本，旧版保留但失效。“忘记这条”按范围移除修订链与关联记录。

## 路线三　不用模型也能试本地工具

下面是完整的虚构练习，适合 macOS 或 Linux。进入**解压后的项目根目录**运行。所有演示数据写到新建的临时目录，不把真实资料写进命令。

```sh
tool=skills/astra-delegate/scripts/astra.py
v="$(mktemp -d)/practice"
python3 -I -B "$tool" init --vault "$v" --owner demo
python3 -I -B "$tool" preview <<'END'
{"project":"tide","domain":"invitation","axis":"opening","when":{"purpose":"留念"},"unless":[],"choice":"作品在前","source":"statement","evidence":"本人确认收藏版先放作品"}
END
python3 -I -B "$tool" propose --vault "$v" --owner demo --rev 0 <<'END'
{"project":"tide","domain":"invitation","axis":"opening","when":{"purpose":"留念"},"unless":[],"choice":"作品在前","source":"statement","evidence":"本人确认收藏版先放作品"}
END
python3 -I -B "$tool" approve --vault "$v" --owner demo --rev 1 <<'END'
{"id":"c2"}
END
python3 -I -B "$tool" decide --vault "$v" --owner demo <<'END'
{"project":"tide","domain":"invitation","axis":"opening","context":{"purpose":"留念"},"instruction":"先提醒换馆","mandate":"draft","reserved":true}
END
```

只在这个空白例子中用上述编号。真实操作使用回读得到的编号和版本。预期 prediction 为“作品在前”，recommendation 为“先提醒换馆”，outcome 为 reserved，authority 始终为 none。现在把下条命令的结果留给自己查看。

```sh
python3 -I -B "$tool" export --vault "$v" --owner demo <<'END'
{"ids":["c2"]}
END
```

导出中只有格式版本和所选判断。不会附带项目别名、依据或授权。练习结束后只清理这次的临时练习目录。真实使用请另外选择能够安全保存的私人目录。

更多说明见 [命令参考](../skills/astra-delegate/references/commands.md) 和 [测评](../skills/astra-delegate/references/evaluation.md)。
