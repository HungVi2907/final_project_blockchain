"""Rebuild and audit one registered T6 HELOC trial on Anvil or Sepolia."""

import argparse
from contextlib import closing
from dataclasses import asdict
from functools import partial
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from time import sleep

from web3 import Web3

from anvil_gas import receipt as local_receipt
from credit_audit.chain import compile_registry, connect_anvil, connect_sepolia, inspect_decision
from credit_audit.mvp import read_only
from credit_audit.records import canonical_serialize, commitments, create_record
from credit_audit.storage import connect, get, save
from sepolia_latency import GAS_BUDGET, call_at_receipt_block, estimate_limit, read_at_receipt_block, save_json, send


ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "artifacts/SuperBells_HELOC_XAI"


def rebuild(args):
    position = args.trial - 1 + (3 if args.case == "changed" else 0)
    data = json.loads(subprocess.check_output([
        str(args.author_python), str(ROOT / "scripts/prepare_heloc_pilot.py"),
        str(args.author_repo), str(position), "--model", str(args.model), "--source-dir", str(args.source_dir),
    ], encoding="utf-8"))
    record, raw = create_record(data["dataset_id"], data["prediction"], data["explanation"])
    return record, raw, data["configuration"]


def inspect_trial(db, registry, w3, decision_id, *, recorded):
    # A recent receipt can be visible before the commitment at a load-balanced backend.
    result = inspect_decision(db, registry, w3, decision_id, expected_chain_id=w3.eth.chain_id)
    for _ in range(5):
        if not recorded or result.status not in {"NOT_FOUND", "PENDING", "UNAVAILABLE"}:
            break
        sleep(3)
        result = inspect_decision(db, registry, w3, decision_id, expected_chain_id=w3.eth.chain_id)
    return result


def audit_copies(output, w3, registry, original, record, raw):
    decision_id = record["decision_id"]
    altered = record | {"risk_probability": "0.00000000" if record["risk_probability"] != "0.00000000" else "1.00000000"}
    changed_bytes = canonical_serialize(altered)
    with closing(connect(output / "changed.sqlite3")) as changed, closing(connect(output / "missing.sqlite3")) as missing:
        original.backup(changed)
        original.backup(missing)
        with changed:
            changed.execute("UPDATE decisions SET display_json=?, canonical_bytes=? WHERE decision_id=?",
                            (json.dumps(altered), changed_bytes, decision_id))
        with missing:
            missing.execute("DELETE FROM decisions WHERE decision_id=?", (decision_id,))
        changed_result = inspect_trial(changed, registry, w3, decision_id, recorded=True)
        missing_result = inspect_trial(missing, registry, w3, decision_id, recorded=False)
    if (changed_result.status, missing_result.status) != ("MISMATCH", "NOT_FOUND"):
        raise RuntimeError("Verification of the SQLite copies disagrees with the T6 outcomes")
    if get(original, decision_id)["canonical_bytes"] != raw:
        raise RuntimeError("The original SQLite record changed")
    (output / "changed.json").write_bytes(changed_bytes)
    absent_id = sha256(f"unregistered-demo:{decision_id}".encode()).hexdigest()
    (output / "unregistered.json").write_bytes(canonical_serialize(record | {"decision_id": absent_id}))
    return {"changed_copy": asdict(changed_result), "missing_sqlite_copy": asdict(missing_result)}


