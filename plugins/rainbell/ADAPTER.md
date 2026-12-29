# Codex 单会话离线适配器

只使用虚构材料。不要导出或提交真实会话。先用 [虚构样例](sample-codex.json) 检查流程。适配器只接收内存中的 JSON 对象，不搜索会话目录，不启动服务器，不读写 Codex 设置，也不打印内容。原始快照本身仍含明文，请留在本机私有目录。

`userMessage` 只能表明消息在协议中的类型。粘贴的引用、代写内容、程序提交的提示和真实本人输入都可能属于该类型。**所有提取结果都应标为来源未核实**，请在采纳前核对原文及适用范围。仅凭文件也无法证明导出未被删改，或同一份请求、响应和元数据确实来自一次采集。

## 输入选择

每次仅提供一份 UTF-8 JSON，使用下列一种格式。适配器不接受 Codex 内部的 rollout JSONL。实验工具另有自行定义的 JSONL 格式，两者不能混用。

1. **旧版单次读取**。使用 `thread/read` 在 `includeTurns=true` 时的完整结果，与样例一致。可以保留成功响应的 `id` 和 `result` 外层。仅支持 `historyMode=legacy` 或该字段缺省的旧记录。
2. **单页完整历史**。把三部分模拟数据按下表组合为一个对象。这个组合是本地输入约定。其内部各部分沿用官方字段。多页会话不在支持范围内，不要删掉游标或截取最后一页。

| 本地字段 | 模拟的内容 | 约束 |
| --- | --- | --- |
| `thread` | 同一主会话的 `thread/read` 结果中的 `thread` 对象 | 只含元数据，`turns` 为空数组 |
| `request` | 原始 `thread/turns/list` 请求，包含 `method`、`id`、`params` | `threadId` 匹配，`cursor` 为空值或缺省，显式指定 `itemsView="full"` |
| `response` | 上述请求的成功响应，包含 `id`、`result` | 请求编号相同，`result.data` 非空，`result.nextCursor` 显式为 `null` |

单独的 `data` 页没有起始游标和主会话来源，所以会被拒绝。`backwardsCursor` 是反向读取时使用的定位信息，允许有值。按请求的 `sortDirection` 恢复从早到晚的顺序，缺省按倒序响应处理。参见 [Codex App Server 的历史读取说明](https://learn.chatgpt.com/docs/app-server#list-thread-turns) 和 [OpenAI 的协议实现](https://github.com/openai/codex/blob/main/codex-rs/app-server-protocol/src/protocol/v2/thread.rs)。

## 过滤与标识

- 要求 `sessionId` 与 `id` 相同、持久化主会话、来源为 `cli`、`vscode` 或 `appServer`，运行状态为 `idle` 或 `notLoaded`。这里的状态表示会话是否已在服务端加载。轮次自身的 `itemsView` 必须明确是 `full`。
- 若存在子代理或分叉标记、未完成轮次、摘要、空历史、明确截断、缺失标识或重复的用户条目标识，整份拒绝。遇到不支持的旧字段或新增扩展时也可能拒绝。请保留原样，不要猜填。
- 仅读取顶层 `userMessage.content` 的 `text` 块，多块按原顺序用换行合为同一条。忽略助手、工具、开发者、图片、提及和技能等内容。跳过审查轮次、带扩展归属标记的用户消息及部分已知机器上下文。文字标记过滤可能误排，不能识别所有伪装或引用。
- `iter_messages(payload)` 先完成整份校验，再返回 `(id, text)` 的迭代器。错误为固定文案的 `ValueError`。标识取会话、轮次和条目三个 ID 的 JSON 数组，经 SHA-256 取前 32 个十六进制字符并加 `m_` 前缀。正文和顺序不参与计算。相同三元组得到相同标识，导出端若重建或重用 ID，离线文件无法保证跨次身份。该标识可关联同一条记录，请勿当作匿名化证明。

## 本地验证

在本目录运行 `python3 -B -m unittest test_adapter`。只使用虚构数据，预期样例中两条用户输入分别保留，助手回复排除。

开发时在空白的临时 `CODEX_HOME` 中，用 `codex-cli 0.180.0-alpha.5.1` 的 `codex app-server generate-json-schema --out <临时目录>` 导出协议。样例按本机 `v2/ThreadReadResponse.json` 校验通过，转换成单页的虚构请求参数和结果也分别通过 `ThreadTurnsListParams.json`、`ThreadTurnsListResponse.json` 的断言。未连接真实会话。

本机 schema 允许省略部分字段，其中轮次返回的 `itemsView` 标有默认值 `full`，列表请求省略该参数时[官方说明](https://learn.chatgpt.com/docs/app-server#list-thread-turns)的默认视图是 `summary`。适配器要求两处显式写明完整视图，且分页结果必须显式带空的 `nextCursor`。对分页会话，官方已弃用 `thread/read` 直接载入全部历史的用法。本工具只校验上述有限输入条件，未实现完整协议验证器。
