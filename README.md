# ResumeIQ: AI Resume Analyzer & ATS Optimizer

A full-stack career-assistance platform that analyses resumes against job descriptions with **real NLP and machine
learning**, produces an explainable *estimated* ATS compatibility score, rewrites bullets with generative AI under a
fabrication guard, tracks applications, and offers a paid **Pro** AI career assistant (Razorpay).

| Layer | Technology |
|---|---|
| Frontend | **React 19 + Motion** (Vite, React Router): page-transition curtains, an interactive particle orb, scroll-linked reveals, light/dark themes, dependency-free SVG charts |
| Backend | **Python, FastAPI**, Pydantic |
| Auth | **Supabase Auth** (sign-up confirmation and password-reset e-mails; JWT verified server-side via JWKS), built-in bcrypt + JWT fallback |
| Database | **PostgreSQL (Supabase)** via SQLAlchemy 2 + psycopg 3 + Alembic; **PL/pgSQL functions, a procedure, triggers, views** and an optional pg_cron job in `database/postgres/` (MySQL variant in `database/mysql/`) |
| NLP | spaCy (tokenizer, NER, PhraseMatcher), NLTK (stop-words, WordNet lemmatiser), regex, 430-skill taxonomy |
| ML | scikit-learn, XGBoost, gensim Word2Vec, Sentence-Transformers, TF-IDF, joblib artifacts |
| Generative AI | Configurable provider: Anthropic Claude (`claude-opus-5-5`, default), OpenAI, or deterministic rule-based fallback |
| Payments | Razorpay Orders API + Checkout.js, HMAC signature verification, idempotent webhooks |
| Documents | PyMuPDF, python-docx (parsing), ReportLab / python-docx (export) |

> **The ATS score is an estimate from this application's own models.** Employers use proprietary ATS software whose
> scoring is not public; real results will differ.

---

## 1. Features

**Free plan**: PDF/DOCX upload and parsing (contact, summary, education, experience with dates, projects, skills,
certifications), corrections UI, job-description analyzer, estimated ATS score with a weighted breakdown, matched /
missing / partially-matched skills, keyword coverage, structure checks, prioritised suggestions, AI bullet rewriting (5 per
month), 2 resume versions with PDF/DOCX export, application tracker (kanban + table, notes, interviews, status history),
dashboard.

**Pro plan**: personalised project recommendations ranked against the user's measured skill gaps, company- and
role-specific optimisation (actual JD requirements vs market signals from 785k real postings), career gap analysis with a
radar chart, "Build My Profile for My Dream Company" roadmap (high / medium / optional) with progress tracking, AI resume
tailoring with before/after review, ML fit prediction, requirement-by-requirement semantic evidence, unlimited usage,
advanced analytics. Limits live in `backend/app/core/plans.json` and are enforced server-side.

## 2. Machine learning at a glance

Full, auto-generated results: **[docs/ML_REPORT.md](docs/ML_REPORT.md)**. Notebooks: `ml/notebooks/01…06`.

| Task | Data | Candidates | Selected (by validation) |
|---|---|---|---|
| Resume domain classification (43 classes) | Resume Atlas (MIT) | Logistic Regression, Multinomial NB, Complement NB, Linear SVM, Random Forest, XGBoost | XGBoost, test macro-F1 ≈ 0.86 |
| Resume ↔ JD similarity | resume-job-description-fit labels | Skill Jaccard, TF-IDF, Word2Vec (trained), 3 Sentence-Transformers, hybrid | Hybrid TF-IDF + bge-small (largest model was *not* best) |
| Skill extraction | 34 hand-annotated snippets | naive substring, regex dictionary, spaCy NER, full extractor | Full extractor, F1 ≈ 0.91 |
| Job-fit (No / Potential / Good) | resume-job-description-fit | Logistic Regression, Random Forest, Gradient Boosting, XGBoost | see ML report (≈ 2× the majority baseline) |
| ATS weights | same labels + synthetic robustness set | default 30/15/20/15/10/5/5 vs Dirichlet search | tuned weights (better on held-out test) |

No regression model is trained (no meaningful continuous target exists) and nothing predicts "hiring probability".

**Artifact flow.** `python ml/scripts/train_all.py` trains everything and writes `models/*.pkl`, `models/word2vec.kv`,
`models/sbert/` and `models/model_metadata.json` (SHA-256, sizes, metrics, library versions). At startup FastAPI loads
them once through `backend/app/ml/registry.py`, which **refuses any pickle whose hash doesn't match the metadata**,
reports missing or corrupt files, and degrades explicitly (e.g. TF-IDF similarity if the Sentence-Transformer is missing).
Models are never trained at request time.

## 3. Datasets and licensing

