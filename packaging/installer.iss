; Inno Setup script. Build the .exe first, then:
;   iscc /DAppVersion=1.0.0 packaging\installer.iss
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppName "AAT Gimbal Calibration for Drones"
#define ExeName "AAT-Gimbal-Calibration-Windows.exe"

[Setup]
AppId={{6F0B0F0B-6B51-4C43-9C1B-3C7E1C0A7D52}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=AAT All About Tech
AppPublisherURL=https://aatallabouttech.com
DefaultDirName={autopf}\AAT Gimbal Calibration
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
LicenseFile=..\LICENSE
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#ExeName}
OutputDir=..\dist
OutputBaseFilename=AAT-Gimbal-Calibration-Windows-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[Files]
Source: "..\dist\{#ExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#ExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#ExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#ExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
