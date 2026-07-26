# SER Pipeline: Models, Training, and Ensembles — Random Split

This document covers the same 5 speech-emotion-recognition models (A–E) discussed
in `MODEL_EVALUATION.md`, but retrained/evaluated on a **random stratified split**
instead of the deployed model's actor-disjoint split. It explains what each model
actually does, how each was trained, how the ensembles are constructed, and how
everything was evaluated.

**Methodology caveat (read this first):** every number in this document comes from
a **random** (non actor-disjoint) split — the same speaker's voice can appear in
both train and test, so these figures are **not directly comparable** to the
deployed model's genuinely speaker-independent numbers in `MODEL_EVALUATION.md`
(46–57% test accuracy there vs. 66–89% here). This is a disclosed, deliberate
methodology difference made to compare model architectures like-for-like on a more
common (if weaker) evaluation setup — not an error, and not a claim that these
models "beat" the deployed one.

---

## 1. Dataset and shared preprocessing

**Dataset**: RAVDESS speech-only clips (`03-01-*.wav` in `RawData/`) — **1440
clips**, **24 actors**, **8 emotion classes**: neutral, calm, happy, sad, angry,
fearful, disgust, surprised. Class support is nearly balanced except `neutral`,
which has half the count of the others (12 vs 24 in the test split) because
RAVDESS only records it at one intensity level.

**Every clip goes through the same two preprocessing steps before any model sees
it**, regardless of which of the 5 models will consume it:

1. **Resampling to a fixed 16kHz.** RAVDESS files are natively 48kHz;
   `librosa.load(path, sr=16000)` resamples every clip to 16kHz, giving a uniform
   sampling rate across the dataset (verified directly against the raw files).
2. **Fixed-length windowing** (`fit_to_length` / `load_fixed_length`): every clip
   is forced to exactly 3.0 seconds (48,000 samples).
   - If longer → **center-cropped**: `start = (len(y) - 48000) // 2`.
   - If shorter → **symmetric zero-padded** equally on both sides.

This guarantees every model receives audio of identical duration, which is
required since none of these architectures handle variable-length input natively
(fixed-size CNN/MLP inputs, fixed attention sequence lengths).

