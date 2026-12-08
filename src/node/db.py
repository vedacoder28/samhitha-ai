from datetime import datetime, timedelta, timezone
import json
import pathlib
import sqlite3
from typing import Any, Optional
import config


def get_hospital_dir(hospital: str) -> pathlib.Path:
    """Return local filesystem directory path for a hospital node."""
    slug = config.HOSPITAL_SLUG(hospital)
    h_dir = config.DATA_DIR / "hospitals" / slug
    h_dir.mkdir(parents=True, exist_ok=True)
    return h_dir


def get_db_path(hospital: str) -> pathlib.Path:
    """Return SQLite database path for a hospital node."""
    return get_hospital_dir(hospital) / "hospital.db"


def get_connection(hospital: str) -> sqlite3.Connection:
    """Open a SQLite database connection with WAL mode and row factory."""
    db_path = get_db_path(hospital)
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db(hospital: str) -> None:
    """Initialize database tables and run guarded migrations for a hospital node."""
    conn = get_connection(hospital)
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS auth (
                    id INTEGER PRIMARY KEY CHECK(id = 1),
                    salt BLOB NOT NULL,
                    hash BLOB NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_attempts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    success INTEGER NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cards (
                    patient_id TEXT PRIMARY KEY,
                    department TEXT NOT NULL,
                    age_bracket TEXT NOT NULL,
                    age_mid INTEGER,
                    gender TEXT,
                    primary_diagnosis TEXT NOT NULL,
                    comorbidities_csv TEXT,
                    dx_concept TEXT,
                    comorbidity_concepts_csv TEXT,
                    egfr_band TEXT,
                    egfr REAL,
                    creatinine REAL,
                    glucose REAL,
                    bp_systolic REAL,
                    timeline_days INTEGER,
                    n_interventions INTEGER,
                    status TEXT NOT NULL,
                    effective_drugs_csv TEXT,
                    contraindicated_drugs_csv TEXT,
                    days_to_recovery INTEGER,
                    admitted_30d INTEGER,
                    treatment_changed INTEGER,
                    change_reason TEXT,
                    visit_week TEXT NOT NULL,
                    share_status TEXT NOT NULL,
                    summary_version INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS predictions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    patient_id TEXT NOT NULL,
                    model_version TEXT,
                    kind TEXT NOT NULL,
                    method TEXT NOT NULL,
                    band TEXT NOT NULL,
                    prob REAL,
                    value REAL,
                    reasons_json TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    event TEXT NOT NULL,
                    detail_json TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    last_active REAL NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS peer_query_log (
                    ts TEXT NOT NULL,
                    requester TEXT NOT NULL,
                    query_hash TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_peer_query_log_req_ts
                ON peer_query_log(requester, ts);
                """
            )

            # Guarded migration for cards schema
            cur = conn.execute("PRAGMA table_info(cards);")
            cols = {row["name"] for row in cur.fetchall()}
            if "dx_concept" not in cols:
                conn.execute("ALTER TABLE cards ADD COLUMN dx_concept TEXT;")
            if "comorbidity_concepts_csv" not in cols:
                conn.execute("ALTER TABLE cards ADD COLUMN comorbidity_concepts_csv TEXT;")

            # Backfill legacy rows where dx_concept IS NULL
            cur = conn.execute(
                "SELECT patient_id, primary_diagnosis, comorbidities_csv FROM cards WHERE dx_concept IS NULL;"
            )
            legacy_rows = cur.fetchall()
            if legacy_rows:
                from src.node.dx_vocab import normalize

                for r in legacy_rows:
                    pid = r["patient_id"]
                    p_dx = r["primary_diagnosis"]
                    c_csv = r["comorbidities_csv"] or ""

                    concept = normalize(p_dx) if p_dx else None
                    dx_concept_val = concept.id if concept else None

                    comorb_ids: list[str] = []
                    if c_csv:
                        for item in c_csv.split(","):
                            cleaned_item = item.strip()
                            if cleaned_item:
                                cc = normalize(cleaned_item)
                                if cc and cc.id not in comorb_ids:
                                    comorb_ids.append(cc.id)
                                elif not cc:
                                    comorb_ids.append(cleaned_item.lower())

                    comorb_csv_val = ", ".join(comorb_ids)
                    conn.execute(
                        "UPDATE cards SET dx_concept = ?, comorbidity_concepts_csv = ? WHERE patient_id = ?;",
                        (dx_concept_val, comorb_csv_val, pid),
                    )
    finally:
        conn.close()


def check_and_log_query_budget(
    hospital: str, requester: str, query_hash: str
) -> tuple[bool, bool]:
    """Check hourly query budget for requester and log query hash if within budget."""
    init_db(hospital)
    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(seconds=3600)).isoformat()
    conn = get_connection(hospital)
    try:
        cur = conn.execute(
            "SELECT 1 FROM peer_query_log WHERE requester = ? AND query_hash = ? AND ts >= ? LIMIT 1;",
            (requester, query_hash, cutoff),
        )
        if cur.fetchone():
            return (True, True)

        cur = conn.execute(
            "SELECT COUNT(DISTINCT query_hash) FROM peer_query_log WHERE requester = ? AND ts >= ?;",
            (requester, cutoff),
        )
        distinct_count = cur.fetchone()[0]
        if distinct_count >= config.QUERY_BUDGET_PER_HOUR:
            return (False, False)

        with conn:
            conn.execute(
                "INSERT INTO peer_query_log (ts, requester, query_hash) VALUES (?, ?, ?);",
                (now.isoformat(), requester, query_hash),
            )
        return (True, False)
    finally:
        conn.close()


def upsert_card(hospital: str, card: dict[str, Any]) -> None:
    """Insert or update a de-identified patient card row requiring dx_concept fields."""
    if "dx_concept" not in card:
        raise ValueError("upsert_card requires 'dx_concept' key in card dict (None allowed only for unmapped diagnoses)")
    if "comorbidity_concepts_csv" not in card:
        raise ValueError("upsert_card requires 'comorbidity_concepts_csv' key in card dict")
    if "status" not in card or card["status"] is None:
        raise ValueError("upsert_card requires 'status' key in card dict")
    if "visit_week" not in card or not card["visit_week"]:
        raise ValueError("upsert_card requires 'visit_week' key in card dict")
    if "admitted_30d" not in card:
        raise ValueError("upsert_card requires 'admitted_30d' key in card dict (None allowed for unknown)")

    init_db(hospital)
    conn = get_connection(hospital)
    now = datetime.now(timezone.utc).isoformat()
    try:
        with conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO cards (
                    patient_id, department, age_bracket, age_mid, gender,
                    primary_diagnosis, comorbidities_csv, dx_concept, comorbidity_concepts_csv,
                    egfr_band, egfr, creatinine, glucose, bp_systolic, timeline_days, n_interventions,
                    status, effective_drugs_csv, contraindicated_drugs_csv,
                    days_to_recovery, admitted_30d, treatment_changed, change_reason,
                    visit_week, share_status, summary_version, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?
                )
                """,
                (
                    card["patient_id"],
                    card.get("department", "General"),
                    card.get("age_bracket", "Unknown"),
                    card.get("age_mid"),
                    card.get("gender"),
                    card.get("primary_diagnosis", "General"),
                    card.get("comorbidities_csv", ""),
                    card.get("dx_concept"),
                    card.get("comorbidity_concepts_csv", ""),
                    card.get("egfr_band"),
                    card.get("egfr"),
                    card.get("creatinine"),
                    card.get("glucose"),
                    card.get("bp_systolic"),
                    card.get("timeline_days", 0),
                    card.get("n_interventions", 0),
                    card["status"],
                    card.get("effective_drugs_csv", ""),
                    card.get("contraindicated_drugs_csv", ""),
                    card.get("days_to_recovery"),
                    card.get("admitted_30d"),
                    card.get("treatment_changed", 0),
                    card.get("change_reason"),
                    card["visit_week"],
                    card.get("share_status", "blocked"),
                    card.get("summary_version", 1),
                    now,
                ),
            )
    finally:
        conn.close()


def query_cards(
    hospital: str, where_clause: str = "", params: tuple[Any, ...] = ()
) -> list[dict[str, Any]]:
    """Retrieve cards matching query conditions as a list of dictionaries."""
    init_db(hospital)
    conn = get_connection(hospital)
    sql = "SELECT * FROM cards"
    if where_clause.strip():
        sql += f" WHERE {where_clause}"
    try:
        cursor = conn.execute(sql, params)
        rows = cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def delete_card(hospital: str, patient_id: str) -> None:
    """Delete a patient card row from the hospital database."""
    init_db(hospital)
    conn = get_connection(hospital)
    try:
        with conn:
            conn.execute("DELETE FROM cards WHERE patient_id = ?", (patient_id,))
    finally:
        conn.close()


def save_prediction(hospital: str, pred: dict[str, Any]) -> None:
    """Record an admission or recovery prediction."""
    init_db(hospital)
    conn = get_connection(hospital)
    reasons_json = json.dumps(pred.get("reasons", []))
    now = datetime.now(timezone.utc).isoformat()
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO predictions (
                    patient_id, model_version, kind, method, band, prob, value, reasons_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pred.get("patient_id"),
                    pred.get("model_version", "1.0"),
                    pred.get("kind"),
                    pred.get("method"),
                    pred.get("band"),
                    pred.get("prob"),
                    pred.get("value"),
                    reasons_json,
                    now,
                ),
            )
    finally:
        conn.close()


def log_audit(hospital: str, event: str, detail: dict[str, Any]) -> None:
    """Append an event to the local audit trail with counts and IDs only."""
    init_db(hospital)
    conn = get_connection(hospital)
    now = datetime.now(timezone.utc).isoformat()
    sanitized_detail = {
        k: v
        for k, v in detail.items()
        if k not in {"name", "full_name", "notes", "summary", "query_text"}
    }
    try:
        with conn:
            conn.execute(
                "INSERT INTO audit (ts, event, detail_json) VALUES (?, ?, ?)",
                (now, event, json.dumps(sanitized_detail)),
            )
    finally:
        conn.close()


def create_session(hospital: str, token: str) -> None:
    """Store an active session token in the hospital database."""
    init_db(hospital)
    now_ts = datetime.now(timezone.utc).timestamp()
    conn = get_connection(hospital)
    try:
        with conn:
            conn.execute(
                "INSERT OR REPLACE INTO sessions (token, created_at, last_active) VALUES (?, ?, ?)",
                (token, now_ts, now_ts),
            )
    finally:
        conn.close()


def validate_session_db(
    hospital: str,
    token: str,
    idle_timeout_s: Optional[float] = None,
    abs_timeout_s: Optional[float] = None,
) -> bool:
    """Validate, auto-purge expired sessions, and update last_active timestamp in SQLite."""
    if not token:
        return False
    init_db(hospital)
    now_ts = datetime.now(timezone.utc).timestamp()
    idle_limit = (
        idle_timeout_s
        if idle_timeout_s is not None
        else float(config.SESSION_IDLE_MIN * 60)
    )
    abs_limit = (
        abs_timeout_s
        if abs_timeout_s is not None
        else float(config.SESSION_ABSOLUTE_MAX_H * 3600)
    )

    conn = get_connection(hospital)
    try:
        # Auto-purge all expired tokens from SQLite
        with conn:
            conn.execute(
                """
                DELETE FROM sessions
                WHERE (? - last_active > ?) OR (? - created_at > ?);
                """,
                (now_ts, idle_limit, now_ts, abs_limit),
            )

        cur = conn.execute(
            "SELECT created_at, last_active FROM sessions WHERE token = ?", (token,)
        )
        row = cur.fetchone()
        if not row:
            return False

        with conn:
            conn.execute(
                "UPDATE sessions SET last_active = ? WHERE token = ?",
                (now_ts, token),
            )
        return True
    except Exception:
        return False
    finally:
        conn.close()


def delete_session(hospital: str, token: str) -> None:
    """Remove a session token from the hospital database."""
    init_db(hospital)
    conn = get_connection(hospital)
    try:
        with conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    finally:
        conn.close()
