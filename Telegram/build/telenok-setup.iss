; Telenok's installer for Windows. Telegram's own setup.iss next to it is not used.
;
;   ISCC /DTelenokExe=<Telenok.exe> /DTelenokUpdater=<Updater.exe> /DTelenokVersion=0.1.0 /DTelenokOut=<folder> telenok-setup.iss
;
; For one person, without administrator's rights. The app keeps its data next to itself, in tdata: a setup over
; the installed one doesn't touch it, an uninstall leaves it unless the person says to delete it.

#define TelenokName "Телёнок"
#define TelenokFolder "Telenok"

[Setup]
; The same as AppId in SourceFiles/core/version.h.
AppId={{AE7958A1-F883-4B41-8C34-35B08DEF37FE}
AppName={#TelenokName}
AppVersion={#TelenokVersion}
AppVerName={#TelenokName} {#TelenokVersion}
AppPublisher=Telenok
AppPublisherURL=https://telenok.me
VersionInfoVersion={#TelenokVersion}.0
VersionInfoProductName=Telenok
VersionInfoDescription=Telenok Setup
DefaultDirName={userappdata}\{#TelenokFolder}
; The one place for everybody: the app looks for its data there too.
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#TelenokOut}
OutputBaseFilename=Telenok-setup-x64
SetupIconFile=..\Resources\art\icon256.ico
UninstallDisplayName={#TelenokName}
UninstallDisplayIcon={app}\Telenok.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Not Restart Manager: it may close more than the app. PrepareToInstall asks the app to quit.
CloseApplications=no
RestartApplications=no

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
ru.DeleteData=Удалить с этого компьютера и данные Телёнка: вход в аккаунты и сохранённые файлы?%n%nЕсли оставить, после новой установки входить заново не придётся.
ru.CloseApp=Закройте Телёнок и запустите установку ещё раз.
en.CloseApp=Close Telenok and run the installer again.
en.DeleteData=Also delete Telenok's data from this computer: the signed-in accounts and saved files?%n%nIf you keep it, you won't have to sign in again after a new installation.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#TelenokExe}"; DestDir: "{app}"; DestName: "Telenok.exe"; Flags: ignoreversion
Source: "{#TelenokUpdater}"; DestDir: "{app}"; DestName: "Updater.exe"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#TelenokName}"; Filename: "{app}\Telenok.exe"
Name: "{userdesktop}\{#TelenokName}"; Filename: "{app}\Telenok.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Telenok.exe"; Description: "{cm:LaunchProgram,{#TelenokName}}"; Flags: nowait postinstall skipifsilent

[Code]
// The file of a running app can't be opened to write.
function IsRunning(Path: String): Boolean;
var
  Stream: TFileStream;
begin
  Result := False;
  if FileExists(Path) then
  begin
    try
      Stream := TFileStream.Create(Path, fmOpenReadWrite or fmShareExclusive);
      Stream.Free;
    except
      Result := True;
    end;
  end;
end;

// A running app is asked to quit, as the uninstaller does.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
  Tries: Integer;
begin
  Result := '';
  if IsRunning(ExpandConstant('{app}\Telenok.exe')) then
  begin
    // Nobody waits for this process: with an app that hangs it would never end.
    Exec(ExpandConstant('{app}\Telenok.exe'), '-noupdate -quit', '', SW_HIDE, ewNoWait, ResultCode);
    Tries := 0;
    while (Tries < 75) and IsRunning(ExpandConstant('{app}\Telenok.exe')) do
    begin
      Sleep(200);
      Tries := Tries + 1;
    end;
    // It hangs: only Telenok is closed by force, nobody else who reads its file.
    if Tries = 75 then
    begin
      Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im Telenok.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
      Tries := 0;
      while (Tries < 25) and IsRunning(ExpandConstant('{app}\Telenok.exe')) do
      begin
        Sleep(200);
        Tries := Tries + 1;
      end;
    end;
    if IsRunning(ExpandConstant('{app}\Telenok.exe')) then
      Result := CustomMessage('CloseApp');
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ResultCode: Integer;
  Tries: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    // A running app would keep its file (and a downloaded update would start it again). It is asked to quit, then it cleans up the autostart and the links.
    Exec(ExpandConstant('{app}\Telenok.exe'), '-noupdate -quit', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    Tries := 0;
    while (Tries < 50) and IsRunning(ExpandConstant('{app}\Telenok.exe')) do
    begin
      Sleep(200);
      Tries := Tries + 1;
    end;
    Exec(ExpandConstant('{app}\Telenok.exe'), '-cleanup', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end;
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
  begin
    if MsgBox(CustomMessage('DeleteData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      DelTree(ExpandConstant('{app}\tdata'), True, True, True);
      DelTree(ExpandConstant('{app}\tupdates'), True, True, True);
      DelTree(ExpandConstant('{app}\DebugLogs'), True, True, True);
      DeleteFile(ExpandConstant('{app}\log.txt'));
      RemoveDir(ExpandConstant('{app}'));
    end;
  end;
end;
