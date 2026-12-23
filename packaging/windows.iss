; Установщик Windows без прав администратора: iscc /DVersion=1.1.0 packaging\windows.iss
[Setup]
AppId={{7C1B0E54-5B0B-4C52-9E0F-6B1C1D0A7A11}
AppName=Lotvizor
AppVersion={#Version}
AppPublisher=lotvizor contributors
DefaultDirName={localappdata}\Programs\Lotvizor
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=Lotvizor-Setup
SetupIconFile=..\build\lotvizor.ico
UninstallDisplayIcon={app}\Lotvizor.exe
WizardStyle=modern
Compression=lzma2

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Lotvizor\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Lotvizor"; Filename: "{app}\Lotvizor.exe"
Name: "{autodesktop}\Lotvizor"; Filename: "{app}\Lotvizor.exe"

[Run]
Filename: "{app}\Lotvizor.exe"; Description: "{cm:LaunchProgram,Lotvizor}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\Lotvizor.exe"; Parameters: "autostart off"; RunOnceId: "autostart"
Filename: "{app}\Lotvizor.exe"; Parameters: "stop"; RunOnceId: "stop"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var Code: Integer;
begin
  { работающая программа держит файлы: просим её закрыться }
  if FileExists(ExpandConstant('{app}\Lotvizor.exe')) then
    Exec(ExpandConstant('{app}\Lotvizor.exe'), 'stop', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
