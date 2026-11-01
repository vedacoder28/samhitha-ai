import hashlib
import json
import os
import pathlib
import tempfile
from typing import Any


def audit_scrubbed_spans(spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Transform collected PII spans into audited anonymized records using 8-character SHA256 hashes."""
    audited: list[dict[str, Any]] = []
    seen: set[tuple[str, int, int]] = set()

    for s in spans:
        entity_type = str(s.get("type", "UNKNOWN"))
        start_char = int(s.get("start", 0))
        end_char = int(s.get("end", 0))
        key = (entity_type, start_char, end_char)
        if key in seen:
            continue
        seen.add(key)

        raw_text = str(s.get("text", ""))
        span_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()[:8]
        rule_or_model = str(s.get("layer", "regex"))

        audited.append(
            {
                "entity_type": entity_type,
                "original_span_hash_sha256_8char": span_hash,
                "start_char": start_char,
                "end_char": end_char,
                "rule_or_model": rule_or_model,
            }
        )

    # Sort spans by character offset
    audited.sort(key=lambda x: (x["start_char"], x["end_char"]))
    return audited


def save_scrubbed_audit_log(p_dir: pathlib.Path, spans: list[dict[str, Any]]) -> None:
    """Save scrubbed_spans.json companion file containing only anonymized hashed span metadata."""
    audited_spans = audit_scrubbed_spans(spans)
    target_file = p_dir / "scrubbed_spans.json"
    p_dir.mkdir(parents=True, exist_ok=True)

    temp_fd, temp_path = tempfile.mkstemp(
        dir=str(p_dir), prefix="tmp_spans_"
    )
    try:
        with os.fdopen(temp_fd, "w", encoding="utf-8") as f:
            json.dump(audited_spans, f, indent=2)
        os.replace(temp_path, target_file)
    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise
