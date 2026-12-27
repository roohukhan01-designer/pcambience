[Setup]
AppName=PC Ambient Theater
AppVersion=1.0
AppPublisher=Roohu
AppContact=roohukhan01@gmail.com
DefaultDirName={autopf}\PC Ambient Theater
PrivilegesRequired=lowest
OutputBaseFilename=AmbientTheater-Setup
OutputDir=dist
[Files]
Source: "dist\AmbientTheater.exe"; DestDir: "{app}"
[Icons]
Name: "{autoprograms}\PC Ambient Theater"; Filename: "{app}\AmbientTheater.exe"
Name: "{autodesktop}\PC Ambient Theater"; Filename: "{app}\AmbientTheater.exe"
[Run]
Filename: "{app}\AmbientTheater.exe"; Description: "Open now"; Flags: postinstall nowait
