; MDV05_Setup.iss
; Script d'installation pour MDV05 // DL-ENGINE
; Nécessite Inno Setup 6+ (https://jrsoftware.org/isdl.php)

#define MyAppName "MDV05"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "MDV05"
#define MyAppExeName "MDV05.exe"

[Setup]
; --- Identification ---
AppId={{8F3A2B1C-4D5E-6F70-8A9B-0C1D2E3F4A5B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=MDV05_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

; --- Autorisation administrateur (UAC) ---
; admin = demande l'élévation UAC au lancement de l'installateur
; et l'installateur de désinstallation demandera aussi l'élévation
PrivilegesRequired=admin

; --- Icône ---
SetupIconFile=static\logo.ico
UninstallDisplayIcon={app}\{#MyAppExeName}

; --- Divers ---
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; L'exécutable principal (inclut déjà FFmpeg embarqué)
Source: "dist\MDV05.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; Raccourci menu Démarrer
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
; Raccourci bureau (optionnel, décoché par défaut)
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
; Lance l'application après installation
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Nettoie les fichiers résiduels si nécessaire (optionnel)
Type: filesandordirs; Name: "{localappdata}\MDV05"