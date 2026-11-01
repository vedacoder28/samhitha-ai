# Fed-AgentGEO: Privacy-Preserving Clinical Decision Support System with GEO & Explainable AI

> **Decision support only. Not a medical device. Use synthetic or consented data.**

Fed-AgentGEO is an agentic, federated clinical decision support system designed to assist healthcare professionals in querying distributed hospital cohorts and biomedical literature without ever exposing raw patient records outside their institution. 

It implements **Generative Engine Optimization (GEO)** to repair structural and semantic failure modes in medical clinical text, ensuring high retrieval fidelity and accurate synthesis.

Based on the theoretical framework in **AgentGEO (arXiv:2603.09296v1)**. The author must verify the failure-mode taxonomy (*Technical Integrity*, *Semantic Alignment*, and *Content Quality*) against the arXiv paper.

---

## 1. Tech Stack

| Component | Technology | Role |
|---|---|---|
| **Language & Runtime** | Python 3.10+ | Core language across all modules |
| **Web Interface** | Streamlit (>=1.36,<2.0) | Multi-tab clinical UI, reactive agent trace, dictation |
| **Vector Storage** | ChromaDB (>=0.5,<1.0) | Semantic indexing with ONNX MiniLM (Hash fallback) |
| **Database** | SQLite (stdlib `sqlite3`) | Isolated hospital database per institution (`hospital.db`) |
| **Privacy & NLP** | spaCy (`en_core_web_sm`), Regex | Multi-layer de-identification & named entity recognition |
| **Machine Learning** | scikit-learn, joblib | Local logistic & ridge regression models (risk & recovery) |
| **Public Biomedical** | NCBI E-utilities, MedQuAD | PubMed abstract retrieval and verified clinical Q&A |
| **Document Processing** | pypdf, Pillow, optional pytesseract | Extraction of unstructured PDFs and lab reports |
| **Voice Dictation** | Browser Web Speech API | Client-side dictation via `webkitSpeechRecognition` |
| **LLM Synthesis** | OpenAI `gpt-4o-mini` (Mock fallback)| Evidence-bounded synthesis (never invents numbers) |
| **Testing** | pytest (>=8.0) | Complete offline unit and isolation test suite |

---

## 2. ASCII Architecture

```
                                  +------------------------------------------------------+
                                  |              STREAMLIT USER INTERFACE                |
                                  |  (Tab 1: Chat | Tab 2: Entry | Tab 3: Privacy | Tab 4: Analytics)
                                  +---------------------------+--------------------------+
                                                              |
                                                              v
+--------------------------------------------------------------------------------------------------------------------+
|                                                CENTRAL ORCHESTRATION LAYER                                         |
|  +---------------------+   +--------------------+   +-----------------------+   +--------------------------------+ |
|  |   Sanitizer & Gate  |-->| Intent Classifier  |-->|   Central Dispatcher  |-->|      Synthesis & Streaming     | |
|  +---------------------+   +--------------------+   +-----------+-----------+   +--------------------------------+ |
+-----------------------------------------------------------------|--------------------------------------------------+
                                                                  |
                                       +--------------------------+--------------------------+
                                       | Structured ScrubbedQuery | (No free text)           | Public Biomedical
                                       v                          v                          v
                         +--------------------------+   +--------------------+   +--------------------+
                         |   Hospital A Node        |   |  Hospital B Node   |   |    PubMed E-Utils  |
                         | (Local / Own Hospital)   |   |   (Peer Hospital)  |   |    MedQuAD Corpus  |
                         +------------+-------------+   +---------+----------+   +--------------------+
                                      |                           |
                       +--------------+--------------+            |
                       |                             |            | Aggregate GroupSummary ONLY (K >= 5)
                       v                             v            v
             +--------------------+        +-----------------------------+
             | Isolated Storage   |        | Chroma Vector Vault         |
             | - record.json (raw)|        | SQLite hospital.db          |
             | - uploads/         |        | Local Scikit-Learn Models   |
             +--------------------+        +-----------------------------+
```

---

