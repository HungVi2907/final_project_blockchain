"""Deploy PreCommittedDecisionRegistry.vy (v2) to Sepolia or local Anvil and register initial config."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

from dotenv import load_dotenv
from web3 import Web3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from credit_audit.chain import (
    V2_CONTRACT_PATH,
    bytes32_from_hex,
    compile_v2_registry,
    connect_anvil,
    connect_sepolia,
    deploy_v2,
    grant_writer,
    register_config_on_chain,
)
from credit_audit.scoring import get_v2_config_spec
from credit_audit.storage import AuditStore


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Deploy v2 PreCommittedDecisionRegistry and seed initial config.")
    parser.add_argument("--rpc", default=None, help="RPC URL (defaults to SEPOLIA_RPC_URL or http://127.0.0.1:8545 with --local-anvil)")
    parser.add_argument("--local-anvil", action="store_true", help="Deploy to local Anvil instead of Sepolia")
    parser.add_argument("--preflight", action="store_true", help="Check RPC, wallet balance, and gas estimate without sending txs")
    parser.add_argument("--output", type=Path, default=ROOT / "deployments" / "sepolia_v2.json", help="Manifest output path")
    args = parser.parse_args()

    rpc_url = args.rpc or (os.environ.get("RPC_URL", "http://127.0.0.1:8545") if args.local_anvil else os.environ.get("SEPOLIA_RPC_URL"))
    if not rpc_url:
        raise SystemExit("Set SEPOLIA_RPC_URL in .env or pass --rpc / --local-anvil")

    w3 = connect_anvil(rpc_url) if args.local_anvil else connect_sepolia(rpc_url)
    admin_key = None if args.local_anvil else os.environ.get("SEPOLIA_ADMIN_KEY")
    if not args.local_anvil and not admin_key:
        raise SystemExit("Set SEPOLIA_ADMIN_KEY in .env for Sepolia deployment")

    sender_addr = w3.eth.accounts[0] if args.local_anvil else w3.eth.account.from_key(admin_key).address
    balance_wei = w3.eth.get_balance(sender_addr)
    balance_eth = float(Web3.from_wei(balance_wei, "ether"))
    print(f"Network chain_id={w3.eth.chain_id} | Admin={sender_addr} | Balance={balance_eth:.6f} ETH")

    compiled = compile_v2_registry(V2_CONTRACT_PATH)
    cfg = get_v2_config_spec()
    print(f"Initial v2 config_id={cfg.config_id}")
    print(f"Initial v2 config_hash={cfg.config_hash}")

    if args.preflight:
        factory = w3.eth.contract(abi=compiled["abi"], bytecode=compiled["bytecode"])
        est_deploy = factory.constructor().estimate_gas({"from": sender_addr})
        print(f"Preflight OK: estimated deploy gas = {est_deploy:,}")
        if not args.local_anvil and balance_wei == 0:
            raise SystemExit("Balance is 0 ETH. Fund the Sepolia address from a faucet before deploying.")
        return

    if not args.local_anvil and balance_wei == 0:
        raise SystemExit("Balance is 0 ETH. Fund the Sepolia address before deploying.")

    registry, manifest = deploy_v2(w3, compiled, sender=sender_addr if args.local_anvil else None, private_key=admin_key)
    print(f"Deployed PreCommittedDecisionRegistry at {manifest['contract_address']} (tx={manifest['deploy_tx_hash']})")

    writer_addr = os.environ.get("SEPOLIA_WRITER_ADDRESS")
    grant_tx = None
    if writer_addr and Web3.to_checksum_address(writer_addr) != Web3.to_checksum_address(sender_addr):
        grant_tx, _ = grant_writer(
            registry, w3, writer_addr,
            sender=sender_addr if args.local_anvil else None,
            private_key=admin_key,
        )
        print(f"Granted writer {writer_addr} (tx={grant_tx})")

    cfg_tx, cfg_receipt = register_config_on_chain(
        registry,
        w3,
        bytes32_from_hex(cfg.config_id),
        bytes32_from_hex(cfg.config_hash),
        sender=sender_addr if args.local_anvil else None,
        private_key=admin_key,
    )
    print(f"Registered initial config on chain (tx={cfg_tx}, block={cfg_receipt.blockNumber})")

    manifest.update({
        "deployed_utc": datetime.now(timezone.utc).isoformat(),
        "initial_config_id": cfg.config_id,
        "initial_config_hash": cfg.config_hash,
        "initial_config_tx_hash": cfg_tx,
        "initial_config_block_number": int(cfg_receipt.blockNumber),
        "grant_writer_tx_hash": grant_tx,
    })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Saved manifest to {args.output}")

    db_url = os.environ.get("DATABASE_URL")
    if db_url:
        store = AuditStore(db_url)
        store.save_config(
            config_id=cfg.config_id,
            config_hash=cfg.config_hash,
            config_sha256=cfg.config_sha256,
            model_sha256=cfg.model_sha256,
            background_sha256=cfg.background_sha256,
            explainer_id=cfg.explainer_id,
            shap_seed=cfg.shap_seed,
            top_k=cfg.top_k,
            model_version=cfg.model_version,
            tx_hash=cfg_tx,
            chain_id=w3.eth.chain_id,
            block_number=int(cfg_receipt.blockNumber),
            status="CONFIRMED",
        )
        print("Seeded initial config into Supabase Postgres.")


if __name__ == "__main__":
    main()
