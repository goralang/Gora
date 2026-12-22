"""Compatibility entry point for old checkout instructions and benchmarks."""
import subprocess

from evidence import launcher


if __name__ == "__main__":
    raise SystemExit(subprocess.call(launcher()))
