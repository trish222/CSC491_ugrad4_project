"""Write stepwise LOC summaries and course same comparisons for collected trials."""
import argparse
from collections import Counter, defaultdict
import csv
from itertools import combinations
import json
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

from collect_trials import requirements


LUA = """
local ezr = dofile(arg[1])
for line in io.lines() do
  local left, right = line:match("^(.-);(.-)$")
  local function sample(s)
    local values = {}
    for token in s:gmatch("[^,]+") do
      values[#values + 1] = assert(tonumber(token))
    end
    table.sort(values)
    return values
  end
  print(ezr.same(sample(left), sample(right)))
end
"""


def load_trials(runs):
    skills = list(requirements())
    samples = defaultdict(list)
    failures = []
    for folder in sorted(runs.iterdir()):
        if not folder.is_dir():
            continue
        path = folder / "measurements.json"
        rows = json.loads(path.read_text()) if path.exists() else []
        if ([row["skill"] for row in rows] != skills or
                any(row["status"] != "parsed" for row in rows)):
            failures.append(folder.name)
            continue
        counts = [row["new_loc"] for row in rows]
        total = sum(counts)
        treatment = (rows[0]["background"], rows[0]["reuse"])
        for step, count in enumerate(counts, 1):
            samples[step, treatment].append(100 * count / total)
    return samples, failures


def write_csv(path, header, rows):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument("--ezr-lua", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--runtime", type=Path, help="JSON output from validate_smoke.py")
    args = parser.parse_args()

    samples, failures = load_trials(args.runs)
    treatments = [(background, reuse) for background in ("python", "sklearn", "ezr")
                  for reuse in (False, True)]
    summaries, comparisons, requests = [], [], []
    for step, skill in enumerate(requirements(), 1):
        for background, reuse in treatments:
            values = samples[step, (background, reuse)]
            summaries.append((step, skill, background, reuse, len(values),
                              median(values) if values else ""))
        for left, right in combinations(treatments, 2):
            x, y = samples[step, left], samples[step, right]
            comparisons.append((step, skill, *left, *right, len(x), len(y)))
            if min(len(x), len(y)) >= 3:
                requests.append(",".join(map(str, x)) + ";" + ",".join(map(str, y)))

    judgments = iter(())
    if requests:
        with TemporaryDirectory() as temp:
            runner = Path(temp) / "compare.lua"
            runner.write_text(LUA)
            result = subprocess.run(
                ["lua", str(runner), str(args.ezr_lua.resolve())],
                input="\n".join(requests) + "\n",
                cwd=args.ezr_lua.resolve().parent,
                text=True, check=True, stdout=subprocess.PIPE,
            )
        judgments = iter(result.stdout.splitlines())

    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "step_loc.csv",
              ("step", "skill", "background", "reuse", "n", "median_new_loc_percent"),
              summaries)
    write_csv(args.out / "same.csv",
              ("step", "skill", "left_background", "left_reuse", "right_background",
               "right_reuse", "left_n", "right_n", "same"),
              ((*row, next(judgments) if min(row[-2:]) >= 3 else "insufficient_n")
               for row in comparisons))
    write_csv(args.out / "incomplete.csv", ("trial_directory",), ((f,) for f in failures))
    if args.runtime:
        outcomes = Counter(
            (row["step"], row["skill"], row["background"], row["reuse"], row["runtime_status"])
            for row in json.loads(args.runtime.read_text())
        )
        write_csv(args.out / "runtime_counts.csv",
                  ("step", "skill", "background", "reuse", "runtime_status", "count"),
                  ((*key, count) for key, count in sorted(outcomes.items())))



if __name__ == "__main__":
    main()
