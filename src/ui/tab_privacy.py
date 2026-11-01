from typing import Any
import pandas as pd
import streamlit as st
import config
from src.evaluation import evaluate_hospital_cases, evaluate_self_retrieval
from src.node.node import get_node
from src.ui.components import card, chip, empty_state, stat


def render_tab_privacy(hospital: str) -> None:
    """Render Tab 3: Privacy & GEO Summaries displaying redaction verification and GEO chunks."""
    st.markdown(
        '<div style="font-size:22px;font-weight:700;color:#F8FAFC;">Privacy & GEO Summaries</div>'
        '<div style="font-size:13px;color:#94A3B8;margin-bottom:12px;">'
        f"Inspect de-identification layers, GEO chunk optimization, and peer aggregation for {hospital}.</div>",
        unsafe_allow_html=True,
    )

    auth_info = st.session_state.get("auth", {}) or {}
    token = auth_info.get("token")
    if not token:
        st.warning("Please log in to inspect privacy and GEO summaries.")
        return

    node = get_node(hospital)
    cases = node.list_cases(session_token=token)

    if not cases:
        st.markdown(
            empty_state("🔒", "No summaries yet", "Save a patient in Tab 2 to inspect privacy and GEO summaries"),
            unsafe_allow_html=True,
        )
        return

    # Calculate top stats
    summaries = [node.get_summary(pid, session_token=token) for pid in cases]
    summaries = [s for s in summaries if s]

    total_cases = len(summaries)
    shared_cases = sum(1 for s in summaries if s.get("share_status") == "shared")
    blocked_cases = sum(1 for s in summaries if s.get("share_status") == "blocked")
    total_scrubbed = sum(
        sum(s.get("privacy_report", {}).get("scrubbed_counts", {}).values())
        for s in summaries
    )

    s1, s2, s3, s4 = st.columns(4)
    with s1:
        st.markdown(stat("Total Cases", total_cases), unsafe_allow_html=True)
    with s2:
        st.markdown(stat("Shared with Peers", shared_cases, "minimum cohort size plus cell suppression"), unsafe_allow_html=True)
    with s3:
        st.markdown(stat("Blocked (Withheld)", blocked_cases, "Leak / Privacy gate"), unsafe_allow_html=True)
    with s4:
        st.markdown(stat("Total Items Scrubbed", total_scrubbed, "Multi-layer engine"), unsafe_allow_html=True)

    st.markdown("---")

    # Filter by department or search
    f_col1, f_col2 = st.columns([1, 2])
    with f_col1:
        dept_filter = st.selectbox("Filter Department", ["All"] + config.DEPARTMENTS)
    with f_col2:
        filtered_cases = []
        for pid in cases:
            rec = node.get_record(token, pid)
            if rec and (dept_filter == "All" or rec.get("department") == dept_filter):
                filtered_cases.append(pid)

        selected_pid = st.selectbox("Select Patient Record", filtered_cases if filtered_cases else cases)

    if not selected_pid:
        return

    summary = node.get_summary(selected_pid, session_token=token)
    record = node.get_record(token, selected_pid)
    if not summary or not record:
        st.error("Summary or record data unavailable.")
        return

    priv_rep = summary.get("privacy_report", {})
    layers = priv_rep.get("layers", {})
    counts = priv_rep.get("scrubbed_counts", {})
    by_layer = priv_rep.get("by_layer", {})

    # 1. Privacy Pipeline Strip
    st.markdown('<div class="section-heading">1. Privacy Pipeline De-Identification Strip</div>', unsafe_allow_html=True)
    p_strip = f"""
    <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px;">
        <span class="badge badge-peer">Exact Match: {layers.get('exact', 'ok').upper()} ({by_layer.get('exact', 0)})</span>
        <span class="badge badge-peer">Regex Engine: {layers.get('regex', 'ok').upper()} ({by_layer.get('regex', 0)})</span>
        <span class="badge badge-peer">spaCy NER: {layers.get('ner', 'ok').upper()} ({by_layer.get('ner', 0)})</span>
        <span class="badge {'badge-peer' if layers.get('leak_scan') == 'passed' else 'badge-warn'}">
            Leak Scan: {layers.get('leak_scan', 'passed').upper()}
        </span>
    </div>
    """
    st.markdown(p_strip, unsafe_allow_html=True)

    # 2. Redaction Preview (side-by-side)
    st.markdown('<div class="section-heading">2. Redaction & De-Identification Preview</div>', unsafe_allow_html=True)
    red1, red2 = st.columns(2)
    with red1:
        st.markdown("**Entered Record (Local Only - Unscrubbed)**")
        raw_display = (
            f"Patient: {record.get('personal', {}).get('full_name', 'N/A')}\n"
            f"DOB: {record.get('personal', {}).get('dob', 'N/A')} (Age {record.get('personal', {}).get('age')})\n"
            f"Phone: {record.get('personal', {}).get('phone', 'N/A')}\n"
            f"Email: {record.get('personal', {}).get('email', 'N/A')}\n"
            f"Address: {record.get('personal', {}).get('address', 'N/A')}\n"
            f"Clinical Summary: {record.get('outcome', {}).get('summary', '')}"
        )
        st.code(raw_display, language="text")

    with red2:
        st.markdown("**De-Identified Working Text**")
        chunk_text = summary.get("chunk_markdown", "")
        # Apply visual highlight styling to redacted tags
        highlighted = (
            chunk_text.replace("[NAME]", '<span class="redact">[NAME]</span>')
            .replace("[PHONE]", '<span class="redact">[PHONE]</span>')
            .replace("[EMAIL]", '<span class="redact">[EMAIL]</span>')
            .replace("[DATE]", '<span class="redact">[DATE]</span>')
            .replace("[LOCATION]", '<span class="redact">[LOCATION]</span>')
            .replace("[ID]", '<span class="redact">[ID]</span>')
            .replace("[AGE]", '<span class="redact">[AGE]</span>')
        )
        st.markdown(
            f'<div class="deid-preview-box" style="background:#131722 !important;border:1px solid #2B354C !important;color:#F1F5F9 !important;padding:14px;border-radius:8px;font-size:13px;max-height:220px;overflow-y:auto;line-height:1.6;">\n\n'
            f"{highlighted}\n\n</div>",
            unsafe_allow_html=True,
        )

    # Breakdown table of scrubbed counts
    df_counts = pd.DataFrame([counts])
    st.caption("Scrubbed Token Counts by Entity Category:")
    st.dataframe(df_counts, use_container_width=True)

    # 3. GEO Summary as HEADING + CONTENT
    st.markdown('<div class="section-heading">3. Generative Engine Optimization (GEO) Summary</div>', unsafe_allow_html=True)
    headline = summary.get("headline", "")
    st.markdown(
        card(
            content=f"""
            <div style="font-weight:600;font-size:15px;color:#F8FAFC;margin-bottom:10px;line-height:1.5;">{headline}</div>
            <div>
                {chip(record.get('department', 'General'), 'local')}
                {chip(f"Age: {summary.get('age_bracket', 'Unknown')}", 'default')}
                {chip(record.get('personal', {}).get('gender', 'Unknown'), 'default')}
                {chip(f"Status: {record.get('outcome', {}).get('status', 'Unknown')}", 'peer')}
                {chip('🟢 Shared' if summary.get('share_status') == 'shared' else '🔴 Blocked', 'peer' if summary.get('share_status') == 'shared' else 'warn')}
                {chip(f"v{summary.get('version', 1)}", 'default')}
            </div>
            """,
            title="Bottom-Line-Up-Front (BLUF) Headline",
        ),
        unsafe_allow_html=True,
    )

    v_b = int(summary.get("fact_visibility_before", 0) * 100)
    v_a = int(summary.get("fact_visibility_after", 0) * 100)
    rep_v = summary.get("repair_verified", False)

    st.markdown(
        f'<div style="background:#131722;border:1px solid #2B354C;border-radius:8px;padding:12px;margin:8px 0 14px 0;display:flex;gap:20px;align-items:center;">'
        f'<div><span style="color:#94A3B8;font-size:12px;">Repair Verification:</span> <b style="color:{"#34D399" if rep_v else "#FBBF24"};">{"✅ Verified" if rep_v else "⚠️ Incomplete"}</b></div>'
        f'<div><span style="color:#94A3B8;font-size:12px;">Fact Visibility (First 400 chars):</span> <b style="color:#38BDF8;">{v_b}% → {v_a}%</b></div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    with st.expander("Full Structured Sections (9 Clinical GEO Sections)", expanded=False):
        for sec in summary.get("sections", []):
            st.markdown(f"**{sec.get('heading', 'Section')}**")
            st.markdown(sec.get("content_markdown", ""), unsafe_allow_html=True)
            st.divider()

    # 4. Privacy Report Card
    st.markdown('<div class="section-heading">4. Compliance & Privacy Report</div>', unsafe_allow_html=True)
    st.markdown(
        card(
            content=f"""
            <ul>
                <li><b>Excluded Fields:</b> {", ".join(priv_rep.get('excluded_fields', []))}</li>
                <li><b>Individual Sharing:</b> Strictly Never. Raw patient records and individual files never leave {hospital}.</li>
                <li><b>Federation Contract:</b> Only Group Summaries with minimum cohort size plus cell suppression (K ≥ {config.K_MIN_SHARE}) are transmitted to peer nodes.</li>
                <li><b>Share Status:</b> {'Eligible for federated queries' if summary.get('share_status') == 'shared' else f'Blocked ({summary.get("block_reason")})'}</li>
            </ul>
            """,
            title="Privacy Guardrails",
        ),
        unsafe_allow_html=True,
    )

    # 5. Peer View Toggle
    st.markdown('<div class="section-heading">5. Federated Peer View Preview</div>', unsafe_allow_html=True)
    show_peer = st.toggle("Show what peer hospitals see for this cohort profile", value=False)
    if show_peer:
        peer_data = node.peer_preview(selected_pid, session_token=token)
        if peer_data and not peer_data.get("error"):
            st.json(peer_data)
        else:
            st.info(
                f"Not eligible: peers would see nothing. Fewer than {config.K_MIN_SHARE} matching cases exist in this cohort."
            )

    # 6. GEO Diagnostics
    st.markdown('<div class="section-heading">6. GEO Diagnostics & Failure Modes</div>', unsafe_allow_html=True)
    diag_rows = []
    for d in summary.get("diagnoses", []):
        diag_rows.append({
            "Category": d.get("category"),
            "Failure Mode": d.get("failure_mode"),
            "Severity": f"{d.get('severity', 0.0):.2f}",
            "Repair Tool": d.get("repair_tool"),
        })

    if diag_rows:
        st.dataframe(pd.DataFrame(diag_rows), use_container_width=True)
    else:
        st.caption("No GEO failure modes flagged for this case.")

    with st.expander("Diagnostic Agent Repair Log", expanded=False):
        for l in summary.get("log", []):
            st.caption(f"• {l}")

    with st.expander("⚠️ Raw Patient Record (Local Hospital File - Contains PII)", expanded=False):
        st.caption("Confidential: Accessible only to authorized local personnel within this hospital.")
        st.json(record)

    # 7. GEO Impact Expander
    st.markdown('<div class="section-heading">7. GEO Impact & Self-Retrieval Evaluation</div>', unsafe_allow_html=True)
    with st.expander("📊 GEO Impact: Structural Optimization & Benchmark Retrieval", expanded=False):
        struct_eval = evaluate_hospital_cases(hospital)
        m = struct_eval.get("metrics", {})
        if m:
            st.markdown(f"**Structural Metrics across {struct_eval.get('cases_count')} Cases:**")
            em1, em2, em3 = st.columns(3)
            with em1:
                st.metric("Avg Words (Raw vs GEO)", f"{m.get('avg_geo_words')} w", delta=f"{round(m.get('avg_geo_words', 0) - m.get('avg_raw_words', 0), 1)} w")
            with em2:
                st.metric("Avg Tables (Markdown)", f"{m.get('avg_geo_tables')}", delta=f"{round(m.get('avg_geo_tables', 0) - m.get('avg_raw_tables', 0), 2)}")
            with em3:
                st.metric("BLUF Rate", f"{int(m.get('bluf_rate', 0) * 100)}%")

        st.divider()
        st.markdown("**Self-Retrieval Benchmark (Raw vs GEO Chunks):**")
        retrieval_res = evaluate_self_retrieval(hospital)
        if not retrieval_res.get("eligible"):
            st.info(f"ℹ️ {retrieval_res.get('reason')}")
        else:
            st.caption(f"Note: {retrieval_res.get('disclaimer')}")
            rc1, rc2 = st.columns(2)
            with rc1:
                st.metric(
                    "Recall@5 (GEO vs Raw)",
                    f"{retrieval_res.get('geo_recall_5')}",
                    delta=f"{retrieval_res.get('delta_recall'):+}",
                )
            with rc2:
                st.metric(
                    "MRR (GEO vs Raw)",
                    f"{retrieval_res.get('geo_mrr')}",
                    delta=f"{retrieval_res.get('delta_mrr'):+}",
                )

            # Chart comparison
            chart_df = pd.DataFrame({
                "Metric": ["Recall@5", "MRR"],
                "Raw Scrubbed": [retrieval_res.get("raw_recall_5", 0), retrieval_res.get("raw_mrr", 0)],
                "GEO Optimized": [retrieval_res.get("geo_recall_5", 0), retrieval_res.get("geo_mrr", 0)],
            }).set_index("Metric")
            st.bar_chart(chart_df, use_container_width=True)

            with st.expander("Case-by-case Retrieval Ranks", expanded=False):
                st.dataframe(pd.DataFrame(retrieval_res.get("cases", [])), use_container_width=True)
