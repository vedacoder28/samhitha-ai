from typing import Any, Iterable, Optional
import config
from src.node.dx_vocab import normalize
from src.node.schemas import ScrubbedQuery


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    """Compute Jaccard similarity between two sets of concept identifiers or tokens."""
    s1 = {x.lower().strip() for x in a if x and str(x).strip()}
    s2 = {x.lower().strip() for x in b if x and str(x).strip()}
    if not s1 and not s2:
        return 1.0
    union = s1 | s2
    if not union:
        return 1.0
    return len(s1 & s2) / len(union)


def age_proximity(a: Optional[float], b: Optional[float]) -> float:
    """Compute linear proximity metric between two age values."""
    if a is None or b is None:
        return 1.0
    return max(0.0, 1.0 - abs(float(a) - float(b)) / 100.0)


def _get_query_dx_concept(q: Any) -> Optional[str]:
    """Extract or normalize diagnosis concept identifier from query."""
    c_id = getattr(q, "dx_concept", None)
    if c_id:
        return c_id
    diag = getattr(q, "diagnosis", None)
    if diag:
        c = normalize(diag)
        return c.id if c else None
    return None


def _get_card_dx_concept(card: Any) -> Optional[str]:
    """Extract or normalize diagnosis concept identifier from card."""
    if isinstance(card, dict):
        c_id = card.get("dx_concept")
        if c_id:
            return c_id
        diag = card.get("primary_diagnosis")
        if diag:
            c = normalize(diag)
            return c.id if c else None
        return None
    c_id = getattr(card, "dx_concept", None)
    if c_id:
        return c_id
    diag = getattr(card, "primary_diagnosis", None)
    if diag:
        c = normalize(diag)
        return c.id if c else None
    return None


def _get_query_comorbidity_concepts(q: Any) -> set[str]:
    """Extract standardized comorbidity concept identifiers from query."""
    concepts = set(getattr(q, "comorbidity_concepts", []) or [])
    if concepts:
        return concepts
    raw = getattr(q, "comorbidities", []) or []
    out = set()
    for item in raw:
        c = normalize(str(item))
        if c:
            out.add(c.id)
        else:
            out.add(str(item).lower().strip())
    return out


def _get_card_comorbidity_concepts(card: Any) -> set[str]:
    """Extract standardized comorbidity concept identifiers from patient card."""
    if isinstance(card, dict):
        raw_concepts = card.get("comorbidity_concepts_csv")
        if raw_concepts:
            return {c.strip() for c in raw_concepts.split(",") if c.strip()}
        raw = card.get("comorbidities_csv") or card.get("comorbidities", "")
        if isinstance(raw, str):
            raw_list = [c.strip() for c in raw.split(",") if c.strip()]
        elif isinstance(raw, list):
            raw_list = [str(c).strip() for c in raw if str(c).strip()]
        else:
            raw_list = []
        out = set()
        for item in raw_list:
            c = normalize(item)
            if c:
                out.add(c.id)
            else:
                out.add(item.lower().strip())
        return out

    raw_concepts = getattr(card, "comorbidity_concepts_csv", None)
    if raw_concepts:
        return {c.strip() for c in raw_concepts.split(",") if c.strip()}
    return set()


def get_match_type(q: ScrubbedQuery, card: dict[str, Any]) -> Optional[str]:
    """Determine match type ('primary' or 'comorbid') strictly by concept ID."""
    q_dx = _get_query_dx_concept(q)
    c_dx = _get_card_dx_concept(card)
    if not q_dx:
        return None

    # Distinct concepts can never match on either path (e.g. pulmonary_hypertension != hypertension)
    if q_dx == "hypertension" and c_dx == "pulmonary_hypertension":
        return None
    if q_dx == "pulmonary_hypertension" and c_dx == "hypertension":
        return None

    # Check primary diagnosis match strictly by concept ID
    if c_dx and q_dx == c_dx:
        return "primary"

    # Check comorbidity concepts strictly by concept ID
    c_comorbs = _get_card_comorbidity_concepts(card)
    if q_dx in c_comorbs:
        return "comorbid"

    return None


def diagnosis_match(q: ScrubbedQuery, card: dict[str, Any]) -> bool:
    """Check if query diagnosis matches card primary diagnosis via concept ID equality."""
    q_dx = _get_query_dx_concept(q)
    c_dx = _get_card_dx_concept(card)
    return bool(q_dx and c_dx and q_dx == c_dx)


def case_similarity(q: ScrubbedQuery, card: dict[str, Any]) -> float:
    """Compute weighted cohort similarity: W_DX*1.0 + W_COM*comorb + W_AGE*age."""
    m_type = get_match_type(q, card)
    if m_type == "primary":
        dx_score = 1.0
    elif m_type == "comorbid":
        dx_score = 0.5
    else:
        dx_score = 0.0

    q_comorbs = _get_query_comorbidity_concepts(q)
    c_comorbs = _get_card_comorbidity_concepts(card)

    if not q_comorbs:
        comorb_score = 1.0
    else:
        union = q_comorbs | c_comorbs
        comorb_score = len(q_comorbs & c_comorbs) / len(union) if union else 1.0

    card_age_mid = card.get("age_mid") if isinstance(card, dict) else getattr(card, "age_mid", None)
    q_age_mid = getattr(q, "age_mid", None)

    if q_age_mid is None or card_age_mid is None:
        age_score = 1.0
    else:
        age_score = age_proximity(float(q_age_mid), float(card_age_mid))

    w_dx = getattr(config, "W_DX", 0.5)
    w_com = getattr(config, "W_COM", 0.3)
    w_age = getattr(config, "W_AGE", 0.2)

    return round(w_dx * dx_score + w_com * comorb_score + w_age * age_score, 4)


def relevance_gate(q: ScrubbedQuery, card: dict[str, Any]) -> bool:
    """Enforce exact primary diagnosis concept match, similarity threshold, and department filter."""
    if not diagnosis_match(q, card):
        return False

    if q.department and isinstance(card, dict) and card.get("department"):
        if q.department.strip().lower() != str(card.get("department")).strip().lower():
            return False

    sim = case_similarity(q, card)
    if sim < config.MATCH_SIM_THRESHOLD:
        return False

    return True


def explain_match(q: ScrubbedQuery, card: dict[str, Any]) -> dict[str, Any]:
    """Generate detailed breakdown of diagnosis, comorbidity overlaps, and age delta."""
    q_dx = _get_query_dx_concept(q)
    c_dx = _get_card_dx_concept(card)
    dx_match = bool(q_dx and c_dx and q_dx == c_dx)

    q_comorbs = _get_query_comorbidity_concepts(q)
    c_comorbs = _get_card_comorbidity_concepts(card)

    shared = sorted(list(q_comorbs & c_comorbs))
    missing = sorted(list(q_comorbs - c_comorbs))

    q_age = getattr(q, "age_mid", None)
    c_age = card.get("age_mid") if isinstance(card, dict) else getattr(card, "age_mid", None)
    age_delta = abs(int(q_age) - int(c_age)) if (q_age is not None and c_age is not None) else None

    return {
        "diagnosis": dx_match,
        "comorbidities_shared": shared,
        "comorbidities_missing": missing,
        "age_delta": age_delta,
    }
