; Inno Setup 6 installer script for Synthetic General Ledger Fuzzer v0.7.0
; Build standalone bundle first via: powershell -ExecutionPolicy Bypass -File packaging\build_portable.ps1

#define MyAppName "Synthetic General Ledger Fuzzer"
#define MyAppVersion "0.7.0"
#define MyAppPublisher "Atiqul-Akash"
#define MyAppURL "https://github.com/Atiqul-Akash/Synthetic-General-Ledger-Fuzzer"
#define MyAppExeName "GL-Fuzzer.exe"

[Setup]
AppId={{8E7B42A1-94B3-4F2D-A612-0F7007000700}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\GL-Fuzzer
DefaultGroupName={#MyAppName}
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=GL-Fuzzer-Setup-v{#MyAppVersion}-win64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\GL-Fuzzer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\GL-Fuzzer Web Studio"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--web"
Name: "{group}\GL-Fuzzer Desktop GUI"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--desktop"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\GL-Fuzzer v{#MyAppVersion}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--web"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: "--web"; Description: "Launch GL-Fuzzer Offline Studio"; Flags: nowait postinstall skipifsilent
