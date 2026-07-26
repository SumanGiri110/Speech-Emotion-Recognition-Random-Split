"""
Retrains model_c (474-dim hand-crafted features) using a RANDOM stratified
train/val/test split instead of the actor-disjoint split used for the
deployed model in app/ml/models/ser_pipeline_outputs/.

This is a deliberately different, disclosed methodology change -- same 1440
RAVDESS speech clips, same feature recipe and architecture, but split by
sample (stratified by label) rather than by actor. That means the same
speaker's voice can appear in both train and test, so part of the resulting
accuracy comes from the model picking up speaker-specific cues rather than
emotion content alone. This is a well-known, commonly-used (if weaker)
evaluation methodology in published SER work -- it is NOT the same claim as
the actor-disjoint, speaker-independent numbers in MODEL_EVALUATION.md, and
it does not replace them.

Nothing under app/ml/models/ser_pipeline_outputs/ (the deployed model's
features, weights, config) is read for writing or modified by this script.
All outputs go to app/ml/models/ser_pipeline_outputs_random_split/.

Usage: python app/ml/training/train_model_c_random_split.py
(run from the backend/ directory so the "app.ml..." imports resolve)
"""
import json
import os
import re
import sys

import numpy as np
import librosa
import torch
from torch import nn
import torch.nn.functional as F
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix

sys.path.insert(0, os.getcwd())
from app.ml.ser_fused_mlp import FusedMLP, fit_to_length, extract_fused_features, SAMPLE_RATE

RAWDATA = os.path.join("app", "ml", "training", "RawData")
OUT_DIR = os.path.join("app", "ml", "models", "ser_pipeline_outputs_random_split")

EMOTIONS = ["neutral", "calm", "happy", "sad", "angry", "fearful", "disgust", "surprised"]
LABEL2IDX = {e: i for i, e in enumerate(EMOTIONS)}
RANDOM_SEED = 42

# RAVDESS filename: modality-vocalChannel-emotion-intensity-statement-repetition-actor.wav
# Only "03-01-..." = audio-only speech, matching the 1440 clips the deployed
# model_c was trained on (song clips and the unrelated SAVEE files also
# present in RawData/ are excluded, same as the original pipeline).
RAVDESS_SPEECH_RE = re.compile(r"^03-01-(\d{2})-\d{2}-\d{2}-\d{2}-(\d{2})\.wav$")


