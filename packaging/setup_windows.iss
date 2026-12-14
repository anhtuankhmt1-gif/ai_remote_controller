[Setup]
AppName=AI Remote Controller Host
AppVersion=3.0.0
AppPublisher=AI Remote Controller Suite
DefaultDirName={autopf}\AI Remote Controller Host
DefaultGroupName=AI Remote Controller Host
UninstallDisplayIcon={app}\AIRemoteHost.exe
OutputDir=..\installer_dist\windows_setup
OutputBaseFilename=AI_Remote_Controller_Host_Setup_v3.0
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop icon"; GroupDescription: "Additional tasks:"; Flags: unchecked
Name: "startupentry"; Description: "Run at Windows startup"; GroupDescription: "Additional tasks:"; Flags: unchecked

[Files]
Source: "..\host-agent\dist\AIRemoteHost.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\host-agent\config.example.json"; DestDir: "{app}"; DestName: "config.json"; Flags: ignoreversion uninsneveruninstall

[Icons]
Name: "{group}\AI Remote Controller Host"; Filename: "{app}\AIRemoteHost.exe"
Name: "{group}\Uninstall AI Remote Controller Host"; Filename: "{uninstallexe}"
Name: "{autodesktop}\AI Remote Controller Host"; Filename: "{app}\AIRemoteHost.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "AIRemoteControllerHost"; ValueData: """{app}\AIRemoteHost.exe"""; Flags: uninsdeletevalue; Tasks: startupentry

[Run]
Filename: "{app}\AIRemoteHost.exe"; Description: "Launch AI Remote Controller Host"; Flags: nowait postinstall skipifsilent
