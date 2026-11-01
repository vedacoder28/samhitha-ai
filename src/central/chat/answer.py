import json
import re
from typing import Any, Optional
import config
from src.central.xai import validate_citations
from src.llm_client import LLMClient

FORBIDDEN_WORDS: set[str] = {
    "cure",
    "cured",
    "curing",
    "curable",
    "guarantee",
    "guaranteed",
    "guarantees",
    "prescribe",
    "prescription",
}


def extract_numbers_from_data(data: Any) -> set[str]:
    """Recursively collect all valid numeric tokens from evidence structures."""
    nums: set[str] = set()

    def _recurse(item: Any) -> None:
        if isinstance(item, (int, float)):
            s = str(item)
            nums.add(s)
            if isinstance(item, float):
                nums.add(str(round(item)))
                nums.add(str(round(item, 1)))
        elif isinstance(item, str):
            for m in re.findall(r"\b\d+\.?\d*\b", item):
                nums.add(m)
                if "." in m:
                    nums.add(m.split(".")[0])
        elif isinstance(item, dict):
            for k, v in item.items():
                _recurse(k)
                _recurse(v)
        elif isinstance(item, (list, tuple, set)):
            for val in item:
                _recurse(val)

    _recurse(data)
    return nums


def compose_deterministic_answer(
    evidence_items: list[dict[str, Any]],
    status: str,
) -> str:
    """Compose structured decision-support response quoting evidence items with citations."""
    if status == "no_response" or not evidence_items:
        return "**No response found.** No matching clinical evidence was identified in the hospital network or indexed literature."

    if status == "public_only":
        header = "No matching cases in the hospital network; showing public literature only.\n\n"
    else:
        header = "Clinical evidence from similar patient cohorts in the hospital network:\n\n"

    bullets: list[str] = []
    for item in evidence_items:
        tag = item["tag"]
        source_type = item["source_type"]
        title = item["title"]
        excerpt = item.get("excerpt", "").strip()

        if source_type in {"local_cohort", "peer_cohort"}:
            bullets.append(f"- **{title}** {tag}: {excerpt}")
        elif source_type == "local_case":
            bullets.append(f"- **Case Experience** {tag}: {title} - {excerpt}")
        elif source_type == "pubmed":
            bullets.append(f"- **PubMed Study** {tag}: {title}. {excerpt}")
        elif source_type == "medquad":
            bullets.append(f"- **Clinical QA** {tag}: {title}. {excerpt}")

    body = "\n".join(bullets[:4])
    return (header + body).strip()


def generate_answer(
    evidence_items: list[dict[str, Any]],
    status: str,
    xai_data: Optional[dict[str, Any]] = None,
    history_messages: Optional[list[dict[str, Any]]] = None,
    llm: Optional[LLMClient] = None,
) -> tuple[str, list[str]]:
    """Synthesize evidence into validated clinical answer with citations and zero hallucinated statistics."""
    allowed_tags = {item["tag"] for item in evidence_items}

    # Deterministic fallback answer
    deterministic_text = compose_deterministic_answer(evidence_items, status)

    if not evidence_items or status == "no_response":
        return (deterministic_text, [])

    if llm and llm.mode == "real":
        system_prompt = (
            "You are a clinical decision-support assistant for physicians. "
            "Use ONLY the numbered evidence items. Cite every claim with the exact tags provided. "
            "Describe hospital evidence as aggregated cohorts, never as individual patients. "
            "If evidence is insufficient or conflicting, say so. Do not diagnose or prescribe. "
            "Under 150 words: a 2-sentence answer, then up to 4 bullets."
        )

        evidence_payload = [
            {
                "tag": it["tag"],
                "source": it["source_type"],
                "title": it["title"],
                "excerpt": it.get("excerpt", ""),
            }
            for it in evidence_items
        ]

        recent_history: list[dict[str, str]] = []
        if history_messages:
            from src.privacy.sanitizer import sanitize_query
            for msg in history_messages[-config.CHAT_HISTORY_TURNS:]:
                role = msg.get("role", "assistant")
                content = msg.get("concept_summary") or msg.get("content", "")
                clean_c, _ = sanitize_query(content)
                recent_history.append({"role": role, "content": clean_c})

        user_prompt = (
            f"Recent Context:\n{json.dumps(recent_history, indent=2)}\n\n"
            f"Evidence Items:\n{json.dumps(evidence_payload, indent=2)}\n\n"
            f"Computed XAI Metrics:\n{json.dumps(xai_data or {}, indent=2)}"
        )

        try:
            candidate = llm.complete(
                system=system_prompt,
                user=user_prompt,
                max_tokens=250,
                temperature=0.1,
            )
            if candidate:
                # 1. Check for forbidden words (no cure, no guarantee)
                low_cand = candidate.lower()
                if any(re.search(r"\b" + re.escape(w) + r"\b", low_cand) for w in FORBIDDEN_WORDS):
                    return (deterministic_text, [tag for tag in allowed_tags if tag in deterministic_text])

                # 2. Validate citations against allowed whitelist
                candidate = validate_citations(candidate, allowed_tags)

                # 3. Numeric & Citation verification
                # Strip ordered-list markers (e.g., '1. ', '2) ') before numeric check
                cand_clean = re.sub(r"(?m)^\s*\d+[\.\)]\s+", "", candidate)

                # Build per-tag number index
                tag_numbers: dict[str, set[str]] = {}
                for it in evidence_items:
                    tag_numbers[it["tag"]] = extract_numbers_from_data(it)

                xai_numbers = extract_numbers_from_data(xai_data) if xai_data else set()

                # Sentence-level check: every sentence with a number must carry a citation tag containing it
                sentences = [
                    s.strip()
                    for s in re.split(r"(?<=[.!?\n])\s+", cand_clean)
                    if s.strip()
                ]

                all_sentences_valid = True
                for sent in sentences:
                    s_nums = re.findall(r"\b\d+\.?\d*\b", sent)
                    if not s_nums:
                        continue

                    # Sentence has numbers -> must have at least one valid citation tag
                    s_tags = [t for t in allowed_tags if t in sent]
                    if not s_tags:
                        all_sentences_valid = False
                        break

                    # Collect valid numbers allowed by the cited tags in this sentence
                    allowed_for_sent: set[str] = set()
                    for t in s_tags:
                        allowed_for_sent |= tag_numbers.get(t, set())
                        allowed_for_sent |= xai_numbers

                    if not all(n in allowed_for_sent for n in s_nums):
                        all_sentences_valid = False
                        break

                if all_sentences_valid:
                    used_citations = [
                        tag for tag in allowed_tags if tag in candidate
                    ]
                    return (candidate, used_citations)
        except Exception:
            pass

    used_citations = [tag for tag in allowed_tags if tag in deterministic_text]
    return (deterministic_text, used_citations)
