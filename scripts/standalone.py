"""Build or verify a native, offline LLVM distribution. Never publishes a release."""

import argparse
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

import installers
from evidence import launcher, sha, target, SUFFIX, verify_inputs, verify_result
from version import build_version, target_version

ROOT = Path(__file__).resolve().parents[1]


TARGETS = [f"{system}/{arch}" for system in ("linux", "darwin", "windows") for arch in ("amd64", "arm64")]


def dump(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()


def inputs(host, version, revision):
    system = host.split("/")[0]
    files = {name: ROOT / name for name in ("LICENSE", "NOTICE")}
    files["bootstrap/seed.json"] = ROOT / "toolchain/seed.json"
    files["README.md"] = ROOT / "INSTALL.md"
    for lib in ("values", "runtime", "posix" if system == "linux" else system):
        name = f"internal/llvm/{lib}.ll"
        files[name] = ROOT / name
    for source in (ROOT / "examples").rglob("*"):
        name = source.relative_to(ROOT).as_posix()
        if source.suffix in (".gr", ".html", ".css") or name in (
                "examples/readings/sample.json", "examples/inventory/sample.json", "examples/inventory/valid.json",
                "examples/receiving/sample.json", "examples/receiving/valid.json",
                "examples/receiving/rank.json", "examples/receiving/rank-valid.json"):
            files[name] = source
    for name in ("LANGUAGE.md", "SYNTAX.md", "EXAMPLES.md", "spec/01-language.md", "spec/02-compiler.md",
                 "spec/03-api.md", "spec/04-compatibility.md", "guides/lsp.md", "guides/projects.md", "guides/cli.md", "guides/modules.md", "guides/http.md",
                 "guides/site.md", "guides/tools.md", "guides/frontend.md", "guides/llvm.md"):
        files["docs/" + name] = ROOT / "docs" / name
    data = {name: path.read_bytes() for name, path in files.items()}
    pin = json.loads(data["bootstrap/seed.json"])
    archive = (ROOT / "toolchain/seed.ll.gz").read_bytes()
    if sha(archive) != pin["archive"]:
        raise SystemExit("wrong LLVM seed archive")
    # The user's cold start needs only Clang, the linker and the host SDK.
    prelude = b"".join(data[f"internal/llvm/{lib}.ll"] for lib in
                       ("runtime", "values", "posix" if system == "linux" else system))
    data["bootstrap/seed.ll"] = prelude + gzip.decompress(archive)
    metadata = f'#define GORA_VERSION "{version}"\n#define GORA_REVISION "{revision}"\n'
    host_source = (ROOT / "toolchain/host.c").read_bytes()
    data["bootstrap/host.c"] = metadata.encode() + host_source.replace(
        b'#include "../internal/llvm/runtime/digest.c"', (ROOT / "internal/llvm/runtime/digest.c").read_bytes())
    data["bootstrap/manifest.json"] = dump(dict(version=version, revision=revision, target=host,
                                                  files={k: sha(v) for k, v in data.items()}))
    if any(name.lower().endswith((".py", ".pyc", ".pyw", ".pyo", ".pyz", ".pyd")) for name in data):
        raise SystemExit("unexpected Python file in the SDK")
    return data


def unpack(archive, host, version, revision, dest):
    # Never extract by archive-provided paths. Reject aliases and extra files.
    expected = inputs(host, version, revision)
    compiler = "gorac.exe" if host.startswith("windows") else "gorac"
    names = sorted([*expected, compiler, "internal/llvm/host.o"])
    with (zipfile.ZipFile(archive) if archive.suffix == ".zip" else tarfile.open(archive)) as pack:
        if archive.suffix == ".zip":
            members = pack.namelist()
            read = pack.read
        else:
            if any(not x.isfile() for x in pack):
                raise SystemExit("non-regular archive member")
            members = pack.getnames()
            read = lambda name: pack.extractfile(name).read()
            if not pack.getmember(compiler).mode & 0o111:
                raise SystemExit("gorac has no execute permission")
        if sorted(members) != names:
            raise SystemExit(f"archive manifest mismatch: {archive}")
        hashes = {}
        for name in names:
            data = read(name)
            if not data or data != expected.get(name, data):
                raise SystemExit(f"wrong archived input: {name}")
            hashes[name] = sha(data)
            if dest:
                path = dest / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(data)
                if name == compiler:
                    path.chmod(0o755)
    return hashes


def isolated(work):
    clang = shutil.which(os.getenv("CLANG") or "clang")
    if not clang:
        raise SystemExit("Clang required")
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "LIB", "LIBPATH", "INCLUDE",
        "VCTOOLSINSTALLDIR", "WINDOWSSDKDIR", "WINDOWSSDKVERSION", "SDKROOT", "DEVELOPER_DIR"}}
    work.mkdir()
    env.update(CLANG=clang, HOME=str(work), TMP=str(work), TEMP=str(work), TMPDIR=str(work),
               CLANG_MODULE_CACHE_PATH=str(work / "cache"), PYTHONUTF8="1")
    if os.name == "nt":
        excluded = ("go.exe", "python.exe", "python3.exe", "py.exe")
        env["PATH"] = os.pathsep.join(p for p in os.get_exec_path()
                                      if p and not any(shutil.which(name, path=p) for name in excluded))
    else:
        for name in ("ld", "as", "ld.lld", "xcrun", "dsymutil", "codesign"):
            path = shutil.which(name)
            if path:
                (work / name).symlink_to(path)
        env["PATH"] = str(work)
        if sys.platform == "darwin":
            env["SDKROOT"] = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
    if any(shutil.which(n, path=env["PATH"]) for n in ("go", "gorac", "python", "python3", "py")):
        raise SystemExit("unexpected compiler or interpreter on PATH")
    return env


