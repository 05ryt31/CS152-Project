# Lost Across Paradigms

Evaluating LLM-based code migration within and between programming paradigms.
CS 152 (Programming Paradigms), SJSU, Fall 2026. Authors: Ellen Moon, Ryuto Kawabata.

We translate 15 benchmark problems along all 30 directed pairs of six languages (Python, JavaScript, Java,
Scheme, Haskell, Prolog) with Qwen2.5-Coder-7B-Instruct, then score each translation for correctness (tests run in
Docker), idiomaticity (a manual rubric plus static heuristics), and size. A paradigm advisor recommends a target
paradigm per problem, and we compare its picks with ours and with the empirical results.

## Results at a glance

| Run | Model | Translations | Mean pass rate | Compiled | Mean rubric |
|---|---|---|---|---|---|
| `base01` (primary) | Qwen2.5-Coder-7B-Instruct, 4-bit NF4, zero-shot, greedy | 450 | 0.31 | 213 / 450 | 0.88 |
| `finetune01` | same + QLoRA adapter on Rosetta Code pairs | 450 | 0 full passes, 8 partial | 53 / 450 | 0.96 |

- Write-ups: `results/base01_analysis/base01_ANALYSIS.md` and `results/finetune01_analysis/finetune01_ANALYSIS.md`.
- Heatmaps: the `*.png` files in the same folders.
- Advisor comparison: `results/advisor/base01/COMPARISON.md`.
- Fine-tuning outcome (NO-GO): `pipeline/model.lock.json` and `pipeline/MODEL.md`.

## Layout

```
benchmark/   15 problems: SPEC.md, tests.json, and a reference program in each of the six languages
harness/     Docker runners for the six languages (run_harness.sh); ENVIRONMENT.md lists the versions
pipeline/    prompt template (prompts/v1.md), matrix.json, migrate.py (translate), collect.py (score with harness)
pipeline/data/  Rosetta Code training data (train.jsonl, validation.jsonl) and the script that built it
eval/rubrics/   idiomaticity rubrics, one per paradigm family
evals/       heuristics.py, aggregate.py, figures.py, interrater.py; RUBRICS.md documents the rubric CSV
advisor/     paradigm advisor (advisor.py), our own picks (OPTIMAL.md), compare.py (RQ4)
notebooks/   Colab notebooks for inference, the matrix run, fine tuning, and the advisor
results/     raw/<run>/ (every generated program + meta.json), <run>_analysis/ (CSVs, JSON, figures), advisor/<run>/
```

## Requirements

| What | Needed for | Version used |
|---|---|---|
| Python 3.10+ (stdlib only) | every script except figures and generation | 3.14 |
| `matplotlib`, `seaborn`, `pandas` | `evals/figures.py` | |
| Docker with Compose v2, and `bash` | running the tests (harness, `collect.py`) | |
| GPU with about 15 GB (Colab T4 is enough), `transformers>=4.45,<5`, `accelerate`, `peft`, `bitsandbytes` | generating translations or advisor answers | |

The harness images pin each language runtime:

| Language | Runtime |
|---|---|
| Python | 3.14.7 |
| JavaScript | Node 26.10 |
| Java | Temurin JDK 25 |
| Scheme | CHICKEN 5.3.0 |
| Haskell | GHC 9.14.1 |
| Prolog | SWI-Prolog 10.0.2 |

On Windows, use Git Bash with Docker Desktop, and keep the repository's LF line endings. See
`harness/EXECUTION.md`.

Run every command from the repository root.

## Reproducing the results

All raw outputs are committed, so each level below can start from the files that the level before it produced.
Use `--run-id finetune01` in place of `base01` for the fine-tuned run.

### 1. Analysis only (no GPU, no Docker)

Rebuilds the aggregate CSV, statistics, and figures from the committed test results, rubric scores, and generated
programs.

```bash
python evals/heuristics.py --run-id base01   # -> results/base01_analysis/base01_heuristics.json
python evals/aggregate.py --run-id base01    # -> base01_aggregate.csv, base01_extra.json
pip install matplotlib seaborn pandas
python evals/figures.py --run-id base01      # -> base01_{language,paradigm}_*.png
python advisor/compare.py --advisor-run base01 --eval-run base01   # -> results/advisor/base01/COMPARISON.md
python advisor/write_table.py --run-id base01                      # -> results/advisor/base01/SUMMARY.md
```