## 3. Privacy Model

Fed-AgentGEO is built around the principle of strict institutional data isolation:
- **What stays strictly local:**
  - Raw `record.json` files containing patient PII (name, phone, address, DOB, email, contacts).
  - Uploaded clinical documents, lab report PDFs, and extracted raw notes.
  - Individual patient IDs and unbinned demographics.
  - Local SQLite databases (`auth`, `cards`, `predictions`, `audit_log`).
  - Locally trained risk and recovery machine learning model files.
- **What peers receive:**
  - **GroupSummary only:** Aggregate distributions governed by minimum cohort size plus cell suppression (requiring $n \ge 5$ matching local cases).
  - Sub-counts below 3 (and complementary counts disclosing them) are strictly suppressed as `"<3"`.
  - Multi-tier disclosure bands: cohorts of 5-9 cases publish volume as `"5-9"` and rates as categorical bands ("Low <40%", "Moderate 40-70%", "High >70%").
  - Cohorts with $n \ge 10$ round rates to the nearest 5 percentage points.
  - Ranking and peer views report the Wilson score lower confidence bound (`outcome_lcb`, z=1.96), never exact raw rates.
  - Zero case-level records, zero patient IDs, zero unbinned ages.
- **What leaves the institution to external services:**
  - To PubMed: Sanitized, keyword-only medical concepts (demographics and identifiers are completely stripped).
  - To OpenAI: Evidence-bounded synthesis prompts containing only de-identified peer summaries, local de-identified excerpts, and public PubMed abstracts. Zero PII ever leaves.

### Layered De-Identification Pipeline
1. **Layer 1: Exact Match Dictionary:** Matches known patient names, tokens, phone variants, email addresses, and DOB formats against patient identity vaults.
2. **Layer 2: Regular Expression Engine:** Captures structured identifiers including US/international phone numbers, emails, dates (ISO, written, abbreviated), MRNs, and long identification sequences.
3. **Layer 3: spaCy Named Entity Recognition:** Detects `PERSON`, `GPE`, `LOC`, `ORG`, and absolute `DATE` entities using `en_core_web_sm`. Relative clinical durations (e.g., "for 2 weeks", "3 days ago") are preserved. A clinical eponym whitelist protects terms such as *Parkinson's disease*, *Alzheimer's*, and *Hodgkin lymphoma*.
4. **Layer 4: Age Generalization:** Replaces exact ages with decade brackets (e.g., `64` -> `60-69`).
5. **Layer 5: Post-Scrub Leak Scanner:** An automated verification scan that ensures zero unscrubbed PII tokens remain in the output. If any token fails, sharing is **blocked** (`share_status: "blocked"`).
- **Fail-Closed Guarantees:** If spaCy is unavailable, the node fails closed for sharing (peer queries are blocked).

### Privacy & Authentication Limits
- The layered privacy engine provides defense-in-depth but does not constitute a formal mathematical guarantee against re-identification in arbitrary free text.
- Passcode authentication uses `scrypt` hashing with constant-time HMAC verification and lockout protection (5 failed attempts locks for 60 seconds). This provides baseline access control for local nodes but is not intended as an enterprise Single-Sign-On (SSO) solution.

---

## 4. Generative Engine Optimization (GEO) Framework

Clinical summaries often suffer from structure and semantic degradation when ingested directly. Fed-AgentGEO implements the three-tier failure-mode taxonomy from **arXiv:2603.09296v1**:

1. **Technical Integrity (Severity 0.0 - 1.0):**
   - *Missing Section Structure:* Enforces standard 9-section clinical breakdown.
   - *Disorganized Vitals & Labs:* Serializes measurements into clean Markdown tables (`#### Measurements Table`).
   - *Missing Entity Formatting:* Tags clinical concepts with structured brackets (`[DIAGNOSIS: ...]`, `[DRUG: ...]`).
2. **Semantic Alignment:**
   - *Buried Key Facts:* Applies Bottom-Line-Up-Front (BLUF) formatting to position the primary diagnosis, effective drug, and outcome within the first two sentences.
   - *Ambiguous Dose Association:* Binds drug names directly to their dosages.
