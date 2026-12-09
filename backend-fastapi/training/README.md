# Training scripts

Reproduce the Stage 1 and Stage 3 checkpoints that `app/models/weights/`
serves, from the datasets in `LAM_FYP/SEP28k_Package` and
`LAM_FYP/Stage3_Dataset` (not committed here — see below).

Stage 2 (speech recognition) needs no training: the deployed model,
`facebook/mms-1b-all`, is used zero-shot and loaded straight from Hugging
Face Hub at serve time. See `../DECISIONS.md`.

## Setup

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt --index-url https://download.pytorch.org/whl/cpu
```

(Drop `--index-url` if you have a CUDA GPU and want the GPU build instead —
training is faster but the CPU build works fine for these model sizes.)

## Run

```
.venv\Scripts\python stage1_detector.py --sep28k-dir "path\to\SEP28k_Package" --out-dir ..\app\models\weights
.venv\Scripts\python stage3_predictor.py --stage3-dir "path\to\Stage3_Dataset" --out-dir ..\app\models\weights
```

Each script trains the uncompressed baseline, applies the paper's selected
compression (90% pruning for Stage 1, INT8 dynamic quantisation for Stage
3), evaluates both, and writes:

- `stage{1,3}_{...}_fp32.pt` — uncompressed baseline (reference only)
- `stage{1,3}_{...}_{pruned90,int8}.pt` — the deployed checkpoint
- `stage{N}_manifest.json` — which checkpoint is deployed, its accuracy,
  and the metadata the serving code needs (class names / vocab / thresholds)

Expect numbers close to the paper's (Table 5/6 for Stage 1, Table 8 for
Stage 3) but not identical — the original run's exact seed-by-seed
checkpoints were never saved, so these are freshly trained, same recipe.

## Why these files aren't committed

`SEP28k_Package/features/X.npy` is ~280 MB (precomputed log-mel features —
SEP-28k's audio itself isn't redistributable). Keep dataset packages out
of this repo; copy them locally or from wherever the team shares large
files, and pass the path with `--sep28k-dir` / `--stage3-dir`.
