; Instalador do DODOIT — Studio Guerra
; Compilar com: ISCC.exe instalador.iss

#define MyAppName "DODOIT"
#define MyAppVersion "5.1"
#define MyAppPublisher "Studio Guerra"
#define MyAppURL "https://guerra3d.com"
#define MyAppExeName "DODOIT.exe"

[Setup]
AppId={{B7E2A9D4-8C31-4F5E-9D67-DODOIT550001}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
; Instalação por usuário (sem pedir admin)
PrivilegesRequired=lowest
DefaultDirName={localappdata}\{#MyAppName}
DisableProgramGroupPage=yes
OutputDir=.
OutputBaseFilename=DODOIT-Setup
SetupIconFile=icone.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\DODOIT.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "icone.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Abre junto com o Windows (removido automaticamente na desinstalação)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Dodoit"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue
; Identidade do app nas notificações (nome DODOIT + ícone)
Root: HKCU; Subkey: "Software\Classes\AppUserModelId\StudioGuerra.Dodoit"; ValueType: string; ValueName: "DisplayName"; ValueData: "DODOIT"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\AppUserModelId\StudioGuerra.Dodoit"; ValueType: string; ValueName: "IconUri"; ValueData: "{app}\icone.ico"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
