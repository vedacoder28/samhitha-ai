# SAMHITA-AI Clinical Decision Support (v2.0.6)
import os
from pathlib import Path
import streamlit as st
import config
from src.central.public.medquad import (
    count_medquad,
    download_and_index_medquad,
    is_medquad_indexed,
)
from src.central.public.pubmed import check_pubmed_online
from src.llm_client import get_llm_client
from src.node.node import get_node
from src.privacy.ner import is_spacy_available
from src.ui.components import banner, chip
from src.ui.login import require_login
from src.ui.styles import inject_styles
from src.ui.tab_analytics import render_tab_analytics
from src.ui.tab_chat import render_tab_chat
from src.ui.tab_entry import render_tab_entry
from src.ui.tab_imaging import render_tab_imaging
from src.ui.tab_prescription import render_tab_prescription
from src.ui.tab_privacy import render_tab_privacy
from src.voice import inject_voice_buttons

@st.cache_data(ttl=120, show_spinner=False)
def _cached_pubmed_online() -> bool:
    """Cache PubMed reachability ping for 120s so tab switches never block on HTTP."""
    return check_pubmed_online()


@st.cache_data(ttl=120, show_spinner=False)
def _cached_medquad_status() -> tuple[bool, int]:
    """Cache MedQuAD index count so ChromaDB is not initialized on every rerun."""
    n = count_medquad()
    return (n > 0, n)


@st.cache_data(show_spinner=False)
def _cached_spacy_ok() -> bool:
    """Cache spaCy availability check across reruns."""
    return is_spacy_available()


@st.cache_data(ttl=30, show_spinner=False)
def _cached_node_stats(hospital_name: str, tok: str) -> dict:
    """Cache hospital node case statistics briefly to keep navigation snappy."""
    try:
        return get_node(hospital_name).stats(session_token=tok) if tok else {}
    except Exception:
        return {}


NAV_ITEMS = [
    "💬 Clinical Consultation Chat",
    "🩺 Patient Data Entry",
    "🔒 Privacy & GEO Summaries",
    "📊 Hospital Analytics",
    "🔬 Medical Imaging AI",
    "📝 Prescription & Print",
]

