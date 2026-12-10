from collections import Counter

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from scripts.heloc_shap_sensitivity import evaluate, top_five


def test_top_five_breaks_equal_absolute_contributions_by_feature_name():
    names = ["Zulu", "Foxtrot", "Charlie", "Alpha", "Echo", "Delta", "Bravo"]
    values = [0.0, -2.0, 2.0, -2.0, 2.0, -2.0, 2.0]
    assert top_five(values, names) == ("Alpha", "Bravo", "Charlie", "Delta", "Echo")


def test_sensitivity_keeps_test_profiles_fixed_and_compares_to_each_seeds_200_row_background():
    rng = np.random.default_rng(12)
    train, test = rng.normal(size=(240, 7)), rng.normal(size=(43, 7))
    labels = np.where(train[:, 0] + 0.2 * train[:, 2] > 0, -1, 1)
    model = Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression())]).fit(train, labels)
    feature_names = list("ABCDEFG")

    runs, contributions, backgrounds = evaluate(model, train, test, feature_names)

    assert Counter((row["seed"], row["background_rows"]) for row in runs) == {
        (seed, size): 40 for seed in range(2338, 2343) for size in (25, 50, 100, 200)
    }
    assert len(contributions) == len(runs) == 800
    assert set(backgrounds) == set(range(2338, 2343))
    probability = model.predict_proba(test)[:, 0]
    for seed, positions in backgrounds.items():
        assert positions == np.random.default_rng(seed).choice(len(train), size=200, replace=False).tolist()
    references = {
        (row["seed"], row["test_position"]): set(row["top5_features"])
        for row in runs if row["background_rows"] == 200
    }
    np.testing.assert_allclose([row["p_bad"] for row in runs], [probability[i % 40] for i in range(800)])
    assert all(0 <= row["test_position"] < 40 for row in runs)
    scaler, classifier = model.named_steps["scaler"], model.named_steps["clf"]
    log_odds_bad = -model.decision_function(test)
    for row, explanation in zip(runs, contributions, strict=True):
        position = row["test_position"]
        reference = references[row["seed"], position]
        assert row["top5_overlap"] == len(set(row["top5_features"]) & reference) / 5
        selected = backgrounds[row["seed"]][:row["background_rows"]]
        baseline = train[selected].mean(axis=0)
        expected_values = -(test[position] - baseline) * classifier.coef_[0] / scaler.scale_
        np.testing.assert_allclose([explanation[name] for name in feature_names], expected_values, atol=1e-12)
        assert abs(row["base_value"] + expected_values.sum() - log_odds_bad[position]) < 1e-12
        assert row["additivity_residual"] < 1e-12
