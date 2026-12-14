"""Vyper v2 (PreCommittedDecisionRegistry) deployment, transaction signing, and verification."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlsplit

from hexbytes import HexBytes
from requests.exceptions import RequestException
from web3 import Web3
from web3.exceptions import BlockNotFound, TransactionNotFound, Web3Exception

from credit_audit.precommit import merkle_leaf, verify_merkle_proof

RPC_ERRORS = (Web3Exception, RequestException, OSError)
DEFAULT_RPC = "http://127.0.0.1:8545"
ANVIL_CHAIN_ID = 31337
SEPOLIA_CHAIN_ID = 11155111
V2_CONTRACT_PATH = Path(__file__).resolve().parents[2] / "contracts" / "PreCommittedDecisionRegistry.vy"


@dataclass(frozen=True)
class VerificationV2:
    status: str
    reason: str
    mode: str = "SINGLE"
    tx_hash: str | None = None
    block_number: int | None = None
    gas_used: int | None = None
    confirmations: int | None = None
    local_commitments: dict[str, str] | None = None
    on_chain_commitments: dict[str, str] | None = None


def bytes32_from_hex(value: str, label: str = "hex32") -> bytes:
    cleaned = value.removeprefix("0x")
    if not re.fullmatch(r"[0-9a-f]{64}", cleaned):
        raise ValueError(f"{label} must be 64 lowercase hex characters")
    return bytes.fromhex(cleaned)


def decision_bytes(decision_id: str) -> bytes:
    return bytes32_from_hex(decision_id, "Decision ID")


def connect_anvil(rpc_url: str) -> Web3:
    url = urlsplit(rpc_url)
    if (
        url.scheme != "http"
        or url.hostname not in {"127.0.0.1", "localhost", "::1"}
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.path not in {"", "/"}
    ):
        raise ValueError("Use a local HTTP Anvil endpoint without credentials")
    w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 5}))
    if w3.eth.chain_id != ANVIL_CHAIN_ID or "anvil" not in w3.client_version.lower():
        raise ValueError("Expected a local Anvil node on chain 31337")
    return w3


def connect_sepolia(rpc_url: str) -> Web3:
    url = urlsplit(rpc_url)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.fragment:
        raise ValueError("Use an HTTPS Sepolia endpoint")
    w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 12}))
    if w3.eth.chain_id != SEPOLIA_CHAIN_ID:
        raise ValueError("Expected Ethereum Sepolia chain 11155111")
    return w3


def connect_rpc(rpc_url: str) -> Web3:
    if rpc_url.startswith("https://"):
        return connect_sepolia(rpc_url)
    return connect_anvil(rpc_url)


def compile_registry(path: Path = V2_CONTRACT_PATH) -> dict[str, Any]:
    from vyper import compile_code

    source = path.read_text(encoding="utf-8")
    return compile_code(source, output_formats=["abi", "bytecode", "bytecode_runtime"])


compile_v2_registry = compile_registry


def _send_tx(w3: Web3, tx_builder, *, sender: str | None = None, private_key: str | None = None, timeout: int = 120):
    if private_key:
        account = w3.eth.account.from_key(private_key)
        from_addr = account.address
        nonce = w3.eth.get_transaction_count(from_addr, "pending")
        gas_est = tx_builder.estimate_gas({"from": from_addr})
        gas_limit = max(int(gas_est * 1.25), gas_est + 10_000)
        latest_block = w3.eth.get_block("latest")
        base_fee = latest_block.get("baseFeePerGas")
        tx_params: dict[str, Any] = {
            "from": from_addr,
            "nonce": nonce,
            "gas": gas_limit,
            "chainId": w3.eth.chain_id,
        }
        if base_fee is not None:
            priority_fee = w3.to_wei(1, "gwei")
            tx_params["maxPriorityFeePerGas"] = priority_fee
            tx_params["maxFeePerGas"] = int(base_fee * 2 + priority_fee)
        else:
            tx_params["gasPrice"] = w3.eth.gas_price
        tx_dict = tx_builder.build_transaction(tx_params)
        signed = w3.eth.account.sign_transaction(tx_dict, private_key=private_key)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    else:
        if not sender:
            sender = w3.eth.accounts[0]
        tx_hash = tx_builder.transact({"from": sender})
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout)
    if receipt.status != 1:
        raise RuntimeError(f"Transaction reverted: {w3.to_hex(tx_hash)}")
    return w3.to_hex(tx_hash), receipt


def deploy(w3: Web3, compiled: dict[str, Any], sender: str | None = None, *, private_key: str | None = None):
    factory = w3.eth.contract(abi=compiled["abi"], bytecode=compiled["bytecode"])
    _, receipt = _send_tx(w3, factory.constructor(), sender=sender, private_key=private_key)
    return w3.eth.contract(address=receipt.contractAddress, abi=compiled["abi"])


def deploy_v2(
    w3: Web3,
    compiled: dict[str, Any],
    *,
    sender: str | None = None,
    private_key: str | None = None,
) -> tuple[Any, dict[str, Any]]:
    factory = w3.eth.contract(abi=compiled["abi"], bytecode=compiled["bytecode"])
    tx_hash, receipt = _send_tx(w3, factory.constructor(), sender=sender, private_key=private_key)
    address = Web3.to_checksum_address(receipt.contractAddress)
    runtime_code = w3.eth.get_code(address, block_identifier=receipt.blockNumber)
    if not runtime_code and compiled.get("bytecode_runtime"):
        runtime_code = bytes.fromhex(compiled["bytecode_runtime"].removeprefix("0x"))
    manifest = {
        "contract_name": "PreCommittedDecisionRegistry",
        "vyper_version": "0.4.3",
        "contract_address": address,
        "chain_id": w3.eth.chain_id,
        "min_confirmations": 1,
        "runtime_bytecode_sha256": sha256(runtime_code).hexdigest(),
        "deploy_tx_hash": tx_hash,
        "deploy_block_number": int(receipt.blockNumber),
        "deploy_gas_used": int(receipt.gasUsed),
        "abi": compiled["abi"],
    }
    return w3.eth.contract(address=address, abi=compiled["abi"]), manifest


def load_v2_registry(w3: Web3, manifest: dict[str, Any]):
    address = Web3.to_checksum_address(manifest["contract_address"])
    bytecode = w3.eth.get_code(address)
    if (
        w3.eth.chain_id != int(manifest["chain_id"])
        or not bytecode
        or sha256(bytecode).hexdigest() != manifest["runtime_bytecode_sha256"]
    ):
        raise ValueError("The deployment manifest does not match the configured network.")
    return w3.eth.contract(address=address, abi=manifest["abi"])


def grant_writer(registry, w3: Web3, writer: str, *, sender: str | None = None, private_key: str | None = None):
    return _send_tx(
        w3,
        registry.functions.grant_writer(Web3.to_checksum_address(writer)),
        sender=sender,
        private_key=private_key,
    )


def revoke_writer(registry, w3: Web3, writer: str, *, sender: str | None = None, private_key: str | None = None):
    return _send_tx(
        w3,
        registry.functions.revoke_writer(Web3.to_checksum_address(writer)),
        sender=sender,
        private_key=private_key,
    )


def register_config_on_chain(
    registry,
    w3: Web3,
    config_id: bytes,
    config_hash: bytes,
    *,
    sender: str | None = None,
    private_key: str | None = None,
):
    return _send_tx(
        w3,
        registry.functions.register_config(config_id, config_hash),
        sender=sender,
        private_key=private_key,
    )


def register_record_on_chain(
    registry,
    w3: Web3,
    decision_id: bytes,
    record_hash: bytes,
    config_id: bytes,
    *,
    sender: str | None = None,
    private_key: str | None = None,
):
    return _send_tx(
        w3,
        registry.functions.register_record(decision_id, record_hash, config_id),
        sender=sender,
        private_key=private_key,
    )


def register_batch_on_chain(
    registry,
    w3: Web3,
    batch_id: bytes,
    merkle_root: bytes,
    batch_size: int,
    config_id: bytes,
    *,
    sender: str | None = None,
    private_key: str | None = None,
):
    return _send_tx(
        w3,
        registry.functions.register_batch(batch_id, merkle_root, int(batch_size), config_id),
        sender=sender,
        private_key=private_key,
    )


def _fetch_tx_receipt_meta(w3: Web3, tx_hash: str | None, min_confirmations: int = 1) -> tuple[int | None, int | None, int | None, str | None]:
    if not tx_hash:
        return None, None, None, None
    try:
        tx_id = HexBytes(tx_hash)
        receipt = w3.eth.get_transaction_receipt(tx_id)
        if receipt.status != 1:
            return int(receipt.blockNumber), int(receipt.gasUsed), 0, "TRANSACTION_FAILED"
        block = w3.eth.get_block(receipt.blockNumber)
        if block.hash != receipt.blockHash:
            return int(receipt.blockNumber), int(receipt.gasUsed), 0, "PENDING"
        confirmations = max(0, int(w3.eth.block_number) - int(receipt.blockNumber) + 1)
        if confirmations < min_confirmations:
            return int(receipt.blockNumber), int(receipt.gasUsed), confirmations, "PENDING"
        return int(receipt.blockNumber), int(receipt.gasUsed), confirmations, None
    except (TransactionNotFound, BlockNotFound):
        return None, None, None, "PENDING"


def verify_single_record_v2(
    registry,
    w3: Web3,
    *,
    decision_id: str,
    record_hash_hex: str,
    config_id: str,
    expected_config_hash_hex: str | None = None,
    tx_hash: str | None = None,
    min_confirmations: int = 1,
) -> VerificationV2:
    try:
        did_bytes = bytes32_from_hex(decision_id, "decision_id")
        rh_bytes = bytes32_from_hex(record_hash_hex, "record_hash")
        cid_bytes = bytes32_from_hex(config_id, "config_id")
    except ValueError as exc:
        return VerificationV2("MISMATCH", str(exc), mode="SINGLE", tx_hash=tx_hash)

    try:
        on_chain_cfg_hash, cfg_exists = registry.functions.get_config(cid_bytes).call()
        on_chain_rh, on_chain_cid, rec_exists = registry.functions.get_record(did_bytes).call()
    except RPC_ERRORS:
        return VerificationV2("UNAVAILABLE", "Cannot reach RPC node", mode="SINGLE", tx_hash=tx_hash)

    local_map = {
        "decision_id": decision_id,
        "record_hash": record_hash_hex,
        "config_id": config_id,
    }
    if expected_config_hash_hex:
        local_map["config_hash"] = expected_config_hash_hex

    if not cfg_exists or not rec_exists:
        return VerificationV2(
            "NOT_FOUND",
            "Decision or config commitment is missing on chain",
            mode="SINGLE",
            tx_hash=tx_hash,
            local_commitments=local_map,
        )

    on_chain_map = {
        "decision_id": decision_id,
        "record_hash": bytes(on_chain_rh).hex(),
        "config_id": bytes(on_chain_cid).hex(),
        "config_hash": bytes(on_chain_cfg_hash).hex(),
    }

    if expected_config_hash_hex and bytes(on_chain_cfg_hash).hex() != expected_config_hash_hex:
        return VerificationV2(
            "MISMATCH",
            "Pre-committed config_hash on chain disagrees with expected config_hash",
            mode="SINGLE",
            tx_hash=tx_hash,
            local_commitments=local_map,
            on_chain_commitments=on_chain_map,
        )

    verified = bool(registry.functions.verify_record(did_bytes, rh_bytes, cid_bytes).call())
    block_no, gas_used, confirmations, tx_state = _fetch_tx_receipt_meta(w3, tx_hash, min_confirmations=min_confirmations)
    if tx_state in {"TRANSACTION_FAILED", "PENDING"}:
        return VerificationV2(
            tx_state,
            "Transaction is pending confirmation or failed",
            mode="SINGLE",
            tx_hash=tx_hash,
            block_number=block_no,
            gas_used=gas_used,
            confirmations=confirmations,
            local_commitments=local_map,
            on_chain_commitments=on_chain_map,
        )

    if not verified:
        return VerificationV2(
            "MISMATCH",
            "Record hash or config_id does not match on-chain commitment",
            mode="SINGLE",
            tx_hash=tx_hash,
            block_number=block_no,
            gas_used=gas_used,
            confirmations=confirmations,
            local_commitments=local_map,
            on_chain_commitments=on_chain_map,
        )

    return VerificationV2(
        "VERIFIED",
        "Record hash and pre-committed config match on-chain commitments",
        mode="SINGLE",
        tx_hash=tx_hash,
        block_number=block_no,
        gas_used=gas_used,
        confirmations=confirmations,
        local_commitments=local_map,
        on_chain_commitments=on_chain_map,
    )


def verify_batched_record_v2(
    registry,
    w3: Web3,
    *,
    decision_id: str,
    record_hash_hex: str,
    config_id: str,
    batch_id: str,
    merkle_proof: list[list[str]] | list[tuple[bytes, str]],
    expected_config_hash_hex: str | None = None,
    tx_hash: str | None = None,
    min_confirmations: int = 1,
) -> VerificationV2:
    try:
        did_bytes = bytes32_from_hex(decision_id, "decision_id")
        rh_bytes = bytes32_from_hex(record_hash_hex, "record_hash")
        cid_bytes = bytes32_from_hex(config_id, "config_id")
        bid_bytes = bytes32_from_hex(batch_id, "batch_id")
        parsed_proof: list[tuple[bytes, str]] = [
            (bytes32_from_hex(item[0], "proof_sibling") if isinstance(item[0], str) else bytes(item[0]), str(item[1]))
            for item in merkle_proof
        ]
    except (ValueError, TypeError, IndexError) as exc:
        return VerificationV2("MISMATCH", f"Invalid Merkle proof payload: {exc}", mode="BATCHED", tx_hash=tx_hash)

    try:
        on_chain_cfg_hash, cfg_exists = registry.functions.get_config(cid_bytes).call()
        on_chain_root, batch_size, on_chain_batch_cid, batch_exists = registry.functions.get_batch(bid_bytes).call()
    except RPC_ERRORS:
        return VerificationV2("UNAVAILABLE", "Cannot reach RPC node", mode="BATCHED", tx_hash=tx_hash)

    local_map = {
        "decision_id": decision_id,
        "record_hash": record_hash_hex,
        "config_id": config_id,
        "batch_id": batch_id,
    }
    if expected_config_hash_hex:
        local_map["config_hash"] = expected_config_hash_hex

    if not cfg_exists or not batch_exists:
        return VerificationV2(
            "NOT_FOUND",
            "Config or Merkle batch commitment is missing on chain",
            mode="BATCHED",
            tx_hash=tx_hash,
            local_commitments=local_map,
        )

    on_chain_map = {
        "batch_id": batch_id,
        "batch_size": str(batch_size),
        "config_id": bytes(on_chain_batch_cid).hex(),
        "config_hash": bytes(on_chain_cfg_hash).hex(),
        "merkle_root": bytes(on_chain_root).hex(),
    }

    if expected_config_hash_hex and bytes(on_chain_cfg_hash).hex() != expected_config_hash_hex:
        return VerificationV2(
            "MISMATCH",
            "Pre-committed config_hash on chain disagrees with expected config_hash",
            mode="BATCHED",
            tx_hash=tx_hash,
            local_commitments=local_map,
            on_chain_commitments=on_chain_map,
        )

    if bytes(on_chain_batch_cid) != cid_bytes:
        return VerificationV2(
            "MISMATCH",
            "Batch config_id on chain disagrees with record config_id",
            mode="BATCHED",
            tx_hash=tx_hash,
            local_commitments=local_map,
            on_chain_commitments=on_chain_map,
        )

    leaf = merkle_leaf(did_bytes, rh_bytes, bytes(on_chain_cfg_hash))
    proof_valid = verify_merkle_proof(leaf, parsed_proof, bytes(on_chain_root))
    on_chain_root_ok = bool(registry.functions.verify_batch_root(bid_bytes, bytes(on_chain_root), cid_bytes).call())

    block_no, gas_used, confirmations, tx_state = _fetch_tx_receipt_meta(w3, tx_hash, min_confirmations=min_confirmations)
    if tx_state in {"TRANSACTION_FAILED", "PENDING"}:
        return VerificationV2(
            tx_state,
            "Batch transaction is pending confirmation or failed",
            mode="BATCHED",
            tx_hash=tx_hash,
            block_number=block_no,
            gas_used=gas_used,
            confirmations=confirmations,
            local_commitments=local_map,
            on_chain_commitments=on_chain_map,
        )

    if not (proof_valid and on_chain_root_ok):
        return VerificationV2(
            "MISMATCH",
            "Merkle inclusion proof does not match the on-chain batch root",
            mode="BATCHED",
            tx_hash=tx_hash,
            block_number=block_no,
            gas_used=gas_used,
            confirmations=confirmations,
            local_commitments=local_map,
            on_chain_commitments=on_chain_map,
        )

    return VerificationV2(
        "VERIFIED",
        f"Merkle proof verified against on-chain batch root (N={batch_size}) and pre-committed config",
        mode="BATCHED",
        tx_hash=tx_hash,
        block_number=block_no,
        gas_used=gas_used,
        confirmations=confirmations,
        local_commitments=local_map,
        on_chain_commitments=on_chain_map,
    )
