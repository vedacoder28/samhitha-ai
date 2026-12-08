from datetime import datetime, timezone
import hashlib
import json
import os
import pathlib
import re
from typing import Any, Optional
import config
from src.central.chat.drugs import group_and_deduplicate_drugs, normalize_drug
from src.central.xai import validate_citations
from src.llm_client import LLMClient
from src.node.dx_vocab import normalize

DISCLAIMER_TEXT = "*Decision support only. Final clinical judgment rests with the treating physician.*"
DEBUG_LOG_PATH = pathlib.Path("data/llm_debug.log")
_PROMPT_CACHE: dict[str, str] = {}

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
    "should prescribe",
    "recommend",
    "recommended",
    "recommendation",
    "recommends",
    "start",
    "initiate",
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
    profile: Optional[dict[str, Any]] = None,
) -> str:
    """Compose clean, structured decision-support response strictly matching R8 specification.

    Layout:
    (a) Profile line (age bracket, sex, primary diagnosis, comorbidities)
    (b) 'What similar patients received' with one bullet per hospital (local first, then peers by rank)
    (c) 'What the literature says' (max 1 PubMed, max 1 MedQuAD)
    (d) Evidence strength line ('Very small cohorts (n<5): anecdotal')
    (e) Disclaimer
    """
    # (a) Profile line
    profile_parts: list[str] = []
    if profile:
        age_str = (
            profile.get("age_bracket")
            or (f"{profile.get('age_mid')}s" if profile.get("age_mid") is not None else "")
        )
        sex_str = profile.get("gender") or ""
        dx_str = profile.get("diagnosis") or ""
        for p in [age_str, sex_str, dx_str]:
            if p:
                profile_parts.append(p)
        comorbs = profile.get("comorbidities") or []
        for c in comorbs:
            if c:
                profile_parts.append(c)

    profile_line = f"**Profile:** {', '.join(profile_parts)}" if profile_parts else "**Profile:** Demographic and clinical profile unspecified"

    if status == "no_response" or not evidence_items:
        return f"{profile_line}\n\n**No response found.** No matching clinical evidence was identified in the hospital network or indexed literature.\n\n{DISCLAIMER_TEXT}"

    local_cohorts = [it for it in evidence_items if it.get("source_type") == "local_cohort"]
    peer_cohorts = [it for it in evidence_items if it.get("source_type") == "peer_cohort"]
    pubmed_items = [it for it in evidence_items if it.get("source_type") == "pubmed"]
    medquad_items = [it for it in evidence_items if it.get("source_type") == "medquad"]

    sections: list[str] = [profile_line]

    # (b) What similar patients received
    received_bullets: list[str] = []

    # 1. Local hospital bullet (yours first)
    if local_cohorts:
        local_item = local_cohorts[0]
        local_payload = local_item.get("payload") or {}
        local_tag = local_item.get("tag", "")
        h_name = local_payload.get("hospital", local_item.get("title", "Your Hospital"))
        n_cases = local_payload.get("matching_cases", 0)

        outcomes = local_payload.get("outcomes") or {}
        outcomes_str = (
            f"{outcomes.get('improved', 0)} improved, "
            f"{outcomes.get('stable', 0)} stable, "
            f"{outcomes.get('unresponsive', 0)} unresponsive, "
            f"{outcomes.get('adverse', 0)} adverse"
        )

        recovery = local_payload.get("recovery_days") or {}
        med_rec = recovery.get("median")
        med_rec_str = f"median recovery {round(med_rec)} days" if med_rec is not None else "recovery time N/A"

        # Most common regimen among improved cases (at least 2 cases), excluding comorbidity-only matches
        query_dx = (profile.get("diagnosis") or "").strip().lower() if profile else ""
        query_concept_id = None
        if query_dx:
            q_norm = normalize(query_dx)
            if q_norm:
                query_concept_id = q_norm.id

        local_cases = local_payload.get("local_cases", [])
        improved_regimens: dict[str, int] = {}

        for c in local_cases:
            st = str(c.get("status", "")).lower()
            if "improved" not in st:
                continue

            c_dx = (c.get("primary_diagnosis") or "").strip().lower()
            c_concept_id = None
            if c_dx:
                c_norm = normalize(c_dx)
                if c_norm:
                    c_concept_id = c_norm.id

            # Skip cases matched ONLY on comorbidity (different primary diagnosis)
            if query_concept_id and c_concept_id:
                if query_concept_id != c_concept_id:
                    continue
            elif query_dx and c_dx and query_dx != c_dx:
                continue

            eff_drugs = c.get("effective_drugs") or ""
            if not eff_drugs:
                continue

            drug_tokens = [d.strip() for d in eff_drugs.split(",") if d.strip()]
            grouped = group_and_deduplicate_drugs(drug_tokens)
            if not grouped:
                continue

            regimen_key = ", ".join(sorted(grouped.keys()))
            improved_regimens[regimen_key] = improved_regimens.get(regimen_key, 0) + 1

        regimen_str = "no common regimen (>=2 cases)"
        if improved_regimens:
            best_regimen, best_count = max(improved_regimens.items(), key=lambda x: x[1])
            if best_count >= 2:
                regimen_str = f"most common regimen among improved cases: {best_regimen} (n={best_count} cases)"

        # Fallback if local_cases not in payload but treatments list is present
        if regimen_str == "no common regimen (>=2 cases)" and local_payload.get("treatments"):
            tx_list = local_payload.get("treatments", [])
            for tx in tx_list:
                d_name = tx.get("drug")
                d_imp = tx.get("improved", tx.get("cases", 0))
                if d_name and d_name.lower() not in {"standard care", "suppressed", "none"} and d_imp >= 2:
                    regimen_str = f"most common regimen among improved cases: {d_name} (n={d_imp} cases)"
                    break

        received_bullets.append(
            f"- **{h_name}** {local_tag}: n={n_cases} cases ({outcomes_str}; {med_rec_str}; {regimen_str})"
        )

    # 2. Peer bullets by rank
    for peer in peer_cohorts:
        peer_payload = peer.get("payload") or {}
        peer_tag = peer.get("tag", "")
        h_name = peer_payload.get("hospital", peer.get("title", "Peer Hospital"))
        eligible = peer_payload.get("eligible", True)
        matching_cases = peer_payload.get("matching_cases")
        rate_band = peer_payload.get("rate_band") or peer_payload.get("rate_rounded")
        treatments = peer_payload.get("treatments", []) or []

        if not eligible or matching_cases is None:
            received_bullets.append(
                f"- **{h_name}** {peer_tag}: Insufficient cohort (<{config.K_MIN_SHARE} cases); details withheld."
            )
        else:
            tx_parts: list[str] = []
            for t in treatments:
                d = t.get("drug")
                c = t.get("cases")
                if d and c:
                    c_str = f"{c} cases" if "cases" not in str(c) else str(c)
                    tx_parts.append(f"{d} ({c_str})")

            tx_summary = ", ".join(tx_parts) if tx_parts else "details withheld (fewer than 3)"
            rate_str = f"improvement rate: {rate_band}" if rate_band else "outcomes withheld"
            received_bullets.append(
                f"- **{h_name}** {peer_tag}: n={matching_cases} cases; {rate_str}; treatments: {tx_summary}"
            )

    if received_bullets:
        sections.append("**What similar patients received:**\n" + "\n".join(received_bullets))
    elif status == "public_only":
        sections.append("No matching cases in the hospital network; showing public literature only.")

    # (c) What the literature says (max 1 PubMed, max 1 MedQuAD)
    lit_bullets: list[str] = []
    if pubmed_items:
        pm = pubmed_items[0]
        pm_title = pm.get("title", "").strip()
        pm_exc = pm.get("excerpt", "").strip()
        clean_pm = pm_exc[:240].rsplit(" ", 1)[0] + "..." if len(pm_exc) > 240 else pm_exc
        lit_bullets.append(f"- **PubMed** {pm['tag']}: *{pm_title}* — {clean_pm}")

    if medquad_items:
        mq = medquad_items[0]
        mq_title = mq.get("title", "").strip()
        mq_exc = mq.get("excerpt", "").strip()
        clean_mq = mq_exc[:240].rsplit(" ", 1)[0] + "..." if len(mq_exc) > 240 else mq_exc
        lit_bullets.append(f"- **MedQuAD** {mq['tag']}: {mq_title} — {clean_mq}")

    if lit_bullets:
        sections.append("**What the literature says:**\n" + "\n".join(lit_bullets))

    # (d) Evidence-strength line
    all_n_values: list[int] = []
    for it in local_cohorts + peer_cohorts:
        p_load = it.get("payload") or {}
        mc = p_load.get("matching_cases")
        if isinstance(mc, int):
            all_n_values.append(mc)

    if not all_n_values or max(all_n_values) < 5:
        sections.append("**Evidence strength:** Very small cohorts (n<5): anecdotal.")
    else:
        sections.append("**Evidence strength:** Small to moderate cohorts (n>=5).")

    # (e) Disclaimer
    sections.append(DISCLAIMER_TEXT)

    return "\n\n".join(sections).strip()


