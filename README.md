# SkillOrbit

SkillOrbit is an AI-assisted recruiting platform for importing candidate data, ranking candidates against job requirements, and reviewing the signals behind each score.

## Project Overview

Recruiters sign in to a dashboard, upload their own candidate pool, and use it across Candidate Discovery, Job Intelligence, Shortlist Export, and Recruiter Copilot. The app combines semantic search, XGBoost scoring, and SHAP explanations. Each account works with its own active dataset and can start with the included synthetic sample.

## Features

- **Dataset Import** — Preview CSV, XLSX, JSON, or JSONL records and map source columns before saving an account-specific dataset.
- **Job Intelligence** — Extract required and preferred skills, seniority, role category, and experience from a job description using rules, spaCy, and optional BART classification.
- **AI Candidate Ranking** — Combine MiniLM semantic similarity with candidate scores. The upload workspace also offers a skills-based ranking that recognizes aliases, prioritizes must-haves, and shows missing criteria.
- **Candidate DNA and SHAP Explainability** — Derive dimension scores and learning velocity from available candidate inputs. Inspect which features contributed most to a model prediction.
- **Hidden Gems and Talent Twin** — Use rules, Isolation Forest, and DBSCAN to surface unusual profiles. Use K-means to group candidates and compare similar profiles.
- **Recruitability and Behavioral Signals** — Estimate availability from supplied signals and analyze optional profile summaries and activity data.
- **Market Insights** — Summarize candidate supply and illustrate trends using simulated demand and history.
- **Recruiter Copilot** — Retrieve relevant candidate records with FAISS and generate replies through Groq when configured. Local fallback responses are available.
- **Shortlist Export** — Export results as CSV or JSON, or open a printable shortlist report.
- **Accounts and Retention** — Sign in with email and password, choose how long to retain uploads, and remove the active dataset.

## Tech Stack

### Backend

| Category | Technologies |
| --- | --- |
| API | Python, FastAPI, Uvicorn, Pydantic |
| Candidate scoring and clustering | XGBoost, scikit-learn, imbalanced-learn, SHAP |
| NLP and retrieval | spaCy, optional BART, Sentence Transformers with MiniLM, FAISS |
| Copilot | Groq with `openai/gpt-oss-120b` by default |
| Forecasting and data processing | statsmodels, pandas, NumPy, openpyxl |

### Frontend

| Category | Technologies |
| --- | --- |
| Application | React 19, TypeScript 6, Vite 8 |
| Routing and styling | React Router 7, Tailwind CSS 3 |
| Charts and icons | Recharts, Lucide React |

### Storage

| Item | Storage |
| --- | --- |
| Accounts, sessions, jobs, and active uploads | SQLite in `skillorbit-backend/instance/` by default |
| Optional reference candidate pool | Administrator-supplied JSONL |
| Optional trusted model checkpoints | Joblib/Pickle files under `skillorbit-backend/ml/` |
| Semantic retrieval indexes | FAISS in memory, built from the active candidate pool |

## Architecture Diagram

```text
┌─────────────────────────────────────────────────────────────┐
│ React frontend                                             │
│ Login · Dashboard · Upload Dataset · Discovery · Copilot   │
└──────────────────────────────┬──────────────────────────────┘
                               │ HTTPS / FastAPI
┌──────────────────────────────▼──────────────────────────────┐
│ Account authentication → upload validation and mapping      │
│                               ↓                             │
│                  SQLite account workspace                   │
│                               ↓                             │
│                      Active candidate pool                  │
│                  ↙            ↓             ↘               │
│        XGBoost and SHAP   MiniLM + FAISS    Pool analysis    │
│                               ↓                             │
│                     Ranking and Copilot                     │
└───────────────────────────────┬─────────────────────────────┘
                                │ Optional model-generated reply
                                ▼
                              Groq
```

## Installation

### Prerequisites

- Python 3.12. The backend pins `3.12.11`.
- Node.js 20.19 or newer in the 20.x line, or Node.js 22.12 and newer, with npm.
- Internet access for dependency installation and the first MiniLM download. A local SentenceTransformer model directory can be configured for offline inference.

### Backend Setup

From the repository root, run the following in PowerShell.

```powershell
cd skillorbit-backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m uvicorn main:app --port 3001 --reload
```

