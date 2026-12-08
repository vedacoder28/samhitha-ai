from typing import Any, Optional
import time
import altair as alt
import pandas as pd
import html
import streamlit as st
import config
from src.central.chat.orchestrator import handle_message
from src.central.chat.state import ConversationState, Turn
from src.central.chat.streaming import stream_answer_chunks
from src.node.node import get_node
from src.ui.agent_trace import render_agent_trace
from src.ui.components import (
    board_column,
    card,
    chip,
    empty_state,
    literature_card,
    peer_card,
    pluralize_cases,
    pluralize_items,
)


def render_tab_chat(hospital: str) -> None:
    """Render Tab 1: Clinical Consultation Chat with federated orchestration and evidence attribution."""
    if "chat_state" not in st.session_state:
        st.session_state["chat_state"] = ConversationState()

    chat_state: ConversationState = st.session_state["chat_state"]
    auth_info = st.session_state.get("auth", {}) or {}
    token = auth_info.get("token")
    if not token:
        st.warning("Please log in to access clinical consultation chat.")
        return

    node = get_node(hospital)
    total_local_cases = node.count_cases(session_token=token)

    # Header controls
    c_head, c_clear = st.columns([5, 1])
    with c_head:
        st.markdown(
            '<div style="font-size:22px;font-weight:700;color:#F8FAFC;">Clinical Consultation Chat</div>'
            '<div style="font-size:13px;color:#94A3B8;margin-bottom:10px;">'
            "Federated, privacy-preserving clinical decision support with Generative Engine Optimization</div>",
            unsafe_allow_html=True,
        )
    with c_clear:
        if st.button("Clear chat", key="btn_clear_chat", help="Reset conversation history"):
            st.session_state["chat_state"] = ConversationState()
            st.rerun()

    # Empty thread greeting and starter pills
    prompt_to_send = st.session_state.pop("pending_chat_prompt", None)
    if not chat_state.turns:
        st.markdown(
            card(
                content="""
                Ask clinical cohort questions to query your hospital's cases, federated peer summaries, and public biomedical literature.
                All patient identifiers are scrubbed locally before search.
                """,
                title=f"Welcome, {hospital} Physician",
                subtitle="Decision support only. Not a medical device.",
            ),
            unsafe_allow_html=True,
        )

        if total_local_cases == 0:
            st.info("ℹ️ Add patients in Tab 2 to enable hospital evidence. Chat currently operates on public sources.")

        st.markdown('<div style="font-size:13px;font-weight:600;margin:14px 0 8px 0;color:#F1F5F9;">Starter Questions:</div>', unsafe_allow_html=True)
        col1, col2 = st.columns(2)
        with col1:
            if st.button("💊 52F - Hypertension", key="pill_1", use_container_width=True):
                prompt_to_send = "52F - Hypertension"
            if st.button("🩺 58F - CKD Stage 3 + Type 2 Diabetes", key="pill_2", use_container_width=True):
                prompt_to_send = "58F - CKD Stage 3 + Type 2 Diabetes"
        with col2:
            if st.button("❤️ 72M - Heart Failure + Atrial Fibrillation", key="pill_3", use_container_width=True):
                prompt_to_send = "72M - Heart Failure + Atrial Fibrillation"
            if st.button("🧠 35F - Migraine", key="pill_4", use_container_width=True):
                prompt_to_send = "35F - Migraine"

    # Quick Patient ID Query from Tab 3/Hospital Cases (available in chat anytime)
    auth_info = st.session_state.get("auth", {}) or {}
    tok = auth_info.get("token")
    if tok:
        hospital_pids = node.list_cases(session_token=tok)
        if hospital_pids:
            with st.expander("🔍 Consult on an Existing Hospital Patient (from Tab 3)", expanded=not bool(chat_state.turns)):
                sel_p = st.selectbox("Choose Patient ID to Consult", hospital_pids, key="tab1_patient_picker")
                rec_sel = node.get_record(tok, sel_p) if sel_p else None
                if rec_sel:
                    age_p = rec_sel.get("personal", {}).get("age", 50)
                    gen_p = rec_sel.get("personal", {}).get("gender", "Female")
                    dx_p = rec_sel.get("clinical", {}).get("primary_diagnosis", "")
                    cm_p = rec_sel.get("clinical", {}).get("comorbidities", [])
                    cm_s = f" and {', '.join(cm_p)}" if cm_p else ""
                    suggested_q = f"What is the recommended treatment for a {age_p} year old {gen_p.lower()} with {dx_p.lower()}{cm_s.lower()}?"
                    esc_q = html.escape(suggested_q)
                    st.markdown(f'<div style="font-size:12px;color:#94A3B8;margin-bottom:6px;">Synthesized Query: <b style="color:#F8FAFC;">{esc_q}</b></div>', unsafe_allow_html=True)
                    if st.button("🚀 Consult on this Patient", key="btn_run_patient_consult", type="primary"):
                        prompt_to_send = suggested_q
                else:
                    if st.button("🚀 Consult on this Patient", key="btn_run_patient_consult", type="primary"):
                        prompt_to_send = f"What is the recommended treatment for patient {sel_p}?"

    # Render conversation history with user question and assistant reply
    user_msgs = [m.get("content", "") for m in chat_state.messages if m.get("role") == "user"]
    for idx, turn in enumerate(chat_state.turns):
        user_q = getattr(turn, "user_query", "") or (user_msgs[idx] if idx < len(user_msgs) else "")
        if user_q:
            with st.chat_message("user"):
                st.markdown(f"**{user_q}**")
        _render_turn(turn, is_live=False, hospital=hospital)

    # Chat input box
    chat_input_val = st.chat_input("Ask a clinical question (e.g. 52F - Hypertension, 35F - Migraine)...")
    if chat_input_val:
        prompt_to_send = chat_input_val

    if prompt_to_send:
        # Display user message immediately
        with st.chat_message("user"):
            st.markdown(f"**{prompt_to_send}**")

        # Run orchestrator with live multi-step status stepper
        with st.chat_message("assistant"):
            with st.status("⚡ Orchestrating privacy-preserving clinical consultation...", expanded=True) as orch_status:
                st.write("🛡️ Step 1: Scrubbing local PII identifiers (Exact + Regex + NER)...")
                time.sleep(0.12)
                st.write("🏥 Step 2: Querying local hospital SQLite cohort...")
                time.sleep(0.12)
                st.write(f"🌐 Step 3: Polling federated peer aggregates (k ≥ {config.K_MIN_SHARE})...")
                active_llm = st.session_state.get("active_llm")
                turn = handle_message(
                    text=prompt_to_send,
                    state=chat_state,
                    hospital=hospital,
                    session_token=token,
                    llm=active_llm,
                )
                st.write("📖 Step 4: Grounding synthesis with PubMed & MedQuAD evidence...")
                orch_status.update(label="✅ Federated evidence ready", state="complete", expanded=False)
            _render_turn(turn, is_live=True, hospital=hospital)
            st.rerun()