def filename(version, host):
    return f"gorac_{version}_{host.replace('/', '_')}" + (".zip" if host.startswith("windows") else ".tar.gz")


def stage(root, host, version, revision):
    data = inputs(host, version, revision)
    for name, content in data.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return data


def verify_regressions(host, tests):
    # Check the same receipt before uploading and after collecting artifacts.
    expected = dict(examples=39, services=16, responses=348, scores=32, strict_scores=36,
                    ranking=53, rank_tests=[22, 68, 56], sorting=[30, 25, 5, 6], selection=36,
                    dictionaries=[35, 21, 5, 4], receiving=51, receiving_tests=[10, 41, 28], inlay=40,
                    indexed=[43, 26, 2, 4], inventory=55, inventory_tests=[8, 40, 26], local_requests=299,
                    records=[43, 47, 14, 4], readings=47, row_tests=[7, 27, 28],
                    telemetry=40, sensor_tests=[7, 41, 42],
                    strict_json=[46, 17, 43], sources=115, diagnostics=98,
                    reports=dict(discovery=13, execution=13, check=9, workspace=11, usage=12),
                    limits=50, failures=24, arrays=[42, 57, 14, 3], type_warnings=[45, 48], binary64=[28, 10, 3],
                    settings=[11, 11], service_api=[36, 15], flow=[33, 15], streams=True, projects=True, coverage=True,
                    dependencies=True, workspace=True, branches=True, links=True,
                    solver=True, incremental=True, batch=True, lsp=True, lsp_arrays=[44, 22], signatures=50, members=185,
                    edits=128, search_files=64, deep_steps=12,
                    dev=True, recovery=True, native_bootstrap=True)
    if tests != expected:
        changes = [f"{key}: expected {expected.get(key)!r}, got {tests.get(key)!r}"
                   for key in sorted(expected.keys() | tests.keys())
                   if key not in expected or key not in tests or expected[key] != tests[key]]
        raise SystemExit(f"incomplete regression results for {host}: {', '.join(changes)}")


