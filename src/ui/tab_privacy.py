import html
import json
from typing import Any, Optional
import streamlit as st
import streamlit.components.v1 as components
import config
from src.node.node import get_node


def _render_federated_topology_widget(active_hospital: str, total_cases: int) -> None:
    """Render an interactive animated HTML/SVG federated privacy flow diagram."""
    h_short_active = active_hospital.replace(" Multispeciality Hospital", "").replace(" Hospital", "")
    k_val = int(config.K_MIN_SHARE)
    nodes_json = json.dumps([
        {
            "name": h,
            "short": h.replace(" Multispeciality Hospital", "").replace(" Hospital", ""),
            "isActive": h == active_hospital,
            "cases": total_cases if h == active_hospital else "Peer Cohort",
        }
        for h in config.HOSPITALS
    ])

    widget_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <style>
      body {{
        margin: 0;
        padding: 0;
        background: transparent;
        font-family: 'Inter', 'Segoe UI', system-ui, sans-serif;
        color: #E2E8F0;
      }}
      .wrap {{
        background: linear-gradient(145deg, #131824 0%, #0F172A 100%);
        border: 1px solid #2B354C;
        border-radius: 14px;
        padding: 14px 18px;
      }}
      .top-bar {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 10px;
      }}
      .title {{
        font-size: 14px;
        font-weight: 700;
        color: #F8FAFC;
      }}
      .pill {{
        font-size: 11px;
        font-weight: 600;
        padding: 3px 10px;
        border-radius: 999px;
        background: #064E3B;
        color: #6EE7B7;
        border: 1px solid #059669;
      }}
      .grid {{
        display: grid;
        grid-template-columns: 1fr 120px 1fr;
        align-items: center;
        gap: 10px;
      }}
      .nodes {{
        display: flex;
        flex-direction: column;
        gap: 8px;
      }}
      .node-card {{
        background: #181E2C;
        border: 1px solid #2B354C;
        border-radius: 10px;
        padding: 9px 12px;
        cursor: pointer;
        transition: all 0.2s ease;
        display: flex;
        justify-content: space-between;
        align-items: center;
      }}
      .node-card:hover {{
        border-color: #38BDF8;
        transform: translateX(3px);
      }}
      .node-card.active {{
        border-color: #3B82F6;
        background: #1E293B;
        box-shadow: 0 0 12px rgba(59, 130, 246, 0.25);
      }}
      .node-name {{
        font-size: 12px;
        font-weight: 700;
        color: #F8FAFC;
      }}
      .node-sub {{
        font-size: 11px;
        color: #94A3B8;
        margin-top: 2px;
      }}
      .lock-tag {{
        font-size: 10px;
        font-weight: 700;
        color: #FCD34D;
        background: #451A03;
        border: 1px solid #D97706;
        padding: 2px 7px;
        border-radius: 6px;
        white-space: nowrap;
      }}
      .hub {{
        background: radial-gradient(circle at top left, #1E3A5F, #131824);
        border: 1px solid #3B82F6;
        border-radius: 12px;
        padding: 14px;
        text-align: center;
      }}
      .hub-title {{
        font-size: 13px;
        font-weight: 800;
        color: #93C5FD;
        margin-bottom: 4px;
      }}
      .hub-desc {{
        font-size: 11px;
        color: #CBD5E1;
        line-height: 1.4;
      }}
      .status-footer {{
        margin-top: 10px;
        padding: 8px 12px;
        background: #0B101B;
        border: 1px solid #1E293B;
        border-radius: 8px;
        font-size: 11px;
        color: #94A3B8;
        display: flex;
        justify-content: space-between;
        align-items: center;
      }}
      @keyframes pulseFlow {{
        0% {{ stroke-dashoffset: 24; opacity: 0.4; }}
        50% {{ opacity: 1; }}
        100% {{ stroke-dashoffset: 0; opacity: 0.4; }}
      }}
      .flow-line {{
        stroke: #34D399;
        stroke-width: 2.2;
        stroke-dasharray: 5 5;
        animation: pulseFlow 1.4s linear infinite;
      }}
    </style>
    </head>
    <body>
      <div class="wrap">
        <div class="top-bar">
          <div class="title">🌐 Live Federated Privacy Architecture (Click a Hospital Node)</div>
          <div class="pill">k-Anonymity Guard: k ≥ {k_val} · Active: {html.escape(h_short_active)}</div>
        </div>
        <div class="grid">
          <div class="nodes" id="nodeList"></div>
          <svg viewBox="0 0 120 150" width="100%" height="150">
            <path d="M 4 24 C 60 24, 60 75, 114 75" fill="none" class="flow-line"/>
            <path d="M 4 75 L 114 75" fill="none" class="flow-line"/>
            <path d="M 4 126 C 60 126, 60 75, 114 75" fill="none" class="flow-line"/>
            <text x="60" y="16" text-anchor="middle" fill="#6EE7B7" font-size="9" font-weight="600">Aggregates Only</text>
            <text x="60" y="143" text-anchor="middle" fill="#FCD34D" font-size="9" font-weight="600">0 Raw PHI Sent</text>
          </svg>
          <div class="hub">
            <div class="hub-title">🛡️ Central Clinical Coordinator</div>
            <div class="hub-desc">
              Receives only de-identified GroupSummaries (age brackets, cohort rates, &amp; Wilson CIs).<br/>
              <span style="color:#6EE7B7;font-weight:600;">Leak Detector: Active ✓</span>
            </div>
          </div>
        </div>
        <div class="status-footer" id="nodeDetail">
          <span>Selected Node: <b style="color:#F8FAFC;">{html.escape(active_hospital)}</b></span>
          <span style="color:#6EE7B7;">● Local SQLite + NER Firewall Active</span>
        </div>
      </div>
      <script>
        const nodes = {nodes_json};
        const listEl = document.getElementById('nodeList');
        const detailEl = document.getElementById('nodeDetail');
        function renderNodes(selectedIdx) {{
          listEl.innerHTML = '';
          nodes.forEach((n, idx) => {{
            const div = document.createElement('div');
            div.className = 'node-card' + (idx === selectedIdx ? ' active' : '');
            div.innerHTML = `
              <div>
                <div class="node-name">${{n.short}}${{n.isActive ? ' (You)' : ''}}</div>
                <div class="node-sub">${{typeof n.cases === 'number' ? n.cases + ' Local Records' : n.cases}}</div>
              </div>
              <span class="lock-tag">🔒 PHI Locked</span>
            `;
            div.onclick = () => {{
              renderNodes(idx);
              detailEl.innerHTML = `
                <span>Inspected Node: <b style="color:#F8FAFC;">${{n.name}}</b></span>
                <span style="color:#6EE7B7;">● Raw records isolated locally · Shares only k ≥ {k_val} cohort stats</span>
              `;
            }};
            listEl.appendChild(div);
          }});
        }}
        const initIdx = Math.max(0, nodes.findIndex(n => n.isActive));
        renderNodes(initIdx);
      </script>
    </body>
    </html>
    """
    components.html(widget_html, height=255, scrolling=False)


@st.fragment
def _render_privacy_inspector_fragment(
    hospital: str,
    node: Any,
    token: str,
    cases: list[str],
    card_map: dict[str, dict[str, Any]],
) -> None:
    """Fragment for filtering and inspecting individual de-identified patient records smoothly."""
    # Department filter and Patient Selector
    c_filter, c_select = st.columns([1, 2])
    with c_filter:
        dept_filter = st.selectbox(
            "Filter Department",
            ["All Departments"] + config.DEPARTMENTS,
            key="tab3_dept_filter",
        )

    filtered_cases = []
    for pid in cases:
        c = card_map.get(pid)
        dept = c.get("department", "General") if c else "General"
        if dept_filter == "All Departments" or dept == dept_filter:
            filtered_cases.append(pid)

    display_cases = filtered_cases if filtered_cases else cases

    def _format_patient_label(pid: str) -> str:
        c = card_map.get(pid)
        if c:
            dx = c.get("primary_diagnosis", "")
            gen = c.get("gender", "")
            age_b = c.get("age_bracket", "")
            return f"{pid} — {dx} ({age_b}, {gen})"
        return pid

    with c_select:
        selected_pid = st.selectbox(
            "Select Patient ID",
            display_cases,
            format_func=_format_patient_label,
            key="tab3_patient_select",
        )

    if not selected_pid:
        return

    # Load stored de-identified summary and card
    summary = node.get_summary(selected_pid, session_token=token) or {}
    card = card_map.get(selected_pid, {})
    if not card and hasattr(node, "get_record"):
        # Fallback card fields if not in card_map
        rec = node.get_record(token, selected_pid) or {}
        card = {
            "patient_id": selected_pid,
            "department": rec.get("department", "General"),
            "age_bracket": rec.get("personal", {}).get("age_bracket", "50-59"),
            "gender": rec.get("personal", {}).get("gender", "Female"),
            "primary_diagnosis": rec.get("clinical", {}).get("primary_diagnosis", "Hypertension"),
            "comorbidities_csv": ", ".join(rec.get("clinical", {}).get("comorbidities", [])),
            "visit_week": "2026-W20",
            "share_status": summary.get("share_status", "shared"),
        }

    # 1. Share Status Chip & One-Click Consult Action
    share_status = summary.get("share_status") or card.get("share_status", "blocked")
    block_reason = summary.get("block_reason") or "PII Leak Detected"

    c_status, c_consult = st.columns([2, 1])
    with c_status:
        if share_status == "shared":
            st.markdown(
                '<div style="display:inline-block;padding:6px 14px;background:#064E3B;color:#34D399;border-radius:20px;font-size:13px;font-weight:600;margin-bottom:8px;">'
                '✅ Shared to Hospital Federated Network'
                '</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div style="display:inline-block;padding:6px 14px;background:#7F1D1D;color:#F87171;border-radius:20px;font-size:13px;font-weight:600;margin-bottom:8px;">'
                f'🛑 Sharing Blocked ({html.escape(str(block_reason))})'
                f'</div>',
                unsafe_allow_html=True,
            )
        st.caption(f"De-identified profile for Patient ID: **{selected_pid}**")

    with c_consult:
        p_age_b = card.get("age_bracket", "50-59")
        p_gen = card.get("gender", "Female")
        p_dx = card.get("primary_diagnosis", "Condition")
        p_cm = card.get("comorbidities_csv", "")
        cm_str = f" and {p_cm}" if p_cm else ""
        if st.button(f"💬 Consult on {selected_pid} in Chat", key="btn_to_tab1", type="primary", use_container_width=True):
            st.session_state["pending_chat_prompt"] = (
                f"What is the recommended treatment for a {p_age_b} {p_gen.lower()} "
                f"with {p_dx.lower()}{cm_str.lower()}?"
            )
            st.session_state["active_nav"] = "💬 Clinical Consultation Chat"
            st.rerun(scope="app")

    # 2. Animated Privacy Pipeline Strip (Layer 1 Exact, Layer 2 Regex, Layer 3 NER, Layer 4 Leak Scan)
    priv_rep = summary.get("privacy_report", {})
    layers = priv_rep.get("layers", {})
    l1_stat = layers.get("exact", "ok")
    l2_stat = layers.get("regex", "ok")
    l3_stat = layers.get("ner", "ok")
    l4_stat = layers.get("leak_scan", "passed" if share_status == "shared" else "failed")
    total_scrubbed = sum((priv_rep.get("scrubbed_counts") or {}).values())

    badge_html = f"""
    <div class="motion-enter" style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;justify-content:space-between;background:#131722;border:1px solid #2B354C;border-radius:10px;padding:10px 14px;margin-bottom:16px;font-size:12px;">
        <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;">
            <div><b>Privacy Pipeline:</b></div>
            <div class="motion-enter stagger-1">L1 Exact Match: <span style="color:#34D399;font-weight:600;">● {html.escape(l1_stat.upper())}</span></div>
            <div class="motion-enter stagger-2">L2 Regex Scrub: <span style="color:#34D399;font-weight:600;">● {html.escape(l2_stat.upper())}</span></div>
            <div class="motion-enter stagger-3">L3 spaCy NER: <span style="color:#34D399;font-weight:600;">● {html.escape(l3_stat.upper())}</span></div>
            <div class="motion-enter stagger-4">L4 Leak Guardrail: <span style="color:{'#34D399' if l4_stat == 'passed' else '#F87171'};font-weight:600;">● {html.escape(l4_stat.upper())}</span></div>
        </div>
        <span class="badge badge-alg">🛡️ {total_scrubbed} PII tokens scrubbed</span>
    </div>
    """
    st.markdown(badge_html, unsafe_allow_html=True)

    # 3. Patient Demographics & Hospital Context (Age Bracket & Visit Week ONLY)
    st.markdown(
        f"""
        <div class="ui-card motion-enter" style="background:#181E2C;border:1px solid #2B354C;border-radius:8px;padding:14px;margin-bottom:16px;">
            <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(180px, 1fr));gap:12px;font-size:13px;">
                <div><b>Patient ID:</b> <code style="color:#38BDF8;">{html.escape(selected_pid)}</code></div>
                <div><b>Medical Department:</b> {html.escape(card.get('department', 'General'))}</div>
                <div><b>Age Bracket:</b> <b style="color:#F8FAFC;">{html.escape(str(card.get('age_bracket', 'Unknown')))}</b> <span style="color:#64748B;">(Exact age scrubbed)</span></div>
                <div><b>Gender:</b> {html.escape(str(card.get('gender', 'Unknown')))}</div>
                <div><b>Admission / Visit Week:</b> <b style="color:#F8FAFC;">{html.escape(str(card.get('visit_week', 'N/A')))}</b> <span style="color:#64748B;">(Exact date scrubbed)</span></div>
                <div><b>Primary Diagnosis:</b> <span style="color:#38BDF8;font-weight:600;">{html.escape(str(card.get('primary_diagnosis', 'None')))}</span></div>
            </div>
            <div style="margin-top:10px;font-size:13px;border-top:1px solid #2B354C;padding-top:8px;">
                <b>Comorbidities:</b> {html.escape(str(card.get('comorbidities_csv') or 'None reported'))}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 4. Render Sections from Stored summary.json
    headline = summary.get("headline", "")
    if headline:
        st.markdown(
            f"""
            <div style="background:#181E2C;border:1px solid #3B82F6;border-left:4px solid #3B82F6;border-radius:8px;padding:14px;color:#F8FAFC;font-size:14px;line-height:1.6;margin-bottom:16px;">
                <b>Executive BLUF Headline:</b> {html.escape(headline)}
            </div>
            """,
            unsafe_allow_html=True,
        )

    sections = summary.get("sections", [])
    if sections:
        for idx, sec in enumerate(sections, 1):
            h = sec.get("heading", f"Section {idx}")
            content = sec.get("content_markdown", "")
            st.markdown(f"#### {h}")
            st.markdown(content)
    else:
        chunk = summary.get("chunk_markdown", "")
        if chunk:
            st.markdown(chunk)

    st.markdown("<hr style='border:1px solid #2B354C;margin:20px 0;'>", unsafe_allow_html=True)

    # 5. Redaction Preview (Original vs Scrubbed & Entities Breakdown)
    with st.expander("🛡️ Redaction & PII Scrubbing Details", expanded=False):
        c_counts, c_spans = st.columns(2)
        with c_counts:
            st.markdown("##### Scrubbed Entity Counts")
            scrubbed_counts = priv_rep.get("scrubbed_counts", {})
            if scrubbed_counts:
                st.json(scrubbed_counts)
            else:
                st.caption("No direct identifiers detected in clinical notes.")

        with c_spans:
            st.markdown("##### Layer Attribution")
            by_layer = priv_rep.get("by_layer", {})
            if by_layer:
                st.json(by_layer)
            else:
                st.caption("Layer counts empty.")

        spans = summary.get("scrubbed_spans", [])
        if spans:
            st.markdown("##### Redacted Spans Log")
            st.dataframe(spans, use_container_width=True)

        excluded = priv_rep.get("excluded_fields", [])
        if excluded:
            st.caption(f"**Excluded Identity Fields (Never Stored or Shared):** {', '.join(excluded)}")

    # 6. Peer Toggle: Peer-View Preview (What collaborating hospitals receive)
    with st.expander("🌐 Peer View Preview (What collaborating peer nodes receive)", expanded=False):
        st.caption("This preview demonstrates the exact differential-privacy GroupSummary payload transmitted to collaborating peer hospitals.")
        try:
            peer_view = node.peer_preview(selected_pid, session_token=token)
            st.json(peer_view)
        except Exception as exc:
            st.error(f"Could not generate peer view preview: {exc}")


def render_tab_privacy(hospital: str) -> None:
    """Render Tab 3: De-Identified Patient Summary & Federated Privacy View."""
    st.markdown(
        '<div style="font-size:22px;font-weight:700;color:#F8FAFC;">Privacy & De-Identified Patient Summary</div>'
        '<div style="font-size:13px;color:#94A3B8;margin-bottom:16px;">'
        "Inspect the privacy-preserving, de-identified summary stored for network consultation. "
        "Direct identifiers are scrubbed locally; only decade age brackets and ISO visit weeks are retained.</div>",
        unsafe_allow_html=True,
    )

    auth_info = st.session_state.get("auth", {}) or {}
    token = auth_info.get("token")
    if not token:
        st.warning("Please log in to inspect patient summaries.")
        return

    node = get_node(hospital)
    cases = node.list_cases(session_token=token)

    _render_federated_topology_widget(hospital, len(cases))

    if not cases:
        st.info("No patient records found for this hospital. Please enter patient records in Tab 2.")
        return

    cards = node.card_rows(session_token=token) if hasattr(node, "card_rows") else []
    card_map = {c.get("patient_id"): c for c in cards}

    _render_privacy_inspector_fragment(hospital, node, token, cases, card_map)
