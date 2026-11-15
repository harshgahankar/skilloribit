# SkillOrbit

## Upload your own candidate dataset

SkillOrbit opens to the public landing page. Select **Login** to reach the original Dashboard and recruiting tools. Use **Upload Dataset** in the sidebar to add candidate data. The dashboard and candidate tools use your account’s active upload. A seed dataset and prebuilt candidate index are optional.

1. Create an account or sign in. Download the CSV template, or choose your own CSV, XLSX, JSON, or JSONL file.
2. Select **Preview file** to inspect the first five rows. Review the suggested field mapping, choose the name column, map any other fields you need, and select **Import dataset**. Only mapped fields are saved.
3. Add **Must-have skills** and **Preferred skills**. When preferred skills are blank, a pasted job description can supply them from the uploaded skill pool. The results show coverage, matches, and missing must-haves. Use **Meets all must-haves** to filter, then **Export CSV** to save the filtered results.

CSV uses UTF-8 with a header row, and XLSX reads the first worksheet. The importer suggests familiar fields such as `name`, `skills`, and `years_experience` (including `yoe`). Custom headings can be mapped during preview. Separate skills within a cell with semicolons or pipes, or quote a comma-separated cell in CSV. JSON accepts an array of objects, and JSONL uses one object per line. Skills can be a string or a list. Nested candidate exports with a `profile` object and a list of skill objects also work.

Uploads are limited to 5 MB and 2,000 candidates. A successful import replaces the active dataset. **Remove dataset** deletes it immediately. Accounts can retain uploads for 7, 30, or 90 days from import. The default is 30 days. Shortening retention can remove the current upload immediately. The API stops serving expired datasets at their deadline and purges expired records on startup and every minute while running.

Ranking maps common aliases such as `JS` and `JavaScript`, `K8s` and `Kubernetes`, and `Postgres` and `PostgreSQL` to the same skill. Candidates with fewer missing must-haves rank first. Overall coverage breaks ties. Enter must-haves explicitly to include skills missing from the entire candidate pool.

### Run locally

Install `requirements.txt` to run the full application. It includes spaCy and `en_core_web_sm` for Job Intelligence. If you see `No module named spacy`, run the installation command below in the same virtual environment used to start the API.

From the repository root, start the backend in PowerShell.

```powershell
cd skillorbit-backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn main:app --port 3001 --reload
```

If your PowerShell prompt already starts with `(.venv)` and you're in `skillorbit-backend`, start at `python -m pip install`. On macOS or Linux, activate the environment with `source .venv/bin/activate`.

From the repository root, start the frontend in a second terminal.

```powershell
cd skillorbit-frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` to the local backend. If your frontend `.env` already points to a hosted API, set `VITE_API_URL=/api` in `.env.development.local` for local development. For a hosted frontend set `VITE_API_URL` to the backend's full `/api` URL and set `SKILLORBIT_ALLOWED_ORIGINS` on the backend to a comma-separated list of frontend origins. Configure `SKILLORBIT_WORKSPACE_DB` to a file on a persistent volume if the backend filesystem is ephemeral.

The first semantic ranking or Copilot request downloads MiniLM from Hugging Face and builds an index for the current pool. Set `SKILLORBIT_EMBEDDING_MODEL` to a local SentenceTransformer directory for offline startup. If the original success or recruitability checkpoint is absent, the corresponding XGBoost model uses reference inputs and the project's existing proxy targets. Scores based on these inputs are estimates. Import optional profile summaries and activity for behavioral analysis, and availability or response-time information for recruitability.

Copilot can use local retrieval and fallback responses. Set `GROQ_API_KEY` on the backend to enable live replies. The default model is `openai/gpt-oss-120b`. Set `GROQ_MODEL` to use a different model your Groq project can access. Live replies send relevant candidate excerpts and conversation context to Groq. Market Insights uses your candidate pool for supply and simulated demand and history for its forecasts.

