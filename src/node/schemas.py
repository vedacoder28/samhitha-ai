from dataclasses import asdict, dataclass, field
import hashlib
import json
from typing import Any, Optional, Union

ALLOWED_GROUP_SUMMARY_KEYS: set[str] = {
    "hospital",
    "query_hash",
    "eligible",
    "matching_cases",
    "avg_similarity",
    "improved_rate",
    "outcome_lcb",
    "rate_band",
    "rate_rounded",
    "outcomes",
    "recovery_days",
    "treatments",
    "treatment_changes",
    "headline",
    "local_cases",
}

FORBIDDEN_IDENTIFIER_KEYS: set[str] = {
    "patient_id",
    "name",
    "full_name",
    "case_id",
    "record",
    "notes",
    "age",  # exact age forbidden in group summaries (only age_bracket / age_mid in query)
    "dob",
    "phone",
    "email",
    "address",
    "physician",
}

ALLOWED_OUTCOMES_KEYS: set[str] = {
    "improved",
    "stable",
    "unresponsive",
    "adverse",
}

ALLOWED_RECOVERY_KEYS: set[str] = {
    "median",
    "p25",
    "p75",
    "n",
}

ALLOWED_TREATMENT_KEYS: set[str] = {
    "drug",
    "cases",
    "improved",
    "rate_pct",
    "ci_low_pct",
    "ci_high_pct",
    "rate_band",
    "outcome_lcb",
    "pooled",
}

ALLOWED_CHANGES_KEYS: set[str] = {
    "count",
    "reasons",
}


@dataclass
class ScrubbedQuery:
    """Standardized demographic-abstracted clinical query sent across nodes."""

    diagnosis: str
    comorbidities: list[str] = field(default_factory=list)
    age_mid: Optional[int] = None
    gender: Optional[str] = None
    egfr_band: Optional[str] = None
    department: Optional[str] = None
    requester: str = ""
    dx_concept: Optional[str] = None
    comorbidity_concepts: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Validate query contains no free text or raw patient identifiers, valid requester, and normalize concepts."""
        if not self.diagnosis and not self.comorbidities:
            raise ValueError(
                "ScrubbedQuery must have a diagnosis or at least one comorbidity"
            )
        if self.age_mid is not None and not (0 <= self.age_mid <= 120):
            raise ValueError(
                f"age_mid {self.age_mid} is out of realistic clinical bounds"
            )

        import config

        if not self.requester or self.requester not in config.HOSPITALS:
            raise ValueError(
                f"ScrubbedQuery requester '{self.requester}' is invalid; must be in configured federation hospitals"
            )

        from src.node.dx_vocab import normalize

        # Strict validation: diagnosis must map to a canonical concept
        if self.diagnosis:
            c = normalize(self.diagnosis)
            if not c:
                raise ValueError(
                    f"ScrubbedQuery diagnosis '{self.diagnosis}' is unmapped free text; must be a canonical concept"
                )
            self.dx_concept = c.id
            self.diagnosis = c.label

        # Strict validation: each comorbidity must map to a canonical concept
        validated_comorbs: list[str] = []
        validated_comorb_concepts: list[str] = []
        for cb in self.comorbidities:
            cb_str = str(cb).strip()
            if not cb_str:
                continue
            c = normalize(cb_str)
            if not c:
                raise ValueError(
                    f"ScrubbedQuery comorbidity '{cb_str}' is unmapped free text; must be a canonical concept"
                )
            validated_comorbs.append(c.label)
            if c.id not in validated_comorb_concepts:
                validated_comorb_concepts.append(c.id)

        self.comorbidities = validated_comorbs
        self.comorbidity_concepts = validated_comorb_concepts

    def canonical_json(self) -> str:
        """Return deterministic canonical JSON string of the structured query profile."""
        payload = {
            "age_mid": self.age_mid,
            "comorbidities": sorted(self.comorbidities),
            "department": (self.department or "").strip(),
            "diagnosis": self.diagnosis.strip(),
            "egfr_band": (self.egfr_band or "").strip(),
            "gender": (self.gender or "").strip().upper(),
            "requester": self.requester.strip(),
        }
        return json.dumps(payload, sort_keys=True)

    def canonical_hash(self) -> str:
        """Compute canonical 8-character SHA1 hash of the structured query profile."""
        return hashlib.sha1(self.canonical_json().encode("utf-8")).hexdigest()[:8]


@dataclass
class GroupSummary:
    """Aggregated, privacy-preserving cohort summary returned by hospital nodes."""

    hospital: str
    query_hash: str
    eligible: bool
    matching_cases: Optional[Union[int, str]] = None
    avg_similarity: Optional[float] = None
    improved_rate: Optional[float] = None
    outcome_lcb: Optional[float] = None
    rate_band: Optional[str] = None
    rate_rounded: Optional[float] = None
    outcomes: Optional[dict[str, Any]] = None
    recovery_days: Optional[dict[str, Any]] = None
    treatments: list[dict[str, Any]] = field(default_factory=list)
    treatment_changes: dict[str, Any] = field(
        default_factory=lambda: {"count": 0, "reasons": {}}
    )
    headline: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert GroupSummary instance to dictionary."""
        return asdict(self)


