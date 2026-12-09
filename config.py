import os
import pathlib
from typing import Callable
from dotenv import load_dotenv

load_dotenv()

# LLM Configuration
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "").strip()
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", os.getenv("GOOGLE_API_KEY", "")).strip()
FORCE_MOCK: str = os.getenv("FORCE_MOCK", "").strip()
LLM_PROVIDER: str = os.getenv(
    "LLM_PROVIDER",
    "gemini" if (GEMINI_API_KEY and not OPENAI_API_KEY) else ("openai" if OPENAI_API_KEY else "mock"),
).strip().lower()
LLM_MODEL: str = os.getenv(
    "LLM_MODEL",
    "gemini-3.5-flash-lite" if LLM_PROVIDER == "gemini" else "gpt-4o-mini",
).strip()
USE_MOCK_LLM: bool = bool(
    FORCE_MOCK == "1" or (not OPENAI_API_KEY and not GEMINI_API_KEY and LLM_PROVIDER != "ollama")
)

# Hospital Network Configuration
HOSPITALS: list[str] = [
    "Siddaganga Multispeciality Hospital",
    "MS Ramaiah Hospital",
    "BGS Multispeciality Hospital",
]


def HOSPITAL_SLUG(name: str) -> str:
    """Return filesystem slug for a hospital name."""
    return name.lower().replace(" ", "_").replace("-", "_")


def get_hospital_slug(name: str) -> str:
    """Convenience alias to return filesystem slug for a hospital name."""
    return HOSPITAL_SLUG(name)


HOSPITAL_PREFIX: dict[str, str] = {
    "Siddaganga Multispeciality Hospital": "SMH",
    "MS Ramaiah Hospital": "MSR",
    "BGS Multispeciality Hospital": "BGS",
    "Hospital A": "HA",
    "Hospital B": "HB",
    "Hospital C": "HC",
}

# Departments
DEPARTMENTS: list[str] = [
    "Cardiology",
    "Nephrology",
    "Neurology",
    "Oncology",
    "Dermatology",
]

DEPT_CODE: dict[str, str] = {
    "Cardiology": "CAR",
    "Nephrology": "NEP",
    "Neurology": "NEU",
    "Oncology": "ONC",
    "Dermatology": "DER",
    "Endocrinology": "END",
}

# Clinical Status & Change Reasons
STATUS_OPTIONS: list[str] = [
    "Improved",
    "Stable",
    "Unresponsive",
    "Adverse Reaction",
]

POSITIVE_STATUSES: list[str] = ["Improved"]

CHANGE_REASONS: list[str] = [
    "Inadequate response",
    "Adverse reaction",
    "Contraindication",
    "Cost or availability",
    "Other",
]

# Ranking & Similarity Weights
W_SIM: float = 0.45
W_OUT: float = 0.40
W_VOL: float = 0.15

W_DX: float = 0.5
W_COM: float = 0.3
W_AGE: float = 0.2

COHORT_JACCARD_W: float = 0.7
COHORT_AGE_W: float = 0.3
TOP_N_SIM: int = 5
VOLUME_CAP: int = 10
MATCH_SIM_THRESHOLD: float = 0.55
DEMO_MODE: bool = os.getenv("DEMO_MODE", "0").lower() in ("1", "true", "yes")
_env_k = os.getenv("K_MIN_SHARE")
if DEMO_MODE:
    K_MIN_SHARE: int = max(2, int(_env_k)) if _env_k is not None else 2
else:
    K_MIN_SHARE: int = 5
TOP_PEERS: int = 2
CELL_MIN: int = 3
RATE_NUMERIC_MIN_N: int = 10
LOW_SAMPLE_N: int = 5
QUERY_BUDGET_PER_HOUR: int = 30
QUERY_MAX_AGE_S: int = 60

# Privacy & Security
REQUIRE_NER: bool = True
LOGIN_MIN_LEN: int = 8
LOGIN_MAX_ATTEMPTS: int = 5
LOGIN_LOCKOUT_S: int = 180
LOGIN_WINDOW_MIN: int = 15
SESSION_IDLE_MIN: int = 30
SESSION_ABSOLUTE_MAX_H: int = 12

# Predictive Modeling Thresholds
MIN_TRAIN_RISK: int = 50
MIN_PER_CLASS: int = 10
MIN_AUC: float = 0.60
MIN_TRAIN_RECOVERY: int = 30
RISK_BANDS: dict[str, tuple[float, float]] = {
    "Low": (0.0, 0.30),
    "Medium": (0.30, 0.60),
    "High": (0.60, 1.01),
}

# Embeddings
EMBEDDING_BACKEND: str = "chroma_default"
EMBED_DIM: int = 384

# Public Knowledge & Retrieval
PUBMED_RETMAX: int = 5
PUBMED_CACHE_TTL_DAYS: int = 7
NCBI_EMAIL: str = os.getenv("NCBI_EMAIL", "").strip()
NCBI_API_KEY: str = os.getenv("NCBI_API_KEY", "").strip()
PUBMED_MIN_INTERVAL_S: float = 0.11 if NCBI_API_KEY else 0.34
HTTP_TIMEOUT_S: int = 15

# Note: The author must verify the URL and default branch against the abachaa/MedQuAD repository.
MEDQUAD_ZIP_URL: str = (
    "https://github.com/abachaa/MedQuAD/archive/refs/heads/master.zip"
)
MEDQUAD_LOCAL_PATH: str = os.getenv("MEDQUAD_LOCAL_PATH", "").strip()
MEDQUAD_MAX_DISTANCE: float = 0.55

# Chat & Epidemic Surveillance
CHAT_HISTORY_TURNS: int = 6
OUTBREAK_MIN_WEEKS: int = 4
OUTBREAK_LOOKBACK_WEEKS: int = 8
OUTBREAK_SIGMA: float = 2.0
OUTBREAK_MIN_COUNT: int = 3

# Runtime Data Directory
DATA_DIR: pathlib.Path = pathlib.Path(
    os.getenv(
        "FED_AGENTGEO_DATA_DIR",
        str(pathlib.Path(__file__).resolve().parent / "data"),
    )
)
PUBLIC_STORAGE_DIR: pathlib.Path = DATA_DIR / "public"


def get_data_dir() -> pathlib.Path:
    """Return the active data directory."""
    return DATA_DIR
