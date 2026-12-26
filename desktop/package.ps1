# Reuse only the known clean launcher/runtime distribution, never a live library.
param([string]$Destination)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem
$root=Split-Path $PSScriptRoot -Parent
$parent=Split-Path $root -Parent
# The pinned clean archive supplies the launcher and runtime, never personal data.
$base=Join-Path $parent '对话手记-Windows-x64-多设备同步版-1.3.4.zip'
$manifest=[xml][IO.File]::ReadAllText("$root/android/AndroidManifest.xml")
$version=$manifest.manifest.versionName
if($version -notmatch '^\d+\.\d+(\.\d+)?$'){throw 'Missing release version.'}
if(!$Destination){$Destination=Join-Path $parent "对话手记-Windows-x64-多设备同步版-$version.zip"}
if(Test-Path -LiteralPath $Destination){throw 'Choose an unused release path.'}
if((Get-FileHash -LiteralPath $base).Hash -ne '2C4FDBF22C5DDD77853A250BBE901FE2410CF0C991324AADD0DC7558051F55BD'){throw 'Expected clean 1.3.4 runtime ZIP.'}
$work=Join-Path $env:TEMP ('NotebookQR-'+[guid]::NewGuid().ToString('N'))
[IO.Compression.ZipFile]::ExtractToDirectory($base,$work)
$dist=Join-Path $work '对话手记'
$app=Join-Path $dist 'app'
Copy-Item -LiteralPath "$root/mobile_sync.py","$root/formatting.py" -Destination $app
Copy-Item -LiteralPath "$root/web/katex" -Destination "$app/web/katex" -Recurse
Copy-Item -LiteralPath "$root/web/index.html","$root/web/style.css","$root/web/qrcode.js" -Destination "$app/web"
Copy-Item -LiteralPath "$PSScriptRoot/QR-LICENSE.txt" -Destination "$app/licenses"
$utf8=[Text.UTF8Encoding]::new($false)
$js=[IO.File]::ReadAllText("$root/web/app.js")
$js=$js -replace "(?m)^const order=\[.+\];\r?\n",'' -replace 'order\.indexOf\(a\.id\)-order\.indexOf\(b\.id\)\|\|',''
$js=$js.Replace('在 Codex 中讨论后说「记一下笔记」。','先双击手记目录中的 Install-Codex.cmd，重启 Codex 并开新会话。讨论后说「记一下笔记」。')
if($js.Contains('order.indexOf(') -or !$js.Contains('Install-Codex.cmd')){throw 'Portable setup help missing or personal order still present'}
[IO.File]::WriteAllText("$app/web/app.js",$js,$utf8)
$skill=Join-Path $app 'codex/conversation-notebook'
New-Item -ItemType Directory -Path "$skill/agents","$skill/scripts" -Force | Out-Null
Copy-Item -LiteralPath "$root/codex/conversation-notebook/SKILL.md" -Destination "$skill/SKILL.md"
Copy-Item -LiteralPath "$root/codex/conversation-notebook/agents/openai.yaml" -Destination "$skill/agents/openai.yaml"
Copy-Item -LiteralPath "$root/codex/conversation-notebook/scripts/notebook.py" -Destination "$skill/scripts/notebook.py"
Copy-Item -LiteralPath "$PSScriptRoot/install_codex.py" -Destination $app
$setup=[IO.File]::ReadAllText("$PSScriptRoot/install-codex.cmd") -replace '\r?\n',"`r`n"
[IO.File]::WriteAllText("$dist/Install-Codex.cmd",$setup,[Text.Encoding]::ASCII)
$server=[IO.File]::ReadAllText("$root/server.py")
$server=$server.Replace('PORT = 48731',"PORT = 48732" + [Environment]::NewLine + 'APP_DIR = Path(__file__).resolve().parent')
$server=$server.Replace('self.server.root / "web"', 'APP_DIR / "web"').Replace('default=Path(__file__).resolve().parent','default=APP_DIR.parent')
if(!$server.Contains('default=APP_DIR.parent') -or !$server.Contains('APP_DIR / "web"')){throw 'Portable path mismatch'}
[IO.File]::WriteAllText("$app/server.py",$server,$utf8)
$guide=[IO.File]::ReadAllText("$dist/使用说明.txt") -replace '\r+\n',"`r`n"
$guide=$guide -replace 'APK \d+\.\d+(\.\d+)?（另行提供）',"APK $version（另行提供）"
if($guide.Contains('开始配对') -or $guide.Contains('只配对一台') -or !$guide.Contains('扫码重连') -or !$guide.Contains('Claude 暖白')){throw 'Obsolete guide'}
$capture=@'
让 Codex 记笔记（可选）

1. 完整解压后，双击手记目录中的 Install-Codex.cmd。它会给当前 Windows 用户安装 conversation-notebook，绑定这份手记。无需另装 Python。已有自行安装的同名技能时会停止，不会覆盖。
2. 重启 Codex，打开新会话。讨论后说「记一下笔记」。也可明确指定「$conversation-notebook 把刚才的讨论记下来」。需要保存其他会话时请指明原会话 ID。
3. 默认保存讨论原话，略过派工和执行进度。保存后按回读结果核对篇名。客户端需支持本地 Codex 技能，并能读取对应会话的本地记录。普通 ChatGPT 网页无法直接写本机手记。
4. 移动手记后在新目录重新运行 Install-Codex.cmd。卸载此功能时，仅移除安装提示中列出的 conversation-notebook 文件夹，笔记仍保留在手记目录中。

'@
$guide=$guide.Replace('外观与退出','数学公式'+[Environment]::NewLine+'阅读与草稿预览支持离线公式。行内用 \(x^2\) 或 $x^2$，独立公式用 \[\frac{a}{b}\] 或 $$…$$。长公式可以左右滚动，原文保留 LaTeX。'+[Environment]::NewLine+[Environment]::NewLine+$capture+[Environment]::NewLine+'外观与退出')
$guide=$guide.Replace('4. 手动添加：','电脑换网后先刷新二维码。手机提供热点且扫码没反应时，保持手机手记在前台，在电脑点「通过手机热点连接」。两端需升级至 1.3.5 或更高版本，仍须核对数字。'+[Environment]::NewLine+'4. 手动添加：')
$guide=$guide.Replace('从旧版迁移','从 1.3.4 或 1.3.5 升级时，先保存草稿并退出本机服务，备份整个旧目录。将新版的 app 文件夹、Install-Codex.cmd 和使用说明.txt 复制到原目录，合并并替换相应程序文件。保留原目录位置和 notes、history、trash，重新打开原来的程序即可保留配对。'+[Environment]::NewLine+[Environment]::NewLine+'从其他目录迁移')
if(!$guide.Contains('Install-Codex.cmd') -or !$guide.Contains('通过手机热点连接')){throw 'Missing new setup steps'}
[IO.File]::WriteAllText("$dist/使用说明.txt",$guide,$utf8)
[IO.Compression.ZipFile]::CreateFromDirectory($dist,$Destination,[IO.Compression.CompressionLevel]::Optimal,$true)
Get-Item -LiteralPath $Destination | Select-Object FullName,Length
"Stage: $dist"
