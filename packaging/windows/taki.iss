; Compile only after tools/build_windows.py audits the onedir bundle.
#ifndef AppVersion
  #error AppVersion must be supplied by the release builder
#endif
#ifndef BundleDir
  #error BundleDir must be supplied by the release builder
#endif
#ifndef OutputDir
  #error OutputDir must be supplied by the release builder
#endif

[Setup]
AppId={{93B54457-47FC-4BF7-9555-69425A0BDFF2}
AppName=Taki
AppVersion={#AppVersion}
AppPublisher=Taki
DefaultDirName={localappdata}\Programs\Taki
DefaultGroupName=Taki
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#OutputDir}
OutputBaseFilename=TakiSetup-{#AppVersion}
SetupIconFile=artwork\taki.ico
UninstallDisplayIcon={app}\Taki.exe
WizardStyle=modern
WizardImageFile=artwork\wizard.png
WizardSmallImageFile=artwork\wizard-small.png
WizardImageStretch=yes
WizardImageBackColor=$282C22
WizardSmallImageBackColor=$282C22
WizardResizable=no
DisableWelcomePage=no
DisableProgramGroupPage=yes
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
SetupLogging=yes
InfoBeforeFile=FIRST_RUN.txt

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Messages]
spanish.WelcomeLabel1=Un poco más de calma en tu escritorio.
spanish.WelcomeLabel2=Taki reúne tu escritorio y tu isla en un solo asistente.%n%nElige cómo quieres verlo. Tus ajustes y datos personales se conservan al actualizar.
spanish.FinishedHeadingLabel=Taki está listo.
spanish.FinishedLabel=Encuentra Taki en la bandeja del sistema. Desde ahí puedes mostrar tus vistas, ajustar el micrófono o salir.

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"; Flags: unchecked
Name: "startup"; Description: "Iniciar Taki con Windows, en segundo plano"; GroupDescription: "Inicio automático:"; Flags: unchecked

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Taki"; Filename: "{app}\Taki.exe"; Parameters: "{code:ViewArguments}"
Name: "{autodesktop}\Taki"; Filename: "{app}\Taki.exe"; Parameters: "{code:ViewArguments}"; Tasks: desktopicon
Name: "{userstartup}\Taki"; Filename: "{app}\Taki.exe"; Parameters: "--background"; Tasks: startup

[InstallDelete]
; Remove only installer-owned shortcuts when an option is cleared on upgrade.
Type: files; Name: "{userstartup}\Taki.lnk"; Tasks: not startup
Type: files; Name: "{autodesktop}\Taki.lnk"; Tasks: not desktopicon

[Run]
Filename: "{app}\Taki.exe"; Parameters: "{code:ViewArguments}"; Description: "Abrir Taki"; Flags: nowait postinstall skipifsilent

[Code]
var
  ViewPage: TInputOptionWizardPage;

procedure InitializeWizard;
begin
  ViewPage := CreateInputOptionPage(wpSelectDir,
    'Tu espacio, a tu manera', '¿Cómo quieres abrir Taki?',
    'Puedes cambiar de vista después desde la bandeja del sistema.', True, False);
  ViewPage.Add('Escritorio: la experiencia completa');
  ViewPage.Add('Isla: compacta, siempre a mano');
  ViewPage.Add('Ambos: escritorio e isla');
  ViewPage.Add('En segundo plano: solo la bandeja');
  ViewPage.SelectedValueIndex := StrToIntDef(GetPreviousData('InitialView', '2'), 2);
  if (ViewPage.SelectedValueIndex < 0) or (ViewPage.SelectedValueIndex > 3) then
    ViewPage.SelectedValueIndex := 2;
end;

function ViewArguments(Param: String): String;
begin
  case ViewPage.SelectedValueIndex of
    0: Result := '--initial-view escritorio';
    1: Result := '--initial-view isla';
    3: Result := '--initial-view fondo';
  else
    Result := '--initial-view ambos';
  end;
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  SetPreviousData(PreviousDataKey, 'InitialView', IntToStr(ViewPage.SelectedValueIndex));
end;
