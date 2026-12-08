from dataclasses import asdict, dataclass
import hashlib
import io
import json
import logging
import os
import pathlib
import re
from typing import Any, Callable, Optional
import xml.etree.ElementTree as ET
import zipfile
import chromadb
import requests
import config
from src.embeddings import get_embedding_backend_name, get_embedding_function

logger = logging.getLogger(__name__)


@dataclass
class MedquadDoc:
    """Medical Question Answering Dataset (MedQuAD) clinical QA item."""

    medquad_id: str
    focus: str
    question: str
    answer: str
    source_file: str
    url: str
    source_name: str = "NIH / NLM"
    qtype: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert MedquadDoc instance to dictionary."""
        return asdict(self)


def first_two_sentences(text: str) -> str:
    """Extract up to the first two sentences cut cleanly at a sentence boundary."""
    if not text:
        return ""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    if not sentences:
        return text.strip()
    return " ".join(sentences[:2])


def get_public_dir() -> pathlib.Path:
    """Return public data directory path."""
    p_dir = config.PUBLIC_STORAGE_DIR
    p_dir.mkdir(parents=True, exist_ok=True)
    return p_dir


def get_medquad_collection() -> Optional[chromadb.Collection]:
    """Return persistent ChromaDB collection for MedQuAD index."""
    try:
        chroma_dir = get_public_dir() / "chroma"
        chroma_dir.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(chroma_dir))

        embed_fn = get_embedding_function(config.EMBEDDING_BACKEND)
        backend_suffix = get_embedding_backend_name(embed_fn)
        collection_name = f"medquad_{backend_suffix}"

        return client.get_or_create_collection(
            name=collection_name,
            embedding_function=embed_fn,
            metadata={"hnsw:space": "cosine"},
        )
    except Exception as exc:
        logger.warning("Failed to access MedQuAD collection: %s", exc)
        return None


def parse_medquad_xml(xml_bytes: bytes, source_name: str) -> list[MedquadDoc]:
    """Parse a MedQuAD XML document extracting QA pairs while skipping empty answers."""
    docs: list[MedquadDoc] = []
    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        # Tolerantly ignore malformed XML files
        return docs

    focus_elem = root.find(".//Focus")
    focus = focus_elem.text.strip() if focus_elem is not None and focus_elem.text else "General Health"

    source_elem = root.find(".//Source")
    nih_source = source_elem.text.strip() if source_elem is not None and source_elem.text else "NIH / NLM"

    for idx, qa in enumerate(root.findall(".//QAPair")):
        q_elem = qa.find("Question")
        a_elem = qa.find("Answer")

        if q_elem is None or a_elem is None:
            continue

        q_text = "".join(q_elem.itertext()).strip()
        a_text = "".join(a_elem.itertext()).strip()

        # Strict rule: Skip pairs with empty answers
        if not q_text or not a_text:
            continue

        qtype = (
            q_elem.get("qtype")
            or q_elem.get("question-type")
            or qa.get("qtype")
            or qa.get("question-type")
            or ""
        ).strip()

        pid = (qa.get("pid") or str(idx)).strip()
        qid_seed = f"{source_name}_{pid}_{qtype}_{q_text}_{a_text}"
        mq_id = "MQ-" + hashlib.sha1(qid_seed.encode("utf-8")).hexdigest()[:12]

        docs.append(
            MedquadDoc(
                medquad_id=mq_id,
                focus=focus,
                question=q_text,
                answer=a_text,
                source_file=source_name,
                url=f"https://github.com/abachaa/MedQuAD#{mq_id}",
                source_name=nih_source,
                qtype=qtype,
            )
        )

    return docs


def index_medquad(
    progress_cb: Optional[Callable[[float, str], None]] = None
) -> int:
    """Index MedQuAD dataset into public Chroma vector collection in batches of 256."""
    status_file = get_public_dir() / "medquad_status.json"
    col = get_medquad_collection()

    # If already indexed, return current count (idempotent)
    if col.count() > 0 and status_file.exists():
        try:
            with open(status_file, "r", encoding="utf-8") as f:
                st = json.load(f)
            if st.get("status") == "indexed":
                return col.count()
        except Exception:
            pass

    extracted_items: list[MedquadDoc] = []

    # 1. Check local directory or zip if configured
    local_path_str = config.MEDQUAD_LOCAL_PATH
    if local_path_str and os.path.exists(local_path_str):
        p = pathlib.Path(local_path_str)
        if p.is_file() and p.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(p, "r") as z:
                    for name in z.namelist():
                        if name.lower().endswith(".xml"):
                            data = z.read(name)
                            extracted_items.extend(parse_medquad_xml(data, name))
            except Exception as exc:
                logger.warning("Failed to read local MedQuAD zip: %s", exc)
        elif p.is_dir():
            for xml_file in p.glob("**/*.xml"):
                try:
                    with open(xml_file, "rb") as f:
                        data = f.read()
                    extracted_items.extend(
                        parse_medquad_xml(data, str(xml_file.relative_to(p)))
                    )
                except Exception:
                    pass

    # 2. If nothing found locally, try downloading GitHub master zip
    if not extracted_items:
        if progress_cb:
            progress_cb(0.1, "Connecting to MedQuAD repository...")
        try:
            resp = requests.get(
                config.MEDQUAD_ZIP_URL, stream=True, timeout=config.HTTP_TIMEOUT_S
            )
            if resp.status_code == 200:
                zip_bytes = io.BytesIO(resp.content)
                with zipfile.ZipFile(zip_bytes, "r") as z:
                    for name in z.namelist():
                        if name.lower().endswith(".xml"):
                            data = z.read(name)
                            extracted_items.extend(parse_medquad_xml(data, name))
        except Exception as exc:
            logger.warning(
                "MedQuAD download failed: %s. Set MEDQUAD_LOCAL_PATH to index offline.",
                exc,
            )

    if not extracted_items:
        with open(status_file, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "status": "not_indexed",
                    "count": 0,
                    "message": "MedQuAD data not found. Set MEDQUAD_LOCAL_PATH to a valid folder or zip.",
                },
                f,
                indent=2,
            )
        return 0

    # Deduplicate by medquad_id so ChromaDB upsert never receives duplicate IDs in a batch
    unique_items: list[MedquadDoc] = []
    seen_ids: set[str] = set()
    for item in extracted_items:
        if item.medquad_id not in seen_ids:
            seen_ids.add(item.medquad_id)
            unique_items.append(item)

    # Index into Chroma in batches of 256
    batch_size = 256
    total = len(unique_items)
    for i in range(0, total, batch_size):
        batch = unique_items[i : i + batch_size]
        ids = [b.medquad_id for b in batch]
        docs = [f"Focus: {b.focus}\nQuestion: {b.question}\nAnswer: {b.answer}" for b in batch]
        metadatas = [
            {
                "medquad_id": b.medquad_id,
                "focus": b.focus,
                "question": b.question,
                "source_file": b.source_file,
                "url": b.url,
            }
            for b in batch
        ]
        col.upsert(ids=ids, documents=docs, metadatas=metadatas)
        if progress_cb:
            progress_cb(min(0.99, (i + len(batch)) / total), f"Indexed {i + len(batch)} of {total} QA pairs...")

    with open(status_file, "w", encoding="utf-8") as f:
        json.dump(
            {
                "status": "indexed",
                "count": col.count(),
                "indexed_at": config.HTTP_TIMEOUT_S,
            },
            f,
            indent=2,
        )

    return col.count()


def is_medquad_indexed() -> bool:
    """Check if the MedQuAD corpus has been indexed into Chroma."""
    try:
        status_file = get_public_dir() / "medquad_status.json"
        if status_file.exists():
            with open(status_file, "r", encoding="utf-8") as f:
                st = json.load(f)
            if st.get("status") == "indexed":
                return True
        col = get_medquad_collection()
        return col.count() > 0
    except Exception:
        return False


def count_medquad() -> int:
    """Return the total number of MedQuAD questions indexed."""
    try:
        col = get_medquad_collection()
        return col.count()
    except Exception:
        return 0


def download_and_index_medquad(
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> int:
    """Download and index MedQuAD corpus with optional progress callback."""
    return index_medquad(progress_cb=progress_callback)


def search_medquad(
    keywords: list[str], k: int = 5
) -> list[MedquadDoc]:
    """Search MedQuAD vector collection enforcing maximum distance and keyword relevance gates."""
    col = get_medquad_collection()
    if not col or col.count() == 0 or not keywords:
        return []

    query_str = " ".join(keywords)
    results = col.query(
        query_texts=[query_str],
        n_results=min(k, col.count()),
    )

    matches: list[MedquadDoc] = []
    if results and results["ids"] and len(results["ids"][0]) > 0:
        ids = results["ids"][0]
        distances = results["distances"][0] if results.get("distances") else []
        documents = results["documents"][0] if results.get("documents") else []
        metadatas = results["metadatas"][0] if results.get("metadatas") else []

        for i in range(len(ids)):
            dist = distances[i] if i < len(distances) else 1.0
            doc_text = documents[i] if i < len(documents) else ""
            meta = metadatas[i] if i < len(metadatas) else {}

            # Relevance Gate 1: Distance must be <= MEDQUAD_MAX_DISTANCE (0.55)
            if dist > config.MEDQUAD_MAX_DISTANCE:
                continue

            # Relevance Gate 2: >= 1 non-stopword keyword must appear in focus or question
            focus_val = str(meta.get("focus", "")).lower()
            q_val = str(meta.get("question", "")).lower()
            target_str = focus_val + " " + q_val

            has_keyword = any(
                k.lower() in target_str for k in keywords if len(k) >= 3
            )
            if not has_keyword:
                continue

            matches.append(
                MedquadDoc(
                    medquad_id=ids[i],
                    focus=meta.get("focus", ""),
                    question=meta.get("question", ""),
                    answer=doc_text.split("Answer:")[-1].strip() if "Answer:" in doc_text else doc_text,
                    source_file=meta.get("source_file", ""),
                    url=meta.get("url", ""),
                    source_name=meta.get("source_name", "NIH / NLM"),
                    qtype=meta.get("qtype", ""),
                )
            )

    # Prefer treatment-type questions
    matches.sort(
        key=lambda m: (
            "treatment" in (m.qtype or "").lower() or "treatment" in m.question.lower()
        ),
        reverse=True,
    )
    return matches[:2]
