import io
import json
from types import SimpleNamespace
from unittest.mock import Mock

from web3 import Web3
from web3.exceptions import BadResponseFormat, TimeExhausted

from scripts.sepolia_latency import SETTLEMENT_TIMEOUT, preflight, run_samples, send, summarize


def test_late_receipt_settles_without_resubmission():
    signed = SimpleNamespace(hash=b"h" * 32, raw_transaction=b"signed")
    signer = Mock(address="writer")
    signer.sign_transaction.return_value = signed
    call = Mock()
    call.estimate_gas.return_value = 50_000
    w3 = Mock(to_hex=Web3.to_hex)
    w3.eth.get_balance.return_value = 100_000
    w3.eth.get_transaction_count.return_value = 0
    w3.eth.send_raw_transaction.return_value = signed.hash
    receipt = SimpleNamespace(status=1, blockNumber=42, gasUsed=50_000, effectiveGasPrice=1)
    w3.eth.wait_for_transaction_receipt.side_effect = [TimeExhausted(), receipt]
    journal = io.StringIO()

    result, details = send(w3, call, signer, "register", {"maxFeePerGas": 1}, journal)

    assert result is receipt
    assert details["within_timeout"] is False
    w3.eth.send_raw_transaction.assert_called_once_with(signed.raw_transaction)
    w3.eth.wait_for_transaction_receipt.assert_called_with(signed.hash, timeout=SETTLEMENT_TIMEOUT, poll_latency=1)
    entries = [json.loads(line) for line in journal.getvalue().splitlines()]
    assert [entry["status"] for entry in entries] == ["SUBMITTING", "TIMEOUT", "CONFIRMED_LATE"]
    assert {entry["tx_hash"] for entry in entries} == {Web3.to_hex(signed.hash)}


def test_summary_retains_timeouts_in_sample_count_and_tail_rank():
    assert summarize([*range(1, 29), None, None]) == {
        "samples": 30, "confirmed": 28, "timeouts": 2,
        "median_seconds": 15.5, "p95_seconds": None,
    }
    assert summarize([*range(1, 30), None])["p95_seconds"] == 29


def test_bad_rpc_response_retries_identical_signed_transaction():
    signed = SimpleNamespace(hash=b"h" * 32, raw_transaction=b"signed")
    signer = Mock(address="writer")
    signer.sign_transaction.return_value = signed
    call = Mock()
    call.estimate_gas.return_value = 50_000
    w3 = Mock(to_hex=Web3.to_hex)
    w3.eth.get_balance.return_value = 100_000
    w3.eth.get_transaction_count.return_value = 0
    w3.eth.send_raw_transaction.side_effect = [BadResponseFormat("bad response"), signed.hash]
    w3.eth.wait_for_transaction_receipt.return_value = SimpleNamespace(
        status=1, blockNumber=42, gasUsed=50_000, effectiveGasPrice=1)
    journal = io.StringIO()
    send(w3, call, signer, "grant", {"maxFeePerGas": 1}, journal)
    assert w3.eth.send_raw_transaction.call_count == 2
    assert all(args.args == (b"signed",) for args in w3.eth.send_raw_transaction.call_args_list)
    assert [json.loads(line)["status"] for line in journal.getvalue().splitlines()] == [
        "SUBMITTING", "SUBMISSION_UNCERTAIN", "CONFIRMED"]


def test_state_checks_use_receipt_block(monkeypatch):
    decision = (b"a" * 32, b"b" * 32, b"c" * 32)
    parts = iter(decision)
    monkeypatch.setattr("scripts.sepolia_latency.token_bytes", lambda _: next(parts))
    monkeypatch.setattr("scripts.sepolia_latency.send", lambda *args: (
        SimpleNamespace(blockNumber=42), {"latency_seconds": 1, "within_timeout": True}
    ))
    registry = Mock()
    registry.functions.get_record.return_value.call.return_value = [decision[1], decision[2], True]
    registry.functions.writers.return_value.call.return_value = False
    writer = SimpleNamespace(address="writer")
    run_samples(Mock(), registry, Mock(), writer, {}, io.StringIO(), samples=1)
    registry.functions.get_record.return_value.call.assert_called_once_with(block_identifier=42)
    registry.functions.writers.return_value.call.assert_called_once_with(block_identifier=42)


def test_preflight_budgets_both_windows_and_all_t6_trials_without_sending():
    w3 = Mock()
    estimate = w3.eth.contract.return_value.constructor.return_value.estimate_gas
    estimate.return_value = 400_000
    w3.eth.get_block.return_value = SimpleNamespace(number=42, baseFeePerGas=2)
    w3.eth.get_balance.side_effect = [0, 37_800_000]
    fees = {"maxFeePerGas": 10, "maxPriorityFeePerGas": 1}

    result = preflight(w3, "admin", "writer", fees, "example.org")

    assert result["observed_block"] == 42
    assert result["deployment_gas_limit"] == 440_000
    assert result["wallets"]["admin"]["t5_02_budget_wei"] == 31_400_000
    assert result["wallets"]["admin"]["t6_budget_wei"] == 29_700_000
    assert result["wallets"]["writer"]["covers_total_budget"] is True
    assert result["ready"] is False
    w3.eth.get_balance.assert_any_call("admin", block_identifier=42)
    w3.eth.get_balance.assert_any_call("writer", block_identifier=42)
    w3.eth.send_raw_transaction.assert_not_called()