On macOS or Linux, activate the environment with `source .venv/bin/activate` and use `[ -f .env ] || cp .env.example .env` to create the local config. The requirements include spaCy and `en_core_web_sm`.

| Backend variable | Purpose |
| --- | --- |
| `GROQ_API_KEY` | Enables live Copilot replies. Keep it in the backend environment. |
| `GROQ_MODEL` | Overrides the default Groq model ID. |
| `SKILLORBIT_ALLOWED_ORIGINS` | Comma-separated frontend origins for CORS. |
| `SKILLORBIT_WORKSPACE_DB` | Overrides the SQLite file path. |
| `SKILLORBIT_EMBEDDING_MODEL` | Overrides the MiniLM model ID or points to a local model directory. |
| `SKILLORBIT_CANDIDATES_PATH` | Supplies a trusted reference JSONL pool for accounts without an active upload. |

The first semantic ranking or Copilot query loads MiniLM and builds an index for the current pool. If a trusted scoring checkpoint is unavailable, SkillOrbit uses a reference model with proxy targets. These scores are estimates. Live Copilot replies send relevant candidate excerpts and conversation context to Groq.

### Frontend Setup

From the repository root, run the following in a second terminal.

```powershell
cd skillorbit-frontend
npm ci
if (-not (Test-Path .env.development.local)) {
    Set-Content -Path .env.development.local -Value 'VITE_API_URL=/api'
}
npm run dev
```

If `.env.development.local` already exists, update its `VITE_API_URL` line to `VITE_API_URL=/api`. On macOS or Linux, create or edit that file with the same setting. Vite proxies `/api` to the backend on port 3001. Open [the local frontend](http://localhost:5173) or check [the local API health endpoint](http://localhost:3001/api/health).

### Try the Sample Dataset

1. Select **Login**, then create an account or sign in.
2. Open **Upload Dataset** and select the [synthetic sample](skillorbit-test-candidates.json) or your own file.
3. Select **Preview file**, review the first five rows, map the candidate name and any other fields, then select **Import dataset**.
4. Try `JavaScript, React` as must-haves and `PostgreSQL, Docker` as preferred skills. You can also use the uploaded pool in **Candidate Discovery** and **Shortlist Export**.

Uploads are limited to 5 MB and 2,000 candidates. CSV files use a UTF-8 header row. XLSX imports read the first worksheet. JSON uses an array of candidate objects, and JSONL uses one object per line. Skills can be a list or a delimited string. The importer recognizes common fields such as `name`, `skills`, and `years_experience` and lets you map custom headings. Optional summaries, activity, availability, and response times support behavioral and recruitability features.

An import replaces the active dataset. Retention is 7, 30, or 90 days, with 30 days as the default. **Remove dataset** deletes the active upload immediately. Retention applies to data stored by the app. Downloaded exports and backups follow their own retention.

### Run Tests

From `skillorbit-backend` with the virtual environment active:

```powershell
python -m pip install httpx
python -m unittest discover -s tests -v
```

Run `npm run build` from `skillorbit-frontend` to verify the production frontend build.

## Deployment

| Service | Configuration |
| --- | --- |
| Render backend | Root directory `skillorbit-backend`. Build with `pip install -r requirements.txt` and start with `uvicorn main:app --host 0.0.0.0 --port $PORT`. Use `/api/health` for the HTTP health check. |
| Vercel frontend | Root directory `skillorbit-frontend`. Set `VITE_API_URL` to the deployed backend URL ending in `/api`. |
| Cross-origin access | Set `SKILLORBIT_ALLOWED_ORIGINS` on Render to the exact Vercel origin, without a trailing slash. |

For persistent hosted data, configure `SKILLORBIT_WORKSPACE_DB` to point to a SQLite file on a persistent disk. The current account flow supports email and password. Email verification, password recovery, and MFA are outside the current scope. Use the synthetic dataset when trying the hosted demo.

## Live Demo

- [SkillOrbit on Vercel](https://skilloribit.vercel.app/)
- [Backend health on Render](https://skilloribit-tq0r.onrender.com/api/health)

## Contributors

- [Harsh Gahankar](https://github.com/harshgahankar)
- [Hansa Gusaiwal](https://github.com/hansagusaiwal)
- Roshni Gupta
