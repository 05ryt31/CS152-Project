"""Inter-rater check for the idiomaticity rubric (#27).

1. sample: draw a stratified sample of a run's translations for a second, blind rater.
   45 translations by default, 15 per target paradigm family, spread evenly over the target languages.
   Writes results/<run>_analysis/<run>_rubric_rater2.csv with empty item columns and the path of each file.
2. Rater 2 fills item1..item6 (0-2, rubric in eval/rubrics/) without opening <run>_rubric.csv.
3. kappa: quadratic-weighted Cohen's kappa between rater 1 (<run>_rubric.csv) and rater 2, per item and on the
   0-12 total, plus exact agreement.

Usage (from the repo root):
    python evals/interrater.py sample --run-id base01
    python evals/interrater.py kappa --run-id base01
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ITEMS = [f"item{i}" for i in range(1, 7)]
KEY = ("problem", "src", "tgt")
SEED = 152


def paths(run_id: str) -> tuple[Path, Path]:
    d = ROOT / "results" / f"{run_id}_analysis"
    return d / f"{run_id}_rubric.csv", d / f"{run_id}_rubric_rater2.csv"


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def stratified(rows: list[dict], families: dict[str, str], per_family: int, seed: int) -> list[dict]:
    """per_family rows from each target family, round-robin over that family's target languages."""
    rng = random.Random(seed)
    by_family: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_family[families[r["tgt"]]][r["tgt"]].append(r)
    picked = []
    for family in sorted(by_family):
        pools = [rng.sample(v, len(v)) for _, v in sorted(by_family[family].items())]
        taken = 0
        while taken < per_family and any(pools):
            for pool in pools:
                if pool and taken < per_family:
                    picked.append(pool.pop())
                    taken += 1
    return sorted(picked, key=lambda r: tuple(r[k] for k in KEY))


def target_file(run_id: str, r: dict) -> str:
    pair = ROOT / "results" / "raw" / run_id / r["problem"] / f"{r['src']}_to_{r['tgt']}"
    meta = json.loads((pair / "meta.json").read_text(encoding="utf-8"))
    return (pair / meta["target_file"]).relative_to(ROOT).as_posix()


def sample(run_id: str, per_family: int) -> None:
    rater1, rater2 = paths(run_id)
    if rater2.exists():
        raise SystemExit(f"{rater2.relative_to(ROOT)} already exists; delete it to draw a new sample")
    matrix = json.loads((ROOT / "pipeline" / "matrix.json").read_text(encoding="utf-8"))
    families = {k: v["family"] for k, v in matrix["languages"].items()}
    picked = stratified(read_csv(rater1), families, per_family, SEED)
    with open(rater2, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[*KEY, *ITEMS, "file"], lineterminator="\n")
        writer.writeheader()
        for r in picked:
            writer.writerow({**{k: r[k] for k in KEY}, **{i: "" for i in ITEMS}, "file": target_file(run_id, r)})
    print(f"wrote {rater2.relative_to(ROOT)} ({len(picked)} rows)")


def weighted_kappa(a: list[int], b: list[int], k: int) -> float:
    """Quadratic-weighted Cohen's kappa for ratings in 0..k-1."""
    n = len(a)
    observed = [[0] * k for _ in range(k)]
    for x, y in zip(a, b):
        observed[x][y] += 1
    rows = [sum(observed[i]) for i in range(k)]
    cols = [sum(observed[i][j] for i in range(k)) for j in range(k)]
    weight = [[(i - j) ** 2 / (k - 1) ** 2 for j in range(k)] for i in range(k)]
    disagree_obs = sum(weight[i][j] * observed[i][j] for i in range(k) for j in range(k))
    disagree_exp = sum(weight[i][j] * rows[i] * cols[j] / n for i in range(k) for j in range(k))
    return 1.0 if disagree_exp == 0 else 1 - disagree_obs / disagree_exp


def kappa(run_id: str) -> None:
    rater1_path, rater2_path = paths(run_id)
    first = {tuple(r[k] for k in KEY): r for r in read_csv(rater1_path)}
    second = [r for r in read_csv(rater2_path) if all(r[i].strip() for i in ITEMS)]
    if not second:
        raise SystemExit(f"no fully scored rows in {rater2_path.relative_to(ROOT)}")
    pairs = [(first[tuple(r[k] for k in KEY)], r) for r in second]
    print(f"{len(pairs)} translations scored by both raters\n")
    print(f"{'':8s} {'kappa_w':>8s} {'exact':>6s}")
    for item in ITEMS:
        a = [int(p[item]) for p, _ in pairs]
        b = [int(q[item]) for _, q in pairs]
        exact = sum(x == y for x, y in zip(a, b)) / len(a)
        print(f"{item:8s} {weighted_kappa(a, b, 3):8.2f} {exact:6.0%}")
    a = [sum(int(p[i]) for i in ITEMS) for p, _ in pairs]
    b = [sum(int(q[i]) for i in ITEMS) for _, q in pairs]
    exact = sum(x == y for x, y in zip(a, b)) / len(a)
    print(f"{'total':8s} {weighted_kappa(a, b, 13):8.2f} {exact:6.0%}")


def self_check() -> None:
    assert weighted_kappa([0, 1, 2, 2], [0, 1, 2, 2], 3) == 1.0
    assert weighted_kappa([0, 2, 0, 2], [2, 0, 2, 0], 3) < 0
    rows = [{"problem": f"p{i}", "src": "x", "tgt": t} for i in range(6) for t in ("python", "java", "prolog")]
    picked = stratified(rows, {"python": "imp", "java": "imp", "prolog": "logic"}, 4, SEED)
    assert sum(r["tgt"] == "python" for r in picked) == 2 and sum(r["tgt"] == "prolog" for r in picked) == 4


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["sample", "kappa"])
    ap.add_argument("--run-id", default="base01")
    ap.add_argument("--per-family", type=int, default=15)
    args = ap.parse_args(argv)
    self_check()
    if args.command == "sample":
        sample(args.run_id, args.per_family)
    else:
        kappa(args.run_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