def build(base, out, host, version, revision, with_installers=False):
    from check_standalone import regression, dev, smoke
    receipt = out / "evidence"
    receipt.mkdir(parents=True, exist_ok=True)
    root = base / "first"
    data = stage(root, host, version, revision)

    def bootstrap(folder, env, log, corrupt=False):
        try:
            verify_inputs(folder, data)
        except ValueError as error:
            if corrupt and str(error) == "checksum mismatch: bootstrap/seed.ll":
                return
            raise
        if corrupt:
            raise SystemExit("corrupted seed accepted")
        log.mkdir(parents=True, exist_ok=True)
        command = launcher()
        if os.name == "nt":
            command += ["-Sdk", folder, "-Evidence", log]
        else:
            command += ["--sdk", folder, log]
        subprocess.run(command, env=env, cwd=folder, check=True, timeout=1200)
        return verify_result(folder, log, data)

    env = isolated(base / "tools")
    first = bootstrap(root, env, receipt)
    # Inspect the actual native image on its own host, including SDK defaults.
    probe = {"linux": ["readelf", "-d"], "darwin": ["otool", "-L"],
             "windows": ["dumpbin", "/dependents"]}[host.split("/")[0]]
    dependencies = subprocess.check_output([*probe, root / ("gorac" + SUFFIX)], timeout=60)
    (receipt / "dependencies.txt").write_bytes(dependencies)
    if any(name in dependencies.lower() for name in (b"libgo.", b"libstdc++", b"libc++.", b"msvcp140", b"python")):
        raise SystemExit("unexpected old runtime dependency")
    archive = base / filename(version, host)
    names = sorted([*data, "gorac" + SUFFIX, "internal/llvm/host.o"])
    if os.name == "nt":
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as pack:
            for name in names:
                pack.write(root / name, name)
    else:
        with tarfile.open(archive, "w:gz") as pack:
            for name in names:
                pack.add(root / name, name)
    shutil.rmtree(root)
    install = base / "独立 Gora"
    hashes = unpack(archive, host, version, revision, install)
    if with_installers:
        native = installers.build(base, install, version, revision, host, hashes, env)
    compiler = install / ("gorac" + SUFFIX)
    smoke(install, base / "client", env, version, revision)
    dev(compiler, base / "editing", env)
    before = sha(compiler.read_bytes())
    (install / "bootstrap/seed.ll").write_bytes(b"fault")
    if first["ir"]["L1"] == sha(data["bootstrap/seed.ll"]):
        stage0 = install / ("stage0" + SUFFIX)
        shutil.copy2(compiler, stage0)
        proc = subprocess.run([stage0, "bootstrap"], cwd=install, env=env, capture_output=True, timeout=90)
        if proc.returncode != 1 or b"bootstrap IR mismatch" not in proc.stderr:
            raise SystemExit(f"native bootstrap accepted a damaged seed: {proc.stderr[:500]!r}")
    bootstrap(install, env, receipt, corrupt=True)
    if sha(compiler.read_bytes()) != before:
        raise SystemExit("rejected recovery changed installed gorac")
    print("Damaged seed rejected. Recovering from the archive in a second clean directory.", flush=True)
    restored = base / "recovered"
    unpack(archive, host, version, revision, restored)
    (restored / ("gorac" + SUFFIX)).unlink()
    (restored / "internal/llvm/host.o").unlink()
    other = isolated(base / "fresh")
    second = bootstrap(restored, other, receipt / "recovery")
    if len(set(first["bin"].values()) | set(second["bin"].values())) != 1:
        raise SystemExit("native compiler mismatch between generations or offline recovery")
    if first["ir"] != second["ir"]:
        raise SystemExit("offline rebuild IR mismatch")
    smoke(restored, base / "retest", other, version, revision)
    result = regression(restored, base / "tests", other)
    result["native_bootstrap"] = True
    verify_regressions(host, result)
    report = dict(target=host, version=version, revision=revision, body=first["body"], clang=first["clang"],
                  archive=sha(archive.read_bytes()), files=hashes, ir=first["ir"], binaries=first["bin"],
                  recovered=second["bin"], tests=result)
    package = out / "packages"
    package.mkdir(exist_ok=True)
    if with_installers:
        report["installers"] = native
        for name in native:
            shutil.copyfile(base / name, package / name)
    (receipt / "result.json").write_bytes(dump(report))
    shutil.copyfile(archive, package / archive.name)
    print("Verified", archive.name, report["archive"])


