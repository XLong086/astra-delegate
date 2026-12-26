# Contributing · 参与项目

欢迎贡献一个**虚构的反例**。例如，同一位策展人在收藏版和指路版上有不同的优先级，一次临时换馆又改变了当天的决定。告诉我们在哪一步作错了选择，或哪件事本应留给本人。

## A useful report

1. Use an invented role, a fresh project and a small, invented task. State the host and tool versions.
2. Give the conditions, the current request, the expected action and the observed action. Mention what should remain undecided.
3. Share only a minimal reproduction with fictional data. Do not attach real conversations, artifacts, profiles, tool logs, local paths, account details, keys or vault files. Replace screenshots with a fresh reproduction when possible.
4. Keep examples independently authored and safe to redistribute under the [MIT license](LICENSE).

For a change to the rule engine, add a failing case first. Keep portable cards backward compatible or document an explicit migration. Avoid introducing telemetry, automatic activation or new runtime dependencies.

```sh
python3 -I -B -m unittest discover -s tests -v
```

For changes to `start.html`, check both a narrow and a wide screen offline. Make two opposing choices, download only one and open that file again. The imported card must be unchecked. Test instructions are in [validation](docs/validation.md).

提交之前逐个查看暂存文件与提交身份。只在新的临时目录里生成测试材料。不要提交个人判断卡、私有记录、截图身份、环境变量、系统路径或真实联系方式。涉及可能泄露私密信息的缺陷，请勿把原始内容贴到公开讨论中。可以先提交一条只描述受影响功能的通用问题。
