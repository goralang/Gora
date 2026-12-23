[Setup]
AppId=org.goralang.gorac
AppName=Gora
AppVersion={#Version}
AppPublisher=Gora contributors
AppPublisherURL=https://github.com/goralang/Gora
DefaultDirName={localappdata}\Programs\Gora
PrivilegesRequired=lowest
ArchitecturesAllowed={#Arch}
ArchitecturesInstallIn64BitMode={#Arch}
DisableProgramGroupPage=yes
DisableDirPage=no
UsePreviousAppDir=yes
ChangesEnvironment=not VerifyGora
Uninstallable=not VerifyGora
CreateUninstallRegKey=not VerifyGora
Compression=lzma2
SolidCompression=yes

[Files]
Source: "{#SourceRoot}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{userprograms}\Gora\Gora SDK"; Filename: "{app}"; Check: not VerifyGora

[Code]
function VerifyGora: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/VERIFYGORA') = 0 then Result := True;
end;

const
  OwnerKey = 'Software\Gora\Installer';
  EnvKey = 'Environment';
  { Query the original type without expanding any existing %VARIABLE% values. }
  StringTypesNoExpand = $10000006;

function PathValueType(Key: Integer; SubKey, Name: String; Flags: DWORD;
  var Kind: DWORD; Data, Size: UINT_PTR): Integer;
  external 'RegGetValueW@advapi32.dll stdcall';

function ExpandVariables(Source, Buffer: String; Count: DWORD): DWORD;
  external 'ExpandEnvironmentStringsW@kernel32.dll stdcall';

function ReadPath(var Value: String; var Kind: DWORD): Boolean;
var
  Status: Integer;
begin
  Value := '';
  Status := PathValueType(HKCU, EnvKey, 'Path', StringTypesNoExpand, Kind, 0, 0);
  if Status = 2 then begin
    Kind := 0;
    Result := True;
  end else
    Result := (Status = 0) and RegQueryStringValue(HKCU, EnvKey, 'Path', Value);
end;

function WritePath(Value: String; Kind: DWORD): Boolean;
begin
  if Kind = 1 then
    Result := RegWriteStringValue(HKCU, EnvKey, 'Path', Value)
  else
    Result := RegWriteExpandStringValue(HKCU, EnvKey, 'Path', Value);
end;

function DirectoryName(Value: String): String;
var
  Buffer: String;
  Count: DWORD;
begin
  Value := RemoveQuotes(Trim(Value));
  if Pos('%', Value) <> 0 then begin
    SetLength(Buffer, 32768);
    Count := ExpandVariables(Value, Buffer, Length(Buffer));
    if (Count > 0) and (Count <= Length(Buffer)) then
      Value := Copy(Buffer, 1, Count - 1);
  end;
  StringChangeEx(Value, '/', '\', True);
  Result := RemoveBackslashUnlessRoot(Value);
end;

{ Match whole entries. Only exact installer-written text is eligible for removal. }
function FindEntry(Value, Dir: String; Exact: Boolean): Integer;
var
  First, I: Integer;
  Item: String;
begin
  Result := 0;
  First := 1;
  Value := Value + ';';
  for I := 1 to Length(Value) do begin
    if Value[I] = ';' then begin
      Item := Copy(Value, First, I - First);
      if (Exact and (Item = Dir)) or
         ((not Exact) and (CompareText(DirectoryName(Item), Dir) = 0)) then begin
        Result := First;
        Exit;
      end;
      First := I + 1;
    end;
  end;
end;

function AddToPath(Dir: String): Boolean;
var
  Value, Mode: String;
  Kind: DWORD;
begin
  Result := False;
  if (Pos(';', Dir) <> 0) or (Pos('%', Dir) <> 0) then Exit;
  if not ReadPath(Value, Kind) then Exit;
  Result := True;
  if FindEntry(Value, Dir, False) <> 0 then Exit;

  { Remember whether a separator or the value itself was created. Reinstalling
    never takes ownership of a pre-existing entry or drops an existing marker. }
  Result := False;
  Mode := 'trailing';
  if Kind = 0 then Mode := 'created'
  else if Value = '' then Mode := 'empty'
  else if (Copy(Value, Length(Value), 1) <> ';') then begin
    Mode := 'separator';
    Value := Value + ';';
  end;
  if Length(Value) + Length(Dir) >= 32767 then Exit;
  if not RegWriteStringValue(HKCU, OwnerKey, Dir, Mode) then Exit;
  Result := WritePath(Value + Dir, Kind);
  if not Result then RegDeleteValue(HKCU, OwnerKey, Dir);
end;

procedure RemoveFromPath(Dir: String);
var
  Value, Mode: String;
  Kind: DWORD;
  Start: Integer;
begin
  if not RegQueryStringValue(HKCU, OwnerKey, Dir, Mode) then Exit;
  if not ReadPath(Value, Kind) then Exit;
  Start := FindEntry(Value, Dir, True);
  if Start > 0 then begin
    if (Start > 1) and ((Mode = 'separator') or
       ((Mode <> 'trailing') and (Start + Length(Dir) > Length(Value)))) then
      Delete(Value, Start - 1, Length(Dir) + 1)
    else
      Delete(Value, Start, Length(Dir) + 1);
    if (Value = '') and (Mode = 'created') then begin
      if not RegDeleteValue(HKCU, EnvKey, 'Path') then Exit;
    end else if not WritePath(Value, Kind) then Exit;
  end;
  RegDeleteValue(HKCU, OwnerKey, Dir);
  RegDeleteKeyIfEmpty(HKCU, OwnerKey);
  RegDeleteKeyIfEmpty(HKCU, 'Software\Gora');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and (not VerifyGora) then
    if not AddToPath(ExpandConstant('{app}')) then
      SuppressibleMsgBox('Could not update your user PATH. Add the Gora directory manually.',
        mbInformation, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;
