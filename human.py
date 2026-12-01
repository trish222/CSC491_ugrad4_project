"""Team-written control for the NASA93 project planning skills."""
import argparse
import csv
import json
from math import comb
from pathlib import Path
from random import Random
from collections import Counter
from statistics import mean, median

DATA = Path(__file__).parent / "data" / "nasa93dem.csv"
GOALS = ("Kloc+", "Effort-", "Defects-")
LEVELS = ("vl", "l", "n", "h", "vh", "xh")

def load():
    with DATA.open(newline="") as f:
        rows = list(csv.DictReader(f))
    return [{k: float(v) if k in GOALS else v.strip() for k, v in row.items()}
            for row in rows]

def split(seed):
    rows = load()
    Random(seed).shuffle(rows)
    holdout_ids = {row["idX"] for row in rows[:20]}
    history = [row for row in rows if row["idX"] not in holdout_ids]
    holdout = [row for row in rows if row["idX"] in holdout_ids]
    return history, holdout    

def distance(a, b, exclude=()):
    keys = [k for k in a if k.islower() and k not in exclude and a[k] != "?" and b[k] != "?"]
    return mean(a[k] != b[k] for k in keys) if keys else 1.0

def peers(row, history, count=5):
    return sorted(history, key=lambda other: distance(row, other))[:count]

def typical(rows):
    return {k: median(r[k] for r in rows) for k in GOALS}

def score(row, history, weights=(1, 1, 1)):
    gaps = []
    for k, w in zip(GOALS, weights):
        lo = min(r[k] for r in history)
        hi = max(r[k] for r in history)
        ideal = hi if k.endswith("+") else lo
        gaps.append(w * abs(row[k] - ideal) / (hi - lo or 1))
    return max(gaps)

def matched_comparison(history, feature, goal):
    high = [r for r in history if r[feature] in LEVELS[3:]]
    low = [r for r in history if r[feature] in LEVELS[:3]]
    gaps = []
    for row in high:
        if not low:
            break
        peer = min(low, key=lambda o: distance(row, o, (feature,)))
        low.remove(peer)
        gaps.append(row[goal] - peer[goal])
    wins = sum(g < 0 for g in gaps)
    losses = sum(g > 0 for g in gaps)
    n = wins + losses
    p = min(1.0, 2 * sum(comb(n, i) for i in range(min(wins, losses) + 1)) / 2 ** n)
    return {"pairs": len(gaps), "median_difference": median(gaps) if gaps else None,
            "sign_test_p": p, "evidence_of_lower_outcome": wins > losses and p <= 0.025}

def residual(row, history, goal):
    return row[goal] - typical(peers(row, history))[goal]

def shortlist(history, proposals, budget, weights):
    return sorted(proposals,
                  key=lambda row: score(typical(peers(row, history)), history, weights))[:budget]

#skills

def remember(history, test):
    best = sorted(history, key=lambda r: score(r, history))[:5]
    return {"strong_projects": [r["idX"] for r in best],
            "typical_near_proposal": typical(peers(test[0], history))}

def guess(history, test):
    t = typical(peers(test[0], history))
    return {"effort_person_months": t["Effort-"], "defects": t["Defects-"]}

def certify(history, test):
    return {"analyst_capability": matched_comparison(history, "acap", "Effort-"),
            "tool_support": matched_comparison(history, "tool", "Defects-")}

def flow(history, test):
    targets = typical(history)
    effort_target = targets["Effort-"]
    defect_target = targets["Defects-"]

    met_count = 0
    arrivals = []
    for project in test:
        predicted_effort = guess(history, [project])["effort_person_months"]

        if project["Effort-"] <= effort_target and project["Defects-"] <= defect_target:
            met_count += 1

        arrivals.append({
            "project": project["idX"],
            "met_targets_so_far": met_count,
            "budget_alert": predicted_effort > effort_target,
        })
    return {"targets": targets, "arrivals": arrivals}

def blame(history, test):
    worst = max(test, key=lambda project: residual(project, history, "Effort-"))
    worst_peers = peers(worst, history)

    differences = {}
    for feature in worst:
        if feature.islower() and all(peer[feature] != worst[feature] for peer in worst_peers):
            differences[feature] = worst[feature]

    by_defects = sorted(test, key=lambda project: residual(project, history, "Defects-"))
    defect_outliers = by_defects[-5:]

    conditions = Counter()
    for project in defect_outliers:
        for feature in project:
            if feature.islower() and project[feature] != "?":
                conditions[f"{feature}={project[feature]}"] += 1

    return {"effort_project": worst["idX"],
            "effort_differences": differences,
            "frequent_conditions_for_defect_outliers": conditions.most_common(8)}

