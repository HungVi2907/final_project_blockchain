"""Generate a fresh Ethereum Sepolia wallet for testnet deployment."""
from __future__ import annotations

import argparse
from pathlib import Path
from eth_account import Account

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"


def _upsert_env(path: Path, updates: dict[str, str]) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    seen = set()
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key, _ = line.split("=", 1)
        if key in updates:
            new_lines.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            new_lines.append(line)
    for key, val in updates.items():
        if key not in seen:
            new_lines.append(f"{key}={val}")
    path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a fresh Ethereum Sepolia testnet wallet.")
    parser.add_argument("--write-env", action="store_true", help="Write address and private key to local .env")
    parser.add_argument("--show-key", action="store_true", help="Print the private key to stdout (use carefully)")
    args = parser.parse_args()

    acct = Account.create()
    private_key = acct.key.hex()
    if not private_key.startswith("0x"):
        private_key = "0x" + private_key

    print(f"Sepolia Address: {acct.address}")
    if args.show_key:
        print(f"Private Key:     {private_key}")
    if args.write_env:
        _upsert_env(
            ENV_PATH,
            {
                "SEPOLIA_ADMIN_ADDRESS": acct.address,
                "SEPOLIA_WRITER_ADDRESS": acct.address,
                "SEPOLIA_ADMIN_KEY": private_key,
                "SEPOLIA_WRITER_KEY": private_key,
            },
        )
        print(f"Saved SEPOLIA_ADMIN_ADDRESS / SEPOLIA_WRITER_ADDRESS and keys to {ENV_PATH}")
    print("\nFaucet links to get free Sepolia ETH (~0.05 ETH is plenty):")
    print("  1. https://cloud.google.com/application/web3/faucet/ethereum/sepolia")
    print("  2. https://www.alchemy.com/faucets/ethereum-sepolia")
    print("  3. https://sepolia-faucet.pk910.de/")


if __name__ == "__main__":
    main()
