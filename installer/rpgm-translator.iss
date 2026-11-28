; RPGM Translator — Inno Setup script (built in GitHub Actions)
#define MyVer GetEnv("APP_VERSION")

[Setup]
AppId={{C4A1F2E3-7B9D-4E5F-8A6B-1D2C3E4F5A6B}
AppName=RPGM Translator
AppVersion={#MyVer}
AppVerName=RPGM Translator {#MyVer}
AppPublisher=aliahunovsherzod1110762001-cpu
AppPublisherURL=https://github.com/aliahunovsherzod1110762001-cpu/rpgm-gallery
DefaultDirName={localappdata}\Programs\RPGM Translator
DefaultGroupName=RPGM Translator
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=RPGM-Translator-Setup
SetupIconFile=..\windows\icon.ico
UninstallDisplayIcon={app}\RPGM-Translator.exe
UninstallDisplayName=RPGM Translator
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

[Files]
Source: "..\dist\RPGM-Translator\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\RPGM Translator"; Filename: "{app}\RPGM-Translator.exe"
Name: "{autodesktop}\RPGM Translator"; Filename: "{app}\RPGM-Translator.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\RPGM-Translator.exe"; Description: "Запустить RPGM Translator"; Flags: nowait postinstall skipifsilent
; after a silent in-app update, start the new version automatically
Filename: "{app}\RPGM-Translator.exe"; Flags: nowait; Check: WizardSilent
