"""
Identity Explore — Usage & Activation — SOTA Live Dashboard
Executive-ready, real-time metrics. Deploy to Streamlit Community Cloud for public access.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass

import streamlit as st
import plotly.graph_objects as go
import pandas as pd

def _inject_snowflake_secrets():
    try:
        if hasattr(st, "secrets") and st.secrets:
            s = st.secrets.get("snowflake", {})
            if s:
                for key, env_var in [
                    ("account", "SNOWFLAKE_ACCOUNT"),
                    ("user", "SNOWFLAKE_USER"),
                    ("password", "SNOWFLAKE_PASSWORD"),
                    ("warehouse", "SNOWFLAKE_WAREHOUSE"),
                    ("database", "SNOWFLAKE_DATABASE"),
                    ("schema", "SNOWFLAKE_SCHEMA"),
                ]:
                    if key in s and s[key]:
                        os.environ.setdefault(env_var, str(s[key]))
                if not os.environ.get("SNOWFLAKE_WAREHOUSE"):
                    os.environ.setdefault("SNOWFLAKE_WAREHOUSE", "RESEARCH_WAREHOUSE")
    except Exception:
        pass

_inject_snowflake_secrets()

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from generate_ie_sota_report import (
    get_conn,
    fetch_all_data,
    get_demo_data,
    to_chart_data,
    to_gold_chart_data_capped,
    compute_baseline_pct,
)

st.set_page_config(
    page_title="Identity Explore — Usage & Activation",
    page_icon="📊",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# SOTA theme — DM Sans, Space Grotesk, premium palette
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,400;0,9..40,500;0,9..40,600;0,9..40,700&family=Space+Grotesk:wght@500;600;700&display=swap');
.stApp { font-family: 'DM Sans', -apple-system, sans-serif; }
code { font-family: 'JetBrains Mono', monospace; }

.hero-strip {
  background: linear-gradient(135deg, #0c1222 0%, #1e293b 35%, #134e4a 70%, #0d9488 100%);
  border-radius: 20px;
  padding: 2rem 2.5rem;
  margin-bottom: 1.5rem;
  color: white;
  box-shadow: 0 20px 60px rgba(15,23,42,0.35), 0 0 0 1px rgba(255,255,255,0.06);
}
.hero-strip .hero-tagline { font-size: 0.7rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.12em; color: rgba(255,255,255,0.75); margin-bottom: 0.5rem; }
.hero-strip .hero-title { font-family: 'Space Grotesk', sans-serif; font-size: 1.6rem; font-weight: 700; letter-spacing: -0.03em; margin-bottom: 0.5rem; }
.hero-strip .hero-sub { font-size: 0.95rem; opacity: 0.94; line-height: 1.6; max-width: 720px; }
.hero-strip .baseline {
  margin-top: 1.25rem;
  padding: 0.9rem 1.2rem;
  background: rgba(255,255,255,0.12);
  border-radius: 12px;
  font-weight: 600;
  font-size: 0.95rem;
  border: 1px solid rgba(255,255,255,0.2);
}
.badge-live {
  display: inline-block;
  padding: 0.3rem 0.7rem;
  animation: pulse 2s ease-in-out infinite;
  border-radius: 999px;
  font-size: 0.72rem;
  font-weight: 700;
  background: rgba(255,255,255,0.22);
  color: white;
  border: 1px solid rgba(255,255,255,0.4);
  margin-left: 0.5rem;
}
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.8; } }

.event-badge { font-size: 0.68rem; font-weight: 600; color: #6d28d9; background: #ede9fe; padding: 0.2em 0.5em; border-radius: 6px; margin-left: 0.35rem; }
.insight-box {
  background: linear-gradient(135deg, #f0fdfa 0%, #ccfbf1 100%);
  border: 1px solid #5eead4;
  border-radius: 12px;
  padding: 1rem 1.25rem;
  margin-top: 1rem;
  font-weight: 600;
  font-size: 0.9rem;
  color: #0f172a;
  box-shadow: 0 2px 8px rgba(13,148,136,0.08);
}
.chart-card {
  background: linear-gradient(180deg, #ffffff 0%, #fafbfc 100%);
  border: 1px solid rgba(13,148,136,0.12);
  border-radius: 16px;
  padding: 1.5rem;
  margin: 1.25rem 0;
  box-shadow: 0 4px 20px rgba(0,0,0,0.04);
}
.footer-meta { font-size: 0.75rem; color: #94a3b8; margin-top: 2rem; padding-top: 1rem; border-top: 1px solid #e2e8f0; }
</style>
""", unsafe_allow_html=True)


