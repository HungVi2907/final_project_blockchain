"""Unit tests for PreCommittedDecisionRegistry.vy compilation, pre-commitment hashing, and Merkle proofs."""
from hashlib import sha256
from pathlib import Path

from credit_audit.chain import compile_registry
from credit_audit.precommit import (
    build_merkle_tree,
    merkle_leaf,
    merkle_proof,
    precommit_config_hash,
    verify_merkle_proof,
)

CONTRACT = Path(__file__).resolve().parents[1] / "contracts" / "PreCommittedDecisionRegistry.vy"


def _h(label: str) -> str:
    return sha256(label.encode("utf-8")).hexdigest()


def _b(label: str) -> bytes:
    return sha256(label.encode("utf-8")).digest()


def test_precommitted_contract_compiles_with_expected_abi():
    compiled = compile_registry(CONTRACT)
    abi, bytecode = compiled["abi"], compiled["bytecode"]
    fn_names = {entry["name"] for entry in abi if entry.get("type") == "function"}
    assert {
        "grant_writer",
        "revoke_writer",
        "register_config",
        "register_record",
        "register_batch",
        "get_config",
        "get_record",
        "get_batch",
        "verify_record",
        "verify_batch_root",
    }.issubset(fn_names)
    assert bytecode.startswith("0x") and len(bytecode) > 100


def test_precommit_config_hash_determinism_and_sensitivity():
    base_args = dict(
        config_sha256=_h("config"),
        model_sha256=_h("model"),
        background_sha256=_h("background"),
        explainer_id="interventional_treeshap_raw",
        shap_seed=2338,
        top_k=4,
    )
    digest = precommit_config_hash(**base_args)
    assert len(digest) == 32
    assert digest == precommit_config_hash(**base_args)

    # Changing any single component must alter the commitment digest
    assert precommit_config_hash(**{**base_args, "background_sha256": _h("background_biased")}) != digest
    assert precommit_config_hash(**{**base_args, "model_sha256": _h("model_alt")}) != digest
    assert precommit_config_hash(**{**base_args, "shap_seed": 2339}) != digest
    assert precommit_config_hash(**{**base_args, "top_k": 5}) != digest
    assert precommit_config_hash(**{**base_args, "explainer_id": "linear_interventional_shap"}) != digest


def test_merkle_tree_and_proofs_across_batch_sizes():
    cfg = _b("cfg_v1")
    for size in (1, 2, 3, 16, 128, 1024):
        leaves = [merkle_leaf(_b(f"id:{i}"), _b(f"rec:{i}"), cfg) for i in range(size)]
        root, levels = build_merkle_tree(leaves)
        assert len(root) == 32

        check_indices = [0, size - 1, size // 2] if size > 1 else [0]
        for idx in check_indices:
            proof = merkle_proof(levels, idx)
            assert verify_merkle_proof(leaves[idx], proof, root)

            # Tampered leaf, sibling, or config hash must fail verification
            tampered_leaf = merkle_leaf(_b(f"id:{idx}"), _b(f"tampered:{idx}"), cfg)
            assert not verify_merkle_proof(tampered_leaf, proof, root)
            wrong_cfg_leaf = merkle_leaf(_b(f"id:{idx}"), _b(f"rec:{idx}"), _b("cfg_other"))
            assert not verify_merkle_proof(wrong_cfg_leaf, proof, root)
            if proof:
                sib0, side0 = proof[0]
                flipped_sib = bytes([sib0[0] ^ 0x01]) + sib0[1:]
                assert not verify_merkle_proof(leaves[idx], [(flipped_sib, side0), *proof[1:]], root)
