"""Collect a smoke or final batch and produce its LOC summaries."""
import argparse
from importlib.util import find_spec
from pathlib import Path
import shlex
from shutil import which
import subprocess
import sys

from pilot import DATA


ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("smoke", "final"))
    parser.add_argument("--model", required=True)
    parser.add_argument("--ezr", required=True, type=Path)
    parser.add_argument("--ezr-lua", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--repeats", type=int, choices=range(3, 21), default=10)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not which("codex"):
        parser.error("Install the Codex CLI and sign in before collecting trials.")
    if not which("sandbox-exec") or find_spec("sklearn") is None:
        parser.error("Use macOS with sandbox-exec and a Python environment with scikit-learn.")
    probe = subprocess.run(
        ["sandbox-exec", "-p", "(version 1) (allow default)", "/usr/bin/true"],
        capture_output=True,
    )
    if probe.returncode:
        parser.error("The current environment cannot launch sandbox-exec.")
    for path in (DATA, args.ezr, args.ezr_lua):
        if not path.is_file():
            parser.error(f"Missing input file: {path}")
    results = args.out.with_name(args.out.name + "-analysis")
    for path in (args.out, results):
        if path.exists() and not args.resume:
            parser.error(f"Choose a fresh output path: {path}")
    repeats = 1 if args.phase == "smoke" else args.repeats
    command = shlex.join([sys.executable, str(ROOT / "codex_once.py"), "--model", args.model])
    subprocess.run(
        [sys.executable, str(ROOT / "collect_trials.py"), "--command", command,
         "--model", args.model, "--ezr", str(args.ezr), "--repeats", str(repeats),
         "--out", str(args.out), *(["--resume"] if args.resume else []),
         *(["--nasa-oracle"] if args.phase == "final" else [])],
        check=True,
    )
    subprocess.run(
        [sys.executable, str(ROOT / "validate_smoke.py"), str(args.out), str(DATA),
         str(results / "runtime.json")],
        check=True,
    )
    subprocess.run(
        [sys.executable, str(ROOT / "analyze_trials.py"), str(args.out),
         "--ezr-lua", str(args.ezr_lua), "--out", str(results),
         "--runtime", str(results / "runtime.json")],
        check=True,
    )


if __name__ == "__main__":
    main()
