# Aeon one-step installer for Windows, 2026-12-03. The Inno Setup installer
# (Aeon-Windows-Setup.exe) copies the app into -Dest and runs this. It needs
# nothing preinstalled: uv brings Python 3.13, winget brings Git when present.
# Re-running upgrades in place and never touches your keys or Aeon's memory.
param([Parameter(Mandatory)][string]$Dest, [string]$Branch = 'main')
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = 'Tls12'
Start-Transcript -Path (Join-Path $Dest 'install.log') -Force | Out-Null
function Say($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Fail($m) { Write-Host "FAILED: $m" -ForegroundColor Red; Stop-Transcript | Out-Null; exit 1 }
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
New-Item -ItemType Directory -Force "$Dest\workspace", "$Dest\stt", "$Dest\tts" | Out-Null

Say 'Python manager (uv)'
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    $env:UV_NO_MODIFY_PATH = '1'
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { Fail 'uv install' }
}

Say 'Python 3.13 and packages (this takes a while)'
$py = "$Dest\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { uv venv -q --python 3.13 "$Dest\.venv"; if ($LASTEXITCODE) { Fail 'python venv' } }
# silero-vad without deps: its wheel pulls PyTorch (~3 GB); Aeon only uses its ONNX model.
$req = "$env:TEMP\aeon-req.txt"
Get-Content "$Dest\python\requirements.txt" | Where-Object { $_ -notmatch '^silero-vad' } | Set-Content $req
$env:VIRTUAL_ENV = "$Dest\.venv"; $env:UV_HTTP_TIMEOUT = '300'
uv pip install -q -r $req packaging; if ($LASTEXITCODE) { Fail 'package install' }
uv pip install -q --no-deps silero-vad; if ($LASTEXITCODE) { Fail 'silero-vad' }
& $py -c "import numpy, PySide6, claude_agent_sdk, comtypes, winrt.windows.media.ocr"
if ($LASTEXITCODE) { Fail 'packages missing after install' }

Say 'Speech engines and models (about 1 GB, once)'
function Get-File($out, $url) {
    if ((Test-Path $out) -and (Get-Item $out).Length -gt 0) { return }
    for ($i = 0; $i -lt 3; $i++) {
        try { Invoke-WebRequest $url -OutFile "$out.part" -UseBasicParsing; Move-Item -Force "$out.part" $out; return }
        catch { Start-Sleep 3 }
    }
    Write-Host "download failed: $url" -ForegroundColor Yellow
}
$HF = 'https://huggingface.co'
Get-File "$Dest\stt\ggml-large-v3-turbo-q8_0.bin" "$HF/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q8_0.bin"
Get-File "$Dest\stt\ggml-base.en.bin" "$HF/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin"
Get-File "$Dest\tts\en_GB-alan-medium.onnx" "$HF/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium/en_GB-alan-medium.onnx"
Get-File "$Dest\tts\en_GB-alan-medium.onnx.json" "$HF/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium/en_GB-alan-medium.onnx.json"
if (-not (Test-Path "$Dest\stt\bin\Release\whisper-server.exe")) {
    try {
        # newest release that ships Windows binaries (tagged releases often have none)
        $rels = Invoke-RestMethod 'https://api.github.com/repos/ggml-org/whisper.cpp/releases?per_page=10' -Headers @{ 'User-Agent' = 'aeon' }
        $url = @($rels.assets | Where-Object name -eq 'whisper-bin-x64.zip')[0].browser_download_url
        if (-not $url) { $url = 'https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip' }
        Get-File "$env:TEMP\whisper-bin.zip" $url
        Expand-Archive -Force "$env:TEMP\whisper-bin.zip" "$Dest\stt\bin"
    } catch { Write-Host "whisper.cpp download failed: $_" -ForegroundColor Yellow }
}
if (-not (Test-Path "$Dest\tts\piper\piper.exe")) {
    Get-File "$env:TEMP\piper.zip" 'https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip'
    if (Test-Path "$env:TEMP\piper.zip") { Expand-Archive -Force "$env:TEMP\piper.zip" "$Dest\tts" }
}

Say 'Git (for auto-update)'
if (-not (Get-Command git -ErrorAction SilentlyContinue) -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    winget install --id Git.Git -e --silent --accept-package-agreements --accept-source-agreements --scope user | Out-Null
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') + ";$env:Path"
}
[IO.File]::WriteAllText("$Dest\.aeon-installed", $Branch)
Write-Host "update marker: $(Test-Path -LiteralPath "$Dest\.aeon-installed") branch=$Branch"
if ((Get-Command git -ErrorAction SilentlyContinue) -and -not (Test-Path "$Dest\.git")) {
    git -C $Dest init -q; git -C $Dest remote add origin 'https://github.com/KingKaglu/goat-standalone.git'
    git -C $Dest fetch -q --depth 1 origin $Branch 2>$null
    if ($LASTEXITCODE -eq 0) { git -C $Dest reset -q FETCH_HEAD } else { Write-Host '(auto-update will connect on first launch)' }
}

Say "Claude CLI (Aeon's working brain)"
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    try { Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression }
    catch { Write-Host 'Claude CLI install failed - an Anthropic key in Settings still works' -ForegroundColor Yellow }
}

Say 'Done. Start Aeon from the Start menu.'
Stop-Transcript | Out-Null
exit 0