`aggregate.py` reads three inputs from `results/base01_analysis/`:

| File | What it holds | Where it comes from |
|---|---|---|
| `base01.csv` | test results | step 2 |
| `base01_heuristics.json` | static heuristics | `evals/heuristics.py` above |
| `base01_rubric.csv` | manual rubric scores | scored by hand; the format is in `evals/RUBRICS.md` |

### 2. Re-run the tests (Docker)

Runs every generated program in `results/raw/base01/` against its `tests.json`.

```bash
cd harness && ./run_harness.sh -f harness/tests/smoke_hello_world && cd ..   # smoke test: all six runtimes
python pipeline/collect.py --run-id base01 --out results/base01_analysis/base01.csv
```

Pass `--out` as shown. Without it, `collect.py` writes `results/base01.csv`, which `aggregate.py` does not read.
The first run builds the Docker images, which takes a while.

### 3. Regenerate the translations (GPU)

Run `notebooks/02_run_matrix.ipynb` on Colab, or run the command directly on a machine with a GPU:

```bash
pip install "transformers>=4.45,<5" accelerate peft bitsandbytes
python pipeline/test_pipeline.py    # self-check of the prompt and extraction code, no model needed
python pipeline/migrate.py --run-id base01 --problems-dir benchmark --backend hf --load-4bit
python pipeline/migrate.py --run-id finetune01 --problems-dir benchmark --backend hf --load-4bit --adapter
```

- With no `--priority` or `--pairs`, the run covers all 30 pairs of `pipeline/matrix.json` for 15 problems, which is
  450 translations.
- Output goes to `results/raw/<run_id>/<problem>/<src>_to_<tgt>/`. The run is resumable: a pair folder whose
  `meta.json` has status `ok` is skipped.
- On Colab, pass `--results-dir` pointing at Drive, then copy the run folder into `results/raw/`.
- The model, model revision, adapter revision, and decoding settings (temperature 0, 2,048 new tokens, seed 0) are
  pinned in `pipeline/model.lock.json`.
- The run id becomes part of a Java package name, so it must match `[a-z][a-z0-9_]*`.

`base01` used an earlier version of `prompts/v1.md` that differed only in three characters (U+2026 instead of
`...`). Its hash is recorded in `model.lock.json`. Greedy decoding on a GPU is not guaranteed to be bit-identical
across hardware and library versions, so regenerated programs can differ slightly from the committed ones.

### 4. Re-run the advisor (GPU)

```bash
python advisor/advisor.py --run-id base01 --problems-dir benchmark --backend hf --load-4bit
python advisor/advisor.py --run-id finetune01 --problems-dir benchmark --backend hf --load-4bit --adapter
```

Output goes to `results/advisor/<run_id>/<problem>/response.json`. On Colab, use `notebooks/04_run_advisor.ipynb`.
Then run `compare.py` and `write_table.py` from step 1.

### 5. Rebuild the training data and adapter (optional)

```bash
pip install datasets
python pipeline/rosetta_write.py   # -> pipeline/data/train.jsonl (4,500) and validation.jsonl (480)
```

Then train with `notebooks/03_fine_tune.ipynb` (QLoRA with Unsloth on a Colab T4, about 5 to 6 hours). The adapter
used for `finetune01` is `ellm135/lost-across-paradigms` on Hugging Face, at the revision pinned in
`model.lock.json`. The Rosetta Code data comes from the `christopher/rosetta-code` dataset (GFDL).

### Inter-rater check (optional)

The rubric was scored by a single rater. `evals/interrater.py` supports a second, blind rater:

1. A stratified sample of 45 translations is already in `results/base01_analysis/base01_rubric_rater2.csv`. It was
   drawn with `python evals/interrater.py sample --run-id base01`.
2. The second rater fills in `item1`–`item6` without looking at `base01_rubric.csv`.
3. Compute the weighted kappa:

```bash
python evals/interrater.py kappa --run-id base01
```

## Links

Proposal: `CS_152_Project_Proposal.pdf` (Canvas). Task board: [CS152 Kanban](https://github.com/users/05ryt31/projects/5).
