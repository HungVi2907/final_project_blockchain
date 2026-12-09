"""Check the frozen registry ABI, guard order and runtime opcode surface."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import vyper


CONTRACT = Path(__file__).resolve().parents[1] / "contracts/DecisionRegistry.vy"
GUARDS = {
    "grant_writer": ["admin only", "zero writer"],
    "revoke_writer": ["admin only"],
    "register_record": ["writer only", "zero id", "zero record hash", "zero model hash", "duplicate id"],
}
EXTERNAL_OPCODES = {"CALL", "CALLCODE", "STATICCALL", "DELEGATECALL", "CREATE", "CREATE2", "SELFDESTRUCT"}


def review_dispatcher(runtime):
    # Vyper 0.4.3 masks the calldata selector to three bits and reads a
    # two-byte destination from an immutable table in the runtime code.
    prefix = bytes.fromhex("5f3560e01c60026007821660011b61")
    suffix = bytes.fromhex("01601e395f5156")
    offset = len(prefix)
    if not runtime.startswith(prefix) or runtime[offset + 2:offset + 2 + len(suffix)] != suffix:
        return None
    table_start = int.from_bytes(runtime[offset:offset + 2], "big")
    table = runtime[table_start:table_start + 16]
    entries = [int.from_bytes(table[index:index + 2], "big") for index in range(0, len(table), 2)]
    jump_destinations = set()
    pc = 0
    while pc < min(table_start, len(runtime)):
        opcode = runtime[pc]
        if opcode == 0x5B:
            jump_destinations.add(pc)
        pc += 1 + (opcode - 0x5F if 0x60 <= opcode <= 0x7F else 0)
    return {"jump_pc": offset + 2 + len(suffix) - 1, "table_offset": table_start, "destinations": entries,
            "bounded": len(table) == 16 and set(entries) <= jump_destinations}


def review():
    source = CONTRACT.read_bytes()
    compiled = vyper.compile_code(
        source.decode(), output_formats=["abi", "annotated_ast_dict", "opcodes_runtime", "bytecode_runtime"],
    )
    abi = compiled["abi"]
    runtime = bytes.fromhex(compiled["bytecode_runtime"].removeprefix("0x"))
    dispatcher = review_dispatcher(runtime)
    write_methods = {item["name"] for item in abi if item["type"] == "function" and item["stateMutability"] == "nonpayable"}
    functions = {node["name"]: node for node in compiled["annotated_ast_dict"]["ast"]["body"]
                 if node["ast_type"] == "FunctionDef"}
    runtime_opcodes = set(compiled["opcodes_runtime"].split())
    checks = {
        "expected_write_methods": write_methods == GUARDS.keys(),
        "no_payable_entrypoints": all(item.get("stateMutability") != "payable" for item in abi),
        "no_external_call_creation_or_destruction": not EXTERNAL_OPCODES & runtime_opcodes,
        "no_ambiguous_line_separators": not any(char in source.decode()
                                                for char in "\v\f\x1c\x1d\x1e\x85\u2028\u2029"),
        "dispatcher_jump_is_bounded_by_code_table": dispatcher is not None and dispatcher["bounded"],
    }
    for name, expected in GUARDS.items():
        body = functions[name]["body"]
        guards = body[:len(expected)]
        observed = [node["msg"].get("value") for node in guards if node["ast_type"] == "Assert"]
        checks[f"{name}_guards_before_storage_write"] = (
            observed == expected and [node["ast_type"] for node in body[len(expected):]] == ["Assign", "Log"]
        )
    return {"compiler": f"Vyper {vyper.__version__}", "contract_sha256": sha256(source).hexdigest(),
            "runtime_sha256": sha256(runtime).hexdigest(), "dispatcher": dispatcher,
            "checks": checks, "passes": all(checks.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = review()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
        file.write("\n")
    print(f"{sum(result['checks'].values())}/{len(result['checks'])} static checks passed")
    return 0 if result["passes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
