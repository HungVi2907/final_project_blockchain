"""In-process XGBoost + native TreeSHAP scoring and v2 pre-commitment config metadata."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import io
import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from scipy.special import expit
import xgboost as xgb

from credit_audit.precommit import precommit_config_hash
from credit_audit.records import create_record

ROOT = Path(__file__).resolve().parents[2]
CONFIG_YAML_PATH = ROOT / "config.yaml"
HELOC_BUNDLE_DIR = ROOT / "final_prediction_results" / "datasets" / "fico_heloc_standard_v1"
MODEL_PATH = HELOC_BUNDLE_DIR / "models" / "XGB.joblib"
MANIFEST_PATH = HELOC_BUNDLE_DIR / "manifest.json"
FEATURES_CARD_PATH = ROOT / "data" / "cards" / "heloc_features.csv"
BACKGROUND_PATH = ROOT / "deployments" / "heloc_v2" / "xai_background.csv"
TEST_PATH = ROOT / "deployments" / "heloc_v2" / "test.csv"

EXPECTED_MODEL_SHA256 = "301e7b873bedf8e4f932f72a04d2c2f40bfbdb9ae5347b8dfc7d1d26297bc5fd"
EXPECTED_BACKGROUND_SHA256 = "05c8f531a2522929557f257bc0f9a8022c91ecbf3431bdbc75124baab2ad813f"
EXPLAINER_ID = "xgboost_native_treeshap_tree_path_dependent"
MODEL_VERSION = "heloc-standard-v1-xgb-2338"
SHAP_SEED = 2338
TOP_K = 4


@dataclass(frozen=True)
class FeatureSpec:
    index: int
    name: str
    raw_source: str
    group: str
    value_type: str
    actionable: bool
    mutability: str
    mean_test: float
    description: str


@dataclass(frozen=True)
class V2ConfigSpec:
    config_id: str
    config_hash: str
    config_sha256: str
    model_sha256: str
    background_sha256: str
    explainer_id: str
    shap_seed: int
    top_k: int
    model_version: str
    threshold: float


@dataclass(frozen=True)
class ScoredProfile:
    record: dict[str, Any]
    canonical_bytes: bytes
    record_hash: str
    config_spec: V2ConfigSpec
    risk_probability: float
    predicted_bad: bool
    top_reasons: list[tuple[str, float]]


@lru_cache(maxsize=1)
def load_manifest() -> dict[str, Any]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_feature_specs() -> list[FeatureSpec]:
    specs: list[FeatureSpec] = []
    with FEATURES_CARD_PATH.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            specs.append(
                FeatureSpec(
                    index=int(row["feature_index"]),
                    name=row["feature_name"],
                    raw_source=row["raw_source_column"],
                    group=row["feature_group"],
                    value_type=row["value_type"],
                    actionable=row["cheon_actionable"].strip().lower() == "true",
                    mutability=row["mutability_category"],
                    mean_test=float(row["mean_test"]),
                    description=row["description"],
                )
            )
    return specs


@lru_cache(maxsize=1)
def get_v2_config_spec() -> V2ConfigSpec:
    manifest = load_manifest()
    model_sha = sha256(MODEL_PATH.read_bytes()).hexdigest()
    bg_bytes = BACKGROUND_PATH.read_bytes()
    bg_sha = sha256(bg_bytes).hexdigest()
    if bg_sha != EXPECTED_BACKGROUND_SHA256:
        # Git checkout on Linux may convert CRLF -> LF; verify canonical CRLF bytes.
        crlf_sha = sha256(bg_bytes.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")).hexdigest()
        if crlf_sha == EXPECTED_BACKGROUND_SHA256:
            bg_sha = EXPECTED_BACKGROUND_SHA256
    if model_sha != EXPECTED_MODEL_SHA256:
        raise ValueError(f"XGB model checksum mismatch: {model_sha}")
    if bg_sha != EXPECTED_BACKGROUND_SHA256:
        raise ValueError(f"Background checksum mismatch: {bg_sha}")
    cfg_sha = sha256(CONFIG_YAML_PATH.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    cfg_hash_bytes = precommit_config_hash(
        config_sha256=cfg_sha,
        model_sha256=model_sha,
        background_sha256=bg_sha,
        explainer_id=EXPLAINER_ID,
        shap_seed=SHAP_SEED,
        top_k=TOP_K,
    )
    cfg_id_bytes = sha256(b"superbells-v2-config|" + cfg_hash_bytes).digest()
    return V2ConfigSpec(
        config_id=cfg_id_bytes.hex(),
        config_hash=cfg_hash_bytes.hex(),
        config_sha256=cfg_sha,
        model_sha256=model_sha,
        background_sha256=bg_sha,
        explainer_id=EXPLAINER_ID,
        shap_seed=SHAP_SEED,
        top_k=TOP_K,
        model_version=MODEL_VERSION,
        threshold=float(manifest["selected_threshold"]),
    )


@lru_cache(maxsize=1)
def _load_model():
    get_v2_config_spec()
    model = joblib.load(MODEL_PATH)
    if list(model.classes_) != [0, 1]:
        raise ValueError("Unexpected XGBoost class order")
    return model


@lru_cache(maxsize=1)
def load_test_dataframe() -> pd.DataFrame:
    return pd.read_csv(TEST_PATH)


def get_test_profile_features(position: int) -> dict[str, float]:
    df = load_test_dataframe()
    manifest = load_manifest()
    row = df[df["source_position"] == int(position)]
    if len(row) != 1:
        raise ValueError(f"Test position {position} not found")
    features = manifest["feature_order"]
    return {name: float(row.iloc[0][name]) for name in features}


def default_feature_values() -> dict[str, float]:
    return get_test_profile_features(0)


def parse_uploaded_profile(raw_bytes: bytes, filename: str) -> dict[str, float]:
    manifest = load_manifest()
    features: list[str] = manifest["feature_order"]
    suffix = Path(filename).suffix.lower()
    if suffix == ".json":
        payload = json.loads(raw_bytes.decode("utf-8"))
        if isinstance(payload, list):
            if len(payload) != 1 or not isinstance(payload[0], dict):
                raise ValueError("JSON list must contain exactly 1 profile object")
            payload = payload[0]
        if not isinstance(payload, dict):
            raise ValueError("JSON profile must be an object mapping 43 features")
        row = payload
    elif suffix == ".csv":
        df = pd.read_csv(io.BytesIO(raw_bytes))
        if len(df) != 1:
            raise ValueError("CSV must contain exactly 1 profile row")
        row = df.iloc[0].to_dict()
    else:
        raise ValueError("Unsupported file type; upload .csv or .json")

    missing = [name for name in features if name not in row]
    if missing:
        raise ValueError(f"Missing {len(missing)} required features (first: {missing[0]})")
    return {name: float(row[name]) for name in features}


def score_profile(feature_values: dict[str, float | int], *, input_reference: str | None = None) -> ScoredProfile:
    manifest = load_manifest()
    features: list[str] = manifest["feature_order"]
    missing = [name for name in features if name not in feature_values]
    if missing:
        raise ValueError(f"Missing features: {missing[:5]}")

    ordered = {name: [float(feature_values[name])] for name in features}
    X = pd.DataFrame(ordered, columns=features)
    model = _load_model()
    cfg = get_v2_config_spec()

    dmatrix = xgb.DMatrix(X)
    booster = model.get_booster()
    contribs = booster.predict(dmatrix, pred_contribs=True, approx_contribs=False)[0]
    margin = float(booster.predict(dmatrix, output_margin=True)[0])
    probability = float(model.predict_proba(X)[0, 1])

    if abs(float(contribs.sum()) - margin) > 1e-4 or abs(float(expit(margin)) - probability) > 1e-4:
        raise ValueError("TreeSHAP additivity consistency check failed")

    feature_contribs = [
        {"feature": name, "value": float(val)}
        for name, val in zip(features, contribs[:-1], strict=True)
    ]
    prediction = {
        "risk_probability": probability,
        "model_version": cfg.model_version,
        "model_artifact_sha256": cfg.model_sha256,
    }
    explanation = {
        "method": cfg.explainer_id,
        "output_space": "raw",
        "base_value": float(contribs[-1]),
        "model_output": margin,
        "feature_contributions": feature_contribs,
    }
    record, canonical_bytes = create_record(
        "fico_heloc_iclr2025",
        prediction,
        explanation,
        input_reference=input_reference,
    )
    record_hash = sha256(canonical_bytes).hexdigest()

    # Positive SHAP values raise P(Bad); break ties by feature name ascending per config.yaml
    positive = [c for c in feature_contribs if c["value"] > 0]
    positive.sort(key=lambda item: (-item["value"], item["feature"]))
    top_reasons = [(item["feature"], float(item["value"])) for item in positive[: cfg.top_k]]

    return ScoredProfile(
        record=record,
        canonical_bytes=canonical_bytes,
        record_hash=record_hash,
        config_spec=cfg,
        risk_probability=probability,
        predicted_bad=probability >= cfg.threshold,
        top_reasons=top_reasons,
    )
