"""
Stage 1 — disfluency detector (2D-CNN), training + pruning export.

Reproduces the recipe from Acoustic_5Models(1).ipynb (cells 2, 3, 7, 26) so
the deployed checkpoint matches what the paper reports. Trains the
uncompressed baseline, then prunes it 90% (global L1 magnitude pruning,
fine-tuned with the mask held in place), which is the version selected for
the pipeline (Table 10 of the paper: 0.24 MB, 96.5% of baseline F1 kept).

The original Colab run never saved the pruned checkpoint to disk, only
`teacher.pt` and the (unused) distilled `student.pt` — this script
regenerates it from scratch, deterministically given the same seed and data.

Usage:
    python stage1_detector.py --sep28k-dir "C:/path/to/SEP28k_Package" \
                               --out-dir ./app/models/weights
"""
import argparse
import copy
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.utils.prune as prune
from sklearn.metrics import f1_score, roc_auc_score
from torch.utils.data import DataLoader, TensorDataset

CLASSES = ["Prolongation", "Block", "SoundRep", "WordRep", "Interjection"]
N_CLASSES = len(CLASSES)


class CNN2D(nn.Module):
    """40x300 log-mel spectrogram -> 5 independent sigmoid disfluency scores."""

    def __init__(self, c=32):
        super().__init__()

        def blk(i, o):
            return nn.Sequential(
                nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(),
                nn.Conv2d(o, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(),
                nn.MaxPool2d(2),
            )

        self.f = nn.Sequential(blk(1, c), blk(c, c * 2), blk(c * 2, c * 4))
        self.head = nn.Sequential(
            nn.AdaptiveAvgPool2d(1), nn.Flatten(),
            nn.Dropout(0.3), nn.Linear(c * 4, N_CLASSES),
        )

    def forward(self, x):
        return self.head(self.f(x.unsqueeze(1)))


def load_data(sep28k_dir: Path):
    X = np.load(sep28k_dir / "features" / "X.npy")
    dfm = pd.read_csv(sep28k_dir / "features" / "meta.csv")
    Y = [c + "_y" for c in CLASSES]

    idx = {s: np.where(dfm.split.values == s)[0] for s in ["train", "dev", "test"]}
    mu = X[idx["train"]].astype(np.float32).mean()
    sd = X[idx["train"]].astype(np.float32).std()

    def tens(split):
        x = torch.from_numpy((X[idx[split]].astype(np.float32) - mu) / sd)
        y = torch.from_numpy(dfm.loc[idx[split], Y].values.astype(np.float32))
        return TensorDataset(x, y)

    ds = {s: tens(s) for s in idx}

    ytr = dfm.loc[idx["train"], Y].values
    pos = ytr.sum(0)
    neg = len(ytr) - pos
    pos_w = torch.tensor(neg / np.maximum(pos, 1), dtype=torch.float32)

    prev = dfm.loc[idx["test"], Y].values.mean(0)
    trivial = float(np.mean(2 * prev / (1 + prev)))
    return ds, pos_w, trivial, dict(mu=float(mu), sd=float(sd))


def evaluate(model, loader, dev, thr=None):
    model.eval()
    P, T = [], []
    with torch.no_grad():
        for xb, yb in loader:
            P.append(torch.sigmoid(model(xb.to(dev))).cpu().numpy())
            T.append(yb.numpy())
    P, T = np.concatenate(P), np.concatenate(T)
    if thr is None:
        grid = np.linspace(0.05, 0.95, 37)
        thr = np.array([
            grid[int(np.argmax([
                f1_score(T[:, k], (P[:, k] > g).astype(int), zero_division=0) for g in grid
            ]))]
            for k in range(N_CLASSES)
        ])
    Yh = (P > thr).astype(int)
    f1 = [f1_score(T[:, k], Yh[:, k], zero_division=0) for k in range(N_CLASSES)]
    auc = [roc_auc_score(T[:, k], P[:, k]) if T[:, k].sum() else np.nan for k in range(N_CLASSES)]
    return dict(f1=f1, macro_f1=float(np.mean(f1)), macro_auc=float(np.nanmean(auc)), thr=thr)


def train_one(ds, pos_w, dev, steps, batch, lr, patience, eval_every, seed):
    torch.manual_seed(seed)
    np.random.seed(seed)
    tl = DataLoader(ds["train"], batch_size=batch, shuffle=True, drop_last=True)
    vl = DataLoader(ds["dev"], batch_size=256)

    model = CNN2D().to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-2)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=steps)
    lossf = nn.BCEWithLogitsLoss(pos_weight=pos_w.to(dev))

    best, best_sd, bad, step = -1, None, 0, 0
    it = iter(tl)
    t0 = time.time()
    while step < steps:
        model.train()
        try:
            xb, yb = next(it)
        except StopIteration:
            it = iter(tl)
            xb, yb = next(it)
        opt.zero_grad()
        lossf(model(xb.to(dev)), yb.to(dev)).backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        step += 1
        if step == 20:
            per_step = (time.time() - t0) / step
            print(f"  ~{per_step*1000:.0f} ms/step -> est. {per_step*steps/60:.1f} min for {steps} steps",
                  flush=True)
        if step % eval_every == 0:
            m = evaluate(model, vl, dev)
            elapsed = time.time() - t0
            print(f"  step {step:>5}/{steps}  dev macro F1 {m['macro_f1']:.4f}  "
                  f"({elapsed/60:.1f} min elapsed)", flush=True)
            if m["macro_f1"] > best:
                best, best_sd, bad = m["macro_f1"], copy.deepcopy(model.state_dict()), 0
            else:
                bad += 1
                if bad >= patience:
                    print(f"  early stop at step {step} (no improvement for {patience} checks)",
                          flush=True)
                    break
    model.load_state_dict(best_sd)
    return model


