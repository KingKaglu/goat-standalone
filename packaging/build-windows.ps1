# Build dist\Aeon-Windows-Setup.exe from the current git HEAD (git-tracked files
# only: no keys, no memory, no logs). Needs Inno Setup 6 (iscc).
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$stage = "$Root\dist\stage"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force $stage | Out-Null
git -C $Root archive --format=zip -o "$Root\dist\src.zip" HEAD
Expand-Archive -Force "$Root\dist\src.zip" $stage; Remove-Item "$Root\dist\src.zip"
$branch = if ($env:AEON_BRANCH) { $env:AEON_BRANCH } else { git -C $Root branch --show-current }
$ver = '1.0.' + (git -C $Root rev-list --count HEAD)
$iscc = (Get-Command iscc -ErrorAction SilentlyContinue).Source
if (-not $iscc) { $iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
& $iscc /Q "/DBranch=$branch" "/DAppVersion=$ver" "$PSScriptRoot\aeon.iss"
if ($LASTEXITCODE) { throw "iscc failed ($LASTEXITCODE)" }
Get-Item "$Root\dist\Aeon-Windows-Setup.exe" | Select-Object Name, Length
