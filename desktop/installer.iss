[Setup]
AppId={{E578C04D-5ADD-483B-A541-2DCE9AE38C5B}
AppName=Mimo
AppVersion=1.1.0
AppPublisher=Mimo
AppPublisherURL=https://github.com/SAM18-Bot/Mimo
DefaultDirName={localappdata}\Programs\Mimo
DefaultGroupName=Mimo
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
WizardStyle=modern
SetupIconFile=assets\app_icon.ico
UninstallDisplayIcon={app}\Mimo.exe
OutputDir=..\dist\installer
OutputBaseFilename=Mimo-1.1.0-Windows-x64
Compression=lzma2/fast
SolidCompression=yes

[Files]
Source: "..\dist\Mimo\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\browser\*"; DestDir: "{app}\browser"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Mimo"; Filename: "{app}\Mimo.exe"
Name: "{group}\Mimo (local account)"; Filename: "{app}\Mimo.exe"; Parameters: "--local"
Name: "{group}\Mimo browser extension folder"; Filename: "{app}\browser"

[Run]
Filename: "{app}\Mimo.exe"; Description: "Open Mimo"; Flags: nowait postinstall skipifsilent