def fine_tune(model, ds, pos_w, dev, steps, lr, batch):
    tl = DataLoader(ds["train"], batch_size=batch, shuffle=True, drop_last=True)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-2)
    lossf = nn.BCEWithLogitsLoss(pos_weight=pos_w.to(dev))
    it = iter(tl)
    model.train()
    t0 = time.time()
    for step in range(1, steps + 1):
        try:
            xb, yb = next(it)
        except StopIteration:
            it = iter(tl)
            xb, yb = next(it)
        opt.zero_grad()
        lossf(model(xb.to(dev)), yb.to(dev)).backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        if step % 200 == 0:
            print(f"    fine-tune step {step}/{steps}  ({(time.time()-t0)/60:.1f} min)", flush=True)
    return model


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sep28k-dir", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--steps", type=int, default=3000)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--patience", type=int, default=6)
    ap.add_argument("--eval-every", type=int, default=250)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--prune-amount", type=float, default=0.9)
    ap.add_argument("--prune-steps", type=int, default=600)
    ap.add_argument("--prune-lr", type=float, default=1e-4)
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    if dev == "cpu":
        torch.set_num_threads(8)
    print("device:", dev, " threads:", torch.get_num_threads())

    ds, pos_w, trivial, norm = load_data(args.sep28k_dir)
    print(f"trivial baseline macro F1 = {trivial:.3f}  <- model must beat this")

    t0 = time.time()
    model = train_one(ds, pos_w, dev, args.steps, args.batch, args.lr,
                       args.patience, args.eval_every, args.seed)
    print(f"trained baseline in {(time.time()-t0)/60:.1f} min")

    vl = DataLoader(ds["dev"], batch_size=256)
    sl = DataLoader(ds["test"], batch_size=256)
    d = evaluate(model, vl, dev)
    t = evaluate(model, sl, dev, thr=d["thr"])
    print(f"UNCOMPRESSED  test macro F1 {t['macro_f1']:.4f}  (paper: ~0.380)")
    for c, v in zip(CLASSES, t["f1"]):
        print(f"  {c:<14} {v:.3f}")

    teacher_path = args.out_dir / "stage1_detector_fp32.pt"
    torch.save({
        "state_dict": model.state_dict(),
        "classes": CLASSES,
        "norm": norm,
        "thresholds": d["thr"].tolist(),
        "test_macro_f1": t["macro_f1"],
        "test_f1_per_class": dict(zip(CLASSES, t["f1"])),
    }, teacher_path)
    print("saved", teacher_path)

    # ---- pruning: global L1 magnitude pruning + fine-tune with mask held in place
    # Only the deployed target amount is pruned here (not the full 30/50/70/90
    # sweep) -- the sweep already lives in the paper's Table 10 from the
    # original experiments; regenerating it isn't needed to get a deployable
    # checkpoint, and skipping it is a 4x cut in CPU time.
    print(f"\npruning {int(args.prune_amount*100)}% + fine-tuning {args.prune_steps} steps")
    pruned = CNN2D().to(dev)
    pruned.load_state_dict(model.state_dict())
    tgt = [(m, "weight") for m in pruned.modules() if isinstance(m, (nn.Conv2d, nn.Linear))]
    prune.global_unstructured(tgt, pruning_method=prune.L1Unstructured, amount=args.prune_amount)
    pruned = fine_tune(pruned, ds, pos_w, dev, args.prune_steps, args.prune_lr, args.batch)
    for mod, n in tgt:
        prune.remove(mod, n)

    dp = evaluate(pruned, vl, dev)
    tp = evaluate(pruned, sl, dev, thr=dp["thr"])
    kept_pct = 100 * tp["macro_f1"] / t["macro_f1"]
    print(f"PRUNED {int(args.prune_amount*100)}%  test macro F1 {tp['macro_f1']:.4f} "
          f"({kept_pct:.1f}% of baseline kept, paper: ~96.5%)")

    pruned_path = args.out_dir / "stage1_detector_pruned90.pt"
    torch.save({
        "state_dict": pruned.state_dict(),
        "classes": CLASSES,
        "norm": norm,
        "thresholds": dp["thr"].tolist(),
        "test_macro_f1": tp["macro_f1"],
        "test_f1_per_class": dict(zip(CLASSES, tp["f1"])),
        "kept_pct_of_baseline": kept_pct,
        "prune_amount": args.prune_amount,
    }, pruned_path)
    print("saved", pruned_path)

    manifest = {
        "stage": 1,
        "task": "disfluency detection",
        "deployed_checkpoint": pruned_path.name,
        "uncompressed_checkpoint": teacher_path.name,
        "classes": CLASSES,
        "input": "40x300 log-mel spectrogram, 25ms/10ms, 16kHz, standardised with norm.mu/norm.sd",
        "uncompressed_test_macro_f1": t["macro_f1"],
        "deployed_test_macro_f1": tp["macro_f1"],
        "kept_pct_of_baseline": kept_pct,
        "trivial_baseline_macro_f1": trivial,
    }
    (args.out_dir / "stage1_manifest.json").write_text(json.dumps(manifest, indent=2))
    print("\ndone.")


if __name__ == "__main__":
    main()
