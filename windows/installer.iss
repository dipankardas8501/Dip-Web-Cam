; Installs the app and registers the bundled virtual camera driver (Unity Capture).
[Setup]
AppName=Dip Web Cam
AppVersion=1.3
DefaultDirName={autopf}\Dip Web Cam
DefaultGroupName=Dip Web Cam
PrivilegesRequired=admin
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
OutputDir=..\dist
OutputBaseFilename=DipWebCam-Setup

[Files]
Source: "..\dist\DipWebCam.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "driver\*"; DestDir: "{app}\driver"; Flags: ignoreversion uninsrestartdelete

[Icons]
Name: "{group}\Dip Web Cam"; Filename: "{app}\DipWebCam.exe"
Name: "{autodesktop}\Dip Web Cam"; Filename: "{app}\DipWebCam.exe"

[Run]
Filename: "{syswow64}\regsvr32.exe"; Parameters: "/s ""/i:UnityCaptureName=Dip Web Cam"" ""{app}\driver\UnityCaptureFilter32.dll"""; Flags: runhidden
Filename: "{sys}\regsvr32.exe"; Parameters: "/s ""/i:UnityCaptureName=Dip Web Cam"" ""{app}\driver\UnityCaptureFilter64.dll"""; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all program=""{app}\DipWebCam.exe"""; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Dip Web Cam"" dir=in action=allow protocol=udp profile=any remoteip=localsubnet program=""{app}\DipWebCam.exe"""; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Dip Web Cam"" dir=in action=allow protocol=tcp profile=any remoteip=localsubnet program=""{app}\DipWebCam.exe"""; Flags: runhidden
Filename: "{app}\DipWebCam.exe"; Description: "Open Dip Web Cam"; Flags: postinstall nowait skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{syswow64}\regsvr32.exe"; Parameters: "/u /s ""{app}\driver\UnityCaptureFilter32.dll"""; Flags: runhidden; RunOnceId: "drv32"
Filename: "{sys}\regsvr32.exe"; Parameters: "/u /s ""{app}\driver\UnityCaptureFilter64.dll"""; Flags: runhidden; RunOnceId: "drv64"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Dip Web Cam"""; Flags: runhidden; RunOnceId: "fw"
