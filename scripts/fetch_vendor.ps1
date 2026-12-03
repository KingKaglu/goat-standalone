# Fetch/build the native speech engines Aeon bundles on Windows:
#   build\vendor\whisper\whisper-server.exe  (whisper.cpp built from source, static, portable CPU)
#   build\vendor\piper\...                   (Piper TTS release + espeak-ng data)
# Models are NOT bundled: the app downloads them on first run (sha256-checked).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Vendor = if ($env:AEON_VENDOR) { $env:AEON_VENDOR } else { Join-Path $Root "build\vendor" }
$Work = Join-Path $Root "build\vendor-src"
$WhisperTag = "v1.9.6"
$PiperUrl = "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip"
$PiperSha256 = "f3c58906402b24f3a96d92145f58acba6d86c9b5db896d207f78dc80811efcea"   # pinned 2026-12-03
New-Item -ItemType Directory -Force -Path $Vendor, $Work | Out-Null

# ---- whisper-server ----
$ws = Join-Path $Vendor "whisper\whisper-server.exe"
if (-not (Test-Path $ws)) {
    Write-Host "[vendor] building whisper.cpp $WhisperTag"
    $src = Join-Path $Work "whisper.cpp"
    if (Test-Path $src) { Remove-Item -Recurse -Force $src }
    git clone --quiet --depth 1 --branch $WhisperTag https://github.com/ggml-org/whisper.cpp $src
    if ($LASTEXITCODE) { throw "git clone failed" }
    cmake -S $src -B "$src\build" -A x64 -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF `
          -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=ON -DWHISPER_SDL2=OFF `
          -DGGML_OPENMP=OFF -DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded | Out-Null
    if ($LASTEXITCODE) { throw "cmake configure failed" }
    cmake --build "$src\build" --config Release --target whisper-server -j | Out-Null
    if ($LASTEXITCODE) { throw "cmake build failed" }
    New-Item -ItemType Directory -Force -Path (Join-Path $Vendor "whisper") | Out-Null
    Copy-Item "$src\build\bin\Release\whisper-server.exe" $ws
    Copy-Item "$src\LICENSE" (Join-Path $Vendor "whisper\LICENSE-whisper.cpp.txt")
}
& $ws --help *> $null
Write-Host "[vendor] whisper-server OK"

# ---- piper ----
$pp = Join-Path $Vendor "piper\piper.exe"
if (-not (Test-Path $pp)) {
    Write-Host "[vendor] fetching Piper"
    $zip = Join-Path $Work "piper.zip"
    Invoke-WebRequest -Uri $PiperUrl -OutFile $zip -UseBasicParsing
    $got = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
    if ($got -ne $PiperSha256) { throw "Piper checksum mismatch: $got" }
    $pdir = Join-Path $Vendor "piper"
    if (Test-Path $pdir) { Remove-Item -Recurse -Force $pdir }
    Expand-Archive -Path $zip -DestinationPath $Vendor -Force
}
if (-not (Test-Path $pp)) { throw "piper.exe missing after extract" }
Write-Host "[vendor] piper OK"
