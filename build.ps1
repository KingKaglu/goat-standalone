# Build Aeon for Windows: PyInstaller onedir -> self-test -> leak gate -> Inno Setup installer
#
#   .\build.ps1                 full build into dist\
#   .\build.ps1 -SkipVenv       reuse .venv-build as is
#   $env:OWNER_REPO="C:\src\goat"; .\build.ps1   leak gate also derives personal markers from that checkout
#
# One version number: the VERSION file. Output:
#   dist\Aeon\                 onedir app (Aeon.exe)
#   dist\AeonSetup-<ver>.exe   installer
param([switch]$SkipVenv)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$Root = $PSScriptRoot
$Ver = (Get-Content VERSION -Raw).Trim()
$Venv = Join-Path $Root ".venv-build"
$VPy = Join-Path $Venv "Scripts\python.exe"
Write-Host "== Aeon $Ver (Windows build)"

function Need($ok, $what) { if (-not $ok) { throw $what } }

# ---- 1. build environment ----
if (-not $SkipVenv) {
    $py = $env:AEON_PYTHON
    if (-not $py) {
        if (Get-Command py -ErrorAction SilentlyContinue) { $py = "py -3.13" } else { $py = "python" }
    }
    Invoke-Expression "$py -m venv `"$Venv`""
    Need ($LASTEXITCODE -eq 0) "venv failed"
    & $VPy -m pip install -q -U pip
    Get-Content python\requirements.txt | Where-Object { $_ -notmatch '^(silero-vad|scipy)' } |
        Set-Content build-req.tmp
    & $VPy -m pip install -q -r build-req.tmp "pyinstaller==6.22.3" "pyinstaller-hooks-contrib>=2026.10"
    Need ($LASTEXITCODE -eq 0) "pip install failed"
    & $VPy -m pip install -q --no-deps "silero-vad==6.3"
    Remove-Item build-req.tmp
}

# ---- 2. native speech engines ----
& (Join-Path $Root "scripts\fetch_vendor.ps1")

# ---- 3. version resource + PyInstaller ----
New-Item -ItemType Directory -Force -Path build | Out-Null
$v4 = (($Ver -split '\.') + @('0', '0', '0'))[0..3] -join ', '
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($v4), prodvers=($v4)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'Aeon'),
    StringStruct('FileDescription', 'Aeon voice assistant'),
    StringStruct('FileVersion', '$Ver'),
    StringStruct('ProductName', 'Aeon'),
    StringStruct('ProductVersion', '$Ver'),
    StringStruct('OriginalFilename', 'Aeon.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
"@ | Set-Content -Encoding UTF8 build\win_version.txt
if (Test-Path dist\Aeon) { Remove-Item -Recurse -Force dist\Aeon }
& (Join-Path $Venv "Scripts\pyinstaller.exe") packaging\aeon.spec --noconfirm --log-level WARN `
    --distpath dist --workpath build\pyi
Need ($LASTEXITCODE -eq 0) "PyInstaller failed"
Need (Test-Path dist\Aeon\Aeon.exe) "dist\Aeon\Aeon.exe missing"

# ---- 4. headless self-test of the frozen app (throwaway data dir) ----
$st = Join-Path $env:TEMP ("aeon-selftest-" + [guid]::NewGuid())
New-Item -ItemType Directory -Force -Path $st | Out-Null
$env:AEON_HOME = $st; $env:QT_QPA_PLATFORM = "offscreen"; $env:AEON_KEYRING = "file"
$p = Start-Process -FilePath dist\Aeon\Aeon.exe -ArgumentList "--self-test", "--out", "build\self-test.txt" `
     -Wait -PassThru -NoNewWindow
Remove-Item Env:AEON_HOME, Env:QT_QPA_PLATFORM, Env:AEON_KEYRING
Remove-Item -Recurse -Force $st -ErrorAction SilentlyContinue
Get-Content build\self-test.txt
Need ($p.ExitCode -eq 0) "SELF-TEST FAILED ($($p.ExitCode) failures)"

# ---- 5. leak gate (hard gate) ----
$leakArgs = @("scripts\leak_check.py", "dist\Aeon")
if ($env:OWNER_REPO) { $leakArgs += @("--owner-repo", $env:OWNER_REPO) }
& $VPy @leakArgs
Need ($LASTEXITCODE -eq 0) "LEAK CHECK FAILED"

# ---- 6. Inno Setup installer ----
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe", "$env:ProgramFiles\Inno Setup 7\ISCC.exe",
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { $c = Get-Command iscc -ErrorAction SilentlyContinue; if ($c) { $iscc = $c.Source } }
Need $iscc "Inno Setup (ISCC.exe) not found — install it from https://jrsoftware.org/isdl.php"
& $iscc /Q "/DAppVersion=$Ver" "/DSourceDir=$Root\dist\Aeon" "/DOutDir=$Root\dist" packaging\windows\aeon.iss
Need ($LASTEXITCODE -eq 0) "Inno Setup failed"
$setup = "dist\AeonSetup-$Ver.exe"
Need (Test-Path $setup) "$setup missing"
(Get-FileHash $setup -Algorithm SHA256).Hash.ToLower() + "  AeonSetup-$Ver.exe" |
    Set-Content dist\SHA256SUMS-windows.txt
Write-Host "== done: $setup"