The server stores account and normalized candidate data in SQLite. Users can sign in from another device to access the same workspace. Passwords are salted and hashed, and bearer sessions expire after 24 hours. Sign-out revokes the current session. On upgrade, existing anonymous uploads get a 30-day expiry. Creating an account from the browser that previously uploaded the data transfers the dataset if it is still available.

Use HTTPS and a persistent, access-controlled database volume for a hosted deployment. The app currently offers email/password sign-in without email verification, password recovery, or MFA. Configure backups with their own retention. The app's retention applies to its live database and users can independently keep downloaded exports.

To run the upload API checks from `skillorbit-backend`, install `httpx` in the virtual environment and run `python -m unittest discover -s tests`.

## Recruiting features

AI-powered recruitment platform that ranks, analyzes, and explains candidate-job fit using ensemble ML models, NLP embeddings, vector search, and LLM-powered insights.

## Project Overview

SkillOrbit is an end-to-end AI recruitment assistant that helps recruiters discover, rank, and understand talent. It combines XGBoost-based success prediction with semantic search (SentenceTransformers + FAISS), SHAP explainability, hidden gem detection, talent archetype clustering, and a Groq-powered RAG copilot — all accessible through a modern React dashboard.

## Features

- **AI Candidate Ranking** — Hybrid ranking combining semantic JD–candidate similarity with multi-dimensional ML scores (technical fit, skill match, career growth, culture signal)
- **Deep JD Understanding** — Extracts must-have/nice-to-have skills, experience level, role category, and years from job descriptions via regex + spaCy NER + optional BART zero-shot classification
- **Candidate DNA Scoring** — 14 ML features → 5 dimension sub-scores + learningVelocity per candidate
- **SHAP Explainability** — Per-candidate prediction breakdown showing top drivers and detractors
- **Hidden Gem Detection** — Ensemble of rule-based + Isolation Forest + DBSCAN signals to surface overlooked high-potential candidates
- **Talent Twin Archetypes** — K-means clustering (k=6) classifying candidates into archetypes (Startup Founder-Engineer, Big-Co ML Specialist, etc.) with twin finding and benchmark analysis
- **Recruiter Copilot** — RAG chatbot over the candidate knowledge base powered by Groq with intent routing and fallback templates
- **Recruitability Prediction** — XGBoost classifier predicting candidate openness to contact with urgency flags
- **Behavioral Signal Analysis** — Keyword + numeric fusion scoring across 6 soft-skill dimensions (collaboration, problem-solving, ownership, etc.)
- **Market Insights** — Supply/demand ratio, competition index, Holt-Winters 3-month forecasting, and opportunity scoring by skill cluster and location

## Screenshots

<!-- TODO: Add screenshots -->
| Page | Preview |
|------|---------|
| Candidate Discovery & Ranking | _— add screenshot —_ |
| Candidate Detail & SHAP Explainability | _— add screenshot —_ |
| Dashboard Analytics | _— add screenshot —_ |
| Recruiter Copilot Chat | _— add screenshot —_ |

## Tech Stack

### Backend
| Category | Technologies |
|----------|-------------|
| API Framework | FastAPI, Uvicorn, Pydantic |
| ML Models | XGBoost (Regressor + Classifier), scikit-learn (KMeans, PCA, Isolation Forest, DBSCAN, LinearRegression) |
| NLP & Embeddings | Sentence-Transformers (`all-MiniLM-L6-v2`), spaCy (`en_core_web_sm`), HuggingFace Transformers (BART) |
| Vector Search | FAISS (`IndexFlatIP`) |
| Explainability | SHAP (TreeExplainer) |
| LLM | Groq API (`openai/gpt-oss-120b` by default) |
| Time Series | statsmodels (Holt-Winters Exponential Smoothing) |
| Data Processing | Pandas, NumPy, Joblib, imbalanced-learn (SMOTE) |

### Frontend
| Category | Technologies |
|----------|-------------|
| Framework | React 19, TypeScript 6, Vite 8 |
| Routing | React Router v7 |
| Styling | Tailwind CSS 3 |
| Charts | Recharts |
| Icons | Lucide React |

