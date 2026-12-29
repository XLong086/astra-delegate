# Rainbell 雨铃 · 本机判断实验

0.2.0-alpha.1，公开预览，仅供虚构样例使用。自备文件是否含有真实信息需要你自己核对。插件内没有模型、定时安装、联网客户端、后台常驻或项目执行工具。仅依赖 Python 3.9+ 标准库与本地 POSIX 文件权限。测试环境为 macOS。

## 两分钟试用

在本目录执行 `python3 -I -B try_lab.py`。按下列顺序输入数字，每次回车。所有读写都在一次性的临时目录中，正常退出即清理。

| 操作 | 应当看到 |
|---|---|
| 1、2 | 从虚构快照中提取学生稿习惯，亲自确认「删掉提示」 |
| 4 | 预先给定的独立建议为「保留提示」，与你确认过的选择分开展示 |
| 1、3 | 暂停学习后，仍可主动查到已经确认的习惯 |
| 1、5、3 | 重新开启学习。收到新的长期选择，确认前不代选 |
| 2、6 | 确认新版，随后忘记两版。重新导入相同样本后两条仍被拦截 |
| 0 | 退出演示，不改变当前 Codex 配置 |

另有 `python3 -I -B lab.py demo` 输出一段机器可读的演示。可用 `python3 -I -B studio.py /绝对路径/全新页面.html` 从 SQLite 重建离线网页。网页本身只回放这些分支，无存储、无用户数据入口。预写建议用于说明产品交互，不能证明模型能给出同等质量的建议。

## 程序员复跑

从解压后的插件目录运行。下列指令在新建临时目录里建立一个虚构的持久化库。指定目录的父目录必须存在且可信。根目录必须全新。请勿放进仓库、公共目录、同步盘或真实插件目录。

```sh
D="$(mktemp -d)"
V="$(cd "$D" && pwd -P)/lab"
rainbell_trial() { python3 -I -B lab.py --vault "$V" "$@"; }
rainbell_trial init
rainbell_trial new tide --format codex
rainbell_trial sample tide
rainbell_trial learn tide current
rainbell_trial list tide
ID="$(rainbell_trial list tide | python3 -c 'import json,sys; print(json.load(sys.stdin)["cards"][0]["id"])')"
rainbell_trial ask tide assist notice 订户
rainbell_trial review tide accept "$ID"
rainbell_trial ask tide assist notice 订户
rainbell_trial ask tide partner notice 订户 --before 先讲地点
rainbell_trial export tide "$ID"
rainbell_trial watch tide --cycles 2 --seconds 1
rainbell_trial learn tide off
rainbell_trial ask tide draft notice 订户
rainbell_trial review tide forget "$ID"
rainbell_trial ask tide assist notice 订户
```

完成后，仅需移除本次新建的虚构临时目录。不要把 ID 替换成私聊。测试没有费用、模型和登录依赖。

| 命令或状态 | 精确定义 |
|---|---|
| new | 每个项目只登记一个同名快照文件，默认不学习。代号限小写字母开头的 ASCII 标识符。 |
| sample | 只写入内附虚构文件。不会覆盖已存在的文件。 |
| learn … current | 明确同意本次读取当前快照和新变化，已跳过且未变化的条目仍不回填。启用时先同步一次。 |
| learn … new | 读取当前快照建立基线，跳过新出现或改动的内容。已失去依据的旧卡会撤回。今后只提取再有变化的条目。 |
| learn … off | 停止整理。已有确认记录仍可查询。若关闭前检测到来源变化，先暂停已生效的记录。 |
| sync、watch | 手动同步一次，或按次数定时执行。默认前台 3 次，间隔 60 秒。关闭学习后下一次检查退出，Ctrl+C 可停。没有注册系统服务。每次读取整份快照核对指纹，变化时逐条比对，仅新增或修改项重新提炼。 |
| list | 本地审核页的命令行形式。positions 是过滤后的消息序号，最多十个。所有来源默认 unverified，需要本人看过再接受。 |
| review … accept / hold / forget | 选定一条启用，或暂停一条，或移除这一条并禁止重导。同条件的其他可用或待审选项在确认时被替代。要遗忘多版，分别操作。 |
| ask … off | 即使库不存在也返回静默，连数据库都不打开。没有调用就没有插件注入。 |
| ask … assist / draft / partner | 只读给出条件匹配的习惯。草稿由宿主生成。合伙人要传入先前建议或 unknown，程序仅作比较，无法证明独立性。 |
| export | 单条、显式、已确认且无冲突才允许。输出适配 0.1.0 的 astra-cards/1，无项目、依据或权限。 |

