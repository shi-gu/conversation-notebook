# 对话手记

把值得重读的对话按问题整理成篇。读到一处疑问，可以沿着关联跳到另一篇，再回到刚才读到的位置。整理时可以改写阅读稿，随时对照当时的原话。

手记保存在本机。手动录入、阅读和搜索不需要账号、云服务或模型 API。

## 从源码启动

在装有 Git 和 Python 3.10 或更高版本的 Windows 电脑上，打开 PowerShell：

```powershell
git clone https://github.com/shi-gu/conversation-notebook.git
cd conversation-notebook
python -m pip install -r requirements.txt
python -B server.py
```

浏览器会打开 [本机阅读页](http://127.0.0.1:48731/)。如果不使用 Git，也可以从 **Code → Download ZIP** 下载并解压，在解压后的项目根目录运行最后两条命令。

第一次使用时，点击「新建」，用你以后会搜索的问题做标题。选择「我」或「助手」，粘贴原话，用「添加一条」继续录入，最后按 **Ctrl+S** 保存。按 **Ctrl+K** 可以搜索标题和正文。

关闭浏览器不会停止服务。保存草稿后，在「使用说明」中选择「退出本机服务」，或在启动服务的终端按 **Ctrl+C**。

## 阅读和整理

- **找回上下文**：从右侧目录跳到某次提问、回复小节或关联对话。批注会把选中的原文和追问放在一起。
- **保留原话**：编辑阅读稿、回看历史版本，或恢复误删的对话。支持 Markdown、代码、表格和离线数学公式。
- **多设备阅读**：Windows 电脑可以在局域网内与 Android 手机、平板配对。各设备可以离线阅读，重新连上电脑后再同步。

## 其他入口

源码仓库不包含预编译的 EXE、APK 或个人手记。仅使用网页版时不需要构建其他客户端。

| 入口 | 说明 |
| --- | --- |
| [Windows 桌面端](desktop/build.ps1) | 需要 Windows x64、.NET Framework、WebView2 运行时和可调用的 `pythonw.exe`。构建后可运行根目录的「对话手记.exe」。 |
| [Android 端](android/使用说明.md) | 支持 Android 8.0 及以上。自行构建前请查看[构建脚本](android/build.ps1)中的 JDK、Android SDK 和依赖缓存要求。 |
| [Codex 录入工具](codex/conversation-notebook/SKILL.md) | 可选。用于将指定的本机对话片段录入手记，与手动录入共用同一份资料。 |

## 数据与备份

正文默认保存在项目目录下的 `notes/`，旧稿和回收站分别在 `history/`、`trash/`。这些目录已被 Git 忽略，**更新或克隆源码不能替代笔记备份**。请先保存草稿并退出服务，再单独备份数据目录。

笔记是未加密的本地文件。隐藏或编辑发言仍会保留原话；配对设备也会收到原话和隐藏发言。只与自己信任的设备配对，分享代码时不要直接打包正在使用的目录。

更多操作见[使用说明](使用说明.md)。在项目根目录运行 `python -B -m unittest discover` 可执行 Python 测试。
