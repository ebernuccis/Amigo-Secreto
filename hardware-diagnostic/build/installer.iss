; ═══════════════════════════════════════════════════════════════════════════
;  Hardware Diagnostic System — Inno Setup Installer Script
;
;  Genera un instalador .exe profesional con:
;    - Asistente de instalación
;    - Acceso directo en escritorio y menú inicio
;    - Registro en "Agregar o quitar programas"
;    - Desinstalador limpio
;
;  Requisitos: Inno Setup 6.x  →  https://jrsoftware.org/isinfo.php
;
;  Compilar:
;    ISCC.exe build\installer.iss
;    (O desde la GUI de Inno Setup abriendo este archivo)
; ═══════════════════════════════════════════════════════════════════════════

#define AppName        "Hardware Diagnostic System"
#define AppVersion     "1.0.0"
#define AppPublisher   "Hardware Diagnostic"
#define AppURL         "https://github.com/ebernuccis/Amigo-Secreto"
#define AppExeName     "HardwareDiagnostic.exe"
#define SourceDir      "..\dist\HardwareDiagnostic"
#define OutputDir      "..\dist"
#define SetupName      "HardwareDiagnostic_v1.0.0_Setup"

[Setup]
; Identificadores únicos — regenerar con Tools > Generate GUID en Inno Setup IDE
AppId={{A7F3E92B-4D18-4C2A-B3F0-1D2E5A8C9B7F}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
AppUpdatesURL={#AppURL}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
AllowNoIcons=yes
LicenseFile=..\LICENSE
OutputDir={#OutputDir}
OutputBaseFilename={#SetupName}
SetupIconFile=assets\icon.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest           ; No requiere admin si instala en AppData
PrivilegesRequiredOverridesAllowed=dialog
; Requisitos mínimos
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Desinstalar
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}

[Languages]
Name: "spanish";  MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english";  MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon";    Description: "{cm:CreateDesktopIcon}";   GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "startmenuicon";  Description: "Crear acceso directo en Menú Inicio"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
; Todos los archivos del bundle PyInstaller
Source: "{#SourceDir}\*";    DestDir: "{app}";   Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; Menú Inicio
Name: "{group}\{#AppName}";         Filename: "{app}\{#AppExeName}";  Comment: "Diagnóstico y mejoras de hardware"
Name: "{group}\Desinstalar {#AppName}"; Filename: "{uninstallexe}"

; Escritorio (opcional)
Name: "{autodesktop}\{#AppName}";   Filename: "{app}\{#AppExeName}";  Tasks: desktopicon;  Comment: "Hardware Diagnostic System"

[Run]
; Ofrecer ejecutar la aplicación al terminar la instalación
Filename: "{app}\{#AppExeName}";    Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}";   Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Limpiar base de datos generada por el usuario al desinstalar
Type: filesandordirs;  Name: "{app}\data"

[Registry]
; Registrar en "Agregar o quitar programas"
Root: HKCU; Subkey: "Software\{#AppPublisher}\{#AppName}"; ValueType: string; ValueName: "InstallPath"; ValueData: "{app}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\{#AppPublisher}\{#AppName}"; ValueType: string; ValueName: "Version";     ValueData: "{#AppVersion}"

[Code]
// Verificar que Windows 10+ esté instalado
function InitializeSetup(): Boolean;
var
  OSVersion: TWindowsVersion;
begin
  GetWindowsVersionEx(OSVersion);
  if OSVersion.Major < 10 then begin
    MsgBox('Hardware Diagnostic System requiere Windows 10 o superior.', mbError, MB_OK);
    Result := False;
  end else
    Result := True;
end;
