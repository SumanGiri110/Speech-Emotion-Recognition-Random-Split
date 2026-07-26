"""
Standalone evaluation script — NOT wired into the running app.

4-model ensemble, extending ensemble_eval.py (model_c + model_d) with:
  - model_a_cnn_bilstm.pt   (CNN -> BiLSTM -> attention pooling, on log-mel+delta+delta2 spectrograms)
  - model_e_cnn_transformer.pt (parallel CNN + Transformer branches fused via cross-attention, same input)

Architectures for A and E are reproduced exactly from the original training
notebook cells (provided directly by the user), not guessed — see
ensemble_eval.py's docstring for why model_b is still excluded.

Unlike model_c/model_d (which score cached 474-dim / 1536-dim feature
vectors), model_a/model_e need raw audio -> (3, n_mels, time) log-mel
spectrograms computed here, so this script loads actual .wav files from
app/ml/training/RawData/ via train_df.csv/val_df.csv/test_df.csv.

Usage: python ensemble_eval_4model.py
"""
import json
import os

import numpy as np
import pandas as pd
import librosa
import torch
from torch import nn
import torch.nn.functional as F
from sklearn.metrics import accuracy_score, f1_score

from app.ml.ser_fused_mlp import FusedMLP

BASE = os.path.join("app", "ml", "models", "ser_pipeline_outputs")
RAWDATA = os.path.join("app", "ml", "training", "RawData")

SAMPLE_RATE = 16000
N_SAMPLES = 48000  # 3.0s @ 16kHz
N_MELS = 128
N_FFT = 1024
HOP_LENGTH = 256
NUM_CLASSES = 8
BATCH_SIZE = 32


# ── Audio -> spectrogram pipeline (exact recipe from the training notebook) ──