### Storage
| Item | Format |
|------|--------|
| Account datasets and jobs | SQLite |
| Optional reference dataset | JSONL |
| Optional trusted model checkpoints | Joblib/Pickle (.pkl) |
| Ranking and Copilot indexes | FAISS in memory, built from the active pool |

## Architecture Diagram

```
┌──────────────────────────────────────────────────────────────────┐
│                     Frontend (React + TypeScript)                 │
│                                                                  │
│  ┌──────────────┐  ┌──────────┐  ┌──────────┐  ┌────────────┐  │
│  │  Candidate   │  │Dashboard │  │Shortlist │  │  Copilot   │  │
│  │  Discovery   │  │  Page    │  │  Page    │  │  Chat UI   │  │
│  └──────┬───────┘  └──────────┘  └──────────┘  └──────┬─────┘  │
└─────────┼──────────────────────────────────────────────┼────────┘
          │           REST API (JSON)                     │
┌─────────▼──────────────────────────────────────────────▼────────┐
│                      Backend (FastAPI)                            │
│                                                                  │
│  ┌─────────────────┐  ┌─────────────────┐  ┌──────────────────┐ │
│  │  Ranking Module  │  │  JD Skill       │  │  Hidden Gem      │ │
│  │                  │  │  Extractor      │  │  Detector        │ │
│  │  SBERT + FAISS  │  │  spaCy + BART   │  │  IsolationForest │ │
│  │  XGBoost → score │  │  regex taxonomy │  │  + DBSCAN + rule │ │
│  │  + dim blend    │  │  → skills/level │  │  → gem_score     │ │
│  └────────┬────────┘  └─────────────────┘  └──────────────────┘ │
│           │                                                      │
│  ┌─────────────────┐  ┌─────────────────┐  ┌──────────────────┐ │
│  │  Talent Twin     │  │  Recruitability │  │  Copilot (RAG)   │ │
│  │                 │  │  Predictor      │  │                  │ │
│  │  KMeans → arch  │  │  XGBoost Class  │  │  SBERT + FAISS   │ │
│  │  Cosine Sim     │  │  + SMOTE        │  │  + Groq LLM      │ │
│  │  → twins/bench  │  │  → prob/label   │  │  → answer        │ │
│  └─────────────────┘  └─────────────────┘  └──────────────────┘ │
│                                                                  │
│  ┌─────────────────┐  ┌─────────────────┐  ┌──────────────────┐ │
│  │  Market Insights │  │  Behavioral     │  │  SHAP            │ │
│  │                 │  │  Signals        │  │  Explainability  │ │
│  │  Holt-Winters   │  │  keyword+numeric│  │  TreeExplainer   │ │
│  │  LinReg trend   │  │  → 6 dimensions │  │  → drivers/detr  │ │
│  │  → forecast     │  │  → scores       │  │  → global imp    │ │
│  └─────────────────┘  └─────────────────┘  └──────────────────┘ │
│                                                                  │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │  Data Layer                                                │   │
│  │  JSONL → 14 ML features → Batch Score (XGBoost) →         │   │
│  │  → Encode (SBERT) → FAISS Index (in-memory)               │   │
│  └──────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────┘
```

## Optional reference dataset and model artifacts

To offer an administrator-supplied reference pool to accounts without an upload, set `SKILLORBIT_CANDIDATES_PATH` to a trusted candidate JSONL file. An active account upload takes precedence. Keep this setting unset for an upload-only deployment.

Trusted model checkpoints can be placed in `skillorbit-backend/ml` as `candidate_success_model.pkl` and `recruitability_model.pkl`. Keep uploaded candidate data and user-supplied files out of that directory.

## Live Demo

<!-- TODO: Add live demo link -->
[Live Demo](https://skill-oribit-2.vercel.app/)

## Contributors

- [Harsh Gahankar](https://github.com/harshgahankar)
- [Hansa Gusaiwal](https://github.com/hansagusaiwal)
- [Roshni Gupta](https://github.com/hansagusaiwal)

---

Built with FastAPI, React, XGBoost, SentenceTransformers, FAISS, and Groq.
