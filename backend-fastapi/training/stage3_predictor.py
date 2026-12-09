"""
Stage 3 — blocked-word predictor (char-level LSTM), training + INT8 export.

Reproduces the recipe from Stage3_Complete(2).ipynb (cells 4, 11, 13, 16, 28)
so the deployed checkpoint matches what the paper reports: the LSTM is the
winner in the one-sound condition (top-1 0.305 uncompressed), and dynamic
INT8 quantisation is the selected compression (2.45 MB, 99.4% kept).

Usage:
    python stage3_predictor.py --stage3-dir "C:/path/to/Stage3_Dataset" \
                                --out-dir ./app/models/weights
"""
import argparse
import json
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

# ---------------------------------------------------------------- vocab (fixed, 28 chars + PAD + BOS)
CHARS = " 'abcdefghijklmnopqrstuvwxyz"
PAD, BOS = 0, 1
STOI = {c: i + 2 for i, c in enumerate(CHARS)}
ITOS = {i + 2: c for i, c in enumerate(CHARS)}
V = len(CHARS) + 2
SPACE = STOI[" "]
FILLERS = ["um", "uh", "er"]


def enc(s):
    return [STOI[c] for c in s if c in STOI]


def tidy(t):
    t = t.lower()
    t = re.sub(r"\s*-\s*", " ", t)
    t = re.sub(r"[^a-z' ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def stutter(sentence, rng, max_events=2):
    """Inject disfluencies the way the pipeline's transcriber actually shows them."""
    w = sentence.split()
    out = []
    n_ev = rng.integers(0, max_events + 1)
    spots = set(rng.choice(len(w), size=min(n_ev, len(w)), replace=False)) if len(w) else set()
    for i, x in enumerate(w):
        if i in spots:
            k = rng.random()
            if k < 0.45 and len(x) > 1:
                out += [x[0]] * int(rng.integers(1, 4))
            elif k < 0.75:
                out += [x] * int(rng.integers(1, 3))
            else:
                out.append(FILLERS[int(rng.integers(0, len(FILLERS)))])
        out.append(x)
    return " ".join(out)


class LSTM_LM(nn.Module):
    def __init__(self, d=384, layers=2):
        super().__init__()
        self.emb = nn.Embedding(V, d, padding_idx=PAD)
        self.rnn = nn.LSTM(d, d, layers, batch_first=True, dropout=0.2)
        self.out = nn.Linear(d, V)

    def forward(self, x):
        return self.out(self.rnn(self.emb(x))[0])


def pack_stream(sents, seed):
    r = np.random.default_rng(seed)
    ids = []
    for s in sents:
        ids += [BOS] + enc(stutter(s, r)) + [SPACE]
    return np.array(ids, dtype=np.int64)


def make_batches(stream, batch, seq):
    hi = len(stream) - seq - 1
    while True:
        i = np.random.randint(0, hi, batch)
        yield (
            torch.from_numpy(np.stack([stream[j:j + seq] for j in i])),
            torch.from_numpy(np.stack([stream[j + 1:j + seq + 1] for j in i])),
        )


def train_lm(stream, dev, steps, batch, seq, lr, seed=13):
    torch.manual_seed(seed)
    np.random.seed(seed)
    m = LSTM_LM().to(dev)
    opt = torch.optim.AdamW(m.parameters(), lr=lr, weight_decay=0.01)
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=steps)
    lossf = nn.CrossEntropyLoss(ignore_index=PAD)
    it = make_batches(stream, batch, seq)
    t0 = time.time()
    for step in range(1, steps + 1):
        m.train()
        x, y = next(it)
        loss = lossf(m(x.to(dev)).reshape(-1, V), y.to(dev).reshape(-1))
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(m.parameters(), 1.0)
        opt.step()
        sch.step()
        if step == 20:
            per_step = (time.time() - t0) / step
            print(f"   ~{per_step*1000:.0f} ms/step -> est. {per_step*steps/60:.1f} min for {steps} steps",
                  flush=True)
        if step % 500 == 0:
            print(f"   step {step:>5}/{steps}  loss {loss.item():.3f}  "
                  f"({(time.time()-t0)/60:.1f} min elapsed)", flush=True)
    m.eval()
    return m, (time.time() - t0) / 60


# ---------------------------------------------------------------- inference (same beam search the backend will use)
def next_logprobs(model, contexts, dev, ctx=150):
    seqs = [[BOS] + enc(c)[-(ctx - 1):] for c in contexts]
    L = max(len(q) for q in seqs)
    x = torch.full((len(seqs), L), PAD, dtype=torch.long)
    for i, q in enumerate(seqs):
        x[i, L - len(q):] = torch.tensor(q)
    with torch.no_grad():
        lg = model(x.to(dev))[:, -1]
        lg[:, PAD] = lg[:, BOS] = -1e9
        return torch.log_softmax(lg, -1).cpu().numpy()