**Data split**: a **random stratified split** by individual sample (not by
actor) — `sklearn.train_test_split` with a fixed seed (42), producing **1140 /
120 / 180** train/val/test clips (same proportions as the original deployed
model's split, for comparability). Critically, this is **not actor-disjoint** —
the same speaker's voice can appear in both train and test, unlike the deployed
model's speaker-independent split (19/2/3 actors). This is a deliberate,
disclosed methodology choice: it inflates accuracy relative to true
speaker-independent evaluation, but it's the same underlying audio and feature
recipes throughout, so the five models remain a fair comparison against each
other.

---

## 2. The five models — what each one actually does

Two input representations are used across the five models:

- **Log-mel spectrogram (+ delta + delta²)**: a `(3, 128, ~188)` tensor — 128 mel
  bins × ~188 time frames × 3 channels (the static log-mel, its first derivative,
  its second derivative), per-sample normalized to zero mean/unit variance. Used
  by **A** and **E**.
- **Wav2vec2-derived representations**: pretrained-model outputs, used by **B**
  (fine-tuned) and **D** (frozen).
- **Hand-crafted statistics**: a 474-dim engineered feature vector, used only by
  **C**.

### Model A — CNN-BiLSTM-Attention

- **Input**: log-mel spectrogram.
- **Flow**: 4 convolutional blocks (`Conv2d→BatchNorm→ReLU` ×2 →
  `MaxPool2d` → `Dropout(0.2)`), channel progression 3→32→64→128→128, which
  downsamples the frequency axis while extracting local time-frequency patterns
  → reshaped into a sequence over time → a 2-layer **bidirectional LSTM** (hidden
  size 128) models temporal dynamics across the whole clip → a learned
  **attention pooling** layer (a linear layer computes a softmax weight per time
  step, then takes a weighted sum) collapses the sequence into a single vector,
  letting the model focus on the most emotionally salient frames rather than just
  averaging → classifier head (`Linear→ReLU→Dropout(0.4)→Linear` to 8 classes).
- **Why this architecture**: CNN extracts local spectral patterns, BiLSTM
  captures how those patterns evolve over the utterance in both directions,
  attention lets the model weight the most informative moments (e.g., a stressed
  syllable) more heavily than silence or filler.

### Model B — Fine-tuned wav2vec2 (`Wav2VecClassifier`)

- **Input**: raw waveform (not a spectrogram) — 48,000 samples, per-sample
  normalized to zero mean/unit variance (matching what
  `Wav2Vec2FeatureExtractor` does internally).
- **Flow**: the full pretrained **`Wav2Vec2Model`** (`facebook/wav2vec2-base`)
  processes the raw waveform end-to-end (its own internal CNN feature extractor
  converts raw audio to frame-level features, then a 12-layer transformer
  encoder contextualizes them) → the same attention-pooling layer used in model
  A collapses the transformer's `last_hidden_state` sequence into one vector →
  classifier head (`Linear(768,128)→ReLU→Dropout(0.3)→Linear(128,8)`).
- **Key detail — fine-tuning, not frozen**: the CNN feature-extractor front-end
  is frozen (standard practice to stabilize fine-tuning on a small dataset), but
  the **transformer layers, attention pooling, and classifier are all trained**
  via backpropagation through the whole stack. This is why training this model
  needs a GPU — full backward passes through a 95M-parameter transformer.

### Model C — Hand-crafted feature MLP (`FusedMLP`, 474-dim)

- **Input**: a 474-dimensional engineered feature vector, computed per clip:
  - MFCC (40 coefficients): mean + std
  - MFCC delta and delta²: mean only (not std — a deliberate dimensionality
    tradeoff)
  - Log-mel spectrogram (128 bins): mean + std
  - Chroma (12 bins): mean + std
  - Spectral contrast (7 bands): mean + std
  - Tonnetz (6 dims, computed on the harmonic-separated signal): mean + std
  - Zero-crossing rate and RMS energy: mean + std each
  - Pitch (via `librosa.pyin`): mean, std, min, max of voiced F0
  - All 474 values are then **z-score normalized** using the training set's
    mean/std.
- **Flow**: a plain **MLP** —
  `Linear(474,512)→BN→ReLU→Dropout → Linear(512,256)→BN→ReLU→Dropout →
  Linear(256,128)→BN→ReLU→Dropout → Linear(128,8)`. No sequence modeling at all
  — every temporal detail has already been collapsed into fixed summary
  statistics before the network ever sees it.
- **Why it underperforms**: by reducing the whole 3-second clip to ~474 numbers
  before any learning happens, it discards most of the fine-grained temporal
  information that A, B, D, and E can still access.

### Model D — Frozen wav2vec2 embeddings (`FusedMLP`, 1536-dim)

- **Input**: same raw waveform as model B, but the pretrained `Wav2Vec2Model` is
  used purely as a **fixed feature extractor** — no gradients ever flow into it.
  Its `last_hidden_state` (a sequence of 768-dim vectors over time) is **mean+std
  pooled** over the time axis into a single 1536-dim vector (768 means + 768
  stds), then z-score normalized using training-set statistics.
- **Flow**: the **same `FusedMLP` class as model C**, just with
  `input_dim=1536` instead of 474.
- **Contrast with model B**: D gets wav2vec2's general-purpose pretrained
  knowledge "for free" without any fine-tuning cost, but can't adapt the encoder
  to this specific task — which is exactly why B (fine-tuned) beats D (frozen)
  on every split.

### Model E — CNN + Transformer, cross-attention fusion

- **Input**: same log-mel spectrogram as model A.
- **Flow**: two parallel branches process the same spectrogram —
  - **CNN branch**: 3 conv blocks (channels 3→32→64→128, each followed by
    `MaxPool2d`) producing a sequence of local spatial features.
  - **Transformer branch**: the *same* CNN-branch sequence (before pooling
    further) is linearly projected to `d_model=128` and passed through a 2-layer
    `TransformerEncoder` (4 attention heads), letting every time step attend to
    every other time step globally.
  - **Cross-attention fusion**: a `MultiheadAttention` layer treats the CNN
    branch's output as the query and the Transformer branch's output as
    key/value, letting local (CNN) and global (Transformer) representations
    inform each other.
  - The same attention-pooling layer collapses the fused sequence, followed by
    the same style of classifier head as model A.
- **Why this is more complex than A**: it tries to combine local pattern
  detection (CNN) with long-range dependency modeling (Transformer) *within a
  single model*, fused via attention rather than simple concatenation — this is
  **intermediate/feature-level fusion**, distinct from the *late* fusion used to
  combine the 5 separate models later.

---

## 3. Training process for each model

| Model | Optimizer | LR | Batch size | Loss | Early stopping | Max epochs | Compute |
|---|---|---|---|---|---|---|---|
| A | Adam, wd=1e-4 | 1e-3 | 32 | CrossEntropy | patience=15 on val macro-F1 | 150 | Colab GPU (T4) |
| B | AdamW, wd=1e-4 | 2e-5 | 8 | CrossEntropy | patience=3 on val macro-F1 | 8 | Colab GPU (required — full transformer fine-tune) |
| C | Adam, wd=1e-4 | 1e-3 | 32 | CrossEntropy | patience=20 on val macro-F1 | 300 | Local CPU (fast — low-dim input) |
| D | Adam, wd=1e-4 | 1e-3 | 32 | CrossEntropy | patience=20 on val macro-F1 | 300 | Local CPU |
| E | Adam, wd=1e-4 | 1e-4 + grad clip (max_norm=1.0) | 32 | CrossEntropy | patience=25 on val macro-F1 | 150 | Colab GPU |

Common pattern for A/C/D/E: standard supervised training with
`CrossEntropyLoss`, tracking **validation macro-F1** after every epoch, keeping
a snapshot of the best-performing weights (`best_state`), and stopping once that
metric hasn't improved for `patience` consecutive epochs — preventing
overfitting to the small 1140-sample training set.

**Model E needed a special fix**: at `lr=1e-3` (fine for A's CNN-BiLSTM), the
`TransformerEncoderLayer` + cross-attention stack collapsed into predicting
almost exclusively 1–2 classes (val macro-F1 stuck near 0.03, near-random for 8
classes). Transformers are far more learning-rate-sensitive than LSTMs. The fix
— standard practice for transformer instability — was lowering the LR to `1e-4`
and adding **gradient clipping** (`clip_grad_norm_`, max norm 1.0), which let it
converge to a legitimate 67.78% test accuracy instead.

**Model B's architecture provenance**: rather than guessing a generic
fine-tuning setup, the exact `Wav2VecClassifier` architecture (encoder +
attention pooling + classifier, matching models A/E's attention-pooling style)
was recovered from an existing inference notebook that explicitly reconstructs
"all five architectures, matching the original training notebook exactly" — so
this isn't an improvised stand-in, it's the verified original recipe.

---

## 4. How the ensembles are built — late fusion

All ensembling here is **late fusion** (decision/score-level fusion): each of
the 5 models is trained completely independently — different architecture,
different input representation, separate loss, no shared weights — and runs all
the way to its own final softmax probability distribution over the 8 classes.
**Combination happens only after that**, on each model's already-finished
output, never on raw features or intermediate representations. (Contrast this
with model E's internal CNN/Transformer cross-attention, which *is*
intermediate fusion — but that's internal to one model, not across the
ensemble.)

Two combination rules are used, both operating on probability vectors computed
on the *same* samples across models:

- **Average softmax**: element-wise mean of the models' probability vectors,
  then `argmax` for the final label. This is the simplest score-level fusion —
  every model gets equal weight regardless of its own confidence.
- **Plurality vote / confidence-weighted** (used depending on ensemble size):
  - With 2 models (B+D): when both agree, use that label; when they disagree,
    trust whichever model has the higher confidence (`max` probability) on that
    specific sample — a majority vote is undefined with only 2 voters, so this
    breaks ties by confidence instead.
  - With more models (4- or 5-model): take the majority label among all models'
    hard `argmax` predictions; if there's a tie (no single majority), fall back
    to the average-softmax prediction as the tiebreaker.

### B+D ensemble specifically

```python
probs_avg = (probs_b + probs_d) / 2.0
pred_avg = probs_avg.argmax(axis=1)

# confidence-weighted variant
pred_conf = where(pred_b == pred_d, pred_b, where(conf_b >= conf_d, pred_b, pred_d))
```

Both models are wav2vec2-based (one fine-tuned, one frozen), so this ensemble
combines a specialized-but-narrow view (B, adapted to this exact task) with a
general-but-unadapted view (D, pretrained knowledge only) of essentially the
same underlying representation family.

### 5-model ensemble (A+B+C+D+E)

```python
all_probs = [probs_a, probs_b, probs_c, probs_d, probs_e]
probs_avg = np.mean(all_probs, axis=0)
pred_avg = probs_avg.argmax(axis=1)
```

Same idea, extended to 5 independently-trained probability vectors — now
combining three fundamentally different input representations (spectrograms,
hand-crafted statistics, and two wav2vec2 variants) rather than just two
closely related ones. This is what makes it more robust than the B+D pair: each
model's mistakes are less likely to be correlated when the underlying inputs
and architectures differ that much.

(One finding along the way: dropping model C — the weakest individual
performer — from the 5-model mix and ensembling only A+B+D+E actually
*improved* results further, since C appears to dilute the stronger models'
signal rather than add useful diversity.)

---

## 5. Evaluation methodology

For every model and every ensemble, metrics are computed on **train,
validation, and test** splits separately (not just test), so overfitting is
visible directly by comparing train vs. val/test gaps (e.g., model D hits 100%
train accuracy but only 78.9% test — a clear overfitting signature given only
1140 training samples for a 1536-dim input).

**Metrics used**:

- **Accuracy**: fraction of correct predictions — intuitive but can be
  misleading with class imbalance.
- **Macro-averaged F1**: F1 computed per class, then averaged unweighted across
  all 8 classes — this matters here because `neutral` has half the support of
  the other classes, so macro-F1 prevents a model from looking artificially good
  just by nailing the well-represented classes while ignoring `neutral`.
- **Per-class precision/recall/F1** (`classification_report`): shows exactly
  which emotions each model/ensemble confuses.
- **Confusion matrix** (8×8, rows = true label, columns = predicted): the
  diagnostic tool for *why* a model gets a class wrong — e.g., `sad` is
  consistently confused with `calm` across nearly every model and ensemble
  tried, a genuine acoustic ambiguity in the data (both are low-energy,
  low-variability speech), not a modeling bug.

**Practical infrastructure**: results are collected into
`model_comparison_random_split.csv` for tracking across experiments, and raw
per-model, per-split probability arrays are cached to
`all_model_probs_random_split.npz` — meaning any new ensemble combination (like
B+D or A+B+D+E) can be evaluated instantly by just re-combining cached
probabilities, without re-running model B's expensive ~0.86s/clip CPU inference
each time.

---

## 6. Results

### Summary table (test set, random split)

| Model / Ensemble | Test Acc | Test Macro-F1 |
|---|---|---|
| model_a | 67.78% | 0.6710 |
| model_b | 83.89% | 0.8320 |
| model_c | 66.11% | 0.6471 |
| model_d | 78.89% | 0.7829 |
| model_e | 67.78% | 0.6830 |
| ensemble B+D (avg softmax) | 85.56% | 0.8534 |
| ensemble B+D (confidence-weighted) | 84.44% | 0.8408 |
| ensemble 4-model A+C+D+E (avg softmax) | 85.00% | 0.8490 |
| ensemble 4-model A+C+D+E (plurality vote) | 82.78% | 0.8270 |
| ensemble 5-model A+B+C+D+E (avg softmax) | 87.78% | 0.8774 |
| ensemble 5-model A+B+C+D+E (plurality vote) | 86.67% | 0.8655 |
| **ensemble A+B+D+E, no C (avg softmax)** | **88.89%** | **0.8885** |
| ensemble A+B+D+E, no C (plurality vote) | 88.33% | 0.8816 |

Full precision numbers are in `backend/model_comparison_random_split.csv`.

### Full per-split table (train / val / test)

| Model | Train Acc | Train F1 | Val Acc | Val F1 | Test Acc | Test F1 |
|---|---|---|---|---|---|---|
| model_a | 0.9465 | 0.9402 | 0.6917 | 0.6756 | 0.6778 | 0.6710 |
| model_b | 0.9605 | 0.9536 | 0.9000 | 0.8942 | 0.8389 | 0.8320 |
| model_c | 0.9982 | 0.9984 | 0.7667 | 0.7719 | 0.6611 | 0.6471 |
| model_d | 1.0000 | 1.0000 | 0.8167 | 0.8194 | 0.7889 | 0.7829 |
| model_e | 0.9886 | 0.9881 | 0.7417 | 0.7390 | 0.6778 | 0.6830 |
| ensemble_BD_avg | 1.0000 | 1.0000 | 0.9333 | 0.9369 | 0.8556 | 0.8534 |
| ensemble_BD_confidence | 1.0000 | 1.0000 | 0.9333 | 0.9369 | 0.8444 | 0.8408 |
| ensemble_4model_avg | 1.0000 | 1.0000 | 0.9167 | 0.9208 | 0.8500 | 0.8490 |
| ensemble_4model_vote | 1.0000 | 1.0000 | 0.9167 | 0.9208 | 0.8278 | 0.8270 |
| ensemble_5model_avg | 1.0000 | 1.0000 | 0.9333 | 0.9369 | 0.8778 | 0.8774 |
| ensemble_5model_vote | 0.9991 | 0.9992 | 0.9333 | 0.9369 | 0.8667 | 0.8655 |
| ensemble_ABDE_avg | 0.9982 | 0.9984 | 0.9417 | 0.9445 | 0.8889 | 0.8885 |
| ensemble_ABDE_vote | 0.9982 | 0.9984 | 0.9417 | 0.9445 | 0.8833 | 0.8816 |

### 5-model ensemble (A+B+C+D+E) — test confusion matrix

```
            neutral    calm   happy     sad   angry fearful disgust surprised
neutral         12       0       0       0       0       0       0       0
calm             1      22       0       1       0       0       0       0
happy            0       0      19       1       1       1       0       2
sad              1       4       1      17       0       1       0       0
angry            0       0       0       1      23       0       0       0
fearful          0       0       0       1       0      23       0       0
disgust          1       0       0       1       1       1      20       0
surprised        0       0       1       0       0       1       0      22
```

### A+B+D+E ensemble (no C) — test confusion matrix

```
            neutral    calm   happy     sad   angry fearful disgust surprised
neutral         12       0       0       0       0       0       0       0
calm             1      22       0       1       0       0       0       0
happy            1       0      18       1       2       0       0       2
sad              1       2       1      20       0       0       0       0
angry            0       0       0       1      23       0       0       0
fearful          0       0       0       1       0      23       0       0
disgust          0       0       0       2       1       1      20       0
surprised        0       0       1       0       0       1       0      22
```

Plot saved as a PNG alongside this document: `ensemble_5model_random_split_test_confusion_matrix.png`.

### Recurring pattern across every model and ensemble

`sad` is consistently the hardest class to classify — most often confused with
`calm` — across nearly every model and ensemble tried on this dataset. This
matches the same finding in the original actor-disjoint analysis
(`MODEL_EVALUATION.md`): `calm` and `sad` are both low-energy, low-variability
vocal deliveries that are acoustically similar, not a modeling artifact specific
to any one architecture or split.

---

## Files referenced

- `backend/app/ml/training/random_split_common.py` — shared, deterministic
  split logic (fixed seed, same file listing) used by every training/eval
  script here.
- `backend/app/ml/training/train_model_c_random_split.py`,
  `train_model_d_random_split.py` — local CPU training scripts for C and D.
- `backend/app/ml/training/train_model_a_b_e_random_split_colab.ipynb` —
  Colab GPU notebook that trained A, B, and E.
- `backend/app/ml/ensemble_eval_5model_random_split.py` — loads all 5 trained
  models, runs inference, builds the comparison table, computes ensembles, and
  generates confusion matrices.
- `backend/model_comparison_random_split.csv` — full-precision results table.
- `backend/app/ml/models/ser_pipeline_outputs_random_split/` — all trained
  model weights, normalization stats, and cached feature/probability arrays for
  this split. Nothing under `ser_pipeline_outputs/` (the deployed model's
  actor-disjoint artifacts) was ever read from or written to by any of this
  work.
