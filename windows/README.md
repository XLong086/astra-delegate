# 雨铃 · Windows 版

**[下载 Windows 安装包](https://github.com/XLong086/rainbell/releases/download/v0.3.0-alpha.5/Rainbell-Codex-Windows-0.3.0-alpha.5.zip)** · [发行说明与校验值](https://github.com/XLong086/rainbell/releases/tag/v0.3.0-alpha.5) · [插件与隐私](../codex/README.md) · [项目首页](../README.md)

雨铃在 Codex 中学习历史对话、接续跨对话的项目进度，定期为长期项目选出可以做的一件事。桌面浮台让你随时查看长期项目和一次性任务。

## 安装与使用

1. 使用 Windows 11、Microsoft Store 版 Codex 和 Python 3.9 或更新版本。需用 ChatGPT 登录，桌面端须支持本机插件与定时任务。请用本机终端的 `python -V` 或 `py -3 -V` 核对 Python 版本。
2. 完整解压发行包，双击 **Install.cmd**。首次安装可分别选择历史学习、全局规则接入，也可都跳过。全局接入默认关闭，选中后确认即备份并写入规则。历史学习要在 Codex 新对话中阅读授权草稿并亲自发送才开始。未弹出时，从插件页点「设置」。
3. 如已授权学习，在「雨铃 · 项目进展」确认首次整理和每天北京时间 18 点的本机更新已建立。更新依赖本机 Codex 和网络。项目提取会将筛选后的文字交给当前已登录的 Codex，消耗模型额度。
4. 双击 **Rainbell.exe** 打开可选浮台。默认匿名，点「显示详情」可查看项目名、日期、关联对话数和下一步。点击「一次任务」切换列表，按 Esc 收起。数据变动或收起后会重新隐藏详情。

<img src="live.png" width="440" alt="雨铃浮台的长期项目列表，显示进行中和已暂停的项目">

*图为程序用虚构测试数据渲染的详情页。*

浮台每 5 秒刷新本机摘要，两类各显示最近 100 项。它不会调用模型或直接读取对话，也不会把操作写回数据库。暂停、遗忘和接续请在 Codex 里提出。关闭浮台不会停掉每日任务，卸载前请先在 Codex 移除雨铃全局规则并暂停学习和计划。摘要、看板和索引明文保存在 `%LOCALAPPDATA%\Rainbell`。不要将这些文件分享给他人。

## 运行环境与校验

已在 Windows 11 x64 和 .NET Framework 4.8.1 上测试。程序未签名。请核对下载来源与发行页 SHA-256，遵循设备安全策略。无需自行部署模型或提供 API 密钥。

~~~powershell
Get-FileHash .\Rainbell-Codex-Windows-0.3.0-alpha.5.zip -Algorithm SHA256
~~~

仅想预览界面，可从终端运行 `.\Rainbell.exe --demo`。该模式只用虚构项目演示暂停、完成及任务转入，退出后重置。正常启动不会在没有个人数据时展示示例。

## 从源码构建

从源码安装请在仓库根目录运行 `codex\Install.cmd`。编译浮台请在 `windows` 目录的命令提示符运行下列命令。脚本使用本机 .NET Framework 4.8 的 C# 编译器及 WPF，自动运行控件和状态测试。

~~~bat
build.cmd
build\Rainbell.exe
~~~

[自检](Checks.cs)使用虚构数据。可运行 `start "" /wait build\Rainbell.exe --self-test`，返回 0 表示通过。可追加一个空目录路径保存程序自行渲染的窗口图片。请避免覆盖同名文件。
