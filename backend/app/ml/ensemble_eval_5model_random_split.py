"""
Standalone evaluation script — NOT wired into the running app.

Full comparison of all 5 SER models (A, B, C, D, E) on the RANDOM
(non actor-disjoint) split, plus the 4-model (A+C+D+E) ensemble — mirrors
ensemble_eval_4model.py's structure/terminology, but
reads the random-split artifacts from
app/ml/models/ser_pipeline_outputs_random_split/ instead of the deployed
model's actor-disjoint ser_pipeline_outputs/.

model_b is trained but deliberately excluded from the "4-model ensemble"
here, matching the original codebase's own definition of that term
(ensemble_eval_4model.py's 4-model ensemble is always A+C+D+E).

Methodology reminder: this is a random stratified split, not actor-disjoint
-- the same speaker's voice can appear in both train and test, so none of
these numbers are directly comparable to the deployed model's
speaker-independent numbers in MODEL_EVALUATION.md.

Usage: python ensemble_eval_5model_random_split.py
(run from the backend/ directory)
"""
import os
import sys

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
import matplotlib.pyplot as plt
from sklearn.metrics import ConfusionMatrixDisplay

sys.path.insert(0, os.getcwd())
from app.ml.ser_fused_mlp import FusedMLP
from app.ml.ensemble_eval_4model import (
    Attention, CNNBiLSTMAttn, CNNTransformerFusion,
    load_fixed_length, extract_logmel,
    SAMPLE_RATE, N_SAMPLES,
)
from app.ml.training.random_split_common import EMOTIONS, OUT_DIR, make_split
from torch import nn

NUM_CLASSES = len(EMOTIONS)


# ── model_b: verified original architecture (Wav2Vec2Model + attention pooling) ──
class Wav2VecClassifier(nn.Module):
    def __init__(self, num_classes=NUM_CLASSES):
        super().__init__()
        from transformers import Wav2Vec2Model
        self.encoder = Wav2Vec2Model.from_pretrained("facebook/wav2vec2-base")
        hidden = self.encoder.config.hidden_size
        self.attn = Attention(hidden)
        self.classifier = nn.Sequential(
            nn.Linear(hidden, 128), nn.ReLU(), nn.Dropout(0.3), nn.Linear(128, num_classes)
        )

    def forward(self, waveforms):
        out = self.encoder(waveforms).last_hidden_state
        ctx, _ = self.attn(out)
        return self.classifier(ctx)


def normalize_waveforms(wavs: np.ndarray) -> np.ndarray:
    mean = wavs.mean(axis=1, keepdims=True)
    std = wavs.std(axis=1, keepdims=True) + 1e-7
    return (wavs - mean) / std


def build_spec_and_wave(paths):
    """Returns (waveforms (N, N_SAMPLES), spectrograms (N, 3, N_MELS, T)) -- same
    recipe as ensemble_eval_4model.py / the Colab notebook used to train model_a/b/e."""
    waves, specs = [], []
    for p in paths:
        wav = load_fixed_length(p)
        waves.append(wav)
        specs.append(extract_logmel(wav))
    return np.stack(waves), np.stack(specs)


def predict_flat(model, X: np.ndarray) -> np.ndarray:
    with torch.no_grad():
        x = torch.from_numpy(X.astype(np.float32))
        return F.softmax(model(x), dim=-1).numpy()


def predict_spec(model, specs: np.ndarray, batch_size: int = 32) -> np.ndarray:
    probs = []
    with torch.no_grad():
        for start in range(0, len(specs), batch_size):
            x = torch.from_numpy(specs[start:start + batch_size].astype(np.float32))
            probs.append(F.softmax(model(x), dim=-1).numpy())
    return np.concatenate(probs, axis=0)


def predict_wave(model, waves_n: np.ndarray, batch_size: int = 16) -> np.ndarray:
    probs = []
    with torch.no_grad():
        for start in range(0, len(waves_n), batch_size):
            x = torch.from_numpy(waves_n[start:start + batch_size].astype(np.float32))
            probs.append(F.softmax(model(x), dim=-1).numpy())
    return np.concatenate(probs, axis=0)


def report(y_true, probs) -> dict:
    pred = probs.argmax(axis=1)
    return {
        "accuracy": accuracy_score(y_true, pred),
        "macro_f1": f1_score(y_true, pred, average="macro", zero_division=0),
    }


