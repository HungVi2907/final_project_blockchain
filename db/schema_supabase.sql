-- Super Bells v2 (PreCommittedDecisionRegistry) Supabase Postgres Schema
-- Run this once in Supabase Dashboard -> SQL Editor.

CREATE TABLE IF NOT EXISTS configs (
  config_id TEXT PRIMARY KEY,
  config_hash TEXT NOT NULL,
  config_sha256 TEXT NOT NULL,
  model_sha256 TEXT NOT NULL,
  background_sha256 TEXT NOT NULL,
  explainer_id TEXT NOT NULL,
  shap_seed INTEGER NOT NULL,
  top_k INTEGER NOT NULL,
  model_version TEXT NOT NULL,
  tx_hash TEXT,
  chain_id INTEGER,
  block_number INTEGER,
  status TEXT NOT NULL DEFAULT 'CONFIRMED',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS batches (
  batch_id TEXT PRIMARY KEY,
  config_id TEXT NOT NULL REFERENCES configs(config_id),
  merkle_root TEXT NOT NULL,
  batch_size INTEGER NOT NULL,
  tx_hash TEXT,
  chain_id INTEGER,
  block_number INTEGER,
  status TEXT NOT NULL DEFAULT 'CONFIRMED',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS decisions (
  decision_id TEXT PRIMARY KEY,
  config_id TEXT NOT NULL REFERENCES configs(config_id),
  display_json TEXT NOT NULL,
  canonical_bytes BYTEA NOT NULL,
  record_hash TEXT NOT NULL,
  anchor_mode TEXT NOT NULL DEFAULT 'SINGLE',
  batch_id TEXT REFERENCES batches(batch_id),
  merkle_proof_json TEXT,
  tx_hash TEXT,
  chain_id INTEGER,
  block_number INTEGER,
  status TEXT NOT NULL DEFAULT 'PENDING',
  error_reason TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_decisions_anchor_mode ON decisions(anchor_mode);
CREATE INDEX IF NOT EXISTS idx_decisions_config_id ON decisions(config_id);
CREATE INDEX IF NOT EXISTS idx_decisions_batch_id ON decisions(batch_id);