输入约束见 [单会话适配器](ADAPTER.md) 和 [虚构 JSONL](sample.jsonl)。JSONL 行有 id、role、origin、text 四项，仅 user + direct 纳入识别。项目文件必须是 600 权限的普通文件，禁止符号链接和硬链接。上限 4 MiB、10000 条，JSONL 每行最多 64 KiB。Codex 形态只认身份线索明确的单页主会话快照，首次成功同步即绑定会话标识。没有实现自动采集。

## 插件与界限

包根目录 plugin.json + skills/rainbell-partner 供支持此格式的 Codex 使用。显式调用策略见 agents/openai.yaml。实验目录名为 rainbell，隔离环境的技能发现名为 rainbell:rainbell-partner。只在用户指定实验路径与项目时按需查询。没有默认钩子或 MCP 服务器。关闭学习与暂停参与在产品上独立。技能约定和 CLI 的权限标记不能替代宿主沙箱，无法撤回同一会话中宿主或模型已经看到的信息。审批和遗忘通过本地 CLI 进行。

SQLite 存储标准化选项、状态、来源位置、加盐指纹，不复制整段聊天。原始快照、明文数据库、命令历史、备份是不同的对象。项目名、上下文和选项仍可能暴露偏好。指纹用于本地匹配，不能当加密或匿名化承诺。遗忘是逻辑删除及同库同项目同规则抑制，不能覆盖同义改写成另一规则、删库重建、回滚旧备份、用户主动导出文件、其他插件或宿主记忆。库内记录不具有执行权限。当前权限检查只适合单人可信设备，不抵御同账户进程。仅用于虚构验收。

## 测试和来源

```sh
python3 -B -m unittest discover -v
python3 -I -B evaluate.py
```

第一次独立语料测试后，增加了否认与第三方转述的保护。evaluate.py 保留 literal、first_pass、classify 三个版本的结果。unseen.json 现为回归材料，禁止再宣称是新盲测。24 条开发题与 36 条独立编写的模拟题均不代表真人表现。

kit/ 原样复用本项目 MIT [0.1.0 的字段校验和决策器](../../skills/astra-delegate/scripts/kit)，保留原许可证和内部版本。其他参考项目仅供设计调研，未引入第三方运行时代码。

## 可选的 Codex 装载试验

在解压后的**仓库根目录**运行。需要已安装兼容的 Codex CLI。这个例子把装载目录放在单独的临时路径。运行完记下输出路径，仅在不需要时移走这个临时目录。不影响日常配置，不登录，也不提交任何对话。

~~~sh
(
  set -e
  MARKET="$(pwd -P)"
  T="$(mktemp -d)"
  export CODEX_HOME="$(cd "$T" && pwd -P)"
  export HOME="$CODEX_HOME"
  cd "$CODEX_HOME"
  codex plugin marketplace add "$MARKET" --json
  codex plugin add rainbell@rainbell-local --json
  printf '%s\n' "$CODEX_HOME"
)
~~~

本地装载只验证清单和入口。Python 试用无需 Codex。若要查看单独的模型对照，请从[合成题与复算脚本](../../benchmarks/README.md)开始。
