"""Exercise real setup and removal only on fresh GitHub-hosted release runners."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

PACKAGES = Path("dist/standalone/packages").resolve()


def run(*args, **kwargs):
    subprocess.run(args, check=True, timeout=120, **kwargs)


def windows(tmp):
    import winreg

    installer, = PACKAGES.glob("*.exe")
    sdk = tmp / "Gora 测试"
    flags = ["/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"]
    env = dict(os.environ, GORA_SDK_TEST=str(sdk))
    if (Path(env["LOCALAPPDATA"]) / "Programs/Gora").exists():
        raise SystemExit("unexpected Gora installation")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                        winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        def read():
            try:
                return winreg.QueryValueEx(key, "Path")
            except FileNotFoundError:
                return None

        def write(value):
            if value is not None:
                winreg.SetValueEx(key, "Path", 0, value[1], value[0])
            elif read() is not None:
                winreg.DeleteValue(key, "Path")

        def check(expected):
            if read() != expected:
                raise SystemExit(f"wrong PATH: expected {expected!r}, got {read()!r}")

        def setup(*extra):
            run(installer, *flags, "/SP-", f"/DIR={sdk}", *extra, env=env)

        def uninstall():
            exe, = sdk.glob("unins*.exe")
            run(exe, *flags, env=env)
            # Inno can return before its temporary helper deletes the original
            # uninstaller. Wait for the directory to drain before reuse or cleanup.
            deadline = time.monotonic() + 30
            while True:
                try:
                    if not any(sdk.iterdir()):
                        break
                except FileNotFoundError:
                    break
                except PermissionError:
                    pass  # Windows can still have the directory pending deletion.
                if time.monotonic() >= deadline:
                    raise SystemExit("Windows uninstall did not finish cleaning the test SDK")
                time.sleep(0.2)

        original = read()
        try:
            expand, plain = winreg.REG_EXPAND_SZ, winreg.REG_SZ
            base = r"%USERPROFILE%\bin;" + str(sdk) + "-old"
            write((base, expand))
            setup("/VERIFYGORA")
            check((base, expand))
            setup()
            setup()
            check((base + ";" + str(sdk), expand))
            # Simulate a new shell reading the updated user Path.
            shell = Path(os.environ["SystemRoot"]) / "System32/cmd.exe"
            run(shell, "/d", "/c", "gorac version", cwd=tmp, env=dict(env, PATH=read()[0]))
            write((read()[0] + r";C:\AddedLater", expand))
            uninstall()
            check((base + r";C:\AddedLater", expand))

            for value, owned in [
                ((r'C:\Other;"%GORA_SDK_TEST%\"', expand), False),
                ((str(sdk).upper() + "\\", plain), False),
                ((r"C:\bin;", plain), True),
                (("", plain), True),
                (None, True),
            ]:
                write(value)
                setup()
                prefix, kind = value or ("", expand)
                check((prefix + str(sdk), kind) if owned else value)
                uninstall()
                check(value)
        finally:
            write(original)
    print("Verified extraction, reinstall, user PATH types, equivalent entries, edits and uninstall")


def linux(tmp):
    for kind in ("deb", "rpm"):
        package, = PACKAGES.glob(f"*.{kind}")
        root = tmp / kind
        root.mkdir()
        # Use a separate package database and filesystem. The temporary
        # root has no dependency records, so use the host's actual linker.
        if kind == "deb":
            command = ["sudo", "dpkg", f"--root={root}", "--force-depends"]
            run(*command, "--install", package)
        else:
            command = ["sudo", "rpm", "--root", root, "--dbpath", "/var/lib/rpm",
                       "--nodeps", "--noscripts"]
            run(*command, "-i", package)
        link = root / "usr/bin/gorac"
        if not link.is_symlink() or link.resolve() != root / "usr/lib/gora/gorac":
            raise SystemExit(f"wrong {kind} command")
        run(link, "version")
        run(*command, "--remove" if kind == "deb" else "-e", "gorac")
        if os.path.lexists(link) or (root / "usr/lib/gora/gorac").exists():
            raise SystemExit(f"incomplete {kind} uninstall")
        run("sudo", "chown", "-R", str(os.getuid()), root)
        print(f"Verified {kind} package command and removal")


def macos():
    package, = PACKAGES.glob("*.pkg")
    sdk = Path("/usr/local/lib/gora")
    link = Path("/usr/local/bin/gorac")
    entry = Path("/private/etc/paths.d/gora")
    uninstall = Path("/usr/local/libexec/gora-uninstall")
    if any(os.path.lexists(p) for p in (sdk, link, entry, uninstall)):
        raise SystemExit("unexpected Gora installation")
    run("sudo", "installer", "-pkg", package, "-target", "/")
    if entry.read_bytes() != b"/usr/local/bin\n" or link.resolve() != sdk / "gorac":
        raise SystemExit("missing Gora command or paths.d entry")
    run("/bin/sh", "-ec", 'eval "$(/usr/libexec/path_helper -s)"; gorac version',
        env={"PATH": "/usr/bin:/bin"})
    run("sudo", uninstall)
    if any(os.path.lexists(p) for p in (sdk, link, entry, uninstall)):
        raise SystemExit("incomplete Gora uninstall")
    print("Verified macOS command, path_helper and uninstall")


if __name__ == "__main__":
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted" or os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("requires a disposable GitHub-hosted runner")
    if sys.platform == "win32":
        with tempfile.TemporaryDirectory() as folder:
            windows(Path(folder))
    elif sys.platform == "linux":
        with tempfile.TemporaryDirectory() as folder:
            linux(Path(folder))
    elif sys.platform == "darwin":
        macos()
    else:
        raise SystemExit("unsupported host")
