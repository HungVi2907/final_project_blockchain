"""T3 and the contract-level T4 cases, run by Ape on a disposable Anvil."""

from contextlib import closing
from pathlib import Path
import random

import ape
import pytest
from ape.exceptions import ArgumentsLengthError
from ethpm_types import ContractType
from web3 import Web3

from credit_audit.chain import compile_registry, deploy, inspect_decision, submit_saved
from credit_audit.records import create_record
from credit_audit.storage import connect, save


ZERO_WORD = bytes(32)
ZERO_ADDRESS = "0x" + "00" * 20
SEED = 2338
CASES = 200


@pytest.fixture
def registry(project, accounts, chain):
    assert chain.provider.chain_id == 31337
    return accounts[0].deploy(project.DecisionRegistry)


def test_abi_and_contract_states(registry, project, accounts, chain):
    admin, writer, other = accounts[:3]
    decision_id, record_hash, model_hash = (bytes([i]) * 32 for i in range(1, 4))
    assert registry.admin() == admin.address
    assert registry.writers(admin.address)
    assert not registry.writers(other.address)
    assert tuple(registry.get_record(decision_id)) == (ZERO_WORD, ZERO_WORD, False)
    assert not registry.verify_record_hash(decision_id, record_hash)
    for getter, args in ((registry.admin, (admin.address,)), (registry.writers, ())):
        with pytest.raises(ArgumentsLengthError):
            getter(*args)
    contract_type = project.DecisionRegistry.contract_type
    abi = [item.model_dump(mode="json", by_alias=True) for item in contract_type.abi]
    factory = Web3().eth.contract(abi=abi, bytecode=contract_type.deployment_bytecode.bytecode)
    with pytest.raises(TypeError):
        factory.constructor(admin.address)

    with ape.reverts("admin only"):
        registry.grant_writer(writer.address, sender=other)
    with ape.reverts("zero writer"):
        registry.grant_writer(ZERO_ADDRESS, sender=admin)
    granted = registry.grant_writer(writer.address, sender=admin)
    event, = granted.decode_logs(registry.WriterUpdated)
    assert event.writer == writer.address and event.allowed == 1

    for args, sender, reason in (
        ((decision_id, record_hash, model_hash), other, "writer only"),
        ((ZERO_WORD, record_hash, model_hash), writer, "zero id"),
        ((decision_id, ZERO_WORD, model_hash), writer, "zero record hash"),
        ((decision_id, record_hash, ZERO_WORD), writer, "zero model hash"),
    ):
        with ape.reverts(reason):
            registry.register_record(*args, sender=sender)
        assert tuple(registry.get_record(args[0])) == (ZERO_WORD, ZERO_WORD, False)

    registered = registry.register_record(decision_id, record_hash, model_hash, sender=writer)
    event, = registered.decode_logs(registry.RecordRegistered)
    assert (event.decision_id, event.record_hash, event.model_version_hash, event.writer) == (
        decision_id, record_hash, model_hash, writer.address,
    )
    original = tuple(registry.get_record(decision_id))
    assert original == (record_hash, model_hash, True)
    assert registry.verify_record_hash(decision_id, record_hash)
    assert not registry.verify_record_hash(decision_id, model_hash)
    with ape.reverts("duplicate id"):
        registry.register_record(decision_id, model_hash, record_hash, sender=writer)

    with ape.reverts("admin only"):
        registry.revoke_writer(writer.address, sender=other)
    revoked = registry.revoke_writer(writer.address, sender=admin)
    event, = revoked.decode_logs(registry.WriterUpdated)
    assert event.writer == writer.address and event.allowed == 0
    registry.revoke_writer(writer.address, sender=admin)
    assert not registry.writers(writer.address)
    with ape.reverts("writer only"):
        registry.register_record(model_hash, record_hash, model_hash, sender=writer)
    assert tuple(registry.get_record(decision_id)) == original
    assert not registry.get_record(model_hash)[2]
    assert len(list(registry.RecordRegistered.range(chain.blocks.height + 1))) == 1