def generate_answer(
    evidence_items: list[dict[str, Any]],
    status: str,
    xai_data: Optional[dict[str, Any]] = None,
    history_messages: Optional[list[dict[str, Any]]] = None,
    llm: Optional[LLMClient] = None,
    profile: Optional[dict[str, Any]] = None,
) -> tuple[str, list[str]]:
    """Synthesize evidence into validated clinical answer with citations, opaque labels, and zero hallucinated statistics."""
    allowed_tags = {item["tag"] for item in evidence_items}

    # Deterministic fallback answer matching B2
    deterministic_text = compose_deterministic_answer(evidence_items, status, profile=profile)

    if not evidence_items or status == "no_response":
        return (deterministic_text, [])

    if llm and llm.mode == "real":
        # C1: Filter profile strictly to concepts only (never PII or exact ages)
        clean_profile: dict[str, Any] = {}
        if profile:
            if profile.get("age_bracket"):
                clean_profile["age_bracket"] = profile["age_bracket"]
            elif profile.get("age_mid") is not None:
                clean_profile["age_bracket"] = f"{profile['age_mid']}s"
            if profile.get("gender"):
                clean_profile["sex"] = profile["gender"]
            if profile.get("diagnosis"):
                clean_profile["diagnosis"] = profile["diagnosis"]
            if profile.get("comorbidities"):
                clean_profile["comorbidities"] = profile["comorbidities"]

        # C1: Map evidence items to opaque labels (E1, E2, ...) and sanitize payloads
        label_to_real_tag: dict[str, str] = {}
        opaque_evidence_payload: list[dict[str, Any]] = []
        for idx, it in enumerate(evidence_items, start=1):
            op_label = f"[E{idx}]"
            label_to_real_tag[op_label] = it["tag"]

            p_load = it.get("payload") or {}
            agg_item: dict[str, Any] = {
                "label": op_label,
                "source": it.get("source_type", ""),
            }

            if it.get("source_type") in ("local_cohort", "peer_cohort"):
                agg_item["hospital"] = p_load.get("hospital", it.get("title", ""))
                agg_item["matching_cases"] = p_load.get("matching_cases")
                if p_load.get("outcomes"):
                    agg_item["outcomes"] = p_load.get("outcomes")
                if p_load.get("rate_band"):
                    agg_item["rate_band"] = p_load.get("rate_band")
                if p_load.get("treatments"):
                    agg_item["treatments"] = [
                        {"drug": t.get("drug"), "cases": t.get("cases")}
                        for t in p_load.get("treatments", [])
                        if t.get("drug")
                    ]
            else:
                agg_item["title"] = it.get("title", "")
                agg_item["excerpt"] = (it.get("excerpt", "") or "")[:300]

            opaque_evidence_payload.append(agg_item)

        allowed_opaque_tags = set(label_to_real_tag.keys())

        # C2 & C5: System prompt and user prompt
        system_prompt = (
            "You are a clinical decision-support assistant for physicians. "
            "Write a concise summary paragraph of at most 60 words summarizing the provided evidence. "
            "Use ONLY the provided evidence. Do NOT recommend, prescribe, or guarantee. "
            "Never use words like cure, guarantee, should prescribe, recommend, start, or initiate. "
            "Cite every claim using exact tags like [E1], [E2]."
        )
        user_prompt = (
            f"Profile:\n{json.dumps(clean_profile, indent=2)}\n\n"
            f"Evidence:\n{json.dumps(opaque_evidence_payload, indent=2)}"
        )

        # C5: Prompt caching
        prompt_cache_key = hashlib.sha256((system_prompt + "::" + user_prompt).encode("utf-8")).hexdigest()
        candidate = _PROMPT_CACHE.get(prompt_cache_key)
        call_failed = False

        if candidate is None:
            # C4: Timeout handling with one retry
            for _ in range(2):
                try:
                    candidate = llm.complete(
                        system=system_prompt,
                        user=user_prompt,
                        max_tokens=120,
                        temperature=0.1,
                    )
                    call_failed = False
                    break
                except Exception:
                    call_failed = True

        if call_failed or candidate is None:
            # C4: Fallback to deterministic answer with chip
            chip_line = '<span class="badge badge-warn" style="font-size:11px;margin-bottom:8px;display:inline-block;">LLM unavailable: deterministic answer</span>'
            fallback_text = f"{chip_line}\n\n{deterministic_text}"
            return (fallback_text, [tag for tag in allowed_tags if tag in deterministic_text])

        # C6: Debug logging
        if os.getenv("LLM_DEBUG_LOG") == "1":
            try:
                DEBUG_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
                log_entry = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "model": getattr(llm, "model", "mock"),
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "response": candidate,
                    "prompt_tokens": len(system_prompt.split()) + len(user_prompt.split()),
                    "completion_tokens": len(candidate.split()),
                }
                with open(DEBUG_LOG_PATH, "a", encoding="utf-8") as f:
                    f.write(json.dumps(log_entry) + "\n")
            except Exception:
                pass

        # C2 & C3: Validation
        # 1. Word count constraint (<= 60 words)
        if len(candidate.split()) > 60:
            return (deterministic_text, [tag for tag in allowed_tags if tag in deterministic_text])

        # 2. Forbidden words & imperatives check
        low_cand = candidate.lower()
        if any(re.search(r"\b" + re.escape(w) + r"\b", low_cand) for w in FORBIDDEN_WORDS):
            return (deterministic_text, [tag for tag in allowed_tags if tag in deterministic_text])

        # 3. Citation whitelist check using opaque labels (reject fabricated citations)
        cand_tags = re.findall(r"\[[^\]]+\]", candidate)
        if not cand_tags or any(t not in allowed_opaque_tags for t in cand_tags):
            return (deterministic_text, [tag for tag in allowed_tags if tag in deterministic_text])

        # 4. Unevidenced drug or dose check
        all_evidence_text = json.dumps(opaque_evidence_payload).lower()

        # Check doses
        cand_doses = re.findall(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|units?|meq)\b", candidate, re.IGNORECASE)
        for dose in cand_doses:
            if dose.lower().replace(" ", "") not in all_evidence_text.replace(" ", ""):
                return (deterministic_text, [tag for tag in allowed_tags if tag in deterministic_text])

        # Check drug tokens (known pharmacological stems or explicit drug names)
        drug_stems = (
            "olol", "pril", "sartan", "statin", "dipine", "formin", "mab", "nib",
            "cillin", "mycin", "parin", "zole", "gliptin", "gliflozin", "tide",
            "pam", "lam", "drug", "cin", "fenac", "profen", "xaban", "grel"
        )
        for w in re.findall(r"\b[a-zA-Z]{4,}\b", candidate):
            wl = w.lower()
            if wl.endswith(drug_stems) or "drug" in wl:
                if wl not in all_evidence_text:
                    return (deterministic_text, [tag for tag in allowed_tags if tag in deterministic_text])

        # 5. Sentence-level numeric & citation check
        cand_clean = re.sub(r"(?m)^\s*\d+[\.\)]\s+", "", candidate)
        tag_numbers: dict[str, set[str]] = {}
        for it, agg in zip(evidence_items, opaque_evidence_payload):
            tag_numbers[agg["label"]] = extract_numbers_from_data(it)

        xai_numbers = extract_numbers_from_data(xai_data) if xai_data else set()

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

            s_tags = [t for t in allowed_opaque_tags if t in sent]
            if not s_tags:
                all_sentences_valid = False
                break

            allowed_for_sent: set[str] = set()
            for t in s_tags:
                allowed_for_sent |= tag_numbers.get(t, set())
                allowed_for_sent |= xai_numbers

            if not all(n in allowed_for_sent for n in s_nums):
                all_sentences_valid = False
                break

        if not all_sentences_valid:
            return (deterministic_text, [tag for tag in allowed_tags if tag in deterministic_text])

        # Cache validated response for identical prompt
        _PROMPT_CACHE[prompt_cache_key] = candidate

        # C1 & C7: Map opaque labels back to real tags
        for op_label, real_tag in label_to_real_tag.items():
            candidate = candidate.replace(op_label, real_tag)

        combined_answer = f"{candidate.strip()}\n\n{deterministic_text}"
        used_citations = [tag for tag in allowed_tags if tag in combined_answer]
        return (combined_answer, used_citations)

    used_citations = [tag for tag in allowed_tags if tag in deterministic_text]
    return (deterministic_text, used_citations)