def justify(history, test):
    budget = typical(history)["Effort-"]

    predicted = {}
    for project in test:
        predicted[project["idX"]] = guess(history, [project])["effort_person_months"]

    ranked = sorted(test, key=lambda project: predicted[project["idX"]])
    under = [project for project in ranked if predicted[project["idX"]] <= budget]
    over = [project for project in ranked if predicted[project["idX"]] > budget]

    pairs = [(a, b) for a in under for b in over]
    closest = min(pairs, key=lambda pair: distance(*pair), default=None)

    shown = [test[0]]
    if closest:
        shown += list(closest)

    evidence = []
    for project in shown:
        evidence.append({
            "project": project["idX"],
            "estimate": guess(history, [project]),
            "past_projects": [{"id": peer["idX"], "effort": peer["Effort-"]}
                              for peer in peers(project, history)],
        })

    return {"budget": budget,
            "opposite_ratings_found": closest is not None,
            "evidence": evidence}

def choose(history, test):
    strategies = {"effort_and_defects": (0, 1, 1),
                  "defects_first": (0, 0.25, 1)}
    picks = {}
    for label, weights in strategies.items():
        picks[label] = [project["idX"] for project in shortlist(history, test, 4, weights)]
    return picks

def fix(history, test):
    proposal = test[0]
    baseline = guess(history, [proposal])
    targets = typical(history)

    options = []
    for feature in ("tool", "pmat", "docu"):
        current = proposal[feature]
        if current not in LEVELS:
            continue
        seen_ratings = {row[feature] for row in history}
        better_ratings = seen_ratings.intersection(LEVELS[LEVELS.index(current) + 1:])
        for new in better_ratings:
            steps = LEVELS.index(new) - LEVELS.index(current)
            changed = dict(proposal, **{feature: new})
            options.append((steps, feature, new, guess(history, [changed])))

    result = {"baseline": baseline}
    for metric, goal in (("effort_person_months", "Effort-"), ("defects", "Defects-")):
        feasible = []
        for option in options:
            value = option[3][metric]
            if value <= targets[goal] and value < baseline[metric]:
                feasible.append(option)
        result[metric] = min(feasible, default=None,
                             key=lambda option: (option[0], option[3][metric], option[1]))
    return result

def spot(history, test):
    def nearest_gap(project):
        closest = peers(project, history, 1)[0]
        return distance(project, closest)

    def defect_surprise(project):
        return abs(residual(project, history, "Defects-"))

    far = sorted(test, key=nearest_gap, reverse=True)
    unusual = sorted(test, key=defect_surprise, reverse=True)

    return {"proposals_to_review": [project["idX"] for project in far[:3]],
            "records_to_double_check": [project["idX"] for project in unusual[:3]]}

def race(history, test):
    targets = typical(history)
    effort_target = targets["Effort-"]
    defect_target = targets["Defects-"]

    peer_error = mean(abs(residual(project, history, "Effort-")) for project in test)
    typical_error = mean(abs(project["Effort-"] - effort_target) for project in test)

    picks = {"shortlist": shortlist(history, test, 4, (0, 1, 1)),
             "random": Random(491).sample(test, 4)}

    hits = {}
    for label, projects in picks.items():
        hits[label] = sum(1 for project in projects
                          if project["Effort-"] <= effort_target
                          and project["Defects-"] <= defect_target)

    return {"effort_mae": {"peer_estimate": peer_error,
                           "typical_effort": typical_error},
            "review_budget": 4,
            "hits": hits}


SKILLS = {"remember": remember,
          "guess": guess,
          "certify": certify,
          "flow": flow,
          "blame": blame,
          "justify": justify,
          "choose": choose,
          "fix": fix,
          "spot": spot,
          "race": race}




def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", choices=SKILLS)
    parser.add_argument("--seed", type=int, default=491)
    args = parser.parse_args()
    print(json.dumps(SKILLS[args.skill](*split(args.seed)), indent=2))


if __name__ == "__main__":
    main()