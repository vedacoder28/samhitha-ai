import io
import re
from typing import Any, Optional

BP_PATTERN = re.compile(
    r"\b(?:bp|blood pressure)?[:\s]*(\d{2,3})\s*/\s*(\d{2,3})\b",
    re.IGNORECASE,
)
CREATININE_PATTERN = re.compile(
    r"\b(?:serum\s+)?creatinine[:\s]*(\d+\.?\d*)\b",
    re.IGNORECASE,
)
EGFR_PATTERN = re.compile(
    r"\begfr[:\s]*(\d+\.?\d*)\b",
    re.IGNORECASE,
)
GLUCOSE_PATTERN = re.compile(
    r"\b(?:glucose|fbs|rbs|fasting\s+blood\s+sugar)[:\s]*(\d+\.?\d*)\b",
    re.IGNORECASE,
)


def extract_text(uploaded_file: Any) -> str:
    """Extract plain text from uploaded TXT, PDF, or image file objects."""
    if uploaded_file is None:
        return ""

    # Resolve filename and raw bytes
    filename = getattr(uploaded_file, "name", "")
    if hasattr(uploaded_file, "read"):
        content_bytes = uploaded_file.read()
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(0)
    elif isinstance(uploaded_file, bytes):
        content_bytes = uploaded_file
    elif isinstance(uploaded_file, str):
        try:
            with open(uploaded_file, "rb") as f:
                content_bytes = f.read()
            filename = uploaded_file
        except Exception:
            return ""
    else:
        return ""

    ext = filename.split(".")[-1].lower() if "." in filename else ""

    # TXT files
    if ext == "txt" or not ext:
        try:
            return content_bytes.decode("utf-8", errors="ignore")
        except Exception:
            return ""

    # PDF files
    if ext == "pdf":
        try:
            import pypdf

            reader = pypdf.PdfReader(io.BytesIO(content_bytes))
            pages_text = []
            for page in reader.pages:
                txt = page.extract_text()
                if txt:
                    pages_text.append(txt)
            return "\n\n".join(pages_text)
        except Exception:
            return ""

    # Image files (JPG, PNG)
    if ext in {"jpg", "jpeg", "png"}:
        try:
            from PIL import Image
            import pytesseract

            img = Image.open(io.BytesIO(content_bytes))
            return pytesseract.image_to_string(img)
        except Exception:
            return ""

    return ""


def parse_vitals(text: str) -> dict[str, Any]:
    """Extract vital signs and laboratory measurements using case-insensitive regex patterns."""
    vitals: dict[str, Any] = {}
    if not text:
        return vitals

    # Blood Pressure (systolic / diastolic)
    bp_match = BP_PATTERN.search(text)
    if bp_match:
        try:
            vitals["bp_systolic"] = int(bp_match.group(1))
            vitals["bp_diastolic"] = int(bp_match.group(2))
        except (ValueError, IndexError):
            pass

    # Serum Creatinine
    creat_match = CREATININE_PATTERN.search(text)
    if creat_match:
        try:
            vitals["creatinine"] = float(creat_match.group(1))
        except (ValueError, IndexError):
            pass

    # eGFR
    egfr_match = EGFR_PATTERN.search(text)
    if egfr_match:
        try:
            vitals["egfr"] = float(egfr_match.group(1))
        except (ValueError, IndexError):
            pass

    # Blood Glucose / FBS / RBS
    glu_match = GLUCOSE_PATTERN.search(text)
    if glu_match:
        try:
            vitals["glucose"] = float(glu_match.group(1))
        except (ValueError, IndexError):
            pass

    return vitals


def parse_report(file_obj_or_bytes: Any, filename: str = "") -> dict[str, Any]:
    """Parse extracted text and vital signs from an uploaded file or byte stream."""
    if isinstance(file_obj_or_bytes, bytes) and filename:
        class _NamedBytes:
            def __init__(self, data: bytes, name: str) -> None:
                self._data = data
                self.name = name

            def read(self) -> bytes:
                return self._data

        target = _NamedBytes(file_obj_or_bytes, filename)
    else:
        target = file_obj_or_bytes

    text = extract_text(target)
    vitals = parse_vitals(text)
    return {"text": text, "vitals": vitals}
