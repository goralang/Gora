# Run only in Windows CI. Select the native compiler, including on Arm64.
$ErrorActionPreference = 'Stop'
$arch = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString().ToLowerInvariant()
$vswhere = Join-Path "${env:ProgramFiles(x86)}" 'Microsoft Visual Studio\Installer\vswhere.exe'
$install = & $vswhere -latest -products '*' -property installationPath
if (!$install) { throw 'Visual Studio installation not found' }
$dev = Join-Path $install 'Common7\Tools\VsDevCmd.bat'
$vars = & cmd.exe /d /c "call `"$dev`" -no_logo -arch=$arch -host_arch=$arch && set"
if ($LASTEXITCODE) { throw "Cannot initialize MSVC for $arch" }
foreach ($line in $vars) {
    if ($line -match '^(INCLUDE|LIB|LIBPATH|Path|VCToolsInstallDir|WindowsSdkDir|WindowsSDKVersion)=') {
        Add-Content -Path $env:GITHUB_ENV -Value $line -Encoding utf8
    }
}
Add-Content -Path $env:GITHUB_ENV -Value 'CXX=cl.exe' -Encoding utf8
