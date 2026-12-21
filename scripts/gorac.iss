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
UsePreviousAppDir=no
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
