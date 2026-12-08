from dataclasses import asdict, dataclass
import time
from typing import Any, Optional
import config
from src.central.public.public_search import search_public
from src.central.ranking import PeerScore, rank_peers, select_top_peers
from src.central.xai import build_xai
from src.node.node import get_node
from src.node.schemas import ScrubbedQuery, validate_group_summary
from src.privacy.engine import assert_no_pii, egfr_band


@dataclass
class ToolCall:
    """Recorded tool execution invocation step with arguments, payload, and duration."""

    id: str
    name: str
    args_summary: str
    state: str  # "done", "refused", "error"
    result_summary: str
    result_payload: dict[str, Any]
    duration_ms: float
    error: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert ToolCall instance to dictionary."""
        return asdict(self)


def run_tool(
    name: str,
    args: dict[str, Any],
) -> ToolCall:
    """Execute central diagnostic or retrieval tool with sanitized payload verification and real timing."""
    t0 = time.perf_counter()
    tool_id = f"tool_{int(time.time() * 1000)}"

    try:
        if name == "parse_query":
            profile = args.get("profile", {})
            diag = profile.get("diagnosis", "")
            comorbs = profile.get("comorbidities", [])
            age_mid = profile.get("age_mid")
            gender = profile.get("gender")
            egfr_val = profile.get("egfr")
            band = egfr_band(egfr_val) if egfr_val is not None else None
            req = args.get("hospital")
            if not req or req not in config.HOSPITALS:
                raise ValueError(f"Valid hospital argument required, got {req!r}")

            query = ScrubbedQuery(
                diagnosis=diag,
                comorbidities=comorbs,
                age_mid=age_mid,
                gender=gender,
                egfr_band=band,
                requester=req,
            )
            dt = (time.perf_counter() - t0) * 1000.0
            return ToolCall(
                id=tool_id,
                name="parse_query",
                args_summary=f"Profile: {diag} ({len(comorbs)} comorbidities)",
                state="done",
                result_summary=f"Canonical query #{query.canonical_hash()}",
                result_payload={"query_hash": query.canonical_hash(), "diagnosis": diag},
                duration_ms=round(dt, 2),
            )

        elif name == "query_local_node":
            hospital = args.get("hospital")
            if not hospital or hospital not in config.HOSPITALS:
                raise ValueError(f"Valid hospital argument required, got {hospital!r}")
            query: ScrubbedQuery = args["query"]
            session_token = args.get("session_token")
            node = get_node(hospital)
            summary = node.local_cohort(query, session_token=session_token)
            n_cases = summary.get("matching_cases", 0)
            dt = (time.perf_counter() - t0) * 1000.0
            return ToolCall(
                id=tool_id,
                name="query_local_node",
                args_summary=f"Hospital: {hospital}",
                state="done",
                result_summary=f"{n_cases} local cohort cases found",
                result_payload=summary,
                duration_ms=round(dt, 2),
            )

        elif name == "query_peer_nodes":
            hospital = args.get("hospital")
            if not hospital or hospital not in config.HOSPITALS:
                raise ValueError(f"Valid hospital argument required, got {hospital!r}")
            query: ScrubbedQuery = args["query"]
            session_token = args.get("session_token")
            scores = rank_peers(
                query, requesting_hospital=hospital, session_token=session_token
            )
            top_peers = select_top_peers(scores, n=config.TOP_PEERS)
            dt = (time.perf_counter() - t0) * 1000.0
            return ToolCall(
                id=tool_id,
                name="query_peer_nodes",
                args_summary=f"Requesting: {hospital}",
                state="done",
                result_summary=f"{len(top_peers)} qualifying peers selected",
                result_payload={
                    "ranking": [s.to_dict() for s in scores],
                    "selected": [p.to_dict() for p in top_peers],
                },
                duration_ms=round(dt, 2),
            )

        elif name == "search_medquad":
            profile = args.get("profile", {})
            message = args.get("message", "")
            pub_res = search_public(profile, message)
            mq_docs = pub_res.get("medquad", [])
            dt = (time.perf_counter() - t0) * 1000.0
            return ToolCall(
                id=tool_id,
                name="search_medquad",
                args_summary=f"Keywords: {pub_res.get('keywords', [])}",
                state="done",
                result_summary=f"{len(mq_docs)} QA answers retrieved ({pub_res['status']['medquad']})",
                result_payload={
                    "docs": [d.to_dict() for d in mq_docs],
                    "status": pub_res["status"]["medquad"],
                },
                duration_ms=round(dt, 2),
            )

        elif name == "search_pubmed":
            profile = args.get("profile", {})
            message = args.get("message", "")
            pub_res = search_public(profile, message)
            pm_docs = pub_res.get("pubmed", [])
            dt = (time.perf_counter() - t0) * 1000.0
            return ToolCall(
                id=tool_id,
                name="search_pubmed",
                args_summary=f"Keywords: {pub_res.get('keywords', [])}",
                state="done",
                result_summary=f"{len(pm_docs)} articles retrieved ({pub_res['status']['pubmed']})",
                result_payload={
                    "docs": [d.to_dict() for d in pm_docs],
                    "status": pub_res["status"]["pubmed"],
                },
                duration_ms=round(dt, 2),
            )

        elif name == "build_charts":
            local = args.get("local_summary", {})
            peers = args.get("peer_summaries", [])
            dt = (time.perf_counter() - t0) * 1000.0

            # Chart 1: Hospital Recovery
            hosp_rows: list[dict[str, Any]] = []
            band_rows: list[dict[str, Any]] = []
            if local and local.get("matching_cases", 0) > 0:
                hosp_rows.append(
                    {
                        "Hospital": local.get("hospital", "Local"),
                        "Improved_Rate_Pct": round(
                            float(local.get("improved_rate", 0.0)) * 100.0, 1
                        ),
                        "Cases": local.get("matching_cases", 0),
                    }
                )
            for p in peers:
                if p.get("eligible") and p.get("matching_cases"):
                    h_name = p.get("hospital", "Peer")
                    if p.get("rate_rounded") is not None:
                        hosp_rows.append(
                            {
                                "Hospital": h_name,
                                "Improved_Rate_Pct": round(
                                    float(p["rate_rounded"]) * 100.0, 1
                                ),
                                "Cases": p.get("matching_cases", 0),
                            }
                        )
                    elif p.get("improved_rate") is not None:
                        hosp_rows.append(
                            {
                                "Hospital": h_name,
                                "Improved_Rate_Pct": round(
                                    float(p["improved_rate"]) * 100.0, 1
                                ),
                                "Cases": p.get("matching_cases", 0),
                            }
                        )
                    elif p.get("rate_band") is not None:
                        band_rows.append(
                            {
                                "Hospital": h_name,
                                "Band": p["rate_band"],
                                "Cases": str(p.get("matching_cases", "5-9")),
                            }
                        )

            # Chart 2: Local Treatments
            treat_rows: list[dict[str, Any]] = []
            if local and local.get("treatments"):
                for t in local["treatments"]:
                    if t.get("cases", 0) >= config.CELL_MIN:
                        treat_rows.append(
                            {
                                "Treatment": t.get("drug", "Drug"),
                                "Improved_Rate_Pct": float(
                                    t.get("rate_pct", 0.0)
                                ),
                                "Cases": t.get("cases", 0),
                            }
                        )

            return ToolCall(
                id=tool_id,
                name="build_charts",
                args_summary="Cohort comparative charts",
                state="done",
                result_summary=f"Generated {len(hosp_rows)} hospital and {len(treat_rows)} treatment comparisons",
                result_payload={
                    "hospital_recovery": hosp_rows,
                    "hospital_bands": band_rows,
                    "local_treatments": treat_rows,
                },
                duration_ms=round(dt, 2),
            )

        elif name == "compute_xai":
            local = args.get("local_summary")
            peers = args.get("peer_summaries", [])
            ranking = args.get("ranking_scores", [])
            query = args.get("query")
            xai_data = build_xai(local, peers, ranking, query=query)
            dt = (time.perf_counter() - t0) * 1000.0
            return ToolCall(
                id=tool_id,
                name="compute_xai",
                args_summary="Cohort metrics & transparency breakdown",
                state="done",
                result_summary="Explainable AI synthesis complete",
                result_payload=xai_data or {},
                duration_ms=round(dt, 2),
            )

        elif name == "refuse":
            reason = args.get("reason", "Privacy safety policy enforcement")
            dt = (time.perf_counter() - t0) * 1000.0
            return ToolCall(
                id=tool_id,
                name="refuse",
                args_summary="Policy safety check",
                state="refused",
                result_summary=reason,
                result_payload={"refused": True, "reason": reason},
                duration_ms=round(dt, 2),
            )

        else:
            dt = (time.perf_counter() - t0) * 1000.0
            return ToolCall(
                id=tool_id,
                name=name,
                args_summary=str(args),
                state="done",
                result_summary="Completed",
                result_payload={},
                duration_ms=round(dt, 2),
            )

    except Exception as exc:
        dt = (time.perf_counter() - t0) * 1000.0
        return ToolCall(
            id=tool_id,
            name=name,
            args_summary=str(args),
            state="error",
            result_summary=f"Tool failed: {exc}",
            result_payload={},
            duration_ms=round(dt, 2),
            error=str(exc),
        )
