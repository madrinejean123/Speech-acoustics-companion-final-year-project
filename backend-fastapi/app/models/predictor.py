"""Stage 3 — blocked-word prediction: char-LSTM + beam search.

topk_words()/next_logprobs() are ported verbatim from
training/stage3_predictor.py (itself ported from Stage3_Complete(2).ipynb,
cell 4), so the deployed model behaves exactly as evaluated.
"""
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

from app.core.config import get_settings
from app.models.architectures import BOS, FILLERS, ITOS, PAD, V, LSTM_LM, enc


def next_logprobs(model, contexts: list[str], ctx: int = 150) -> np.ndarray:
    seqs = [[BOS] + enc(c)[-(ctx - 1):] for c in contexts]
    length = max(len(q) for q in seqs)
    x = torch.full((len(seqs), length), PAD, dtype=torch.long)
    for i, q in enumerate(seqs):
        x[i, length - len(q):] = torch.tensor(q)
    with torch.no_grad():
        lg = model(x)[:, -1]
        lg[:, PAD] = lg[:, BOS] = -1e9
        return torch.log_softmax(lg, -1).numpy()


def topk_words(
    model, context: str, k: int = 3, beam: int = 6, max_len: int = 18, partial: str = ""
) -> list[tuple[str, float]]:
    beams, done = [(0.0, "")], {}
    for _ in range(max_len):
        if not beams:
            break
        lp = next_logprobs(model, [context + partial + s for _, s in beams])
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
    real = {
        w: v for w, v in done.items()
        if not (len(w) == 1 and w not in ("a", "i")) and w not in FILLERS
    }
    real = {
        w: v for w, v in real.items()
        if not any(o != w and o.startswith(w) and real[o] > v - 3.0 for o in real)
    }
    ranked = sorted(real.items(), key=lambda kv: -kv[1])[:k]
    tot = sum(math.exp(v) for v in real.values()) or 1.0
    return [(w, math.exp(v) / tot) for w, v in ranked]


class Predictor:
    def __init__(self, checkpoint_path: Path):
        ckpt = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
        model = LSTM_LM()
        if "int8" in checkpoint_path.name:
            # The saved state_dict is for the dynamic-quantised module, whose
            # parameter names only exist once the module has actually been
            # quantised (quantize_dynamic is deterministic in structure
            # regardless of weights), so build that shell first.
            model = torch.ao.quantization.quantize_dynamic(
                model, {nn.Linear, nn.LSTM}, dtype=torch.qint8
            )
        model.load_state_dict(ckpt["state_dict"])
        model.eval()
        self.model = model
        self.speak_at = float(ckpt["speak_at"])

    def predict(self, partial_transcript: str, k: int = 3) -> tuple[list[tuple[str, float]], bool]:
        guesses = topk_words(self.model, partial_transcript, k=k)
        speak_directly = bool(guesses) and guesses[0][1] >= self.speak_at
        return guesses, speak_directly


@lru_cache
def get_predictor() -> Predictor:
    settings = get_settings()
    path = Path(settings.model_dir) / "stage3_predictor_int8.pt"
    return Predictor(path)