def _render_turn(turn: Turn, is_live: bool, hospital: str) -> None:
    """Render a single consultation turn including reply, three-panel board, charts, citations, and XAI."""
    with st.chat_message("assistant"):
        # 1. Agent Trace (collapsed in 'How this was found' expander)
        if turn.tool_calls:
            with st.expander("How this was found", expanded=False):
                render_agent_trace(
                    steps=turn.tool_calls,
                    label=f"{len(turn.tool_calls)} tools · {sum(t.get('ms', 0) for t in turn.tool_calls) / 1000.0:.2f} s",
                    expanded=True,
                )

        # 2. Streamed or Instant Answer
        if is_live:
            st.write_stream(stream_answer_chunks(turn.reply_text, delay_s=0.005))
        else:
            st.markdown(turn.reply_text)

        # 3. Three-Panel Response Board (Replaces old source chips)
        if turn.board:
            _render_response_board(turn.board, hospital)

        # 4. Bar Charts
        _render_turn_charts(turn)

        # 5. Citations Expander
        if turn.sources:
            with st.expander(f"📚 Citations & Cohort Cards ({len(turn.sources)})", expanded=False):
                for src in turn.sources:
                    tag = src.get("tag", "Source")
                    title = src.get("title", "")
                    excerpt = src.get("excerpt", "")
                    url = src.get("url", "")
                    payload = src.get("payload", {})

                    st.markdown(f"**{tag}** — {title}")
                    if excerpt:
                        st.caption(excerpt)
                    if url:
                        st.markdown(f"[View Publication / Reference]({url})")

                    # If cohort summary with treatment table
                    if payload and "treatments" in payload and payload.get("treatments"):
                        df_treat = pd.DataFrame(payload["treatments"])
                        st.dataframe(df_treat, use_container_width=True)
                    st.divider()

        # 6. Why This Evidence (XAI)
        if turn.xai:
            with st.expander("🔍 Why this evidence? (Explainable AI & Peer Ranking)", expanded=False):
                xai = turn.xai
                if xai.get("explain_match"):
                    em = xai["explain_match"]
                    st.markdown("**Cohort Alignment (Why this evidence):**")
                    st.write(f"- Primary Diagnosis Matched: {'✅ Yes' if em.get('diagnosis') else '❌ No'}")
                    if em.get("comorbidities_shared"):
                        st.write(f"- Shared Comorbidities: {', '.join(em['comorbidities_shared'])}")
                    if em.get("comorbidities_missing"):
                        st.write(f"- Query Comorbidities Not in Cohort: {', '.join(em['comorbidities_missing'])}")
                    if em.get("age_delta") is not None:
                        st.write(f"- Age Gap: ±{em['age_delta']} years")
                    st.divider()

                st.markdown(f"**Cohort Match:** {xai.get('headline', '')}")
                if "cohort_similarity_pct" in xai:
                    sim_val = float(xai["cohort_similarity_pct"]) / 100.0
                    st.write(f"Cohort Demographic & Clinical Similarity: {sim_val:.1%}")
                    st.progress(min(max(sim_val, 0.0), 1.0))
                elif "similarity" in xai:
                    sim_val = float(xai["similarity"])
                    st.write(f"Cohort Demographic & Clinical Similarity: {sim_val:.1%}")
                    st.progress(min(max(sim_val, 0.0), 1.0))

                if xai.get("ranking_explanations"):
                    st.markdown("**Peer Hospital Contribution Breakdown:**")
                    for rexp in xai["ranking_explanations"]:
                        st.markdown(f"- **{rexp.get('hospital')}:** {rexp.get('explanation')}")

                st.info(
                    "🔒 **Hospital Privacy Guarantee:** Individual medical records never leave their home hospital. "
                    "Peers share only aggregate summaries with minimum cohort size plus cell suppression (K ≥ 5)."
                )

        # 7. Quick feedback
        f_col1, f_col2, _ = st.columns([1, 1, 8])
        with f_col1:
            if st.button("👍", key=f"up_{turn.id}", help="Accurate and helpful"):
                st.toast("Feedback recorded: Accurate")
        with f_col2:
            with st.popover("👎"):
                st.caption("Help improve Fed-AgentGEO")
                if st.button("Incomplete evidence", key=f"fb_inc_{turn.id}"):
                    st.toast("Feedback recorded: Incomplete")
                if st.button("Hallucinated figure", key=f"fb_hal_{turn.id}"):
                    st.toast("Feedback recorded: Hallucinated")
                if st.button("Irrelevant peer", key=f"fb_peer_{turn.id}"):
                    st.toast("Feedback recorded: Irrelevant peer")


