; Установщик Inno Setup. Запускается из build_exe.bat, если Inno Setup 6 установлен.
#define AppName "BatchMouse"
#define AppVersion "1.3.0"
#define AppPublisher "Egor Soverensky"

[Setup]
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL=https://github.com/soverenski/BatchMouse
AppSupportURL=https://github.com/soverenski/BatchMouse/issues
AppCopyright=Copyright 2026 {#AppPublisher}
DefaultDirName={autopf}\BatchMouse
DefaultGroupName={#AppName}
OutputDir=installer
OutputBaseFilename=BatchMouse-Setup
Compression=lzma
SolidCompression=yes
SetupIconFile=assets\app.ico
UninstallDisplayIcon={app}\BatchMouse.exe
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]

Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "PRIVACY.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\BatchMouse.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\BatchMouse.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\BatchMouse.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
