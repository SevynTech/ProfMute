; ProfMute installer (Inno Setup 6). Built by build_dist.py from the files in dist\ProfMute:
;   ISCC /DAppVersion=<version> /DSubSyncVersion=<version> /DSubSyncSetup=<path> installer\ProfMute.iss
;
; It installs for the current user only, without administrator rights, because ProfMute writes
; next to its own exe: the Python environment, the logs, the settings and the editable lists.
;
; SubSync (which puts subtitles in step with their movie) comes with it: its own installer is inside this one and
; runs silently when SubSync is missing or older than the version inside. It stays a program of its own, with its
; own Start menu entry. When ProfMute installed it, ProfMute's uninstaller offers to remove it too (unticked).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SubSyncVersion
  #define SubSyncVersion "0.0.0"
#endif
#ifndef SubSyncSetup
  #define SubSyncSetup "..\..\SubSync\dist\SubSync-Setup-" + SubSyncVersion + ".exe"
#endif

[Setup]
AppId={{6E1C0B7A-93D4-4F5E-8A27-51B9C2D7E4A3}
AppName=ProfMute
AppVersion={#AppVersion}
AppPublisher=SevynTech
AppPublisherURL=https://github.com/SevynTech/ProfMute
AppSupportURL=https://github.com/SevynTech/ProfMute/issues
DefaultDirName={autopf}\ProfMute
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
; held by an open ProfMute window (profmute_gui.main): setup and uninstall ask to close ProfMute first
AppMutex=SevynTech.ProfMute
; Redirection Guard is inherited by the download step below, where uv makes a folder link for
; Python and would then be refused access to its own link (error 448). The guard protects
; installers that run as administrator; this one never does, so nothing is given up.
RedirectionGuard=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=ProfMute-Setup-{#AppVersion}
SetupIconFile=..\profmute.ico
UninstallDisplayIcon={app}\ProfMute.exe
UninstallDisplayName=ProfMute
VersionInfoVersion={#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; the libraries downloaded at the end of the installation (SubSync's, about 1.7 GB, counted by its installer)
ExtraDiskSpaceRequired=2500000000

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked
Name: "subsyncicon"; Description: "Create a desktop shortcut for &SubSync too (it can also be used on its own)"; GroupDescription: "Shortcuts:"; Check: SubSyncNeeded

[Files]
Source: "..\dist\ProfMute\*"; DestDir: "{app}"; Excludes: "words.txt,models.txt,voice-models.txt"; Flags: recursesubdirs ignoreversion
; the lists people edit: never overwritten when a newer version is installed over an old one, and kept when
; ProfMute is uninstalled (unless "Remove everything" is ticked then), so a reinstall finds them again
Source: "..\dist\ProfMute\words.txt"; DestDir: "{app}"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "..\dist\ProfMute\models.txt"; DestDir: "{app}"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "..\dist\ProfMute\voice-models.txt"; DestDir: "{app}"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "{#SubSyncSetup}"; DestDir: "{tmp}"; DestName: "SubSync-Setup.exe"; Flags: deleteafterinstall; Check: SubSyncNeeded

[Icons]
Name: "{autoprograms}\ProfMute"; Filename: "{app}\ProfMute.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\ProfMute"; Filename: "{app}\ProfMute.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[InstallDelete]
; installing over an older version: make the step below check the libraries again
Type: files; Name: "{app}\.venv\profmute-ready"

[Run]
Filename: "{app}\ProfMute.exe"; Parameters: "--setup"; StatusMsg: "Downloading Python and the speech recognition and voice removal libraries, about 4.7 GB..."; Flags: waituntilterminated; BeforeInstall: Downloading(True); AfterInstall: Downloading(False)
Filename: "{tmp}\SubSync-Setup.exe"; Parameters: "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART {code:SubSyncTasks}"; StatusMsg: "Installing SubSync {#SubSyncVersion}, which puts subtitles in step with their movie. It downloads about 1.5 GB of libraries, which takes a few minutes..."; Flags: waituntilterminated; Check: SubSyncNeeded; BeforeInstall: Downloading(True); AfterInstall: SubSyncInstalled
Filename: "{app}\ProfMute.exe"; Description: "Open ProfMute now"; Flags: nowait postinstall skipifsilent

[Code]
const
  SubSyncKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{DC677040-BD60-4974-AA40-88BB3B43C18D}_is1';
  OwnKey = 'Software\SevynTech\ProfMute';

var
  SubSyncBefore: String;       // the SubSync version installed before this installer ran ('' = none)
  RemoveSubSync: Boolean;

function SubSyncVersionNow(): String;
begin
  if not RegQueryStringValue(HKCU, SubSyncKey, 'DisplayVersion', Result) then
    Result := '';
end;

// "1.7.0" < "1.8.0": compared part by part, as numbers
function OlderThan(A, B: String): Boolean;
var
  X, Y: Integer;
  PA, PB: String;
begin
  Result := False;
  while (A <> '') or (B <> '') do
  begin
    X := Pos('.', A); if X = 0 then begin PA := A; A := ''; end else begin PA := Copy(A, 1, X - 1); Delete(A, 1, X); end;
    Y := Pos('.', B); if Y = 0 then begin PB := B; B := ''; end else begin PB := Copy(B, 1, Y - 1); Delete(B, 1, Y); end;
    if StrToIntDef(PA, 0) < StrToIntDef(PB, 0) then begin Result := True; Exit; end;
    if StrToIntDef(PA, 0) > StrToIntDef(PB, 0) then Exit;
  end;
end;

function InitializeSetup(): Boolean;
begin
  SubSyncBefore := SubSyncVersionNow();
  Result := True;
end;

// asked when it is needed, not once at the start: FamilyCut's installer may have just put it in
function SubSyncNeeded(): Boolean;
var
  Now: String;
begin
  Now := SubSyncVersionNow();
  Result := (Now = '') or OlderThan(Now, '{#SubSyncVersion}');
end;

function SubSyncTasks(Param: String): String;
begin
  if WizardIsTaskSelected('subsyncicon') then
    Result := '/TASKS="desktopicon"'
  else
    Result := '';
end;

// The download can take minutes and reports no percentage: keep the bar moving so it does not look stuck.
procedure Downloading(Busy: Boolean);
begin
  if Busy then
    WizardForm.ProgressGauge.Style := npbstMarquee
  else
    WizardForm.ProgressGauge.Style := npbstNormal;
end;

// SubSync was not on this PC before: ProfMute installed it, so ProfMute's uninstaller may offer to remove it.
procedure SubSyncInstalled();
begin
  Downloading(False);
  if (SubSyncBefore = '') and (SubSyncVersionNow() <> '') then
    RegWriteStringValue(HKCU, OwnKey, 'InstalledSubSync', '1');
end;

// Uninstalling: by default the word list, model lists, settings and logs stay, for a later install.
// "Remove everything" (unticked unless chosen) takes those too, and the Whisper models ProfMute downloaded into
// the user's Hugging Face folder (%USERPROFILE%\.cache\huggingface\hub\models--Systran--faster-whisper-*).
// Asked right after Windows' own "Are you sure you want to remove ProfMute?", before anything is removed.
function AskRemoveEverything(OfferSubSync: Boolean): Boolean;
var
  Form: TSetupForm;
  Intro, Note, Note2: TNewStaticText;
  Box, Box2: TNewCheckBox;
  OkButton: TNewButton;
  H: Integer;
begin
  H := 204;
  if OfferSubSync then H := 284;
  Form := CreateCustomForm(ScaleX(520), ScaleY(H), False, True);
  try
    Form.Caption := 'Uninstall ProfMute';
    Intro := TNewStaticText.Create(Form);
    Intro.Parent := Form;
    Intro.AutoSize := False;
    Intro.WordWrap := True;
    Intro.SetBounds(ScaleX(16), ScaleY(14), Form.ClientWidth - ScaleX(32), ScaleY(44));
    Intro.Caption := 'ProfMute and everything it downloaded into its folder will be removed. Your word list, '
      + 'settings, logs and what it heard for each edition are kept, so installing ProfMute again picks them up.';
    Box := TNewCheckBox.Create(Form);
    Box.Parent := Form;
    Box.SetBounds(ScaleX(16), ScaleY(66), Form.ClientWidth - ScaleX(32), ScaleY(20));
    Box.Caption := 'Remove everything';
    Box.Checked := False;
    Note := TNewStaticText.Create(Form);
    Note.Parent := Form;
    Note.AutoSize := False;
    Note.WordWrap := True;
    Note.SetBounds(ScaleX(34), ScaleY(88), Form.ClientWidth - ScaleX(50), ScaleY(72));
    Note.Caption := 'Also your word list, settings, logs and what it heard in ProfMute''s folder, and the Whisper '
      + 'speech models it downloaded (about 3 GB, in your user folder; SubSync downloads one again if it needs it). '
      + 'Your ProfMute Editions and clean subtitles are never removed.';
    Box2 := TNewCheckBox.Create(Form);
    if OfferSubSync then
    begin
      Box2.Parent := Form;
      Box2.SetBounds(ScaleX(16), ScaleY(164), Form.ClientWidth - ScaleX(32), ScaleY(20));
      Box2.Caption := 'Also remove SubSync';
      Box2.Checked := False;
      Note2 := TNewStaticText.Create(Form);
      Note2.Parent := Form;
      Note2.AutoSize := False;
      Note2.WordWrap := True;
      Note2.SetBounds(ScaleX(34), ScaleY(186), Form.ClientWidth - ScaleX(50), ScaleY(44));
      Note2.Caption := 'ProfMute installed SubSync, which also works on its own (FamilyCut uses it too). Leave '
        + 'this unticked to keep using it.';
    end;
    OkButton := TNewButton.Create(Form);
    OkButton.Parent := Form;
    OkButton.Caption := 'Continue';
    OkButton.ModalResult := mrOk;
    OkButton.Default := True;
    OkButton.Cancel := True;
    OkButton.SetBounds(Form.ClientWidth - ScaleX(96), Form.ClientHeight - ScaleY(36), ScaleX(80), ScaleY(25));
    Form.ActiveControl := OkButton;
    Form.ShowModal();
    Result := Box.Checked;
    RemoveSubSync := OfferSubSync and Box2.Checked;
  finally
    Form.Free();
  end;
end;

var
  RemoveEverything: Boolean;

// Only what the program itself writes, by name, and then its folder if nothing else is in it: the folder was chosen
// by the user, so it may hold things of theirs (an edition saved there, say).
procedure RemoveOwnFiles();
var
  App: String;
begin
  App := AddBackslash(ExpandConstant('{app}'));
  DelTree(App + 'log', True, True, True);
  DelTree(App + 'review', True, True, True);
  DeleteFile(App + 'profmute_gui.json');
  DeleteFile(App + 'words.txt');
  DeleteFile(App + 'models.txt');
  DeleteFile(App + 'voice-models.txt');
  DeleteFile(App + 'waiting.json');
  RemoveDir(ExpandConstant('{app}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  FindRec: TFindRec;
  Hub, Mark, Uninstaller: String;
  Code: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    RemoveSubSync := False;
    RemoveEverything := not UninstallSilent and
      AskRemoveEverything(RegQueryStringValue(HKCU, OwnKey, 'InstalledSubSync', Mark) and (Mark = '1')
                          and (SubSyncVersionNow() <> ''));
  end;
  if CurUninstallStep <> usPostUninstall then
    Exit;
  if RemoveSubSync and RegQueryStringValue(HKCU, SubSyncKey, 'UninstallString', Uninstaller) then
    Exec(RemoveQuotes(Uninstaller), '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code);
  if RemoveSubSync or (SubSyncVersionNow() = '') then
    RegDeleteKeyIncludingSubkeys(HKCU, OwnKey);
  if not RemoveEverything then
    Exit;
  RemoveOwnFiles();
  Hub := ExpandConstant('{%USERPROFILE}') + '\.cache\huggingface\hub\';
  if FindFirst(Hub + 'models--Systran--faster-whisper-*', FindRec) then
  try
    repeat
      DelTree(Hub + FindRec.Name, True, True, True);
    until not FindNext(FindRec);
  finally
    FindClose(FindRec);
  end;
end;

[UninstallDelete]
; what ProfMute downloaded or wrote by itself. Kept: the log folder (the user's records), the review folder (what
; it heard for each edition, with your answers), the settings and the
; edited lists. "Remove everything" in the uninstaller removes those too (see [Code]).
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\voice-models"
Type: filesandordirs; Name: "{app}\speak-models"
Type: filesandordirs; Name: "{app}\speak_stubs\tn\__pycache__"
Type: filesandordirs; Name: "{app}\speak_stubs\tn\chinese\__pycache__"
Type: filesandordirs; Name: "{app}\speak_stubs\tn\english\__pycache__"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\voice_separation\__pycache__"
Type: filesandordirs; Name: "{app}\launcher\__pycache__"
Type: files; Name: "{app}\setup-log.txt"
Type: files; Name: "{app}\checked-files.json"
Type: files; Name: "{app}\waiting.json"
