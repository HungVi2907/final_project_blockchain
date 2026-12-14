# @version 0.4.3

struct ConfigCommitment:
    config_hash: bytes32
    exists: bool

struct RecordCommitment:
    record_hash: bytes32
    config_id: bytes32
    exists: bool

struct BatchCommitment:
    merkle_root: bytes32
    batch_size: uint256
    config_id: bytes32
    exists: bool

event WriterUpdated:
    writer: indexed(address)
    allowed: bool

event ConfigRegistered:
    config_id: indexed(bytes32)
    config_hash: bytes32
    writer: indexed(address)

event RecordRegistered:
    decision_id: indexed(bytes32)
    record_hash: bytes32
    config_id: indexed(bytes32)
    writer: indexed(address)

event BatchRegistered:
    batch_id: indexed(bytes32)
    merkle_root: bytes32
    batch_size: uint256
    config_id: indexed(bytes32)
    writer: indexed(address)

admin: public(address)
writers: public(HashMap[address, bool])
configs: HashMap[bytes32, ConfigCommitment]
records: HashMap[bytes32, RecordCommitment]
batches: HashMap[bytes32, BatchCommitment]

@deploy
def __init__():
    self.admin = msg.sender
    self.writers[msg.sender] = True

@external
def grant_writer(writer: address):
    assert msg.sender == self.admin, "admin only"
    assert writer != empty(address), "zero writer"
    self.writers[writer] = True
    log WriterUpdated(writer=writer, allowed=True)

@external
def revoke_writer(writer: address):
    assert msg.sender == self.admin, "admin only"
    self.writers[writer] = False
    log WriterUpdated(writer=writer, allowed=False)

@external
def register_config(config_id: bytes32, config_hash: bytes32):
    assert self.writers[msg.sender], "writer only"
    assert config_id != empty(bytes32), "zero config id"
    assert config_hash != empty(bytes32), "zero config hash"
    assert not self.configs[config_id].exists, "duplicate config id"
    self.configs[config_id] = ConfigCommitment(config_hash=config_hash, exists=True)
    log ConfigRegistered(config_id=config_id, config_hash=config_hash, writer=msg.sender)

@external
def register_record(decision_id: bytes32, record_hash: bytes32, config_id: bytes32):
    assert self.writers[msg.sender], "writer only"
    assert decision_id != empty(bytes32), "zero id"
    assert record_hash != empty(bytes32), "zero record hash"
    assert config_id != empty(bytes32), "zero config id"
    assert self.configs[config_id].exists, "unknown config id"
    assert not self.records[decision_id].exists, "duplicate id"
    self.records[decision_id] = RecordCommitment(record_hash=record_hash, config_id=config_id, exists=True)
    log RecordRegistered(decision_id=decision_id, record_hash=record_hash, config_id=config_id, writer=msg.sender)

@external
def register_batch(batch_id: bytes32, merkle_root: bytes32, batch_size: uint256, config_id: bytes32):
    assert self.writers[msg.sender], "writer only"
    assert batch_id != empty(bytes32), "zero batch id"
    assert merkle_root != empty(bytes32), "zero merkle root"
    assert batch_size > 0, "zero batch size"
    assert config_id != empty(bytes32), "zero config id"
    assert self.configs[config_id].exists, "unknown config id"
    assert not self.batches[batch_id].exists, "duplicate batch id"
    self.batches[batch_id] = BatchCommitment(merkle_root=merkle_root, batch_size=batch_size, config_id=config_id, exists=True)
    log BatchRegistered(batch_id=batch_id, merkle_root=merkle_root, batch_size=batch_size, config_id=config_id, writer=msg.sender)

@external
@view
def get_config(config_id: bytes32) -> (bytes32, bool):
    item: ConfigCommitment = self.configs[config_id]
    return item.config_hash, item.exists

@external
@view
def get_record(decision_id: bytes32) -> (bytes32, bytes32, bool):
    item: RecordCommitment = self.records[decision_id]
    return item.record_hash, item.config_id, item.exists

@external
@view
def get_batch(batch_id: bytes32) -> (bytes32, uint256, bytes32, bool):
    item: BatchCommitment = self.batches[batch_id]
    return item.merkle_root, item.batch_size, item.config_id, item.exists

@external
@view
def verify_record(decision_id: bytes32, candidate_hash: bytes32, expected_config_id: bytes32) -> bool:
    item: RecordCommitment = self.records[decision_id]
    return item.exists and item.record_hash == candidate_hash and item.config_id == expected_config_id

@external
@view
def verify_batch_root(batch_id: bytes32, candidate_root: bytes32, expected_config_id: bytes32) -> bool:
    item: BatchCommitment = self.batches[batch_id]
    return item.exists and item.merkle_root == candidate_root and item.config_id == expected_config_id
