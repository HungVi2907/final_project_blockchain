"""Task C3 (E6) — Measure EVM gas across Cancun and Amsterdam (Glamsterdam / EIP-8037)
hardforks on local WSL Anvil v1.9.0 for:
  1. Legacy `contracts/DecisionRegistry.vy` (`register_record`, `grant_writer`, `revoke_writer`)
     — directly reconciling 93,507 gas (Cancun) vs. 351,367 gas (Sepolia).
  2. New `contracts/PreCommittedDecisionRegistry.vy`:
     - `register_config` (one-time per batch/epoch)
     - `register_record` (single decision write)
     - `register_batch` for batch sizes {1, 16, 128, 1024} using real Merkle roots.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import socket
from statistics import median
import subprocess
import sys
from time import monotonic, sleep

from hexbytes import HexBytes
from web3 import Web3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from credit_audit.chain import compile_registry, deploy
from credit_audit.precommit import build_merkle_tree, merkle_leaf

RESULTS_DIR = ROOT / "results"
LEGACY_CONTRACT = ROOT / "contracts" / "DecisionRegistry.vy"
PRECOMMIT_CONTRACT = ROOT / "contracts" / "PreCommittedDecisionRegistry.vy"
HARDFORKS = ("cancun", "amsterdam")
BATCH_SIZES = (1, 16, 128, 1024)
SAMPLES = 10
SEPOLIA_GAS_REF = {"register_record": 351367, "grant_writer": 129223, "revoke_writer": 25025}


def digest(label: str) -> bytes:
    return sha256(label.encode("utf-8")).digest()


def get_git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def free_port() -> int:
    with closing(socket.socket()) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_anvil_wsl(hardfork: str, port: int) -> subprocess.Popen:
    cmd = [
        "wsl.exe", "-d", "Ubuntu", "--",
        "timeout", "600s", "./artifacts/tools/anvil",
        "--host", "127.0.0.1",
        "--port", str(port),
        "--chain-id", "31337",
        "--hardfork", hardfork,
        "--silent",
    ]
    return subprocess.Popen(
        cmd,
        cwd=ROOT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def wait_for_rpc(rpc_url: str, proc: subprocess.Popen, timeout_s: float = 25.0) -> Web3:
    w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 3}))
    deadline = monotonic() + timeout_s
    while not w3.is_connected():
        if proc.poll() is not None or monotonic() > deadline:
            raise RuntimeError(f"Anvil failed to start on {rpc_url} (poll={proc.poll()})")
        sleep(0.1)
    return w3


def send_and_measure(w3: Web3, call, sender: str) -> tuple[int, int]:
    tx_hash = call.transact({"from": sender})
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
    if receipt.status != 1:
        raise RuntimeError(f"Transaction reverted: {w3.to_hex(tx_hash)}")
    tx = w3.eth.get_transaction(tx_hash)
    return int(receipt.gasUsed), len(HexBytes(tx.input))


def measure_hardfork(hardfork: str, legacy_compiled: dict | None, precommit_compiled: dict) -> list[dict]:
    port = free_port()
    rpc_url = f"http://127.0.0.1:{port}"
    proc = start_anvil_wsl(hardfork, port)
    try:
        w3 = wait_for_rpc(rpc_url, proc)
        admin = w3.eth.accounts[0]
        writer = w3.eth.accounts[1]
        legacy = deploy(w3, legacy_compiled, admin) if legacy_compiled is not None else None
        precommit = deploy(w3, precommit_compiled, admin)

        rows: list[dict] = []

        def record_sample(contract_name: str, op_name: str, batch_size: int, sample_idx: int, gas_used: int, calldata_bytes: int):
            rows.append({
                "hardfork": hardfork,
                "contract": contract_name,
                "operation": op_name,
                "batch_size": batch_size,
                "sample": sample_idx,
                "gas_used": gas_used,
                "calldata_bytes": calldata_bytes,
                "gas_per_decision": round(gas_used / float(batch_size), 4),
            })

        # 1. Legacy DecisionRegistry.vy: register_record, grant_writer, revoke_writer (if present)
        if legacy is not None:
            for idx in range(1, SAMPLES + 1):
                snap = w3.manager.request_blocking("evm_snapshot", [])
                try:
                    did = digest(f"leg_id:{hardfork}:{idx}")
                    rh = digest(f"leg_rec:{hardfork}:{idx}")
                    mh = digest(f"leg_mod:{hardfork}:{idx}")
                    gas, cbytes = send_and_measure(w3, legacy.functions.register_record(did, rh, mh), admin)
                    assert tuple(legacy.functions.get_record(did).call()) == (rh, mh, True)
                    record_sample("DecisionRegistry", "register_record", 1, idx, gas, cbytes)
                finally:
                    w3.manager.request_blocking("evm_revert", [snap])

            for idx in range(1, SAMPLES + 1):
                snap = w3.manager.request_blocking("evm_snapshot", [])
                try:
                    target_w = w3.eth.accounts[min(idx, 9)]
                    gas, cbytes = send_and_measure(w3, legacy.functions.grant_writer(target_w), admin)
                    assert legacy.functions.writers(target_w).call() is True
                    record_sample("DecisionRegistry", "grant_writer", 1, idx, gas, cbytes)

                    gas_rev, cbytes_rev = send_and_measure(w3, legacy.functions.revoke_writer(target_w), admin)
                    assert legacy.functions.writers(target_w).call() is False
                    record_sample("DecisionRegistry", "revoke_writer", 1, idx, gas_rev, cbytes_rev)
                finally:
                    w3.manager.request_blocking("evm_revert", [snap])

        # 2. New PreCommittedDecisionRegistry.vy: register_config, register_record, register_batch
        for idx in range(1, SAMPLES + 1):
            snap = w3.manager.request_blocking("evm_snapshot", [])
            try:
                cid = digest(f"cfg_id:{hardfork}:{idx}")
                ch = digest(f"cfg_hash:{hardfork}:{idx}")
                gas, cbytes = send_and_measure(w3, precommit.functions.register_config(cid, ch), admin)
                assert tuple(precommit.functions.get_config(cid).call()) == (ch, True)
                record_sample("PreCommittedDecisionRegistry", "register_config", 1, idx, gas, cbytes)
            finally:
                w3.manager.request_blocking("evm_revert", [snap])

        # Setup 1 persistent config for record & batch measurements
        base_cid = digest(f"base_cfg:{hardfork}")
        base_ch = digest(f"base_cfg_hash:{hardfork}")
        send_and_measure(w3, precommit.functions.register_config(base_cid, base_ch), admin)

        for idx in range(1, SAMPLES + 1):
            snap = w3.manager.request_blocking("evm_snapshot", [])
            try:
                did = digest(f"pc_id:{hardfork}:{idx}")
                rh = digest(f"pc_rec:{hardfork}:{idx}")
                gas, cbytes = send_and_measure(w3, precommit.functions.register_record(did, rh, base_cid), admin)
                assert precommit.functions.verify_record(did, rh, base_cid).call() is True
                record_sample("PreCommittedDecisionRegistry", "register_record", 1, idx, gas, cbytes)
            finally:
                w3.manager.request_blocking("evm_revert", [snap])

        # Prebuild Merkle roots for each batch size (once per batch size, fresh batch_id per sample)
        merkle_roots = {}
        for bsz in BATCH_SIZES:
            leaves = [merkle_leaf(digest(f"b{bsz}_d:{i}"), digest(f"b{bsz}_r:{i}"), base_ch) for i in range(bsz)]
            root, _ = build_merkle_tree(leaves)
            merkle_roots[bsz] = root

        for bsz in BATCH_SIZES:
            root = merkle_roots[bsz]
            for idx in range(1, SAMPLES + 1):
                snap = w3.manager.request_blocking("evm_snapshot", [])
                try:
                    bid = digest(f"batch:{hardfork}:{bsz}:{idx}")
                    gas, cbytes = send_and_measure(w3, precommit.functions.register_batch(bid, root, bsz, base_cid), admin)
                    assert precommit.functions.verify_batch_root(bid, root, base_cid).call() is True
                    record_sample("PreCommittedDecisionRegistry", f"register_batch_{bsz}", bsz, idx, gas, cbytes)
                finally:
                    w3.manager.request_blocking("evm_revert", [snap])

        return rows
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    legacy_compiled = compile_registry(LEGACY_CONTRACT) if LEGACY_CONTRACT.is_file() else None
    precommit_compiled = compile_registry(PRECOMMIT_CONTRACT)

    all_rows: list[dict] = []
    for hf in HARDFORKS:
        print(f"Measuring gas on WSL Anvil under --hardfork {hf}...", flush=True)
        hf_rows = measure_hardfork(hf, legacy_compiled, precommit_compiled)
        all_rows.extend(hf_rows)

    import pandas as pd
    df = pd.DataFrame(all_rows)
    df.to_csv(RESULTS_DIR / "e6_gas_cancun_vs_amsterdam.csv", index=False)

    # Aggregate median summary
    summary_rows = []
    # Lookup median register_config gas per hardfork for amortized-with-config calculation
    cfg_med = {}
    for hf in HARDFORKS:
        sub_c = df[(df["hardfork"] == hf) & (df["operation"] == "register_config")]
        cfg_med[hf] = float(sub_c["gas_used"].median())

    for (hf, contract, op, bsz), grp in df.groupby(["hardfork", "contract", "operation", "batch_size"], sort=False):
        med_gas = float(grp["gas_used"].median())
        med_per_dec = med_gas / float(bsz)
        with_cfg_per_dec = (med_gas + cfg_med[hf]) / float(bsz) if op.startswith("register_batch_") else None
        summary_rows.append({
            "hardfork": hf,
            "contract": contract,
            "operation": op,
            "batch_size": int(bsz),
            "samples": int(len(grp)),
            "calldata_bytes": int(grp["calldata_bytes"].median()),
            "median_gas": int(round(med_gas)),
            "min_gas": int(grp["gas_used"].min()),
            "max_gas": int(grp["gas_used"].max()),
            "median_gas_per_decision": round(med_per_dec, 2),
            "median_gas_per_decision_incl_config": round(with_cfg_per_dec, 2) if with_cfg_per_dec is not None else None,
            "fee_eth_at_1gwei_per_tx": round(med_gas * 1e-9, 9),
            "fee_eth_at_1gwei_per_decision": round(med_per_dec * 1e-9, 9),
        })

    # Reconcile legacy Cancun vs Amsterdam vs Sepolia (when legacy contract was measured)
    leg_cancun_rows = [r["median_gas"] for r in summary_rows if r["hardfork"] == "cancun" and r["contract"] == "DecisionRegistry" and r["operation"] == "register_record"]
    leg_amst_rows = [r["median_gas"] for r in summary_rows if r["hardfork"] == "amsterdam" and r["contract"] == "DecisionRegistry" and r["operation"] == "register_record"]
    leg_cancun = leg_cancun_rows[0] if leg_cancun_rows else None
    leg_amst = leg_amst_rows[0] if leg_amst_rows else None

    summary = {
        "experiment": "Task_C3_E6_Anvil_Gas_Cancun_vs_Amsterdam_and_Merkle_Batching",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": get_git_commit(),
        "anvil_version": "1.9.0 (WSL Ubuntu)",
        "vyper_version": "0.4.3",
        "sepolia_reference_gas": SEPOLIA_GAS_REF,
        "legacy_register_record_reconciliation": (
            {
                "anvil_cancun_median_gas": leg_cancun,
                "anvil_amsterdam_median_gas": leg_amst,
                "sepolia_t5_02_median_gas": SEPOLIA_GAS_REF["register_record"],
                "amsterdam_over_cancun_ratio": round(leg_amst / leg_cancun, 4),
                "sepolia_vs_amsterdam_diff_gas": SEPOLIA_GAS_REF["register_record"] - leg_amst,
            }
            if leg_cancun and leg_amst
            else None
        ),
        "summary_rows": summary_rows,
    }
    (RESULTS_DIR / "e6_gas_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print("\n--- E6 Gas Summary (Cancun vs. Amsterdam / EIP-8037) ---", flush=True)
    for r in summary_rows:
        print(
            f"  [{r['hardfork']:9s}] {r['contract']:28s} {r['operation']:18s} (N={r['batch_size']:4d}): "
            f"median={r['median_gas']:7d} gas | per_decision={r['median_gas_per_decision']:9.2f} gas",
            flush=True,
        )


if __name__ == "__main__":
    main()
