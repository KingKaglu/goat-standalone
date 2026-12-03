; Aeon — Inno Setup script (Inno Setup 6.3+ / 7).
;   iscc /DAppVersion=0.9.0 /DSourceDir=...\dist\Aeon /DOutDir=...\dist packaging\windows\aeon.iss
; build.ps1 passes all three. Output: AeonSetup-<version>.exe
;
; Per-user install by default (no admin): {localappdata}\Programs\Aeon.
; User data (%APPDATA%\Aeon) and saved keys (Windows Credential Manager) are
; NOT part of the install: uninstalling keeps them, unless the user ticks
; "also delete" in the uninstaller (silent uninstall: /DELETEDATA=1).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\Aeon"
#endif
#ifndef OutDir
  #define OutDir "..\..\dist"
#endif

[Setup]
AppId={{6B0E5C2E-6F4A-4C71-9E0B-AE0A11C0DE01}
AppName=Aeon
AppVersion={#AppVersion}
AppVerName=Aeon {#AppVersion}
AppPublisher=Aeon
DefaultDirName={autopf}\Aeon
DefaultGroupName=Aeon
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir={#OutDir}
OutputBaseFilename=AeonSetup-{#AppVersion}
SetupIconFile=..\..\goat.ico
UninstallDisplayIcon={app}\Aeon.exe
UninstallDisplayName=Aeon
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#AppVersion}
VersionInfoProductName=Aeon

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
#ifexist "Georgian.isl"
Name: "ka"; MessagesFile: "Georgian.isl"
#endif

[CustomMessages]
en.DeleteDataQ=Also delete your Aeon settings, memory and saved API keys?%n%nChoose No to keep them for a later reinstall.
en.Firewall=Allow the Aeon phone app on my home network (Windows Firewall rule)
en.StartAtLogin=Start Aeon when I sign in
en.DesktopIcon=Create a desktop shortcut
#ifexist "Georgian.isl"
ka.DeleteDataQ=წავშალო Aeon-ის პარამეტრები, მეხსიერება და შენახული API გასაღებებიც?%n%nაირჩიეთ „არა“, რომ ხელახალი დაყენებისთვის შეინახოთ.
ka.Firewall=Aeon-ის ტელეფონის აპის დაშვება სახლის ქსელში (Windows Firewall)
ka.StartAtLogin=Aeon-ის გაშვება სისტემაში შესვლისას
ka.DesktopIcon=მალსახმობი სამუშაო მაგიდაზე
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; Flags: unchecked
Name: "startup"; Description: "{cm:StartAtLogin}"; Flags: unchecked
Name: "firewall"; Description: "{cm:Firewall}"; Check: IsAdminInstallMode

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Aeon"; Filename: "{app}\Aeon.exe"; AppUserModelID: "Aeon.Desktop"
Name: "{autodesktop}\Aeon"; Filename: "{app}\Aeon.exe"; Tasks: desktopicon
Name: "{userstartup}\Aeon"; Filename: "{app}\Aeon.exe"; Parameters: "--startup"; Tasks: startup

[Run]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Aeon phone 8797"" dir=in action=allow protocol=TCP localport=8797 profile=private program=""{app}\Aeon.exe"""; Flags: runhidden; Tasks: firewall
Filename: "{app}\Aeon.exe"; Description: "{cm:LaunchProgram,Aeon}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Aeon phone 8797"""; Flags: runhidden; RunOnceId: "AeonFw"; Check: IsAdminInstallMode

[Code]
function WantDeleteData(): Boolean;
begin
  if ExpandConstant('{param:DELETEDATA|0}') = '1' then
    Result := True
  else if UninstallSilent then
    Result := False
  else
    Result := MsgBox(CustomMessage('DeleteDataQ'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  rc: Integer;
begin
  { Before the files go: the app itself removes %APPDATA%\Aeon and its keys. }
  if CurUninstallStep = usUninstall then
    if WantDeleteData() then
      Exec(ExpandConstant('{app}\Aeon.exe'), '--delete-my-data --yes', '', SW_HIDE,
           ewWaitUntilTerminated, rc);
end;