def test_ape_and_web3_deployments_produce_the_same_audit_result(registry, project, accounts, chain):
    w3 = chain.provider.web3
    admin = accounts[0].address
    compiled = compile_registry(Path(__file__).resolve().parents[1] / "contracts/DecisionRegistry.vy")
    ape_type = project.DecisionRegistry.contract_type
    assert list(ape_type.abi) == list(ContractType(abi=compiled["abi"]).abi)

    ape_registry = w3.eth.contract(address=registry.address, abi=compiled["abi"])
    web3_registry = deploy(w3, compiled, admin)
    assert w3.eth.get_code(ape_registry.address) == w3.eth.get_code(web3_registry.address)

    record, raw = create_record(
        "taiwan_uci350",
        {"risk_probability": 0.5, "model_version": "parity-v1", "model_artifact_sha256": "a" * 64},
        {"method": "synthetic", "output_space": "probability", "base_value": 0.4,
         "model_output": 0.5, "feature_contributions": [{"feature": "demo", "value": 0.1}]},
    )
    decision_id = record["decision_id"]
    events, outcomes = [], []
    for deployment in (ape_registry, web3_registry):
        with closing(connect(Path(":memory:"))) as db:
            save(db, record, raw)
            tx = submit_saved(db, deployment, w3, decision_id, admin, expected_chain_id=31337)
            receipt = w3.eth.wait_for_transaction_receipt(tx)
            event, = deployment.events.RecordRegistered().process_receipt(receipt)
            events.append(dict(event.args))
            outcomes.append(inspect_decision(db, deployment, w3, decision_id))

    assert events[0] == events[1]
    assert all(result.status == "VERIFIED" for result in outcomes)
    assert outcomes[0].on_chain_commitments == outcomes[1].on_chain_commitments


@pytest.mark.parametrize("operation", ["grant_writer", "revoke_writer"])
def test_generated_writer_changes(registry, accounts, operation):
    rng = random.Random(SEED)
    admin, other = accounts[:2]
    targets = [ZERO_ADDRESS, *(account.address for account in accounts[:6])]
    expected = {target: target == admin.address for target in targets}
    method = getattr(registry, operation)
    for case in range(CASES):
        target, sender = rng.choice(targets), rng.choice([admin, other])
        reason = None
        if sender != admin:
            reason = "admin only"
        elif operation == "grant_writer" and target == ZERO_ADDRESS:
            reason = "zero writer"
        try:
            if reason:
                with ape.reverts(reason):
                    method(target, sender=sender)
            else:
                method(target, sender=sender)
                expected[target] = operation == "grant_writer"
            assert registry.writers(target) == expected[target]
        except Exception as error:
            raise AssertionError(f"{operation}: seed={SEED}, case={case}, target={target}, sender={sender.address}") from error
    print(f"{operation}: {CASES} generated cases, seed {SEED}")


def test_generated_registrations(registry, accounts):
    rng = random.Random(SEED)
    admin, writer, other = accounts[:3]
    registry.grant_writer(writer.address, sender=admin)
    saved = {}
    for case in range(CASES):
        sender = rng.choice([admin, writer, other])
        inputs = [rng.randbytes(32) for _ in range(3)]
        if saved and rng.randrange(4) == 0:
            inputs[0] = rng.choice(list(saved))
        if rng.randrange(4) == 0:
            inputs[rng.randrange(3)] = ZERO_WORD
        decision_id, record_hash, model_hash = inputs
        reason = next((message for failed, message in (
            (sender == other, "writer only"), (decision_id == ZERO_WORD, "zero id"),
            (record_hash == ZERO_WORD, "zero record hash"), (model_hash == ZERO_WORD, "zero model hash"),
            (decision_id in saved, "duplicate id"),
        ) if failed), None)
        try:
            if reason:
                with ape.reverts(reason):
                    registry.register_record(*inputs, sender=sender)
            else:
                registry.register_record(*inputs, sender=sender)
                saved[decision_id] = (record_hash, model_hash, True)
            assert tuple(registry.get_record(decision_id)) == saved.get(decision_id, (ZERO_WORD, ZERO_WORD, False))
        except Exception as error:
            raise AssertionError(f"register_record: seed={SEED}, case={case}, sender={sender.address}, "
                                 f"inputs={[value.hex() for value in inputs]}") from error
    print(f"register_record: {CASES} generated cases, seed {SEED}")