| Dataset | Licence | Use |
|---|---|---|
| [Resume Atlas](https://huggingface.co/datasets/ahmedheakl/resume-atlas) (Heakl et al., 2024) | MIT | classification, TF-IDF / Word2Vec corpus |
| [resume-job-description-fit](https://huggingface.co/datasets/cnamuangtoun/resume-job-description-fit) | not stated: academic, non-commercial use only | similarity evaluation, fit classifier, ATS weight validation |
| [data_jobs](https://huggingface.co/datasets/lukebarousse/data_jobs) (Luke Barousse) | Apache-2.0 | role / company skill frequencies for Pro |
| Synthetic resume variants (`ml/datasets/synthetic/`) | project | 30 variants × PDF/DOCX/TXT generated from 4 real resumes supplied by the project owner, **pseudonymised**, nothing invented (except the deliberately keyword-stuffed negatives). Used for demos, tests and robustness checks, **never for training**. Originals stay in the git-ignored `ml/datasets/private/`. |
| Skill annotation set (`ml/datasets/annotations/skill_gold.json`) | project | evaluation only |
| Project catalogue / certifications / interview topics (`backend/app/data/`) | project (curated reference content) | Pro recommendations; ranked per user |

## 4. Setup (Windows, macOS or Linux)

Prerequisites: Python 3.11, Node.js 20.19+ (builds the React frontend), a Supabase project (or any PostgreSQL 14+).

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r backend/requirements.txt
python -m spacy download en_core_web_sm
python -c "import nltk; [nltk.download(p) for p in ('stopwords','wordnet','omw-1.4','punkt_tab')]"
copy .env.example .env            # then edit .env (macOS/Linux: cp)
```

> Windows tip: if the project path is very long, create the virtual environment in a short path (e.g. `C:\venvs\ats`).
> Some compiled packages (spaCy/thinc) fail to load from paths near the 260-character limit.

### 4.1 Supabase: sign-in e-mails and PostgreSQL

Follow **[docs/SUPABASE.md](docs/SUPABASE.md)**. In short:

1. Create a Supabase project and put `SUPABASE_URL`, `SUPABASE_ANON_KEY` and the Postgres `DATABASE_URL` in `.env`.
2. Create the tables (Row Level Security on), PL/pgSQL functions, triggers, views and plans:
   ```bash
   python backend/scripts/setup_database.py
   ```
   (or paste `database/postgres/01_schema.sql`, `02_routines.sql`, `03_seed.sql` into the Supabase SQL editor,
   or run `cd backend && alembic upgrade head`).
3. In Supabase → Authentication: set the Site URL / redirect URL (`http://localhost:8000/auth.html`), keep
   *Confirm email* on, and add custom SMTP for real users (the built-in sender is for testing only).

Sign-up then sends a real confirmation e-mail; "Forgot password?" sends a reset link. Without Supabase settings the app
uses its built-in login and a local SQLite file. A MySQL variant of the schema and stored procedures is kept in
`database/mysql/`. See [docs/DATABASE.md](docs/DATABASE.md).

### 4.2 Data and models

```bash
python ml/scripts/download_datasets.py       # ~350 MB into ml/datasets/raw/
python ml/scripts/train_all.py               # trains + evaluates + exports every artifact (GPU optional)
python ml/scripts/make_report.py             # regenerates docs/ML_REPORT.md
python ml/scripts/generate_resume_variants.py   # (optional) rebuilds the synthetic variant set
```

### 4.3 Run

```bash
python backend/scripts/run_dev.py            # builds frontend/ if needed, then starts the API on :8000
python backend/scripts/run_dev.py --sqlite   # offline demo: SQLite + built-in login, never touches Supabase
```

Open **http://localhost:8000** (app) and **http://localhost:8000/docs** (API docs). The backend serves the built React
app from `frontend/dist`, so no separate web server is needed. To build it by hand: `cd frontend && npm ci && npm run build`.

For live frontend editing run `npm run dev` in `frontend/` and open **http://localhost:5173**; Vite forwards `/api`
to the backend on :8000.

**Motion in the UI.** Page changes inside the app use a curtain that wipes across the content area with a bowed edge and
names the page you're going to; signing in and out uses a staggered full-screen wipe. The landing page has a particle
orb that gathers as you scroll while the statement next to it reveals word by word, and the same orb spins while an
analysis runs. A **Create** button in the top bar expands into a grid of actions. Everything respects
`prefers-reduced-motion`; add `?nomotion` to any URL to skip animations (useful for screenshots).

### 4.4 Generative AI (optional)

Set `ANTHROPIC_API_KEY` (default provider, model `claude-opus-5-5`), or `LLM_PROVIDER=gemini` + `GEMINI_API_KEY` (model `gemini-3.8-flash`), or `LLM_PROVIDER=openai` + `OPENAI_API_KEY`. Without
a key, a deterministic rule-based rewriter is used and labelled as such in the UI. All outputs pass the fabrication guard
(`backend/app/services/rewriter.py`): no new numbers, metrics or technologies that aren't already in the resume.

### 4.5 Payments

* **Development without keys:** a clearly labelled *test checkout* simulates the Razorpay step. Its response is
  HMAC-signed and verified by the backend exactly like a real payment. It is refused when `APP_ENV=production`.
* **Razorpay test/live:** set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`. The frontend opens
  Razorpay Checkout; the backend verifies the signature, re-fetches the payment from Razorpay (status + amount) and only
  then activates Pro. Webhook URL: `POST /api/payments/webhook` (events `payment.captured`, `order.paid`,
  `payment.failed`, `refund.processed`), de-duplicated by event id.
* Prices are configured with `PRO_MONTHLY_PRICE` / `PRO_YEARLY_PRICE` (paise). Subscriptions don't auto-renew; buying
  another period stacks on the current one; cancelling keeps Pro until the period ends; refunds (admin) revoke Pro.

## 5. Notebooks

```bash
python ml/notebooks/build_notebooks.py --execute
```

| Notebook | Content |
|---|---|
| `01_resume_dataset_analysis` | loading, missing values, duplicates/label conflicts, class distribution, EDA of all datasets |
| `02_resume_classification` | preprocessing, TF-IDF, 6 algorithms with CV tuning, comparison, confusion matrix, reports, export `.pkl` |
| `03_nlp_skill_extraction` | cleaning, tokenisation, lemmatisation, NER, phrase matching, ambiguity rules, keywords, evaluation |
| `04_resume_job_similarity` | TF-IDF, Word2Vec, 3 Sentence-Transformers, hybrid, evaluation vs human labels, selection |
| `05_ats_scoring_engine` | feature engineering, weighted score, weight validation, robustness, fit classifier (4 models) |
| `06_model_comparison_and_export` | consolidated comparison, metadata, loading with the backend registry, inference, tamper check |

## 6. Tests

```bash
python -m pytest tests -q
```

`test_nlp.py` (parsing incl. corrupt/scanned files, preprocessing, skills, resume/JD parsing), `test_ml.py` (artifact
loading and hash refusal, classification, similarity ordering, fit, ATS range/ranking/re-normalisation, fabrication
guard), `test_api.py` (auth, isolation, analysis, optimizer, versions, tracker, payments incl. forged signatures,
idempotency, webhooks, refunds, Pro gating and workflows, DB constraints), `test_frontend.py` (the SPA is served for client
routes, /api 404s stay JSON, every API call in the React code exists in the backend, the production build succeeds), `test_supabase_auth.py` (token verification incl. forged / expired /
wrong-issuer tokens, user provisioning, session revocation), `test_postgres_routines.py` (PL/pgSQL functions, triggers, views
and RLS on a real PostgreSQL: `pgserver` or `POSTGRES_TEST_URL`), `test_mysql_routines.py` (MySQL variant; skipped unless configured).
Run the whole API suite on PostgreSQL with `TEST_DATABASE_URL=postgresql+psycopg://.../empty_db python -m pytest tests`.

## 7. Project structure

```
backend/app/        api/ (routes) · core/ (config, security, plans.json) · database/ (session, procedures bridge)
                    models/ (ORM) · schemas/ · services/ (analysis, rewriter, pro, payments, llm, export)
                    ml/ (registry, similarity, features, ats, predict) · nlp/ (parsers, skills, taxonomy) · data/
backend/migrations/ Alembic (0001 tables, 0002 PL/pgSQL or MySQL stored programs + RLS)
frontend/           React app (Vite): src/pages/* · src/components/ (Curtains, ParticleOrb, ScrollWordReveal, CreateMenu,
                    Shell, Charts) · src/lib/ (api, auth, session, ui-store, checkout) · src/styles/ · dist/ (build, git-ignored)
database/postgres/  schema (RLS) · PL/pgSQL routines · seed · pg_cron · examples   database/mysql/  MySQL variant
ml/                 datasets/ · notebooks/ · training/ · scripts/ · evaluation/ (reports, figures)
models/             exported artifacts + model_metadata.json
tests/  docs/       ML_REPORT.md · DATABASE.md · API.md
```

## 8. Security & privacy

bcrypt password hashing; short-lived JWTs with server-side revocation on logout; per-user data isolation on every query;
rate-limited auth endpoints; upload type/size validation; pickles loaded only after SHA-256 verification; secrets only
from environment variables; payment signatures verified server-side and card data never stored (sanitised gateway
payloads); database triggers prevent hand-editing a user into Pro; Row Level Security keeps Supabase's public REST API
away from application tables; Supabase tokens are verified for signature, issuer, audience and expiry; account deletion
removes files and all rows (and the Supabase auth user when a service key is configured).

## 9. Limitations

* The fit labels are coarse and noisy, so similarity and fit models show modest correlations (reported honestly).
  The ATS score combines several signals for that reason.
* Resume Atlas text is pre-processed by its authors (lower-cased, punctuation removed) and predates many modern tools, a
  domain shift from today's raw resumes. On the 30 unseen synthetic variants the domain classifier's top guess is a
  technology category for about two thirds of them; one profile with an agriculture-marketplace project is labelled
  *Agriculture* (notebook 06). The UI shows the top 3 with a caveat, and the domain doesn't affect the ATS score.
* The skill evaluation set is small and single-annotator; the taxonomy covers ~74% of annotated mentions.
* Market data covers 2023 data/software postings; company insights exist only where postings exist and are labelled as inferred.
* OCR is not built in: scanned PDFs are detected and the user is asked for a text-based file.
