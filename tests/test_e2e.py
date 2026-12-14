from hashlib import sha256
import secrets

from credit_audit.chain import (
    bytes32_from_hex,
    register_batch_on_chain,
    register_config_on_chain,
    register_record_on_chain,
    verify_batched_record_v2,
    verify_single_record_v2,
)
from credit_audit.precommit import build_merkle_tree, merkle_leaf, merkle_proof
from credit_audit.records import canonical_serialize, create_record
from credit_audit.storage import AuditStore


def _make_sample_record(prob: float = 0.72):
    return create_record(
        "fico_heloc_iclr2025",
        {"risk_probability": prob, "model_version": "xgb-v2-test", "model_artifact_sha256": "a" * 64},
        {
            "method": "xgboost_native_treeshap_tree_path_dependent",
            "output_space": "raw",
            "base_value": 0.4,
            "model_output": prob,
            "feature_contributions": [{"feature": f"f_{i}", "value": (prob - 0.4) if i == 0 else 0.0} for i in range(43)],
        },
    )


def test_v2_single_record_end_to_end(tmp_path, anvil, registry):
    w3, _ = anvil
    admin = w3.eth.accounts[0]
    store = AuditStore(tmp_path / "audit_v2.sqlite3")

    cfg_id = "11" * 32
    cfg_hash = "22" * 32
    register_config_on_chain(registry, w3, bytes32_from_hex(cfg_id), bytes32_from_hex(cfg_hash), sender=admin)
    store.save_config(
        config_id=cfg_id,
        config_hash=cfg_hash,
        config_sha256="33" * 32,
        model_sha256="a" * 64,
        background_sha256="44" * 32,
        explainer_id="xgboost_native_treeshap_tree_path_dependent",
        shap_seed=2338,
        top_k=4,
        model_version="xgb-v2-test",
        chain_id=31337,
        status="CONFIRMED",
    )

    record, raw = _make_sample_record(0.72)
    rec_hash = store.save_decision(record, raw, config_id=cfg_id, anchor_mode="SINGLE")
    tx_hash, receipt = register_record_on_chain(
        registry,
        w3,
        bytes32_from_hex(record["decision_id"]),
        bytes32_from_hex(rec_hash),
        bytes32_from_hex(cfg_id),
        sender=admin,
    )
    store.mark_decision_anchored(
        record["decision_id"], tx_hash=tx_hash, chain_id=31337, block_number=int(receipt.blockNumber)
    )

    ok = verify_single_record_v2(
        registry,
        w3,
        decision_id=record["decision_id"],
        record_hash_hex=rec_hash,
        config_id=cfg_id,
        expected_config_hash_hex=cfg_hash,
        tx_hash=tx_hash,
    )
    assert ok.status == "VERIFIED"

    tampered = canonical_serialize(record | {"risk_probability": "0.10000000"})
    tampered_hash = sha256(tampered).hexdigest()
    bad = verify_single_record_v2(
        registry,
        w3,
        decision_id=record["decision_id"],
        record_hash_hex=tampered_hash,
        config_id=cfg_id,
        expected_config_hash_hex=cfg_hash,
        tx_hash=tx_hash,
    )
    assert bad.status == "MISMATCH"

    missing = verify_single_record_v2(
        registry,
        w3,
        decision_id="f" * 64,
        record_hash_hex=rec_hash,
        config_id=cfg_id,
    )
    assert missing.status == "NOT_FOUND"


def test_v2_merkle_batch_end_to_end(tmp_path, anvil, registry):
    w3, _ = anvil
    admin = w3.eth.accounts[0]
    store = AuditStore(tmp_path / "batch_v2.sqlite3")

    cfg_id = "aa" * 32
    cfg_hash = "bb" * 32
    register_config_on_chain(registry, w3, bytes32_from_hex(cfg_id), bytes32_from_hex(cfg_hash), sender=admin)
    store.save_config(
        config_id=cfg_id,
        config_hash=cfg_hash,
        config_sha256="cc" * 32,
        model_sha256="a" * 64,
        background_sha256="dd" * 32,
        explainer_id="xgboost_native_treeshap_tree_path_dependent",
        shap_seed=2338,
        top_k=4,
        model_version="xgb-v2-test",
        chain_id=31337,
        status="CONFIRMED",
    )

    docs = []
    for p in (0.61, 0.72, 0.83):
        rec, raw = _make_sample_record(p)
        rh = store.save_decision(rec, raw, config_id=cfg_id, anchor_mode="BATCH_PENDING")
        docs.append((rec, raw, rh))

    leaves = [
        merkle_leaf(bytes32_from_hex(rec["decision_id"]), bytes32_from_hex(rh), bytes32_from_hex(cfg_hash))
        for rec, _, rh in docs
    ]
    root, levels = build_merkle_tree(leaves)
    proofs_map = {
        rec["decision_id"]: [[sib.hex(), side] for sib, side in merkle_proof(levels, idx)]
        for idx, (rec, _, _) in enumerate(docs)
    }

    batch_id = secrets.token_hex(32)
    tx_hash, receipt = register_batch_on_chain(
        registry, w3, bytes32_from_hex(batch_id), root, len(docs), bytes32_from_hex(cfg_id), sender=admin
    )
    store.save_batch_and_proofs(
        batch_id=batch_id,
        config_id=cfg_id,
        merkle_root=root.hex(),
        decision_proofs=proofs_map,
        tx_hash=tx_hash,
        chain_id=31337,
        block_number=int(receipt.blockNumber),
    )

    rec0, _, rh0 = docs[0]
    saved0 = store.get_decision(rec0["decision_id"])
    assert saved0["anchor_mode"] == "BATCHED"
    assert saved0["batch_id"] == batch_id

    ok = verify_batched_record_v2(
        registry,
        w3,
        decision_id=rec0["decision_id"],
        record_hash_hex=rh0,
        config_id=cfg_id,
        batch_id=batch_id,
        merkle_proof=saved0["merkle_proof"],
        expected_config_hash_hex=cfg_hash,
        tx_hash=tx_hash,
    )
    assert ok.status == "VERIFIED"

    tampered = canonical_serialize(rec0 | {"risk_probability": "0.15000000"})
    bad = verify_batched_record_v2(
        registry,
        w3,
        decision_id=rec0["decision_id"],
        record_hash_hex=sha256(tampered).hexdigest(),
        config_id=cfg_id,
        batch_id=batch_id,
        merkle_proof=saved0["merkle_proof"],
        expected_config_hash_hex=cfg_hash,
        tx_hash=tx_hash,
    )
    assert bad.status == "MISMATCH"
