"""
Trains model_d (1536-dim frozen wav2vec2 embeddings) on the SAME random
(non actor-disjoint) split as train_model_c_random_split.py -- both import
random_split_common.make_split(), which is deterministic (fixed seed), so
the two scripts end up with byte-identical, correctly row-aligned
train/val/test sets. That alignment is required for
ensemble_eval_c_and_d_random_split.py to pair each model's predictions on
the same underlying samples.

Embeddings: facebook/wav2vec2-base (frozen -- no fine-tuning, no gradients),
run on the same 3.0s/16kHz fit_to_length() window model_c uses. Mean+std
pooling over the time axis of the last hidden state (768-dim each) ->
1536-dim vector. Same FusedMLP architecture as model_c, just a different
input_dim, per the deployed pipeline's own convention (see ser_fused_mlp.py).

Requires the `transformers` package (now installed in backend/venv) and the
locally-cached facebook/wav2vec2-base weights; loaded with
local_files_only=True so this never depends on network access at run time.

Writes only to ser_pipeline_outputs_random_split/ -- never reads from or
writes to ser_pipeline_outputs/ (the deployed model's actor-disjoint
artifacts).

Usage: python app/ml/training/train_model_d_random_split.py
(run from the backend/ directory so the "app.ml..." imports resolve)
"""
import os
import sys

import numpy as np
import librosa
import torch
from torch import nn
import torch.nn.functional as F
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
from transformers import Wav2Vec2FeatureExtractor, Wav2Vec2Model

sys.path.insert(0, os.getcwd())
from app.ml.ser_fused_mlp import FusedMLP, fit_to_length, SAMPLE_RATE
from app.ml.training.random_split_common import make_split, EMOTIONS, OUT_DIR

WAV2VEC2_MODEL_NAME = "facebook/wav2vec2-base"
RANDOM_SEED = 42


def extract_wav2vec_embeddings(paths, extractor, model):
    embeddings = np.zeros((len(paths), 1536), dtype=np.float32)
    with torch.no_grad():
        for i, path in enumerate(paths):
            wav, _ = librosa.load(path, sr=SAMPLE_RATE)
            wav = fit_to_length(wav)
            inputs = extractor(wav, sampling_rate=SAMPLE_RATE, return_tensors="pt")
            hidden = model(inputs.input_values).last_hidden_state.squeeze(0)  # (time, 768)
            pooled = torch.cat([hidden.mean(dim=0), hidden.std(dim=0)])  # (1536,)
            embeddings[i] = pooled.numpy()
            if (i + 1) % 200 == 0:
                print(f"  {i + 1}/{len(paths)}")
    return embeddings


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    torch.manual_seed(RANDOM_SEED)

    print("Loading frozen wav2vec2-base (from local cache, local_files_only=True)...")
    extractor = Wav2Vec2FeatureExtractor.from_pretrained(WAV2VEC2_MODEL_NAME, local_files_only=True)
    w2v_model = Wav2Vec2Model.from_pretrained(WAV2VEC2_MODEL_NAME, local_files_only=True)
    w2v_model.eval()
    for p in w2v_model.parameters():
        p.requires_grad_(False)

    rows, y, actors, idx_train, idx_val, idx_test = make_split()
    print(f"Split sizes (matching model_c's random split exactly): "
          f"train={len(idx_train)} val={len(idx_val)} test={len(idx_test)}")

    paths = [r["path"] for r in rows]

    print("Extracting 1536-dim frozen wav2vec2 embeddings for train split...")
    Xw_train = extract_wav2vec_embeddings([paths[i] for i in idx_train], extractor, w2v_model)
    print("Extracting for val split...")
    Xw_val = extract_wav2vec_embeddings([paths[i] for i in idx_val], extractor, w2v_model)
    print("Extracting for test split...")
    Xw_test = extract_wav2vec_embeddings([paths[i] for i in idx_test], extractor, w2v_model)

    y_train, y_val, y_test = y[idx_train], y[idx_val], y[idx_test]

    feat_mean = Xw_train.mean(axis=0)
    feat_std = Xw_train.std(axis=0)
    feat_std[feat_std < 1e-6] = 1e-6

    def normalize(arr):
        return (arr - feat_mean) / feat_std

    Xn_train, Xn_val, Xn_test = normalize(Xw_train), normalize(Xw_val), normalize(Xw_test)

    model = FusedMLP(1536, len(EMOTIONS))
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

    print("\n=== model_d (frozen wav2vec2, 1536-dim) results -- random split ===")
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

    # ── Save to the SAME random-split output dir model_c used, distinct
    # filenames -- ser_pipeline_outputs/ (deployed model) untouched. ──
    np.savez(
        os.path.join(OUT_DIR, "wav2vec_features_random_split.npz"),
        Xw_train=Xw_train, Xw_val=Xw_val, Xw_test=Xw_test,
    )
    np.savez(os.path.join(OUT_DIR, "normalization_stats_model_d.npz"), feat_mean=feat_mean, feat_std=feat_std)
    torch.save(model.state_dict(), os.path.join(OUT_DIR, "model_d_frozen_w2v_mlp_random_split.pt"))

    print(f"\nArtifacts written to {OUT_DIR}/ (ser_pipeline_outputs/ was not touched).")


if __name__ == "__main__":
    main()