def run(args, w3, record, raw, configuration, *, signers=None):
    compiled = compile_registry(ROOT / "contracts/DecisionRegistry.vy")
    factory = w3.eth.contract(abi=compiled["abi"], bytecode=compiled["bytecode"])
    constructor = factory.constructor()
    if signers:
        admin, writer = (signer.address for signer in signers)
        fees = {"maxFeePerGas": Web3.to_wei(args.max_fee_gwei, "gwei"),
                "maxPriorityFeePerGas": Web3.to_wei(args.priority_fee_gwei, "gwei")}
        deploy_gas = estimate_limit(constructor, admin)
        cap = fees["maxFeePerGas"]
        if (w3.eth.get_balance(admin) < (deploy_gas + GAS_BUDGET["grant"]) * cap
                or w3.eth.get_balance(writer) < GAS_BUDGET["register"] * cap):
            raise ValueError("Sepolia balances are below the fee budget for this trial")
    else:
        admin, writer = w3.eth.accounts[:2]

    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    decision_id = record["decision_id"]
    record_id = bytes.fromhex(decision_id)
    anchor = commitments(record, raw)
    (output / "decision_record.json").write_bytes(raw)
    with (output / "transactions.jsonl").open("x", encoding="utf-8") as journal:
        def submit(call, sender_index, operation, *, state_block=None):
            if signers:
                return send(w3, call, signers[sender_index], operation, fees, journal, state_block=state_block)[0]
            result = local_receipt(w3, call, (admin, writer)[sender_index])
            journal.write(w3.to_json({"operation": operation, "receipt": result}) + "\n")
            journal.flush()
            return result

        deployed = submit(constructor, 0, "deploy")
        registry = w3.eth.contract(address=deployed.contractAddress, abi=compiled["abi"])
        granted = submit(registry.functions.grant_writer(writer), 0, "grant", state_block=deployed.blockNumber)
        registered = submit(
            registry.functions.register_record(record_id, *anchor), 1, "register", state_block=granted.blockNumber,
        )

    tx_hash = w3.to_hex(registered.transactionHash)
    (output / "receipt.json").write_text(w3.to_json(registered) + "\n", encoding="utf-8")
    runtime = read_at_receipt_block(partial(w3.eth.get_code, registry.address), deployed.blockNumber)
    if not runtime:
        raise RuntimeError("Deployed registry bytecode is missing at the receipt block")
    manifest = {"chain_id": w3.eth.chain_id, "contract_address": registry.address, "abi": compiled["abi"],
                "runtime_bytecode_sha256": sha256(runtime).hexdigest(),
                "min_confirmations": 1, "registration_tx_hash": tx_hash}
    save_json(output / "deployment.json", manifest)
    event, = registry.events.RecordRegistered().process_receipt(registered)
    if event.args.writer != writer:
        raise RuntimeError("Unexpected writer address in the registration event")

    db_path = output / "audit.sqlite3"
    with closing(connect(db_path)) as db:
        save(db, record, raw)
        with db:
            db.execute("UPDATE decisions SET tx_hash=?, chain_id=?, block_number=?, status='CONFIRMED' WHERE decision_id=?",
                       (tx_hash, w3.eth.chain_id, registered.blockNumber, decision_id))
    with closing(read_only(db_path)) as db:
        result = inspect_trial(db, registry, w3, decision_id, recorded=True)
        if result.status != "VERIFIED" or get(db, decision_id)["canonical_bytes"] != raw:
            raise RuntimeError("The original decision failed the read-only round trip")
        outcomes = {"original": asdict(result)}
        if args.case == "changed":
            outcomes.update(audit_copies(output, w3, registry, db, record, raw))
    if tuple(call_at_receipt_block(registry.functions.get_record(record_id), registered.blockNumber)) != (*anchor, True):
        raise RuntimeError("The original registration changed")
    save_json(output / "summary.json", {"case": args.case, "trial": args.trial, "configuration": configuration,
                                      "network": "sepolia" if signers else "anvil", "chain_id": w3.eth.chain_id,
                                      "decision_id": decision_id, "registry": registry.address, "outcomes": outcomes})
    print(f"{args.case} trial {args.trial} on chain {w3.eth.chain_id}: "
          + ", ".join(result["status"] for result in outcomes.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    network = parser.add_mutually_exclusive_group(required=True)
    network.add_argument("--anvil-rpc")
    network.add_argument("--sepolia", action="store_true")
    parser.add_argument("--case", choices=("clean", "changed"), required=True)
    parser.add_argument("--trial", type=int, choices=(1, 2, 3), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--author-python", type=Path, required=True)
    parser.add_argument("--author-repo", type=Path, default=ROOT / "artifacts/cheon_iclr2025")
    parser.add_argument("--model", type=Path, default=BUNDLE / "models/fico_complex_nD_logreg_processed.model")
    parser.add_argument("--source-dir", type=Path, default=BUNDLE / "source")
    parser.add_argument("--max-fee-gwei", type=int, default=10)
    parser.add_argument("--priority-fee-gwei", type=int, default=1)
    args = parser.parse_args()
    if args.output.exists() or not 0 < args.priority_fee_gwei <= args.max_fee_gwei:
        parser.error("Use a fresh output directory and valid fee caps")
    signers = None
    if args.sepolia:
        names = ("SEPOLIA_RPC_URL", "SEPOLIA_ADMIN_KEY", "SEPOLIA_WRITER_KEY")
        if any(not os.environ.get(name) for name in names):
            parser.error("Configure SEPOLIA_RPC_URL, SEPOLIA_ADMIN_KEY and SEPOLIA_WRITER_KEY")
        w3 = connect_sepolia(os.environ[names[0]])
        try:
            signers = tuple(w3.eth.account.from_key(os.environ[name]) for name in names[1:])
        except ValueError:
            parser.error("Use valid Sepolia testnet keys")
        if signers[0].address == signers[1].address:
            parser.error("Use distinct testnet admin and writer accounts")
    else:
        w3 = connect_anvil(args.anvil_rpc)
    run(args, w3, *rebuild(args), signers=signers)


if __name__ == "__main__":
    main()
