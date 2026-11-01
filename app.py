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
from src.node.node import get_node
from src.privacy.ner import is_spacy_available
from src.ui.components import banner, chip
from src.ui.login import require_login
from src.ui.styles import inject_styles
from src.ui.tab_analytics import render_tab_analytics
from src.ui.tab_chat import render_tab_chat
from src.ui.tab_entry import render_tab_entry
from src.ui.tab_privacy import render_tab_privacy
from src.voice import inject_voice_buttons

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

# Sidebar rendering
with st.sidebar:
    st.markdown('<div class="title-gradient">SAMHITA-AI</div>', unsafe_allow_html=True)
    st.caption("Doctor's and Clinical Support System")

    if authenticated_hospital:
        st.markdown("---")
        st.markdown(
            f'<div style="margin-bottom:8px;">'
            f'<span class="badge badge-local" style="font-size:13px;font-weight:600;">🏥 {authenticated_hospital}</span>'
            f"</div>",
            unsafe_allow_html=True,
        )
        if st.button("Log out", key="btn_logout", type="secondary"):
            st.session_state.pop("auth", None)
            st.rerun()

        # Node Status
        auth_info = st.session_state.get("auth") or {}
        token = auth_info.get("token")
        node = get_node(authenticated_hospital)
        try:
            node_stats = node.stats(session_token=token) if token else {}
        except Exception:
            node_stats = {}
        total_c = node_stats.get("total_cases", 0)
        shared_c = node_stats.get("shared_cases", 0)

        # Count configured peer hospitals in federation
        peers_count = len([h for h in config.HOSPITALS if h != authenticated_hospital])

        pubmed_ok = check_pubmed_online()
        medquad_indexed = is_medquad_indexed()
        medquad_n = count_medquad()

        st.markdown('<div class="section-heading" style="font-size:13px;">NODE STATUS</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div style="font-size:12px;color:var(--text);">'
            f"● Cases: {total_c} &nbsp; ● Sharing: {shared_c} &nbsp; ● Federation peers: {peers_count}"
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

        # Public Knowledge Controls
        st.markdown('<div class="section-heading" style="font-size:13px;margin-top:14px;">PUBLIC KNOWLEDGE</div>', unsafe_allow_html=True)
        if not medquad_indexed:
            if st.button("Index MedQuAD", key="btn_index_medquad"):
                prog_bar = st.progress(0, text="Indexing MedQuAD corpus...")

                def _prog(pct: float, msg: str) -> None:
                    prog_bar.progress(min(int(pct * 100), 100), text=msg)

                download_and_index_medquad(progress_callback=_prog)
                st.success("MedQuAD indexed successfully.")
                st.rerun()
        else:
            if st.button("Re-index MedQuAD", key="btn_reindex_medquad"):
                prog_bar = st.progress(0, text="Re-indexing MedQuAD corpus...")

                def _prog_re(pct: float, msg: str) -> None:
                    prog_bar.progress(min(int(pct * 100), 100), text=msg)

                download_and_index_medquad(progress_callback=_prog_re)
                st.success("MedQuAD re-indexed.")
                st.rerun()

        # Privacy Engine Status
        st.markdown('<div class="section-heading" style="font-size:13px;margin-top:14px;">PRIVACY ENGINE</div>', unsafe_allow_html=True)
        spacy_ok = is_spacy_available()
        st.markdown(
            f'<span class="badge badge-peer">Exact ✓</span> '
            f'<span class="badge badge-peer">Regex ✓</span> '
            f'<span class="badge {"badge-peer" if spacy_ok else "badge-warn"}">spaCy {"✓" if spacy_ok else "✗"}</span>',
            unsafe_allow_html=True,
        )

        # LLM Engine & Embedding Backend
        st.markdown('<div class="section-heading" style="font-size:13px;margin-top:14px;">BACKEND ENGINE</div>', unsafe_allow_html=True)
        llm_label = "MOCK LLM" if config.USE_MOCK_LLM else config.LLM_MODEL
        st.markdown(
            f'<span class="badge badge-alg">{llm_label}</span> '
            f'<span class="badge">{config.EMBEDDING_BACKEND}</span>',
            unsafe_allow_html=True,
        )

        # Privacy Contract Notice
        st.markdown('<div class="section-heading" style="font-size:13px;margin-top:14px;">PRIVACY CONTRACT</div>', unsafe_allow_html=True)
        st.caption("🔒 Raw records stay in the hospital · Peers see only aggregates · Transfers are logged")

        st.caption("Simulated nodes in one app · Not a medical device")

# If unauthenticated, stop after showing login
if not authenticated_hospital:
    st.stop()

# Header Brand & Subtitle
st.markdown(
    '<div style="margin-bottom:12px;">'
    '<div class="title-gradient" style="font-size:32px;letter-spacing:-0.5px;">SAMHITA-AI</div>'
    "<div style=\"font-size:14px;color:#94A3B8;font-weight:500;margin-top:2px;\">Doctor's and Clinical Support System</div>"
    "</div>",
    unsafe_allow_html=True,
)

# Persistent mandatory banner (Hard rule 9)
st.markdown(
    banner("Decision support only. Not a medical device. Use synthetic or consented data."),
    unsafe_allow_html=True,
)

# 4 Main Tabs with EXACT Titles (Section 12.2)
t_chat, t_entry, t_priv, t_analytics = st.tabs(
    [
        "💬 Clinical Consultation Chat",
        "🩺 Patient Data Entry",
        "🔒 Privacy & GEO Summaries",
        "📊 Hospital Analytics",
    ]
)

with t_chat:
    render_tab_chat(authenticated_hospital)

with t_entry:
    render_tab_entry(authenticated_hospital)

with t_priv:
    render_tab_privacy(authenticated_hospital)

with t_analytics:
    render_tab_analytics(authenticated_hospital)
