"""
Shared, deterministic file/label/split logic for the random (non
actor-disjoint) retraining experiments (model C and model D). Both training
scripts -- and the ensemble eval that combines them -- import this so they
operate on the exact same train/val/test file sets, in the exact same row
order. That pairing is required for the C+D ensemble to average/compare
predictions on matching samples.

make_split() is fully deterministic (fixed RANDOM_SEED, sorted file listing)
so calling it separately from train_model_c_random_split.py and
train_model_d_random_split.py reproduces byte-identical splits without
needing to persist and re-load an index manifest.

This module only reads RawData/ and only points at
ser_pipeline_outputs_random_split/ for outputs -- it never reads or writes
ser_pipeline_outputs/ (the deployed model's actor-disjoint artifacts).
"""
import os
import re
from typing import Dict, List, Tuple

import numpy as np
from sklearn.model_selection import train_test_split

RAWDATA = os.path.join("app", "ml", "training", "RawData")
OUT_DIR = os.path.join("app", "ml", "models", "ser_pipeline_outputs_random_split")

EMOTIONS = ["neutral", "calm", "happy", "sad", "angry", "fearful", "disgust", "surprised"]
LABEL2IDX = {e: i for i, e in enumerate(EMOTIONS)}
RANDOM_SEED = 42

# RAVDESS filename: modality-vocalChannel-emotion-intensity-statement-repetition-actor.wav
# Only "03-01-..." = audio-only speech -- the same 1440 clips the deployed
# model_c was trained on (song clips and the unrelated SAVEE files also
# present in RawData/ are excluded).
RAVDESS_SPEECH_RE = re.compile(r"^03-01-(\d{2})-\d{2}-\d{2}-\d{2}-(\d{2})\.wav$")


def collect_speech_files() -> List[Dict]:
    rows = []
    for fname in sorted(os.listdir(RAWDATA)):
        m = RAVDESS_SPEECH_RE.match(fname)
        if not m:
            continue
        emotion_code, actor_code = m.group(1), m.group(2)
        emotion = EMOTIONS[int(emotion_code) - 1]
        rows.append({"path": os.path.join(RAWDATA, fname), "emotion": emotion, "actor": int(actor_code)})
    return rows


def make_split() -> Tuple[List[Dict], np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Returns (rows, y, actors, idx_train, idx_val, idx_test)."""
    rows = collect_speech_files()
    y = np.array([LABEL2IDX[r["emotion"]] for r in rows], dtype=np.int64)
    actors = np.array([r["actor"] for r in rows], dtype=np.int64)

    idx = np.arange(len(rows))
    idx_train, idx_temp, y_train, y_temp = train_test_split(
        idx, y, test_size=300, stratify=y, random_state=RANDOM_SEED
    )
    idx_val, idx_test, y_val, y_test = train_test_split(
        idx_temp, y_temp, test_size=180, stratify=y_temp, random_state=RANDOM_SEED
    )
    return rows, y, actors, idx_train, idx_val, idx_test
