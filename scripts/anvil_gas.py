"""T5-01: measure registry writes against fixed populations on local Anvil."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from hexbytes import HexBytes
from web3 import Web3

from credit_audit.chain import compile_registry, connect_anvil, deploy


CONTRACT = Path(__file__).resolve().parents[1] / "contracts/DecisionRegistry.vy"
POPULATIONS = (1, 10, 100)
SAMPLES = 10
GAS_RANGES = {"register": (90_000, 105_000), "grant": (45_000, 55_000), "revoke": (23_000, 35_000)}
SLOT_STATES = {"register": "new_commitment", "grant": "disabled_to_enabled", "revoke": "enabled_to_disabled"}


def digest(label):
    return sha256(label.encode()).digest()


def receipt(w3, call, sender):
    tx_hash = call.transact({"from": sender})
    mined = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
    if mined.status != 1:
        raise RuntimeError(f"Transaction failed: {w3.to_hex(tx_hash)}")
    return mined


def measure(w3, registry, admin, population, writer_candidates):
    read_record = registry.functions.get_record
    read_writer = registry.functions.writers
    register = registry.functions.register_record
    grant = registry.functions.grant_writer
    revoke = registry.functions.revoke_writer
    record_sample = [tuple(digest(f"{part}:{i}") for part in ("id", "record", "model"))
                     for i in range(population + SAMPLES)]
    for sample in record_sample[:population]:
        receipt(w3, register(*sample), admin)
    for writer in writer_candidates[:population]:
        receipt(w3, grant(writer), admin)

    rows = []
    for operation in GAS_RANGES:
        for index in range(SAMPLES):
            sample = record_sample[population + index]
            writer = writer_candidates[population + index] if operation == "grant" else writer_candidates[index]
            if operation == "register":
                write = register(*sample)
            else:
                write = grant(writer) if operation == "grant" else revoke(writer)
            snapshot = w3.manager.request_blocking("evm_snapshot", [])
            try:
                if operation == "revoke" and index >= population:
                    # Rotate the active target without increasing the population.
                    receipt(w3, revoke(writer_candidates[0]), admin)
                    receipt(w3, grant(writer), admin)
                if operation == "register" and read_record(sample[0]).call()[2]:
                    raise RuntimeError("Registration target must be fresh")
                if operation != "register" and read_writer(writer).call() != (operation == "revoke"):
                    raise RuntimeError("Writer permission precondition failed")
                measured = receipt(w3, write, admin)
                if operation == "register":
                    state_matches = tuple(read_record(sample[0]).call()) == (*sample[1:], True)
                else:
                    state_matches = read_writer(writer).call() == (operation == "grant")
                if not state_matches:
                    raise RuntimeError(f"Unexpected contract state after {operation}")
                transaction = w3.eth.get_transaction(measured.transactionHash)
                rows.append({
                    "population": population,
                    "operation": operation,
                    "sample": index + 1,
                    "calldata_bytes": len(HexBytes(transaction.input)),
                    "slot_state": SLOT_STATES[operation],
                    "receipt_status": measured.status,
                    "block_number": measured.blockNumber,
                    "block_hash": w3.to_hex(measured.blockHash),
                    "gas_used": measured.gasUsed,
                    "effective_gas_price_wei": measured.effectiveGasPrice,
                    "fee_wei": measured.gasUsed * measured.effectiveGasPrice,
                    "tx_hash": w3.to_hex(measured.transactionHash),
                })
            finally:
                if not w3.manager.request_blocking("evm_revert", [snapshot]):
                    raise RuntimeError("Anvil snapshot restoration failed")
    return rows


def run(w3):
    compiled = compile_registry(CONTRACT)
    admin = w3.eth.accounts[0]
    writers = [Web3.to_checksum_address(digest(f"writer:{i}")[-20:])
               for i in range(max(POPULATIONS) + SAMPLES)]
    transactions, summaries = [], []
    for population in POPULATIONS:
        registry = deploy(w3, compiled, admin)
        rows = measure(w3, registry, admin, population, writers)
        transactions.extend(rows)
        for operation, (lower, upper) in GAS_RANGES.items():
            gas = [row["gas_used"] for row in rows if row["operation"] == operation]
            middle = median(gas)
            summaries.append({"population": population, "operation": operation, "samples": len(gas),
                              "min_gas": min(gas), "median_gas": middle, "max_gas": max(gas),
                              "median_in_expected_range": lower <= middle <= upper})
    return {"network": w3.client_version, "chain_id": w3.eth.chain_id,
            "contract_sha256": sha256(CONTRACT.read_bytes()).hexdigest(),
            "writer_population_excludes_admin": True, "transactions": transactions, "summary": summaries,
            "registration_pass": all(row["median_in_expected_range"] for row in summaries
                                     if row["operation"] == "register")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rpc", required=True, help="Use a dedicated disposable Anvil node")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output file")
    result = run(connect_anvil(args.rpc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
        file.write("\n")
    print(f"{len(result['transactions'])} measured writes. Registration pass: {result['registration_pass']}")


if __name__ == "__main__":
    main()
