"""Run the registered HELOC Linear SHAP background experiment (T2-01)."""

import argparse
import csv
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from statistics import median

import numpy as np
from scipy.special import expit


SEEDS = tuple(range(2338, 2343))
BACKGROUND_SIZES = (25, 50, 100, 200)
TEST_PROFILES = 40
TOLERANCE = 1e-6
MIN_OVERLAP = 0.60


def top_five(values, feature_names):
    ranking = sorted(zip(feature_names, values, strict=True), key=lambda item: (-abs(item[1]), item[0]))
    return tuple(name for name, _ in ranking[:5])


def evaluate(model, train, test, feature_names):
    scaler, classifier = model.named_steps["scaler"], model.named_steps["clf"]
    if list(classifier.classes_) != [-1, 1]:
        raise ValueError("Expected Bad = -1 and Good = 1.")
    test = test[:TEST_PROFILES]
    train_scaled = scaler.transform(train)
    test_scaled = scaler.transform(test)
    weights = -classifier.coef_[0]
    intercept = -classifier.intercept_[0]
    log_odds = -model.decision_function(test)
    p_bad = model.predict_proba(test)[:, 0]

    runs, contributions, backgrounds = [], [], {}
    for seed in SEEDS:
        sampled = np.random.default_rng(seed).choice(len(train), size=BACKGROUND_SIZES[-1], replace=False)
        backgrounds[seed] = sampled.tolist()
        configurations = {}
        for size in BACKGROUND_SIZES:
            background_mean = train_scaled[sampled[:size]].mean(axis=0)
            base = float(intercept + weights @ background_mean)
            values = (test_scaled - background_mean) * weights
            configurations[size] = (base, values, [top_five(row, feature_names) for row in values])

        reference = [set(names) for names in configurations[BACKGROUND_SIZES[-1]][2]]
        for size, (base, values, top_features) in configurations.items():
            reconstructed = base + values.sum(axis=1)
            residuals = np.abs(reconstructed - log_odds)
            probability_residuals = np.abs(expit(reconstructed) - p_bad)
            for position, names in enumerate(top_features):
                key = {"seed": seed, "background_rows": size, "test_position": position}
                runs.append({
                    **key,
                    "base_value": base,
                    "log_odds_bad": float(log_odds[position]),
                    "p_bad": float(p_bad[position]),
                    "top5_features": names,
                    "top5_overlap": len(reference[position].intersection(names)) / 5,
                    "additivity_residual": float(residuals[position]),
                    "probability_residual": float(probability_residuals[position]),
                })
                contributions.append({**key, **dict(zip(feature_names, values[position].tolist(), strict=True))})
    return runs, contributions, backgrounds


def summarize(rows):
    overlap = [row["top5_overlap"] for row in rows]
    return {
        "explanations": len(rows),
        "median_top5_overlap": median(overlap),
        "min_top5_overlap": min(overlap),
        "max_top5_overlap": max(overlap),
        "max_additivity_residual": max(row["additivity_residual"] for row in rows),
        "max_probability_residual": max(row["probability_residual"] for row in rows),
    }


