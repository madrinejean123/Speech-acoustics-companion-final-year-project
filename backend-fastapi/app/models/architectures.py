"""Model classes used at inference time.

Mirrors the classes in training/stage1_detector.py and
training/stage3_predictor.py exactly (same layer names/shapes), so the
checkpoints saved by those scripts load here with plain load_state_dict().
"""
import torch.nn as nn

CLASSES = ["Prolongation", "Block", "SoundRep", "WordRep", "Interjection"]
N_CLASSES = len(CLASSES)

CHARS = " 'abcdefghijklmnopqrstuvwxyz"
PAD, BOS = 0, 1
STOI = {c: i + 2 for i, c in enumerate(CHARS)}
ITOS = {i + 2: c for i, c in enumerate(CHARS)}
V = len(CHARS) + 2
SPACE = STOI[" "]
FILLERS = ["um", "uh", "er"]


def enc(s: str) -> list[int]:
    return [STOI[c] for c in s if c in STOI]


class CNN2D(nn.Module):
    """40x300 log-mel spectrogram -> 5 independent sigmoid disfluency scores."""

    def __init__(self, c: int = 32):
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


class LSTM_LM(nn.Module):
    def __init__(self, d: int = 384, layers: int = 2):
        super().__init__()
        self.emb = nn.Embedding(V, d, padding_idx=PAD)
        self.rnn = nn.LSTM(d, d, layers, batch_first=True, dropout=0.2)
        self.out = nn.Linear(d, V)

    def forward(self, x):
        return self.out(self.rnn(self.emb(x))[0])
