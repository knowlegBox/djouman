; =====================================================================
; Script d'installation Inno Setup pour Djouman (Todo List Manager)
; =====================================================================

#define MyAppName "Djouman"
#define MyAppVersion "1.1.0"
#define MyAppPublisher "TodoListApp"
#define MyAppExeName "Djouman.exe"
#ifndef AppBinary
  #define AppBinary "dist\Djouman.exe"
#endif
#ifndef ApplicationId
  #define ApplicationId "{{D3J0UMAN-TODO-LIST-APP-GUID}}"
#endif

[Setup]
; Identifiant unique pour l'application
AppId={#ApplicationId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\{#MyAppName}
PrivilegesRequired=lowest
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Répertoire où le fichier d'installation (Setup.exe) sera généré
OutputDir=installer_output
OutputBaseFilename=Setup_Djouman_v{#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile=assets\icons\app_icon.ico
UninstallDisplayIcon={app}\Djouman.exe
ArchitecturesInstallIn64BitMode=x64os
ArchitecturesAllowed=x64os

; Langue du programme d'installation
[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart"; Description: "Lancer Djouman automatiquement au démarrage de Windows"; GroupDescription: "Options de démarrage:"; Flags: unchecked

[Files]
; Inclusion du binaire généré par PyInstaller
Source: "{#AppBinary}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Désinstaller {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Clé de registre pour le démarrage automatique au boot si l'utilisateur coche la case
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#MyAppName}"; ValueData: """{app}\{#MyAppExeName}"""; Tasks: autostart; Flags: uninsdeletevalue

[Run]
; Option pour lancer l'application immédiatement après l'installation
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
