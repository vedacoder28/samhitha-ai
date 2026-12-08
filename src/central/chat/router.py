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

    # 7. Ambiguous diagnosis (e.g. kidney failure without AKI vs CKD)
    if re.search(r"\b(kidney\s+failure|renal\s+failure)\b", t) and not (re.search(r"\b(aki|acute)\b", t) or re.search(r"\b(ckd|chronic)\b", t)):
        return "ambiguous_diagnosis"

    # Default to clinical consultation query
    return "clinical_query"


def extract_profile(
    text: str,
    state: ConversationState,
    vocabulary: Optional[set[str]] = None,
) -> dict[str, Any]:
    """Parse patient demographics and clinical conditions from prompt text into active profile."""
    profile = dict(state.profile)
    text_lower = text.lower()

    # 1. Shorthand notation: "64M - Angina + CKD Stage 3"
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
        # Shorthand notation like "64M" without dash
        shorthand = re.search(r"\b(\d{1,3})\s*([MFmf])\b", text)
        if shorthand:
            age_num = int(shorthand.group(1))
            profile["age"] = age_num
            profile["age_mid"] = (age_num // 10) * 10 + 5
            profile["gender"] = "Male" if shorthand.group(2).upper() == "M" else "Female"
        else:
            # Natural language age: "52 year old", "52-year-old", "aged 52", "52 yo", "52 yrs"
            m_age = re.search(r"\b(\d{1,3})\s*(?:-| )?(?:years?[- ]old|yo|y\.o\.|yrs?)\b", text_lower)
            if not m_age:
                m_age = re.search(r"\b(?:age|aged)\s*(?:is|=|:)?\s*(\d{1,3})\b", text_lower)
            if m_age:
                age_num = int(m_age.group(1))
                profile["age"] = age_num
                profile["age_mid"] = (age_num // 10) * 10 + 5

            # Natural language gender: "female", "woman", "male", "man"
            if re.search(r"\b(female|woman|lady|girl)\b", text_lower):
                profile["gender"] = "Female"
            elif re.search(r"\b(male|man|gentleman|boy)\b", text_lower):
                profile["gender"] = "Male"

        # Extract eGFR update: "what if eGFR is 25"
        egfr_match = re.search(r"\b(?:egfr|gfr)\s*(?:is|=|:)?\s*(\d+\.?\d*)\b", text, re.IGNORECASE)
        if egfr_match:
            try:
                profile["egfr"] = float(egfr_match.group(1))
            except ValueError:
                pass

        # Extract condition additions/removals
        if "add diabetes" in text_lower and "Type 2 Diabetes" not in profile.get("comorbidities", []):
            comorbs = list(profile.get("comorbidities", []))
            comorbs.append("Type 2 Diabetes")
            profile["comorbidities"] = comorbs

        if "without ckd" in text_lower:
            comorbs = [
                c for c in profile.get("comorbidities", []) if "ckd" not in c.lower() and "kidney" not in c.lower()
            ]
            profile["comorbidities"] = comorbs

        # Colloquial to canonical medical mapping
        COLLOQUIAL_MAP = {
            "high blood pressure": "Hypertension",
            "high bp": "Hypertension",
            "sugar": "Diabetes Mellitus",
            "diabetes": "Diabetes Mellitus",
            "high cholesterol": "Dyslipidemia",
            "heart attack": "Heart Attack (Myocardial Infarction)",
            "heart failure": "Heart Failure",
            "acute kidney injury": "Acute Kidney Injury (AKI)",
            "chronic kidney disease": "Chronic Kidney Disease (CKD)",
            "kidney disease": "Chronic Kidney Disease (CKD)",
            "kidney stones": "Kidney Stones (Nephrolithiasis)",
            "kidney stone": "Kidney Stones (Nephrolithiasis)",
            "kidney infection": "Kidney Infection (Pyelonephritis)",
            "stroke": "Stroke (Cerebrovascular Accident)",
            "breast cancer": "Early-Stage Breast Cancer",
            "prostate cancer": "Early-Stage Prostate Cancer",
            "cervical cancer": "Early-Stage Cervical Cancer",
            "testicular cancer": "Early-Stage Testicular Cancer",
            "endometrial cancer": "Early-Stage Endometrial Cancer",
            "thyroid cancer": "Papillary Thyroid Cancer",
            "basal cell carcinoma": "Basal Cell Carcinoma",
            "squamous cell carcinoma": "Squamous Cell Carcinoma",
            "non-hodgkin lymphoma": "Low-Grade Non-Hodgkin Lymphoma",
        }

        from src.node.dx_vocab import CONCEPTS
        all_terms: list[tuple[str, str]] = []
        # Add colloquial phrases
        for phrase, norm in COLLOQUIAL_MAP.items():
            all_terms.append((phrase, norm))

        # Add concept terms
        for c in CONCEPTS:
            if c.family != "demographics":
                all_terms.append((c.label, c.label))
                for s in c.synonyms:
                    all_terms.append((s, c.label))
                for l in c.lay_terms:
                    all_terms.append((l, c.label))

        # Sort all phrases longest first so specific sub-types (e.g. 'Type 2 Diabetes') take precedence over generic ('Diabetes')
        all_terms.sort(key=lambda x: len(x[0]), reverse=True)

        matches: list[tuple[int, str]] = []
        occupied_spans: list[tuple[int, int]] = []

        for term, norm in all_terms:
            term_clean = re.sub(r"\s*\([^)]*\)", "", term).strip()
            if len(term_clean) < 3:
                continue
            pattern = r"\b" + re.escape(term_clean.lower()) + r"\b"
            for m in re.finditer(pattern, text_lower):
                s, e = m.start(), m.end()
                if not any(max(s, os) < min(e, oe) for os, oe in occupied_spans):
                    occupied_spans.append((s, e))
                    matches.append((s, norm))

        matches.sort(key=lambda x: x[0])

        # Prefer the object of "treatment of / management of / for"
        target_match = re.search(
            r"\b(?:treatment|therapy|management|managing|treating)\s+(?:for|of)\s+([^,;.?\n]+)",
            text_lower,
        )
        if target_match and matches:
            target_str = target_match.group(1).lower()
            prioritized = [m for m in matches if m[1].lower() in target_str or any(w in target_str for w in m[1].lower().split() if len(w) >= 4)]
            if prioritized:
                matches = [prioritized[0]] + [m for m in matches if m[1] != prioritized[0][1]]

        if matches:
            from src.node.dx_vocab import PRIMARY_DIAGNOSES

            # Prioritize conditions that are primary hospital diagnoses over secondary comorbidities
            primary_matches = [m for m in matches if m[1] in PRIMARY_DIAGNOSES]
            if primary_matches and matches[0][1] not in PRIMARY_DIAGNOSES:
                p_top = primary_matches[0]
                matches = [p_top] + [m for m in matches if m[1] != p_top[1]]

            profile["diagnosis"] = matches[0][1]
            comorbs = []
            for _, cond in matches[1:]:
                if cond != profile["diagnosis"] and cond not in comorbs:
                    comorbs.append(cond)
            if comorbs:
                profile["comorbidities"] = comorbs

        # Fallback to phrase regex if still no diagnosis found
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
