"""On-chain pre-commitment hashing and domain-separated SHA-256 Merkle tree helpers."""
from __future__ import annotations

from hashlib import sha256
import json
import re

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def _check_bytes32(val: bytes, label: str) -> bytes:
    if not isinstance(val, (bytes, bytearray)) or len(val) != 32:
        raise ValueError(f"{label} must be exactly 32 bytes")
    return bytes(val)


def _check_hex64(val: str, label: str) -> str:
    if not isinstance(val, str) or not HEX64_RE.fullmatch(val):
        raise ValueError(f"{label} must be 64 lowercase hex characters")
    return val


def precommit_config_hash(
    config_sha256: str,
    model_sha256: str,
    background_sha256: str,
    explainer_id: str,
    shap_seed: int,
    top_k: int,
) -> bytes:
    """Compute canonical 32-byte SHA-256 pre-commitment digest for an explanation configuration."""
    payload = {
        "background_sha256": _check_hex64(background_sha256, "background_sha256"),
        "config_sha256": _check_hex64(config_sha256, "config_sha256"),
        "explainer_id": str(explainer_id),
        "model_sha256": _check_hex64(model_sha256, "model_sha256"),
        "shap_seed": int(shap_seed),
        "top_k": int(top_k),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return sha256(encoded).digest()


def merkle_leaf(decision_id_bytes: bytes, record_hash: bytes, config_hash: bytes) -> bytes:
    """Compute domain-separated (0x00) leaf digest binding decision ID, record hash, and config hash."""
    d_id = _check_bytes32(decision_id_bytes, "decision_id_bytes")
    r_h = _check_bytes32(record_hash, "record_hash")
    c_h = _check_bytes32(config_hash, "config_hash")
    return sha256(b"\x00" + d_id + r_h + c_h).digest()


def merkle_node(left: bytes, right: bytes) -> bytes:
    """Compute domain-separated (0x01) internal node digest."""
    return sha256(b"\x01" + _check_bytes32(left, "left") + _check_bytes32(right, "right")).digest()


def build_merkle_tree(leaves: list[bytes]) -> tuple[bytes, list[list[bytes]]]:
    """Build a binary SHA-256 Merkle tree from non-empty 32-byte leaves.

    Odd-length layers duplicate the final node per standard Merkle convention.
    Returns (root_bytes, levels) where levels[0] is the leaf layer and levels[-1] is [root].
    """
    if not leaves:
        raise ValueError("Cannot build Merkle tree from empty leaves")
    current = [_check_bytes32(leaf, f"leaf[{i}]") for i, leaf in enumerate(leaves)]
    levels: list[list[bytes]] = [current]
    while len(current) > 1:
        padded = current if len(current) % 2 == 0 else current + [current[-1]]
        nxt = [merkle_node(padded[i], padded[i + 1]) for i in range(0, len(padded), 2)]
        levels.append(nxt)
        current = nxt
    return current[0], levels


def merkle_proof(levels: list[list[bytes]], index: int) -> list[tuple[bytes, str]]:
    """Return inclusion proof as [(sibling_bytes, sibling_side)] where sibling_side is 'L' or 'R'."""
    if not levels or index < 0 or index >= len(levels[0]):
        raise IndexError("Leaf index out of range")
    proof: list[tuple[bytes, str]] = []
    idx = index
    for level in levels[:-1]:
        padded = level if len(level) % 2 == 0 else level + [level[-1]]
        if idx % 2 == 0:
            proof.append((padded[idx + 1], "R"))
        else:
            proof.append((padded[idx - 1], "L"))
        idx //= 2
    return proof


def verify_merkle_proof(leaf: bytes, proof: list[tuple[bytes, str]], expected_root: bytes) -> bool:
    """Verify a Merkle inclusion proof against expected_root."""
    acc = _check_bytes32(leaf, "leaf")
    target = _check_bytes32(expected_root, "expected_root")
    for sibling, side in proof:
        sib = _check_bytes32(sibling, "sibling")
        if side == "R":
            acc = merkle_node(acc, sib)
        elif side == "L":
            acc = merkle_node(sib, acc)
        else:
            raise ValueError(f"Invalid sibling side: {side!r}")
    return acc == target
