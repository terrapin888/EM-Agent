; Inno Setup Script for EM-Agent Desktop (On-Premises AI Mail Copilot)
; Build dist\EM-Agent\EM-Agent.exe first via packaging\windows\build_desktop.ps1

#define MyAppName "EM-Agent"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "EM-Agent Team"
#define MyAppURL "https://github.com/terrapin888/EM-Agent"
#define MyAppExeName "EM-Agent.exe"
#ifndef BuildDistDir
  #define BuildDistDir "D:\em-agent-build\dist\EM-Agent"
#endif

[Setup]
AppId={{7E8A5C12-9F34-4B7A-9C1E-2D58E6A4109B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputBaseFilename=EM-Agent-Setup-{#MyAppVersion}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#BuildDistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