def collect(folder, evidence, version, revision, verify):
    expected = json.loads((ROOT / "toolchain/seed.json").read_bytes())["body"]
    lines = []
    for host in TARGETS:
        path = folder / filename(version, host)
        report = json.loads((evidence / ("llvm-" + host.replace("/", "-")) / "result.json").read_bytes())
        hashes = unpack(path, host, version, revision, None)
        digest = sha(path.read_bytes())
        verify_regressions(host, report["tests"])
        if (report["target"], report["version"], report["revision"], report["archive"], report["files"],
            report["body"]) != (host, version, revision, digest, hashes, expected):
            raise SystemExit(f"receipt mismatch for {host}")
        source = inputs(host, version, revision)
        system = host.split("/")[0]
        prefix = b"".join(source["internal/llvm/" + name + ".ll"] for name in (
            "runtime", "values", "posix" if system == "linux" else system))
        body = source["bootstrap/seed.ll"][len(prefix):]
        if sha(body) != expected or sha(prefix + body) != report["ir"]["L3"]:
            raise SystemExit(f"IR differs from checked-in bootstrap material: {host}")
        info = evidence / ("llvm-" + host.replace("/", "-"))
        if not (info / "dependencies.txt").stat().st_size:
            raise SystemExit(f"missing dependency record: {host}")
        for sub, key in [(info, "binaries"), (info / "recovery", "recovered")]:
            record = json.loads((sub / "manifest.json").read_bytes())
            if (record["ir"] != report["ir"] or record["bin"] != report[key] or
                    (record["body"], record["target"], record["version"], record["revision"]) !=
                    (expected, host, version, revision)):
                raise SystemExit(f"invalid recovery record for {host}")
            for stage in ("L1", "L2", "L3", "replay"):
                if sha((sub / (stage + ".ll")).read_bytes()) != report["ir"][stage]:
                    raise SystemExit(f"invalid IR evidence for {host} {stage}")
        binary = "gorac.exe" if host.startswith("windows") else "gorac"
        if (set(report["binaries"]) != {"L1", "L2", "L3"} or report["recovered"] != report["binaries"]
                or len(set(report["binaries"].values())) != 1):
            raise SystemExit(f"compiler rebuild mismatch: {host}")
        if hashes[binary] != report["binaries"]["L3"]:
            raise SystemExit(f"archived compiler is not L3: {host}")
        if len(set(report["ir"].values())) != 1 or len(report["ir"]) != 4:
            raise SystemExit(f"IR mismatch: {host}")
        lines.append(f"{digest}  {path.name}\n")
        lines.extend(installers.verify(folder, version, host, report.get("installers")))
        print(host, report["clang"], report["tests"], digest)
    checksums = folder / "SHA256SUMS"
    expected_names = {name for h in TARGETS for name in [filename(version, h), *installers.names(version, h)]}
    if {p.name for p in folder.iterdir()} - {"SHA256SUMS"} != expected_names:
        raise SystemExit("unexpected package set")
    if verify:
        if checksums.read_bytes() != "".join(lines).encode():
            raise SystemExit("SHA256SUMS mismatch")
    else:
        checksums.write_bytes("".join(lines).encode())


def checkout(tag=None, rc=None):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT))
    return build_version(target_version(), revision, dirty, tag, rc), revision


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--print-version", action="store_true")
    parser.add_argument("--rc")
    parser.add_argument("--tag")
    parser.add_argument("--target", choices=TARGETS)
    parser.add_argument("--installers", action="store_true", help="also build and test native installers")
    parser.add_argument("--out", type=Path, default=ROOT / "dist/standalone")
    parser.add_argument("--collect", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    version, revision = checkout(args.tag, args.rc)
    if args.print_version:
        print(version)
    elif args.collect and args.evidence:
        collect(args.collect, args.evidence, version, revision, args.verify)
    else:
        if args.collect or args.evidence or args.verify:
            parser.error("--collect and --evidence must be provided together")
        if args.target and args.target != target():
            raise SystemExit(f"expected {args.target}, got {target()}")
        with tempfile.TemporaryDirectory() as tmp:
            build(Path(tmp).resolve(), args.out.resolve(), target(), version, revision, args.installers)
