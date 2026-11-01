# Remediation Report: Fed-AgentGEO (SAMHITA-AI)

## Executive Summary
This report documents the end-to-end remediation of the Fed-AgentGEO clinical decision support codebase based on the remediation directives R1 through R5, as well as the independent reviewer (Claude) verification findings. All identified architectural, statistical, cryptographic, and clinical defects were remediated following strict Test-Driven Development (TDD).

- **Initial Test Baseline:** 70 passed tests.
- **Round 1 Suite:** 122 passed tests.
- **Final Test Suite (Round 2 Post-Review):** 131 passed tests (0 failures, 100% green across all modules).
- **Python Runtime:** Python 3.13.7.
- **spaCy Model:** `en_core_web_sm` (real model verified).
- **Cryptographic Engine:** `cryptography>=42` (Ed25519 query authentication).

---

## 1. Repro Findings Before and After (Round 1 Baseline)

The four baseline defect checks from `repro_findings.py` were evaluated before remediation (`repro_before.txt`) and after remediation (`repro_after.txt`):

| # | Defect Check | Before Remediation (`repro_before.txt`) | After Remediation (`repro_after.txt`) | Remediation Result |
|---|---|---|---|---|
| 1 | **Clinical Matching Gating:** Angina query matches "Fracture of femur + CKD Stage 3" | `True` *(Defect: Jaccard on comorbidities matched unrelated diagnosis)* | `False` | **Resolved**: Relevance gate requires exact concept match (`card.dx_concept == query.dx_concept`). |
| 2 | **Concept Granularity:** Type 2 Diabetes query matches Type 1 Diabetes | `True` *(Defect: substring matching merged distinct clinical concepts)* | `False` | **Resolved**: Distinct concepts defined in `src/node/dx_vocab.py`; no substring or cross-family concept conflation. |
| 3 | **Disclosure Control & Attribution:** Peer headline, hospital attribution, and exact rate exposure | `6 similar cases: 5 improved (83%)... Unknown Hospital \| improved_rate: 0.8333` | `5-9 similar cases: High >70% improved; median recovery 10 days; most used: Metoprolol (5-9 cases); treatment changed in <3 cases. Hospital A \| improved_rate: None` | **Resolved**: Hospital passed explicitly from node; 3-tier disclosure bands $n \in [5, 9]$ into `"5-9"` and rates into categorical bands; cell-and-complement counts $<3$ suppressed to `"<3"`; exact `improved_rate` removed from peer view. |
| 4 | **Indian/International Phone Scrubbing:** Regex capture of `"98450 12345"`, `"98450-12345"`, `"+91 98450 12345"` | `False`, `False`, `False` *(Defect: phone regex missed spaced/hyphenated formats)* | `True`, `True`, `True` | **Resolved**: Comprehensive `PHONE_PATTERN` in `src/privacy/regex_rules.py` capturing spaced, hyphenated, and country-coded formats while preserving float numbers and ISO timestamps. |

---

## 2. Reviewer Findings Before and After (Round 2 Post-Review)

An independent code-level evaluation by Claude identified regressions and edge-case leaks captured in `repro_findings2.py`. All 8 items have been resolved and verified (`repro_after2.txt`):

