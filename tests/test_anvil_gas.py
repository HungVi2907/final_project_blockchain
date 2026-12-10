from scripts.anvil_gas import measure


def test_measured_anvil_writes_retain_fee_and_slot_evidence(anvil, registry, monkeypatch):
    w3, _ = anvil
    monkeypatch.setattr("scripts.anvil_gas.SAMPLES", 1)

    rows = measure(w3, registry, w3.eth.accounts[0], 1, w3.eth.accounts[1:3])

    assert [row["calldata_bytes"] for row in rows] == [100, 36, 36]
    assert [row["slot_state"] for row in rows] == [
        "new_commitment", "disabled_to_enabled", "enabled_to_disabled",
    ]
    for row in rows:
        assert row["receipt_status"] == 1
        assert row["block_number"] > 0
        assert row["effective_gas_price_wei"] > 0
        assert row["fee_wei"] == row["gas_used"] * row["effective_gas_price_wei"]
