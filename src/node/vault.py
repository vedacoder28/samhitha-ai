import pathlib
from typing import Any, Optional
import chromadb
from chromadb.api.types import Documents, Embeddings
import config
from src.embeddings import get_embedding_backend_name, get_embedding_function
from src.node.db import get_hospital_dir


def get_chroma_client(hospital: str) -> chromadb.ClientAPI:
    """Return persistent ChromaDB client for a specific hospital node."""
    chroma_dir = get_hospital_dir(hospital) / "chroma"
    chroma_dir.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(chroma_dir))


def get_collection(hospital: str) -> chromadb.Collection:
    """Return hospital evidence vector collection configured with cosine space."""
    client = get_chroma_client(hospital)
    embed_fn = get_embedding_function(config.EMBEDDING_BACKEND)
    backend_suffix = get_embedding_backend_name(embed_fn)
    collection_name = f"evidence_{backend_suffix}"

    return client.get_or_create_collection(
        name=collection_name,
        embedding_function=embed_fn,
        metadata={"hnsw:space": "cosine"},
    )


def upsert_summary(
    hospital: str, patient_id: str, summary: dict[str, Any]
) -> None:
    """Index de-identified summary into vector vault if shared, or remove if blocked."""
    share_status = summary.get("share_status", "blocked")
    col = get_collection(hospital)

    if share_status != "shared":
        # Remove from index if previously indexed
        try:
            col.delete(ids=[patient_id])
        except Exception:
            pass
        return

    doc_text = summary.get("chunk_markdown") or summary.get("headline", "")
    metadata = {
        "patient_id": patient_id,
        "department": summary.get("department", ""),
        "version": int(summary.get("version", 1)),
        "share_status": "shared",
    }

    col.upsert(
        ids=[patient_id],
        documents=[doc_text],
        metadatas=[metadata],
    )


def delete(hospital: str, patient_id: str) -> None:
    """Remove a case summary from the hospital's vector vault."""
    try:
        col = get_collection(hospital)
        col.delete(ids=[patient_id])
    except Exception:
        pass


def search(
    hospital: str, query_text: str, k: int = config.TOP_N_SIM
) -> list[dict[str, Any]]:
    """Search hospital vector vault for semantically similar case summaries."""
    col = get_collection(hospital)
    if col.count() == 0 or not query_text.strip():
        return []

    n_results = min(k, col.count())
    results = col.query(query_texts=[query_text], n_results=n_results)

    matches: list[dict[str, Any]] = []
    if results and results["ids"] and len(results["ids"][0]) > 0:
        ids = results["ids"][0]
        distances = results["distances"][0] if results.get("distances") else []
        documents = results["documents"][0] if results.get("documents") else []
        metadatas = results["metadatas"][0] if results.get("metadatas") else []

        for i in range(len(ids)):
            matches.append(
                {
                    "patient_id": ids[i],
                    "distance": distances[i] if i < len(distances) else 1.0,
                    "document": documents[i] if i < len(documents) else "",
                    "metadata": metadatas[i] if i < len(metadatas) else {},
                }
            )

    return matches


def count(hospital: str) -> int:
    """Return total number of indexed cases in the vector vault."""
    col = get_collection(hospital)
    return col.count()


def reindex_from_disk(hospital: str) -> int:
    """Rebuild the vector index from stored summary.json files on disk."""
    from src.node.storage import list_patients, load_summary

    col = get_collection(hospital)
    # Clear existing entries
    all_patients = list_patients(hospital)
    if all_patients:
        try:
            col.delete(ids=all_patients)
        except Exception:
            pass

    indexed_count = 0
    h_dir = get_hospital_dir(hospital)
    depts_dir = h_dir / "departments"
    if not depts_dir.exists():
        return 0

    for d_entry in depts_dir.iterdir():
        if d_entry.is_dir():
            for p_entry in d_entry.iterdir():
                if p_entry.is_dir():
                    patient_id = p_entry.name
                    summary = load_summary(hospital, d_entry.name, patient_id)
                    if summary and summary.get("share_status") == "shared":
                        upsert_summary(hospital, patient_id, summary)
                        indexed_count += 1

    return indexed_count
