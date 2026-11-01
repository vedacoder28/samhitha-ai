import json
import pathlib
import sqlite3
import time
from typing import Optional
from cryptography.hazmat.primitives.asymmetric import ed25519
import config
from src.node.storage import get_hospital_dir


def _get_db_path(hospital: str) -> pathlib.Path:
    """Return database path for a given hospital."""
    return get_hospital_dir(hospital) / "hospital.db"


def _init_crypto_tables(hospital: str) -> None:
    """Ensure identity and seen_nonces tables exist in node database."""
    db_path = _get_db_path(hospital)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS identity (
                hospital TEXT PRIMARY KEY,
                private_bytes_hex TEXT NOT NULL,
                public_bytes_hex TEXT NOT NULL,
                created_at REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS seen_nonces (
                nonce TEXT PRIMARY KEY,
                seen_at REAL NOT NULL
            )
            """
        )
        conn.commit()


def _get_registry_path() -> pathlib.Path:
    """Return filesystem path to shared federation public key registry."""
    reg_path = config.DATA_DIR / "federation_registry.json"
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    return reg_path


def load_federation_registry() -> dict[str, str]:
    """Load public key registry from data/federation_registry.json."""
    reg_path = _get_registry_path()
    if not reg_path.exists():
        return {}
    try:
        with open(reg_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def register_public_key(hospital: str, public_hex: str) -> None:
    """Publish a hospital node's Ed25519 public key to the shared federation registry."""
    reg_path = _get_registry_path()
    registry = load_federation_registry()
    registry[hospital] = public_hex
    with open(reg_path, "w", encoding="utf-8") as f:
        json.dump(registry, f, indent=2)


def get_or_create_node_keypair(hospital: str) -> tuple[ed25519.Ed25519PrivateKey, str]:
    """Retrieve or generate persistent Ed25519 keypair for a hospital node."""
    _init_crypto_tables(hospital)
    db_path = _get_db_path(hospital)

    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT private_bytes_hex, public_bytes_hex FROM identity WHERE hospital = ?",
            (hospital,),
        )
        row = cur.fetchone()
        if row:
            priv_hex, pub_hex = row[0], row[1]
            priv_key = ed25519.Ed25519PrivateKey.from_private_bytes(bytes.fromhex(priv_hex))
            # Ensure published in registry
            reg = load_federation_registry()
            if hospital not in reg:
                register_public_key(hospital, pub_hex)
            return (priv_key, pub_hex)

        # Generate fresh keypair
        priv_key = ed25519.Ed25519PrivateKey.generate()
        priv_bytes = priv_key.private_bytes_raw()
        pub_key = priv_key.public_key()
        pub_bytes = pub_key.public_bytes_raw()
        priv_hex = priv_bytes.hex()
        pub_hex = pub_bytes.hex()

        cur.execute(
            "INSERT OR REPLACE INTO identity (hospital, private_bytes_hex, public_bytes_hex, created_at) VALUES (?, ?, ?, ?)",
            (hospital, priv_hex, pub_hex, time.time()),
        )
        conn.commit()

    # Only pre-authorized federation members in config.HOSPITALS are published to the shared registry
    if hospital in config.HOSPITALS:
        register_public_key(hospital, pub_hex)
    return (priv_key, pub_hex)


def sign_query_payload(hospital: str, canonical_json_str: str, ts: float, nonce: str) -> str:
    """Sign canonical query payload using node's private Ed25519 key."""
    priv_key, _ = get_or_create_node_keypair(hospital)
    payload_bytes = f"{canonical_json_str}:{ts}:{nonce}".encode("utf-8")
    signature = priv_key.sign(payload_bytes)
    return signature.hex()


def verify_peer_query(
    requester: str,
    canonical_json_str: str,
    signature_hex: str,
    ts: float,
    nonce: str,
    local_hospital: str,
) -> tuple[bool, Optional[str]]:
    """Verify peer signature, timestamp expiry, nonce freshness, and requester identity."""
    # 0. A requester is valid only if it is in config.HOSPITALS
    if requester not in config.HOSPITALS:
        return (False, f"Requester '{requester}' is not a registered hospital in federation")

    # 1. Reject self on peer path
    if requester == local_hospital:
        return (False, "Self-requester rejected on peer path; use local_cohort() with session token.")

    # 2. Check timestamp expiry
    now = time.time()
    if abs(now - ts) > config.QUERY_MAX_AGE_S:
        return (False, f"Query timestamp expired (age {abs(now - ts):.1f}s > {config.QUERY_MAX_AGE_S}s)")

    # 3. Check nonce freshness (replay attack prevention)
    _init_crypto_tables(local_hospital)
    db_path = _get_db_path(local_hospital)
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM seen_nonces WHERE nonce = ?", (nonce,))
        if cur.fetchone():
            return (False, f"Replay attack detected: nonce '{nonce}' already seen")
        cur.execute("INSERT INTO seen_nonces (nonce, seen_at) VALUES (?, ?)", (nonce, now))
        conn.commit()

    # 4. Lookup requester public key from federation registry
    reg = load_federation_registry()
    pub_hex = reg.get(requester)
    if not pub_hex:
        return (False, f"Requester '{requester}' is not a registered hospital in federation")

    # 5. Cryptographic signature verification
    try:
        pub_bytes = bytes.fromhex(pub_hex)
        pub_key = ed25519.Ed25519PublicKey.from_public_bytes(pub_bytes)
        payload_bytes = f"{canonical_json_str}:{ts}:{nonce}".encode("utf-8")
        sig_bytes = bytes.fromhex(signature_hex)
        pub_key.verify(sig_bytes, payload_bytes)
        return (True, None)
    except Exception as exc:
        return (False, f"Invalid query signature: {exc}")