| # | Check / Issue | Before Reviewer Fixes | After Reviewer Fixes (`repro_after2.txt`) | Remediation Detail |
|---|---|---|---|---|
| 1 | **UHID & Patient ID Leaks** | `UHID 44112233 admitted` *(Leaked)* | `[ID] admitted` | Added comprehensive `ID_PATTERN` matching UHID, MRN, PT ID, Case ID before phone regex. |
| 2 | **Partial Date Scrubbing** | `04/2018` leaked | `[ORG]: [DATE]` (scrubbed) | Added Month-Year partial dates (e.g. `March 1962`, `04/2018`) to `DATE_PATTERN`. |
| 3 | **Dose Swallowing by Address Regex** | `Metoprolol [LOCATION] Sharma` *(Dose destroyed)* | `Metoprolol 50 mg daily reviewed by [NAME]` | Removed `Dr` from address street suffixes; excluded dosage units (`mg`, `daily`, etc.) between numbers and street markers; placed `DOCTOR_PATTERN` before address. |
| 4 | **Parenthesized & Landline Phones** | `call (080) 23456789` -> `False` | `True` | Added parenthesized STD codes `(080)`, 4-4 landlines `044 2812 3456`, and dot formats `98450.12345`. |
| 5 | **Age Scrubber "for" Preposition** | `Referred for 64-year-old male` -> `64` leaked | `Referred for 60-69-year-old male` | Duration prepositions only apply when explicit age suffixes (`-year-old`, `yo`, gender indicators) are absent. |
| 6 | **5-9 Case Cohort Quantile Leaks** | `n=5 \| recovery: {median: 9.0, p25: 7.0, p75: 14.0, n: 5}` *(Cohort size and individual days leaked)* | `5-9 \| recovery: {}` | Withheld quantiles and cohort size $n$ from `recovery_days` when $n < 10$. |
| 7 | **Misleading Complement Suppression** | 5 improved out of 6 -> `<3` *(Misleading label)* | `Suppressed` | `_suppress_count` now labels complement suppression as `"Suppressed"` rather than misleading `"<3"`. |
| 8 | **Rogue Requester Enrolment** | Rogue clinic authenticated (`True = accepted`) | `Peer query rejected: Requester 'Rogue Clinic' is not a registered hospital in federation` | `verify_peer_query` strictly rejects requesters not pre-registered in federation registry. |

---

## 3. Milestone Remediation Table

| Milestone | Remediation Directive | Key Implementation Changes | Tests Added / Modified | Before/After Evidence |
|---|---|---|---|---|
| **R1** | **Clinical Matching & Hospital Attribution** | 1. Created `src/node/dx_vocab.py` with 62 distinct clinical concepts and word-boundary `normalize()`.<br>2. Removed substring token matching and old synonym dict from `similarity.py`.<br>3. Added `dx_concept` and `comorbidity_concepts_csv` columns with guarded SQLite migration and backfill.<br>4. Replaced similarity formula with $W_{\text{DX}}=0.5, W_{\text{COM}}=0.3, W_{\text{AGE}}=0.2$ and `MATCH_SIM_THRESHOLD=0.55`.<br>5. Added `explain_match` and updated Tab 2 primary diagnosis to concept selectbox and comorbidity multiselect.<br>6. Excluded unmapped cases from federation.<br>7. Provided explicit node hospital parameter to `group_summary()`. | `tests/test_matching.py` (12 tests) | Before: "af" matched "after", "Angina" matched "Femur fracture".<br>After: All 12 matching tests pass green; distinct peer citation tags verified. |
| **R2** | **Disclosure Control, Ranking & Pooled XAI** | 1. Created `src/node/disclosure.py` with `build_peer_view()` enforcing 3 tiers: $n<5$ (ineligible), $5 \le n < 10$ (bands `"5-9"`, `"Low/Moderate/High"`), $n \ge 10$ (exact $n$, 5-point rounding).<br>2. Implemented cell-and-complement count suppression (`"<3"` for small cells, `"Suppressed"` for complement suppression).<br>3. Published Wilson lower confidence bound `outcome_lcb` (z=1.96) and removed exact `improved_rate` from peer responses.<br>4. Built recursive schema validator rejecting forbidden keys at any depth.<br>5. Implemented query budget rate limiter (`QUERY_BUDGET_PER_HOUR=30`) with audit logging.<br>6. Updated peer ranking to prioritize volume and stability via `outcome_lcb`.<br>7. Pooled XAI across local node and eligible peers with per-hospital attribution. | `tests/test_disclosure.py` (8 tests) | Before: Raw counts in headline; exact rate revealed; 5/5 beat 24/30.<br>After: All 8 disclosure tests pass; Wilson LCB ensures 24/30 beats 5/5; nested leaks rejected. |
| **R3** | **Privacy Engine & Real NER** | 1. Refined `PHONE_PATTERN` to capture spaced/hyphenated Indian/international phones, parenthesized STD codes, and dot separators.<br>2. Added `DOCTOR_PATTERN` before address pattern to prevent clinical notes destroying physician names.<br>3. Excluded clinical dosage units from `ADDRESS_PATTERN` to prevent swallowed doses.<br>4. Implemented `eponym_context` in `src/privacy/vocab.py` and `src/privacy/engine.py` distinguishing patient surnames from medical conditions (e.g. `Bell` vs `Bell's palsy`).<br>5. Added digit-normalized phone/ID matching and email checks in `leak_detector.py`.<br>6. Changed missing spaCy behavior to fail closed (`ner_available=False`, `share_status="blocked"`) without raising `RuntimeError`. | `tests/test_privacy.py` (22 tests)<br>`tests/test_ner_real.py` (2 tests)<br>`tests/test_remediation_r2.py` (9 tests) | Before: Phone formats missed; "50 mg" swallowed as location; "for" skipped ages; leaks allowed sharing.<br>After: 33 privacy and NER tests pass cleanly with real spaCy model. |
| **R4** | **Node Boundary & Cryptographic Isolation** | 1. Generated persistent Ed25519 keypairs per hospital stored in `identity` table and `data/federation_registry.json`.<br>2. Enforced strict `ScrubbedQuery` canonical JSON serialization and SHA-256 hashing.<br>3. Built cryptographic query verifier in `src/node/crypto.py` enforcing Ed25519 signatures, timestamp validity (`QUERY_MAX_AGE_S=60`), and nonce replay prevention.<br>4. Enforced pre-registered federation identity verification: rogue clinics without pre-registered public keys are strictly rejected.<br>5. Enforced session tokens across all node management methods (`save_patient`, `delete_patient`, `list_cases`, `stats`, `local_cohort`).<br>6. Preserved strict AST module boundaries forbidding imports outside allowlist. | `tests/test_boundary.py` (10 tests)<br>`tests/test_isolation.py` (3 tests) | Before: Queries unauthenticated; any module accessed node internals.<br>After: Unsigned, tampered, replayed, expired, and rogue queries rejected with `PermissionError`; AST boundaries verified. |
| **R5** | **Answer Validation, GEO Diagnoser, Evaluation & Hygiene** | 1. Synthesized answers verified against local and peer citations; fabricated statistics or numbers ("3 cases") fail-closed to fallback.<br>2. Updated GEO Diagnoser with measurable feature-based monotone severities and `compute_fact_visibility()`.<br>3. Persisted fact visibility and repair verification in `summary.json` and Tab 3 UI.<br>4. Created non-circular concept-grouped lay-term retrieval benchmark measuring precision@5 and recall@5.<br>5. Added `cryptography>=42` to `requirements.txt` and updated `.gitignore`.<br>6. Generated random 12-char seed credentials.<br>7. Replaced all occurrences of "k-anonymity" across code and docstrings with "minimum cohort size plus cell suppression". | `tests/test_eval.py` (4 tests)<br>`tests/test_geo.py` (8 tests)<br>`tests/test_chat.py` (7 tests) | Before: Fabricated citations passed; circular evaluation; unmeasurable GEO severities.<br>After: Real retrieval benchmark evaluated; chat synthesizer strictly evidence-bounded; GEO monotonic. |

