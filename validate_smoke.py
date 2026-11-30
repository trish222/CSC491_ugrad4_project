"""Run collected demos with macOS network and filesystem restrictions."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys


DEMO = """
import importlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd()))
module = importlib.import_module(sys.argv[1])
for seed in (491, 492, 493):
    result = module.demo(sys.argv[2], seed)
    if not isinstance(result, dict) or not result:
        raise ValueError(f"Expected a nonempty dictionary at seed {seed}")
    json.dumps(result, allow_nan=False)
"""


def validate(folder, row, dataset, allowed_modules):
    if row["status"] != "parsed":
        return {"runtime_status": "not_parsed"}
    paths = [folder, dataset, *allowed_modules]
    literals = " ".join("(literal " + json.dumps(str(path)) + ")" for path in paths)
    profile = (
        '(version 1) (allow default) (deny network*) (deny file-write*) '
        '(deny process-fork) (deny file-read-data (subpath "/Users")) '
        '(allow file-read-data ' + literals + ')'
    )
    try:
        result = subprocess.run(
            ["sandbox-exec", "-p", profile, sys.executable, "-B", "-c",
             DEMO, row["skill"], str(dataset)],
            cwd=folder, env={"PATH": "/usr/bin:/bin", "OPENBLAS_NUM_THREADS": "1",
                             "OMP_NUM_THREADS": "1"},
            capture_output=True, text=True, timeout=30,
        )
    except subprocess.TimeoutExpired:
        return {"runtime_status": "timeout"}
    if result.returncode:
        return {"runtime_status": "failed", "stderr": result.stderr[-4000:]}
    return {"runtime_status": "passed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    dataset = args.dataset.resolve()
    results = []
    for path in sorted(args.runs.resolve().glob("*/measurements.json")):
        folder = path.parent
        prior = []
        for row in json.loads(path.read_text()):
            module = folder / (row["skill"] + ".py")
            allowed = [module]
            if row["reuse"]:
                allowed.extend(prior)
            if row["background"] == "ezr":
                allowed.append(folder / "ezr.py")
            outcome = validate(folder, row, dataset, allowed)
            results.append({**row, **outcome})
            if row["status"] == "parsed":
                prior.append(module)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n")
    print(dict(Counter(row["runtime_status"] for row in results)))


if __name__ == "__main__":
    main()
