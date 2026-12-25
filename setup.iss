[Setup]
AppId={{3B6E3C0D-5A0B-4C6E-9A5C-7F0E5B7A21D4}
AppName=K Music
AppVersion=1.0.0
AppPublisher=Klydo
AppPublisherURL=https://klydo-hub.vercel.app/k-music
DefaultDirName={localappdata}\Programs\Klydo\K Music
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
AppMutex=KlydoKMusic
OutputDir=dist
OutputBaseFilename=K-Music-Setup
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\K Music.exe
UninstallDisplayName=K Music
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
tr.NoWebView=K Music, Microsoft Edge WebView2 bileşenine ihtiyaç duyuyor ve bu bilgisayarda bulunamadı. Microsoft'un indirme sayfası açılsın mı?
en.NoWebView=K Music needs the Microsoft Edge WebView2 component, which was not found on this PC. Open Microsoft's download page?
tr.Blocked=Antivirüs programı K Music'i engelledi.
en.Blocked=The antivirus program blocked K Music.
tr.KeptOld=Önceki sürüm geri kondu, kullanmaya devam edebilirsin.
en.KeptOld=The previous version was put back and keeps working.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\K Music\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "THIRD-PARTY.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Klydo\K Music"; Filename: "{app}\K Music.exe"
Name: "{autodesktop}\K Music (Klydo)"; Filename: "{app}\K Music.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\K Music.exe"; Description: "{cm:LaunchProgram,K Music}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\K Music.exe"; Flags: nowait; Check: Relaunch

[Code]
function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;

function Has(Root: Integer; Key: String): Boolean;
var
  V: String;
begin
  Result := RegQueryStringValue(Root, Key + '\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', V) and (V <> '') and (V <> '0.0.0.0');
end;

function InitializeSetup: Boolean;
var
  I: Integer;
begin
  if Relaunch then for I := 1 to 50 do begin
    if not CheckForMutexes('KlydoKMusic') then Break;
    Sleep(200);
  end;
  Result := True;
end;

// The old version steps aside and comes back if the new one cannot open
procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
  Exe, Lib, Text: String;
begin
  Exe := ExpandConstant('{app}\K Music.exe'); Lib := ExpandConstant('{app}\_internal');
  if (CurStep = ssInstall) and FileExists(Exe) then begin
    DelTree(Lib + '.old', True, True, True); DeleteFile(Exe + '.old');
    RenameFile(Lib, Lib + '.old'); RenameFile(Exe, Exe + '.old');
  end;
  if CurStep = ssPostInstall then begin
    if not (Exec(Exe, '--check', '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0) and FileExists(Exe)) then begin
      Text := CustomMessage('Blocked');
      if FileExists(Exe + '.old') and DirExists(Lib + '.old') then begin
        DelTree(Lib, True, True, True); DeleteFile(Exe);
        if RenameFile(Lib + '.old', Lib) and RenameFile(Exe + '.old', Exe) then Text := Text + #13#10#13#10 + CustomMessage('KeptOld');
      end;
      MsgBox(Text, mbError, MB_OK);
    end;
    DelTree(Lib + '.old', True, True, True); DeleteFile(Exe + '.old');
    if not (Has(HKLM, 'SOFTWARE\WOW6432Node') or Has(HKCU, 'Software')) then
      if MsgBox(CustomMessage('NoWebView'), mbConfirmation, MB_YESNO) = IDYES then
        ShellExec('open', 'https://developer.microsoft.com/microsoft-edge/webview2/', '', '', SW_SHOWNORMAL, ewNoWait, Code);
  end;
end;
