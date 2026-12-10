"""WAV bytes -> the exact log-mel recipe from Stage2_ASR(1)(1).ipynb (cell 8):
16kHz, 40 mel bands, 25ms window / 10ms hop, AmplitudeToDB(top_db=80).

Implemented with plain torch.stft + a hand-built HTK mel filterbank instead
of torchaudio, because the torchaudio build available for this project's
Python pins to an old release incompatible with the installed torch build.
A hand-rolled filterbank also removes a dependency-version pairing that
would otherwise have to match exactly between dev and deployment.
"""
import io
import math
import wave

import numpy as np
import torch

SR = 16_000
N_MELS = 40
HOP = 160
WIN = 400
N_FRAMES = 300


def _hz_to_mel(hz: float) -> float:
    return 2595.0 * math.log10(1.0 + hz / 700.0)


def _mel_to_hz(mel: float) -> float:
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def _mel_filterbank(n_freqs: int, n_mels: int, sample_rate: int) -> torch.Tensor:
    """HTK-scale triangular filterbank, unnormalised — torchaudio's defaults
    (mel_scale="htk", norm=None) for MelSpectrogram."""
    f_min, f_max = 0.0, sample_rate / 2.0
    m_pts = np.linspace(_hz_to_mel(f_min), _hz_to_mel(f_max), n_mels + 2)
    f_pts = np.array([_mel_to_hz(m) for m in m_pts])

    all_freqs = np.linspace(0, sample_rate / 2.0, n_freqs)
    f_diff = f_pts[1:] - f_pts[:-1]
    slopes = f_pts[np.newaxis, :] - all_freqs[:, np.newaxis]
    down = -slopes[:, :-2] / f_diff[:-1]
    up = slopes[:, 2:] / f_diff[1:]
    fb = np.maximum(0.0, np.minimum(down, up))
    return torch.from_numpy(fb.astype(np.float32))


_FBANK = _mel_filterbank(WIN // 2 + 1, N_MELS, SR)
_WINDOW = torch.hann_window(WIN)


def decode_wav_mono(data: bytes) -> tuple[np.ndarray, int]:
    """Decode a WAV file to a mono float32 waveform in [-1, 1]."""
    with wave.open(io.BytesIO(data), "rb") as wf:
        sample_rate = wf.getframerate()
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())

    if sampwidth == 2:
        samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sampwidth == 1:
        samples = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sampwidth == 4:
        samples = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"unsupported WAV sample width: {sampwidth}")

    if n_channels > 1:
        samples = samples.reshape(-1, n_channels).mean(axis=1)
    return samples, sample_rate


def _resample_linear(samples: np.ndarray, src_sr: int, dst_sr: int) -> np.ndarray:
    if src_sr == dst_sr or len(samples) == 0:
        return samples
    duration = len(samples) / src_sr
    n_dst = max(1, int(round(duration * dst_sr)))
    src_t = np.linspace(0.0, duration, num=len(samples), endpoint=False)
    dst_t = np.linspace(0.0, duration, num=n_dst, endpoint=False)
    return np.interp(dst_t, src_t, samples).astype(np.float32)


def load_waveform_16k(data: bytes) -> np.ndarray:
    """Decode a WAV upload to mono float32 @ 16kHz."""
    samples, sr = decode_wav_mono(data)
    return _resample_linear(samples, sr, SR)


def logmel_spectrogram(waveform: np.ndarray) -> np.ndarray:
    """-> (N_MELS, N_FRAMES) float32, matching Stage 1's training features."""
    x = torch.from_numpy(waveform.astype(np.float32))
    if x.numel() < WIN:
        x = torch.nn.functional.pad(x, (0, WIN - x.numel()))

    spec = torch.stft(
        x, n_fft=WIN, hop_length=HOP, win_length=WIN, window=_WINDOW,
        center=True, pad_mode="reflect", return_complex=True,
    )
    power = spec.real.pow(2) + spec.imag.pow(2)
    mel = _FBANK.T @ power

    db = 10.0 * torch.log10(torch.clamp(mel, min=1e-10))
    db = torch.clamp(db, min=db.max().item() - 80.0)

    db = db.numpy()
    t = db.shape[1]
    if t >= N_FRAMES:
        db = db[:, :N_FRAMES]
    else:
        db = np.pad(db, ((0, 0), (0, N_FRAMES - t)))
    return db.astype(np.float32)


def wav_bytes_to_logmel(data: bytes) -> np.ndarray:
    return logmel_spectrogram(load_waveform_16k(data))


def encode_wav_mono(waveform: np.ndarray, sample_rate: int) -> bytes:
    """Encode a float32 [-1, 1] mono waveform as 16-bit PCM WAV bytes."""
    pcm = np.clip(np.asarray(waveform, dtype=np.float32), -1.0, 1.0)
    pcm = (pcm * 32767.0).astype("<i2")

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm.tobytes())
    return buffer.getvalue()
