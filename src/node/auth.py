from datetime import datetime, timedelta, timezone
import getpass
import hashlib
import hmac
import os
import secrets
import sys
from typing import Optional
import config
from src.node.db import get_connection, init_db, log_audit


def _hash_code(code: str, salt: bytes) -> bytes:
    """Derive scrypt key from plaintext login code and 16-byte salt."""
    return hashlib.scrypt(
        code.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        maxmem=32 * 1024 * 1024,
        dklen=32,
    )


def has_code(hospital: str) -> bool:
    """Check if a hospital node has an existing configured login code."""
    init_db(hospital)
    conn = get_connection(hospital)
    try:
        cur = conn.execute("SELECT 1 FROM auth WHERE id = 1 LIMIT 1")
        return cur.fetchone() is not None
    finally:
        conn.close()


def set_code(
    hospital: str, code: str, current_code: Optional[str] = None
) -> bool:
    """Set or update the hospital login code, requiring current code if already set."""
    if len(code) < config.LOGIN_MIN_LEN:
        raise ValueError(
            f"Login code must be at least {config.LOGIN_MIN_LEN} characters."
        )

    init_db(hospital)
    if has_code(hospital):
        if not current_code or not verify(hospital, current_code):
            return False

    salt = secrets.token_bytes(16)
    hashed = _hash_code(code, salt)
    now = datetime.now(timezone.utc).isoformat()

    conn = get_connection(hospital)
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO auth (id, salt, hash, created_at)
                VALUES (1, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET salt = excluded.salt, hash = excluded.hash, created_at = excluded.created_at
                """,
                (salt, hashed, now),
            )
    finally:
        conn.close()

    log_audit(hospital, "code_updated", {"status": "success"})
    return True


def is_locked_out(hospital: str) -> tuple[bool, int]:
    """Check if hospital login is locked out due to 5+ failed attempts in the last 15 minutes."""
    init_db(hospital)
    now_dt = datetime.now(timezone.utc)
    window_start = (now_dt - timedelta(minutes=config.LOGIN_WINDOW_MIN)).isoformat()

    conn = get_connection(hospital)
    try:
        cur = conn.execute(
            "SELECT ts FROM auth_attempts WHERE success = 0 AND ts >= ? ORDER BY ts ASC",
            (window_start,),
        )
        rows = cur.fetchall()
        if len(rows) < config.LOGIN_MAX_ATTEMPTS:
            return (False, 0)

        # Locked out for LOGIN_LOCKOUT_S seconds from the most recent failed attempt
        latest_fail_ts = datetime.fromisoformat(rows[-1]["ts"])
        elapsed = (now_dt - latest_fail_ts).total_seconds()
        if elapsed < config.LOGIN_LOCKOUT_S:
            remaining = int(config.LOGIN_LOCKOUT_S - elapsed)
            return (True, max(1, remaining))

        return (False, 0)
    finally:
        conn.close()


def verify(hospital: str, code: str) -> bool:
    """Verify hospital login code using constant-time comparison and attempt rate limiting."""
    init_db(hospital)
    now_str = datetime.now(timezone.utc).isoformat()

    locked, _ = is_locked_out(hospital)
    if locked:
        conn = get_connection(hospital)
        try:
            with conn:
                conn.execute(
                    "INSERT INTO auth_attempts (ts, success) VALUES (?, 0)",
                    (now_str,),
                )
        finally:
            conn.close()

        log_audit(hospital, "login_locked", {"reason": "lockout"})
        return False

    conn = get_connection(hospital)
    try:
        cur = conn.execute("SELECT salt, hash FROM auth WHERE id = 1 LIMIT 1")
        row = cur.fetchone()
        if not row:
            return False

        stored_salt = row["salt"]
        stored_hash = row["hash"]
        candidate_hash = _hash_code(code, stored_salt)
        is_valid = hmac.compare_digest(candidate_hash, stored_hash)

        with conn:
            conn.execute(
                "INSERT INTO auth_attempts (ts, success) VALUES (?, ?)",
                (now_str, 1 if is_valid else 0),
            )
    finally:
        conn.close()

    log_audit(
        hospital,
        "login_ok" if is_valid else "login_fail",
        {"success": is_valid},
    )
    return is_valid


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "set-code":
        target_hospital = sys.argv[2]
        new_code = getpass.getpass(f"Enter new login code for {target_hospital}: ")
        confirm_code = getpass.getpass("Confirm login code: ")
        if new_code != confirm_code:
            print("Error: Codes do not match.")
            sys.exit(1)
        if len(new_code) < config.LOGIN_MIN_LEN:
            print(
                f"Error: Code must be at least {config.LOGIN_MIN_LEN} characters."
            )
            sys.exit(1)
        old_code = None
        if has_code(target_hospital):
            old_code = getpass.getpass(f"Enter current code for {target_hospital}: ")
        if set_code(target_hospital, new_code, old_code):
            print(f"Successfully configured login code for {target_hospital}.")
        else:
            print("Failed to set login code. Current code was incorrect.")
            sys.exit(1)
    else:
        print("Usage: python -m src.node.auth set-code '<Hospital Name>'")