def main():
    print("Rebuilding the exact random split used to train all 5 models...")
    rows, y, actors, idx_train, idx_val, idx_test = make_split()
    paths = [r["path"] for r in rows]

    print("Building spectrograms + waveforms for model_a/model_b/model_e "
          "(recomputed locally, same recipe as training)...")
    wav_train, spec_train = build_spec_and_wave([paths[i] for i in idx_train])
    wav_val, spec_val = build_spec_and_wave([paths[i] for i in idx_val])
    wav_test, spec_test = build_spec_and_wave([paths[i] for i in idx_test])

    wav_train_n = normalize_waveforms(wav_train)
    wav_val_n = normalize_waveforms(wav_val)
    wav_test_n = normalize_waveforms(wav_test)

    y_train, y_val, y_test = y[idx_train], y[idx_val], y[idx_test]

    print("Loading cached model_c/model_d features...")
    c_data = np.load(os.path.join(OUT_DIR, "all_features_random_split.npz"))
    d_data = np.load(os.path.join(OUT_DIR, "wav2vec_features_random_split.npz"))
    norm_c = np.load(os.path.join(OUT_DIR, "normalization_stats.npz"))
    norm_d = np.load(os.path.join(OUT_DIR, "normalization_stats_model_d.npz"))

    def normalize(X, mean, std):
        return (X - mean) / std

    Xc = {
        "train": normalize(c_data["X_train"], norm_c["feat_mean"], norm_c["feat_std"]),
        "val": normalize(c_data["X_val"], norm_c["feat_mean"], norm_c["feat_std"]),
        "test": normalize(c_data["X_test"], norm_c["feat_mean"], norm_c["feat_std"]),
    }
    Xd = {
        "train": normalize(d_data["Xw_train"], norm_d["feat_mean"], norm_d["feat_std"]),
        "val": normalize(d_data["Xw_val"], norm_d["feat_mean"], norm_d["feat_std"]),
        "test": normalize(d_data["Xw_test"], norm_d["feat_mean"], norm_d["feat_std"]),
    }

    print("Loading all 5 trained models...")
    model_a = CNNBiLSTMAttn()
    model_a.load_state_dict(torch.load(os.path.join(OUT_DIR, "model_a_cnn_bilstm_random_split.pt"), map_location="cpu"))
    model_a.eval()

    model_b = Wav2VecClassifier()
    model_b.load_state_dict(torch.load(os.path.join(OUT_DIR, "model_b_wav2vec2_finetuned_random_split.pt"), map_location="cpu"))
    model_b.eval()

    model_c = FusedMLP(474, NUM_CLASSES)
    model_c.load_state_dict(torch.load(os.path.join(OUT_DIR, "model_c_fused_mlp_random_split.pt"), map_location="cpu"))
    model_c.eval()

    model_d = FusedMLP(1536, NUM_CLASSES)
    model_d.load_state_dict(torch.load(os.path.join(OUT_DIR, "model_d_frozen_w2v_mlp_random_split.pt"), map_location="cpu"))
    model_d.eval()

    model_e = CNNTransformerFusion()
    model_e.load_state_dict(torch.load(os.path.join(OUT_DIR, "model_e_cnn_transformer_random_split.pt"), map_location="cpu"))
    model_e.eval()

    splits = {
        "train": (y_train, spec_train, wav_train_n, Xc["train"], Xd["train"]),
        "val": (y_val, spec_val, wav_val_n, Xc["val"], Xd["val"]),
        "test": (y_test, spec_test, wav_test_n, Xc["test"], Xd["test"]),
    }

    rows_table = {}
    probs_by_split = {}

    for split_name, (yy, spec, wave_n, xc, xd) in splits.items():
        print(f"\nRunning inference on {split_name} (n={len(yy)}) -- model_b is the slow one...")
        probs_a = predict_spec(model_a, spec)
        probs_e = predict_spec(model_e, spec)
        probs_c = predict_flat(model_c, xc)
        probs_d = predict_flat(model_d, xd)
        probs_b = predict_wave(model_b, wave_n)

        probs_by_split[split_name] = {
            "y": yy, "model_a": probs_a, "model_b": probs_b, "model_c": probs_c,
            "model_d": probs_d, "model_e": probs_e,
        }

        for name, p in [("model_a", probs_a), ("model_b", probs_b), ("model_c", probs_c),
                         ("model_d", probs_d), ("model_e", probs_e)]:
            rows_table.setdefault(name, {})[split_name] = report(yy, p)

        # 4-model ensemble: A + C + D + E, avg softmax + plurality vote (matches
        # ensemble_eval_4model.py's definition of "4-model ensemble" -- model_b
        # is intentionally excluded here, consistent with that existing script).
        all_probs_4 = [probs_a, probs_c, probs_d, probs_e]
        probs_avg4 = np.mean(all_probs_4, axis=0)
        rows_table.setdefault("ensemble_4model_avg", {})[split_name] = report(yy, probs_avg4)

        def plurality_vote(all_probs, avg_probs):
            preds = np.stack([p.argmax(axis=1) for p in all_probs], axis=1)
            avg_pred = avg_probs.argmax(axis=1)
            vote_pred = np.zeros(len(yy), dtype=int)
            for i in range(len(yy)):
                vals, counts = np.unique(preds[i], return_counts=True)
                winners = vals[counts == counts.max()]
                vote_pred[i] = winners[0] if len(winners) == 1 else avg_pred[i]
            return vote_pred

        vote_pred4 = plurality_vote(all_probs_4, probs_avg4)
        rows_table.setdefault("ensemble_4model_vote", {})[split_name] = {
            "accuracy": accuracy_score(yy, vote_pred4),
            "macro_f1": f1_score(yy, vote_pred4, average="macro", zero_division=0),
        }

        # 5-model ensemble: A + B + C + D + E, avg softmax + plurality vote.
        all_probs_5 = [probs_a, probs_b, probs_c, probs_d, probs_e]
        probs_avg5 = np.mean(all_probs_5, axis=0)
        rows_table.setdefault("ensemble_5model_avg", {})[split_name] = report(yy, probs_avg5)
        probs_by_split[split_name]["ensemble_5model_avg"] = probs_avg5

        vote_pred5 = plurality_vote(all_probs_5, probs_avg5)
        rows_table.setdefault("ensemble_5model_vote", {})[split_name] = {
            "accuracy": accuracy_score(yy, vote_pred5),
            "macro_f1": f1_score(yy, vote_pred5, average="macro", zero_division=0),
        }

    # ── Cache raw per-model probabilities so future ensemble combos don't need
    # to re-run model_b's slow forward pass again. ──
    cache = {}
    for split_name, d in probs_by_split.items():
        cache[f"{split_name}_y"] = d["y"]
        for name in ["model_a", "model_b", "model_c", "model_d", "model_e"]:
            cache[f"{split_name}_{name}"] = d[name]
    np.savez(os.path.join(OUT_DIR, "all_model_probs_random_split.npz"), **cache)
    print(f"\nCached raw probabilities to {OUT_DIR}/all_model_probs_random_split.npz "
          f"for future ensemble combinations.")

    # ── Comparison table ──
    order = ["model_a", "model_b", "model_c", "model_d", "model_e",
             "ensemble_4model_avg", "ensemble_4model_vote",
             "ensemble_5model_avg", "ensemble_5model_vote"]
    table_rows = []
    for name in order:
        r = rows_table[name]
        table_rows.append({
            "model": name,
            "train_acc": r["train"]["accuracy"], "train_f1": r["train"]["macro_f1"],
            "val_acc": r["val"]["accuracy"], "val_f1": r["val"]["macro_f1"],
            "test_acc": r["test"]["accuracy"], "test_f1": r["test"]["macro_f1"],
        })
    df = pd.DataFrame(table_rows).set_index("model")
    pd.set_option("display.float_format", lambda v: f"{v:.4f}")
    print("\n" + "=" * 100)
    print("=== Model comparison -- RANDOM split (not actor-disjoint) ===")
    print("=" * 100)
    print(df.to_string())
    df.to_csv("model_comparison_random_split.csv")
    print("\nSaved to backend/model_comparison_random_split.csv")

    # ── 5-model ensemble test confusion matrix ──
    y_test_arr = probs_by_split["test"]["y"]
    probs_5_test = probs_by_split["test"]["ensemble_5model_avg"]
    pred_5_test = probs_5_test.argmax(axis=1)

    cm5 = confusion_matrix(y_test_arr, pred_5_test, labels=list(range(NUM_CLASSES)))
    print("\n=== 5-model ensemble (A+B+C+D+E, avg softmax) -- TEST confusion matrix ===")
    print("(rows = true label, columns = predicted label)\n")
    header = "".join(f"{e[:6]:>8s}" for e in EMOTIONS)
    print(" " * 10 + header)
    for i, row in enumerate(cm5):
        print(f"{EMOTIONS[i]:<10s}" + "".join(f"{v:>8d}" for v in row))

    print()
    print(classification_report(y_test_arr, pred_5_test, target_names=EMOTIONS, digits=4, zero_division=0))

    disp5 = ConfusionMatrixDisplay(confusion_matrix=cm5, display_labels=EMOTIONS)
    fig5, ax5 = plt.subplots(figsize=(8, 8))
    disp5.plot(ax=ax5, cmap="Blues", xticks_rotation=45)
    plt.title("5-Model Ensemble (A+B+C+D+E) -- Test Confusion Matrix (random split)")
    plt.tight_layout()
    plt.savefig("ensemble_5model_random_split_test_confusion_matrix.png", dpi=300)
    print("\nSaved plot to backend/ensemble_5model_random_split_test_confusion_matrix.png")


if __name__ == "__main__":
    main()
