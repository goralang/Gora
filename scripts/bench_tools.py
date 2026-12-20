"""Common input series and GNU time measurements for Gora CLI tools."""

import os
import statistics
import subprocess
import time


def program(lines):
    return ('main()=>{\n' + 'print("中😀")\n' * lines + '}\n').encode()


def inputs():
    for lines in (1024, 4096, 16384):
        data = program(lines)
        yield "code", lines, data
        yield "comment", lines, b"//" + b"x" * (len(data) - 2)


def sample(command, expected, work, *, verified=False):
    """Validate, warm up once and measure five fresh processes."""
    rss = work / "rss"
    env = dict(os.environ, PATH="", LC_ALL="C")

    def run(*prefix):
        start = time.perf_counter()
        result = subprocess.run([*prefix, *command], cwd=work, env=env, capture_output=True, timeout=60)
        elapsed = 1000 * (time.perf_counter() - start)
        if result.returncode or result.stderr or result.stdout != expected:
            raise SystemExit(f"unexpected output from {command}: exit {result.returncode}, "
                             f"stdout {result.stdout[:100]!r}, stderr {result.stderr[:200]!r}")
        return elapsed

    if not verified:
        run()
    run()  # warm up
    times, peaks = [], []
    for _ in range(5):
        times.append(run("/usr/bin/time", "-f", "%M", "-o", rss))
        peaks.append(int(rss.read_text()))
    return f"{statistics.median(times):.1f} {max(peaks)}"
