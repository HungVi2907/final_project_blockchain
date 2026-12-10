from hashlib import sha256
from struct import pack

import numpy as np

from scripts.german_credit_robustness import evaluate


def test_german_credit_repeats_stratified_holdout_and_uses_training_background():
    generator = np.random.default_rng(91)
    features = generator.normal(size=(200, 3))
    labels = np.where(features[:, 0] + generator.normal(0, 0.3, 200) > 0, -1, 1)

    runs, partitions = evaluate(features, labels)

    assert len(runs) == len(partitions) == 15
    for seed in (2338, 2339, 2340):
        seed_partitions = [row for row in partitions if row["seed"] == seed]
        assert sorted(position for row in seed_partitions for position in row["test_positions"]) == list(range(200))
        assert [row["fold"] for row in seed_partitions] == [1, 2, 3, 4, 5]

    for run, partition in zip(runs, partitions, strict=True):
        test = partition["test_positions"]
        background = set(partition["background_positions"])
        assert (run["seed"], run["fold"]) == (partition["seed"], partition["fold"])
        assert len(test) == run["test_rows"] == 40
        assert run["test_bad"] == np.count_nonzero(labels[test] == -1)
        assert abs(run["test_bad"] - np.count_nonzero(labels == -1) / 5) < 1
        assert len(background) == 100 and not background.intersection(test)
        assert run["shap_explanations"] == len(test)
        assert 0.75 < run["test_roc_auc"] <= 1
        assert run["max_shap_residual"] <= 1e-6


def test_dataset_fingerprint_checks_feature_order_values_and_labels():
    from scripts.german_credit_robustness import dataset_fingerprint

    features = np.array([[1.0, 2.0]])
    labels = np.array([-1])
    names = ["First", "Second"]
    expected = sha256(b'["First","Second"]\n' + pack("<ddb", 1.0, 2.0, -1)).hexdigest()

    assert dataset_fingerprint(features, labels, names) == expected
    assert dataset_fingerprint(features[:, ::-1], labels, names) != expected
    assert dataset_fingerprint(features, -labels, names) != expected
    assert dataset_fingerprint(features, labels, names[::-1]) != expected
