#!/usr/bin/env python3
"""Measure prebuilt formatter tools on Linux with GNU time (outside CI)."""

import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def measure(gorac, tokens, formatter, work):
    print(subprocess.check_output([gorac, "version"], text=True).strip(), flush=True)
    print("input code_lines bytes | scan+restore ms KiB | format ms KiB")
    path = work / "bench.gr"
    rss = work / "rss"
    env = dict(os.environ, PATH="", LC_ALL="C")

    def sample(command, expected):
        def run(*prefix):
            start = time.perf_counter()
            result = subprocess.run([*prefix, *command, path], cwd=work, env=env,
                                    capture_output=True, check=True, timeout=60)
            elapsed = 1000 * (time.perf_counter() - start)
            if result.stderr or result.stdout != expected:
                raise SystemExit(f"unexpected output from {command} on {path.stat().st_size} bytes")
            return elapsed

        run()
        run()  # warm up
        times, peaks = [], []
        for _ in range(5):
            times.append(run("/usr/bin/time", "-f", "%M", "-o", rss))
            peaks.append(int(rss.read_text()))
        return f"{statistics.median(times):.1f} {max(peaks)}"

    for lines in (1024, 4096, 16384):
        source = ('main()=>{\n' + 'print("中😀")\n' * lines + '}\n').encode()
        for name, data in [("code", source), ("comment", b"//" + b"x" * (len(source) - 2))]:
            path.write_bytes(data)
            formatted = subprocess.check_output([gorac, "fmt", path], cwd=work, env=env, timeout=60)
            scan = sample([tokens, "--restore"], data)
            full = sample([formatter], formatted)
            print(f"{name} {lines} {len(data)} | {scan} | {full}", flush=True)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        gorac = work / "gorac"
        subprocess.run(["go", "build", "-o", gorac, "./cmd/gorac"], cwd=ROOT, check=True)
        for entry in ("tokens", "main"):
            subprocess.run([gorac, "build", f"examples/gorafmt/{entry}.gr", "-o", work / entry],
                           cwd=ROOT, check=True)
        measure(gorac, work / "tokens", work / "main", work)


if __name__ == "__main__":
    main()
