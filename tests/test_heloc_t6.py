from pathlib import Path
from unittest.mock import Mock

from credit_audit.chain import Verification


def test_recorded_t6_verdict_can_recover_from_a_lagging_read(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import heloc_t6

    verify = Mock(side_effect=[
        Verification("NOT_FOUND", "Decision commitment is missing on chain"),
        Verification("PENDING", "Waiting for block confirmations"),
        Verification("VERIFIED", "Both commitments match"),
    ])
    monkeypatch.setattr(heloc_t6, "inspect_decision", verify)
    monkeypatch.setattr(heloc_t6, "sleep", lambda _: None)

    result = heloc_t6.inspect_trial(Mock(), Mock(), Mock(), "decision-id", recorded=True)

    assert result.status == "VERIFIED"
    assert verify.call_count == 3


def test_missing_local_t6_copy_keeps_its_immediate_verdict(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import heloc_t6

    verify = Mock(return_value=Verification("NOT_FOUND", "Decision is missing from SQLite"))
    monkeypatch.setattr(heloc_t6, "inspect_decision", verify)

    assert heloc_t6.inspect_trial(Mock(), Mock(), Mock(), "decision-id", recorded=False).status == "NOT_FOUND"
    verify.assert_called_once()