# Configure application layout
st.set_page_config(
    page_title="SAMHITA-AI",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Inject CSS styles and voice dictation hooks
inject_styles()
inject_voice_buttons()

# Authentication Guard
authenticated_hospital = require_login()

# Sidebar rendering (System Settings, Node Diagnostics & AI Config)
with st.sidebar:
    st.markdown('<div class="title-gradient">SAMHITA-AI</div>', unsafe_allow_html=True)
    st.caption("Doctor's and Clinical Support System")

    if authenticated_hospital:
        if "active_nav" not in st.session_state or st.session_state["active_nav"] not in NAV_ITEMS:
            st.session_state["active_nav"] = NAV_ITEMS[0]

        st.markdown(
            f'<div style="margin:6px 0 10px 0;">'
            f'<span class="badge badge-local" style="font-size:12.5px;font-weight:600;"><span class="live-dot"></span>🏥 {authenticated_hospital}</span>'
            f"</div>",
            unsafe_allow_html=True,
        )

        # Demo Mode Toggle
        if "demo_mode_toggle" not in st.session_state:
            st.session_state["demo_mode_toggle"] = os.getenv("DEMO_MODE", "1").lower() in ("1", "true", "yes")

        is_demo = st.toggle(
            "Demo Mode (Cohort k=2)",
            value=st.session_state["demo_mode_toggle"],
            key="demo_mode_switch",
            help="Enables cohort sharing for small test datasets (k=2). Withholds all individual outcome rates.",
        )
        st.session_state["demo_mode_toggle"] = is_demo
        if is_demo:
            config.DEMO_MODE = True
            config.K_MIN_SHARE = 2
        else:
            config.DEMO_MODE = False
            config.K_MIN_SHARE = 5

        if config.DEMO_MODE and config.K_MIN_SHARE < 5:
            st.markdown(
                '<div style="background:#450A0A !important;border:1px solid #DC2626 !important;border-left:4px solid #DC2626 !important;color:#FCA5A5 !important;padding:8px 10px;border-radius:6px;margin:8px 0;font-size:11.5px;font-weight:600;">'
                '⚠️ DEMO: cohort minimum lowered; privacy guarantees reduced'
                '</div>',
                unsafe_allow_html=True,
            )

        # Node Status (Cached for sub-50ms tab switching)
        auth_info = st.session_state.get("auth") or {}
        token = auth_info.get("token")
        node_stats = _cached_node_stats(authenticated_hospital, token or "")
        total_c = node_stats.get("total_cases", 0)
        shared_c = node_stats.get("shared_cases", 0)
        peers_count = len([h for h in config.HOSPITALS if h != authenticated_hospital])

        pubmed_ok = _cached_pubmed_online()
        medquad_indexed, medquad_n = _cached_medquad_status()

        st.markdown('<div class="section-heading" style="font-size:12px;margin-top:8px;">NODE STATUS</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div style="font-size:12px;color:var(--text);">'
            f"● Cases: {total_c} &nbsp; ● Sharing: {shared_c} &nbsp; ● Peers: {peers_count}"
            f"</div>",
            unsafe_allow_html=True,
        )

        st.markdown(
            f'<div style="margin-top:6px;">'
            f'<span class="badge {"badge-peer" if pubmed_ok else "badge-warn"}">PubMed: {"Online" if pubmed_ok else "Offline"}</span> '
            f'<span class="badge {"badge-peer" if medquad_indexed else "badge-warn"}">MedQuAD: {medquad_n} FAQs</span>'
            f"</div>",
            unsafe_allow_html=True,
        )

        # Public Knowledge, Privacy & AI Config
        with st.expander("⚙️ Knowledge, Privacy & AI Settings", expanded=False):
            st.markdown('<div style="font-size:11px;font-weight:700;color:#94A3B8;margin-bottom:4px;">PUBLIC KNOWLEDGE</div>', unsafe_allow_html=True)
            if not medquad_indexed:
                if st.button("Index MedQuAD", key="btn_index_medquad", use_container_width=True):
                    prog_bar = st.progress(0, text="Indexing MedQuAD corpus...")

                    def _prog(pct: float, msg: str) -> None:
                        prog_bar.progress(min(int(pct * 100), 100), text=msg)

                    download_and_index_medquad(progress_callback=_prog)
                    _cached_medquad_status.clear()
                    st.success("MedQuAD indexed successfully.")
                    st.rerun()
            else:
                if st.button("Re-index MedQuAD", key="btn_reindex_medquad", use_container_width=True):
                    prog_bar = st.progress(0, text="Re-indexing MedQuAD corpus...")

                    def _prog_re(pct: float, msg: str) -> None:
                        prog_bar.progress(min(int(pct * 100), 100), text=msg)

                    download_and_index_medquad(progress_callback=_prog_re)
                    _cached_medquad_status.clear()
                    st.success("MedQuAD re-indexed.")
                    st.rerun()

            st.markdown('<div style="font-size:11px;font-weight:700;color:#94A3B8;margin:10px 0 4px 0;">PRIVACY ENGINE</div>', unsafe_allow_html=True)
            spacy_ok = _cached_spacy_ok()
            st.markdown(
                f'<span class="badge badge-peer">Exact ✓</span> '
                f'<span class="badge badge-peer">Regex ✓</span> '
                f'<span class="badge {"badge-peer" if spacy_ok else "badge-warn"}">spaCy {"✓" if spacy_ok else "✗"}</span>',
                unsafe_allow_html=True,
            )

            st.markdown('<div style="font-size:11px;font-weight:700;color:#94A3B8;margin:10px 0 4px 0;">BACKEND ENGINE</div>', unsafe_allow_html=True)
            if "active_llm" not in st.session_state:
                st.session_state["active_llm"] = get_llm_client()
            active_llm = st.session_state["active_llm"]

            if active_llm.mode == "real":
                llm_badge = "badge-peer"
                llm_text = f"🟢 {active_llm.provider.upper()}: {active_llm.model}"
            else:
                llm_badge = "badge-alg"
                llm_text = "🟡 MOCK LLM (Deterministic)"

            st.markdown(
                f'<span class="badge {llm_badge}">{llm_text}</span> '
                f'<span class="badge">{config.EMBEDDING_BACKEND}</span>',
                unsafe_allow_html=True,
            )

            prov_options = ["Google Gemini", "OpenAI", "Ollama (Local)", "Deterministic Mock"]
            default_idx = 0 if active_llm.provider == "gemini" else (
                1 if active_llm.provider == "openai" else (
                    2 if active_llm.provider == "ollama" else 3
                )
            )
            if active_llm.mode == "mock" and not active_llm.api_key:
                default_idx = 3

            chosen_prov = st.selectbox("Provider", prov_options, index=default_idx, key="cfg_llm_prov")
            prov_key_map = {
                "Google Gemini": "gemini",
                "OpenAI": "openai",
                "Ollama (Local)": "ollama",
                "Deterministic Mock": "mock",
            }
            target_prov = prov_key_map[chosen_prov]

            if target_prov == "gemini":
                api_key_input = st.text_input(
                    "Gemini API Key",
                    value=active_llm.api_key if active_llm.provider == "gemini" else config.GEMINI_API_KEY,
                    type="password",
                    help="Get from Google AI Studio (https://aistudio.google.com/)",
                    key="cfg_gemini_key",
                )
                model_choices = ["gemini-1.5-flash", "gemini-2.0-flash", "gemini-1.5-pro"]
                cur_model = active_llm.model if active_llm.provider == "gemini" else "gemini-1.5-flash"
                model_idx = model_choices.index(cur_model) if cur_model in model_choices else 0
                chosen_model = st.selectbox("Model", model_choices, index=model_idx, key="cfg_gemini_model")
                target_base_url = None
            elif target_prov == "openai":
                api_key_input = st.text_input(
                    "OpenAI API Key",
                    value=active_llm.api_key if active_llm.provider == "openai" else config.OPENAI_API_KEY,
                    type="password",
                    help="sk-...",
                    key="cfg_openai_key",
                )
                model_choices = ["gpt-4o-mini", "gpt-4o", "gpt-3.5-turbo"]
                cur_model = active_llm.model if active_llm.provider == "openai" else "gpt-4o-mini"
                model_idx = model_choices.index(cur_model) if cur_model in model_choices else 0
                chosen_model = st.selectbox("Model", model_choices, index=model_idx, key="cfg_openai_model")
                target_base_url = None
            elif target_prov == "ollama":
                api_key_input = "ollama"
                target_base_url = st.text_input(
                    "Ollama Base URL",
                    value=active_llm.base_url or "http://localhost:11434/v1",
                    key="cfg_ollama_url",
                )
                chosen_model = st.text_input("Ollama Model", value="llama3.2", key="cfg_ollama_model")
            else:
                api_key_input = ""
                chosen_model = "deterministic-template"
                target_base_url = None

            c_apply, c_test = st.columns(2)
            with c_apply:
                if st.button("Apply Config", key="btn_apply_llm", use_container_width=True):
                    new_client = get_llm_client(
                        api_key=api_key_input,
                        provider=target_prov,
                        model=chosen_model,
                        base_url=target_base_url,
                        force_mock=(target_prov == "mock"),
                    )
                    st.session_state["active_llm"] = new_client
                    config.USE_MOCK_LLM = (new_client.mode == "mock")
                    config.LLM_MODEL = new_client.model
                    config.LLM_PROVIDER = new_client.provider
                    st.success("Config saved!")
                    st.rerun()

            with c_test:
                if st.button("Test Ping", key="btn_test_llm", use_container_width=True):
                    test_client = get_llm_client(
                        api_key=api_key_input,
                        provider=target_prov,
                        model=chosen_model,
                        base_url=target_base_url,
                        force_mock=(target_prov == "mock"),
                    )
                    ok, msg = test_client.test_connection()
                    if ok:
                        st.success(f"✓ {msg}")
                    else:
                        st.error(f"✗ {msg}")

        st.markdown("---")
        if st.button("🚪 Log out", key="btn_logout_sidebar", type="secondary", use_container_width=True):
            st.session_state.pop("auth", None)
            st.rerun()

        st.caption("🔒 Raw records stay in the hospital · Peers see only aggregates · Not a medical device")

# If unauthenticated, stop after showing login
if not authenticated_hospital:
    st.stop()

just_logged = st.session_state.pop("just_logged_in", None)
if just_logged:
    st.toast(f"Access Granted · Connected to {just_logged}", icon="🔓")

# Header Brand & Subtitle
st.markdown(
    '<div class="motion-enter" style="margin-bottom:12px;display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:8px;">'
    '<div>'
    '<div class="title-gradient" style="font-size:32px;letter-spacing:-0.5px;">SAMHITA-AI</div>'
    "<div style=\"font-size:14px;color:#94A3B8;font-weight:500;margin-top:2px;\">Doctor's and Clinical Support System</div>"
    "</div>"
    f'<div style="display:flex;align-items:center;gap:8px;">'
    f'<span class="badge badge-peer"><span class="live-dot"></span>Node Online · Zero-PHI Mode</span>'
    f'<span class="badge badge-local">🏥 {authenticated_hospital}</span>'
    f'</div>'
    "</div>",
    unsafe_allow_html=True,
)

# Persistent mandatory banner (Hard rule 9)
st.markdown(
    banner("Decision support only. Not a medical device. Use synthetic or consented data."),
    unsafe_allow_html=True,
)

# Always-visible Left Vertical Navigation Bar + Main Clinical Workspace
if "active_nav" not in st.session_state or st.session_state["active_nav"] not in NAV_ITEMS:
    st.session_state["active_nav"] = NAV_ITEMS[0]

nav_col, main_col = st.columns([1.0, 5.0], gap="large")

with nav_col:
    st.markdown(
        '<div class="left-nav-marker" style="font-size:11px;font-weight:700;color:#94A3B8;letter-spacing:0.08em;text-transform:uppercase;margin-bottom:8px;">'
        '🧭 Clinical Modules'
        '</div>',
        unsafe_allow_html=True,
    )
    current_nav = st.session_state["active_nav"]
    for nav_idx, nav_label in enumerate(NAV_ITEMS):
        is_curr = nav_label == current_nav
        if st.button(
            nav_label,
            key=f"left_rail_nav_{nav_idx}",
            type="primary" if is_curr else "secondary",
            use_container_width=True,
        ):
            if not is_curr:
                st.session_state["active_nav"] = nav_label
                st.rerun()

    st.markdown(
        f'<div style="margin-top:10px;padding-top:10px;border-top:1px solid #263044;font-size:11.5px;color:#94A3B8;">'
        f'<span class="live-dot"></span>Cohort threshold: <b>k ≥ {config.K_MIN_SHARE}</b><br/>'
        f'<span style="color:#64748B;">Open top-left <b>&gt;&gt;</b> for AI &amp; node settings.</span>'
        f'</div>',
        unsafe_allow_html=True,
    )
    if st.button("🚪 Log out", key="btn_logout_rail", type="secondary", use_container_width=True):
        st.session_state.pop("auth", None)
        st.rerun()

with main_col:
    active_page = st.session_state.get("active_nav", NAV_ITEMS[0])

    if active_page == "💬 Clinical Consultation Chat":
        render_tab_chat(authenticated_hospital)
    elif active_page == "🩺 Patient Data Entry":
        render_tab_entry(authenticated_hospital)
    elif active_page == "🔒 Privacy & GEO Summaries":
        render_tab_privacy(authenticated_hospital)
    elif active_page == "📊 Hospital Analytics":
        render_tab_analytics(authenticated_hospital)
    elif active_page == "🔬 Medical Imaging AI":
        render_tab_imaging(authenticated_hospital)
    elif active_page == "📝 Prescription & Print":
        render_tab_prescription(authenticated_hospital)
