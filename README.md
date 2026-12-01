# CSC491_ugrad4_project
CSC491-005 Undergrad Group 4 Final Project

## Development pilot

The lecturer-approved [requirements](docs/requirements.md) describe 20 questions for a
software project manager. The input is MOOT's 93-row NASA project dataset. The
three goal columns are `Kloc+`, `Effort-`, and `Defects-`.

The `ai-pilot` branch is a Codex-authored development pilot. Its `ai-step1`
through `ai-step10` tags reserve `step1` through `step10` for the team's
hand-written treatment. The pilot is outside the six independent LLM treatments.

Run once from the repo root to fetch and checksum the pinned CSV:

```sh
python3 fetch_data.py
python3 -m unittest discover -s tests
python3 measure_pilot.py
```

Run each demo from the repo root:

```sh
python3 pilot.py remember
python3 pilot.py guess
python3 pilot.py certify
python3 pilot.py flow
python3 pilot.py blame
python3 pilot.py justify
python3 pilot.py choose
python3 pilot.py fix
python3 pilot.py spot
python3 pilot.py race
```

The pilot uses matched historical comparisons and a sign test in its domain
`certify` demo. The experiment's cross-treatment comparisons require the course
`same` implementation. The pilot's sample result and code counts are excluded
from those comparisons.

## Collecting trial outputs

Pin the course's Python ezr module and choose a one-shot API wrapper that takes
a prompt on stdin and emits only source code on stdout. Configure the wrapper
with one model version and empty conversation history for every call. Disable
memory and prior-session continuation. At ten repeats, the collector makes
600 calls across six treatment combinations.

```sh
python3 collect_trials.py --command "/absolute/path/to/one-shot-wrapper" \
  --model "exact-model-version" --ezr "/absolute/path/to/ezr.py" --repeats 10
```

The collector makes separate directories per treatment and trial and explicitly
passes prior skill source within that trial. Save the exact prompts, responses,
and recorded parse outcomes. Syntax parsing is a preliminary check. Review and
execute generated modules in isolation and record demo/test outcomes before
analyzing the treatments. Preserve each trial's history and apply the same code
counting convention across all seven treatments. Incomplete or failed responses
should be reported with their status.

## AI disclosure and status

Codex drafted the customer requirements, wrote the pilot and collector, and added
the pilot tests. The first pilot split shuffled and sliced by row. A test caught
two records sharing project ID 29 and identical predictor values on opposite
sides of the split. The follow-up groups records by ID when holding projects out.

GPT-6 Luna generated the 600 measured LLM responses. The team wrote
`human.py`. Codex also assisted with experiment analysis, runtime checks,
and report preparation. The pilot tags predate the duplicate-ID fix.

## Human control

Fetch the pinned dataset once with `python3 fetch_data.py`, then run each
demo from the repository root. The default seed is 491.

```sh
python3 human.py remember
python3 human.py guess
python3 human.py certify
python3 human.py flow
python3 human.py blame
python3 human.py justify
python3 human.py choose
python3 human.py fix
python3 human.py spot
python3 human.py race
```

Run `python3 -m unittest discover -s tests` to check the pilot and run all ten
human demos at seeds 491, 492, and 493. The human code counts are in
[human_loc.csv](results/human_loc.csv), measured from the `human-base` through
`step10` tags. The [three-page ACM report](report/report.pdf) includes the
human control and the six Luna treatments.

Dataset source: [MOOT](https://github.com/timm/moot) at
`ca6163861db7b231824ecabc11b15a492b75df34`.
Cite Menzies et al., *MOOT: a Repository of Many Multi-Objective Optimization
Tasks*, [arXiv:2511.16882](https://arxiv.org/abs/2511.16882).

### Codex workflow

Sign in to the Codex CLI and choose a model ID available to your account.
Use an `ezr.py` from a recorded commit of [timm/ezr](https://github.com/timm/ezr).
The runner uses a fresh temporary directory and an ephemeral Codex invocation
for each prompt, with user configuration and memory disabled. Record the
CLI version and model ID for the report.

```sh
python3 run_experiment.py smoke --model "$CSC491_MODEL" \
  --ezr "$CSC491_EZR_PY" --ezr-lua ../seai26f/src/ezr-lua/ezr.lua \
  --out runs-smoke
```

The smoke phase makes 60 calls and produces syntax and LOC summaries.
Review the generated demos in isolation and complete ezr tuning before
the final batch. Run the command with `final` and `--out runs-final` for
ten repeats (600 calls). Use `--repeats` to set a count from 3 through 20.

To pause a batch, press Ctrl-C. Rerun the same command with `--resume`
and the same output directory. Completed responses are reused. If the
interruption happened during a call before its response was saved, that
call may be sent again. The batch manifest checks the model, dataset,
ezr input, requirements, and repeat count before continuing.

The smoke run uses upstream `ezr.py` at commit
`e2d95ae354e586c6bfc60b6b6ab47aff2468d31e`, stored locally in `data/ezr.py`.

On macOS, use a Python 3.12 environment with scikit-learn installed to check
the collected demos at seeds 491, 492, and 493.

```sh
python3 validate_smoke.py runs-smoke data/nasa93dem.csv runs-smoke-analysis/runtime.json
```

The runtime check uses `sandbox-exec` and a 30-second limit per demo.
It checks for a nonempty JSON-serializable dictionary at all three seeds.
Review customer-facing behavior separately before drawing conclusions.

## NASA93 Lua ezr tuning

Run with Lua 5.5.1 and the course source at commit
`5fb51c8174bbaa413864682c25b47dedac9004f6`.

```sh
lua tune_ezr.lua ../seai26f/src/ezr-lua/ezr.lua data/nasa93dem.csv \
  results/ezr/tuning.csv results/ezr/evaluation.csv
```

The script uses the course's `TBL:label` hook to call a proposal simulator.
The simulator returns median outcomes from the five nearest calibration
projects using only proposal predictors. Project IDs stay together across
calibration, tuning, and evaluation. The search receives masked outcomes
and can request up to 12 simulated labels, including three finalists.
Regret compares the selected project's recorded outcome with the best
recorded outcome in the same finalist pool before shortlisting, normalized
against calibration projects. Smaller regret is better.

Each tuning CSV row contains a unique random setting of the seven Lua
controls and two goals averaged over ten tuning seeds. The script ranks
those rows using ezr and evaluates the best setting and Lua defaults on
ten separate seeds in the evaluation partition. Their median regrets
were 0.012658 and 0.011925, respectively. Course `same` returned `false`.
These settings apply to Lua ezr. The Python ezr supplied to Luna has a
different control surface.

The smoke and final batch commands now require a Python environment with
scikit-learn and access to macOS `sandbox-exec`. After collection they
record per-demo runtime statuses in `runtime.json` and aggregate them
in `runtime_counts.csv`. The LOC summaries use parsed responses, so a
generated demo that fails at runtime still contributes its measured LOC.

For the final batch, the runner appends `ezr_nasa_oracle.py` to the pinned
Python ezr source. Both ezr treatments receive this same bundled source
and the same instructions to use default settings. The oracle estimates
masked goals from the five nearest complete training projects. It returns
a labelled copy, so the input proposal stays masked. The run manifest
records the bundled source checksum. The Lua tuning CSVs document the
separate course-Lua tuning exercise.