def _render_response_board(board: dict[str, Any], own_hospital: str) -> None:
    """Render 3-panel federated response board: Your Hospital, Collaborating Hospitals, Public Literature."""
    local = board.get("local", {})
    peers = board.get("peers", [])
    public = board.get("public", {})

    has_local = bool(local.get("matching_cases") and local.get("matching_cases", 0) > 0)
    has_peers = any(p.get("eligible") for p in peers)
    has_public = bool(public.get("pubmed") or public.get("medquad"))
    if not has_local and not has_peers and not has_public:
        return

    st.markdown('<div style="height:12px;"></div>', unsafe_allow_html=True)
    c_local, c_peers, c_public = st.columns(3)

    # -------------------------------------------------------------
    # Column 1: 🏥 Your hospital (blue accent)
    # -------------------------------------------------------------
    with c_local:
        count_lbl = pluralize_cases(local.get('matching_cases', 0)) if has_local else "0 cases"
        sum_line = local.get("summary_line", "")
        body_content = ""
        if has_local:
            hosp_name = local.get("hospital", own_hospital)
            headline = local.get("headline", "")
            tag_chip = chip(local.get("tag", ""), variant="local") if local.get("tag") else ""

            treat_rows = ""
            for t in local.get("treatments", []):
                drug = t.get("drug", "")
                cases = t.get("cases", "")
                imp = f"{t.get('improved', '')} improved" if "improved" in t else ""
                treat_rows += (
                    f'<tr style="border-bottom:1px solid #1E293B;font-size:12px;">'
                    f'<td style="padding:4px 6px;color:#F1F5F9;">{drug}</td>'
                    f'<td style="padding:4px 6px;color:#94A3B8;">{cases}</td>'
                    f'<td style="padding:4px 6px;color:#60A5FA;">{imp}</td>'
                    f'</tr>'
                )
            treat_table = (
                f'<table style="width:100%;border-collapse:collapse;margin-top:8px;">'
                f'<thead><tr style="font-size:11px;color:#94A3B8;text-align:left;border-bottom:1px solid #334155;">'
                f'<th style="padding:4px 6px;">Treatment</th><th style="padding:4px 6px;">Cases</th><th style="padding:4px 6px;">Outcome</th>'
                f'</tr></thead><tbody>{treat_rows}</tbody></table>'
                if treat_rows
                else ""
            )

            cohort_html = (
                f'<div class="ui-card" style="padding:12px;margin-bottom:10px;background:#181E2C;border:1px solid #2B354C;border-radius:8px;">'
                f'<div style="font-weight:700;color:#F8FAFC;font-size:14px;margin-bottom:4px;">{hosp_name} Cohort</div>'
                f'<div style="font-size:12px;color:#CBD5E1;line-height:1.4;margin-bottom:6px;">{headline}</div>'
                f'{treat_table}'
                f'<div style="margin-top:8px;">{tag_chip}</div>'
                f'</div>'
            )
            body_content += cohort_html

            for c in local.get("cases", []):
                pid = c.get("patient_id", "")
                hd = c.get("headline", "")
                badges = c.get("badges", "")
                sim = c.get("similarity")
                sim_str = f" · similarity {int(round(sim * 100))}%" if isinstance(sim, (int, float)) else ""
                c_tag = chip(c.get("tag", ""), variant="local")
                case_card = (
                    f'<div style="background:#131722;border:1px solid #2B354C;border-radius:8px;padding:10px;margin-bottom:8px;">'
                    f'<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:4px;">'
                    f'<span style="font-weight:600;font-size:12px;color:#93C5FD;">Case #{pid}{sim_str}</span>'
                    f'<span style="font-size:11px;color:#94A3B8;">{badges}</span>'
                    f'</div>'
                    f'<div style="font-size:12px;color:#E2E8F0;line-height:1.4;margin-bottom:6px;">{hd}</div>'
                    f'{c_tag}'
                    f'</div>'
                )
                body_content += case_card
        else:
            reason = local.get("empty_reason") or f"No similar cases at {own_hospital}"
            body_content = empty_state(icon="🏥", title="No local cases", hint=reason)

        st.markdown(
            board_column(
                title="Your hospital",
                icon="🏥",
                accent="blue",
                count=count_lbl,
                summary=sum_line,
                body_html=body_content,
            ),
            unsafe_allow_html=True,
        )

    # -------------------------------------------------------------
    # Column 2: 🌐 Collaborating hospitals (green accent)
    # -------------------------------------------------------------
    with c_peers:
        eligible_peers = [p for p in peers if p.get("eligible")]
        count_lbl = f"{len(eligible_peers)} eligible"
        top_summary = eligible_peers[0].get("summary_line", "") if eligible_peers else ""
        body_content = ""

        if not peers:
            body_content = empty_state(
                icon="🌐",
                title="No collaborating peers",
                hint=f"No eligible collaborating hospital (needs {config.K_MIN_SHARE}+ matching cases)",
            )
        else:
            for p in peers:
                pub = p.get("published", {})
                t_rows = pub.get("treatments", [])
                p_html = peer_card(
                    hospital=p.get("hospital", ""),
                    rank=p.get("rank"),
                    score=p.get("score"),
                    eligible=p.get("eligible", False),
                    headline=pub.get("headline", ""),
                    treatment_rows=t_rows,
                    tag=p.get("tag", ""),
                    empty_reason=p.get("empty_reason"),
                )
                body_content += p_html

        st.markdown(
            board_column(
                title="Collaborating hospitals",
                icon="🌐",
                accent="green",
                count=count_lbl,
                summary=top_summary,
                body_html=body_content,
            ),
            unsafe_allow_html=True,
        )

    # -------------------------------------------------------------
    # Column 3: 📖 Public literature (purple accent)
    # -------------------------------------------------------------
    with c_public:
        p_docs = public.get("pubmed", [])
        m_docs = public.get("medquad", [])
        total_pub = len(p_docs) + len(m_docs)
        count_lbl = pluralize_items(total_pub)
        sum_line = public.get("summary_line", "")
        body_content = ""

        if not p_docs and not m_docs:
            reason = public.get("empty_reason") or "No relevant literature"
            body_content = empty_state(icon="📖", title="No literature", hint=reason)
        else:
            if p_docs:
                body_content += '<div style="font-weight:600;font-size:12px;color:#A78BFA;margin:4px 0 6px 0;letter-spacing:0.3px;">PubMed Studies</div>'
                for doc in p_docs:
                    body_content += literature_card(
                        source_type="pubmed",
                        title=doc.get("title", ""),
                        subtitle=f"{doc.get('journal', '')} · {doc.get('year', '')}".strip(" ·"),
                        excerpt=doc.get("excerpt", ""),
                        tag=doc.get("tag", ""),
                        url=doc.get("url", ""),
                    )

            if m_docs:
                body_content += '<div style="font-weight:600;font-size:12px;color:#A78BFA;margin:8px 0 6px 0;letter-spacing:0.3px;">MedQuAD Clinical Q&A</div>'
                for mq in m_docs:
                    body_content += literature_card(
                        source_type="medquad",
                        title=mq.get("question", ""),
                        subtitle=f"{mq.get('source_name', 'NIH / NLM')} · MedQuAD",
                        excerpt=mq.get("excerpt", ""),
                        tag=mq.get("tag", ""),
                        url=mq.get("url", ""),
                    )
            elif public.get("status", {}).get("medquad") == "not_indexed":
                body_content += (
                    '<div style="font-size:12px;color:#94A3B8;background:#1E293B;padding:8px;border-radius:6px;margin-top:6px;border-left:3px solid #F59E0B;">'
                    'MedQuAD not indexed: use the sidebar button'
                    '</div>'
                )

        st.markdown(
            board_column(
                title="Public literature",
                icon="📖",
                accent="purple",
                count=count_lbl,
                summary=sum_line,
                body_html=body_content,
            ),
            unsafe_allow_html=True,
        )