def _get_snowflake_secrets():
    """Get Snowflake config from st.secrets. Returns (secrets_dict, debug_msg)."""
    try:
        if not hasattr(st, "secrets") or not st.secrets:
            return None, "st.secrets not available"
        raw = st.secrets.get("snowflake")
        if not isinstance(raw, dict):
            top_keys = list(st.secrets.keys()) if hasattr(st.secrets, "keys") else []
            return None, f"Secrets sections found: {top_keys}. Need [snowflake] with account, user, password, warehouse."
        if not raw:
            return None, "Empty [snowflake] section"
        missing = [k for k in ("account", "user", "password", "warehouse") if not raw.get(k)]
        if missing:
            return None, f"[snowflake] missing: {', '.join(missing)}"
        return {str(k).lower(): str(v) if v is not None else "" for k, v in raw.items()}, None
    except Exception as e:
        return None, f"Secrets error: {e}"


@st.cache_data(ttl=300)
def load_data():
    secrets, debug_msg = _get_snowflake_secrets()
    try:
        conn = get_conn(secrets=secrets)
    except Exception as e:
        return get_demo_data(), True, f"Connection failed: {e}"
    if conn:
        try:
            return fetch_all_data(conn), False, None  # (data, is_demo, error)
        except Exception as e:
            return get_demo_data(), True, str(e)
        finally:
            try:
                conn.close()
            except Exception:
                pass
    return get_demo_data(), True, debug_msg or "Check App settings → Secrets for this app."


