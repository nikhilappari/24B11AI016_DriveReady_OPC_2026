from __future__ import annotations

import base64
import json
import os
from datetime import date
from pathlib import Path

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from customer_ui import render_customer_storefront
from database import DEFAULT_DB_PATH, SupermarketDB
from team import run_supermarket_request

_FAVICON_PATH = Path(__file__).parent / "assets" / "supermart_agent_icon.png"

st.set_page_config(
    page_title="Supermart AI AGENT — Supermarket Operations Console",
    page_icon=str(_FAVICON_PATH) if _FAVICON_PATH.is_file() else ":material/shopping_cart:",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- Enterprise SaaS Design System (Inter Typography & Consistent Surfaces) ---
st.html(
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">'
)
st.markdown(
    """
    <style>

    /* Global Inter Typography */
    html, body, .stApp {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
        color: #1E293B;
    }
    .stApp {
        background-color: #F8FAFC;
    }
    p, li, .stMarkdown p, .stMarkdown li {
        font-size: 17px;
        line-height: 1.6;
        color: #1E293B;
    }
    button p, button span, button div, button svg {
        color: inherit !important;
        fill: currentColor !important;
    }
    h2, h3, [data-testid="stHeadingWithActionElements"] h2, [data-testid="stHeadingWithActionElements"] h3 {
        font-family: 'Inter', sans-serif !important;
        font-size: 25px !important;
        font-weight: 600 !important;
        color: #0F172A !important;
        letter-spacing: -0.015em;
        margin-bottom: 0.85rem;
    }

    /* Eliminate Streamlit full-screen fade/blanking on reruns */
    [data-stale="true"],
    .stApp [data-testid="stAppViewBlockContainer"] [data-stale="true"] {
        opacity: 1 !important;
        transition: none !important;
    }

    /* Smooth 180ms fade & slide transition for active workspace content */
    @keyframes sectionFadeIn {
        from { opacity: 0.72; transform: translateY(4px); }
        to   { opacity: 1;    transform: translateY(0); }
    }
    .st-key-workspace_content {
        animation: sectionFadeIn 180ms cubic-bezier(0.16, 1, 0.3, 1);
    }

    /* Hide default Streamlit chrome */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header[data-testid="stHeader"] {background: rgba(248, 250, 252, 0.88); backdrop-filter: blur(8px);}

    /* Page container spacing — expands to full screen when sidebar collapses */
    .block-container {
        padding-top: 2.5rem;
        padding-bottom: 3rem;
        padding-left: 2.25rem;
        padding-right: 2.25rem;
        max-width: 100% !important;
        width: 100% !important;
    }

    /* Always keep sidebar collapse (<<) and expand (>>) buttons visible */
    [data-testid="stSidebarCollapseButton"],
    [data-testid="stSidebarCollapseButton"] button {
        visibility: visible !important;
        opacity: 1 !important;
        color: #F8FAFC !important;
    }
    [data-testid="stSidebarCollapseButton"] button:hover {
        background-color: #1E293B !important;
        color: #FFFFFF !important;
    }
    [data-testid="collapsedControl"],
    [data-testid="stExpandSidebarButton"],
    [data-testid="stExpandSidebarButton"] button {
        visibility: visible !important;
        opacity: 1 !important;
        color: #0F172A !important;
        background-color: #FFFFFF !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 8px !important;
        z-index: 999999 !important;
    }

    /* Dark Navy Enterprise Sidebar */
    section[data-testid="stSidebar"] {
        background-color: #0F172A;
        color: #F8FAFC;
        border-right: 1px solid #1E293B;
    }
    section[data-testid="stSidebar"][aria-expanded="true"] {
        min-width: 300px;
    }
    section[data-testid="stSidebar"][aria-expanded="false"] {
        min-width: 0 !important;
        width: 0 !important;
        border-right: none !important;
    }
    section[data-testid="stSidebar"] *:not([data-testid="stIconMaterial"]) {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    }
    .sb-brand-card {
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 4px 0 8px 0;
    }
    .sb-logo {
        width: 40px;
        height: 40px;
        border-radius: 10px;
        background-color: #1E293B;
        border: 1px solid #334155;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .sb-brand {
        font-size: 24px;
        font-weight: 700;
        color: #F8FAFC;
        letter-spacing: -0.02em;
        line-height: 1.2;
    }
    .sb-sub {
        font-size: 14.5px;
        color: #94A3B8;
        margin-top: 2px;
    }
    .sb-loc-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background-color: #1E293B;
        border: 1px solid #334155;
        border-radius: 999px;
        padding: 4px 11px;
        font-size: 13.5px;
        font-weight: 500;
        color: #CBD5E1 !important;
        margin-top: 6px;
    }
    .sb-group-label {
        font-size: 13.5px;
        font-weight: 600;
        color: #94A3B8 !important;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        margin: 4px 0 10px 0;
    }
    .sb-panel {
        background-color: #1E293B;
        border: 1px solid #334155;
        border-radius: 10px;
        padding: 13px 15px;
        margin-top: 10px;
    }
    .sb-panel-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        font-size: 14px;
        line-height: 1.45;
    }
    .sb-panel-row + .sb-panel-row {
        margin-top: 10px;
        padding-top: 10px;
        border-top: 1px solid #334155;
    }
    .sb-muted {
        color: #94A3B8 !important;
        font-size: 13px;
    }
    .sb-model-val {
        color: #F8FAFC !important;
        font-size: 13px;
        font-weight: 600;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .sb-status-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-size: 13px;
        font-weight: 600;
        white-space: nowrap;
    }
    .sb-dot-ok {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background-color: #22C55E;
        display: inline-block;
        flex-shrink: 0;
    }
    .sb-dot-err {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background-color: #EF4444;
        display: inline-block;
        flex-shrink: 0;
    }
    .sb-agent-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 10px 2px;
        border-bottom: 1px solid #1E293B;
    }
    .sb-agent-row:last-child {
        border-bottom: none;
    }
    .sb-agent-left {
        display: flex;
        align-items: center;
        gap: 9px;
        font-size: 15.5px;
        font-weight: 500;
        color: #F8FAFC !important;
        white-space: nowrap;
    }
    .sb-agent-state {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-size: 13.5px;
        font-weight: 600;
        color: #22C55E !important;
        white-space: nowrap;
    }
    section[data-testid="stSidebar"] .stSelectbox label p,
    section[data-testid="stSidebar"] [data-testid="stRadio"] label p,
    section[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] p,
    section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {
        font-size: 15.5px !important;
        font-weight: 500 !important;
        color: #F1F5F9 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p,
    section[data-testid="stSidebar"] .stMarkdown p {
        font-size: 14px !important;
        color: #CBD5E1 !important;
    }
    section[data-testid="stSidebar"] hr {
        border-color: #1E293B;
        margin: 14px 0;
    }
    section[data-testid="stSidebar"] .stButton button {
        background-color: #1E293B !important;
        color: #F8FAFC !important;
        border: 1px solid #334155 !important;
        border-radius: 8px;
        font-size: 14.5px;
        font-weight: 600;
        padding: 0.55rem 0.9rem;
        transition: background-color 0.15s ease, border-color 0.15s ease;
    }
    section[data-testid="stSidebar"] .stButton button * {
        background-color: transparent !important;
        border-color: transparent !important;
        color: #F8FAFC !important;
    }
    section[data-testid="stSidebar"] .stButton button:hover {
        background-color: #3B82F6 !important;
        border-color: #3B82F6 !important;
        color: #FFFFFF !important;
    }
    section[data-testid="stSidebar"] .stButton button:hover * {
        color: #FFFFFF !important;
    }

    /* Top Dashboard Header */
    .topbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 18px;
        background: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 14px;
        padding: 22px 28px;
        margin-bottom: 22px;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    }
    .topbar-title {
        font-size: 32px;
        font-weight: 700;
        color: #0F172A;
        margin: 0;
        line-height: 1.25;
        letter-spacing: -0.025em;
    }
    .topbar-sub {
        font-size: 16.5px;
        font-weight: 400;
        color: #475569;
        margin-top: 4px;
    }
    .badge-row {
        display: flex;
        gap: 10px;
        align-items: center;
        flex-wrap: wrap;
    }
    .live-pill {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        background: #ECFDF5;
        color: #065F46;
        border: 1px solid #A7F3D0;
        padding: 7px 14px;
        border-radius: 999px;
        font-size: 13.5px;
        font-weight: 600;
        white-space: nowrap;
    }
    .live-dot {
        width: 8px;
        height: 8px;
        background: #10B981;
        border-radius: 50%;
        display: inline-block;
    }
    .mode-pill {
        background: #EFF6FF;
        color: #1E3A8A;
        border: 1px solid #BFDBFE;
        padding: 7px 14px;
        border-radius: 999px;
        font-size: 13.5px;
        font-weight: 600;
        white-space: nowrap;
    }

    /* Enterprise KPI Cards */
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 22px 24px;
        min-height: 136px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        border-top: 3px solid #059669;
    }
    .kpi-card.warn { border-top-color: #D97706; }
    .kpi-card.danger { border-top-color: #DC2626; }
    .kpi-card.info { border-top-color: #2563EB; }
    .kpi-label {
        font-size: 15.5px;
        font-weight: 500;
        color: #475569;
        line-height: 1.3;
    }
    .kpi-value {
        font-size: 34px;
        font-weight: 700;
        color: #0F172A;
        line-height: 1.15;
        margin: 6px 0 4px 0;
        font-variant-numeric: tabular-nums;
        letter-spacing: -0.02em;
    }
    .kpi-foot {
        font-size: 14.5px;
        font-weight: 400;
        color: #64748B;
    }

    /* Enterprise Pill Navigation Bar */
    .st-key-saas_nav_bar {
        border-bottom: 1px solid #CBD5E1;
        padding-bottom: 18px;
        margin-bottom: 24px;
    }
    .st-key-saas_nav_bar div[data-testid="stHorizontalBlock"] {
        gap: 10px;
        flex-wrap: wrap;
    }
    .st-key-saas_nav_bar button p {
        font-size: 16.5px !important;
        font-weight: 600 !important;
        line-height: 1.3 !important;
    }
    .st-key-saas_nav_bar button [data-testid="stIconMaterial"] {
        font-size: 19px !important;
    }
    .st-key-saas_nav_bar button[kind="secondary"],
    .st-key-saas_nav_bar [data-testid="stBaseButton-secondary"] {
        background-color: #F1F5F9 !important;
        color: #111827 !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 999px;
        padding: 0.65rem 1.15rem;
        font-size: 16.5px !important;
        font-weight: 600;
        letter-spacing: -0.01em;
        transition: background-color 0.18s ease, color 0.18s ease, border-color 0.18s ease;
        white-space: nowrap;
    }
    .st-key-saas_nav_bar button[kind="secondary"] *,
    .st-key-saas_nav_bar [data-testid="stBaseButton-secondary"] * {
        color: #111827 !important;
    }
    .st-key-saas_nav_bar button[kind="secondary"]:hover,
    .st-key-saas_nav_bar [data-testid="stBaseButton-secondary"]:hover {
        background-color: #E2E8F0 !important;
        color: #111827 !important;
        border-color: #CBD5E1 !important;
    }
    .st-key-saas_nav_bar button[kind="primary"],
    .st-key-saas_nav_bar [data-testid="stBaseButton-primary"] {
        background-color: #111827 !important;
        color: #FFFFFF !important;
        border: 1px solid #111827 !important;
        border-radius: 999px;
        padding: 0.65rem 1.15rem;
        font-size: 16.5px !important;
        font-weight: 600;
        letter-spacing: -0.01em;
        box-shadow: 0 2px 6px rgba(17, 24, 39, 0.2);
        transition: background-color 0.18s ease, box-shadow 0.18s ease;
        white-space: nowrap;
    }
    .st-key-saas_nav_bar button[kind="primary"] *,
    .st-key-saas_nav_bar [data-testid="stBaseButton-primary"] * {
        color: #FFFFFF !important;
    }
    .st-key-saas_nav_bar button[kind="primary"]:hover,
    .st-key-saas_nav_bar [data-testid="stBaseButton-primary"]:hover {
        background-color: #1E293B !important;
        border-color: #1E293B !important;
        color: #FFFFFF !important;
    }

    /* Product Catalog & Quantity Controls */
    .st-key-pos_catalog_list [data-testid="stVerticalBlockBorderWrapper"] {
        padding: 18px 20px !important;
        border-radius: 12px !important;
        border: 1px solid #E2E8F0 !important;
        background-color: #FFFFFF;
        margin-bottom: 6px;
    }
    .prod-name {
        font-size: 18px;
        font-weight: 600;
        color: #0F172A;
        line-height: 1.35;
        margin-bottom: 6px;
    }
    .prod-meta {
        font-size: 15.5px;
        color: #475569;
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 8px;
        padding-bottom: 4px;
    }
    .prod-sku {
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        font-size: 14px;
        background: #F1F5F9;
        color: #334155;
        padding: 3px 8px;
        border-radius: 6px;
    }
    .stock-pill-ok {
        font-size: 14px;
        font-weight: 600;
        background: #ECFDF5;
        color: #065F46;
        padding: 3px 10px;
        border-radius: 999px;
        display: inline-block;
    }
    .stock-pill-low {
        font-size: 14px;
        font-weight: 600;
        background: #FEF2F2;
        color: #B91C1C;
        padding: 3px 10px;
        border-radius: 999px;
        display: inline-block;
    }
    .prod-price-main {
        font-size: 18.5px;
        font-weight: 700;
        color: #0F172A;
        font-variant-numeric: tabular-nums;
    }
    .prod-price-unit {
        font-size: 14.5px;
        color: #64748B;
    }

    .st-key-pos_catalog_list [data-testid="stNumberInput"] button {
        display: none;
    }
    .st-key-pos_catalog_list [data-testid="stNumberInput"] input {
        text-align: center;
        font-size: 15.5px;
        font-weight: 600;
        padding: 0.45rem 0.4rem;
        background-color: #FFFFFF;
        border-radius: 8px;
        color: #0F172A;
    }
    .st-key-pos_catalog_list button[kind="secondary"],
    .st-key-pos_catalog_list [data-testid="stBaseButton-secondary"] {
        background-color: #FFFFFF !important;
        color: #111827 !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 8px;
        padding: 0.45rem 0.55rem;
        font-size: 15px;
        font-weight: 600;
        white-space: nowrap;
    }
    .st-key-pos_catalog_list button[kind="secondary"] *,
    .st-key-pos_catalog_list [data-testid="stBaseButton-secondary"] * {
        color: #111827 !important;
    }
    .st-key-pos_catalog_list button[kind="secondary"]:hover,
    .st-key-pos_catalog_list [data-testid="stBaseButton-secondary"]:hover {
        background-color: #F1F5F9 !important;
        border-color: #94A3B8 !important;
        color: #111827 !important;
    }
    .st-key-pos_catalog_list button[kind="primary"],
    .st-key-pos_catalog_list [data-testid="stBaseButton-primary"] {
        background-color: #111827 !important;
        color: #FFFFFF !important;
        border: 1px solid #111827 !important;
        border-radius: 8px;
        padding: 0.4rem 0.7rem;
        font-size: 14px;
        font-weight: 600;
        white-space: nowrap;
    }
    .st-key-pos_catalog_list button[kind="primary"] *,
    .st-key-pos_catalog_list [data-testid="stBaseButton-primary"] * {
        color: #FFFFFF !important;
    }
    .st-key-pos_catalog_list button[kind="primary"]:hover,
    .st-key-pos_catalog_list [data-testid="stBaseButton-primary"]:hover {
        background-color: #1E293B !important;
        border-color: #1E293B !important;
        color: #FFFFFF !important;
    }

    /* Supervisor Quick-Action Card Buttons */
    .st-key-sup_action_bar button[kind="secondary"],
    .st-key-sup_action_bar [data-testid="stBaseButton-secondary"] {
        background-color: #FFFFFF !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 10px !important;
        padding: 0.72rem 1rem !important;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
        transition: background-color 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
    }
    .st-key-sup_action_bar button p {
        font-size: 16px !important;
        font-weight: 600 !important;
        color: #0F172A !important;
    }
    .st-key-sup_action_bar button [data-testid="stIconMaterial"] {
        font-size: 20px !important;
        color: #2563EB !important;
    }
    .st-key-sup_action_bar button[kind="secondary"]:hover,
    .st-key-sup_action_bar [data-testid="stBaseButton-secondary"]:hover {
        background-color: #EFF6FF !important;
        border-color: #3B82F6 !important;
        box-shadow: 0 2px 6px rgba(37, 99, 235, 0.12);
    }
    .st-key-sup_action_bar button[kind="secondary"]:hover p {
        color: #1E3A8A !important;
    }

    /* Global Buttons, Expanders, Inputs & Tables */
    .stButton > button {
        border-radius: 8px;
        font-size: 15.5px;
        font-weight: 600;
        transition: all 0.15s ease;
    }
    .stButton > button p {
        font-size: 15.5px !important;
        font-weight: 600 !important;
    }
    .stButton > button[kind="primary"],
    .stButton > [data-testid="stBaseButton-primary"] {
        background-color: #111827 !important;
        border: 1px solid #111827 !important;
        color: #FFFFFF !important;
    }
    .stButton > button[kind="primary"] *,
    .stButton > [data-testid="stBaseButton-primary"] * {
        color: #FFFFFF !important;
    }
    .stButton > button[kind="primary"]:hover,
    .stButton > [data-testid="stBaseButton-primary"]:hover,
    .stButton > button[kind="primary"]:focus,
    .stButton > button[kind="primary"]:active {
        background-color: #1E293B !important;
        border-color: #1E293B !important;
        color: #FFFFFF !important;
    }
    .stButton > button[kind="secondary"],
    .stButton > [data-testid="stBaseButton-secondary"] {
        background-color: #FFFFFF !important;
        border: 1px solid #CBD5E1 !important;
        color: #1F2937 !important;
    }
    .stButton > button[kind="secondary"] *,
    .stButton > [data-testid="stBaseButton-secondary"] * {
        color: #1F2937 !important;
    }
    .stButton > button[kind="secondary"]:hover,
    .stButton > [data-testid="stBaseButton-secondary"]:hover,
    .stButton > button[kind="secondary"]:focus {
        background-color: #F1F5F9 !important;
        border-color: #94A3B8 !important;
        color: #111827 !important;
    }
    .stButton > button:disabled {
        background-color: #E2E8F0 !important;
        border-color: #CBD5E1 !important;
        color: #64748B !important;
        opacity: 0.85 !important;
    }
    .stButton > button:disabled * {
        color: #64748B !important;
    }
    div[data-testid="stExpander"] {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
    }
    [data-testid="stDataFrame"] {
        font-size: 14px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


ENV_PATH = Path(__file__).parent / ".env"


def _load_env_file() -> None:
    if not ENV_PATH.is_file():
        return
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        k, v = stripped.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v


def _save_groq_key_to_env(key: str) -> None:
    lines: list[str] = []
    if ENV_PATH.is_file():
        lines = [
            ln for ln in ENV_PATH.read_text(encoding="utf-8").splitlines()
            if not ln.strip().startswith("GROQ_API_KEY=")
        ]
    lines.append(f"GROQ_API_KEY={key.strip()}")
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ["GROQ_API_KEY"] = key.strip()


if "GROQ_API_KEY" not in os.environ:
    _load_env_file()


@st.cache_resource
def _get_cached_db(db_path: str) -> SupermarketDB:
    return SupermarketDB(Path(db_path))


def get_db_path() -> str:
    return os.environ.get("SUPERMARKET_DB_PATH", str(DEFAULT_DB_PATH))


def get_db() -> SupermarketDB:
    return _get_cached_db(get_db_path())


db = get_db()

if "data_version" not in st.session_state:
    st.session_state.data_version = 0


def _bump_version() -> None:
    st.session_state.data_version = st.session_state.get("data_version", 0) + 1


@st.cache_resource(ttl=30, max_entries=8)
def _cached_metrics(db_path: str, version: int) -> dict:
    return _get_cached_db(db_path).get_dashboard_metrics()


@st.cache_resource(ttl=30, max_entries=8)
def _cached_stock(db_path: str, version: int) -> list:
    return _get_cached_db(db_path).get_stock()


@st.cache_resource(ttl=30, max_entries=8)
def _cached_expiry(db_path: str, version: int) -> list:
    return _get_cached_db(db_path).check_expiry(within_days=2)


@st.cache_resource(ttl=30, max_entries=8)
def _cached_sales(db_path: str, version: int) -> dict:
    return _get_cached_db(db_path).get_sales_data(days=1)


@st.cache_resource(ttl=30, max_entries=8)
def _cached_pos(db_path: str, version: int) -> list:
    return _get_cached_db(db_path).get_purchase_orders()


@st.cache_resource(ttl=30, max_entries=8)
def _cached_logs(db_path: str, version: int) -> list:
    return _get_cached_db(db_path).get_audit_log(limit=100)


@st.cache_resource(ttl=30, max_entries=8)
def _cached_deals(db_path: str, version: int) -> list:
    return _get_cached_db(db_path).get_fresh_deals()

if "sm_messages" not in st.session_state:
    st.session_state.sm_messages = [
        {
            "role": "assistant",
            "content": (
                "Welcome to **Supermart AI AGENT**. I am your **Supervisor Agent** coordinating **Inventory**, **Expiry**, "
                "**Sales**, and **Procurement** agents in real time. Scan items in the **Billing Counter (POS)** tab "
                "or run any supervisor workflow below."
            ),
            "trace": [],
            "done": [],
        }
    ]

if "pos_cart" not in st.session_state:
    st.session_state.pos_cart = {}

if "last_checkout" not in st.session_state:
    st.session_state.last_checkout = None


def _run_prompt(prompt: str, model_name: str) -> None:
    st.session_state.sm_messages.append({"role": "user", "content": prompt, "trace": [], "done": []})
    api_key = os.environ.get("GROQ_API_KEY", "").strip() or None

    with st.spinner("Supervisor coordinating agents..."):
        res = run_supermarket_request(
            message=prompt,
            db=db,
            groq_api_key=api_key,
            model_name=model_name,
            thread_id="streamlit-session",
        )
    st.session_state.sm_messages.append(
        {
            "role": "assistant",
            "content": res.get("reply", "Task completed."),
            "trace": res.get("trace", []),
            "done": res.get("done", []),
        }
    )
    _bump_version()


def _add_to_cart(sku: str, qty: int = 1) -> None:
    current = st.session_state.pos_cart.get(sku, 0)
    st.session_state.pos_cart[sku] = current + qty


def _dec_qty(qty_key: str) -> None:
    st.session_state[qty_key] = max(1, int(st.session_state.get(qty_key, 1)) - 1)


def _inc_qty(qty_key: str) -> None:
    st.session_state[qty_key] = int(st.session_state.get(qty_key, 1)) + 1


def _handle_add_stock(sku: str, name: str, unit: str, current_stock: int, current_expiry: str, qty_key: str) -> None:
    qty = max(1, int(st.session_state.get(qty_key, 1)))
    st.session_state.pending_stock_add = {
        "sku": sku,
        "name": name,
        "unit": unit,
        "current_stock": current_stock,
        "current_expiry": current_expiry,
        "qty": qty,
        "qty_key": qty_key,
    }


@st.dialog("Confirm Stock Addition")
def _confirm_stock_dialog(pending: dict) -> None:
    new_total = pending["current_stock"] + pending["qty"]
    st.markdown(
        f"Add **{pending['qty']} {pending['unit']}** to **{pending['name']}** (`{pending['sku']}`)?"
    )
    st.caption(f"Current stock: {pending['current_stock']} {pending['unit']} → New stock: {new_total} {pending['unit']}")
    cur_exp = date.fromisoformat(pending["current_expiry"])
    new_exp = st.date_input(
        "Batch Expiry Date",
        value=max(cur_exp, date.today()),
        min_value=date.today(),
        key="dialog_batch_expiry",
    )
    c_ok, c_cancel = st.columns(2)
    if c_ok.button("Confirm Add Stock", key="confirm_add_stock_btn", type="primary", use_container_width=True):
        updated = db.update_stock(
            sku=pending["sku"],
            delta=pending["qty"],
            actor="Store Manager",
            reason="Manual stock addition (confirmed)",
            new_expiry_date=new_exp.isoformat(),
        )
        _bump_version()
        st.session_state.stock_notice = (
            f"Added {pending['qty']} {pending['unit']} to {pending['name']} — "
            f"New stock: {updated.stock_qty} {pending['unit']} (Expiry: {updated.expiry_date})"
        )
        st.session_state.stock_error = None
        st.session_state[pending["qty_key"]] = 1
        st.session_state.pending_stock_add = None
        st.rerun()
    if c_cancel.button("Cancel", key="cancel_add_stock_btn", type="secondary", use_container_width=True):
        st.session_state.pending_stock_add = None
        st.rerun()


def _handle_add_bill(sku: str, name: str, avail: int, qty_key: str) -> None:
    qty = max(1, int(st.session_state.get(qty_key, 1)))
    already = st.session_state.pos_cart.get(sku, 0)
    if already + qty > avail:
        st.session_state.stock_error = f"Insufficient stock for {name} (available: {avail}, in bill: {already})."
        return
    _add_to_cart(sku, qty)
    st.session_state.stock_error = None
    st.session_state[qty_key] = 1


def _reset_demo() -> None:
    db.reset_demo_data()
    _bump_version()
    st.session_state.pos_cart = {}
    st.session_state.last_checkout = None
    st.session_state.pos_page = 0
    st.session_state.sm_messages = st.session_state.sm_messages[:1]


@st.dialog("Confirm Reset Demo Data")
def _confirm_reset_dialog() -> None:
    st.markdown("Reset all inventory, sales, purchase orders, and logs back to the initial sample catalog?")
    rc1, rc2 = st.columns(2)
    if rc1.button("Confirm Reset", key="confirm_reset_btn", type="primary", use_container_width=True):
        _reset_demo()
        st.session_state.confirm_reset_open = False
        st.rerun()
    if rc2.button("Cancel", key="cancel_reset_btn", type="secondary", use_container_width=True):
        st.session_state.confirm_reset_open = False
        st.rerun()


def _open_reset_dialog() -> None:
    st.session_state.confirm_reset_open = True


@st.cache_data
def _get_logo_b64(filename: str) -> str:
    logo_path = Path(__file__).parent / "assets" / filename
    if not logo_path.is_file():
        return ""
    return base64.b64encode(logo_path.read_bytes()).decode("ascii")


logo_b64 = _get_logo_b64("supermart_logo.png")
logo_dark_b64 = _get_logo_b64("supermart_only_dark.png") or logo_b64

if "staff_user" not in st.session_state:
    st.session_state.staff_user = None
if "customer_user" not in st.session_state:
    st.session_state.customer_user = None


def _render_staff_login() -> None:
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        with st.container(border=True):
            if logo_b64:
                st.markdown(
                    f'<img src="data:image/png;base64,{logo_b64}" alt="Supermart" style="height:44px;width:auto;margin-bottom:8px;">',
                    unsafe_allow_html=True,
                )
            st.markdown("## Store Operations Login")
            st.caption("Authorized Supermarket Staff, Cashiers & AI Supervisors")
            with st.form("staff_login_form"):
                uname = st.text_input("Staff Username", placeholder="e.g., admin or cashier", key="staff_login_user")
                pwd = st.text_input("Password", type="password", placeholder="Enter staff password", key="staff_login_pass")
                submitted = st.form_submit_button("Sign In to Store Operations", type="primary", use_container_width=True)
            if submitted:
                user = db.authenticate_staff(uname, pwd)
                if user:
                    st.session_state.staff_user = user
                    st.rerun()
                else:
                    st.error("Invalid staff username or password.")
            st.info("**Demo Staff Accounts:** `admin` / `admin123` (Store Manager) · `cashier` / `cashier123` (Cashier)")


def _render_customer_login() -> None:
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        with st.container(border=True):
            if logo_b64:
                st.markdown(
                    f'<img src="data:image/png;base64,{logo_b64}" alt="Supermart" style="height:44px;width:auto;margin-bottom:8px;">',
                    unsafe_allow_html=True,
                )
            st.markdown("## Customer Storefront Login")
            st.caption("Sign in to browse fresh deals, chat with Supermart AI, and place pickup orders")
            t_in, t_reg = st.tabs(["Sign In", "Create Account"])
            with t_in:
                with st.form("cust_login_form"):
                    c_phone = st.text_input("Phone Number", placeholder="e.g., 9876543210", key="cust_login_phone")
                    c_pwd = st.text_input("Password", type="password", placeholder="Enter password", key="cust_login_pass")
                    c_sub = st.form_submit_button("Sign In to Storefront", type="primary", use_container_width=True)
                if c_sub:
                    cuser = db.authenticate_customer(c_phone, c_pwd)
                    if cuser:
                        st.session_state.customer_user = cuser
                        st.session_state.customer_id = cuser["customer_id"]
                        st.rerun()
                    else:
                        st.error("Invalid phone number or password.")
                if st.button("Quick Demo Sign-In (Priya Sharma)", key="cust_demo_login_btn", use_container_width=True):
                    cuser = db.authenticate_customer("9876543210", "demo123")
                    if cuser:
                        st.session_state.customer_user = cuser
                        st.session_state.customer_id = cuser["customer_id"]
                        st.rerun()
                    else:
                        st.error("Demo customer account unavailable. Please use Create Account.")
                st.info("**Demo Customer:** Phone `9876543210` · Password `demo123`")
            with t_reg:
                with st.form("cust_reg_form"):
                    r_name = st.text_input("Full Name", placeholder="e.g., Asha Rao", key="cust_reg_name")
                    r_phone = st.text_input("Phone Number", placeholder="e.g., 9123456789", key="cust_reg_phone")
                    r_pwd = st.text_input("Create Password", type="password", placeholder="Minimum 4 characters", key="cust_reg_pass")
                    r_sub = st.form_submit_button("Create Customer Account", type="primary", use_container_width=True)
                if r_sub:
                    try:
                        cuser = db.register_customer(r_name, r_phone, r_pwd)
                        st.session_state.customer_user = cuser
                        st.session_state.customer_id = cuser["customer_id"]
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))

# --- Dark Navy Enterprise Sidebar ---
with st.sidebar:
    # GROUP 1 — BRAND
    logo_html = (
        f'<img src="data:image/png;base64,{logo_dark_b64}" alt="Supermart AI AGENT" style="width:100%;max-width:255px;height:auto;display:block;margin-bottom:10px;">'
        if logo_dark_b64
        else '<div class="sb-brand">Supermart AI AGENT</div>'
    )
    st.markdown(
        f"""
        <div>
            {logo_html}
            <div class="sb-sub">Intelligent Retail Management</div>
        </div>
        <div class="sb-loc-badge">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#94A3B8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>
            </svg>
            Rajahmundry
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.divider()
    st.markdown('<div class="sb-group-label">Portal View</div>', unsafe_allow_html=True)
    portal_mode = st.radio(
        "Portal",
        ["Store Operations", "Customer Storefront"],
        index=0,
        key="portal_mode",
        label_visibility="collapsed",
    )
    st.divider()

    saved_key = os.environ.get("GROQ_API_KEY", "").strip()
    groq_model = "openai/gpt-oss-120b"

    if portal_mode == "Store Operations":
        if st.session_state.staff_user:
            su = st.session_state.staff_user
            st.markdown('<div class="sb-group-label">Staff Session</div>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="sb-panel"><div class="sb-panel-row"><span class="sb-muted">Signed In</span>'
                f'<span class="sb-model-val">{su["full_name"]}</span></div>'
                f'<div class="sb-panel-row"><span class="sb-muted">Role</span>'
                f'<span class="sb-model-val">{su["role"]}</span></div></div>',
                unsafe_allow_html=True,
            )
            if st.button("Sign Out (Staff)", key="staff_logout_btn", use_container_width=True):
                st.session_state.staff_user = None
                st.rerun()
            st.divider()

            # GROUP 2 — AI CONFIGURATION
            st.markdown('<div class="sb-group-label">AI Configuration</div>', unsafe_allow_html=True)
            groq_model = st.selectbox(
                "AI Model",
                ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
            )
            conn_dot = "sb-dot-ok" if saved_key else "sb-dot-err"
            conn_label = "Groq Connected" if saved_key else "Connection Error"
            conn_color = "#22C55E" if saved_key else "#EF4444"
            st.markdown(
                f"""
                <div class="sb-panel">
                    <div class="sb-panel-row">
                        <span class="sb-muted">Selected Model</span>
                        <span class="sb-model-val">{groq_model}</span>
                    </div>
                    <div class="sb-panel-row">
                        <span class="sb-muted">API Status</span>
                        <span class="sb-status-pill" style="color:{conn_color} !important;">
                            <span class="{conn_dot}"></span> {conn_label}
                        </span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.divider()

            # GROUP 3 — WORKFORCE STATUS
            st.markdown('<div class="sb-group-label">Workforce Status</div>', unsafe_allow_html=True)
            st.markdown(
                """
                <div>
                    <div class="sb-agent-row">
                        <span class="sb-agent-left">
                            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#3B82F6" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/></svg>
                            Inventory Agent
                        </span>
                        <span class="sb-agent-state"><span class="sb-dot-ok"></span> Active</span>
                    </div>
                    <div class="sb-agent-row">
                        <span class="sb-agent-left">
                            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#3B82F6" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
                            Expiry Monitor
                        </span>
                        <span class="sb-agent-state"><span class="sb-dot-ok"></span> Active</span>
                    </div>
                    <div class="sb-agent-row">
                        <span class="sb-agent-left">
                            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#3B82F6" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>
                            Sales Analyst
                        </span>
                        <span class="sb-agent-state"><span class="sb-dot-ok"></span> Active</span>
                    </div>
                    <div class="sb-agent-row">
                        <span class="sb-agent-left">
                            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#3B82F6" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="1" y="3" width="15" height="13"/><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/></svg>
                            Procurement Agent
                        </span>
                        <span class="sb-agent-state"><span class="sb-dot-ok"></span> Active</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.divider()

            # GROUP 4 — SYSTEM UTILITIES
            st.markdown('<div class="sb-group-label">System Utilities</div>', unsafe_allow_html=True)
            st.button("Reset Demo Data", icon=":material/refresh:", on_click=_open_reset_dialog, use_container_width=True)
        else:
            st.caption("Sign in on the main panel to access Store Operations.")
    else:
        if st.session_state.customer_user:
            cu = st.session_state.customer_user
            st.markdown('<div class="sb-group-label">Customer Account</div>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="sb-panel"><div class="sb-panel-row"><span class="sb-muted">Shopper</span>'
                f'<span class="sb-model-val">{cu["name"]}</span></div>'
                f'<div class="sb-panel-row"><span class="sb-muted">Phone</span>'
                f'<span class="sb-model-val">{cu["phone"]}</span></div></div>',
                unsafe_allow_html=True,
            )
            if st.button("Sign Out (Customer)", key="customer_logout_btn", use_container_width=True):
                st.session_state.customer_user = None
                st.session_state.pop("customer_id", None)
                st.session_state.pop("cust_messages", None)
                st.rerun()
        else:
            st.caption("Sign in or create a shopper account to browse and order.")

if st.session_state.get("confirm_reset_open"):
    _confirm_reset_dialog()

if portal_mode == "Customer Storefront":
    if not st.session_state.customer_user:
        _render_customer_login()
    else:
        st.session_state.customer_id = st.session_state.customer_user["customer_id"]
        _ver = st.session_state.data_version
        _dbp = get_db_path()
        render_customer_storefront(
            db=db,
            all_products=_cached_stock(_dbp, _ver),
            deals=_cached_deals(_dbp, _ver),
            logo_b64=logo_b64,
            groq_model=groq_model,
            bump_version_fn=_bump_version,
        )
elif not st.session_state.staff_user:
    _render_staff_login()
else:
    # --- Top Brand Header ---
    mode_badge = "Groq Live" if saved_key else "Local Engine"
    header_logo = (
        f'<img src="data:image/png;base64,{logo_b64}" alt="Supermart AI AGENT" style="height:54px;width:auto;display:block;margin-bottom:4px;">'
        if logo_b64
        else '<div class="topbar-title">Supermart AI AGENT — Supermarket Operations Console</div>'
    )
    st.markdown(
        f"""
        <div class="topbar">
            <div>
                {header_logo}
                <div class="topbar-sub">Supermarket Operations Console • Real-Time Billing Counter Sync &amp; Multi-Agent Supervisor</div>
            </div>
            <div class="badge-row">
                <span class="live-pill"><span class="live-dot"></span> LIVE POS SYNC</span>
                <span class="mode-pill">{mode_badge}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --- KPI Cards ---
    metrics = _cached_metrics(get_db_path(), st.session_state.data_version)
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.markdown(
        f'<div class="kpi-card info"><div class="kpi-label">Active SKUs</div>'
        f'<div class="kpi-value">{metrics["total_skus"]}</div>'
        f'<div class="kpi-foot">Catalog synced</div></div>',
        unsafe_allow_html=True,
    )
    c2.markdown(
        f'<div class="kpi-card {"danger" if metrics["low_stock_count"] else ""}"><div class="kpi-label">Low-Stock Alerts</div>'
        f'<div class="kpi-value">{metrics["low_stock_count"]}</div>'
        f'<div class="kpi-foot">Below min threshold</div></div>',
        unsafe_allow_html=True,
    )
    c3.markdown(
        f'<div class="kpi-card {"warn" if metrics["expiring_count"] else ""}"><div class="kpi-label">Expiring ≤ 2 Days</div>'
        f'<div class="kpi-value">{metrics["expiring_count"]}</div>'
        f'<div class="kpi-foot">Priority clearance</div></div>',
        unsafe_allow_html=True,
    )
    c4.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Today\'s Sales</div>'
        f'<div class="kpi-value">₹{metrics["today_sales"]:,.0f}</div>'
        f'<div class="kpi-foot">Live POS revenue</div></div>',
        unsafe_allow_html=True,
    )
    c5.markdown(
        f'<div class="kpi-card {"warn" if metrics["pending_pos"] else ""}"><div class="kpi-label">Pending Approvals</div>'
        f'<div class="kpi-value">{metrics["pending_pos"]}</div>'
        f'<div class="kpi-foot">Owner PO queue</div></div>',
        unsafe_allow_html=True,
    )

    st.write("")

# --- Enterprise Pill Navigation Bar ---
NAV_ITEMS = [
    ("POS & Billing", ":material/point_of_sale:"),
    ("AI Supervisor", ":material/smart_toy:"),
    ("Approvals", ":material/verified:"),
    ("Inventory", ":material/inventory_2:"),
    ("Analytics", ":material/analytics:"),
    ("Activity Logs", ":material/receipt_long:"),
]
if "active_page" not in st.session_state:
    st.session_state.active_page = "POS & Billing"

def _set_page(label: str) -> None:
    st.session_state.active_page = label


def _set_pos_page(page_idx: int) -> None:
    st.session_state.pos_page = page_idx


def _remove_from_cart(sku: str) -> None:
    st.session_state.pos_cart.pop(sku, None)


def _clear_cart() -> None:
    st.session_state.pos_cart = {}


def _dec_cart(sku: str) -> None:
    cur = int(st.session_state.pos_cart.get(sku, 1))
    if cur <= 1:
        st.session_state.pos_cart.pop(sku, None)
    else:
        st.session_state.pos_cart[sku] = cur - 1


def _inc_cart(sku: str, avail: int) -> None:
    cur = int(st.session_state.pos_cart.get(sku, 0))
    if cur + 1 > avail:
        st.session_state.stock_error = f"Only {avail} unit(s) available in stock."
        return
    st.session_state.pos_cart[sku] = cur + 1


def _on_barcode_scan() -> None:
    code = st.session_state.get("barcode_scan_input", "").strip()
    if not code:
        return
    qty = max(1, int(st.session_state.get("barcode_scan_qty", 1)))
    item = db.get_by_barcode_or_sku(code)
    st.session_state.barcode_scan_input = ""
    if not item:
        st.session_state.stock_error = f"No product found for barcode '{code}'."
        return
    already = st.session_state.pos_cart.get(item.sku, 0)
    if already + qty > item.stock_qty:
        st.session_state.stock_error = (
            f"Insufficient stock for {item.name} (available: {item.stock_qty}, in bill: {already}, requested: {qty})."
        )
        return
    _add_to_cart(item.sku, qty)
    st.session_state.barcode_scan_qty = 1
    st.session_state.stock_error = None
    st.session_state.stock_notice = (
        f"Scanned {item.name} [{item.barcode}] — Added {qty} {item.unit} to Live Customer Bill."
    )


def _approve_po(po_id: int) -> None:
    db.approve_purchase_order(po_id)
    _bump_version()


def _reject_po(po_id: int) -> None:
    db.reject_purchase_order(po_id)
    _bump_version()


def _receive_po(po_id: int, expiry_updates: dict[str, str]) -> None:
    db.receive_purchase_order(po_id, "Owner", expiry_updates)
    _bump_version()


def _render_pos_workspace() -> None:
    if st.session_state.get("pending_stock_add"):
        _confirm_stock_dialog(st.session_state["pending_stock_add"])

    pos_left, pos_right = st.columns([1.85, 1])
    all_products = _cached_stock(get_db_path(), st.session_state.data_version)
    prod_map = {p.sku: p for p in all_products}

    with pos_left:
        st.subheader("Catalog, Stock & Barcode Scanner")
        notice_slot = st.empty()

        with st.form("barcode_scan_form", clear_on_submit=True, border=False):
            bscan_c1, bscan_c2, bscan_c3 = st.columns([2.6, 0.9, 0.9], vertical_alignment="center")
            scanned_code = bscan_c1.text_input(
                "Instant Barcode Scan-to-Bill",
                placeholder="Scan barcode (e.g., 8901001, 8901003, 8901004)...",
                label_visibility="collapsed",
            )
            scanned_qty = bscan_c2.number_input(
                "Count",
                min_value=1,
                value=1,
                step=1,
                help="How many units of the scanned product to add",
                label_visibility="collapsed",
            )
            scan_submitted = bscan_c3.form_submit_button("Add to Bill", type="primary", use_container_width=True)

        if scan_submitted:
            code = scanned_code.strip()
            if not code:
                st.session_state.stock_error = "Enter or scan a barcode first."
            else:
                item = db.get_by_barcode_or_sku(code)
                if not item:
                    st.session_state.stock_error = f"No product found for barcode '{code}'."
                else:
                    qty = max(1, int(scanned_qty))
                    already = st.session_state.pos_cart.get(item.sku, 0)
                    if already + qty > item.stock_qty:
                        st.session_state.stock_error = (
                            f"Insufficient stock for {item.name} (available: {item.stock_qty}, in bill: {already}, requested: {qty})."
                        )
                    else:
                        _add_to_cart(item.sku, qty)
                        st.session_state.stock_error = None
                        st.session_state.stock_notice = (
                            f"Scanned {item.name} [{item.barcode}] — Added {qty} {item.unit} to Live Customer Bill."
                        )

        if st.session_state.get("stock_notice"):
            notice_slot.success(st.session_state.pop("stock_notice"), icon=":material/check_circle:")
        if st.session_state.get("stock_error"):
            notice_slot.error(st.session_state.pop("stock_error"), icon=":material/error:")

        scan_col1, scan_col2 = st.columns([3, 1])
        scan_query = scan_col1.text_input(
            "Search Catalog",
            placeholder="Filter by SKU, barcode, or product name...",
            label_visibility="collapsed",
        )
        scan_period = scan_col2.selectbox("Shift", ["Morning", "Afternoon", "Evening"], index=2, label_visibility="collapsed")

        if scan_query.strip():
            q_tokens = scan_query.strip().lower().split()
            filtered = [
                p for p in all_products
                if all(tok in f"{p.sku} {p.barcode} {p.name} {p.category}".lower() for tok in q_tokens)
            ]
        else:
            filtered = all_products

        page_size = 5
        total_pages = max(1, (len(filtered) + page_size - 1) // page_size)
        cur_page = min(st.session_state.get("pos_page", 0), total_pages - 1)
        start_idx = cur_page * page_size
        page_items = filtered[start_idx : start_idx + page_size]

        with st.container(key="pos_catalog_list"):
            for p in page_items:
                qty_key = f"qty_{p.sku}"
                if qty_key not in st.session_state:
                    st.session_state[qty_key] = 1

                with st.container(border=True):
                    c_info, c_price, c_minus, c_qty, c_plus, c_add, c_bill = st.columns(
                        [2.1, 0.9, 0.48, 0.72, 0.48, 1.15, 0.78],
                        vertical_alignment="center",
                    )
                    pill_cls = "stock-pill-low" if p.is_low_stock else "stock-pill-ok"
                    status_label = "Low Stock" if p.is_low_stock else "In Stock"
                    c_info.markdown(
                        f'<div class="prod-name">{p.name}</div>'
                        f'<div class="prod-meta">'
                        f'<span class="prod-sku">{p.sku}</span>'
                        f'<span class="prod-sku">{p.barcode}</span>'
                        f'<span>{p.category}</span>'
                        f'<span class="{pill_cls}">{p.stock_qty} {p.unit} · {status_label}</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                    c_price.markdown(
                        f'<div class="prod-price-main">₹{p.unit_price:,.2f}</div>'
                        f'<div class="prod-price-unit">per {p.unit}</div>',
                        unsafe_allow_html=True,
                    )
                    c_minus.button(
                        "−",
                        key=f"dec_{p.sku}",
                        on_click=_dec_qty,
                        args=(qty_key,),
                        use_container_width=True,
                    )
                    c_qty.number_input(
                        "Qty",
                        min_value=1,
                        step=1,
                        key=qty_key,
                        label_visibility="collapsed",
                    )
                    c_plus.button(
                        "+",
                        key=f"inc_{p.sku}",
                        on_click=_inc_qty,
                        args=(qty_key,),
                        use_container_width=True,
                    )
                    c_add.button(
                        "Add Stock",
                        key=f"addstock_{p.sku}",
                        icon=":material/add:",
                        type="primary",
                        on_click=_handle_add_stock,
                        args=(p.sku, p.name, p.unit, p.stock_qty, p.expiry_date, qty_key),
                        use_container_width=True,
                    )
                    c_bill.button(
                        "Bill",
                        key=f"bill_{p.sku}",
                        icon=":material/add_shopping_cart:",
                        type="secondary",
                        on_click=_handle_add_bill,
                        args=(p.sku, p.name, p.stock_qty, qty_key),
                        disabled=(p.stock_qty < 1),
                        use_container_width=True,
                    )

        if total_pages > 1:
            pg1, pg2, pg3 = st.columns([1, 2, 1])
            pg1.button(
                "Previous",
                key="pos_prev",
                disabled=(cur_page <= 0),
                on_click=_set_pos_page,
                args=(cur_page - 1,),
                use_container_width=True,
            )
            pg2.markdown(
                f'<div style="text-align:center; padding-top:8px; font-size:14px; color:#475569;">'
                f'Page {cur_page + 1} of {total_pages} ({len(filtered)} products)</div>',
                unsafe_allow_html=True,
            )
            pg3.button(
                "Next",
                key="pos_next",
                disabled=(cur_page >= total_pages - 1),
                on_click=_set_pos_page,
                args=(cur_page + 1,),
                use_container_width=True,
            )

    with pos_right:
        st.subheader("Live Customer Bill")
        with st.container(border=True):
            if not st.session_state.pos_cart:
                st.info("Select a quantity and click **Bill** on any product to build a customer bill.")
            else:
                bill_total = 0.0
                for sku, qty in list(st.session_state.pos_cart.items()):
                    p = prod_map.get(sku)
                    if not p:
                        continue
                    line_tot = round(p.unit_price * qty, 2)
                    bill_total = round(bill_total + line_tot, 2)
                    bc1, bc_dec, bc_cnt, bc_inc, bc2, bc3 = st.columns(
                        [2.0, 0.45, 0.45, 0.45, 1.0, 0.45],
                        vertical_alignment="center",
                    )
                    bc1.markdown(f"**{p.name}**  \n₹{p.unit_price:,.2f} / {p.unit}")
                    bc_dec.button("−", key=f"cdec_{sku}", on_click=_dec_cart, args=(sku,), use_container_width=True)
                    bc_cnt.markdown(f"<div style='text-align:center;font-weight:700;font-size:15px;'>{qty}</div>", unsafe_allow_html=True)
                    bc_inc.button("+", key=f"cinc_{sku}", on_click=_inc_cart, args=(sku, p.stock_qty), use_container_width=True)
                    bc2.markdown(f"**₹{line_tot:,.2f}**")
                    bc3.button("✕", key=f"rm_{sku}", on_click=_remove_from_cart, args=(sku,))

                st.divider()
                st.markdown(f"### Total: ₹{bill_total:,.2f}")
                ck1, ck2 = st.columns(2)
                if ck1.button("Complete Bill & Update Stock", icon=":material/check_circle:", type="primary", use_container_width=True):
                    try:
                        payload = [{"sku": s, "qty": q} for s, q in st.session_state.pos_cart.items()]
                        receipt = db.record_bill(payload, period=scan_period)
                        _bump_version()
                        st.session_state.pos_cart = {}
                        st.session_state.last_checkout = receipt
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))
                ck2.button("Clear Cart", on_click=_clear_cart, use_container_width=True)

        if st.session_state.last_checkout:
            rc = st.session_state.last_checkout
            st.success(f"Bill completed: ₹{rc['total_amount']:,.2f} ({len(rc['items'])} item(s)) — inventory updated live.", icon=":material/check_circle:")
            if rc["newly_low_stock"]:
                low_names = ", ".join(f"{x['name']} ({x['remaining']} left)" for x in rc["newly_low_stock"])
                st.warning(f"Low stock triggered for {low_names}. Open AI Supervisor to prepare a Restock PO.", icon=":material/warning:")

        st.subheader("Pickup Orders (Click & Collect)")
        with st.container(border=True):
            tok_q = st.text_input("Lookup Pickup Token / Order ID", placeholder="e.g., PKP-A1B2 or ORD-...", label_visibility="collapsed")
            active_pickups = [
                o for o in db.get_customer_orders(token_or_id=tok_q if tok_q.strip() else None)
                if o.status in {"Awaiting Preparation", "Ready for Pickup"}
            ]
            if not active_pickups:
                st.caption("No pending customer pickup orders.")
            for po_ord in active_pickups[:5]:
                st.markdown(f"**{po_ord.pickup_token}** · {po_ord.customer_name} · ₹{po_ord.total_amount:,.2f} ({po_ord.status})")
                pc1, pc2 = st.columns(2)
                if po_ord.status == "Awaiting Preparation":
                    if pc1.button("Mark Ready", key=f"pos_rdy_{po_ord.order_id}", use_container_width=True):
                        db.update_pickup_order_status(po_ord.order_id, "Ready for Pickup", actor="Cashier")
                        _bump_version()
                        st.rerun()
                if pc2.button("Complete Pickup", key=f"pos_cmp_{po_ord.order_id}", type="primary", use_container_width=True):
                    db.update_pickup_order_status(po_ord.order_id, "Completed", period=scan_period, actor="Cashier")
                    _bump_version()
                    st.rerun()


@st.fragment
def _render_main_workspace() -> None:
    with st.container(key="saas_nav_bar"):
        nav_cols = st.columns(len(NAV_ITEMS))
        for col, (label, icon) in zip(nav_cols, NAV_ITEMS):
            is_active = st.session_state.active_page == label
            col.button(
                label,
                key=f"nav_{label}",
                icon=icon,
                type="primary" if is_active else "secondary",
                on_click=_set_page,
                args=(label,),
                use_container_width=True,
            )

    active_page = st.session_state.active_page
    ver = st.session_state.data_version
    db_path = get_db_path()

    with st.container(key="workspace_content"):
        # --- Page 1: POS & Billing ---
        if active_page == "POS & Billing":
            _render_pos_workspace()

        # --- Page 2: AI Supervisor ---
        elif active_page == "AI Supervisor":
            st.subheader("Supervisor Hub-and-Spoke Workforce")
            with st.container(key="sup_action_bar"):
                b1, b2, b3, b4, b5 = st.columns(5)
                b1.button("Low Stock", icon=":material/inventory:", on_click=_run_prompt, args=("Check which products are running low.", groq_model), use_container_width=True)
                b2.button("Expiring Soon", icon=":material/schedule:", on_click=_run_prompt, args=("Check products expiring within the next 2 days.", groq_model), use_container_width=True)
                b3.button("Sales Report", icon=":material/bar_chart:", on_click=_run_prompt, args=("Show me today's sales performance.", groq_model), use_container_width=True)
                b4.button("Restock PO", icon=":material/local_shipping:", on_click=_run_prompt, args=("Prepare a purchase order for low-stock products.", groq_model), use_container_width=True)
                b5.button("Full Briefing", icon=":material/bolt:", on_click=_run_prompt, args=("Run full daily supermarket briefing across all agents.", groq_model), use_container_width=True)

            for msg in st.session_state.sm_messages:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])
                    if msg.get("trace"):
                        workers = " → ".join(msg.get("done", [])) or "Supervisor"
                        with st.expander(f"Supervisor Routing Trace ({workers})"):
                            st.code(json.dumps(msg["trace"], indent=2), language="json")

            with st.form("sup_chat_form", clear_on_submit=True, border=False):
                sc1, sc2 = st.columns([5, 1], vertical_alignment="center")
                user_prompt = sc1.text_input(
                    "Ask Supervisor",
                    placeholder="Ask the Supervisor (e.g., 'Check expiring items' or 'Prepare PO for low stock')...",
                    label_visibility="collapsed",
                )
                send_clicked = sc2.form_submit_button("Send", icon=":material/send:", type="primary", use_container_width=True)

            if send_clicked and user_prompt.strip():
                _run_prompt(user_prompt.strip(), groq_model)
                st.rerun()

        # --- Page 3: Approvals ---
        elif active_page == "Approvals":
            st.subheader("Purchase Order Approval Queue")
            pos = _cached_pos(db_path, ver)
            if not pos:
                st.info("No purchase orders yet. Trigger Restock PO in the AI Supervisor section.")
            for po in pos:
                badge = {
                    "pending_approval": "Pending Owner Approval",
                    "approved": "Approved (Awaiting Delivery)",
                    "received": "Goods Received",
                    "rejected": "Declined",
                }[po.status]
                with st.expander(
                    f"PO #{po.id} — {po.supplier_name} | ₹{po.total_cost:,.2f} | {badge}",
                    expanded=(po.status in {"pending_approval", "approved"}),
                ):
                    st.caption(f"Created: {po.created_at}")
                    if po.notes:
                        st.write(f"**Notes:** {po.notes}")
                    for it in po.items:
                        st.write(f"- `{it.sku}` {it.product_name}: **{it.qty} {it.unit}** @ ₹{it.unit_cost:,.2f} = **₹{it.line_total:,.2f}**")
                    st.write(f"**Total Cost:** ₹{po.total_cost:,.2f}")

                    if po.status == "pending_approval":
                        c1, c2 = st.columns(2)
                        if c1.button("Approve Purchase Order", key=f"app_po_{po.id}", type="primary", use_container_width=True):
                            _approve_po(po.id)
                            st.rerun()
                        if c2.button("Decline Purchase Order", key=f"rej_po_{po.id}", use_container_width=True):
                            _reject_po(po.id)
                            st.rerun()
                    elif po.status == "approved":
                        inv_lookup = {i.sku: i.expiry_date for i in _cached_stock(db_path, ver)}
                        expiry_updates: dict[str, str] = {}
                        st.caption("Set new batch expiry date(s) for incoming goods:")
                        for it in po.items:
                            cur_exp = date.fromisoformat(inv_lookup.get(it.sku, date.today().isoformat()))
                            chosen_exp = st.date_input(
                                f"{it.product_name} (`{it.sku}`) Expiry",
                                value=max(cur_exp, date.today()),
                                min_value=date.today(),
                                key=f"po_exp_{po.id}_{it.sku}",
                            )
                            expiry_updates[it.sku] = chosen_exp.isoformat()
                        if st.button(
                            "Mark Goods Received & Add Stock",
                            key=f"rcv_po_{po.id}",
                            type="primary",
                            use_container_width=True,
                        ):
                            _receive_po(po.id, expiry_updates)
                            st.rerun()

        # --- Page 4: Inventory ---
        elif active_page == "Inventory":
            st.subheader("Inventory & Expiry Monitor")
            all_inv = _cached_stock(db_path, ver)
            f1, f2, f3 = st.columns([2, 1, 1])
            q = f1.text_input("Search SKU or Product", placeholder="e.g., Atta, Milk, Rice...")
            cats = ["All"] + sorted({i.category for i in all_inv})
            cat = f2.selectbox("Category", cats)
            only_alerts = f3.checkbox("Alerts Only (Low Stock / Expiry)")

            inv_items = all_inv
            if q.strip():
                tokens = q.strip().lower().split()
                inv_items = [i for i in inv_items if all(t in f"{i.sku} {i.barcode} {i.name} {i.category}".lower() for t in tokens)]
            if cat != "All":
                inv_items = [i for i in inv_items if i.category.lower() == cat.lower()]
            exp_map = {e["sku"]: e["urgency"] for e in _cached_expiry(db_path, ver)}
            if only_alerts:
                inv_items = [i for i in inv_items if i.is_low_stock or i.sku in exp_map]

            st.dataframe(
                [
                    {
                        "SKU": i.sku,
                        "Barcode": i.barcode,
                        "Product": i.name,
                        "Category": i.category,
                        "Price (₹)": i.unit_price,
                        "In Stock": f"{i.stock_qty} {i.unit}",
                        "Safety Level": f"{i.min_stock} {i.unit}",
                        "Shortfall": f"-{i.min_stock - i.stock_qty}" if i.is_low_stock else "0",
                        "Status": ("Critical" if i.stock_qty <= i.min_stock * 0.5 else "Low Stock") if i.is_low_stock else "Healthy",
                        "Expiry Date": i.expiry_date,
                        "Expiry Alert": exp_map[i.sku] if i.sku in exp_map else "OK",
                        "Supplier": i.supplier_name,
                    }
                    for i in inv_items
                ],
                use_container_width=True,
                hide_index=True,
            )

        # --- Page 5: Analytics ---
        elif active_page == "Analytics":
            st.subheader("Sales & Inventory Analytics")
            sales_today = _cached_sales(db_path, ver)
            prods = _cached_stock(db_path, ver)
            a1, a2 = st.columns(2)

            with a1:
                with st.container(border=True):
                    st.markdown("**Stock Level vs Minimum Threshold**")
                    fig1 = go.Figure()
                    fig1.add_trace(
                        go.Bar(
                            name="Current Stock",
                            x=[p.sku for p in prods],
                            y=[p.stock_qty for p in prods],
                            marker_color=["#DC2626" if p.is_low_stock else "#0F172A" for p in prods],
                        )
                    )
                    fig1.add_trace(
                        go.Scatter(
                            name="Min Stock",
                            x=[p.sku for p in prods],
                            y=[p.min_stock for p in prods],
                            mode="lines+markers",
                            line=dict(color="#2563EB", width=2),
                        )
                    )
                    fig1.update_layout(
                        height=380,
                        font=dict(family="Inter, sans-serif", size=13, color="#334155"),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        margin=dict(l=15, r=15, t=20, b=50),
                        xaxis_tickangle=-45,
                    )
                    st.plotly_chart(fig1, use_container_width=True)

            with a2:
                with st.container(border=True):
                    st.markdown("**Today's Sales by Shift (₹)**")
                    periods = sales_today["by_period"]
                    fig2 = px.bar(
                        x=list(periods.keys()),
                        y=list(periods.values()),
                        labels={"x": "Shift", "y": "Revenue (₹)"},
                        color=list(periods.keys()),
                        color_discrete_sequence=["#2563EB", "#0F172A", "#059669"],
                    )
                    fig2.update_layout(
                        height=380,
                        showlegend=False,
                        font=dict(family="Inter, sans-serif", size=13, color="#334155"),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        margin=dict(l=15, r=15, t=20, b=35),
                    )
                    st.plotly_chart(fig2, use_container_width=True)

            st.subheader("Product Sales Breakdown (Today)")
            st.dataframe(sales_today["by_product"], use_container_width=True, hide_index=True)

        # --- Page 6: Activity Logs ---
        elif active_page == "Activity Logs":
            st.subheader("System & POS Audit Stream")
            logs = _cached_logs(db_path, ver)
            st.dataframe(
                [
                    {
                        "Timestamp": entry.timestamp,
                        "Actor": entry.actor,
                        "Action": entry.action,
                        "Details": entry.details,
                    }
                    for entry in logs
                ],
                use_container_width=True,
                hide_index=True,
            )


if portal_mode == "Store Operations" and st.session_state.staff_user:
    _render_main_workspace()
