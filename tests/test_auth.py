from datetime import datetime, timedelta, timezone
import pathlib
import pytest
import config
from src.node.auth import has_code, is_locked_out, set_code, verify
from src.node.db import get_connection, init_db


def test_auth_scrypt_verification(temp_data_dir: pathlib.Path) -> None:
    """Verify hospital login code setting, scrypt hashing, and correct verification."""
    hospital = "Hospital A"
    assert has_code(hospital) is False

    # Setting short code fails
    with pytest.raises(ValueError):
        set_code(hospital, "short")

    # Set valid code
    success = set_code(hospital, "HospitalPass123")
    assert success is True
    assert has_code(hospital) is True

    # Correct code verifies
    assert verify(hospital, "HospitalPass123") is True

    # Wrong code fails
    assert verify(hospital, "WrongPassword") is False


def test_auth_lockout_and_recovery(
    temp_data_dir: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify 5 failed attempts trigger lockout and lockout clears after the window."""
    hospital = "Hospital B"
    set_code(hospital, "SecretCode99")

    base_time = datetime(2026, 3, 15, 12, 0, 0, tzinfo=timezone.utc)

    # 4 failed attempts: not yet locked out
    for i in range(4):
        monkeypatch.setattr(
            "src.node.auth.datetime",
            type(
                "MockDatetime",
                (datetime,),
                {
                    "now": classmethod(
                        lambda cls, tz=None: base_time + timedelta(seconds=i * 2)
                    )
                },
            ),
        )
        assert verify(hospital, "WrongAttempt") is False
        locked, _ = is_locked_out(hospital)
        assert locked is False

    # 5th failed attempt triggers lockout
    fail_time_5 = base_time + timedelta(seconds=8)
    monkeypatch.setattr(
        "src.node.auth.datetime",
        type(
            "MockDatetime",
            (datetime,),
            {"now": classmethod(lambda cls, tz=None: fail_time_5)},
        ),
    )
    assert verify(hospital, "WrongAttempt") is False

    locked, rem = is_locked_out(hospital)
    assert locked is True
    assert rem > 0

    # Even with correct password, login is blocked during lockout
    assert verify(hospital, "SecretCode99") is False

    # R3 Task 2: Lockout duration changed to 15 minutes (config.LOGIN_LOCKOUT_S = 900s)
    recovery_time = fail_time_5 + timedelta(seconds=config.LOGIN_LOCKOUT_S + 5)
    monkeypatch.setattr(
        "src.node.auth.datetime",
        type(
            "MockDatetime",
            (datetime,),
            {"now": classmethod(lambda cls, tz=None: recovery_time)},
        ),
    )
    locked_after, _ = is_locked_out(hospital)
    assert locked_after is False

    # Login succeeds after lockout window expires
    assert verify(hospital, "SecretCode99") is True


def test_no_plaintext_passwords_in_db_or_logs(
    temp_data_dir: pathlib.Path,
) -> None:
    """Verify plaintext passwords are never stored in the database or audit logs."""
    hospital = "Hospital C"
    secret_code = "SuperSensitiveCode2026"
    set_code(hospital, secret_code)
    verify(hospital, secret_code)
    verify(hospital, "WrongBadCode")

    conn = get_connection(hospital)
    try:
        # Check auth table
        auth_row = conn.execute("SELECT salt, hash FROM auth WHERE id = 1").fetchone()
        assert secret_code.encode("utf-8") != auth_row["salt"]
        assert secret_code.encode("utf-8") != auth_row["hash"]

        # Check audit table
        audit_rows = conn.execute("SELECT event, detail_json FROM audit").fetchall()
        for r in audit_rows:
            assert secret_code not in r["detail_json"]
            assert "WrongBadCode" not in r["detail_json"]
    finally:
        conn.close()