---

## 4. Test Suite Summary

Full test suite execution:
```
$ .venv/bin/pytest -q
131 passed, 188 warnings in 42.05s
```

### Breakdown of Test Modules:
- `tests/test_remediation_r2.py`: **9 passed** (Claude review regression tests)
- `tests/test_matching.py`: **12 passed**
- `tests/test_disclosure.py`: **8 passed**
- `tests/test_privacy.py`: **22 passed**
- `tests/test_ner_real.py`: **2 passed**
- `tests/test_boundary.py`: **10 passed**
- `tests/test_isolation.py`: **3 passed**
- `tests/test_eval.py`: **4 passed**
- `tests/test_geo.py`: **8 passed**
- `tests/test_chat.py`: **7 passed**
- `tests/test_node_storage.py`: **16 passed**
- `tests/test_analytics.py`: **6 passed**
- `tests/test_central.py`: **4 passed**
- `tests/test_public.py`: **5 passed**
- Other baseline fixtures & components: **15 passed**

**Total: 131 passed, 0 failed.**

---

## 5. Residual Risk Disclosure

As noted in the independent evaluation, the query budget (`QUERY_BUDGET_PER_HOUR = 30`) restricts query volume but does not mathematically eliminate linear reconstruction or differencing attacks across up to 30 strategically varied queries. While cell and complement suppression protect direct small-cell disclosure, an attacker varying demographic or comorbidity filters across multiple requests could theoretically attempt reconstruction. Future production deployments should implement formal differential privacy noise or cohort overlap constraints.
