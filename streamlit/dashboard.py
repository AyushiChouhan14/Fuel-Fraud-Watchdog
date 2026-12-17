"""
Fuel-Fraud Watchdog — Streamlit UI (truck ID only).

Optional: POST high-risk results to an n8n webhook to email the fleet manager.

Run from project root:
  streamlit run streamlit/dashboard.py

(Use dashboard.py — not app.py — so Python can import the backend `app` package.)

Env (optional): N8N_ALERT_WEBHOOK_URL — full production URL from n8n
  (e.g. http://127.0.0.1:5678/webhook/streamlit-fleet-alert)
"""

from __future__ import annotations

import json
import os

import requests
import streamlit as st

from app.tms import resolve_default_swipe_coords

DEFAULT_BASE = "http://127.0.0.1:8000"
DEFAULT_N8N_WEBHOOK = os.getenv("N8N_ALERT_WEBHOOK_URL", "")

DEFAULT_CARD_LAST4 = "4242"
DEFAULT_AMOUNT_USD = 250.0


def build_request_body(truck_id: str) -> dict:
    lat, lon = resolve_default_swipe_coords(truck_id)
    return {
        "truck_id": truck_id.strip(),
        "swipe_lat": lat,
        "swipe_lon": lon,
        "card_last4": DEFAULT_CARD_LAST4,
        "amount_usd": DEFAULT_AMOUNT_USD,
    }


