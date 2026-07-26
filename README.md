# Emotion Recognition — Customer Experience

This repo is a scoped snapshot of a larger project, containing exactly two things:

1. **The live-monitoring website** — the FastAPI backend + React frontend for real-time
   employee/customer emotion monitoring over WebSocket. The **upload-a-recording
   ("Analyze Recording") feature is deliberately excluded** — this snapshot is
   live-monitoring only.
2. **Speech emotion recognition research on a random (non actor-disjoint) split** —
   training/evaluation code and results for models A–E, plus the B+D and 5-model
   (A+B+C+D+E) ensembles. See `model_evaluation_random_split.md` for the full writeup
   and `model_comparison_random_split.csv` for the raw numbers.

## Important: one file is intentionally missing

`model_b_wav2vec2_finetuned_random_split.pt` (the fine-tuned wav2vec2 model's weights,
~360MB) is **not included** — GitHub hard-rejects files over 100MB without Git LFS.
Everything else needed to reproduce the reported results **is** included:

- `backend/app/ml/ensemble_eval_from_cache_random_split.py` recomputes every ensemble
  combination (B+D, 4-model, 5-model — both avg-softmax and vote/confidence-weighted
  variants) from **cached probability arrays**
  (`ser_pipeline_outputs_random_split/all_model_probs_random_split.npz`), so none of the
  ensemble results require the missing weight file to reproduce. Run it and it reproduces
  the exact numbers in `model_comparison_random_split.csv`.
- To regenerate model_b's actual weights from scratch, re-run
  `backend/app/ml/training/train_model_a_b_e_random_split_colab.ipynb` on Colab (GPU
  required for practical fine-tuning time).

Models A, C, D, E's weights (all well under 100MB) **are** included under
`backend/app/ml/models/ser_pipeline_outputs_random_split/`.

---

## Running the website (backend + frontend, separately)

### Backend (FastAPI)

```powershell
cd backend
pip install --no-cache-dir -r requirements.txt
```

Create `backend/.env` with:

| Variable | Purpose |
|---|---|
| `MONGODB_URI` | MongoDB connection string |
| `JWT_SECRET` | Secret key used to sign/verify JWTs |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `GOOGLE_REDIRECT_URI` | Google OAuth |
| `ADMIN_DEFAULT_EMAIL` (optional) | Email treated as system admin |

Then start it:

```powershell
uvicorn main:app --host 0.0.0.0 --port 8000
```

### Frontend (React + Vite)

```powershell
cd frontend
npm install
```

Set `VITE_BACKEND_URL` (e.g. in `frontend/.env`) to your backend URL, no trailing slash
(e.g. `http://localhost:8000`), then:

```powershell
npm run dev
```

The frontend listens on port 5000 by default; sign in via Google OAuth, complete role
selection as an **employee**, then open **Live Monitoring** to grant camera/mic access
and see real-time fused emotion results.

---

## Reproducing the random-split ML results

From `backend/`, with the same Python environment as above plus `torch`, `librosa`,
`scikit-learn`, and `transformers` installed:

```powershell
# Recompute every ensemble combination from cached probabilities (fast, no GPU, no missing files needed)
python app/ml/ensemble_eval_from_cache_random_split.py

# Retrain model C or D from scratch (local CPU, ~15-50 min each)
python app/ml/training/train_model_c_random_split.py
python app/ml/training/train_model_d_random_split.py

# Retrain model A, B, or E from scratch: use the Colab notebooks (GPU) in
# backend/app/ml/training/*_colab.ipynb
```

See `model_evaluation_random_split.md` for the full methodology: preprocessing, feature
extraction, architectures, training hyperparameters, and how the ensembles are
constructed (late fusion — average softmax and vote/confidence-weighted variants).

## Results summary (test set, random split)

| Model / Ensemble | Test Acc | Test Macro-F1 |
|---|---|---|
| model_a (CNN-BiLSTM-Attn) | 67.78% | 0.6710 |
| model_b (fine-tuned wav2vec2) | 83.89% | 0.8320 |
| model_c (474-dim hand-crafted MLP) | 66.11% | 0.6471 |
| model_d (frozen wav2vec2 embeddings) | 78.89% | 0.7829 |
| model_e (CNN+Transformer cross-attention) | 67.78% | 0.6830 |
| ensemble B+D (avg softmax) | 85.56% | 0.8534 |
| **ensemble 5-model A+B+C+D+E (avg softmax)** | **87.78%** | **0.8774** |

**Methodology note**: this is a random stratified split (fixed seed), not actor-disjoint
— the same speaker's voice can appear in both train and test, so these numbers are not
directly comparable to a genuinely speaker-independent evaluation. This is a disclosed,
deliberate choice made to compare model architectures on a common footing, not a claim
of state-of-the-art speaker-independent performance. Full disclosure and rationale in
`model_evaluation_random_split.md`.
