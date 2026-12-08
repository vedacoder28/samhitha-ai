from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional


@dataclass
class Turn:
    """Recorded single interaction turn in the consultation conversation thread."""

    id: str
    role: str  # "user" or "assistant"
    intent: str
    status: str  # "ok", "public_only", "no_response", "refused"
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    user_query: str = ""
    reply_text: str = ""
    sources: list[dict[str, Any]] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    charts: dict[str, Any] = field(default_factory=dict)
    xai: Optional[dict[str, Any]] = None
    board: Optional[dict[str, Any]] = None
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    streamed: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Convert Turn instance to dictionary."""
        return asdict(self)


@dataclass
class ConversationState:
    """In-memory session consultation state holding conversation turns and active patient profile."""

    messages: list[dict[str, Any]] = field(default_factory=list)
    profile: dict[str, Any] = field(
        default_factory=lambda: {
            "diagnosis": "",
            "comorbidities": [],
            "age": None,
            "age_mid": None,
            "gender": None,
            "egfr": None,
            "department": None,
        }
    )
    turns: list[Turn] = field(default_factory=list)
    last_consultation_turn_id: Optional[str] = None

    def reset(self) -> None:
        """Clear conversation messages, profile, and turns."""
        self.messages.clear()
        self.profile = {
            "diagnosis": "",
            "comorbidities": [],
            "age": None,
            "age_mid": None,
            "gender": None,
            "egfr": None,
            "department": None,
        }
        self.turns.clear()
        self.last_consultation_turn_id = None