def topk_words(model, context, dev, k=3, beam=6, max_len=18, partial=""):
    import math
    beams, done = [(0.0, "")], {}
    for _ in range(max_len):
        if not beams:
            break
        lp = next_logprobs(model, [context + partial + s for _, s in beams], dev)
        cand = []
        for (score, s), row in zip(beams, lp):
            for ci in np.argsort(row)[-beam:]:
                ch = ITOS.get(int(ci))
                if ch is None:
                    continue
                ns = score + float(row[ci])
                if ch == " ":
                    w = partial + s
                    if w and (w not in done or done[w] < ns):
                        done[w] = ns
                else:
                    cand.append((ns, s + ch))
        beams = sorted(cand, reverse=True)[:beam]
    real = {w: v for w, v in done.items()
            if not (len(w) == 1 and w not in ("a", "i")) and w not in FILLERS}
    real = {w: v for w, v in real.items()
            if not any(o != w and o.startswith(w) and real[o] > v - 3.0 for o in real)}
    ranked = sorted(real.items(), key=lambda kv: -kv[1])[:k]
    tot = sum(math.exp(v) for v in real.values()) or 1.0
    return [(w, math.exp(v) / tot) for w, v in ranked]


def evaluate_onset(model, dev, test_cases):
    """Top-1/top-3 in the one-sound condition, and the speak-aloud threshold
    (lowest confidence at which top-1 precision on these cases is >=0.90)."""
    t1 = t3 = 0
    calib = []
    for _, row in test_cases.iterrows():
        ctx = row["context"] + (" " if row["context"] else "")
        tgt = row["blocked_word"]
        g = topk_words(model, ctx + tgt[0] + " ", dev)
        w = [x for x, _ in g]
        t1 += bool(w) and w[0] == tgt
        t3 += tgt in w
        if g:
            calib.append((g[0][1], w[0] == tgt))
    n = len(test_cases)
    calib.sort(key=lambda z: -z[0])
    speak_at, cov = 1.0, 0.0
    for i in range(1, len(calib) + 1):
        if sum(c for _, c in calib[:i]) / i >= 0.90:
            speak_at, cov = calib[i - 1][0], i / len(calib)
    return dict(top1=round(t1 / n, 4), top3=round(t3 / n, 4),
                speak_at=round(float(speak_at), 3), spoken_share=round(cov, 3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage3-dir", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--steps", type=int, default=6000)
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--seq", type=int, default=128)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    if dev == "cpu":
        torch.set_num_threads(8)
    print("device:", dev, " threads:", torch.get_num_threads(), flush=True)

    sentences = pd.read_csv(args.stage3_dir / "sentences.csv")
    train_sents = sentences.loc[sentences.split == "train", "text"].tolist()
    print(f"{len(train_sents):,} training sentences", flush=True)

    stream = pack_stream(train_sents, seed=0)
    print(f"training stream: {len(stream):,} characters", flush=True)

    model, mins = train_lm(stream, dev, args.steps, args.batch, args.seq, args.lr, args.seed)
    print(f"trained in {mins:.1f} min")

    test_cases = pd.read_csv(args.stage3_dir / "test_cases.csv")
    r = evaluate_onset(model, dev, test_cases)
    print(f"UNCOMPRESSED  one-sound top-1 {r['top1']:.3f} top-3 {r['top3']:.3f}  "
          f"(paper: top1 0.305 top3 0.455)")
    print(f"  speak aloud above {r['speak_at']:.2f} confidence ({100*r['spoken_share']:.1f}% of cases)")

    fp32_path = args.out_dir / "stage3_predictor_fp32.pt"
    torch.save({
        "state_dict": model.state_dict(),
        "vocab": CHARS, "pad": PAD, "bos": BOS,
        "onset_top1": r["top1"], "onset_top3": r["top3"],
        "speak_at": r["speak_at"], "spoken_share": r["spoken_share"],
    }, fp32_path)
    print("saved", fp32_path)

    # ---- dynamic INT8 quantisation (Linear + LSTM) — the compression the paper selected
    model_cpu = LSTM_LM()
    model_cpu.load_state_dict(model.state_dict())
    model_cpu = model_cpu.cpu().eval()
    q = torch.ao.quantization.quantize_dynamic(model_cpu, {nn.Linear, nn.LSTM}, dtype=torch.qint8)

    rq = evaluate_onset(q, "cpu", test_cases)
    kept_pct = 100 * rq["top1"] / r["top1"] if r["top1"] else 0.0
    print(f"INT8  one-sound top-1 {rq['top1']:.3f} top-3 {rq['top3']:.3f}  "
          f"({kept_pct:.1f}% of baseline kept, paper: ~99.4%)")

    int8_path = args.out_dir / "stage3_predictor_int8.pt"
    torch.save({
        "state_dict": q.state_dict(),
        "vocab": CHARS, "pad": PAD, "bos": BOS,
        "onset_top1": rq["top1"], "onset_top3": rq["top3"],
        "speak_at": rq["speak_at"], "spoken_share": rq["spoken_share"],
        "kept_pct_of_baseline": kept_pct,
    }, int8_path)
    print("saved", int8_path)

    manifest = {
        "stage": 3,
        "task": "blocked-word prediction",
        "deployed_checkpoint": int8_path.name,
        "uncompressed_checkpoint": fp32_path.name,
        "vocab": CHARS,
        "input": "verbatim partial transcript up to and including the blocked fragment",
        "uncompressed_onset_top1": r["top1"],
        "deployed_onset_top1": rq["top1"],
        "kept_pct_of_baseline": kept_pct,
        "speak_at_confidence": rq["speak_at"],
    }
    (args.out_dir / "stage3_manifest.json").write_text(json.dumps(manifest, indent=2))
    print("\ndone.")


if __name__ == "__main__":
    main()
