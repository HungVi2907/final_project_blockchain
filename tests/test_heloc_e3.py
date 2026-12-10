import pytest

from scripts.heloc_e3 import aggregate_sets


def paired_evidence():
    trials, registrations = [], []
    for seed in range(2338, 2343):
        for position in range(40):
            fixture = {
                "seed": seed,
                "test_position": position,
                "decision_id": f"{seed}-{position}",
            }
            registrations.append({**fixture, "gas": 93_507, "submit_to_receipt_ms": 70.0})
            for arm in ("B0", "B1", "B2"):
                for condition in ("original", "changed"):
                    if arm == "B2":
                        status = "MISMATCH" if condition == "changed" and seed < 2342 else "VERIFIED"
                    else:
                        status = "ACCEPTED"
                    trials.append({
                        **fixture, "baseline": arm, "condition": condition, "status": status, "verification_ms": 1.0,
                    })
    return trials, registrations


def test_e3_aggregates_paired_interval_at_the_seed_level():
    trials, registrations = paired_evidence()

    summary = aggregate_sets(trials, registrations)

    assert summary["set_count"] == 5
    assert summary["anchors"] == 200
    assert summary["baselines"]["B2"]["detected"] == 160
    assert summary["baselines"]["B2"]["covered"] == 400
    for control in ("B0", "B1"):
        gain = summary["paired_gains"][control]
        assert gain["rate_gain"] == pytest.approx(0.8)
        assert gain["seed_gains"] == dict(zip(range(2338, 2343), [1.0, 1.0, 1.0, 1.0, 0.0]))
        assert gain["ci95"] == pytest.approx([0.244710979, 1.355289021])
    assert summary["passes"]


def test_e3_rejects_evidence_with_a_missing_paired_verdict():
    trials, registrations = paired_evidence()

    with pytest.raises(ValueError, match="paired verdicts"):
        aggregate_sets(trials[:-1], registrations)
