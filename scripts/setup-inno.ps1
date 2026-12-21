# Pin the compiler and verify it before running the per-user installer on Windows CI.
$ErrorActionPreference = 'Stop'
$source = 'https://github.com/jrsoftware/issrc/releases/download/is-6_7_3/innosetup-6.7.3.exe'
$sha = '9c73c3bae7ed48d44112a0f48e66742c00090bdb5bef71d9d3c056c66e97b732'
$installer = Join-Path $env:RUNNER_TEMP 'innosetup.exe'
$dest = Join-Path $env:RUNNER_TEMP 'inno'
Invoke-WebRequest -Uri $source -OutFile $installer -MaximumRetryCount 3
if ((Get-FileHash $installer -Algorithm SHA256).Hash -ne $sha) { throw 'Inno Setup checksum mismatch' }
$arguments = "/CURRENTUSER /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /DIR=""$dest"""
$process = Start-Process -FilePath $installer -ArgumentList $arguments -PassThru -Wait
if ($process.ExitCode -ne 0 -or !(Test-Path "$dest\ISCC.exe")) { throw 'Inno Setup unavailable' }
Add-Content -Path $env:GITHUB_ENV -Value "ISCC=$dest\ISCC.exe" -Encoding utf8