def _render_source_chips(turn: Turn, own_hospital: str) -> None:
    """Render horizontal row of popover chips indicating evidence sources."""
    sources = turn.sources or []
    has_local = any(s.get("source_type") in ("local_cohort", "local_case") for s in sources)
    peer_sources = [s for s in sources if s.get("source_type") == "peer_cohort"]
    pubmed_sources = [s for s in sources if s.get("source_type") == "pubmed"]
    medquad_sources = [s for s in sources if s.get("source_type") == "medquad"]

    cols = st.columns(5)
    with cols[0]:
        with st.popover(f"🏥 Local ({sum(1 for s in sources if 'Local' in s.get('tag', ''))})"):
            if has_local:
                st.write(f"Local cohort evidence from {own_hospital}")
                for s in sources:
                    if "Local" in s.get("tag", ""):
                        st.caption(f"• {s.get('tag')}: {s.get('title')}")
            else:
                st.caption(f"No matching local cases found (or < {config.K_MIN_SHARE} cases).")

    with cols[1]:
        with st.popover(f"🌐 Peers ({len(peer_sources)})"):
            if peer_sources:
                for p in peer_sources:
                    st.write(f"**{p.get('title')}**")
                    st.caption(p.get("excerpt"))
            else:
                st.caption("No eligible peer cohorts met K_min threshold.")

    with cols[2]:
        with st.popover(f"📖 PubMed ({len(pubmed_sources)})"):
            if pubmed_sources:
                for pm in pubmed_sources:
                    st.write(f"**PMID {pm.get('payload', {}).get('pmid')}**: {pm.get('title')}")
                    if pm.get("url"):
                        st.markdown(f"[NCBI Link]({pm.get('url')})")
            else:
                st.caption("No PubMed articles returned for current query.")

    with cols[3]:
        with st.popover(f"❓ MedQuAD ({len(medquad_sources)})"):
            if medquad_sources:
                for mq in medquad_sources:
                    st.write(f"**{mq.get('title')}**")
                    st.caption(mq.get("excerpt")[:150] + "...")
            else:
                st.caption("MedQuAD not indexed or no matching FAQs.")

    with cols[4]:
        st.markdown(
            f'<span class="badge badge-alg" style="margin-top:8px;">Status: {turn.status}</span>',
            unsafe_allow_html=True,
        )