3. **Content Quality:**
   - *Inconsistent Timeline Progression:* Normalizes visit day markers and clinical symptom trajectories.

---

## 5. Clinical Matching, Disclosure Control & Federated Ranking

### Clinical Matching & Similarity Formula
Cases are matched using canonical clinical concepts (`src/node/dx_vocab.py`) with word-boundary normalization and exact concept gating:
- **Relevance Gate:** Requires exact primary diagnosis concept match: $\text{card.dx\_concept} == \text{query.dx\_concept}$ (unmapped diagnoses `dx_concept=None` are excluded from federation).
- **Similarity Metric:**
  $$\text{Sim} = W_{\text{DX}} \cdot 1.0 + W_{\text{COM}} \cdot \text{Jaccard}(\text{Comorbidities}) + W_{\text{AGE}} \cdot \text{AgeProximity}$$
  - $W_{\text{DX}} = 0.50$ (Primary diagnosis concept match)
  - $W_{\text{COM}} = 0.30$ (Jaccard similarity over comorbidity concept identifiers, 1.0 if query has none)
  - $W_{\text{AGE}} = 0.20$ ($\max(0.0, 1.0 - |\Delta\text{Age}|/100)$, 1.0 if query age is unspecified)
- **Cohort Gate:** Requires $\text{Sim} \ge \text{MATCH\_SIM\_THRESHOLD}$ (0.55).

### Three-Tier Disclosure Control
All peer views are generated strictly through `src/node/disclosure.py:build_peer_view`:
1. **$n < 5$ (Ineligible):** `eligible=False`, exact count withheld, no statistics disclosed.
2. **$5 \le n < 10$ (Banded Tier):** Case volume published as `"5-9"`; recovery rates published as qualitative bands (`"Low <40%"`, `"Moderate 40-70%"`, `"High >70%"`).
3. **$n \ge 10$ (Rounded Tier):** Exact volume published; rates rounded to nearest 5 percentage points.
- **Cell & Complement Suppression:** Any outcome or treatment count $c$ where $c < 3$ or $(n - c) < 3$ (and $c \ne 0$) is suppressed to `"<3"`.
- **Wilson Lower Confidence Bound:** Published as `outcome_lcb` (z=1.96, rounded to 0.1 for $n<10$ or 0.05 for $n\ge 10$). Exact `improved_rate` is removed from peer responses.

### Peer Ranking Formula
Qualifying peer cohorts ($n \ge 5$) are ranked using:
$$\text{Score} = w_{\text{sim}} \cdot S_{\text{cohort}} + w_{\text{out}} \cdot R_{\text{outcome}} + w_{\text{vol}} \cdot V_{\text{volume}}$$
- $w_{\text{sim}} = 0.45$ (Mean cohort similarity $\text{avg\_similarity}$)
- $w_{\text{out}} = 0.40$ (Conservative Wilson lower bound $\text{outcome\_lcb}$)
- $w_{\text{vol}} = 0.15$ ($\min(1.0, \text{effective\_n} / 10)$, with `"5-9"` band counted as 7)
- **Top-2 Selection:** Only the top 2 peers are included in multi-institutional synthesis.

### Cryptographic Peer Node Boundary
- **Ed25519 Asymmetric Signatures:** Every peer query is cryptographically signed using Ed25519 (`cryptography>=42`). The responding node verifies the requester's registered public key against canonical JSON query payload.
- **Replay Protection:** Rejects queries older than 60 seconds (`QUERY_MAX_AGE_S = 60`) or repeating a previously seen nonce.
- **Query Budgeting:** Enforces $\le 30$ distinct query hashes per requester per hour (`QUERY_BUDGET_PER_HOUR = 30`). Over-budget queries return ineligible responses and trigger security audit events.

---

## 6. Local Machine Learning & Analytics

