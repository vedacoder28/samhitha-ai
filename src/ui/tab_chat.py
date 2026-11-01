import pandas as pd
import streamlit as st
import config
from src.central.chat.orchestrator import handle_message
from src.central.chat.state import ConversationState, Turn
from src.central.chat.streaming import stream_answer_chunks
from src.node.node import get_node
from src.ui.agent_trace import render_agent_trace
from src.ui.components import card, chip, empty_state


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
    prompt_to_send = None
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
            if st.button("💊 64M - Angina + CKD Stage 3", key="pill_1", use_container_width=True):
                prompt_to_send = "64M - Angina + CKD Stage 3"
            if st.button("🩺 58F - Type 2 Diabetes + CKD Stage 3", key="pill_2", use_container_width=True):
                prompt_to_send = "58F - Type 2 Diabetes + CKD Stage 3"
        with col2:
            if st.button("❤️ 72M - Heart Failure + Atrial Fibrillation", key="pill_3", use_container_width=True):
                prompt_to_send = "72M - Heart Failure + Atrial Fibrillation"
            if st.button("📚 SGLT2 inhibitors in CKD literature", key="pill_4", use_container_width=True):
                prompt_to_send = "What does the literature say about SGLT2 inhibitors in CKD?"

    # Render previous conversation history
    for turn in chat_state.turns:
        _render_turn(turn, is_live=False, hospital=hospital)

    # Chat input box
    chat_input_val = st.chat_input("Ask a clinical question (e.g. 64M - Angina + CKD Stage 3)...")
    if chat_input_val:
        prompt_to_send = chat_input_val

    if prompt_to_send:
        # Display user message immediately
        with st.chat_message("user"):
            st.markdown(prompt_to_send)

        # Run orchestrator
        with st.chat_message("assistant"):
            with st.spinner("Orchestrating federated evidence..."):
                turn = handle_message(
                    text=prompt_to_send,
                    state=chat_state,
                    hospital=hospital,
                    session_token=token,
                )
            _render_turn(turn, is_live=True, hospital=hospital)
            st.rerun()


def _render_turn(turn: Turn, is_live: bool, hospital: str) -> None:
    """Render a single consultation turn including sources, agent steps, reply, charts, and XAI."""
    with st.chat_message("assistant"):
        # 1. Source Chips with Popovers
        _render_source_chips(turn, hospital)

        # 2. Agent Trace
        if turn.tool_calls:
            render_agent_trace(
                steps=turn.tool_calls,
                label=f"{len(turn.tool_calls)} tools · {sum(t.get('ms', 0) for t in turn.tool_calls) / 1000.0:.2f} s",
                expanded=False,
            )

        # 3. Streamed or Instant Answer
        if is_live:
            st.write_stream(stream_answer_chunks(turn.reply_text, delay_s=0.005))
        else:
            st.markdown(turn.reply_text)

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
                st.caption("No matching local cases found (or < 5 cases).")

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
            ).set_index("Hospital")
            st.bar_chart(df_h, use_container_width=True)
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
            ).set_index("Treatment")
            st.bar_chart(df_t, use_container_width=True)
            st.caption("⚠️ Treatment response rates observed in your hospital records.")