def load_fixed_length(path, sr=SAMPLE_RATE, n_samples=N_SAMPLES):
    """No augmentation at inference -> always center-crop/pad, matching the
    training notebook's `augment=None` branch."""
    y, _ = librosa.load(path, sr=sr)
    if len(y) >= n_samples:
        start = (len(y) - n_samples) // 2
        y = y[start:start + n_samples]
    else:
        pad = n_samples - len(y)
        y = np.pad(y, (pad // 2, pad - pad // 2))
    return y.astype(np.float32)


def extract_logmel(y: np.ndarray, sr: int = SAMPLE_RATE) -> np.ndarray:
    mel = librosa.feature.melspectrogram(y=y, sr=sr, n_mels=N_MELS, n_fft=N_FFT, hop_length=HOP_LENGTH)
    logmel = librosa.power_to_db(mel, ref=np.max)
    delta = librosa.feature.delta(logmel)
    delta2 = librosa.feature.delta(logmel, order=2)
    feat = np.stack([logmel, delta, delta2], axis=0)  # (3, n_mels, time)
    feat = (feat - feat.mean()) / (feat.std() + 1e-6)  # per-sample normalization
    return feat.astype(np.float32)


# ── Model A: CNN -> BiLSTM -> Attention pooling ──────────────────────────────

class Attention(nn.Module):
    def __init__(self, hidden_dim):
        super().__init__()
        self.attn = nn.Linear(hidden_dim, 1)

    def forward(self, x):  # x: (B, T, H)
        weights = torch.softmax(self.attn(x).squeeze(-1), dim=1)  # (B, T)
        context = torch.sum(x * weights.unsqueeze(-1), dim=1)  # (B, H)
        return context, weights


class CNNBiLSTMAttn(nn.Module):
    def __init__(self, num_classes=NUM_CLASSES, lstm_hidden=128):
        super().__init__()

        def conv_block(cin, cout):
            return nn.Sequential(
                nn.Conv2d(cin, cout, 3, padding=1), nn.BatchNorm2d(cout), nn.ReLU(),
                nn.Conv2d(cout, cout, 3, padding=1), nn.BatchNorm2d(cout), nn.ReLU(),
                nn.MaxPool2d((2, 2)), nn.Dropout(0.2)
            )

        self.conv = nn.Sequential(
            conv_block(3, 32), conv_block(32, 64), conv_block(64, 128), conv_block(128, 128),
        )
        self.lstm = nn.LSTM(input_size=128 * (N_MELS // 16), hidden_size=lstm_hidden,
                             num_layers=2, batch_first=True, bidirectional=True, dropout=0.3)
        self.attn = Attention(lstm_hidden * 2)
        self.classifier = nn.Sequential(
            nn.Linear(lstm_hidden * 2, 128), nn.ReLU(), nn.Dropout(0.4),
            nn.Linear(128, num_classes)
        )

    def forward(self, x):  # x: (B, 3, n_mels, time)
        x = self.conv(x)
        B, C, Fp, Tp = x.shape
        x = x.permute(0, 3, 1, 2).reshape(B, Tp, C * Fp)
        x, _ = self.lstm(x)
        context, _ = self.attn(x)
        return self.classifier(context)


# ── Model E: parallel CNN + Transformer branches, cross-attention fusion ────

class CNNBranch(nn.Module):
    def __init__(self, out_dim=128):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv2d(3, 32, 3, padding=1), nn.BatchNorm2d(32), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(32, 64, 3, padding=1), nn.BatchNorm2d(64), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(64, out_dim, 3, padding=1), nn.BatchNorm2d(out_dim), nn.ReLU(),
        )

    def forward(self, x):  # (B, 3, n_mels, T)
        x = self.conv(x)
        B, C, Fp, Tp = x.shape
        return x.permute(0, 3, 1, 2).reshape(B, Tp, C * Fp)


class TransformerBranch(nn.Module):
    def __init__(self, input_dim, d_model=128, nhead=4, num_layers=2):
        super().__init__()
        self.proj = nn.Linear(input_dim, d_model)
        enc_layer = nn.TransformerEncoderLayer(d_model=d_model, nhead=nhead, batch_first=True, dropout=0.2)
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=num_layers)

    def forward(self, x):
        x = self.proj(x)
        return self.encoder(x)


class CrossAttentionFusion(nn.Module):
    def __init__(self, d_model=128, nhead=4):
        super().__init__()
        self.cross_attn = nn.MultiheadAttention(d_model, nhead, batch_first=True)

    def forward(self, q, kv):
        out, _ = self.cross_attn(q, kv, kv)
        return out


class CNNTransformerFusion(nn.Module):
    def __init__(self, num_classes=NUM_CLASSES, d_model=128):
        super().__init__()
        cnn_out_dim = 128 * (N_MELS // 4)  # after 2 maxpools
        self.cnn_branch = CNNBranch(out_dim=128)
        self.cnn_proj = nn.Linear(cnn_out_dim, d_model)
        self.transformer_branch = TransformerBranch(input_dim=cnn_out_dim, d_model=d_model)
        self.cross_attn = CrossAttentionFusion(d_model=d_model)
        self.pool_attn = Attention(d_model)
        self.classifier = nn.Sequential(
            nn.Linear(d_model, 128), nn.ReLU(), nn.Dropout(0.4),
            nn.Linear(128, num_classes)
        )

    def forward(self, x):
        cnn_seq = self.cnn_branch(x)
        cnn_q = self.cnn_proj(cnn_seq)
        trans_kv = self.transformer_branch(cnn_seq)
        fused = self.cross_attn(cnn_q, trans_kv)
        context, _ = self.pool_attn(fused)
        return self.classifier(context)


# ── Loading / inference helpers ──────────────────────────────────────────────

def load_flat_model(filename: str, input_dim: int) -> FusedMLP:
    state_dict = torch.load(os.path.join(BASE, filename), map_location="cpu")
    model = FusedMLP(input_dim, output_dim=NUM_CLASSES)
    model.load_state_dict(state_dict)
    model.eval()
    return model


def load_spec_model(filename: str, cls) -> nn.Module:
    state_dict = torch.load(os.path.join(BASE, filename), map_location="cpu")
    model = cls()
    model.load_state_dict(state_dict)
    model.eval()
    return model


def predict_flat(model: FusedMLP, X: np.ndarray) -> np.ndarray:
    with torch.no_grad():
        x = torch.from_numpy(X.astype(np.float32))
        return F.softmax(model(x), dim=-1).numpy()


def predict_spec(model: nn.Module, df: pd.DataFrame) -> np.ndarray:
    """Loads each row's raw audio, extracts the (3, n_mels, T) spectrogram,
    and runs it through `model` in batches."""
    probs = []
    specs = []
    for _, row in df.iterrows():
        wav_path = os.path.join(RAWDATA, os.path.basename(row["path"]))
        y = load_fixed_length(wav_path)
        specs.append(extract_logmel(y))
        if len(specs) == BATCH_SIZE:
            probs.append(_run_batch(model, specs))
            specs = []
    if specs:
        probs.append(_run_batch(model, specs))
    return np.concatenate(probs, axis=0)


def _run_batch(model: nn.Module, specs: list) -> np.ndarray:
    with torch.no_grad():
        x = torch.from_numpy(np.stack(specs, axis=0))
        return F.softmax(model(x), dim=-1).numpy()


def report(label: str, y_true: np.ndarray, probs: np.ndarray) -> dict:
    y_pred = probs.argmax(axis=1)
    acc = accuracy_score(y_true, y_pred)
    macro_f1 = f1_score(y_true, y_pred, average="macro", zero_division=0)
    print(f"  {label:<32s} acc={acc:.4f}  macro-F1={macro_f1:.4f}")
    return {"acc": acc, "macro_f1": macro_f1}


def main():
    with open(os.path.join(BASE, "config.json")) as f:
        config = json.load(f)
    labels = [l for l, _ in sorted(config["label2idx"].items(), key=lambda kv: kv[1])]
    print(f"Labels: {labels}\n")

    print("Loading models...")
    model_c = load_flat_model("model_c_fused_mlp.pt", input_dim=474)
    model_d = load_flat_model("model_d_frozen_w2v_mlp.pt", input_dim=1536)
    model_a = load_spec_model("model_a_cnn_bilstm.pt", CNNBiLSTMAttn)
    model_e = load_spec_model("model_e_cnn_transformer.pt", CNNTransformerFusion)

    data = np.load(os.path.join(BASE, "all_features.npz"))
    train_df = pd.read_csv(os.path.join(BASE, "train_df.csv"))
    val_df = pd.read_csv(os.path.join(BASE, "val_df.csv"))
    test_df = pd.read_csv(os.path.join(BASE, "test_df.csv"))

    # X_train/Xw_train pairing note (see ensemble_eval.py): X_train is
    # 4x-augmented; use the unaugmented subset (every 4th row) so all four
    # models can be compared on the exact same underlying train samples.
    splits = {
        "train": (data["X_train"][0::4], data["Xw_train"], data["y_train"][0::4], train_df),
        "val": (data["X_val"], data["Xw_val"], data["y_val"], val_df),
        "test": (data["X_test"], data["Xw_test"], data["y_test"], test_df),
    }

    results = {}
    for split_name, (X, Xw, y, df) in splits.items():
        print(f"\n=== {split_name} (n={len(y)}) ===")
        print("  (running raw-audio spectrogram models — this is the slow part)")
        probs_c = predict_flat(model_c, X)
        probs_d = predict_flat(model_d, Xw)
        probs_a = predict_spec(model_a, df)
        probs_e = predict_spec(model_e, df)

        all_probs = [probs_c, probs_d, probs_a, probs_e]
        names = ["model_c", "model_d", "model_a", "model_e"]

        r = {}
        for name, p in zip(names, all_probs):
            r[name] = report(name, y, p)

        # Average softmax across all 4.
        probs_avg4 = np.mean(all_probs, axis=0)
        r["ensemble_4_avg"] = report("ensemble (4-model avg softmax)", y, probs_avg4)

        # Plurality vote across all 4, tie-broken by the averaged softmax.
        preds = np.stack([p.argmax(axis=1) for p in all_probs], axis=1)  # (N, 4)
        vote_pred = np.zeros(len(y), dtype=int)
        avg_pred = probs_avg4.argmax(axis=1)
        for i in range(len(y)):
            vals, counts = np.unique(preds[i], return_counts=True)
            winners = vals[counts == counts.max()]
            vote_pred[i] = winners[0] if len(winners) == 1 else avg_pred[i]
        vote_acc = accuracy_score(y, vote_pred)
        vote_f1 = f1_score(y, vote_pred, average="macro", zero_division=0)
        print(f"  {'ensemble (4-model plurality vote)':<32s} acc={vote_acc:.4f}  macro-F1={vote_f1:.4f}")
        r["ensemble_4_vote"] = {"acc": vote_acc, "macro_f1": vote_f1}

        results[split_name] = r

    print("\n=== Summary: accuracy, 4-model ensemble ===")
    print(f"{'split':<8s}{'ens_4_avg':>14s}{'ens_4_vote':>14s}")
    for split_name, r in results.items():
        print(f"{split_name:<8s}"
              f"{r['ensemble_4_avg']['acc']:>14.4f}"
              f"{r['ensemble_4_vote']['acc']:>14.4f}")


if __name__ == "__main__":
    main()