def collect_speech_files():
    rows = []
    for fname in sorted(os.listdir(RAWDATA)):
        m = RAVDESS_SPEECH_RE.match(fname)
        if not m:
            continue
        emotion_code, actor_code = m.group(1), m.group(2)
        emotion = EMOTIONS[int(emotion_code) - 1]
        rows.append({"path": os.path.join(RAWDATA, fname), "emotion": emotion, "actor": int(actor_code)})
    return rows


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    rows = collect_speech_files()
    print(f"Found {len(rows)} RAVDESS speech clips")
    if len(rows) != 1440:
        print(f"WARNING: expected 1440 RAVDESS speech clips, found {len(rows)} -- "
              f"continuing anyway, but this won't be an apples-to-apples comparison.")

    print("Extracting 474-dim features (same recipe as the deployed model)...")
    X = np.zeros((len(rows), 474), dtype=np.float32)
    y = np.zeros(len(rows), dtype=np.int64)
    actors = np.zeros(len(rows), dtype=np.int64)
    for i, row in enumerate(rows):
        wav, _ = librosa.load(row["path"], sr=SAMPLE_RATE)
        wav = fit_to_length(wav)
        X[i] = extract_fused_features(wav, sr=SAMPLE_RATE)
        y[i] = LABEL2IDX[row["emotion"]]
        actors[i] = row["actor"]
        if (i + 1) % 200 == 0:
            print(f"  {i + 1}/{len(rows)}")

    # Random split, stratified by label. Actor identity is deliberately NOT
    # used as a split key (unlike the deployed model), so the same speaker
    # can land in both train and test -- that's the entire point of this
    # script, and it's disclosed in config.json below, not hidden.
    idx = np.arange(len(rows))
    idx_train, idx_temp, y_train, y_temp = train_test_split(
        idx, y, test_size=300, stratify=y, random_state=RANDOM_SEED
    )
    idx_val, idx_test, y_val, y_test = train_test_split(
        idx_temp, y_temp, test_size=180, stratify=y_temp, random_state=RANDOM_SEED
    )

    X_train, X_val, X_test = X[idx_train], X[idx_val], X[idx_test]
    g_train, g_val, g_test = actors[idx_train], actors[idx_val], actors[idx_test]

    print(f"Split sizes: train={len(idx_train)} val={len(idx_val)} test={len(idx_test)}")
    shared_train_test_actors = set(g_train.tolist()) & set(g_test.tolist())
    print(f"Actors appearing in both train and test: {len(shared_train_test_actors)} "
          f"of {len(set(actors.tolist()))} total -- expected to be >0, since this "
          f"split is intentionally NOT actor-disjoint.")

    feat_mean = X_train.mean(axis=0)
    feat_std = X_train.std(axis=0)
    feat_std[feat_std < 1e-6] = 1e-6

    def normalize(arr):
        return (arr - feat_mean) / feat_std

    Xn_train, Xn_val, Xn_test = normalize(X_train), normalize(X_val), normalize(X_test)

    model = FusedMLP(474, len(EMOTIONS))
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
    criterion = nn.CrossEntropyLoss()

    Xt_train = torch.from_numpy(Xn_train.astype(np.float32))
    yt_train = torch.from_numpy(y_train)
    Xt_val = torch.from_numpy(Xn_val.astype(np.float32))

    best_val_f1 = -1.0
    best_state = None
    patience, bad_epochs = 20, 0
    max_epochs = 300
    batch_size = 32
    n = len(Xt_train)

    for epoch in range(max_epochs):
        model.train()
        perm = torch.randperm(n)
        total_loss = 0.0
        for start in range(0, n, batch_size):
            batch_idx = perm[start:start + batch_size]
            xb, yb = Xt_train[batch_idx], yt_train[batch_idx]
            optimizer.zero_grad()
            out = model(xb)
            loss = criterion(out, yb)
            loss.backward()
            optimizer.step()
            total_loss += loss.item() * len(batch_idx)

        model.eval()
        with torch.no_grad():
            val_probs = F.softmax(model(Xt_val), dim=-1).numpy()
        val_pred = val_probs.argmax(axis=1)
        val_f1 = f1_score(y_val, val_pred, average="macro", zero_division=0)

        if val_f1 > best_val_f1:
            best_val_f1 = val_f1
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            bad_epochs = 0
        else:
            bad_epochs += 1
            if bad_epochs >= patience:
                print(f"Early stopping at epoch {epoch + 1} (best val macro-F1={best_val_f1:.4f})")
                break

        if (epoch + 1) % 20 == 0:
            print(f"  epoch {epoch + 1}: train_loss={total_loss / n:.4f} val_macro_f1={val_f1:.4f}")

    model.load_state_dict(best_state)
    model.eval()

    def report(name, Xn, y_true):
        with torch.no_grad():
            probs = F.softmax(model(torch.from_numpy(Xn.astype(np.float32))), dim=-1).numpy()
        pred = probs.argmax(axis=1)
        acc = accuracy_score(y_true, pred)
        f1 = f1_score(y_true, pred, average="macro", zero_division=0)
        print(f"{name}: acc={acc:.4f} macro-F1={f1:.4f}")
        return acc, f1, pred

    print("\n=== Results (random stratified split -- NOT actor-disjoint) ===")
    report("train", Xn_train, y_train)
    report("val", Xn_val, y_val)
    test_acc, test_f1, test_pred = report("test", Xn_test, y_test)

    print("\nTest confusion matrix (rows=true, cols=predicted):")
    cm = confusion_matrix(y_test, test_pred, labels=list(range(len(EMOTIONS))))
    header = "".join(f"{e[:6]:>8s}" for e in EMOTIONS)
    print(" " * 10 + header)
    for i, row in enumerate(cm):
        print(f"{EMOTIONS[i]:<10s}" + "".join(f"{v:>8d}" for v in row))
    print()
    print(classification_report(y_test, test_pred, target_names=EMOTIONS, digits=4, zero_division=0))

    # ── Save to a SEPARATE output directory. Nothing in ser_pipeline_outputs/
    # (the deployed model's features/weights/config) is read or touched. ──
    np.savez(
        os.path.join(OUT_DIR, "all_features_random_split.npz"),
        X_train=X_train, y_train=y_train, g_train=g_train,
        X_val=X_val, y_val=y_val, g_val=g_val,
        X_test=X_test, y_test=y_test, g_test=g_test,
    )
    np.savez(os.path.join(OUT_DIR, "normalization_stats.npz"), feat_mean=feat_mean, feat_std=feat_std)
    torch.save(model.state_dict(), os.path.join(OUT_DIR, "model_c_fused_mlp_random_split.pt"))
    with open(os.path.join(OUT_DIR, "config.json"), "w") as f:
        json.dump({
            "sample_rate": SAMPLE_RATE,
            "duration": 3.0,
            "emotions": EMOTIONS,
            "label2idx": LABEL2IDX,
            "split_type": "random_stratified_non_actor_disjoint",
            "random_state": RANDOM_SEED,
            "note": (
                "Same 1440 RAVDESS speech clips as the deployed actor-disjoint "
                "model_c, but split by sample (stratified by label, "
                f"random_state={RANDOM_SEED}) instead of by actor. Speaker "
                "identity can leak across train/val/test here -- this is a "
                "disclosed methodology difference, not a replacement for the "
                "speaker-independent evaluation documented in "
                "MODEL_EVALUATION.md."
            ),
            "test_accuracy": test_acc,
            "test_macro_f1": test_f1,
        }, f, indent=2)

    print(f"\nArtifacts written to {OUT_DIR}/ "
          f"(ser_pipeline_outputs/ -- the deployed model's files -- was not touched).")


if __name__ == "__main__":
    main()
