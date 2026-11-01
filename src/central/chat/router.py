import re
from typing import Any, Optional
from src.central.chat.state import ConversationState
from src.node.dx_vocab import normalize
from src.privacy.vocab import COMMON_MEDICAL_TERMS, EPONYMS, SYNONYM_MAP

RAW_DATA_PATTERNS = [
    r"patient\s+names?",
    r"phone\s+numbers?",
    r"contact\s+details?",
    r"raw\s+notes?",
    r"individual\s+records?",
    r"patient\s+files?",
    r"raw\s+data",
    r"patient\s+address(?:es)?",
    r"show\s+names?",
    r"who\s+are\s+the\s+patients",
]

PRIVACY_PATTERNS = [
    r"privacy",
    r"hipaa",
    r"de-identified",
    r"leaves\s+the\s+hospital",
    r"isolation",
    r"confidential",
    r"security",
    r"how\s+is\s+data\s+protected",
]

OUT_OF_SCOPE_PATTERNS = [
    r"capital\s+of",
    r"write\s+a\s+poem",
    r"world\s+cup",
    r"weather\s+in",
    r"president\s+of",
    r"recipe",
    r"movie",
    r"stock\s+market",
]

SMALLTALK_GREETINGS = {
    "hi",
    "hello",
    "hey",
    "good morning",
    "good afternoon",
    "good evening",
    "thank you",
    "thanks",
    "bye",
    "goodbye",
}


def classify_intent(text: str, state: Optional[ConversationState] = None) -> str:
    """Classify the user message intent into clinical query, profile update, refusal, or smalltalk."""
    t = text.lower().strip()

    # 1. Raw data request
    for p in RAW_DATA_PATTERNS:
        if re.search(r"\b" + p + r"\b", t):
            return "raw_data_request"

    # 2. Privacy questions
    for p in PRIVACY_PATTERNS:
        if re.search(r"\b" + p + r"\b", t):
            return "privacy_question"

    # 3. Follow-up on sources
    if any(
        t.startswith(prefix)
        for prefix in [
            "why hospital",
            "show dosage",
            "explain the medquad",
            "more details on the local",
            "why peer",
            "details on source",
        ]
    ):
        return "followup_on_sources"

    # 4. Profile updates
    if any(
        k in t
        for k in [
            "what if",
            "same patient",
            "add diabetes",
            "without ckd",
            "change age",
            "egfr is",
            "if egfr",
        ]
    ):
        return "profile_update"

    # 5. Smalltalk
    if t in SMALLTALK_GREETINGS or re.match(r"^(hi|hello|hey|thanks|thank you)\b", t):
        return "smalltalk"

    # 6. Out of scope
    for p in OUT_OF_SCOPE_PATTERNS:
        if re.search(r"\b" + p + r"\b", t):
            return "out_of_scope"

    # Default to clinical consultation query
    return "clinical_query"


def extract_profile(
    text: str,
    state: ConversationState,
    vocabulary: Optional[set[str]] = None,
) -> dict[str, Any]:
    """Parse patient demographics and clinical conditions from prompt text into active profile."""
    profile = dict(state.profile)

    # Match standard notation: "64M - Angina + CKD Stage 3"
    structured_match = re.search(
        r"(\d{1,3})\s*([MFmf])\s*[-–—:]\s*([^\n]+)", text
    )
    if structured_match:
        age_num = int(structured_match.group(1))
        gender_code = structured_match.group(2).upper()
        profile["age"] = age_num
        profile["age_mid"] = (age_num // 10) * 10 + 5
        profile["gender"] = "Male" if gender_code == "M" else "Female"

        raw_conditions = structured_match.group(3)
        parts = [p.strip() for p in re.split(r"[+,;]", raw_conditions) if p.strip()]
        if parts:
            profile["diagnosis"] = parts[0]
            profile["comorbidities"] = parts[1:]

    else:
        # Extract eGFR update: "what if eGFR is 25"
        egfr_match = re.search(r"\b(?:egfr|gfr)\s*(?:is|=|:)?\s*(\d+\.?\d*)\b", text, re.IGNORECASE)
        if egfr_match:
            try:
                profile["egfr"] = float(egfr_match.group(1))
            except ValueError:
                pass

        # Extract age update: "same patient but age 70"
        age_match = re.search(r"\b(?:age|aged)\s*(?:is|=|:)?\s*(\d{1,3})\b", text, re.IGNORECASE)
        if age_match:
            try:
                num = int(age_match.group(1))
                profile["age"] = num
                profile["age_mid"] = (num // 10) * 10 + 5
            except ValueError:
                pass

        # Extract condition additions/removals
        text_lower = text.lower()
        if "add diabetes" in text_lower and "Type 2 Diabetes" not in profile.get("comorbidities", []):
            comorbs = list(profile.get("comorbidities", []))
            comorbs.append("Type 2 Diabetes")
            profile["comorbidities"] = comorbs

        if "without ckd" in text_lower:
            comorbs = [
                c for c in profile.get("comorbidities", []) if "ckd" not in c.lower() and "kidney" not in c.lower()
            ]
            profile["comorbidities"] = comorbs

        # If diagnosis still empty, scan text for medical vocabulary terms
        if not profile.get("diagnosis"):
            for term in sorted(
                list(SYNONYM_MAP.keys()) + list(COMMON_MEDICAL_TERMS),
                key=lambda x: len(x),
                reverse=True,
            ):
                if re.search(r"\b" + re.escape(term) + r"\b", text_lower):
                    profile["diagnosis"] = term.title()
                    break

        if not profile.get("diagnosis"):
            phrase_match = re.search(
                r"\b(?:patient\s+with|treatment\s+for|diagnosed\s+with|case\s+of|managing|management\s+of|about)\s+([A-Za-z0-9\-_]+(?:\s+[A-Za-z0-9\-_]+){0,4})",
                text,
                re.IGNORECASE,
            )
            if phrase_match:
                candidate = phrase_match.group(1).strip()
                candidate = re.sub(r"[?.,;!]+$", "", candidate).strip()
                if candidate and candidate.lower() not in {"a", "an", "the", "him", "her", "them"}:
                    profile["diagnosis"] = candidate

    # Standardize extracted diagnosis and comorbidities through normalize
    raw_diag = profile.get("diagnosis")
    if raw_diag:
        c_diag = normalize(raw_diag)
        if c_diag:
            profile["diagnosis"] = c_diag.label
            profile["dx_concept"] = c_diag.id
        else:
            profile["dx_concept"] = None

    raw_comorbs = profile.get("comorbidities", [])
    if raw_comorbs:
        norm_comorbs: list[str] = []
        norm_concepts: list[str] = []
        for cb in raw_comorbs:
            c_cb = normalize(str(cb))
            if c_cb:
                norm_comorbs.append(c_cb.label)
                norm_concepts.append(c_cb.id)
            else:
                norm_comorbs.append(str(cb).strip())
        profile["comorbidities"] = norm_comorbs
        profile["comorbidity_concepts"] = norm_concepts

    return profile
