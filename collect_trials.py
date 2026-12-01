"""Collect one-shot Python source responses for the six LLM treatments."""
import argparse
import ast
import fcntl
from hashlib import sha256
import itertools
import json
from pathlib import Path
import shlex
import subprocess

from pilot import DATA


ROOT = Path(__file__).resolve().parent


def requirements():
    skills = {}
    for line in (ROOT / "docs/requirements.md").read_text().splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) == 5 and cells[1].isdigit():
            skills.setdefault(cells[2], []).append(cells[3])
    if len(skills) != 10 or any(len(asks) != 2 for asks in skills.values()):
        raise ValueError("Expected ten skills with two requests each.")
    return skills


def source_code(response):
    code = response.strip()
    if code.startswith(("```python\n", "```\n")) and code.endswith("\n```"):
        code = code.split("\n", 1)[1].rsplit("\n", 1)[0]
    tree = ast.parse(code)
    if not any(isinstance(node, ast.FunctionDef) and node.name == "demo"
               for node in tree.body):
        raise ValueError("Expected a top-level demo function.")
    return code + "\n"


def write_json(path, value):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(value, indent=2) + "\n")
    pending.replace(path)


def collect(folder, command, model, background, reuse, header, ezr, trial, nasa_oracle):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "measurements.json"
    measurements = json.loads(path.read_text()) if path.exists() else []
    prior = {row["skill"]: (folder / f"{row['skill']}.py").read_text()
             for row in measurements if row["status"] == "parsed"}
    instruction = ("Reuse earlier modules when useful." if reuse else
                   "Implement independently without importing or copying earlier modules.")
    library = {"python": "Python standard library only",
               "sklearn": "Python standard library and scikit-learn",
               "ezr": "Python standard library and the supplied ezr.py"}[background]
    if background == "ezr":
        (folder / "ezr.py").write_text(ezr)
    for step, (skill, asks) in enumerate(requirements().items(), 1):
        if step <= len(measurements):
            continue
        prompt = f"""Write the {skill} skill as a Python module. {instruction}
Allowed background: {library}.
Customer asks: {' '.join(asks)}
CSV header: {header}
Use a top-level demo(csv_path, seed) returning a nonempty JSON-compatible dict.
Shuffle rows with random.Random(seed). Hold out the first 20 rows and any rows
sharing their idX. Ignore X columns as predictive features. Never use held-out
goals (Kloc+, Effort-, Defects-) as predictors or to tune the model. Use them
only for evaluation and completed-project analyses. Import prior modules by
name when applicable. Output only the new module's source.
Earlier modules from this trial: {json.dumps(prior)}
"""
        if background == "ezr":
            if nasa_oracle:
                prompt += (
                    "\nUse Python ezr's default settings. For tasks that need labels for "
                    "unseen proposals, build nasa_oracle(training_table) using only "
                    "training projects and pass it as the label callback to ezr.acquire "
                    "or ezr.holdout when applicable. Mask unseen goals before querying.\n"
                )
            prompt += f"\nSupplied ezr.py source:\n{ezr}\n"
        (folder / f"{skill}.prompt.txt").write_text(prompt)
        entry = {"trial": trial, "step": step, "skill": skill, "model": model,
                 "background": background, "reuse": reuse, "new_loc": None}
        response_path = folder / f"{skill}.response.txt"
        try:
            if response_path.exists():
                response = response_path.read_text()
            else:
                response = subprocess.run(command, input=prompt, cwd=folder, text=True,
                                          capture_output=True, check=True, timeout=240).stdout
                pending = response_path.with_suffix(".tmp")
                pending.write_text(response)
                pending.replace(response_path)
            code = source_code(response)
            (folder / f"{skill}.py").write_text(code)
            prior[skill] = code
            entry.update(status="parsed", new_loc=sum(
                bool(line.strip()) and not line.lstrip().startswith("#")
                for line in code.splitlines()))
        except (OSError, subprocess.SubprocessError, ValueError, SyntaxError) as error:
            entry.update(status=type(error).__name__)
            if isinstance(error, subprocess.CalledProcessError) and error.stderr:
                entry["runner_error"] = error.stderr.strip()
        if entry["status"] in {"FileNotFoundError", "CalledProcessError", "TimeoutExpired"}:
            write_json(folder / f"{skill}.error.json", entry)
            raise SystemExit(f"Model command failed at {folder.name}/{skill}. See its error log.")
        measurements.append(entry)
        write_json(path, measurements)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--command", required=True, help="One-shot runner reading stdin")
    parser.add_argument("--model", required=True, help="Exact model version for the log")
    parser.add_argument("--ezr", required=True, type=Path, help="Pinned course Python source")
    parser.add_argument("--repeats", type=int, choices=range(1, 21), default=10)
    parser.add_argument("--out", type=Path, default=ROOT / "runs")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--nasa-oracle", action="store_true",
                        help="Bundle the project NASA oracle with Python ezr")
    args = parser.parse_args()
    if not DATA.exists() or args.out.exists() != args.resume:
        parser.error("Fetch the dataset first. Choose a fresh output or use --resume.")
    command = shlex.split(args.command)
    if not command:
        parser.error("Provide the one-shot runner command.")
    with DATA.open() as stream:
        header = stream.readline().strip()
    ezr = args.ezr.read_text()
    if args.nasa_oracle:
        adapter = (ROOT / "ezr_nasa_oracle.py").read_text()
        ezr += "\n\n# NASA93 project adapter\n" + adapter
    metadata = {
        "command": command, "model": args.model, "repeats": args.repeats,
        "dataset_sha256": sha256(DATA.read_bytes()).hexdigest(),
        "ezr_sha256": sha256(ezr.encode()).hexdigest(),
        "requirements": requirements(),
        "collector_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "nasa_oracle": args.nasa_oracle,
    }
    args.out.mkdir(parents=True, exist_ok=args.resume)
    with (args.out / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("This collection is already running.")
        manifest = args.out / "manifest.json"
        if args.resume:
            if not manifest.exists() or json.loads(manifest.read_text()) != metadata:
                parser.error("Resume inputs differ from the original run.")
        else:
            write_json(manifest, metadata)
        for trial, background, reuse in itertools.product(
                range(1, args.repeats + 1), ("python", "sklearn", "ezr"), (False, True)):
            folder = args.out.resolve() / f"{background}-{int(reuse)}-trial{trial:02}"
            collect(folder, command, args.model, background, reuse, header, ezr, trial,
                    args.nasa_oracle)



if __name__ == "__main__":
    main()
