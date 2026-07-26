"""Speech emotion recognition: 474-dim fused-feature MLP ("model C").

The feature recipe here was reverse-engineered from the original training
notebook and numerically verified against ser_pipeline_outputs/all_features.npz
(the ground-truth training features) using the raw RAVDESS clips in
app/ml/training/RawData/ — reconstructed features matched training features
with correlation 1.00000, and end-to-end predictions on held-out validation
clips reproduced the documented ~55% macro-F1.
"""
from typing import Dict
import json
import os

import numpy as np
import librosa
import torch
from torch import nn
import torch.nn.functional as F

SAMPLE_RATE = 16000
DURATION_SECONDS = 3.0
N_SAMPLES = int(SAMPLE_RATE * DURATION_SECONDS)
N_FFT = 1024
HOP_LENGTH = 256
N_MELS = 128
N_MFCC = 40


class FusedMLP(nn.Module):
    def __init__(self, input_dim: int, output_dim: int):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, 512), nn.BatchNorm1d(512), nn.ReLU(), nn.Dropout(0.3),
            nn.Linear(512, 256), nn.BatchNorm1d(256), nn.ReLU(), nn.Dropout(0.3),
            nn.Linear(256, 128), nn.BatchNorm1d(128), nn.ReLU(), nn.Dropout(0.3),
            nn.Linear(128, output_dim),
        )

    def forward(self, x):
        return self.net(x)


def fit_to_length(y: np.ndarray, n_samples: int = N_SAMPLES) -> np.ndarray:
    """Center-crop or symmetric zero-pad to a fixed length (mirrors training-time load_fixed_length)."""
    if len(y) >= n_samples:
        start = (len(y) - n_samples) // 2
        y = y[start:start + n_samples]
    else:
        pad = n_samples - len(y)
        y = np.pad(y, (pad // 2, pad - pad // 2))
    return y.astype(np.float32)


def extract_fused_features(y: np.ndarray, sr: int = SAMPLE_RATE, n_mfcc: int = N_MFCC) -> np.ndarray:
    """474-dim feature vector: MFCC+deltas, log-mel, chroma, spectral contrast, tonnetz, ZCR/RMS, pitch stats."""
    feats = []

    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=n_mfcc, n_fft=N_FFT, hop_length=HOP_LENGTH)
    mfcc_delta = librosa.feature.delta(mfcc)
    mfcc_delta2 = librosa.feature.delta(mfcc, order=2)
    feats += [mfcc.mean(1), mfcc.std(1), mfcc_delta.mean(1), mfcc_delta2.mean(1)]

    mel = librosa.feature.melspectrogram(y=y, sr=sr, n_mels=N_MELS, n_fft=N_FFT, hop_length=HOP_LENGTH)
    logmel = librosa.power_to_db(mel)
    feats += [logmel.mean(1), logmel.std(1)]

    chroma = librosa.feature.chroma_stft(y=y, sr=sr, n_fft=N_FFT, hop_length=HOP_LENGTH)
    feats += [chroma.mean(1), chroma.std(1)]

    contrast = librosa.feature.spectral_contrast(y=y, sr=sr, n_fft=N_FFT, hop_length=HOP_LENGTH)
    feats += [contrast.mean(1), contrast.std(1)]

    tonnetz = librosa.feature.tonnetz(y=librosa.effects.harmonic(y), sr=sr)
    feats += [tonnetz.mean(1), tonnetz.std(1)]

    zcr = librosa.feature.zero_crossing_rate(y)
    rms = librosa.feature.rms(y=y)
    feats += [zcr.mean(1), zcr.std(1), rms.mean(1), rms.std(1)]

    f0, _voiced_flag, _ = librosa.pyin(
        y, fmin=librosa.note_to_hz("C2"), fmax=librosa.note_to_hz("C7"), sr=sr
    )
    f0_voiced = f0[~np.isnan(f0)]
    if len(f0_voiced) > 0:
        pitch_stats = np.array([f0_voiced.mean(), f0_voiced.std(), f0_voiced.min(), f0_voiced.max()])
    else:
        pitch_stats = np.zeros(4)
    feats.append(pitch_stats)

    return np.concatenate(feats).astype(np.float32)


class SERFusedMLPModel:
    """Loads model_c_fused_mlp.pt + normalization stats; scores 16kHz waveforms."""

    def __init__(self, model_dir: str):
        with open(os.path.join(model_dir, "config.json")) as f:
            config = json.load(f)
        self.labels = [label for label, _ in sorted(config["label2idx"].items(), key=lambda kv: kv[1])]

        norm = np.load(os.path.join(model_dir, "normalization_stats.npz"))
        self.feat_mean = norm["feat_mean"].reshape(-1).astype(np.float32)
        self.feat_std = norm["feat_std"].reshape(-1).astype(np.float32)

        state_dict = torch.load(os.path.join(model_dir, "model_c_fused_mlp.pt"), map_location="cpu")
        input_dim = state_dict["net.0.weight"].shape[1]
        output_dim = state_dict["net.12.weight"].shape[0]
        self.model = FusedMLP(input_dim, output_dim)
        self.model.load_state_dict(state_dict)
        self.model.eval()

    def predict(self, y: np.ndarray, sr: int = SAMPLE_RATE) -> Dict[str, float]:
        """y: mono float32 waveform at `sr` Hz, any length. Returns {label: probability} over self.labels."""
        y = fit_to_length(y)
        raw_feat = extract_fused_features(y, sr=sr)
        norm_feat = (raw_feat - self.feat_mean) / self.feat_std
        x = torch.from_numpy(norm_feat).unsqueeze(0)
        with torch.no_grad():
            probs = F.softmax(self.model(x), dim=-1).squeeze(0).numpy()
        return {label: float(p) for label, p in zip(self.labels, probs)}