def _render_turn_charts(turn: Turn) -> None:
    """Render comparative recovery rate charts if plottable data is available."""
    charts = turn.charts or {}
    hospitals_data = dict(charts.get("network_nodes", {}) or {})
    treatments_data = dict(charts.get("treatments", {}) or {})

    # Support hospital_recovery format from tools.py
    if not hospitals_data and charts.get("hospital_recovery"):
        hospitals_data = {
            r["Hospital"]: r["Improved_Rate_Pct"] for r in charts["hospital_recovery"]
        }
    if not treatments_data and charts.get("local_treatments"):
        treatments_data = {
            r["Treatment"]: r["Improved_Rate_Pct"] for r in charts["local_treatments"]
        }

    band_rows = charts.get("hospital_bands", [])

    if not hospitals_data and not treatments_data and not band_rows:
        return

    c1, c2 = st.columns(2)
    with c1:
        if len(hospitals_data) >= 1:
            st.markdown("**Recovery Rate by Hospital (Similar Cohort)**")
            df_h = pd.DataFrame(
                list(hospitals_data.items()),
                columns=["Hospital", "Recovery Rate"],
            )
            chart_h = (
                alt.Chart(df_h)
                .mark_bar(cornerRadiusEnd=5)
                .encode(
                    y=alt.Y("Hospital:N", sort="-x", title=None),
                    x=alt.X("Recovery Rate:Q", scale=alt.Scale(domain=[0, 100]), title="Recovery Rate (%)"),
                    color=alt.Color(
                        "Hospital:N",
                        scale=alt.Scale(range=["#38BDF8", "#10B981", "#A855F7"]),
                        legend=None,
                    ),
                    tooltip=["Hospital:N", alt.Tooltip("Recovery Rate:Q", title="Improved Rate (%)")],
                )
                .properties(height=max(140, len(df_h) * 44))
                .configure_view(stroke=None, fill="#0F172A")
                .configure_axis(labelColor="#94A3B8", titleColor="#F1F5F9", gridColor="#334155")
            )
            st.altair_chart(chart_h, use_container_width=True)
            st.caption("⚠️ Rates computed from minimum cohort size plus cell suppression cohort aggregates.")

        if band_rows:
            st.markdown("**Peers with Cohort Size 5-9 (Band Published):**")
            for b in band_rows:
                st.write(f"- **{b['Hospital']}:** {b['Band']} ({b['Cases']} cases)")

    with c2:
        if len(treatments_data) >= 1:
            st.markdown("**Recovery Rate by Treatment (Local Node)**")
            df_t = pd.DataFrame(
                list(treatments_data.items()),
                columns=["Treatment", "Recovery Rate"],
            )
            chart_t = (
                alt.Chart(df_t)
                .mark_bar(cornerRadiusEnd=5, color="#10B981")
                .encode(
                    y=alt.Y("Treatment:N", sort="-x", title=None),
                    x=alt.X("Recovery Rate:Q", scale=alt.Scale(domain=[0, 100]), title="Recovery Rate (%)"),
                    tooltip=["Treatment:N", alt.Tooltip("Recovery Rate:Q", title="Improved Rate (%)")],
                )
                .properties(height=max(140, len(df_t) * 40))
                .configure_view(stroke=None, fill="#0F172A")
                .configure_axis(labelColor="#94A3B8", titleColor="#F1F5F9", gridColor="#334155")
            )
            st.altair_chart(chart_t, use_container_width=True)
            st.caption("⚠️ Treatment response rates observed in your hospital records.")
