import pytest
from web3.exceptions import ContractLogicError

from credit_audit.chain import (
    grant_writer,
    register_batch_on_chain,
    register_config_on_chain,
    register_record_on_chain,
    revoke_writer,
)

CFG_ID = bytes.fromhex("11" * 32)
CFG_HASH = bytes.fromhex("22" * 32)
DEC_ID = bytes.fromhex("33" * 32)
REC_HASH = bytes.fromhex("44" * 32)
BATCH_ID = bytes.fromhex("55" * 32)
MERKLE_ROOT = bytes.fromhex("66" * 32)
ZERO = bytes(32)


def test_v2_writer_config_record_and_batch_events(anvil, registry):
    w3, _ = anvil
    admin, writer = w3.eth.accounts[:2]
    assert registry.functions.admin().call() == admin
    assert registry.functions.writers(admin).call()
    assert registry.functions.get_config(CFG_ID).call() == [ZERO, False]

    with pytest.raises(ContractLogicError, match="writer only"):
        registry.functions.register_config(CFG_ID, CFG_HASH).transact({"from": writer})

    grant_writer(registry, w3, writer, sender=admin)
    assert registry.functions.writers(writer).call()

    with pytest.raises(ContractLogicError, match="unknown config id"):
        registry.functions.register_record(DEC_ID, REC_HASH, CFG_ID).transact({"from": writer})

    _, cfg_receipt = register_config_on_chain(registry, w3, CFG_ID, CFG_HASH, sender=writer)
    assert cfg_receipt.status == 1
    assert registry.functions.get_config(CFG_ID).call() == [CFG_HASH, True]

    _, rec_receipt = register_record_on_chain(registry, w3, DEC_ID, REC_HASH, CFG_ID, sender=writer)
    assert rec_receipt.status == 1
    assert registry.functions.verify_record(DEC_ID, REC_HASH, CFG_ID).call()
    assert not registry.functions.verify_record(DEC_ID, CFG_HASH, CFG_ID).call()

    _, batch_receipt = register_batch_on_chain(registry, w3, BATCH_ID, MERKLE_ROOT, 16, CFG_ID, sender=writer)
    assert batch_receipt.status == 1
    assert registry.functions.verify_batch_root(BATCH_ID, MERKLE_ROOT, CFG_ID).call()

    revoke_writer(registry, w3, writer, sender=admin)
    assert not registry.functions.writers(writer).call()
    with pytest.raises(ContractLogicError, match="writer only"):
        registry.functions.register_record(CFG_HASH, REC_HASH, CFG_ID).transact({"from": writer})
