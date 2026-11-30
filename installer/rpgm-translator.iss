; Lo Pro RPGM Translator — Inno Setup script (built in GitHub Actions)
#define MyVer GetEnv("APP_VERSION")

[Setup]
AppId={{C4A1F2E3-7B9D-4E5F-8A6B-1D2C3E4F5A6B}
AppName=Lo Pro RPGM Translator
AppVersion={#MyVer}
AppVerName=Lo Pro RPGM Translator {#MyVer}
AppPublisher=aliahunovsherzod1110762001-cpu
AppPublisherURL=https://github.com/aliahunovsherzod1110762001-cpu/rpgm-gallery
DefaultDirName={localappdata}\Programs\Lo Pro RPGM Translator
DefaultGroupName=Lo Pro RPGM Translator
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=LoPro-RPGM-Translator-Setup
SetupIconFile=..\windows\icon.ico
UninstallDisplayIcon={app}\LoPro-RPGM-Translator.exe
UninstallDisplayName=Lo Pro RPGM Translator
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Ярлык на рабочем столе"; GroupDescription: "Дополнительно:"

[InstallDelete]
; remove files of the previous version so nothing stale is left behind
Type: filesandordirs; Name: "{app}\_internal"
; the program used to be called "RPGM Translator": its old .exe is kept (updated below) so old shortcuts still work
Type: files; Name: "{autoprograms}\RPGM Translator.lnk"
Type: files; Name: "{autodesktop}\RPGM Translator.lnk"

[Files]
Source: "..\dist\LoPro-RPGM-Translator\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\dist\LoPro-RPGM-Translator\LoPro-RPGM-Translator.exe"; DestDir: "{app}"; DestName: "RPGM-Translator.exe"; Flags: ignoreversion; Check: OldExeThere

[Icons]
Name: "{autoprograms}\Lo Pro RPGM Translator"; Filename: "{app}\LoPro-RPGM-Translator.exe"
Name: "{autodesktop}\Lo Pro RPGM Translator"; Filename: "{app}\LoPro-RPGM-Translator.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LoPro-RPGM-Translator.exe"; Description: "Запустить Lo Pro RPGM Translator"; Flags: nowait postinstall skipifsilent
; after a silent in-app update, start the new version automatically
Filename: "{app}\LoPro-RPGM-Translator.exe"; Flags: nowait; Check: WizardSilent and Relaunch

[Code]
var OldExe: Boolean;

function InitializeSetup(): Boolean;
begin
  Result := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then OldExe := FileExists(ExpandConstant('{app}\RPGM-Translator.exe'));
end;

function OldExeThere(): Boolean;
begin
  Result := OldExe;
end;

{ the program's own updater starts the right .exe itself (/relaunch=0) }
function Relaunch(): Boolean;
begin
  Result := ExpandConstant('{param:relaunch|1}') <> '0';
end;
