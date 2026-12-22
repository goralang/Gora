"""Independent verification of the native bootstrap inputs and evidence."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil

ROOT = Path(__file__).resolve().parents[1]
SUFFIX = ".exe" if os.name == "nt" else ""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def target():
    cpu = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
    return platform.system().lower() + "/" + cpu[platform.machine().lower()]


def launcher():
    if os.name == "nt":
        return [shutil.which("pwsh") or "powershell.exe", "-NoProfile", "-NonInteractive",
                "-File", ROOT / "toolchain/build.ps1"]
    return ["/bin/sh", ROOT / "toolchain/build.sh"]


def verify_inputs(folder, data):
    # Do not execute any staged code before checking it against repository inputs.
    for name, expected in data.items():
        path = folder / name
        if not path.resolve().is_relative_to(folder) or path.is_symlink() or path.read_bytes() != expected:
            raise ValueError(f"checksum mismatch: {name}")
    pin = json.loads(data["bootstrap/seed.json"])
    prefix = b"".join(data[f"internal/llvm/{name}.ll"] for name in
                      ("runtime", "values", "posix" if target().startswith("linux") else target().split("/")[0]))
    seed = data["bootstrap/seed.ll"]
    body = seed[len(prefix):]
    if not seed.startswith(prefix) or len(body) != pin["size"] or sha(body) != pin["body"]:
        raise ValueError("wrong LLVM seed body")


def verify_result(folder, log, data):
    record = json.loads((log / "manifest.json").read_bytes())
    info = json.loads(data["bootstrap/manifest.json"])
    if any(record.get(k) != v for k, v in info.items()) or record["target"] != target():
        raise SystemExit("native bootstrap metadata mismatch")
    if record["body"] != json.loads(data["bootstrap/seed.json"])["body"]:
        raise SystemExit("wrong bootstrap body")
    expected = data["bootstrap/seed.ll"]
    for stage in ("L1", "L2", "L3", "replay"):
        ir = (log / (stage + ".ll")).read_bytes()
        if "-dev+" in record["version"] and stage in ("L1", "L2"):
            expected = ir
        if ir != expected or sha(ir) != record["ir"][stage]:
            raise SystemExit(f"{stage} IR mismatch")
        if stage != "replay":
            binary = folder / (("gorac" if stage == "L3" else stage) + SUFFIX)
            image = binary.read_bytes()
            if (b"\xff Go buildinf:" in image or b"runtime.goexit" in image
                    or sha(image) != record["bin"][stage]):
                raise SystemExit(f"{stage} binary mismatch")
    return record