def _scan_for_forbidden_keys(obj: Any) -> None:
    """Recursively search for forbidden identifier keys at any nesting depth."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_IDENTIFIER_KEYS:
                raise ValueError(
                    f"Privacy violation: Forbidden key '{k}' found in GroupSummary."
                )
            _scan_for_forbidden_keys(v)
    elif isinstance(obj, list):
        for item in obj:
            _scan_for_forbidden_keys(item)


def validate_group_summary(d: dict[str, Any]) -> None:
    """Validate that group summary conforms to privacy contract and contains no individual patient fields."""
    if not isinstance(d, dict):
        raise ValueError(
            f"Expected GroupSummary to be a dict, got {type(d).__name__}"
        )

    # 1. Recursive scan for forbidden keys at any depth
    _scan_for_forbidden_keys(d)

    # 2. Check top-level allowlist
    for key in d.keys():
        low_key = key.lower()
        if low_key not in ALLOWED_GROUP_SUMMARY_KEYS:
            raise ValueError(
                f"Schema violation: Key '{key}' is not allowed in GroupSummary contract."
            )

    # 3. Check matching_cases type
    m_cases = d.get("matching_cases")
    if m_cases is not None and not isinstance(m_cases, (int, str)):
        raise ValueError(f"matching_cases must be int, str or None, got {type(m_cases).__name__}")

    # 4. Check nested allowlist: outcomes
    outcomes = d.get("outcomes")
    if outcomes is not None:
        if not isinstance(outcomes, dict):
            raise ValueError(f"outcomes must be a dict, got {type(outcomes).__name__}")
        for ok, ov in outcomes.items():
            if ok.lower() not in ALLOWED_OUTCOMES_KEYS:
                raise ValueError(f"Schema violation: Invalid outcome key '{ok}'")
            if ov is not None and not isinstance(ov, (int, str)):
                raise ValueError(f"Outcome count '{ok}' must be int or str band, got {type(ov).__name__}")

    # 5. Check nested allowlist: recovery_days
    rec = d.get("recovery_days")
    if rec is not None:
        if not isinstance(rec, dict):
            raise ValueError(f"recovery_days must be a dict, got {type(rec).__name__}")
        for rk, rv in rec.items():
            if rk.lower() not in ALLOWED_RECOVERY_KEYS:
                raise ValueError(f"Schema violation: Invalid recovery key '{rk}'")
            if rv is not None and not isinstance(rv, (int, float)):
                raise ValueError(f"Recovery metric '{rk}' must be numeric, got {type(rv).__name__}")

    # 6. Check nested allowlist: treatments
    treatments = d.get("treatments")
    if treatments is not None:
        if not isinstance(treatments, list):
            raise ValueError(f"treatments must be a list, got {type(treatments).__name__}")
        for item in treatments:
            if not isinstance(item, dict):
                raise ValueError(f"treatment item must be a dict, got {type(item).__name__}")
            for tk in item.keys():
                if tk.lower() not in ALLOWED_TREATMENT_KEYS:
                    raise ValueError(f"Schema violation: Invalid treatment key '{tk}'")

    # 7. Check nested allowlist: treatment_changes
    tc = d.get("treatment_changes")
    if tc is not None:
        if not isinstance(tc, dict):
            raise ValueError(f"treatment_changes must be a dict, got {type(tc).__name__}")
        for tck, tcv in tc.items():
            if tck.lower() not in ALLOWED_CHANGES_KEYS:
                raise ValueError(f"Schema violation: Invalid treatment_changes key '{tck}'")
        if "count" in tc and tc["count"] is not None and not isinstance(tc["count"], (int, str)):
            raise ValueError(f"treatment_changes.count must be int or str, got {type(tc['count']).__name__}")
        reasons = tc.get("reasons")
        if reasons is not None:
            if not isinstance(reasons, dict):
                raise ValueError(f"treatment_changes.reasons must be a dict, got {type(reasons).__name__}")
            for rk, rv in reasons.items():
                if rv is not None and not isinstance(rv, (int, str)):
                    raise ValueError(f"Reason count for '{rk}' must be int or str, got {type(rv).__name__}")
