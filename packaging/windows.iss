; Установщик Windows без прав администратора: iscc /DVersion=1.1.0 packaging\windows.iss
[Setup]
AppId={{7C1B0E54-5B0B-4C52-9E0F-6B1C1D0A7A11}
AppName=Lot(h)vizor
AppVersion={#Version}
AppPublisher=lohvizor contributors
DefaultDirName={localappdata}\Programs\Lohvizor
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=Lohvizor-Setup
SetupIconFile=..\build\lohvizor.ico
UninstallDisplayIcon={app}\Lohvizor.exe
WizardStyle=modern
Compression=lzma2

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
; до версии 1.5.0 программа называлась Lotvizor
Type: files; Name: "{app}\Lotvizor.exe"
Type: files; Name: "{autoprograms}\Lotvizor.lnk"
Type: files; Name: "{autodesktop}\Lotvizor.lnk"

[Files]
Source: "..\dist\Lohvizor\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Lot(h)vizor"; Filename: "{app}\Lohvizor.exe"
Name: "{autodesktop}\Lot(h)vizor"; Filename: "{app}\Lohvizor.exe"

[Run]
Filename: "{app}\Lohvizor.exe"; Description: "{cm:LaunchProgram,Lot(h)vizor}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\Lohvizor.exe"; Parameters: "autostart off"; RunOnceId: "autostart"
Filename: "{app}\Lohvizor.exe"; Parameters: "stop"; RunOnceId: "stop"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var Code: Integer;
begin
  { работающая программа держит файлы: просим её закрыться }
  if FileExists(ExpandConstant('{app}\Lohvizor.exe')) then
    Exec(ExpandConstant('{app}\Lohvizor.exe'), 'stop', '', SW_HIDE, ewWaitUntilTerminated, Code);
  if FileExists(ExpandConstant('{app}\Lotvizor.exe')) then
    Exec(ExpandConstant('{app}\Lotvizor.exe'), 'stop', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