Each hospital node trains lightweight, interpretable models locally:
- **Admission / 30-Day Readmission Risk:**
  - Model: Standardized L2 Logistic Regression.
  - Thresholds: Requires $\ge 50$ labeled cases with $\ge 10$ cases in each class and a Cross-Validation AUC $\ge 0.60$.
  - Honest Fallback: If below threshold or unvalidated, percentages are **never** displayed; the system outputs a labeled `"Rule-based indicator (not a trained model)"`.
- **Expected Recovery Time:**
  - Model: Ridge Regression with feature standardization.
  - Thresholds: Requires $\ge 30$ cases with reported recovery days.
  - Honest Fallback: Falls back to the median recovery days of similar historical cases.
- **Statistical Outbreak Detection:**
  - Computes weekly rolling incidence per diagnosis over an 8-week lookback window.
  - Fires an alert when current weekly cases exceed $\mu + 2.0\sigma$ with at least 3 cases.

---

## 7. Storage Layout

The application operates from an empty runtime `data/` directory created on demand:

```
data/
├── hospitals/
│   ├── hospital_a/
│   │   ├── hospital.db                   # SQLite database (auth, cards, predictions, audit)
│   │   ├── departments/
│   │   │   └── Cardiology/
│   │   │       └── HA-CAR-0001/
│   │   │           ├── record.json       # Exact entered raw record (local only)
│   │   │           ├── summary.json      # De-identified GEO summary
│   │   │           ├── uploads/          # Original file attachments
│   │   │           └── history/          # Versioned history archives
│   │   ├── chroma/                       # Chroma vector index for local summaries
│   │   └── models/                       # risk.joblib, recovery.joblib, risk_report.json
│   ├── hospital_b/
│   └── hospital_c/
└── public/
    ├── chroma/                           # MedQuAD FAQ vector index
    ├── pubmed_cache.json                 # Caches PubMed queries (7-day TTL)
    └── medquad_status.json
```

---

## 8. Setup and Execution

### Prerequisites
- Python 3.10, 3.11, 3.12, or 3.13
- Internet connectivity for first-time model download (spaCy `en_core_web_sm`) and optional NCBI/OpenAI queries.
- Tesseract OCR is optional (if missing, image OCR gracefully falls back with manual input hints).

### Quickstart

1. **Clone and Run:**
   ```bash
   chmod +x run.sh
   ./run.sh
   ```

2. **Environment Configuration (Optional):**
   Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
   - `OPENAI_API_KEY`: Set your key to enable live `gpt-4o-mini` synthesis. If unset or `FORCE_MOCK=1`, the deterministic evidence-bounded mock client is used.
   - `NCBI_EMAIL` & `NCBI_API_KEY`: Increases PubMed rate limits from 3 requests/sec to 10 requests/sec.

3. **Running Tests:**
   The test suite executes completely offline without touching the network or the OpenAI API:
   ```bash
   pytest -q
   ```

---

## 9. Limitations & Compliance

- **Process Simulation:** In this demonstration, all three hospital nodes run in separate storage namespaces within a single Streamlit process. In a multi-institution deployment, each `HospitalNode` runs as an isolated microservice behind mutual TLS.
- **Federated Retrieval vs Federated Learning:** Fed-AgentGEO focuses on privacy-preserving *federated retrieval* of aggregate statistics and case cohorts, rather than gradient-based federated model weight training.
- **Sample Sizes & Confidence:** Early in deployment, small cohort sizes result in wide Wilson score confidence intervals. Low sample warnings (`⚠️ < 5 cases`) are surfaced whenever applicable.
- **Regulatory Compliance:** Designed with principles aligning with HIPAA Safe Harbor and the Digital Personal Data Protection (DPDP) Act. Ensure all data utilized in real-world demonstrations consists of synthetic or consented cohorts.
- **Residual Differencing Risk:** While the rate limiter restricts queries to 30 requests per hour per requester and cell suppression prevents direct small-cell disclosure, the query budget limits volume rather than differencing across up to 30 varied queries. An adversary varying demographic and comorbidity filters could theoretically attempt linear reconstruction or differencing attacks. Production deployments should enforce differential privacy or strict cohort overlap limits.
