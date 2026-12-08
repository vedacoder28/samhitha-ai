from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
import pathlib
import re
import time
from typing import Any, Optional
import xml.etree.ElementTree as ET
import requests
import config

logger = logging.getLogger(__name__)

@dataclass
class PubmedDoc:
    """Standardized PubMed peer-reviewed literature document metadata and excerpt."""

    pmid: str
    title: str
    abstract: str
    journal: str
    year: str
    authors: str
    url: str
    fetched_at: str = ""
    source: str = "ncbi_efetch"
    record_sha256: str = ""
    conclusion: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert PubmedDoc instance to dictionary."""
        return asdict(self)


_LAST_PUBMED_CALL_TS: float = 0.0

CLINICAL_STOPWORDS: set[str] = {
    "treatment",
    "therapy",
    "management",
    "in",
    "for",
    "of",
    "with",
    "and",
    "a",
    "an",
    "the",
    "to",
    "from",
    "on",
    "at",
    "by",
    "is",
    "are",
}


def extract_conclusion_sentence(text: str) -> str:
    """Extract one conclusion sentence and cut at sentence boundary (<= 240 chars), never mid-sentence."""
    if not text:
        return ""
    # Strip any leading 'CONCLUSIONS:' label prefix
    cleaned = re.sub(r"^(?:CONCLUSIONS?|CONCLUSIONS?/INTERPRETATION):\s*", "", text.strip(), flags=re.IGNORECASE)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    if not sentences:
        candidate = cleaned
    else:
        concl_sents = [s for s in sentences if re.search(r"\bconclu", s, re.IGNORECASE)]
        candidate = concl_sents[-1] if concl_sents else sentences[-1]

    if len(candidate) <= 240:
        return candidate

    within = candidate[:240]
    m_sent = list(re.finditer(r"[.!?](?:\s|$)", within))
    if m_sent:
        last_end = m_sent[-1].end()
        return candidate[:last_end].strip()

    m_clause = list(re.finditer(r"[;:]\s*", within))
    if m_clause:
        last_end = m_clause[-1].end()
        return candidate[:last_end].strip() + "..."

    m_word = list(re.finditer(r"\s+", candidate[:237]))
    if m_word:
        last_end = m_word[-1].start()
        return candidate[:last_end].strip() + "..."

    return candidate[:237].strip() + "..."


def build_pubmed_query(concept_labels: list[str]) -> tuple[str, str]:
    """Build filtered (preferring guidelines/reviews) and unfiltered PubMed queries from concept labels."""
    filter_pt = "(guideline[pt] OR practice guideline[pt] OR review[pt] OR meta-analysis[pt])"
    phrases = [f'"{lbl.strip()}"[Title/Abstract]' for lbl in concept_labels if lbl.strip()]
    if not phrases:
        return ("", "")
    base = " AND ".join(phrases)
    filtered = f"{base} AND {filter_pt}"
    return (filtered, base)


def _extract_content_tokens(terms: list[str]) -> set[str]:
    """Extract non-stopword alphanumeric tokens of length >= 3 from terms."""
    tokens = set()
    for term in terms:
        for w in re.findall(r"\b[a-zA-Z0-9]{3,}\b", term.lower()):
            if w not in CLINICAL_STOPWORDS and not w.isdigit():
                tokens.add(w)
    return tokens


def is_doc_relevant(doc: PubmedDoc, keywords: list[str]) -> bool:
    """Evaluate whether a PubmedDoc passes the strict whole-word relevance gate for keywords."""
    text = f"{doc.title} {doc.abstract}".lower()
    kw_str = " ".join(keywords).lower()

    # Pulmonary hypertension exclusion when searching systemic hypertension
    if re.search(r"\bhypertension\b", kw_str) and not re.search(r"\bpulmonary\b", kw_str):
        if re.search(r"\bpulmonary\s+hypertension\b", text):
            # Check if systemic hypertension is explicitly discussed
            if not re.search(r"\b(essential|systemic|primary|arterial)\s+hypertension\b", text):
                return False

    # Portal hypertension exclusion
    if re.search(r"\bhypertension\b", kw_str) and not re.search(r"\bportal\b", kw_str):
        if re.search(r"\bportal\s+hypertension\b", text) and not re.search(
            r"\b(essential|systemic|primary)\s+hypertension\b", text
        ):
            return False

    # Whole-word keyword matching
    tokens = _extract_content_tokens(keywords)
    if not tokens:
        return True

    match_count = sum(
        1 for tok in tokens if re.search(rf"\b{re.escape(tok)}\b", text)
    )
    min_required = 1 if len(tokens) <= 1 else 2
    return match_count >= min_required


def get_public_dir() -> pathlib.Path:
    """Return public knowledge base directory path."""
    p_dir = config.PUBLIC_STORAGE_DIR
    p_dir.mkdir(parents=True, exist_ok=True)
    return p_dir


def _load_pubmed_cache() -> dict[str, Any]:
    """Load cached PubMed search results from disk, strictly filtering for ncbi_efetch provenance."""
    cache_file = get_public_dir() / "pubmed_cache.json"
    if not cache_file.exists():
        return {}
    try:
        with open(cache_file, "r", encoding="utf-8") as f:
            raw_cache = json.load(f)
    except Exception:
        return {}

    cleaned_cache: dict[str, Any] = {}
    changed = False

    for key, entry in raw_cache.items():
        if not isinstance(entry, dict):
            changed = True
            continue
        docs = entry.get("docs", [])
        valid_docs = []
        for d in docs:
            if not isinstance(d, dict):
                changed = True
                continue
            # Must possess valid provenance: source == 'ncbi_efetch', fetched_at, record_sha256
            if d.get("source") == "ncbi_efetch" and d.get("fetched_at") and d.get("record_sha256"):
                expected_sha = hashlib.sha256(
                    f"{d.get('pmid', '')}:{d.get('title', '')}:{d.get('abstract', '')}".encode("utf-8")
                ).hexdigest()
                if d.get("record_sha256") == expected_sha:
                    valid_docs.append(d)
                else:
                    changed = True
            else:
                changed = True

        if valid_docs or ("docs" in entry and len(docs) == 0):
            entry_copy = dict(entry)
            entry_copy["docs"] = valid_docs
            cleaned_cache[key] = entry_copy
        else:
            changed = True

    if changed:
        _save_pubmed_cache(cleaned_cache)

    return cleaned_cache


def _save_pubmed_cache(cache: dict[str, Any]) -> None:
    """Persist PubMed search results cache to disk atomically."""
    cache_file = get_public_dir() / "pubmed_cache.json"
    temp_path = cache_file.with_suffix(".tmp")
    try:
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(cache, f, indent=2)
        os.replace(temp_path, cache_file)
    except Exception as exc:
        logger.warning("Failed to save PubMed cache: %s", exc)
        if temp_path.exists():
            temp_path.unlink()


def _throttle_ncbi() -> None:
    """Enforce minimum interval between consecutive NCBI API requests."""
    global _LAST_PUBMED_CALL_TS
    now = time.perf_counter()
    elapsed = now - _LAST_PUBMED_CALL_TS
    if elapsed < config.PUBMED_MIN_INTERVAL_S:
        time.sleep(config.PUBMED_MIN_INTERVAL_S - elapsed)
    _LAST_PUBMED_CALL_TS = time.perf_counter()


def parse_pubmed_xml(xml_content: str) -> list[PubmedDoc]:
    """Parse NCBI efetch XML payload extracting PMIDs, titles, abstracts, and metadata."""
    docs: list[PubmedDoc] = []
    if not xml_content.strip():
        return docs

    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        logger.warning("Failed to parse PubMed XML: %s", exc)
        return docs

    for article in root.findall(".//PubmedArticle"):
        pmid_elem = article.find(".//MedlineCitation/PMID")
        pmid = pmid_elem.text.strip() if pmid_elem is not None and pmid_elem.text else ""
        if not pmid:
            continue

        # Title via itertext()
        title_elem = article.find(".//ArticleTitle")
        title = (
            "".join(title_elem.itertext()).strip()
            if title_elem is not None
            else "Untitled"
        )

        # Multi-part abstract texts with section labels
        abstract_parts = []
        conclusion_part = None
        for ab in article.findall(".//Abstract/AbstractText"):
            label = ab.get("Label")
            text = "".join(ab.itertext()).strip()
            if text:
                if label:
                    abstract_parts.append(f"{label}: {text}")
                    if re.search(r"conclu", label, re.IGNORECASE):
                        conclusion_part = text
                else:
                    abstract_parts.append(text)
        abstract = " ".join(abstract_parts) if abstract_parts else ""

        if conclusion_part:
            conclusion = extract_conclusion_sentence(conclusion_part)
        else:
            conclusion = extract_conclusion_sentence(abstract)

        # Journal title
        journal_elem = article.find(".//Journal/Title")
        journal = (
            journal_elem.text.strip()
            if journal_elem is not None and journal_elem.text
            else "Medical Journal"
        )

        # Publication Year from PubDate/Year or MedlineDate
        year = "2024"
        year_elem = article.find(".//JournalIssue/PubDate/Year")
        if year_elem is not None and year_elem.text:
            year = year_elem.text.strip()
        else:
            medline_date = article.find(".//JournalIssue/PubDate/MedlineDate")
            if medline_date is not None and medline_date.text:
                m = re.search(r"\b(19|20)\d{2}\b", medline_date.text)
                if m:
                    year = m.group(0)

        # Authors (up to 3 last names)
        author_names = []
        for author in article.findall(".//AuthorList/Author")[:3]:
            last_name = author.find("LastName")
            if last_name is not None and last_name.text:
                author_names.append(last_name.text.strip())
        authors_str = (
            ", ".join(author_names) + (" et al." if len(author_names) >= 3 else "")
            if author_names
            else "Medical Staff"
        )

        now_iso = datetime.now(timezone.utc).isoformat()
        expected_sha = hashlib.sha256(
            f"{pmid}:{title}:{abstract}".encode("utf-8")
        ).hexdigest()

        docs.append(
            PubmedDoc(
                pmid=pmid,
                title=title,
                abstract=abstract,
                journal=journal,
                year=year,
                authors=authors_str,
                url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                fetched_at=now_iso,
                source="ncbi_efetch",
                record_sha256=expected_sha,
                conclusion=conclusion,
            )
        )

    return docs


def search_pubmed(
    keywords: list[str],
    retmax: int = config.PUBMED_RETMAX,
    bypass_cache: bool = False,
) -> tuple[list[PubmedDoc], str]:
    """Search PubMed using NCBI E-utilities with query broadening, caching, and rate limiting."""
    if not keywords:
        return ([], "empty_query")

    cache = _load_pubmed_cache()
    canonical_key = "_".join(sorted([k.lower().strip() for k in keywords]))
    now_ts = datetime.now(timezone.utc).timestamp()

    # 1. Exact canonical key check within TTL
    if not bypass_cache and canonical_key in cache:
        entry = cache[canonical_key]
        cached_ts = entry.get("timestamp", 0)
        ttl_seconds = config.PUBMED_CACHE_TTL_DAYS * 86400
        if (now_ts - cached_ts) < ttl_seconds and entry.get("docs"):
            cached_docs = [PubmedDoc(**d) for d in entry.get("docs", [])]
            relevant_docs = [d for d in cached_docs if is_doc_relevant(d, keywords)]
            if relevant_docs:
                return (relevant_docs, "cached")
            # If cached docs failed the relevance gate, fall through to live search

    # 2. Cross-key cache reuse: requires Jaccard >= 0.8 after removing clinical stopwords and >= 2 shared tokens
    if not bypass_cache:
        kw_content = _extract_content_tokens(keywords)
        best_ck = None
        best_jaccard = 0.0
        if len(kw_content) >= 2:
            for ck, entry in cache.items():
                if not entry.get("docs") or ck == canonical_key:
                    continue
                ck_content = _extract_content_tokens(ck.split("_"))
                if len(ck_content) < 2:
                    continue
                shared = kw_content & ck_content
                if len(shared) < 2:
                    continue
                union = kw_content | ck_content
                jaccard = len(shared) / len(union) if union else 0.0
                if jaccard >= 0.8 and jaccard > best_jaccard:
                    best_jaccard = jaccard
                    best_ck = ck

            if best_ck and cache.get(best_ck, {}).get("docs"):
                cached_docs = [PubmedDoc(**d) for d in cache[best_ck]["docs"]]
                relevant_docs = [d for d in cached_docs if is_doc_relevant(d, keywords)]
                if relevant_docs:
                    return (relevant_docs, "cached")


    # Try query tiers: filtered (guideline/review) -> unfiltered -> broadened
    q_filtered, q_unfiltered = build_pubmed_query(keywords[:2])
    broadening_tiers = [
        q_filtered,
        q_unfiltered,
        f'"{keywords[0]}"[Title/Abstract]' if keywords else "",
    ]

    esearch_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    efetch_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

    params_common: dict[str, Any] = {
        "tool": "fed-agentgeo",
    }
    if config.NCBI_EMAIL:
        params_common["email"] = config.NCBI_EMAIL
    if config.NCBI_API_KEY:
        params_common["api_key"] = config.NCBI_API_KEY

    target_retmax = min(retmax, 2)
    pmids: list[str] = []
    for term in broadening_tiers:
        if not term.strip():
            continue
        try:
            _throttle_ncbi()
            esearch_params = dict(params_common)
            esearch_params.update(
                {
                    "db": "pubmed",
                    "retmode": "json",
                    "sort": "relevance",
                    "retmax": target_retmax,
                    "term": term,
                }
            )
            resp = requests.get(
                esearch_url, params=esearch_params, timeout=config.HTTP_TIMEOUT_S
            )
            if resp.status_code != 200:
                continue
            data = resp.json()
            id_list = data.get("esearchresult", {}).get("idlist", [])
            if id_list:
                pmids = id_list
                break
        except Exception as exc:
            logger.warning("PubMed esearch failed for term '%s': %s", term, exc)
            continue

    if not pmids:
        # Cache negative result to prevent redundant calls
        cache[canonical_key] = {"timestamp": now_ts, "docs": []}
        _save_pubmed_cache(cache)
        return ([], "zero_results")

    # Fetch full XML for discovered PMIDs
    try:
        _throttle_ncbi()
        efetch_params = dict(params_common)
        efetch_params.update(
            {
                "db": "pubmed",
                "retmode": "xml",
                "id": ",".join(pmids),
            }
        )
        fetch_resp = requests.get(
            efetch_url, params=efetch_params, timeout=config.HTTP_TIMEOUT_S
        )
        if fetch_resp.status_code != 200:
            return ([], f"http_error_{fetch_resp.status_code}")

        parsed_docs = parse_pubmed_xml(fetch_resp.text)
        filtered_docs = [d for d in parsed_docs if is_doc_relevant(d, keywords)][:2]
        cache[canonical_key] = {
            "timestamp": now_ts,
            "docs": [d.to_dict() for d in filtered_docs],
        }
        _save_pubmed_cache(cache)
        return (filtered_docs, "ok" if filtered_docs else "zero_results")
    except Exception as exc:
        logger.warning("PubMed efetch request failed: %s", exc)
        return ([], "offline")


def check_pubmed_online() -> bool:
    """Check if NCBI E-utilities service is reachable via a lightweight ping."""
    try:
        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/einfo.fcgi"
        params = {"db": "pubmed", "retmode": "json", "tool": "fed-agentgeo"}
        resp = requests.get(url, params=params, timeout=3.0)
        return resp.status_code == 200
    except Exception:
        return False