def load_bundle(bundle):
    import dill
    import pandas as pd
    import sklearn

    from prepare_heloc_pilot import FOLD, MODEL_SHA, SEED, TEST_FOLD, checked_bytes
    from replicate_cheon import EXPECTED_COMMIT

    manifest_bytes = (bundle / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    if (manifest["dataset_id"], manifest["author_commit"], manifest["fold_id"], manifest["test_fold"],
            manifest["seed"], sklearn.__version__) != (
        "fico_heloc_iclr2025", EXPECTED_COMMIT, FOLD, TEST_FOLD, SEED, "1.5.2"
    ):
        raise ValueError("Use the pinned HELOC handoff and scikit-learn 1.5.2.")
    features = manifest["feature_order"]
    if len(set(features)) != 43 or len(features) != 43:
        raise ValueError("Expected 43 unique HELOC feature names.")
    train_file, test_file, reference_file = ("data/train.csv", "data/test.csv", "data/test_predictions.csv")
    train, test, reference = (
        pd.read_csv(BytesIO(checked_bytes(bundle / path, manifest["sha256"][path])))
        for path in (train_file, test_file, reference_file)
    )
    for frame, rows in ((train, 4674), (test, 1168)):
        if frame.shape != (rows, 45) or list(frame) != ["split_position", "label", *features]:
            raise ValueError("Unexpected HELOC split dimensions or feature order.")
        np.testing.assert_array_equal(frame["split_position"].to_numpy(), np.arange(rows))
    np.testing.assert_array_equal(test[["split_position", "label"]], reference[["split_position", "label"]])

    artifact = dill.loads(checked_bytes(bundle / manifest["models"]["LR"], MODEL_SHA))["data"]
    if (artifact["seed"], artifact["fold_id"], artifact["fold_num_test"]) != (SEED, FOLD, TEST_FOLD):
        raise ValueError("The frozen LR metadata disagrees with the HELOC split.")
    model = artifact["model"]
    train_x, test_x = train[features].to_numpy(), test[features].to_numpy()
    np.testing.assert_allclose(model.named_steps["scaler"].mean_, train_x.mean(axis=0), atol=1e-12, rtol=0)
    np.testing.assert_allclose(model.predict_proba(test_x)[:, 0], reference["p_bad_LR"], atol=1e-10, rtol=0)
    metadata = {
        "dataset_id": manifest["dataset_id"],
        "author_commit": EXPECTED_COMMIT,
        "fold_id": FOLD,
        "test_fold": TEST_FOLD,
        "model_seed": SEED,
        "model_sha256": MODEL_SHA,
        "bundle_manifest_sha256": sha256(manifest_bytes).hexdigest(),
        "input_sha256": {path: manifest["sha256"][path] for path in (train_file, test_file, reference_file)},
        "scikit_learn": sklearn.__version__,
        "numpy": np.__version__,
        "feature_order": features,
        "train_rows": len(train_x),
        "test_rows": len(test_x),
    }
    return model, train_x, test_x, features, metadata


def write_csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=Path("artifacts/SuperBells_HELOC_XAI"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output directory.")

    model, train, test, features, metadata = load_bundle(args.bundle)
    rows, contributions, backgrounds = evaluate(model, train, test, features)
    by_configuration = [
        {"seed": seed, "background_rows": size, **summarize([
            row for row in rows if row["seed"] == seed and row["background_rows"] == size
        ])}
        for seed in SEEDS for size in BACKGROUND_SIZES
    ]
    by_size = {
        size: summarize([row for row in rows if row["background_rows"] == size]) for size in BACKGROUND_SIZES
    }
    max_residual = max(row["additivity_residual"] for row in rows)
    probability_residual = max(row["probability_residual"] for row in rows)
    overlap = by_size[100]["median_top5_overlap"]
    summary = {
        **metadata,
        "runner_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "background_seeds": SEEDS,
        "background_sizes": BACKGROUND_SIZES,
        "background_sampling": "default_rng(seed).choice(train_rows, size=200, replace=False); take prefixes",
        "test_positions": list(range(TEST_PROFILES)),
        "configurations": len(by_configuration),
        "explanations": len(rows),
        "by_background_size": by_size,
        "additivity_tolerance": TOLERANCE,
        "max_additivity_residual": max_residual,
        "max_probability_residual": probability_residual,
        "min_median_overlap_100_vs_200": MIN_OVERLAP,
        "passes_h3": max_residual <= TOLERANCE and overlap >= MIN_OVERLAP,
        "probability_check_passes": probability_residual <= TOLERANCE,
    }
    args.output.mkdir(parents=True, exist_ok=False)
    write_csv(args.output / "background_sensitivity.csv", [
        {**row, "top5_features": json.dumps(row["top5_features"])} for row in rows
    ])
    write_csv(args.output / "background_sensitivity_summary.csv", by_configuration)
    write_csv(args.output / "shap_contributions.csv", contributions)
    for name, payload in (("summary.json", summary), ("background_positions.json", backgrounds)):
        (args.output / name).write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{len(rows)} explanations: median top-5 overlap (100 vs 200) {overlap:.2f}; "
          f"max additivity residual {max_residual:.3g}; H3 passed: {summary['passes_h3']}")


if __name__ == "__main__":
    main()
