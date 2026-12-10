"""Run the registered German Credit robustness experiment (T7-01)."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean, stdev
import subprocess
import sys

import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


SEEDS = (2338, 2339, 2340)
FOLDS = 5
BACKGROUND_ROWS = 100
EXPECTED_AUC = (0.70, 0.82)
SHAP_TOLERANCE = 1e-6
# Derived from a fresh run of the pinned author's German Credit setup.
GERMAN_FINGERPRINT = "eb8b3a6789c877c7f05e163b200fb19713932699f5086b15fb112222f7718c74"


def dataset_fingerprint(features, labels, feature_order):
    """Hash the ordered feature names, float64 values and signed labels."""
    names = (json.dumps(feature_order, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    digest = sha256(names)
    digest.update(features.astype("<f8").tobytes())
    digest.update(labels.astype("i1").tobytes())
    return digest.hexdigest()


def evaluate(features, labels):
    is_bad = labels == -1
    runs, partitions = [], []
    for seed in SEEDS:
        splitter = StratifiedKFold(n_splits=FOLDS, shuffle=True, random_state=seed)
        background_rng = np.random.default_rng(seed)
        for fold, (train, test) in enumerate(splitter.split(features, is_bad), start=1):
            pipeline = make_pipeline(
                StandardScaler(),
                LogisticRegression(solver="saga", penalty=None, max_iter=3_000_000, random_state=seed),
            )
            pipeline.fit(features[train], is_bad[train])
            scaler = pipeline.named_steps["standardscaler"]
            model = pipeline.named_steps["logisticregression"]
            background = background_rng.choice(train, size=BACKGROUND_ROWS, replace=False)
            background_mean = scaler.transform(features[background]).mean(axis=0)
            bad_weights = model.coef_[0]
            base = model.intercept_[0] + background_mean @ bad_weights
            contributions = (scaler.transform(features[test]) - background_mean) * bad_weights
            residuals = np.abs(base + contributions.sum(axis=1) - pipeline.decision_function(features[test]))
            probabilities = pipeline.predict_proba(features[test])[:, 1]

            runs.append({
                "seed": seed,
                "fold": fold,
                "train_rows": len(train),
                "test_rows": len(test),
                "test_bad": int(is_bad[test].sum()),
                "test_roc_auc": float(roc_auc_score(is_bad[test], probabilities)),
                "shap_explanations": len(residuals),
                "max_shap_residual": float(residuals.max()),
                "above_shap_tolerance": int((residuals > SHAP_TOLERANCE).sum()),
                "solver_iterations": int(model.n_iter_[0]),
            })
            partitions.append({
                "seed": seed,
                "fold": fold,
                "test_positions": test.tolist(),
                "background_positions": background.tolist(),
            })
    return runs, partitions


def main():
    from replicate_cheon import EXPECTED_COMMIT, load_module

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--author-repo", type=Path, default=Path("artifacts/cheon_iclr2025"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output directory.")
    if sklearn.__version__ != "1.5.2":
        parser.error("Use the author experiment environment with scikit-learn 1.5.2.")

    repo = args.author_repo.resolve()
    commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    changes = subprocess.check_output(
        ["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=no"], text=True
    ).strip()
    if commit != EXPECTED_COMMIT or changes:
        parser.error("Use the clean pinned author checkout.")

    sys.path.insert(0, str(repo))
    load_module("responsiveness.paths", repo / "research/iclr2025/src/paths.py")
    from responsiveness.ext import fileutils
    from responsiveness.paths import get_data_file

    dataset_file = get_data_file(data_name="german", action_set_name="complex_nD")
    if not dataset_file.is_file():
        parser.error("Prepare German Credit with scripts/replicate_cheon.py setup --dataset german.")
    data = fileutils.load(dataset_file)
    if data.X.shape != (1000, 36) or list(data.classes) != [-1, 1] or np.count_nonzero(data.y == -1) != 300:
        parser.error("Expected the author-derived German Credit schema with 1,000 profiles and 300 Bad labels.")
    fingerprint = dataset_fingerprint(data.X, data.y, data.names.X)
    if fingerprint != GERMAN_FINGERPRINT:
        parser.error("German Credit inputs differ from the pinned author's preprocessing output.")

    runs, partitions = evaluate(data.X, data.y)
    scores = [row["test_roc_auc"] for row in runs]
    max_residual = max(row["max_shap_residual"] for row in runs)
    mean_auc = mean(scores)
    summary = {
        "author_commit": commit,
        "dataset_sha256": sha256(dataset_file.read_bytes()).hexdigest(),
        "dataset_fingerprint": fingerprint,
        "runner_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "scikit_learn": sklearn.__version__,
        "numpy": np.__version__,
        "feature_order": data.names.X,
        "label_encoding": {"bad": -1, "good": 1},
        "cv_seeds": SEEDS,
        "folds_per_seed": FOLDS,
        "fits": len(runs),
        "background_rows_per_fit": BACKGROUND_ROWS,
        "shap_explanations": sum(row["shap_explanations"] for row in runs),
        "roc_auc_mean": mean_auc,
        "roc_auc_sd_descriptive": stdev(scores),
        "roc_auc_range": [min(scores), max(scores)],
        "mean_auc_by_seed": {
            seed: mean(row["test_roc_auc"] for row in runs if row["seed"] == seed) for seed in SEEDS
        },
        "expected_auc_range": EXPECTED_AUC,
        "max_shap_residual": max_residual,
        "shap_tolerance": SHAP_TOLERANCE,
        "meets_expected_auc": EXPECTED_AUC[0] <= mean_auc <= EXPECTED_AUC[1],
        "meets_shap_tolerance": max_residual <= SHAP_TOLERANCE,
    }

    args.output.mkdir(parents=True, exist_ok=False)
    with (args.output / "runs.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(runs[0]))
        writer.writeheader()
        writer.writerows(runs)
    for name, payload in (("summary", summary), ("partitions", partitions)):
        (args.output / f"{name}.json").write_text(
            json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    print(f"{len(runs)} fits: mean ROC-AUC {mean_auc:.6f}, max SHAP residual {max_residual:.3g}")


if __name__ == "__main__":
    main()