def call_api(
    base_url: str,
    path: str,
    *,
    json_body: dict | None = None,
    timeout: int = 130,
) -> dict:
    url = f"{base_url.rstrip('/')}{path}"
    try:
        if json_body is not None:
            r = requests.post(url, json=json_body, timeout=timeout)
        else:
            r = requests.post(url, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.ConnectionError as e:
        raise ConnectionError(
            f"Cannot reach backend at {url}. Is uvicorn running on the right host/port?"
        ) from e
    except requests.exceptions.Timeout as e:
        raise TimeoutError("Request timed out (Ollama or Chroma may be slow on first call).") from e
    except requests.exceptions.HTTPError as e:
        detail = ""
        try:
            detail = r.text
        except Exception:
            pass
        raise RuntimeError(f"HTTP {r.status_code}: {detail or r.reason}") from e


def post_n8n_fleet_alert(webhook_url: str, assessment: dict, timeout: int = 60) -> dict:
    """
    POST assessment JSON to n8n webhook. n8n should run Email → Respond to Webhook.
    Returns parsed JSON from n8n response if any.
    """
    url = webhook_url.strip()
    if not url:
        raise ValueError("n8n webhook URL is empty.")
    payload = {**assessment, "source": "streamlit"}
    try:
        r = requests.post(url, json=payload, timeout=timeout)
        r.raise_for_status()
        try:
            return r.json() if r.content else {}
        except ValueError:
            return {"raw": r.text[:500]}
    except requests.exceptions.ConnectionError as e:
        raise ConnectionError(
            f"Cannot reach n8n at {url}. Is n8n running and the workflow active?"
        ) from e
    except requests.exceptions.Timeout as e:
        raise TimeoutError("n8n request timed out.") from e
    except requests.exceptions.HTTPError as e:
        detail = ""
        try:
            detail = r.text
        except Exception:
            pass
        raise RuntimeError(f"n8n HTTP {r.status_code}: {detail or r.reason}") from e


def check_health(base_url: str) -> tuple[bool, str]:
    url = f"{base_url.rstrip('/')}/health"
    try:
        r = requests.get(url, timeout=5)
        r.raise_for_status()
        data = r.json()
        if data.get("status") == "ok":
            return True, "Backend is healthy"
        return False, f"Unexpected response: {data}"
    except requests.exceptions.RequestException as e:
        return False, str(e)


def should_offer_fleet_mail(assessment: dict) -> bool:
    """High-risk / fraud: show option to notify fleet via n8n."""
    if assessment.get("fraud") is True:
        return True
    level = str(assessment.get("risk_level", "")).upper()
    return level == "HIGH"


def risk_level_badge(level: str) -> str:
    level = (level or "UNKNOWN").upper()
    styles = {
        "LOW": ("#d4edda", "#155724", "🟢"),
        "MEDIUM": ("#fff3cd", "#856404", "🟠"),
        "HIGH": ("#f8d7da", "#721c24", "🔴"),
    }
    bg, fg, icon = styles.get(level, ("#e2e3e5", "#383d41", "⚪"))
    return (
        f'<span style="background-color:{bg};color:{fg};padding:6px 14px;'
        f'border-radius:8px;font-weight:700;display:inline-block;">'
        f"{icon} {level}</span>"
    )


def render_results(data: dict) -> None:
    risk_score = data.get("risk_score")
    risk_level_val = data.get("risk_level", "UNKNOWN")
    fraud = data.get("fraud")
    distance_km = data.get("distance_km")
    confidence = data.get("confidence")
    anomaly = data.get("anomaly_type", "—")
    reason = data.get("reason", "—")
    hist = data.get("historical_context")
    neighbors = data.get("historical_good_neighbors")

    st.markdown(risk_level_badge(str(risk_level_val)), unsafe_allow_html=True)
    st.markdown("")

    if fraud is True:
        st.markdown(
            '<div style="background-color:#f8d7da;border:1px solid #f5c6cb;'
            'color:#721c24;padding:12px 16px;border-radius:8px;font-weight:600;">'
            "🚨 Fraud Detected</div>",
            unsafe_allow_html=True,
        )
    elif fraud is False:
        st.markdown(
            '<div style="background-color:#d4edda;border:1px solid #c3e6cb;'
            'color:#155724;padding:12px 16px;border-radius:8px;font-weight:600;">'
            "✅ No Fraud Detected</div>",
            unsafe_allow_html=True,
        )

    st.markdown("### 📊 Metrics")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("Risk Score", f"{risk_score:.4f}" if risk_score is not None else "—")
    with c2:
        st.metric("Distance (km)", f"{distance_km:.3f}" if distance_km is not None else "—")
    with c3:
        st.metric("Confidence", f"{confidence:.2f}" if confidence is not None else "—")

    st.markdown("### 📋 Assessment details")
    col_a, col_b = st.columns(2)
    with col_a:
        st.write("**Anomaly type**")
        st.info(anomaly if anomaly else "—")
    with col_b:
        st.write("**Historical neighbors**")
        st.write(neighbors if neighbors is not None else "0")

    st.markdown("**Reason**")
    st.write(reason if reason else "—")

    st.markdown("**Historical context**")
    if hist:
        st.code(hist, language=None)
    else:
        st.caption("No historical context returned.")

    with st.expander("View Full Response"):
        st.code(json.dumps(data, indent=2, default=str), language="json")


def render_n8n_fleet_section(assessment: dict, n8n_webhook_url: str) -> None:
    """Checkbox + button to trigger n8n email workflow."""
    st.divider()
    st.subheader("📧 Fleet manager (via n8n)")
    st.caption(
        "When fraud is likely, you can send this assessment through **n8n** "
        "(SMTP email node). Paste your **production webhook URL** from the n8n workflow."
    )

    if not n8n_webhook_url.strip():
        st.warning(
            "Set **n8n alert webhook URL** in the sidebar (or env `N8N_ALERT_WEBHOOK_URL`)."
        )
        return

    rid = str(assessment.get("request_id", "unknown"))
    confirm = st.checkbox(
        "I want to send an email alert to the fleet manager through n8n",
        key=f"n8n_send_confirm_{rid}",
    )
    if not confirm:
        return

    if st.button("📨 Send alert via n8n", type="primary", key=f"n8n_send_btn_{rid}"):
        try:
            with st.spinner("Calling n8n webhook..."):
                resp = post_n8n_fleet_alert(n8n_webhook_url, assessment)
            st.success("n8n accepted the request. Check the fleet manager inbox (and n8n execution log).")
            if resp:
                with st.expander("n8n response"):
                    st.json(resp)
        except (ValueError, ConnectionError, TimeoutError, RuntimeError) as e:
            st.error(f"**n8n error:** {e}")


def main() -> None:
    st.set_page_config(
        page_title="Fuel Fraud Watchdog",
        page_icon="⛽",
        layout="wide",
    )

    with st.sidebar:
        st.header("⚙️ Settings")
        base_url = st.text_input("API base URL", value=DEFAULT_BASE, help="FastAPI root")
        n8n_webhook_url = st.text_input(
            "n8n alert webhook URL",
            value=DEFAULT_N8N_WEBHOOK,
            type="default",
            help="Production URL from n8n: Webhook node on workflow 'Streamlit fleet alert'",
            placeholder="http://127.0.0.1:5678/webhook/streamlit-fleet-alert",
        )

        ok, msg = check_health(base_url)
        if ok:
            st.success(f"🟢 {msg}")
        else:
            st.error(f"🔴 Backend: {msg}")

        st.divider()
        st.markdown("### ℹ️ How it works")
        st.markdown(
            """
            - Enter **truck ID** → app calls FastAPI `POST /webhook/fuel-swipe` with preset swipe data.
            - If result is **fraud** or **HIGH** risk, you can optionally **Send alert via n8n** (needs webhook URL + active workflow with SMTP).
            """
        )

    st.title("⛽ Fuel Fraud Watchdog")
    st.markdown(
        "Real-time fuel card fraud detection: compare swipes to truck GPS, "
        "get risk score, fraud flag, and explanation from your FastAPI backend."
    )

    with st.form("check_form"):
        st.subheader("Check a truck")
        truck_id = st.text_input(
            "Truck ID",
            value="TRK-DEMO-FAR",
            placeholder="e.g. TRK-DEMO-FAR or TRK-001",
            help="Swipe location is filled automatically (not shown).",
        )
        submitted = st.form_submit_button("🔍 Check Fraud", type="primary", use_container_width=True)

    if submitted:
        if not truck_id.strip():
            st.warning("Please enter a truck_id.")
        else:
            payload = build_request_body(truck_id)
            try:
                with st.spinner("Analyzing swipe..."):
                    result = call_api(base_url, "/webhook/fuel-swipe", json_body=payload)
                st.session_state["last_assessment"] = result
            except (ConnectionError, TimeoutError, RuntimeError) as e:
                st.error(f"**API error:** {e}")
                st.session_state.pop("last_assessment", None)

    assessment = st.session_state.get("last_assessment")
    if assessment:
        render_results(assessment)
        if should_offer_fleet_mail(assessment):
            render_n8n_fleet_section(assessment, n8n_webhook_url)


main()
