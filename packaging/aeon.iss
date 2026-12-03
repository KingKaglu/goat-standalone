; Aeon for Windows - Inno Setup script. Built by packaging/build-windows.ps1
; (GitHub Actions: .github/workflows/windows-installer.yml). Per-user install,
; no admin needed. App files come from the git-tracked tree only (no secrets).
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#ifndef Branch
  #define Branch "main"
#endif
[Setup]
AppId={{6E0B7A52-AE0A-4C2B-9C1D-AE0A1E0A0001}
AppName=Aeon
AppVersion={#AppVersion}
AppPublisher=KingKaglu
DefaultDirName={localappdata}\Aeon
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Aeon-Windows-Setup
SetupIconFile=..\goat.ico
UninstallDisplayIcon={app}\goat.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
Source: "..\dist\stage\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{userprograms}\Aeon"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\python\start-goat-app.vbs"""; IconFilename: "{app}\goat.ico"
Name: "{userprograms}\Aeon Settings"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\python\settings_window.py"""; WorkingDir: "{app}\python"; IconFilename: "{app}\goat.ico"
Name: "{userdesktop}\Aeon"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\python\start-goat-app.vbs"""; IconFilename: "{app}\goat.ico"; Tasks: desktopicon

[Tasks]
Name: desktopicon; Description: "Desktop shortcut"

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\packaging\install-windows.ps1"" -Dest ""{app}"" -Branch {#Branch}"; StatusMsg: "Installing Python, packages and speech models (several minutes)..."; Flags: waituntilterminated
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\python\settings_window.py"" --keys"; WorkingDir: "{app}\python"; Description: "Open Aeon Settings (paste your free Gemini key)"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\stt"
Type: filesandordirs; Name: "{app}\tts"
