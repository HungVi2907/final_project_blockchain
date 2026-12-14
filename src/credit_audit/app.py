"""Super Bells v2 Streamlit DApp — Pre-Committed Credit Audit & Merkle Batching."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import hmac
from html import escape
import json
import os
from pathlib import Path
import secrets
import sys
from typing import Any

_SRC_DIR = Path(__file__).resolve().parents[1]
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from dotenv import load_dotenv
import streamlit as st

from credit_audit.chain import (
    ANVIL_CHAIN_ID,
    DEFAULT_RPC,
    RPC_ERRORS,
    SEPOLIA_CHAIN_ID,
    VerificationV2,
    bytes32_from_hex,
    connect_rpc,
    load_v2_registry,
    register_batch_on_chain,
    register_config_on_chain,
    register_record_on_chain,
    verify_batched_record_v2,
    verify_single_record_v2,
)
from credit_audit.precommit import build_merkle_tree, merkle_leaf, merkle_proof
from credit_audit.records import canonical_serialize
from credit_audit.scoring import (
    default_feature_values,
    get_test_profile_features,
    get_v2_config_spec,
    load_feature_specs,
    parse_uploaded_profile,
    score_profile,
)
from credit_audit.storage import AuditStore

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

APP_ERRORS = (ValueError, KeyError, TypeError, IndexError, RuntimeError, OSError, *RPC_ERRORS)

STATUS_META = {
    "VERIFIED": ("Đã xác minh", "Bản ghi, cấu hình cam kết trước và bằng chứng trên chuỗi đều khớp.", "good", "✓"),
    "MISMATCH": ("Phát hiện sai lệch", "Bản ghi hoặc bằng chứng không khớp với cam kết đã neo trên chuỗi.", "bad", "!"),
    "PENDING": ("Chờ xác nhận", "Giao dịch đang chờ xác nhận trên block.", "wait", "…"),
    "NOT_FOUND": ("Không tìm thấy", "Chưa có cam kết tương ứng trên hợp đồng v2.", "neutral", "–"),
    "TRANSACTION_FAILED": ("Giao dịch thất bại", "Giao dịch ghi on-chain đã revert.", "bad", "!"),
    "UNAVAILABLE": ("Chưa thể xác minh", "Không kết nối được RPC hoặc chưa có manifest triển khai v2.", "neutral", "?"),
}

GROUP_LABELS = {
    "external_score": "Điểm tín dụng bên thứ ba (ExternalRiskEstimate)",
    "credit_history_length": "Độ dài lịch sử tín dụng",
    "recent_credit_activity": "Hoạt động mở tài khoản gần đây",
    "historical_delinquency": "Lịch sử quá hạn (bất biến)",
    "recent_delinquency": "Quá hạn gần đây",
    "trade_counts": "Số lượng khoản vay / thẻ",
    "trade_balances": "Số khoản còn dư nợ",
    "utilization_burden": "Tỷ lệ sử dụng hạn mức & gánh nặng nợ",
}


def code_value(label: str, value: Any) -> None:
    st.caption(label)
    st.code(str(value), language=None, wrap_lines=True)


def render_table(label: str, headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> None:
    headings = "".join(f'<th scope="col">{escape(header)}</th>' for header in headers)
    body = "".join(f"<tr>{''.join(f'<td>{escape(str(cell))}</td>' for cell in row)}</tr>" for row in rows)
    st.html(
        f'<div class="audit-table-scroll" tabindex="0" role="region" aria-label="{escape(label)}">'
        f'<table class="audit-table"><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table></div>'
    )


def etherscan_tx_url(chain_id: int | None, tx_hash: str | None) -> str | None:
    if chain_id == SEPOLIA_CHAIN_ID and tx_hash:
        return f"https://sepolia.etherscan.io/tx/{tx_hash}"
    return None


def etherscan_addr_url(chain_id: int | None, address: str | None) -> str | None:
    if chain_id == SEPOLIA_CHAIN_ID and address:
        return f"https://sepolia.etherscan.io/address/{address}"
    return None


@st.cache_resource
def get_store(db_target: str) -> AuditStore:
    return AuditStore(db_target)


def _get_setting(key: str, default: str | None = None) -> str | None:
    val = os.environ.get(key)
    if val not in (None, ""):
        return val
    try:
        secret_val = st.secrets.get(key)
        if secret_val not in (None, ""):
            return str(secret_val)
    except Exception:
        pass
    return default


def resolve_runtime_config() -> dict[str, Any]:
    db_target = _get_setting("DATABASE_URL") or _get_setting(
        "LOCAL_SQLITE_PATH", str(ROOT / "artifacts" / "audit_v2.sqlite3")
    )
    manifest_env = _get_setting("V2_DEPLOYMENT_MANIFEST", str(ROOT / "deployments" / "sepolia_v2.json"))
    manifest_path = Path(manifest_env)
    if not manifest_path.is_absolute():
        manifest_path = ROOT / manifest_path

    manifest = None
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            manifest = None

    chain_id = int(manifest["chain_id"]) if manifest and "chain_id" in manifest else None
    if chain_id == SEPOLIA_CHAIN_ID:
        rpc_url = _get_setting("SEPOLIA_RPC_URL") or _get_setting("SEPOLIA_AUDIT_RPC_URL")
        network_name = "Ethereum Sepolia"
    elif chain_id == ANVIL_CHAIN_ID:
        rpc_url = _get_setting("RPC_URL", DEFAULT_RPC)
        network_name = "Anvil Local"
    else:
        rpc_url = _get_setting("RPC_URL")
        network_name = "Chưa deploy (Offline)"

    private_key = _get_setting("SEPOLIA_WRITER_KEY") or _get_setting("SEPOLIA_ADMIN_KEY")
    if chain_id == ANVIL_CHAIN_ID:
        private_key = None  # Anvil uses unlocked accounts

    return {
        "db_target": db_target,
        "manifest_path": manifest_path,
        "manifest": manifest,
        "chain_id": chain_id,
        "rpc_url": rpc_url,
        "network_name": network_name,
        "private_key": private_key,
        "operator_pin": _get_setting("OPERATOR_PIN", "") or "",
    }


def get_chain_connection(runtime: dict[str, Any]):
    manifest = runtime["manifest"]
    rpc_url = runtime["rpc_url"]
    if not manifest or not rpc_url:
        return None, None
    w3 = connect_rpc(rpc_url)
    registry = load_v2_registry(w3, manifest)
    return w3, registry


def is_operator_unlocked(runtime: dict[str, Any]) -> bool:
    expected = runtime["operator_pin"]
    if not expected:
        # On Sepolia without an OPERATOR_PIN configured, lock writes for safety.
        return runtime["chain_id"] != SEPOLIA_CHAIN_ID
    entered = st.session_state.get("operator_pin_value", "")
    return bool(entered) and hmac.compare_digest(entered, expected)


def build_audit_bundle(
    *,
    record: dict[str, Any],
    canonical_bytes: bytes,
    config_id: str,
    config_hash: str,
    anchor_mode: str,
    batch_id: str | None = None,
    merkle_proof_data: list[list[str]] | None = None,
    tx_hash: str | None = None,
) -> bytes:
    bundle = {
        "schema": "superbells-audit-bundle-v2",
        "decision_id": record["decision_id"],
        "record_hash": sha256(canonical_bytes).hexdigest(),
        "config_id": config_id,
        "config_hash": config_hash,
        "anchor_mode": anchor_mode,
        "batch_id": batch_id,
        "merkle_proof": merkle_proof_data,
        "tx_hash": tx_hash,
        "record": record,
    }
    return json.dumps(bundle, ensure_ascii=False, indent=2).encode("utf-8")


def parse_audit_bundle(raw_bytes: bytes) -> dict[str, Any]:
    payload = json.loads(raw_bytes.decode("utf-8"))
    if isinstance(payload, dict) and payload.get("schema") == "superbells-audit-bundle-v2":
        record = payload["record"]
        c_bytes = canonical_serialize(record)
        return {
            "record": record,
            "canonical_bytes": c_bytes,
            "record_hash": sha256(c_bytes).hexdigest(),
            "decision_id": record["decision_id"],
            "config_id": payload["config_id"],
            "config_hash": payload.get("config_hash"),
            "anchor_mode": payload.get("anchor_mode", "SINGLE"),
            "batch_id": payload.get("batch_id"),
            "merkle_proof": payload.get("merkle_proof"),
            "tx_hash": payload.get("tx_hash"),
        }
    raise ValueError("Tệp JSON không đúng định dạng gói kiểm toán v2 (superbells-audit-bundle-v2).")


def render_explanation(record: dict[str, Any]) -> None:
    explanation = record["shap_explanation"]
    rows = sorted(
        [(entry["feature"], Decimal(entry["value"])) for entry in explanation["feature_contributions"]],
        key=lambda row: abs(row[1]),
        reverse=True,
    )
    maximum = max(abs(value) for _, value in rows) or Decimal(1)
    bars = []
    for feature, value in rows[:10]:
        direction = "raised" if value > 0 else "lowered"
        width = 50 * abs(value) / maximum
        bars.append(
            f'<div class="shap-row"><code>{escape(feature)}</code>'
            f'<span class="shap-track" aria-hidden="true">'
            f'<span class="shap-bar {direction}" style="width:{width:.3f}%"></span></span>'
            f"<strong>{value:+.4g}</strong></div>"
        )
    base, output = (Decimal(explanation[key]) for key in ("base_value", "model_output"))
    count = len(rows)
    visible = f"{min(count, 10)}/{count} đặc trưng"
    st.html(
        f'<section class="explanation" aria-labelledby="shap-heading">'
        f'<h2 id="shap-heading">Đóng góp TreeSHAP</h2>'
        f"<p>{visible} theo độ lớn tuyệt đối · đơn vị log-odds của lớp Bad</p>"
        f'<div class="shap-legend"><span>− Giảm rủi ro</span><span>+ Tăng rủi ro</span></div>'
        f'<div class="shap-list">{"".join(bars)}</div>'
        f'<div class="shap-total"><span>Giá trị nền <strong>{base:+.4g}</strong></span>'
        f"<span>Đầu ra mô hình <strong>{output:+.4g}</strong></span></div>"
        f"</section>"
    )
    with st.expander(f"Chi tiết SHAP · {count} đặc trưng"):
        st.caption(f"Phương pháp: {explanation['method']}.")
        render_table(
            "Bảng đóng góp SHAP",
            ("Đặc trưng", "Đóng góp (log-odds)"),
            [(name, f"{value:+.8f}") for name, value in rows],
        )


def render_verification_result(result: VerificationV2, *, chain_id: int | None, checked_at: datetime) -> None:
    title, default_desc, tone, symbol = STATUS_META[result.status]
    description = result.reason or default_desc
    st.html(
        f'<section class="audit-status {tone}" role="status">'
        f'<div><span class="status-icon" aria-hidden="true">{symbol}</span>'
        f'<strong>{escape(title)}</strong><code class="status-code">{escape(result.mode)} · {escape(result.status)}</code></div>'
        f"<p>{escape(description)}</p></section>"
    )
    st.caption(f"Kiểm tra lúc {checked_at:%H:%M:%S UTC · %d/%m/%Y}")

    if result.local_commitments or result.on_chain_commitments:
        st.subheader("Đối chiếu cam kết")
        local = result.local_commitments or {}
        on_chain = result.on_chain_commitments or {}
        keys = list(dict.fromkeys([*local.keys(), *on_chain.keys()]))
        for key in keys:
            l_val = local.get(key, "—")
            c_val = on_chain.get(key, "—")
            match_label = "Khớp" if (l_val == c_val and l_val != "—") else ("Thông tin chuỗi" if l_val == "—" else "Sai lệch")
            with st.container(border=True):
                st.markdown(f"**{key}** · {match_label}")
                col1, col2 = st.columns(2)
                with col1:
                    code_value("Off-chain / Cục bộ", l_val)
                with col2:
                    code_value("On-chain (PreCommittedDecisionRegistry)", c_val)

    if result.tx_hash:
        with st.expander("Biên nhận giao dịch trên chuỗi", expanded=True):
            code_value("Tx Hash", result.tx_hash)
            url = etherscan_tx_url(chain_id, result.tx_hash)
            if url:
                st.markdown(f"[Xem giao dịch trên Sepolia Etherscan]({url})")
            metrics = [
                (lbl, val)
                for lbl, val in (
                    ("Block", result.block_number),
                    ("Gas sử dụng", result.gas_used),
                    ("Xác nhận", result.confirmations),
                )
                if val is not None
            ]
            if metrics:
                for col, (lbl, val) in zip(st.columns(len(metrics)), metrics):
                    col.metric(lbl, val)


def render_precommit_tab(store: AuditStore, runtime: dict[str, Any], unlocked: bool) -> None:
    cfg = get_v2_config_spec()
    st.subheader("Cấu hình mô hình & XAI đã cam kết trước")
    st.caption(
        "Giao thức khóa trước bộ (config.yaml, XGB.joblib, xai_background.csv, TreeSHAP, seed=2338, k=4) "
        "lên chuỗi trước khi chấm hồ sơ để ngăn chọn giải thích hậu nghiệm."
    )

    on_chain_hash = None
    on_chain_exists = False
    rpc_error = None
    try:
        w3, registry = get_chain_connection(runtime)
        if registry is not None:
            raw_hash, exists = registry.functions.get_config(bytes32_from_hex(cfg.config_id)).call()
            on_chain_exists = bool(exists)
            if on_chain_exists:
                on_chain_hash = bytes(raw_hash).hex()
    except APP_ERRORS as exc:
        rpc_error = str(exc)

    col1, col2 = st.columns(2)
    with col1:
        code_value("Config ID (bytes32)", cfg.config_id)
        code_value("Config Hash (h_cfg)", cfg.config_hash)
        code_value("Model SHA-256 (XGB.joblib)", cfg.model_sha256)
    with col2:
        code_value("Background SHA-256 (100 rows)", cfg.background_sha256)
        code_value("Explainer / Seed / Top-k", f"{cfg.explainer_id} · seed={cfg.shap_seed} · k={cfg.top_k}")
        if rpc_error:
            st.warning(f"Chưa đọc được trạng thái chuỗi: {rpc_error}")
        elif runtime["manifest"] is None:
            st.info("Chưa có manifest deploy. Chạy `scripts/deploy_v2_sepolia.py` để kích hoạt on-chain.")
        elif on_chain_exists:
            st.success(f"Đã neo trên {runtime['network_name']} (`config_hash` khớp: {on_chain_hash == cfg.config_hash}).")
        else:
            st.warning("Cấu hình này chưa được đăng ký trên contract v2.")

    if runtime["manifest"] and not on_chain_exists:
        if not unlocked:
            st.info("Nhập Mã PIN vận hành ở thanh bên để đăng ký cấu hình lên chuỗi.")
        elif st.button("Đăng ký cấu hình lên chuỗi (register_config)", type="primary", key="register-config-btn"):
            try:
                with st.spinner("Đang gửi giao dịch register_config..."):
                    w3, registry = get_chain_connection(runtime)
                    tx_hash, receipt = register_config_on_chain(
                        registry,
                        w3,
                        bytes32_from_hex(cfg.config_id),
                        bytes32_from_hex(cfg.config_hash),
                        private_key=runtime["private_key"],
                    )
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
                        tx_hash=tx_hash,
                        chain_id=runtime["chain_id"],
                        block_number=int(receipt.blockNumber),
                        status="CONFIRMED",
                    )
                st.success(f"Đã đăng ký config thành công! Tx: {tx_hash}")
                st.rerun()
            except APP_ERRORS as exc:
                st.error(f"Lỗi khi đăng ký config: {exc}")

    configs = store.list_configs()
    if configs:
        st.subheader("Lịch sử cấu hình trong DB")
        render_table(
            "Danh sách cấu hình",
            ("Config ID", "Model Version", "Trạng thái", "Block", "Tx Hash"),
            [
                (
                    c["config_id"][:14] + "…",
                    c["model_version"],
                    c["status"],
                    str(c["block_number"] or "—"),
                    (c["tx_hash"][:14] + "…") if c["tx_hash"] else "—",
                )
                for c in configs
            ],
        )


def render_feature_editor(initial_values: dict[str, float]) -> dict[str, float]:
    specs = load_feature_specs()
    grouped: dict[str, list[Any]] = {}
    for spec in specs:
        grouped.setdefault(spec.group, []).append(spec)

    edited = dict(initial_values)
    for group_key, items in grouped.items():
        with st.expander(GROUP_LABELS.get(group_key, group_key), expanded=(group_key == "external_score")):
            cols = st.columns(2)
            for idx, spec in enumerate(items):
                tag = "bất biến" if not spec.actionable else "có thể cải thiện"
                with cols[idx % 2]:
                    if spec.value_type == "binary_0_1":
                        checked = bool(round(edited.get(spec.name, 0.0)))
                        val = st.checkbox(
                            f"{spec.name} ({tag})",
                            value=checked,
                            key=f"feat_{spec.name}",
                            help=spec.description,
                        )
                        edited[spec.name] = 1.0 if val else 0.0
                    else:
                        val = st.number_input(
                            f"{spec.name} ({tag})",
                            min_value=0,
                            max_value=100,
                            value=int(round(edited.get(spec.name, 16.0))),
                            step=1,
                            key=f"feat_{spec.name}",
                            help=spec.description,
                        )
                        edited[spec.name] = float(val)
    return edited


def render_scoring_tab(store: AuditStore, runtime: dict[str, Any], unlocked: bool) -> None:
    st.subheader("Chấm điểm XGBoost & Giải thích TreeSHAP")
    mode = st.radio(
        "Cách nhập hồ sơ (43 đặc trưng FICO HELOC)",
        options=(
            "Chọn mẫu test HELOC (chỉnh sửa tùy ý)",
            "Nhập form thủ công (43 đặc trưng)",
            "Tải tệp CSV / JSON (1 hồ sơ)",
        ),
        horizontal=True,
        key="input-mode",
    )

    if "editor_features" not in st.session_state:
        st.session_state["editor_features"] = default_feature_values()

    feature_values: dict[str, float] | None = None
    if mode == "Chọn mẫu test HELOC (chỉnh sửa tùy ý)":
        pos = st.number_input("Vị trí mẫu trong tập test HELOC (0–1167)", min_value=0, max_value=1167, value=0, step=1)
        if st.button("Nạp mẫu test vào form", key="load-test-sample"):
            st.session_state["editor_features"] = get_test_profile_features(int(pos))
            st.session_state.pop("last_scored", None)
        feature_values = render_feature_editor(st.session_state["editor_features"])
        st.session_state["editor_features"] = feature_values
    elif mode == "Nhập form thủ công (43 đặc trưng)":
        if st.button("Đặt lại giá trị mặc định", key="reset-manual-form"):
            st.session_state["editor_features"] = default_feature_values()
            st.session_state.pop("last_scored", None)
        feature_values = render_feature_editor(st.session_state["editor_features"])
        st.session_state["editor_features"] = feature_values
    else:
        template_json = json.dumps(default_feature_values(), indent=2).encode("utf-8")
        st.download_button(
            "Tải tệp JSON mẫu (43 đặc trưng)",
            template_json,
            file_name="heloc_profile_template.json",
            mime="application/json",
            on_click="ignore",
        )
        uploaded = st.file_uploader("Tải tệp CSV hoặc JSON (1 hồ sơ)", type=["csv", "json"], key="profile-upload")
        if uploaded is not None:
            try:
                feature_values = parse_uploaded_profile(uploaded.getvalue(), uploaded.name)
                st.success(f"Đã đọc đủ 43 đặc trưng từ {uploaded.name}.")
            except APP_ERRORS as exc:
                st.error(f"Lỗi đọc tệp hồ sơ: {exc}")

    if feature_values is not None and st.button("Chấm điểm XGBoost & tính TreeSHAP", type="primary", key="score-profile-btn"):
        try:
            with st.spinner("Đang chạy XGBoost và TreeSHAP..."):
                scored = score_profile(feature_values)
            st.session_state["last_scored"] = scored
        except APP_ERRORS as exc:
            st.error(f"Không thể chấm điểm hồ sơ: {exc}")

    scored = st.session_state.get("last_scored")
    if scored is None:
        st.info("Chọn hoặc nhập 43 đặc trưng rồi bấm Chấm điểm XGBoost & tính TreeSHAP.")
        return

    cfg = scored.config_spec
    prob_str = f"{Decimal(scored.record['risk_probability']):.2%}".replace(".", ",")
    verdict = "Từ chối (Bad)" if scored.predicted_bad else "Chấp nhận (Good)"
    risk_col, shap_col = st.columns([1, 1.65], gap="large")
    with risk_col:
        st.html(
            f'<section class="risk-panel" aria-labelledby="risk-heading">'
            f'<p class="record-source">FICO HELOC · {escape(verdict)}</p>'
            f'<h2 id="risk-heading">Xác suất lớp Bad</h2>'
            f'<div class="risk-number">{prob_str}</div>'
            f'<p class="risk-context">Ngưỡng phân loại: {cfg.threshold:.4f}</p>'
            f'<div class="risk-model"><span>Mô hình</span><code>{escape(cfg.model_version)}</code></div>'
            f"</section>"
        )
        if scored.top_reasons:
            st.markdown("**Top-4 lý do tăng rủi ro (TreeSHAP):**")
            for idx, (feat, val) in enumerate(scored.top_reasons, start=1):
                st.caption(f"{idx}. `{feat}` (`{val:+.4f}`)")
    with shap_col:
        render_explanation(scored.record)

    with st.expander("Bằng chứng off-chain (Decision ID & Hash)"):
        code_value("Decision ID", scored.record["decision_id"])
        code_value("Record Hash (SHA-256 canonical)", scored.record_hash)
        code_value("Config ID (pre-committed)", cfg.config_id)

    saved_decision = store.get_decision(scored.record["decision_id"])
    bundle_bytes = build_audit_bundle(
        record=scored.record,
        canonical_bytes=scored.canonical_bytes,
        config_id=cfg.config_id,
        config_hash=cfg.config_hash,
        anchor_mode=saved_decision["anchor_mode"] if saved_decision else "OFFCHAIN_ONLY",
        batch_id=saved_decision["batch_id"] if saved_decision else None,
        merkle_proof_data=saved_decision["merkle_proof"] if saved_decision else None,
        tx_hash=saved_decision["tx_hash"] if saved_decision else None,
    )
    st.download_button(
        "Tải Gói kiểm toán JSON",
        bundle_bytes,
        file_name=f"audit-v2-{scored.record['decision_id'][:12]}.json",
        mime="application/json",
        on_click="ignore",
    )

    with st.container(border=True):
        st.subheader("Neo cam kết lên chuỗi")
        if not unlocked:
            st.info("Nhập Mã PIN vận hành ở thanh bên để gửi giao dịch hoặc đưa hồ sơ vào hàng đợi Merkle.")
            return

        c1, c2 = st.columns(2)
        if c1.button("Ghi lẻ lên Sepolia (register_record)", type="primary", key="anchor-single-btn"):
            if runtime["manifest"] is None:
                st.error("Chưa có manifest deploy.")
            else:
                try:
                    with st.spinner("Đang ghi lẻ lên chuỗi..."):
                        w3, registry = get_chain_connection(runtime)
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
                            chain_id=runtime["chain_id"],
                            status="CONFIRMED",
                        )
                        if store.get_decision(scored.record["decision_id"]) is None:
                            store.save_decision(
                                scored.record,
                                scored.canonical_bytes,
                                config_id=cfg.config_id,
                                anchor_mode="SINGLE",
                            )
                        tx_hash, receipt = register_record_on_chain(
                            registry,
                            w3,
                            bytes32_from_hex(scored.record["decision_id"]),
                            bytes32_from_hex(scored.record_hash),
                            bytes32_from_hex(cfg.config_id),
                            private_key=runtime["private_key"],
                        )
                        store.mark_decision_anchored(
                            scored.record["decision_id"],
                            tx_hash=tx_hash,
                            chain_id=runtime["chain_id"],
                            block_number=int(receipt.blockNumber),
                            status="CONFIRMED",
                        )
                    st.success(f"Đã neo thành công! Block {receipt.blockNumber} · Gas {receipt.gasUsed:,}")
                    url = etherscan_tx_url(runtime["chain_id"], tx_hash)
                    if url:
                        st.markdown(f"[Xem giao dịch trên Sepolia Etherscan]({url})")
                except APP_ERRORS as exc:
                    st.error(f"Lỗi khi ghi lẻ lên chuỗi: {exc}")

        if c2.button("Thêm vào hàng đợi gom lô Merkle", key="queue-batch-btn"):
            try:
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
                    chain_id=runtime["chain_id"],
                    status="CONFIRMED",
                )
                if store.get_decision(scored.record["decision_id"]) is None:
                    store.save_decision(
                        scored.record,
                        scored.canonical_bytes,
                        config_id=cfg.config_id,
                        anchor_mode="BATCH_PENDING",
                    )
                st.success("Đã lưu vào hàng đợi Merkle trong DB (0 gas). Chuyển sang tab Gom lô Merkle để neo.")
            except APP_ERRORS as exc:
                st.error(f"Lỗi lưu hàng đợi Merkle: {exc}")


def render_batch_tab(store: AuditStore, runtime: dict[str, Any], unlocked: bool) -> None:
    st.subheader("Gom lô Merkle & Neo Root lên chuỗi")
    cfg = get_v2_config_spec()
    pending = store.list_decisions(anchor_mode="BATCH_PENDING", limit=200)

    if not pending:
        st.info("Chưa có hồ sơ nào trong hàng đợi Merkle. Hãy chấm điểm ở tab Chấm điểm & bấm 'Thêm vào hàng đợi gom lô Merkle'.")
    else:
        st.caption(f"Đang có {len(pending)} hồ sơ chờ gom lô.")
        options = [d["decision_id"] for d in pending]
        select_all = st.checkbox("Chọn tất cả hồ sơ chờ", value=True, key="select-all-pending")
        selected_ids = (
            options
            if select_all
            else st.multiselect("Chọn các Decision ID cần gom lô", options=options, key="batch-select-ids")
        )
        render_table(
            "Hàng đợi gom lô Merkle",
            ("Decision ID", "P(Bad)", "Record Hash", "Thời gian tạo"),
            [
                (
                    d["decision_id"][:14] + "…",
                    d["record"]["risk_probability"],
                    d["record_hash"][:14] + "…",
                    d["created_at"][:19],
                )
                for d in pending
            ],
        )

        if not unlocked:
            st.info("Nhập Mã PIN vận hành ở thanh bên để neo Merkle Root lên chuỗi.")
        elif selected_ids and st.button(
            f"Neo Merkle Root lên chuỗi ({len(selected_ids)} hồ sơ)",
            type="primary",
            key="anchor-batch-btn",
        ):
            try:
                with st.spinner("Đang dựng cây Merkle và gửi giao dịch register_batch..."):
                    chosen = [d for d in pending if d["decision_id"] in selected_ids]
                    cfg_hash_bytes = bytes32_from_hex(cfg.config_hash)
                    leaves = [
                        merkle_leaf(
                            bytes32_from_hex(item["decision_id"]),
                            bytes32_from_hex(item["record_hash"]),
                            cfg_hash_bytes,
                        )
                        for item in chosen
                    ]
                    root_bytes, levels = build_merkle_tree(leaves)
                    proofs_map: dict[str, list[list[str]]] = {}
                    for idx, item in enumerate(chosen):
                        proof = merkle_proof(levels, idx)
                        proofs_map[item["decision_id"]] = [[sib.hex(), side] for sib, side in proof]

                    batch_id = secrets.token_hex(32)
                    w3, registry = get_chain_connection(runtime)
                    if registry is None:
                        raise RuntimeError("Chưa có manifest hoặc kết nối RPC.")

                    tx_hash, receipt = register_batch_on_chain(
                        registry,
                        w3,
                        bytes32_from_hex(batch_id),
                        root_bytes,
                        len(chosen),
                        bytes32_from_hex(cfg.config_id),
                        private_key=runtime["private_key"],
                    )
                    store.save_batch_and_proofs(
                        batch_id=batch_id,
                        config_id=cfg.config_id,
                        merkle_root=root_bytes.hex(),
                        decision_proofs=proofs_map,
                        tx_hash=tx_hash,
                        chain_id=runtime["chain_id"],
                        block_number=int(receipt.blockNumber),
                    )
                gas_per_doc = int(receipt.gasUsed) / len(chosen)
                st.success(
                    f"Đã neo lô {len(chosen)} hồ sơ! Merkle Root: {root_bytes.hex()[:16]}… · "
                    f"Gas: {receipt.gasUsed:,} ({gas_per_doc:,.1f} gas/hồ sơ)"
                )
                url = etherscan_tx_url(runtime["chain_id"], tx_hash)
                if url:
                    st.markdown(f"[Xem giao dịch trên Sepolia Etherscan]({url})")
                st.rerun()
            except APP_ERRORS as exc:
                st.error(f"Lỗi khi neo Merkle Batch: {exc}")

    batches = store.list_batches(limit=20)
    if batches:
        st.divider()
        st.subheader("Các lô Merkle đã neo")
        render_table(
            "Lịch sử lô Merkle",
            ("Batch ID", "Số hồ sơ", "Merkle Root", "Block", "Tx Hash"),
            [
                (
                    b["batch_id"][:14] + "…",
                    str(b["batch_size"]),
                    b["merkle_root"][:14] + "…",
                    str(b["block_number"] or "—"),
                    (b["tx_hash"][:14] + "…") if b["tx_hash"] else "—",
                )
                for b in batches
            ],
        )

    batched_docs = store.list_decisions(anchor_mode="BATCHED", limit=50)
    if batched_docs:
        chosen_doc_id = st.selectbox(
            "Tải Gói kiểm toán Merkle JSON cho hồ sơ đã neo",
            options=[d["decision_id"] for d in batched_docs],
            key="download-batched-select",
        )
        doc = next(d for d in batched_docs if d["decision_id"] == chosen_doc_id)
        bundle = build_audit_bundle(
            record=doc["record"],
            canonical_bytes=doc["canonical_bytes"],
            config_id=doc["config_id"],
            config_hash=cfg.config_hash,
            anchor_mode="BATCHED",
            batch_id=doc["batch_id"],
            merkle_proof_data=doc["merkle_proof"],
            tx_hash=doc["tx_hash"],
        )
        st.download_button(
            "Tải Gói kiểm toán Merkle JSON",
            bundle,
            file_name=f"merkle-audit-{doc['decision_id'][:12]}.json",
            mime="application/json",
            on_click="ignore",
        )


def render_verify_tab(store: AuditStore, runtime: dict[str, Any]) -> None:
    st.subheader("Kiểm toán công khai")
    st.caption(
        "Mở tự do cho mọi người kiểm tra. Hệ thống tự băm lại JSON canonical, kiểm tra config cam kết trước "
        "và đối chiếu với PreCommittedDecisionRegistry trên chuỗi."
    )

    source_kind = st.radio(
        "Nguồn kiểm toán",
        options=("Nạp Gói kiểm toán JSON", "Tra cứu Decision ID trong DB"),
        horizontal=True,
        key="verify-source-kind",
    )

    candidate: dict[str, Any] | None = None
    if source_kind == "Nạp Gói kiểm toán JSON":
        uploaded = st.file_uploader("Tải tệp JSON kiểm toán", type=["json"], key="verify-upload")
        if uploaded is not None:
            try:
                candidate = parse_audit_bundle(uploaded.getvalue())
                code_value("Decision ID đọc từ tệp", candidate["decision_id"])
            except APP_ERRORS as exc:
                st.error(f"Tệp kiểm toán không hợp lệ: {exc}")
    else:
        recent = store.list_decisions(limit=50)
        default_id = recent[0]["decision_id"] if recent else ""
        entered_id = st.text_input("Decision ID (64 ký tự hex)", value=default_id, key="verify-decision-id").strip().lower()
        if entered_id:
            stored = store.get_decision(entered_id)
            if stored is None:
                candidate = {"decision_id": entered_id, "missing_in_db": True}
            else:
                cfg_row = store.get_config(stored["config_id"])
                candidate = {
                    "record": stored["record"],
                    "canonical_bytes": stored["canonical_bytes"],
                    "record_hash": stored["record_hash"],
                    "decision_id": stored["decision_id"],
                    "config_id": stored["config_id"],
                    "config_hash": cfg_row["config_hash"] if cfg_row else None,
                    "anchor_mode": stored["anchor_mode"],
                    "batch_id": stored["batch_id"],
                    "merkle_proof": stored["merkle_proof"],
                    "tx_hash": stored["tx_hash"],
                }

    simulate_tamper = st.checkbox("Thử giả lập sửa xác suất off-chain (để kiểm chứng phát hiện MISMATCH)", key="simulate-tamper")

    if candidate is not None and st.button("Xác minh cam kết", type="primary", key="verify-v2-btn"):
        if candidate.get("missing_in_db"):
            result = VerificationV2("NOT_FOUND", "Không tìm thấy Decision ID này trong cơ sở dữ liệu.")
        else:
            record_to_check = dict(candidate["record"])
            record_hash_hex = candidate["record_hash"]
            if simulate_tamper:
                record_to_check["risk_probability"] = "0.20000000" if record_to_check["risk_probability"] != "0.20000000" else "0.80000000"
                record_hash_hex = sha256(canonical_serialize(record_to_check)).hexdigest()

            try:
                w3, registry = get_chain_connection(runtime)
                if registry is None:
                    result = VerificationV2("UNAVAILABLE", "Chưa cấu hình manifest hoặc RPC để đối chiếu on-chain.")
                elif candidate.get("anchor_mode") == "BATCHED" or candidate.get("batch_id"):
                    result = verify_batched_record_v2(
                        registry,
                        w3,
                        decision_id=candidate["decision_id"],
                        record_hash_hex=record_hash_hex,
                        config_id=candidate["config_id"],
                        batch_id=candidate["batch_id"] or "",
                        merkle_proof=candidate.get("merkle_proof") or [],
                        expected_config_hash_hex=candidate.get("config_hash"),
                        tx_hash=candidate.get("tx_hash"),
                    )
                else:
                    result = verify_single_record_v2(
                        registry,
                        w3,
                        decision_id=candidate["decision_id"],
                        record_hash_hex=record_hash_hex,
                        config_id=candidate["config_id"],
                        expected_config_hash_hex=candidate.get("config_hash"),
                        tx_hash=candidate.get("tx_hash"),
                    )
            except APP_ERRORS as exc:
                result = VerificationV2("UNAVAILABLE", f"Lỗi RPC hoặc manifest: {exc}")

        st.session_state["last_verify_v2"] = (result, datetime.now(timezone.utc))

    last = st.session_state.get("last_verify_v2")
    if last is not None:
        render_verification_result(last[0], chain_id=runtime["chain_id"], checked_at=last[1])


def main() -> None:
    st.set_page_config(page_title="Super Bells | Kiểm toán tín dụng", layout="wide")
    st.html(Path(__file__).with_name("audit.css"))
    st.html(
        '<header class="audit-hero">'
        '<div class="audit-brand"><span class="brand-mark" aria-hidden="true"></span>Super Bells · Pre-Commitment</div>'
        "<h1>Kiểm toán quyết định tín dụng</h1>"
        "<p>Chấm điểm XGBoost + TreeSHAP, cam kết trước cấu hình và xác minh bằng Merkle Batching trên Sepolia.</p>"
        '<div class="ledger-art" aria-hidden="true"></div>'
        "</header>"
    )

    runtime = resolve_runtime_config()
    store = get_store(runtime["db_target"])
    unlocked = is_operator_unlocked(runtime)

    with st.sidebar:
        st.subheader("Trạng thái hệ thống")
        st.caption(f"Mạng: **{runtime['network_name']}**")
        st.caption(f"Cơ sở dữ liệu: **{store.backend_label}**")
        if runtime["manifest"]:
            addr = runtime["manifest"]["contract_address"]
            st.caption(f"Contract: `{addr[:10]}…{addr[-6:]}`")
            url = etherscan_addr_url(runtime["chain_id"], addr)
            if url:
                st.markdown(f"[Xem Contract trên Etherscan]({url})")
        else:
            st.warning("Chưa có manifest triển khai (`deployments/sepolia_v2.json`).")

        st.divider()
        st.subheader("Quyền vận hành on-chain")
        if runtime["operator_pin"]:
            st.text_input("Mã PIN vận hành", type="password", key="operator_pin_value")
            if unlocked:
                st.success("Đã mở khóa quyền ghi chuỗi.")
            else:
                st.caption("Chấm điểm & Kiểm toán mở tự do. Cần PIN để ghi giao dịch Sepolia.")
        elif runtime["chain_id"] == SEPOLIA_CHAIN_ID:
            st.warning("Chưa đặt OPERATOR_PIN — đã khóa các nút ghi Sepolia.")
        else:
            st.info("Chế độ local/test: quyền ghi đang mở.")

    tab_precommit, tab_scoring, tab_batch, tab_verify = st.tabs(
        ["Cấu hình cam kết", "Chấm điểm & Hồ sơ mới", "Gom lô Merkle", "Kiểm toán công khai"]
    )
    with tab_precommit:
        render_precommit_tab(store, runtime, unlocked)
    with tab_scoring:
        render_scoring_tab(store, runtime, unlocked)
    with tab_batch:
        render_batch_tab(store, runtime, unlocked)
    with tab_verify:
        render_verify_tab(store, runtime)


if __name__ == "__main__":
    main()
