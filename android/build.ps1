param([string]$Cache=(Join-Path $env:LOCALAPPDATA 'ConversationNotebook/AndroidBuild'))
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.Security
$root=Split-Path $PSScriptRoot -Parent
$tools=Join-Path $Cache 'tools/android-15'
$platform=Join-Path $Cache 'platform/android-35/android.jar'
$jdk=Join-Path $env:JAVA_HOME 'bin'
$src=Join-Path $PSScriptRoot 'src'
$web=Join-Path $root 'web'
$work=Join-Path $Cache ('apk-'+[guid]::NewGuid().ToString('N'))
$assets=Join-Path $work 'assets'
$release=Join-Path $PSScriptRoot 'release'
$zxing=Join-Path $Cache 'zxing-core-3.5.3.jar'
if((Get-FileHash -LiteralPath $zxing -Algorithm SHA256).Hash -ne '8D8064C1636FDAEF7189DD9055C7D59950A8940A12F2293956446EC3C109FD82'){throw 'ZXing core integrity error'}
$sign=Join-Path $env:LOCALAPPDATA 'ConversationNotebook/Signing'
New-Item -ItemType Directory -Path $work,$assets,"$work/classes","$work/dex",$release,$sign -Force | Out-Null
function RunChecked([string]$tool){
    & $tool @args
    if($LASTEXITCODE -ne 0){throw "Build step failed: $tool ($LASTEXITCODE)"}
}
if (!(Test-Path -LiteralPath $platform) -or !(Test-Path -LiteralPath "$tools/aapt2.exe")) {throw 'Need Android 35 SDK and build tools 35.0.1. See README.'}
$sha512=[Security.Cryptography.SHA512]::Create()
try{$hash=$sha512.ComputeHash([IO.File]::ReadAllBytes("$Cache/markdown.tgz"))}finally{$sha512.Dispose()}
if([Convert]::ToBase64String($hash) -ne 'WFl3qzM6UE+l16RsKrMG36JkOZKNiKWqnhDvw5ImDyMyqsxYET5IZa8sl1q2I3kal99j+9MKi8xmvIaQ4DG2xg=='){throw 'Markdown package integrity error'}
RunChecked tar.exe -xf "$Cache/markdown.tgz" -C $work package/LICENSE package/dist/browser/markdown-it.umd.min.js
Copy-Item -LiteralPath "$work/package/dist/browser/markdown-it.umd.min.js" -Destination "$assets/markdown.js"
Copy-Item -LiteralPath "$work/package/LICENSE" -Destination "$assets/markdown-it-LICENSE.txt"
Copy-Item -LiteralPath "$web/app.js","$web/style.css","$web/favicon.svg","$PSScriptRoot/mobile.js" -Destination $assets
Copy-Item -LiteralPath "$web/katex" -Destination "$assets/katex" -Recurse
Copy-Item -LiteralPath "$PSScriptRoot/ZXing-LICENSE.txt" -Destination $assets
$html=[IO.File]::ReadAllText("$web/index.html").Replace('<script src="/qrcode.js" defer></script>','').Replace('<script src="/app.js" defer></script>', '<script src="/markdown.js" defer></script><script src="/mobile.js" defer></script><script src="/app.js" defer></script>')
[IO.File]::WriteAllText("$assets/index.html",$html,[Text.UTF8Encoding]::new($false))
Copy-Item -LiteralPath "$PSScriptRoot/res" -Destination "$work/res" -Recurse
Copy-Item -LiteralPath "$PSScriptRoot/AndroidManifest.xml" -Destination $work
RunChecked "$tools/aapt2.exe" compile --dir "$work\res" -o "$work\res.zip"
RunChecked "$tools/aapt2.exe" link -o "$work\base.apk" --manifest "$work\AndroidManifest.xml" -I $platform -A $assets "$work\res.zip"
$sources=(Get-ChildItem -File -LiteralPath $src -Filter '*.java').FullName
RunChecked "$jdk/javac.exe" '-J-Duser.language=en' -encoding UTF-8 -source 8 -target 8 -bootclasspath "$platform;$tools/core-lambda-stubs.jar" -cp $zxing -d "$work/classes" @sources
RunChecked "$jdk/jar.exe" cf "$work/program.jar" -C "$work/classes" .
RunChecked "$jdk/java.exe" -cp "$tools/lib/d8.jar" com.android.tools.r8.D8 --min-api 26 --release --lib $platform --output "$work/dex" "$work/program.jar" $zxing
$apk=[IO.Compression.ZipFile]::Open("$work/base.apk",[IO.Compression.ZipArchiveMode]::Update)
try{[IO.Compression.ZipFileExtensions]::CreateEntryFromFile($apk,"$work/dex/classes.dex","classes.dex") | Out-Null}finally{$apk.Dispose()}
RunChecked "$tools/zipalign.exe" -f -p 4 "$work/base.apk" "$work/aligned.apk"
$key="$sign/notebook.p12"
$secret="$sign/notebook.dpapi"
$scope=[Security.Cryptography.DataProtectionScope]::CurrentUser
try{
    if(!(Test-Path -LiteralPath $key)){
        if(Test-Path -LiteralPath $secret){throw 'Signing key missing. Restore it before rebuilding.'}
        $bytes=New-Object byte[] 32
        $rng=[Security.Cryptography.RandomNumberGenerator]::Create()
        try{$rng.GetBytes($bytes)}finally{$rng.Dispose()}
        [IO.File]::WriteAllBytes($secret,[Security.Cryptography.ProtectedData]::Protect($bytes,$null,$scope))
        $env:NOTEBOOK_SIGN=[Convert]::ToBase64String($bytes)
        RunChecked "$jdk/keytool.exe" -genkeypair -alias notebook -keyalg RSA -keysize 3072 -validity 12000 -dname 'CN=Dialogue Notebook' -storetype PKCS12 -keystore $key '-storepass:env' NOTEBOOK_SIGN
    }
    $env:NOTEBOOK_SIGN=[Convert]::ToBase64String([Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($secret),$null,$scope))
    RunChecked "$jdk/java.exe" -jar "$tools/lib/apksigner.jar" sign --ks $key --ks-pass env:NOTEBOOK_SIGN --v4-signing-enabled false --out "$work/signed.apk" "$work/aligned.apk"
}finally{$env:NOTEBOOK_SIGN=$null}
RunChecked "$jdk/java.exe" -jar "$tools/lib/apksigner.jar" verify --verbose "$work/signed.apk"
RunChecked "$tools/zipalign.exe" -c 4 "$work/signed.apk"
$dest=Join-Path $release '对话手记-Android.apk'
Copy-Item -LiteralPath "$work/signed.apk" -Destination $dest
Get-Item -LiteralPath $dest | Select-Object FullName,Length
"Build: $work"
