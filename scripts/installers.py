"""Build native installers from a verified SDK and test their payloads off-system."""

import hashlib
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess

FORMATS = {"linux": ("deb", "rpm"), "windows": ("exe",), "darwin": ("pkg",)}
RPM_CPU = {"amd64": "x86_64", "arm64": "aarch64"}


def names(version, host):
    system, cpu = host.split("/")
    return [f"gorac_{version}_{system}_{cpu}.{ext}" for ext in FORMATS[system]]


def package_version(version):
    # Keep prereleases below the corresponding stable version in both package managers.
    return version.removeprefix("v").replace("-", "~").replace("+", ".")


def run(*args, **kwargs):
    subprocess.run(args, check=True, timeout=180, **kwargs)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unix_tree(root, sdk, prefix):
    base = root / prefix
    shutil.copytree(sdk, base / "lib/gora")
    (base / "bin").mkdir()
    (base / "bin/gorac").symlink_to("../lib/gora/gorac")


def deb(work, sdk, version, cpu, output, dest):
    root = work / "debian"
    unix_tree(root, sdk, "usr")
    (root / "DEBIAN").mkdir()
    symbols = subprocess.check_output(["readelf", "--version-info", sdk / "gorac"], timeout=30)
    versions = re.findall(rb"GLIBC_(\d+(?:\.\d+)+)", symbols)
    if not versions:
        raise SystemExit("cannot determine minimum glibc for the Debian package")
    minimum = max(versions, key=lambda v: tuple(map(int, v.split(b".")))).decode("ascii")
    (root / "DEBIAN/control").write_text(f"""Package: gorac
Version: {package_version(version)}-1
Architecture: {cpu}
Section: devel
Priority: optional
Maintainer: Gora contributors <goralang@users.noreply.github.com>
Homepage: https://github.com/goralang/Gora
Depends: libc6 (>= {minimum})
Recommends: clang, binutils, libc6-dev
Description: Gora compiler, LLVM runtime, examples and offline bootstrap kit
""", encoding="ascii")
    run("dpkg-deb", "--root-owner-group", "--build", root, output)
    if subprocess.check_output(["dpkg-deb", "-f", output, "Architecture"]).strip() != cpu.encode():
        raise SystemExit("wrong Debian package architecture")
    run("dpkg-deb", "--extract", output, dest)
    return dest / "usr"


def rpm(work, sdk, version, cpu, output, dest):
    top = work / "rpmbuild"
    root = top / "SOURCES/tree"
    unix_tree(root, sdk, "usr")
    arch = RPM_CPU[cpu]
    spec = top / "gorac.spec"
    # The prebuilt compiler and host.o must survive packaging byte for byte.
    spec.write_text(f"""%global __os_install_post %{{nil}}
%global _build_id_links none
%global debug_package %{{nil}}
Name: gorac
Version: {package_version(version)}
Release: 1
Summary: Gora compiler and LLVM runtime
License: Apache-2.0
URL: https://github.com/goralang/Gora
Recommends: clang
Recommends: binutils
Recommends: glibc-devel

%description
The Gora compiler with examples, documentation and offline bootstrap kit.

%install
mkdir -p "%{{buildroot}}"
cp -a "%{{_sourcedir}}/tree/usr" "%{{buildroot}}/"

%files
%defattr(-,root,root,-)
/usr/bin/gorac
/usr/lib/gora
""", encoding="ascii")
    run("rpmbuild", "-bb", "--target", arch, "--define", f"_topdir {top}", "--define", f"_tmppath {work}", spec)
    built, = (top / "RPMS").rglob("*.rpm")
    if subprocess.check_output(["rpm", "-qp", "--qf", "%{ARCH}", built]) != arch.encode():
        raise SystemExit("wrong RPM package architecture")
    shutil.copyfile(built, output)
    dest.mkdir()
    with (work / "payload.cpio").open("w+b") as stream:
        run("rpm2cpio", output, stdout=stream)
        stream.seek(0)
        run("cpio", "-idm", "--no-absolute-filenames", stdin=stream, cwd=dest)
    return dest / "usr"


def macos(work, sdk, version, cpu, output, dest):
    root = work / "mac"
    unix_tree(root, sdk, "usr/local")
    component = work / "Gora.pkg"
    run("pkgbuild", "--root", root, "--identifier", "org.goralang.gorac",
        "--version", version[1:], "--install-location", "/", "--ownership", "recommended", component)
    requirements = work / "requirements.plist"
    requirements.write_bytes(plistlib.dumps({"arch": [{"amd64": "x86_64", "arm64": "arm64"}[cpu]]}))
    distribution = work / "Distribution.xml"
    run("productbuild", "--synthesize", "--product", requirements, "--package", component, distribution)
    run("productbuild", "--distribution", distribution, "--package-path", work, output)
    run("pkgutil", "--expand-full", output, dest)
    payload, = dest.glob("*/Payload")
    return payload / "usr/local"


def windows(work, sdk, version, cpu, output, dest):
    compiler = os.getenv("ISCC") or "ISCC.exe"
    arch = {"amd64": "x64os", "arm64": "arm64"}[cpu]
    run(compiler, "/Qp", f"/DSourceRoot={sdk}", f"/DVersion={version}", f"/DArch={arch}",
        f"/O{output.parent}", f"/F{output.stem}", Path(__file__).with_name("gorac.iss"))
    # Use the installer's extraction mode without touching the user's registry.
    run(output, "/VERIFYGORA", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-",
        f"/DIR={dest}", f"/LOG={work / 'setup.log'}")
    return dest


def build(work, sdk, version, revision, host, hashes, env):
    system, cpu = host.split("/")
    results = {}
    for name in names(version, host):
        output = work / name
        kind = output.suffix[1:]
        dest = work / ("installed-" + kind)
        package = {"rpm": rpm, "deb": deb, "exe": windows, "pkg": macos}[kind]
        base = package(work, sdk, version, cpu, output, dest)
        if system == "windows":
            root, exe = base, base / "gorac.exe"
        else:
            root, exe = base / "lib/gora", base / "bin/gorac"
            if not exe.is_symlink() or exe.readlink() != Path("../lib/gora/gorac"):
                raise SystemExit(f"invalid gorac link in {name}")
        installed = {p.relative_to(root).as_posix(): digest(p) for p in root.rglob("*") if p.is_file()}
        if installed != hashes:
            changed = [k for k in installed.keys() | hashes.keys() if installed.get(k) != hashes.get(k)]
            raise SystemExit(f"installer changed SDK files in {name}: {sorted(changed)}")
        for args, expected in [(("version",), f"gorac {version} ({revision}, LLVM, {host})\n".encode()),
                               (("run", root / "examples/modules.gr"), b"42\n")]:
            if subprocess.check_output([exe, *args], env=env, cwd=work, timeout=90) != expected:
                raise SystemExit(f"installer failed {args[0]}: {name}")
        results[name] = digest(output)
        print("Verified installer", name, results[name], flush=True)
    return results


def verify(folder, version, host, recorded):
    expected = names(version, host)
    if not isinstance(recorded, dict) or set(recorded) != set(expected):
        raise SystemExit(f"incorrect installer list for {host}")
    for name in expected:
        path = folder / name
        if not path.is_file() or path.is_symlink() or not path.stat().st_size or digest(path) != recorded[name]:
            raise SystemExit(f"installer mismatch: {name}")
    return [f"{recorded[name]}  {name}\n" for name in expected]
