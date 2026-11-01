from datetime import datetime, timezone
import secrets
import time
from typing import Any, Optional
import config
from src.geo.pipeline import run_submit
from src.node.aggregate import group_summary
from src.node.auth import has_code, is_locked_out as auth_is_locked_out, set_code, verify
from src.node.crypto import get_or_create_node_keypair, sign_query_payload, verify_peer_query
from src.node.db import log_audit, query_cards
from src.node.schemas import GroupSummary, ScrubbedQuery
from src.node.similarity import explain_match
from src.node.storage import (
    delete_patient as storage_delete_patient,
    get_hospital_dir,
    list_patients,
    load_record,
    load_summary,
    next_patient_id as storage_next_patient_id,
)


class HospitalNode:
    """Isolated hospital node managing authentication, records, cryptographic identity, and privacy aggregates."""

    def __init__(self, hospital: str) -> None:
        """Initialize hospital node with pure database-backed state and cryptographic identity."""
        self.hospital = hospital

    def has_login_code(self) -> bool:
        """Check if node has an active login credential configured."""
        return has_code(self.hospital)

    def is_locked_out(self) -> bool:
        """Check if node is currently in lockout due to excessive failed authentications."""
        locked, _ = auth_is_locked_out(self.hospital)
        return locked

    def lockout_remaining_seconds(self) -> int:
        """Return remaining lockout duration in seconds, or 0 if not locked."""
        _, remaining = auth_is_locked_out(self.hospital)
        return remaining

    def set_login_code(
        self, code: str, current_code: Optional[str] = None
    ) -> bool:
        """Configure node login code."""
        return set_code(self.hospital, code, current_code=current_code)

    def authenticate(self, code: str) -> tuple[bool, Optional[str]]:
        """Verify credential and return an authenticated session token upon success."""
        if not verify(self.hospital, code):
            return (False, None)

        token = secrets.token_urlsafe(24)
        from src.node.db import create_session

        create_session(self.hospital, token)
        # Ensure keypair exists upon initial authentication
        get_or_create_node_keypair(self.hospital)
        return (True, token)

    def validate_session(self, session_token: Optional[str]) -> bool:
        """Validate whether a session token is active and not expired in SQLite."""
        if not session_token:
            return False

        from src.node.db import validate_session_db

        return validate_session_db(self.hospital, session_token)

    def _require_auth(self, session_token: Optional[str]) -> None:
        """Enforce active authentication or raise PermissionError."""
        if not self.validate_session(session_token):
            raise PermissionError(
                "Unauthorized access: Invalid, expired, or missing session token."
            )

    def sign_query(
        self,
        q: ScrubbedQuery,
        session_token: Optional[str] = None,
        ts_override: Optional[float] = None,
    ) -> tuple[str, float, str]:
        """Sign a ScrubbedQuery using node's private Ed25519 key (requires active session)."""
        self._require_auth(session_token)
        ts = ts_override if ts_override is not None else time.time()
        nonce = secrets.token_hex(16)
        sig = sign_query_payload(self.hospital, q.canonical_json(), ts, nonce)
        return (sig, ts, nonce)

    def handle_query(
        self,
        q: Any,
        signature: Optional[str] = None,
        ts: Optional[float] = None,
        nonce: Optional[str] = None,
    ) -> dict[str, Any]:
        """Serve peer clinical cohort query verifying Ed25519 signature, timestamp, and nonce (PEER-ONLY)."""
        if not isinstance(q, ScrubbedQuery):
            raise ValueError(
                f"Query must be an instance of ScrubbedQuery, got {type(q).__name__}"
            )

        # Reject self on peer path
        if q.requester == self.hospital:
            raise PermissionError(
                "Self-requester rejected on peer path; use local_cohort() with session token."
            )

        # Verify signature, timestamp, and replay protection
        if not signature or ts is None or not nonce:
            raise PermissionError(
                "Unauthorized peer query: Missing signature, timestamp, or nonce."
            )

        valid, err = verify_peer_query(
            requester=q.requester,
            canonical_json_str=q.canonical_json(),
            signature_hex=signature,
            ts=ts,
            nonce=nonce,
            local_hospital=self.hospital,
        )
        if not valid:
            raise PermissionError(f"Peer query rejected: {err}")

        q_hash = q.canonical_hash()

        # Check peer query budget
        from src.node.db import check_and_log_query_budget

        allowed, _ = check_and_log_query_budget(
            self.hospital, q.requester, q_hash
        )
        if not allowed:
            log_audit(
                self.hospital,
                "query_budget_exceeded",
                {
                    "query_hash": q_hash,
                    "requester": q.requester,
                },
            )
            return {
                "hospital": self.hospital,
                "query_hash": q_hash,
                "eligible": False,
                "matching_cases": None,
                "avg_similarity": None,
                "improved_rate": None,
                "outcome_lcb": None,
                "rate_band": None,
                "rate_rounded": None,
                "outcomes": None,
                "recovery_days": None,
                "treatments": [],
                "treatment_changes": {"count": 0, "reasons": {}},
                "headline": "Query budget exceeded",
            }

        cards = query_cards(self.hospital)
        summary = group_summary(
            cards, q, hospital=self.hospital, requester_is_self=False
        )

        # Audit peer queries served
        n_cases = summary.get("matching_cases")
        if n_cases is None:
            bucket = "<5"
        elif isinstance(n_cases, str):
            bucket = "5-10"
        else:
            bucket = "5-10" if n_cases <= 10 else ">10"

        log_audit(
            self.hospital,
            "peer_query_served",
            {
                "query_hash": q.canonical_hash(),
                "requester": q.requester,
                "eligible": summary.get("eligible", False),
                "matching_bucket": bucket,
            },
        )
        return summary

    def local_cohort(
        self,
        q: ScrubbedQuery,
        session_token: Optional[str] = None,
    ) -> dict[str, Any]:
        """Serve internal local cohort query without peer disclosure suppression (requires session)."""
        self._require_auth(session_token)
        cards = query_cards(self.hospital)
        return group_summary(
            cards, q, hospital=self.hospital, requester_is_self=True
        )

    def save_patient(
        self,
        record: dict[str, Any],
        uploads: Optional[Any] = None,
        session_token: Optional[str] = None,
    ) -> dict[str, Any]:
        """Process and persist patient submission under local node authority."""
        self._require_auth(session_token)
        record["hospital"] = self.hospital
        upload_tuples = None
        if isinstance(uploads, dict):
            upload_tuples = list(uploads.items())
        elif isinstance(uploads, list):
            upload_tuples = uploads
        res = run_submit(record, uploaded_files=upload_tuples)
        res["patient_id"] = res["card"]["patient_id"]
        res["agent_steps"] = res["trace_steps"]
        return res

    def count_cases(self, session_token: Optional[str] = None) -> int:
        """Return total count of cases stored in this node (requires session)."""
        self._require_auth(session_token)
        return self.stats(session_token=session_token)["total_cases"]

    def list_cases(
        self,
        session_token: Optional[str] = None,
        department: Optional[str] = None,
    ) -> list[str]:
        """List patient IDs in hospital storage across all departments or within a department."""
        self._require_auth(session_token)
        return list_patients(self.hospital, department=department)

    def get_record(
        self,
        session_token: Optional[str] = None,
        department_or_pid: Optional[str] = None,
        patient_id: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """Retrieve local raw patient record (restricted to authenticated hospital session)."""
        self._require_auth(session_token)
        p_id = patient_id if patient_id is not None else department_or_pid
        if not p_id:
            return None
        return load_record(self.hospital, p_id)

    def get_summary(
        self,
        patient_id: str,
        session_token: Optional[str] = None,
        department_or_pid: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """Retrieve de-identified GEO summary for a patient (requires session)."""
        self._require_auth(session_token)
        p_id = patient_id if patient_id else department_or_pid
        if not p_id:
            return None
        return load_summary(self.hospital, p_id)

    def delete_patient(
        self,
        *args: Any,
        patient_id: Optional[str] = None,
        session_token: Optional[str] = None,
        department: Optional[str] = None,
        **kwargs: Any,
    ) -> bool:
        """Delete patient case and all associated records from disk and SQLite."""
        token = session_token
        target_pid = patient_id

        if len(args) == 1:
            if target_pid is not None:
                token = args[0]
            else:
                target_pid = args[0]
        elif len(args) == 2:
            token = args[0]
            target_pid = args[1]
        elif len(args) >= 3:
            token = args[0]
            target_pid = args[2]

        self._require_auth(token)
        if not target_pid:
            return False
        return storage_delete_patient(self.hospital, target_pid)

    def stats(self, session_token: Optional[str] = None) -> dict[str, int]:
        """Return counts of total, shared, and blocked cases (requires session)."""
        self._require_auth(session_token)
        cards = query_cards(self.hospital)
        total = len(cards)
        shared = sum(1 for c in cards if c.get("share_status") == "shared")
        blocked = total - shared
        return {
            "total_cases": total,
            "shared_cases": shared,
            "blocked_cases": blocked,
        }

    def card_rows(self, session_token: Optional[str] = None) -> list[dict[str, Any]]:
        """Return all local patient card rows (requires session)."""
        self._require_auth(session_token)
        return query_cards(self.hospital)

    def next_patient_id(self, department: str, session_token: Optional[str] = None) -> str:
        """Generate next monotonic patient identifier for given department (requires session)."""
        self._require_auth(session_token)
        return storage_next_patient_id(self.hospital, department)

    def analytics(self, session_token: Optional[str] = None) -> dict[str, Any]:
        """Retrieve treatment effectiveness, trends, alerts, and model reports."""
        self._require_auth(session_token)
        from src.node.analytics.effectiveness import treatment_effectiveness
        from src.node.analytics.recovery import get_models_dir as recovery_models_dir
        from src.node.analytics.risk import get_models_dir as risk_models_dir
        from src.node.analytics.trends import outbreak_alerts, weekly_counts

        cards = query_cards(self.hospital)
        eff = treatment_effectiveness(cards)
        w_counts = weekly_counts(cards)
        alerts = outbreak_alerts(cards)

        risk_report = None
        risk_rep_path = risk_models_dir(self.hospital) / "risk_report.json"
        if risk_rep_path.exists():
            import json

            with open(risk_rep_path, "r", encoding="utf-8") as f:
                risk_report = json.load(f)

        recovery_report = None
        rec_rep_path = recovery_models_dir(self.hospital) / "recovery_report.json"
        if rec_rep_path.exists():
            import json

            with open(rec_rep_path, "r", encoding="utf-8") as f:
                recovery_report = json.load(f)

        return {
            "effectiveness": eff,
            "weekly_counts": w_counts,
            "alerts": alerts,
            "risk_report": risk_report,
            "recovery_report": recovery_report,
        }

    def retrain(self, session_token: Optional[str] = None) -> dict[str, Any]:
        """Retrain admission risk and recovery models on hospital's stored cases."""
        self._require_auth(session_token)
        from src.node.analytics.recovery import train_recovery
        from src.node.analytics.risk import train_risk

        cards = query_cards(self.hospital)
        r_res = train_risk(cards, self.hospital)
        rec_res = train_recovery(cards, self.hospital)
        return {"risk": r_res, "recovery": rec_res}

    def peer_preview(
        self,
        patient_id_or_query: Any,
        session_token: Optional[str] = None,
    ) -> dict[str, Any]:
        """Preview the privacy-preserving GroupSummary a peer hospital would receive for this profile."""
        self._require_auth(session_token)
        cards = query_cards(self.hospital)

        if isinstance(patient_id_or_query, ScrubbedQuery):
            q = patient_id_or_query
        else:
            match = next((c for c in cards if c.get("patient_id") == str(patient_id_or_query)), None)
            if not match:
                return {"error": "Case not found"}

            comorbs = [
                c.strip()
                for c in str(match.get("comorbidities_csv", "")).split(",")
                if c.strip()
            ]
            peer = next(
                (h for h in config.HOSPITALS if h != self.hospital),
                config.HOSPITALS[0],
            )
            q = ScrubbedQuery(
                diagnosis=match.get("primary_diagnosis", "Chronic Stable Angina"),
                comorbidities=comorbs,
                age_mid=match.get("age_mid"),
                requester=peer,
            )
        return group_summary(cards, q, hospital=self.hospital, requester_is_self=False)


def get_node(hospital: str) -> HospitalNode:
    """Return a fresh hospital node instance operating directly on SQLite and disk."""
    return HospitalNode(hospital)
