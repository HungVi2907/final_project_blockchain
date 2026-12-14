"""Dual-backend persistence (Supabase Postgres / SQLite) for v2 PreCommittedDecisionRegistry."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from typing import Any

from credit_audit.records import canonical_serialize

POSTGRES_DDL = """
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
"""

SQLITE_DDL = """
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
  created_at TEXT NOT NULL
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
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
  decision_id TEXT PRIMARY KEY,
  config_id TEXT NOT NULL REFERENCES configs(config_id),
  display_json TEXT NOT NULL,
  canonical_bytes BLOB NOT NULL,
  record_hash TEXT NOT NULL,
  anchor_mode TEXT NOT NULL DEFAULT 'SINGLE',
  batch_id TEXT REFERENCES batches(batch_id),
  merkle_proof_json TEXT,
  tx_hash TEXT,
  chain_id INTEGER,
  block_number INTEGER,
  status TEXT NOT NULL DEFAULT 'PENDING',
  error_reason TEXT,
  created_at TEXT NOT NULL
);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_postgres_url(target: str | Path | None) -> bool:
    if isinstance(target, Path) or target is None:
        return False
    return str(target).startswith(("postgres://", "postgresql://"))


class AuditStore:
    """Dual-backend store supporting Supabase Postgres (via psycopg) and SQLite fallback."""

    def __init__(self, target: str | Path):
        self.is_postgres = _is_postgres_url(target)
        if self.is_postgres:
            self.database_url = str(target)
            self.sqlite_path = None
        else:
            raw = str(target)
            if raw.startswith("sqlite:///"):
                raw = raw.removeprefix("sqlite:///")
            self.sqlite_path = Path(raw) if raw != ":memory:" else raw
            self.database_url = None
            self._memory_conn: sqlite3.Connection | None = None
            if self.sqlite_path == ":memory:":
                self._memory_conn = sqlite3.connect(":memory:")
                self._memory_conn.executescript(SQLITE_DDL)
                self._memory_conn.commit()
        self.ensure_schema()

    @property
    def backend_label(self) -> str:
        return "Supabase Postgres" if self.is_postgres else "SQLite Local"

    @contextmanager
    def _connect(self):
        if self.is_postgres:
            import psycopg

            # Disable server-side prepared statements for Supabase PgBouncer pooler compatibility.
            conn = psycopg.connect(self.database_url, prepare_threshold=None)
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        elif self._memory_conn is not None:
            try:
                yield self._memory_conn
                self._memory_conn.commit()
            except Exception:
                self._memory_conn.rollback()
                raise
        else:
            assert isinstance(self.sqlite_path, Path)
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.sqlite_path)
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _ph(self, count: int = 1) -> str:
        token = "%s" if self.is_postgres else "?"
        return ", ".join([token] * count)

    def ensure_schema(self) -> None:
        if self.is_postgres:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    for stmt in (s.strip() for s in POSTGRES_DDL.split(";") if s.strip()):
                        cur.execute(stmt)
        else:
            with self._connect() as conn:
                conn.executescript(SQLITE_DDL)

    def close(self) -> None:
        if self._memory_conn is not None:
            self._memory_conn.close()
            self._memory_conn = None

    # --- Config operations ---
    def save_config(
        self,
        *,
        config_id: str,
        config_hash: str,
        config_sha256: str,
        model_sha256: str,
        background_sha256: str,
        explainer_id: str,
        shap_seed: int,
        top_k: int,
        model_version: str,
        tx_hash: str | None = None,
        chain_id: int | None = None,
        block_number: int | None = None,
        status: str = "PENDING",
    ) -> None:
        p = "%s" if self.is_postgres else "?"
        with self._connect() as conn:
            cur = conn.cursor()
            if self.is_postgres:
                cur.execute(
                    f"""
                    INSERT INTO configs (
                      config_id, config_hash, config_sha256, model_sha256, background_sha256,
                      explainer_id, shap_seed, top_k, model_version, tx_hash, chain_id, block_number, status
                    ) VALUES ({self._ph(13)})
                    ON CONFLICT (config_id) DO UPDATE SET
                      tx_hash = COALESCE(EXCLUDED.tx_hash, configs.tx_hash),
                      chain_id = COALESCE(EXCLUDED.chain_id, configs.chain_id),
                      block_number = COALESCE(EXCLUDED.block_number, configs.block_number),
                      status = EXCLUDED.status
                    """,
                    (
                        config_id, config_hash, config_sha256, model_sha256, background_sha256,
                        explainer_id, int(shap_seed), int(top_k), model_version,
                        tx_hash, chain_id, block_number, status,
                    ),
                )
            else:
                cur.execute(
                    f"""
                    INSERT INTO configs (
                      config_id, config_hash, config_sha256, model_sha256, background_sha256,
                      explainer_id, shap_seed, top_k, model_version, tx_hash, chain_id, block_number, status, created_at
                    ) VALUES ({self._ph(14)})
                    ON CONFLICT (config_id) DO UPDATE SET
                      tx_hash = COALESCE(excluded.tx_hash, configs.tx_hash),
                      chain_id = COALESCE(excluded.chain_id, configs.chain_id),
                      block_number = COALESCE(excluded.block_number, configs.block_number),
                      status = excluded.status
                    """,
                    (
                        config_id, config_hash, config_sha256, model_sha256, background_sha256,
                        explainer_id, int(shap_seed), int(top_k), model_version,
                        tx_hash, chain_id, block_number, status, _now_iso(),
                    ),
                )

    def get_config(self, config_id: str) -> dict[str, Any] | None:
        p = "%s" if self.is_postgres else "?"
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT config_id, config_hash, config_sha256, model_sha256, background_sha256,
                       explainer_id, shap_seed, top_k, model_version, tx_hash, chain_id, block_number, status, created_at
                FROM configs WHERE config_id = {p}
                """,
                (config_id,),
            )
            row = cur.fetchone()
            if row is None:
                return None
            return {
                "config_id": row[0], "config_hash": row[1], "config_sha256": row[2],
                "model_sha256": row[3], "background_sha256": row[4], "explainer_id": row[5],
                "shap_seed": int(row[6]), "top_k": int(row[7]), "model_version": row[8],
                "tx_hash": row[9], "chain_id": row[10], "block_number": row[11],
                "status": row[12], "created_at": str(row[13]),
            }

    def list_configs(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT config_id, config_hash, config_sha256, model_sha256, background_sha256,
                       explainer_id, shap_seed, top_k, model_version, tx_hash, chain_id, block_number, status, created_at
                FROM configs ORDER BY created_at DESC
                """
            )
            return [
                {
                    "config_id": r[0], "config_hash": r[1], "config_sha256": r[2],
                    "model_sha256": r[3], "background_sha256": r[4], "explainer_id": r[5],
                    "shap_seed": int(r[6]), "top_k": int(r[7]), "model_version": r[8],
                    "tx_hash": r[9], "chain_id": r[10], "block_number": r[11],
                    "status": r[12], "created_at": str(r[13]),
                }
                for r in cur.fetchall()
            ]

    # --- Decision operations ---
    def save_decision(
        self,
        record: dict,
        canonical_bytes: bytes,
        *,
        config_id: str,
        anchor_mode: str = "SINGLE",
    ) -> str:
        if canonical_serialize(record) != canonical_bytes:
            raise ValueError("Canonical bytes disagree with JSON")
        record_hash = sha256(canonical_bytes).hexdigest()
        display_json = json.dumps(record, ensure_ascii=False)
        with self._connect() as conn:
            cur = conn.cursor()
            if self.is_postgres:
                cur.execute(
                    f"""
                    INSERT INTO decisions (
                      decision_id, config_id, display_json, canonical_bytes, record_hash, anchor_mode, status
                    ) VALUES ({self._ph(7)})
                    """,
                    (record["decision_id"], config_id, display_json, canonical_bytes, record_hash, anchor_mode, "PENDING"),
                )
            else:
                cur.execute(
                    f"""
                    INSERT INTO decisions (
                      decision_id, config_id, display_json, canonical_bytes, record_hash, anchor_mode, status, created_at
                    ) VALUES ({self._ph(8)})
                    """,
                    (
                        record["decision_id"], config_id, display_json, canonical_bytes,
                        record_hash, anchor_mode, "PENDING", _now_iso(),
                    ),
                )
        return record_hash

    def get_decision(self, decision_id: str) -> dict[str, Any] | None:
        p = "%s" if self.is_postgres else "?"
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT decision_id, config_id, display_json, canonical_bytes, record_hash,
                       anchor_mode, batch_id, merkle_proof_json, tx_hash, chain_id, block_number,
                       status, error_reason, created_at
                FROM decisions WHERE decision_id = {p}
                """,
                (decision_id,),
            )
            row = cur.fetchone()
            if row is None:
                return None
            return {
                "decision_id": row[0],
                "config_id": row[1],
                "record": json.loads(row[2]),
                "canonical_bytes": bytes(row[3]),
                "record_hash": row[4],
                "anchor_mode": row[5],
                "batch_id": row[6],
                "merkle_proof": json.loads(row[7]) if row[7] else None,
                "tx_hash": row[8],
                "chain_id": row[9],
                "block_number": row[10],
                "status": row[11],
                "error_reason": row[12],
                "created_at": str(row[13]),
            }

    def list_decisions(
        self,
        *,
        status: str | None = None,
        anchor_mode: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        p = "%s" if self.is_postgres else "?"
        clauses = []
        params: list[Any] = []
        if status is not None:
            clauses.append(f"status = {p}")
            params.append(status)
        if anchor_mode is not None:
            clauses.append(f"anchor_mode = {p}")
            params.append(anchor_mode)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(int(limit))
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT decision_id, config_id, display_json, canonical_bytes, record_hash,
                       anchor_mode, batch_id, merkle_proof_json, tx_hash, chain_id, block_number,
                       status, error_reason, created_at
                FROM decisions {where}
                ORDER BY created_at DESC
                LIMIT {p}
                """,
                tuple(params),
            )
            return [
                {
                    "decision_id": r[0],
                    "config_id": r[1],
                    "record": json.loads(r[2]),
                    "canonical_bytes": bytes(r[3]),
                    "record_hash": r[4],
                    "anchor_mode": r[5],
                    "batch_id": r[6],
                    "merkle_proof": json.loads(r[7]) if r[7] else None,
                    "tx_hash": r[8],
                    "chain_id": r[9],
                    "block_number": r[10],
                    "status": r[11],
                    "error_reason": r[12],
                    "created_at": str(r[13]),
                }
                for r in cur.fetchall()
            ]

    def mark_decision_anchored(
        self,
        decision_id: str,
        *,
        tx_hash: str,
        chain_id: int,
        block_number: int | None,
        status: str = "CONFIRMED",
    ) -> None:
        p = "%s" if self.is_postgres else "?"
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"""
                UPDATE decisions
                SET tx_hash = {p}, chain_id = {p}, block_number = {p}, status = {p}, error_reason = NULL
                WHERE decision_id = {p}
                """,
                (tx_hash, int(chain_id), block_number, status, decision_id),
            )

    def mark_decision_failed(self, decision_id: str, reason: str) -> None:
        p = "%s" if self.is_postgres else "?"
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"UPDATE decisions SET status = 'TRANSACTION_FAILED', error_reason = {p} WHERE decision_id = {p}",
                (reason, decision_id),
            )

    # --- Batch operations ---
    def save_batch_and_proofs(
        self,
        *,
        batch_id: str,
        config_id: str,
        merkle_root: str,
        decision_proofs: dict[str, list[list[str]]],
        tx_hash: str,
        chain_id: int,
        block_number: int | None,
        status: str = "CONFIRMED",
    ) -> None:
        p = "%s" if self.is_postgres else "?"
        batch_size = len(decision_proofs)
        with self._connect() as conn:
            cur = conn.cursor()
            if self.is_postgres:
                cur.execute(
                    f"""
                    INSERT INTO batches (batch_id, config_id, merkle_root, batch_size, tx_hash, chain_id, block_number, status)
                    VALUES ({self._ph(8)})
                    """,
                    (batch_id, config_id, merkle_root, batch_size, tx_hash, int(chain_id), block_number, status),
                )
            else:
                cur.execute(
                    f"""
                    INSERT INTO batches (batch_id, config_id, merkle_root, batch_size, tx_hash, chain_id, block_number, status, created_at)
                    VALUES ({self._ph(9)})
                    """,
                    (batch_id, config_id, merkle_root, batch_size, tx_hash, int(chain_id), block_number, status, _now_iso()),
                )
            for decision_id, proof in decision_proofs.items():
                cur.execute(
                    f"""
                    UPDATE decisions
                    SET anchor_mode = 'BATCHED', batch_id = {p}, merkle_proof_json = {p},
                        tx_hash = {p}, chain_id = {p}, block_number = {p}, status = {p}, error_reason = NULL
                    WHERE decision_id = {p}
                    """,
                    (batch_id, json.dumps(proof), tx_hash, int(chain_id), block_number, status, decision_id),
                )

    def get_batch(self, batch_id: str) -> dict[str, Any] | None:
        p = "%s" if self.is_postgres else "?"
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT batch_id, config_id, merkle_root, batch_size, tx_hash, chain_id, block_number, status, created_at
                FROM batches WHERE batch_id = {p}
                """,
                (batch_id,),
            )
            row = cur.fetchone()
            if row is None:
                return None
            return {
                "batch_id": row[0], "config_id": row[1], "merkle_root": row[2],
                "batch_size": int(row[3]), "tx_hash": row[4], "chain_id": row[5],
                "block_number": row[6], "status": row[7], "created_at": str(row[8]),
            }

    def list_batches(self, limit: int = 50) -> list[dict[str, Any]]:
        p = "%s" if self.is_postgres else "?"
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT batch_id, config_id, merkle_root, batch_size, tx_hash, chain_id, block_number, status, created_at
                FROM batches ORDER BY created_at DESC LIMIT {p}
                """,
                (int(limit),),
            )
            return [
                {
                    "batch_id": r[0], "config_id": r[1], "merkle_root": r[2],
                    "batch_size": int(r[3]), "tx_hash": r[4], "chain_id": r[5],
                    "block_number": r[6], "status": r[7], "created_at": str(r[8]),
                }
                for r in cur.fetchall()
            ]
