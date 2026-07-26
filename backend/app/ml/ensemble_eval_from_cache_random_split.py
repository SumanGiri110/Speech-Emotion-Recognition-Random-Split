"""
Standalone evaluation script — NOT wired into the running app.

Reproduces every ensemble combination reported for the random (non
actor-disjoint) split -- B+D, the 4-model (A+C+D+E), and the 5-model
(A+B+C+D+E) -- entirely from CACHED per-model probabilities
(all_model_probs_random_split.npz), with both avg-softmax and
vote/confidence-weighted variants.

Why this script exists instead of just re-running ensemble_eval_5model_random_split.py:
model_b_wav2vec2_finetuned_random_split.pt is ~360MB and was intentionally
NOT committed to this repo (GitHub hard-rejects files over 100MB without Git
LFS). Re-running full inference from scratch would need that file. This
script sidesteps that entirely by reading the cached probability arrays that
were already computed and saved during the original evaluation run -- no
model weights are loaded at all, so it runs instantly and needs nothing but
the .npz cache already included in this repo.

If you need to regenerate model_b's weights from scratch, re-run the
training notebook: app/ml/training/train_model_a_b_e_random_split_colab.ipynb
(Colab, GPU) -- see that notebook and model_evaluation_random_split.md for
the full methodology.

Usage: python ensemble_eval_from_cache_random_split.py
(run from the backend/ directory)
"""
import os
import sys

import numpy as np
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix

sys.path.insert(0, os.getcwd())
from app.ml.training.random_split_common import EMOTIONS, OUT_DIR

CACHE_PATH = os.path.join(OUT_DIR, "all_model_probs_random_split.npz")


def plurality_vote(all_probs, avg_probs):
    n = len(avg_probs)
    preds = np.stack([p.argmax(axis=1) for p in all_probs], axis=1)
    avg_pred = avg_probs.argmax(axis=1)
    vote_pred = np.zeros(n, dtype=int)
    for i in range(n):
        vals, counts = np.unique(preds[i], return_counts=True)
        winners = vals[counts == counts.max()]
        vote_pred[i] = winners[0] if len(winners) == 1 else avg_pred[i]
    return vote_pred


def confidence_weighted(p1, p2):
    pred1, pred2 = p1.argmax(axis=1), p2.argmax(axis=1)
    conf1, conf2 = p1.max(axis=1), p2.max(axis=1)
    return np.where(pred1 == pred2, pred1, np.where(conf1 >= conf2, pred1, pred2))


def report(y_true, y_pred) -> dict:
    return {
        "acc": accuracy_score(y_true, y_pred),
        "macro_f1": f1_score(y_true, y_pred, average="macro", zero_division=0),
    }


def main():
    if not os.path.exists(CACHE_PATH):
        raise FileNotFoundError(
            f"{CACHE_PATH} not found. This script needs the cached probability "
            f"arrays committed alongside it -- check ser_pipeline_outputs_random_split/."
        )
    d = np.load(CACHE_PATH)

    results = {}
    for split in ["train", "val", "test"]:
        y = d[f"{split}_y"]
        pa, pb, pc, pdd, pe = (d[f"{split}_model_{m}"] for m in "abcde")

        combos = {
            "model_a": ([pa], report(y, pa.argmax(axis=1))),
            "model_b": ([pb], report(y, pb.argmax(axis=1))),
            "model_c": ([pc], report(y, pc.argmax(axis=1))),
            "model_d": ([pdd], report(y, pdd.argmax(axis=1))),
            "model_e": ([pe], report(y, pe.argmax(axis=1))),
        }

        # B+D
        avg_bd = (pb + pdd) / 2.0
        combos["ensemble_BD_avg"] = ([pb, pdd], report(y, avg_bd.argmax(axis=1)))
        combos["ensemble_BD_confidence"] = ([pb, pdd], report(y, confidence_weighted(pb, pdd)))

        # 4-model: A+C+D+E (matches ensemble_eval_4model.py's definition -- excludes B)
        all4 = [pa, pc, pdd, pe]
        avg4 = np.mean(all4, axis=0)
        combos["ensemble_4model_avg"] = (all4, report(y, avg4.argmax(axis=1)))
        combos["ensemble_4model_vote"] = (all4, report(y, plurality_vote(all4, avg4)))

        # 5-model: A+B+C+D+E
        all5 = [pa, pb, pc, pdd, pe]
        avg5 = np.mean(all5, axis=0)
        combos["ensemble_5model_avg"] = (all5, report(y, avg5.argmax(axis=1)))
        combos["ensemble_5model_vote"] = (all5, report(y, plurality_vote(all5, avg5)))

        results[split] = {name: metrics for name, (_probs, metrics) in combos.items()}

        if split == "test":
            test_y, test_avg5, test_pa, test_pb, test_pc, test_pdd, test_pe = y, avg5, pa, pb, pc, pdd, pe

    order = [
        "model_a", "model_b", "model_c", "model_d", "model_e",
        "ensemble_BD_avg", "ensemble_BD_confidence",
        "ensemble_4model_avg", "ensemble_4model_vote",
        "ensemble_5model_avg", "ensemble_5model_vote",
    ]

    print("=" * 100)
    print("Model / Ensemble comparison -- RANDOM split (from cached probabilities)")
    print("=" * 100)
    header = f"{'':<26s}{'train_acc':>10s}{'train_f1':>10s}{'val_acc':>10s}{'val_f1':>10s}{'test_acc':>10s}{'test_f1':>10s}"
    print(header)
    for name in order:
        row = f"{name:<26s}"
        for split in ["train", "val", "test"]:
            m = results[split][name]
            row += f"{m['acc']:>10.4f}{m['macro_f1']:>10.4f}"
        print(row)

    # Test confusion matrix + classification report for the 5-model ensemble
    pred5_test = test_avg5.argmax(axis=1)
    cm = confusion_matrix(test_y, pred5_test, labels=list(range(len(EMOTIONS))))
    print("\n=== 5-model ensemble (A+B+C+D+E, avg softmax) -- TEST confusion matrix ===")
    header2 = "".join(f"{e[:6]:>8s}" for e in EMOTIONS)
    print(" " * 10 + header2)
    for i, row in enumerate(cm):
        print(f"{EMOTIONS[i]:<10s}" + "".join(f"{v:>8d}" for v in row))
    print()
    print(classification_report(test_y, pred5_test, target_names=EMOTIONS, digits=4, zero_division=0))


if __name__ == "__main__":
    main()