def render_dashboard():
    col_refresh, col_meta = st.columns([1, 5])
    with col_refresh:
        if st.button("🔄 Refresh", use_container_width=True, type="primary"):
            load_data.clear()
            st.rerun()

    data, is_demo, conn_error = load_data()
    baseline_pct = compute_baseline_pct(data["page_views"], threshold=5)
    baseline_text = f"{baseline_pct}%" if baseline_pct is not None else "—"
    badge = "DEMO" if is_demo else "LIVE"

    if is_demo:
        msg = "**Demo mode** — Snowflake not configured. Add credentials in Settings → Secrets for live data."
        if conn_error:
            msg += f"\n\nConnection error: `{conn_error}`"
        st.info(msg)

    st.markdown(f"""
    <div class="hero-strip">
      <div class="hero-tagline">Executive Summary <span class="badge-live">{badge}</span></div>
      <div class="hero-title">Activation threshold: 5 page views in 30 days</div>
      <div class="hero-sub">The optimal point where the probability of a block action rises and plateaus. Accounts reaching this threshold are meaningfully engaged.</div>
      <div class="baseline">Current baseline: {baseline_text} of active accounts reach the 5-page-view threshold.</div>
    </div>
    """, unsafe_allow_html=True)

    with st.expander("Product Implications / Next Steps", expanded=True):
        st.markdown("""
        - **Onboarding:** Drive users to 5 page views in their first 30 days.
        - **Measurement:** Adopt 5 page views as the activation KPI.
        - **Cohort:** "Activated" = ≥5 Identity Explore page views (last 30d, Riskified excluded).
        """)

    with st.expander("Methodology / Data Rules"):
        st.markdown("""
        **Account-level, 30-day window.** Riskified excluded. Source: `CONTROL_CENTER_V2_PRODUCTION`.

        **0 bar:** Accounts active in IE in the past year (manual_page_viewed or identity_action_blocked) but 0 of the target action in last 30 days.

        **Events:** `manual_page_viewed`, `identity_action_blocked`, `identity_action_unblocked` (block/unblock: no product_section filter).
        """)

    st.markdown("---")
    st.markdown("### Data Visualizations")

    pv_labels, pv_values = to_chart_data(data["page_views"], "page_views_count", "account_count")
    bl_labels, bl_values = to_chart_data(data["blocking"], "block_actions_count", "account_count")
    ub_labels, ub_values = to_chart_data(data["unblock"], "unblock_actions_count", "account_count")
    gold_labels, gold_values = to_gold_chart_data_capped(data["gold"], cap_at=15)

    _chart_opts = dict(height=380, margin=dict(t=24, b=50, l=50, r=24), template="plotly_white", showlegend=False, font=dict(family="DM Sans, sans-serif", size=11), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")

    st.markdown("**Chart 1: Page views by count** <span class='event-badge'>manual_page_viewed</span>", unsafe_allow_html=True)
    st.caption("Distribution of accounts by page-view count (last 30d). 0 = churned.")
    fig1 = go.Figure(go.Bar(x=pv_labels, y=pv_values, marker_color="rgba(13,148,136,0.75)", marker_line_color="rgba(13,148,136,0.4)", marker_line_width=1))
    fig1.update_layout(**_chart_opts, xaxis_title="", yaxis_title="Accounts", xaxis_tickangle=-45)
    st.plotly_chart(fig1, use_container_width=True)
    st.markdown('<p class="insight-box">Insight: Most accounts have few page views; long tail. Use to size segments.</p>', unsafe_allow_html=True)

    st.markdown("**Chart 2: Block actions by count** <span class='event-badge'>identity_action_blocked</span>", unsafe_allow_html=True)
    st.caption("Distribution by block actions (last 30d). 0 = churned blockers.")
    fig2 = go.Figure(go.Bar(x=bl_labels, y=bl_values, marker_color="rgba(71,85,105,0.75)", marker_line_color="rgba(71,85,105,0.4)", marker_line_width=1))
    fig2.update_layout(**_chart_opts, xaxis_title="", yaxis_title="Accounts", xaxis_tickangle=-45)
    st.plotly_chart(fig2, use_container_width=True)
    st.markdown('<p class="insight-box">Insight: Majority have 0 blocks; focus on 1–5 for engagement.</p>', unsafe_allow_html=True)

    st.markdown("**Chart 3: Unblock actions by count** <span class='event-badge'>identity_action_unblocked</span>", unsafe_allow_html=True)
    st.caption("Distribution by unblock actions (last 30d). 0 = churned unblockers.")
    fig3 = go.Figure(go.Bar(x=ub_labels, y=ub_values, marker_color="rgba(109,40,217,0.75)", marker_line_color="rgba(109,40,217,0.4)", marker_line_width=1))
    fig3.update_layout(**_chart_opts, xaxis_title="", yaxis_title="Accounts", xaxis_tickangle=-45)
    st.plotly_chart(fig3, use_container_width=True)
    st.markdown('<p class="insight-box">Insight: Unblock is rarer than block.</p>', unsafe_allow_html=True)

    st.markdown("**Chart 4: % with block by page-view count (Activation threshold)**")
    st.caption("Capped at 15+ to smooth volatility. Plateau = activation threshold.")
    fig4 = go.Figure(go.Scatter(x=gold_labels, y=gold_values, mode="lines+markers", line=dict(color="#0d9488", width=2.5), marker=dict(size=7, color="#0d9488", line=dict(width=1, color="white"))))
    fig4.update_layout(**_chart_opts, xaxis_title="", yaxis_title="% with block", yaxis_range=[0, 100], yaxis_tickformat=".0f", yaxis_ticksuffix="%")
    st.plotly_chart(fig4, use_container_width=True)
    st.markdown('<p class="insight-box">Insight: Big jump then plateau = activation number. Set threshold from this chart.</p>', unsafe_allow_html=True)

    data_source = "Demo data" if is_demo else "Real data from Snowflake"
    st.markdown(f'<p class="footer-meta">Identity Explore — Usage & Activation · Last refresh: {datetime.now().strftime("%Y-%m-%d %H:%M")} · {data_source}</p>', unsafe_allow_html=True)


if __name__ == "__main__":
    render_dashboard()
