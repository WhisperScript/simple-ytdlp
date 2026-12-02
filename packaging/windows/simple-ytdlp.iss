; The Windows installer (Inno Setup 6). Built by .github/workflows/build.yml:
;   iscc /DAppVersion=3.1 packaging\windows\simple-ytdlp.iss
; It installs for the current user only (no administrator rights) from the folder that PyInstaller wrote to
; dist-dir\simple-ytdlp. The program also runs it to update itself, without the wizard pages:
;   simple-ytdlp-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /RELAUNCH=1

#ifndef AppVersion
  #define AppVersion "0.0"
#endif
#define AppName "simple-ytdlp"
#define AppExe "simple-ytdlp.exe"

[Setup]
AppId={{8C5A0B4E-5D0B-4B8F-9E63-51A7C2D3E4F1}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=WhisperScript
AppPublisherURL=https://github.com/WhisperScript/simple-ytdlp
AppSupportURL=https://github.com/WhisperScript/simple-ytdlp/issues
DefaultDirName={localappdata}\Programs\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..
OutputBaseFilename=simple-ytdlp-setup
SetupIconFile=..\..\build-assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
LicenseFile=..\..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; the program is stopped below, in PrepareToInstall - it lives in the tray and has no window to close
CloseApplications=no

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; files of the version that is being replaced
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\..\dist-dir\simple-ytdlp\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; after an update started by the program itself, the program comes back by itself
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: Relaunch

[UninstallRun]
Filename: "{app}\{#AppExe}"; Parameters: "--quit"; Flags: runhidden; RunOnceId: "quit"

[Code]
function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;

{ A running copy has to go before its files can be replaced. It is asked to quit - it pauses its downloads and
  saves the queue first - and "--quit" returns when it is gone (or after 20 seconds). }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if FileExists(ExpandConstant('{app}\{#AppExe}')) then
  begin
    Exec(ExpandConstant('{app}\{#AppExe}'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
    Sleep(1500);
    if Code <> 0 then
      Result := '{#AppName} is still running. Please quit it (tray icon, right click, Quit) and start the setup again.';
  end;
end;

{ 'Start with the computer' is an entry the program made itself: take it away with the program. Settings,
  queue and history (in %LOCALAPPDATA%\simple-ytdlp) stay, in case the program is installed again. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', '{#AppName}');
end;
