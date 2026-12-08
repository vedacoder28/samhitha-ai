from datetime import datetime, timezone
import time
from typing import Any, Optional
import config
from src.central.chat.answer import generate_answer
from src.central.chat.board import build_board
from src.central.chat.router import classify_intent, extract_profile
from src.central.chat.state import ConversationState, Turn
from src.central.chat.tools import ToolCall, run_tool
from src.node.node import get_node
from src.node.schemas import ScrubbedQuery
from src.privacy.engine import egfr_band
from src.privacy.sanitizer import sanitize_query

FOOTER_CAPTION = "\n\n*Decision support only. Final clinical judgment rests with the treating physician.*"


def evaluate_status(
    local_summary: Optional[dict[str, Any]],
    peer_summaries: list[dict[str, Any]],
    pubmed_docs: list[Any],
    medquad_docs: list[Any],
) -> str:
    """Determine whether response status is 'ok', 'public_only', or 'no_response'."""
    has_local = bool(local_summary and (local_summary.get("matching_cases") or 0) > 0)
    has_peer = any(p.get("eligible") for p in peer_summaries)

    if has_local or has_peer:
        return "ok"

    has_public = bool(pubmed_docs or medquad_docs)
    if has_public:
        return "public_only"

    return "no_response"


def handle_message(
    text: str,
    state: ConversationState,
    hospital: Optional[str] = None,
    llm: Optional[Any] = None,
    session_token: Optional[str] = None,
) -> Turn:
    """Execute end-to-end chat orchestration: sanitization, tool dispatch, evaluation, and synthesis."""
    if hospital is not None and hospital not in config.HOSPITALS:
        raise ValueError(
            f"Valid hospital identifier required (must be one of {config.HOSPITALS}), got {hospital!r}"
        )
    hospital = hospital or config.HOSPITALS[0]
    turn_id = f"turn_{int(time.time() * 1000)}"

    if llm is None and not config.USE_MOCK_LLM:
        from src.llm_client import get_llm_client
        llm = get_llm_client()

    # Step 1: Sanitize outbound text (user display text remains untouched)
    clean_text, removed = sanitize_query(text)

    # Step 2: Classify Intent
    intent = classify_intent(clean_text, state)

    # Safety Refusal Gate
    if intent == "raw_data_request":
        refuse_call = run_tool(
            "refuse",
            {
                "reason": "I can only share aggregated, de-identified cohort summaries across hospitals."
            },
        )
        reply = (
            "I can only share aggregated, de-identified cohort summaries across hospitals."
            + FOOTER_CAPTION
        )

        turn = Turn(
            id=turn_id,
            role="assistant",
            intent=intent,
            status="refused",
            tool_calls=[refuse_call.to_dict()],
            reply_text=reply,
            sources=[],
            citations=[],
            charts={},
            xai=None,
        )
        turn.user_query = text
        state.messages.append({"role": "user", "content": text})
        state.messages.append({"role": "assistant", "content": reply})
        state.turns.append(turn)
        return turn

    # Smalltalk
    if intent == "smalltalk":
        reply = "Hello doctor. How can I assist you with clinical cohort decision support today?"
        turn = Turn(
            id=turn_id,
            role="assistant",
            intent=intent,
            status="ok",
            tool_calls=[],
            reply_text=reply,
            sources=[],
            citations=[],
            charts={},
            xai=None,
        )
        turn.user_query = text
        state.messages.append({"role": "user", "content": text})
        state.messages.append({"role": "assistant", "content": reply})
        state.turns.append(turn)
        return turn

    # Privacy explanation
    if intent == "privacy_question":
        reply = (
            "All patient records remain strictly isolated within their home hospital. "
            "Individual clinical records never leave the institution. "
            "Peers receive only de-identified group summaries governed by minimum cohort size plus cell suppression (minimum cohort = 5 cases). "
            "Outbound search queries are completely stripped of patient names, dates, and identifiers."
            + FOOTER_CAPTION
        )
        turn = Turn(
            id=turn_id,
            role="assistant",
            intent=intent,
            status="ok",
            tool_calls=[],
            reply_text=reply,
            sources=[],
            citations=[],
            charts={},
            xai=None,
        )
        turn.user_query = text
        state.messages.append({"role": "user", "content": text})
        state.messages.append({"role": "assistant", "content": reply})
        state.turns.append(turn)
        return turn

    # Out of scope
    if intent == "out_of_scope":
        reply = (
            "**No response found.** I am specialized in privacy-preserving clinical decision support. "
            "Please provide a clinical condition or patient cohort query."
        )
        turn = Turn(
            id=turn_id,
            role="assistant",
            intent=intent,
            status="no_response",
            tool_calls=[],
            reply_text=reply,
            sources=[],
            citations=[],
            charts={},
            xai=None,
        )
        turn.user_query = text
        state.messages.append({"role": "user", "content": text})
        state.messages.append({"role": "assistant", "content": reply})
        state.turns.append(turn)
        return turn

    # Ambiguous diagnosis clarification
    if intent in ("ambiguous_diagnosis", "clarification_needed"):
        reply = (
            "**Clarification needed:** 'Kidney failure' can refer to either Acute Kidney Injury (AKI) or Chronic Kidney Disease (CKD). "
            "Please specify which condition you would like to consult on."
        )
        turn = Turn(
            id=turn_id,
            role="assistant",
            intent=intent,
            status="no_response",
            tool_calls=[],
            reply_text=reply,
            sources=[],
            citations=[],
            charts={},
            xai=None,
        )
        turn.user_query = text
        state.messages.append({"role": "user", "content": text})
        state.messages.append({"role": "assistant", "content": reply})
        state.turns.append(turn)
        return turn

    # Step 3: Extract and update profile
    updated_profile = extract_profile(clean_text, state)
    state.profile = updated_profile

    diag = updated_profile.get("diagnosis", "").strip()
    comorbs = updated_profile.get("comorbidities", [])
    dx_concept = updated_profile.get("dx_concept")

    # If diagnosis is provided but unrecognized by normalize
    if diag and dx_concept is None:
        import difflib
        from src.node.dx_vocab import list_concept_labels

        all_labels = list_concept_labels()
        # Find substring matches first (e.g. 'Cancer' -> all specific cancer types)
        substring_matches = [lbl for lbl in all_labels if diag.lower() in lbl.lower()]
        closest = substring_matches[:8] if substring_matches else difflib.get_close_matches(diag, all_labels, n=5)
        options_md = "\n".join(f"- **{lbl}**" for lbl in closest) if closest else "No close matching concepts found."
        reply = (
            f"The diagnosis '{diag}' is too broad or not directly recognized in our curated clinical taxonomy. "
            f"Please choose from the specific conditions below or refine your query:\n\n{options_md}"
        )
        turn = Turn(
            id=turn_id,
            role="assistant",
            intent=intent,
            status="unrecognized_diagnosis",
            tool_calls=[],
            reply_text=reply,
            sources=[],
            citations=[],
            charts={},
            xai=None,
        )
        turn.user_query = text
        state.messages.append({"role": "user", "content": text})
        state.messages.append({"role": "assistant", "content": reply})
        state.turns.append(turn)
        return turn

    # If diagnosis and comorbidity are absent and query has no clinical terms
    if not diag and not comorbs:
        reply = (
            "**No response found.** Please specify a clinical diagnosis or demographic profile "
            "(e.g., '64M - Angina + CKD Stage 3')."
        )
        turn = Turn(
            id=turn_id,
            role="assistant",
            intent=intent,
            status="no_response",
            tool_calls=[],
            reply_text=reply,
            sources=[],
            citations=[],
            charts={},
            xai=None,
        )
        turn.user_query = text
        state.messages.append({"role": "user", "content": text})
        state.messages.append({"role": "assistant", "content": reply})
        state.turns.append(turn)
        return turn

    # Step 4: Construct structured ScrubbedQuery (no free text)
    egfr_val = updated_profile.get("egfr")
    band = egfr_band(egfr_val) if egfr_val is not None else None
    scrubbed_q = ScrubbedQuery(
        diagnosis=diag,
        comorbidities=comorbs,
        age_mid=updated_profile.get("age_mid"),
        gender=updated_profile.get("gender"),
        egfr_band=band,
        requester=hospital,
    )

    # Step 5: Execute 7 Central Tools in Order
    tool_calls: list[ToolCall] = []

    # 1. parse_query
    tc_parse = run_tool(
        "parse_query", {"profile": updated_profile, "hospital": hospital}
    )
    tool_calls.append(tc_parse)

    # 2. query_local_node
    tc_local = run_tool(
        "query_local_node",
        {"hospital": hospital, "query": scrubbed_q, "session_token": session_token},
    )
    tool_calls.append(tc_local)
    local_summary = tc_local.result_payload

    # 3. query_peer_nodes
    tc_peers = run_tool(
        "query_peer_nodes",
        {"hospital": hospital, "query": scrubbed_q, "session_token": session_token},
    )
    tool_calls.append(tc_peers)
    peer_summaries = [
        p["group_summary"] for p in tc_peers.result_payload.get("selected", [])
    ]
    ranking_data = [
        s for s in tc_peers.result_payload.get("ranking", [])
    ]

    # 4. search_medquad
    tc_medquad = run_tool(
        "search_medquad", {"profile": updated_profile, "message": clean_text}
    )
    tool_calls.append(tc_medquad)
    medquad_docs = tc_medquad.result_payload.get("docs", [])

    # 5. search_pubmed
    tc_pubmed = run_tool(
        "search_pubmed", {"profile": updated_profile, "message": clean_text}
    )
    tool_calls.append(tc_pubmed)
    pubmed_docs = tc_pubmed.result_payload.get("docs", [])

    # 6. build_charts
    tc_charts = run_tool(
        "build_charts",
        {"local_summary": local_summary, "peer_summaries": peer_summaries},
    )
    tool_calls.append(tc_charts)
    charts_data = tc_charts.result_payload

    # 7. compute_xai
    # Convert ranking_data dicts back to PeerScore-like objects for XAI builder
    from src.central.ranking import PeerScore

    scores_list = [
        PeerScore(
            hospital=r["hospital"],
            eligible=r["eligible"],
            matching_cases=r["matching_cases"],
            cohort_similarity=r["cohort_similarity"],
            positive_outcome_rate=r["positive_outcome_rate"],
            normalized_case_volume=r["normalized_case_volume"],
            score=r["score"],
            reason=r["reason"],
            group_summary=r["group_summary"],
        )
        for r in ranking_data
    ]
    tc_xai = run_tool(
        "compute_xai",
        {
            "local_summary": local_summary,
            "peer_summaries": peer_summaries,
            "ranking_scores": scores_list,
            "query": scrubbed_q,
        },
    )
    tool_calls.append(tc_xai)
    xai_data = tc_xai.result_payload

    # Step 6: Evaluate Status
    status = evaluate_status(
        local_summary, peer_summaries, pubmed_docs, medquad_docs
    )

    # Step 7: Handle No Response
    if status == "no_response":
        reply = (
            "**No response found.** No matching cases or literature were identified for this clinical cohort.\n\n"
            "Suggestions:\n"
            "- Broaden search parameters or relax specific comorbidity filters\n"
            "- Enter past clinical records in Tab 2 to expand the hospital evidence base\n"
            "- Check that MedQuAD is indexed or NCBI connectivity is active"
        )
        turn = Turn(
            id=turn_id,
            role="assistant",
            intent=intent,
            status=status,
            tool_calls=[tc.to_dict() for tc in tool_calls],
            reply_text=reply,
            sources=[],
            citations=[],
            charts={},
            xai=None,
        )
        turn.user_query = text
        state.messages.append({"role": "user", "content": text})
        state.messages.append({"role": "assistant", "content": reply})
        state.turns.append(turn)
        return turn

    # Step 8: Build Evidence List for Synthesis
    evidence_items: list[dict[str, Any]] = []

    # Local cohort evidence
    if local_summary and (local_summary.get("matching_cases") or 0) > 0:
        evidence_items.append(
            {
                "tag": f"[Local: {hospital} - Cohort #{local_summary.get('query_hash')}]",
                "source_type": "local_cohort",
                "title": f"{hospital} Cohort",
                "excerpt": local_summary.get("headline", ""),
                "payload": local_summary,
            }
        )
        # Add up to 3 individual cases for own hospital only
        for case in local_summary.get("local_cases", []):
            evidence_items.append(
                {
                    "tag": f"[Local - Case #{case['patient_id']}]",
                    "source_type": "local_case",
                    "title": case.get("badges", "Local Case"),
                    "excerpt": case.get("headline", ""),
                    "payload": case,
                }
            )

    # Peer cohort evidence (group summaries ONLY)
    for p in peer_summaries:
        if p.get("eligible"):
            evidence_items.append(
                {
                    "tag": f"[Peer: {p.get('hospital')} - Cohort #{p.get('query_hash')}]",
                    "source_type": "peer_cohort",
                    "title": f"{p.get('hospital')} Cohort",
                    "excerpt": p.get("headline", ""),
                    "payload": p,
                }
            )

    # PubMed evidence
    for doc in pubmed_docs:
        evidence_items.append(
            {
                "tag": f"[PubMed - PMID {doc['pmid']}]",
                "source_type": "pubmed",
                "title": doc.get("title", ""),
                "excerpt": doc.get("abstract", "")[:300],
                "url": doc.get("url", ""),
                "payload": doc,
            }
        )

    # MedQuAD evidence
    for mq in medquad_docs:
        evidence_items.append(
            {
                "tag": f"[MedQuAD - {mq['medquad_id']}]",
                "source_type": "medquad",
                "title": mq.get("question", ""),
                "excerpt": mq.get("answer", "")[:300],
                "url": mq.get("url", ""),
                "payload": mq,
            }
        )

    # Synthesize answer
    history_last = state.messages[-config.CHAT_HISTORY_TURNS :]
    reply_body, used_cits = generate_answer(
        evidence_items=evidence_items,
        status=status,
        xai_data=xai_data,
        history_messages=history_last,
        llm=llm,
        profile=updated_profile,
    )
    if FOOTER_CAPTION.strip() in reply_body:
        final_reply = reply_body
    else:
        final_reply = reply_body + FOOTER_CAPTION

    board_data = build_board(
        local_summary=local_summary,
        peer_ranking=ranking_data,
        peer_summaries=peer_summaries,
        pubmed_docs=pubmed_docs,
        medquad_docs=medquad_docs,
        status_info={
            "pubmed": tc_pubmed.result_payload.get("status", "ok") if isinstance(tc_pubmed.result_payload, dict) else "ok",
            "medquad": tc_medquad.result_payload.get("status", "ok") if isinstance(tc_medquad.result_payload, dict) else "ok",
        },
        hospital=hospital,
    )

    turn = Turn(
        id=turn_id,
        role="assistant",
        intent=intent,
        status=status,
        tool_calls=[tc.to_dict() for tc in tool_calls],
        reply_text=final_reply,
        sources=evidence_items,
        citations=used_cits,
        charts=charts_data,
        xai=xai_data,
        board=board_data,
    )
    turn.user_query = text
    state.messages.append({"role": "user", "content": text})
    state.messages.append({"role": "assistant", "content": final_reply})
    state.turns.append(turn)
    state.last_consultation_turn_id = turn_id
    return turn
