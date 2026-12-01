#define AppName "jamrig"
#define AppVersion GetEnv("JAMRIG_VERSION")
#if AppVersion == ""
  #define AppVersion "0.5.0-beta5"
#endif
#define AppPublisher "jamrig"
#define AppExeName "jamrig.exe"

[Setup]
AppId={{CA12FEF0-C4A1-4B73-BE22-6E0B36BD8B02}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\jamrig
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\dist\installer
OutputBaseFilename=jamrig-setup-x64
ArchitecturesInstallIn64BitMode=x64
ArchitecturesAllowed=x64
PrivilegesRequired=admin
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=jamrig_jm.ico
UninstallDisplayIcon={app}\{#AppExeName}
LicenseFile=..\LICENSE
InfoAfterFile=..\installer\README_WINDOWS.md

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\jamrig\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "install_ollama.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "jamrig_jm.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\jamrig_jm"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\jamrig_jm.ico"
Name: "{autodesktop}\jamrig_jm"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\jamrig_jm.ico"

[InstallDelete]
Type: files; Name: "{autodesktop}\jamrig.lnk"
Type: files; Name: "{autoprograms}\jamrig.lnk"

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; Flags: postinstall nowait skipifsilent runasoriginaluser

[Code]
function InitializeSetup(): Boolean;
begin
  { A silent install must not report success without running required AI setup. }
  Result := not WizardSilent;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  SetupExecutable: String;
begin
  if CurStep = ssPostInstall then begin
    SetupExecutable := ExpandConstant('{app}\{#AppExeName}');
    if not ExecAsOriginalUser(SetupExecutable, '--setup-only', ExpandConstant('{app}'),
      SW_SHOWNORMAL, ewWaitUntilTerminated, ResultCode) then
      RaiseException('Could not start JAMRIG first-run setup. Run jamrig.exe from the installed folder and retry.');
    if ResultCode <> 0 then
      RaiseException('JAMRIG setup did not complete. The application will not be marked ready; restart setup from the installed folder to retry.');
  end;
end;
