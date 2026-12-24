# SAMHITA-AI — Privacy-Preserving Federated Healthcare AI

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Railway%20HTTPS-10B981?style=for-the-badge)](https://samhita-ai.up.railway.app)
[![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Docker](https://img.shields.io/badge/Container-Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)

**SAMHITA-AI** (*Generative Engine Optimization Framework for Privacy-Preserving Healthcare AI*) is a federated clinical decision support platform where each collaborating hospital keeps its own isolated patient database, vector vault, and predictive ML models—never pooling raw patient records centrally.

> **Live Deployment:** [https://samhita-ai.up.railway.app](https://samhita-ai.up.railway.app)  
> **Full Project Report:** [SAMHITA_AI_Mini_Project_Report.pdf](SAMHITA_AI_Mini_Project_Report.pdf)

---

## Key Capabilities

- **Zero-PHI Hospital Isolation:** Separate per-hospital SQLite databases and 384-d ChromaDB (`all-MiniLM-L6-v2`) HNSW vector vaults protected by salted Scrypt authentication, 5-attempt / 180-second lockout, and 256-bit session tokens.
- **3-Layer Fail-Closed Privacy Scrubber:** Strips names, phones, emails, IDs, and exact dates via exact matching, regex rules, and spaCy NER, generalizes ages to decade brackets and dates to ISO weeks, and blocks sharing on any post-scrub leak.
- **GEO BLUF Clinical Structuring:** Converts unstructured intake notes and OCR-extracted lab PDFs into *Bottom-Line-Up-Front* (BLUF) Markdown cards, raising provenance tags from `2.17` to `18.56` per record.
- **Cryptographic Peer Consultation:** Dispatches Ed25519-signed queries with replay-nonce protection and hourly rate limits, ranking peer hospital cohorts with Wilson score lower confidence bounds and enforcing $k$-anonymity ($k \ge 5$ in production, $<3$ cell suppression).
- **Live Literature Grounding:** Synthesizes clinical evidence across local matched cases, peer hospital bands, live **NCBI PubMed** abstracts (7-day cache), and **16,407 indexed NIH MedQuAD** FAQs using Google Gemini with deterministic fallback.
- **Local Predictive ML & Outbreak Alerts:** Trains per-hospital 14-feature Logistic Regression (30-day readmission) and Ridge Regression (recovery days) via 5-fold stratified CV, paired with 8-week Shewhart ($\mu + 2.0\sigma$) outbreak detection.
- **Offline Brain CT/MRI Grad-CAM & A4 Rx:** Screens 4 neurological conditions locally with corner PHI masking, Grad-CAM attention overlays, drug contraindication guardrails, and printable A4 prescriptions.
- **Modern Clinical UI:** Split-card stethoscope login, live **Dark / Light Theme** switcher, and voice dictation support.

---

## System Architecture

<p align="center">
  <img src="report/figures/arch_diagram.png" alt="SAMHITA-AI System Architecture" width="90%" />
</p>

---

## Evaluation Highlights

| Benchmark | Dataset / Scope | Key Results |
| :--- | :--- | :--- |
| **Fail-Closed Privacy Leak-Gate** | 10,000 held-out clinical notes | **94.16%** Accuracy · **96.48%** Precision · **91.66%** Recall · **94.01%** F1 (`3.34%` FPR, `7,909 notes/s`) |
| **GEO Card Structuring** | 1,050 records (3 hospitals, 50 conditions) | **100%** BLUF compliance · **2.17 → 18.56** provenance tags/card · **68.0%** key facts in first 400 chars |
| **Federated Readmission Risk** | 861 labeled cases (5-fold OOF CV) | **0.6610** Federated ROC-AUC (`0.609` / `0.705` / `0.659` per node) · **0.4611** AP |
| **Automated Regression Suite** | Privacy, Auth, MedQuAD, Chat, Analytics | **100% passing** across all verification suites |

<p align="center">
  <img src="report/figures/ui_tab1_evidence_board.jpg" alt="Three-Panel Federated Evidence Board" width="48%" />
  <img src="report/figures/ui_tab5_gradcam.jpg" alt="Offline Brain CT/MRI Grad-CAM Screening" width="48%" />
</p>

---

## Tech Stack

- **Frontend & Visualization:** Python 3.13, Streamlit, Altair
- **Storage & Semantic Search:** SQLite3, ChromaDB (`all-MiniLM-L6-v2` 384-d HNSW)
- **Privacy & Cryptography:** spaCy (`en_core_web_sm`), Regex Rules, `cryptography` (Ed25519 + Scrypt)
- **ML & Imaging:** scikit-learn, NumPy, SciPy, Pillow, PyPDF, Tesseract OCR
- **Deployment:** Docker, Docker Compose, Railway Cloud

---

## Quick Start

### Option 1 — Docker (Recommended)
```bash
git clone https://github.com/vedacoder28/mini22.git
cd mini22
docker compose up --build
```
Open `http://localhost:8501`.

### Option 2 — Local Python Environment
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python seed_hospitals.py
streamlit run app.py
```

---

## Project Structure

```text
mini22/
├── app.py                  # Main Streamlit application & theme/nav shell
├── config.py               # Central configuration & privacy thresholds
├── seed_hospitals.py       # 3-hospital synthetic cohort & MedQuAD seeder
├── Dockerfile              # Production container build
├── docker-entrypoint.sh    # Startup seeding & SEED_NODE_CODE setup
├── src/
│   ├── central/            # Query routing, peer ranking, PubMed & MedQuAD
│   ├── geo/                # GEO BLUF structuring & diagnostics
│   ├── imaging/            # Offline Brain CT/MRI classifier & Grad-CAM
│   ├── node/               # Isolated hospital DB, Scrypt auth, Ed25519, ML
│   ├── privacy/            # 3-layer PII scrubber & fail-closed leak gate
│   └── ui/                 # Split-card login, Dark/Light themes, 6 clinical tabs
├── tests/                  # Automated privacy, auth, chat & analytics tests
├── report/                 # LaTeX source & figures for the project report
└── SAMHITA_AI_Mini_Project_Report.pdf
```

---

## Author

**Vedavathi P** — B.E. CSE (AI & ML), Siddaganga Institute of Technology, Tumakuru  
GitHub: [@vedacoder28](https://github.com/vedacoder28)
