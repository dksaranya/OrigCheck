# OrigCheck

### Original Check — price authenticity & fake-listing risk signals for online shopping

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![React](https://img.shields.io/badge/React-Vite-61DAFB?logo=react&logoColor=black)](https://vitejs.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> Search a product or paste a listing URL — OrigCheck compares price baselines, seller signals, and listing context so you can spot suspiciously cheap or mismatched “deals.”

Solo-built by **[dksaranya](https://github.com/dksaranya)** as an independent shopping-trust product (multi-platform scrape + scoring + React UI).

---

## What it does

| Capability | Detail |
|------------|--------|
| **Search** | Product search across configured marketplaces |
| **URL analyze** | Paste an Amazon / Flipkart / Nykaa (etc.) link |
| **Scoring** | Price vs baseline, seller risk, review / name / authenticity signals |
| **UI** | React dashboard — search, brands, product detail |

---

## Quick start

```powershell
git clone https://github.com/dksaranya/OrigCheck.git
cd OrigCheck

# API / pipeline
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\scripts\setup.ps1
.\scripts\start.ps1

# Web (separate terminal)
cd web
npm install
npm run dev
```

Follow `scripts/start.ps1` / `scripts/start.sh` for the ports used in this checkout.

---

## Stack

| Layer | Tech |
|-------|------|
| API | FastAPI |
| Pipeline | Scrapers + matching + scoring + optional RAG helpers |
| Frontend | React + Vite + Tailwind |
| Config | YAML brands / platforms / categories |

---

## Interview walkthrough

1. Open the web UI → search a known product  
2. Show score breakdown (price / seller / listing)  
3. Paste a suspicious URL and contrast with a legit listing  
4. Point at `scoring/` + `scrapers/platforms/` as the core engineering surface  

---

## License

MIT © [dksaranya](https://github.com/dksaranya)

**OrigCheck** — original check before you buy.
