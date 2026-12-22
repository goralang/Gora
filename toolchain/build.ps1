# Run from Developer PowerShell. -Sdk is reserved for clean, verified CI trees.
param([string]$Sdk, [string]$Evidence)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$cc = if ($env:CLANG) { $env:CLANG } else { 'clang.exe' }
$arch = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
$cpu = switch ($arch) {
    'X64' { 'x86_64' }
    'Arm64' { 'aarch64' }
    default { throw "Unsupported architecture $arch" }
}
$target = "--target=$cpu-pc-windows-msvc"
$work = $null
Push-Location $root
try {
    if ($Sdk) {
        $mode = 'sdk'
        $dir = (Resolve-Path -LiteralPath $Sdk).Path
        $log = (Resolve-Path -LiteralPath $Evidence).Path
        $lib = "$dir\internal\llvm"
        if ((Test-Path "$dir\gorac.exe") -or (Test-Path "$lib\host.o")) { throw 'SDK staging directory is not clean' }
        $source = "$dir\examples\gorac.gr"
        $hostArgs = @("$dir\bootstrap\host.c")
    } else {
        $mode = 'source'
        $version = (Get-Content VERSION -Raw).Trim()
        if ($version -cnotmatch '^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$') { throw 'Invalid VERSION' }
        $rev = git rev-parse --verify HEAD
        if ($LASTEXITCODE -or $rev -cnotmatch '^[0-9a-f]{40}$') { throw 'Git revision unavailable' }
        $changes = git status --porcelain
        if ($LASTEXITCODE) { throw 'Cannot check Git state' }
        $version += '-dev+g' + $rev.Substring(0,12)
        if ($changes) { $version += '.dirty' }
        $archive = "$root\toolchain\seed.ll.gz"
        $pin = Get-Content toolchain\seed.json -Raw | ConvertFrom-Json
        if ((Get-FileHash -Algorithm SHA256 $archive).Hash -ne $pin.archive) { throw 'Wrong LLVM seed archive' }
        $dir = "$root\dist\gorac.$([guid]::NewGuid().ToString('N'))"
        $log = "$dir\evidence"
        $lib = "$dir\internal\llvm"
        [void][IO.Directory]::CreateDirectory($dir)
        $work = $dir
        foreach ($path in $lib, $log, "$dir\bootstrap") { [void][IO.Directory]::CreateDirectory($path) }
        Copy-Item toolchain\seed.json "$dir\bootstrap\"
        $out = [IO.File]::Create("$dir\bootstrap\seed.ll")
        try {
            foreach ($name in 'runtime', 'values', 'windows') {
                Copy-Item "internal\llvm\$name.ll" "$lib\"
                $bytes = [IO.File]::ReadAllBytes("$lib\$name.ll")
                $out.Write($bytes,0,$bytes.Length)
            }
            $infile = [IO.File]::OpenRead($archive)
            try {
                $zip = [IO.Compression.GZipStream]::new($infile, [IO.Compression.CompressionMode]::Decompress)
                try { $zip.CopyTo($out) } finally { $zip.Dispose() }
            } finally { $infile.Dispose() }
        } finally { $out.Dispose() }
        $source = "$root\examples\gorac.gr"
        $metadata = @("#define GORA_VERSION `"$version`"", "#define GORA_REVISION `"$rev`"")
        [IO.File]::WriteAllLines("$dir\version.h", [string[]]$metadata, [Text.Encoding]::ASCII)
        $hostArgs = @('-include', "$dir\version.h", 'toolchain\host.c')
    }
    & $cc $target -D_CRT_SECURE_NO_WARNINGS -std=c11 -O1 -c @hostArgs -o "$lib\host.o"
    if ($LASTEXITCODE) { throw 'Host compilation failed' }
    & $cc $target -Wno-override-module -O1 '-Wl,/STACK:16777216' '-Wl,/Brepro' "$dir\bootstrap\seed.ll" "$lib\host.o" -o "$dir\stage0.exe"
    if ($LASTEXITCODE) { throw 'Seed compilation failed' }
    $driverArgs = @('run', "$PSScriptRoot\rebuild.gr", '--', $dir, $source, $log, $mode)
    & "$dir\stage0.exe" @driverArgs
    if ($LASTEXITCODE) { throw 'Bootstrap verification failed' }
    if ($work) {
        foreach ($path in 'dist\sdk\internal\llvm', 'dist\build-evidence') {
            New-Item -ItemType Directory -Force -Path $path | Out-Null
        }
        Move-Item "$log\*.ll", "$log\manifest.json" dist\build-evidence\ -Force
        Move-Item "$lib\*.ll", "$lib\host.o" dist\sdk\internal\llvm\ -Force
        Move-Item "$dir\gorac.exe" dist\sdk\gorac.exe -Force
    }
} finally {
    Pop-Location
    if ($work) { Remove-Item -LiteralPath $work -Recurse -Force }
}
