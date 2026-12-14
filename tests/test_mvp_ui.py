import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from credit_audit.app import build_audit_bundle, parse_audit_bundle
from credit_audit.scoring import default_feature_values, get_v2_config_spec, score_profile
from credit_audit.storage import AuditStore

APP = Path(__file__).resolve().parents[1] / "src" / "credit_audit" / "app.py"


def test_scoring_and_bundle_roundtrip():
    cfg = get_v2_config_spec()
    assert len(cfg.config_id) == 64
    assert len(cfg.config_hash) == 64

    features = default_feature_values()
    assert len(features) == 43
    scored = score_profile(features)
    assert 0.0 <= scored.risk_probability <= 1.0
    assert len(scored.top_reasons) <= 4

    bundle_bytes = build_audit_bundle(
        record=scored.record,
        canonical_bytes=scored.canonical_bytes,
        config_id=cfg.config_id,
        config_hash=cfg.config_hash,
        anchor_mode="SINGLE",
    )
    parsed = parse_audit_bundle(bundle_bytes)
    assert parsed["decision_id"] == scored.record["decision_id"]
    assert parsed["record_hash"] == scored.record_hash


def test_v2_streamlit_app_renders_and_scores(tmp_path, monkeypatch):
    db_path = tmp_path / "ui_test.sqlite3"
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("LOCAL_SQLITE_PATH", str(db_path))
    monkeypatch.setenv("V2_DEPLOYMENT_MANIFEST", str(tmp_path / "missing_manifest.json"))
    monkeypatch.setenv("OPERATOR_PIN", "secret-pin")

    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    assert not app.error

    # Score a profile without entering the Operator PIN (public scoring).
    app.button(key="score-profile-btn").click().run()
    assert not app.exception
    assert not app.error
    assert any("Đóng góp TreeSHAP" in el.proto.body for el in app.get("html"))

    # Verify DB store works with SQLite fallback.
    store = AuditStore(db_path)
    assert store.backend_label == "SQLite Local"
