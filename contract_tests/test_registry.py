"""Ape contract tests for PreCommittedDecisionRegistry.vy (v2)."""

import ape
import pytest

ZERO_WORD = bytes(32)
ZERO_ADDRESS = "0x" + "00" * 20


@pytest.fixture
def registry(project, accounts, chain):
    assert chain.provider.chain_id == 31337
    return accounts[0].deploy(project.PreCommittedDecisionRegistry)


def test_v2_config_record_and_batch_lifecycle(registry, accounts):
    admin, writer, other = accounts[:3]
    cfg_id, cfg_hash = bytes([1]) * 32, bytes([2]) * 32
    dec_id, rec_hash = bytes([3]) * 32, bytes([4]) * 32
    batch_id, root = bytes([5]) * 32, bytes([6]) * 32

    assert registry.admin() == admin.address
    assert registry.writers(admin.address)

    with ape.reverts("admin only"):
        registry.grant_writer(writer.address, sender=other)
    registry.grant_writer(writer.address, sender=admin)

    with ape.reverts("unknown config id"):
        registry.register_record(dec_id, rec_hash, cfg_id, sender=writer)

    registry.register_config(cfg_id, cfg_hash, sender=writer)
    assert tuple(registry.get_config(cfg_id)) == (cfg_hash, True)

    registry.register_record(dec_id, rec_hash, cfg_id, sender=writer)
    assert registry.verify_record(dec_id, rec_hash, cfg_id)
    assert not registry.verify_record(dec_id, cfg_hash, cfg_id)

    registry.register_batch(batch_id, root, 16, cfg_id, sender=writer)
    assert tuple(registry.get_batch(batch_id)) == (root, 16, cfg_id, True)
    assert registry.verify_batch_root(batch_id, root, cfg_id)
