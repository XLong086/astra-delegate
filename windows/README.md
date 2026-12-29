# 雨铃 · Windows 项目浮台

[下载 Windows 便携版 ZIP](https://github.com/XLong086/rainbell/releases/download/v0.2.0-alpha.2/Rainbell-Windows-0.2.0-alpha.2.zip) · [发行说明与校验值](https://github.com/XLong086/rainbell/releases/tag/v0.2.0-alpha.2) · [macOS 版](../macos/README.md) · [项目首页](../README.md)

解压 ZIP，双击 **Rainbell.exe**。浮台出现在屏幕顶部，默认以编号显示两项长期项目和两件一次任务。拖动顶部空白处可以移动它。点击「收起」或在浮台内按 Esc，就只显示数量。

<img src="compact.png" width="300" alt="收起后只显示项目和任务数量，可展开或关闭">

## 试试两种完成方式

点「显示详情」，然后给「海岸图鉴」点一次「完成一轮」。上次进展会变成「核对潮间带条目」，下一步变成「复查地图标记」，项目总数不变。点「暂停」会保留进度，恢复后可以继续。

<img src="projects.png" width="478" alt="长期项目完成一轮后保留上次进展和新的下一步">

切到「一次任务」。完成「校对邀请函」，它就从列表退出。把「挑选封面图」转为长期，浮台会回到项目列表，保留原来的下一步。

<img src="tasks.png" width="478" alt="一次任务可以直接完成，也可以转为长期项目">

「匿名显示」隐藏名称和步骤。「收起」保留当前显示设置，展开后会恢复原样。点 × 或按 Alt+F4 退出。下次启动重回初始状态。

**本版只演示交互。** 四个例子都是虚构的，步骤按固定顺序循环，状态仅保留在内存中。浮台不读取聊天、不联网、不调用模型、不连接插件数据库，也不安装服务或设置开机启动。退出后可直接删除解压目录。

## 运行环境与校验

目标环境为 Windows 10 / 11，需有 [.NET Framework 4.8 或更高版本](https://learn.microsoft.com/dotnet/framework/install/versions-and-dependencies)及中文显示字体。已在 Windows 11 x64、.NET Framework 4.8.1 上编译并自动验证窗口与控件。Windows 10、触屏和多显示器拖动尚未实测。

便携程序**未做数字签名**，Windows 可能提示发布者未知。请从上方发行页下载，在下载目录用 PowerShell 核对 ZIP 的 SHA-256。若校验值不一致，请勿运行。若设备策略阻止运行，请遵循设备策略。

~~~powershell
Get-FileHash .\Rainbell-Windows-0.2.0-alpha.2.zip -Algorithm SHA256
~~~

~~~text
97eea12b8a7feda34e6313424b062f4f23f195dc5e7a3bfff760c54552a5136d
~~~

## 从源码构建

下载对应标签的源码并解压。在 `windows` 目录打开命令提示符，运行以下命令。脚本调用 .NET Framework 附带的 C# 编译器和 WPF 组件，无需 NuGet 或额外模型。

~~~bat
build.cmd
build\Rainbell.exe
~~~

[构建脚本](build.cmd)会在 `build` 目录生成[图标](MakeIcon.cs)与程序并运行自检。看到 `PASS` 后再启动。单独复查可以在命令提示符运行以下命令，返回码 0 表示通过。

~~~bat
start "" /wait build\Rainbell.exe --self-test
echo %ERRORLEVEL%
~~~

[状态逻辑](Board.cs)与[窗口控件](Island.cs)分别测试。[控件测试](Checks.cs)实际创建窗口，触发按钮并检查标签、项目数量、暂停与恢复、任务转入、列表清空和重开重置。如需重建上面的图片，指定一个已存在的空目录作为 `--self-test` 的第二个参数。程序仅渲染浮台自身，写入 `projects.png`、`tasks.png`、`compact.png`，会覆盖同名文件。
