# REST API reference

Interactive docs (OpenAPI/Swagger) are served at **`http://localhost:8000/docs`** when the backend runs.
All endpoints except auth config/register/login, plans, health and the payment webhook require `Authorization: Bearer <token>`: the Supabase access token (verified via JWKS: signature, issuer, audience, expiry) or, with local auth, the app's own JWT.
Errors use standard status codes with `{"detail": ...}`; plan limits return **402** with
`{"detail": {"code": "pro_required" | "quota_exceeded" | "limit_reached", "feature": ..., "message": ...}}`.

## Authentication
| Method | Path | Description |
|---|---|---|
| GET | `/api/auth/config` | public: `{provider: "supabase", supabase_url, supabase_anon_key}` or `{provider: "local"}` |
| POST | `/api/auth/register` | local auth only: `{email, password, full_name}` → JWT (201). With Supabase, sign-up happens in supabase-js (confirmation e-mail) |
| POST | `/api/auth/login` | `{email, password}` → JWT. Rate-limited |
| POST | `/api/auth/logout` | revokes the current token (204) |
| GET | `/api/auth/me` | profile + subscription summary |
| PUT | `/api/auth/me` | update name / target role / company / experience level |
| POST | `/api/auth/change-password` | `{current_password, new_password}` |
| DELETE | `/api/auth/me` | delete account, files and all data (204) |

## Resumes
| Method | Path | Description |
|---|---|---|
| POST | `/api/resumes/upload` | multipart `file` (PDF/DOCX ≤ 5 MB), optional `title`. 422 codes: `unsupported_type`, `empty_file`, `corrupt_file`, `encrypted_file`, `empty_document`, `ocr_required` |
| GET | `/api/resumes` | list |
| GET | `/api/resumes/{id}` | parsed data, warnings, raw text, detected domain |
| PUT | `/api/resumes/{id}` | user corrections (contact, summary, skills, education, experience, projects…) |
| GET | `/api/resumes/{id}/file` | download the original file |
| DELETE | `/api/resumes/{id}` | delete resume, file, versions and analyses |

## Job descriptions & analysis
| Method | Path | Description |
|---|---|---|
| POST | `/api/jobs/analyze?save=bool` | parse a JD: title, required/preferred skills, years, education, responsibilities, TF-IDF keywords |
| GET | `/api/jobs`, `/api/jobs/{id}` | saved JDs |
| POST | `/api/analysis/analyze` | `{resume_id, job_description, job_title?, company?, version_id?}` → full explainable analysis (counts toward the Free quota) |
| GET | `/api/analysis/history` | recent analyses (Free plan shows the latest 5) |
| GET | `/api/analysis/{id}` | stored analysis |
| DELETE | `/api/analysis/{id}` | delete |

Analysis response (abridged): `ats{overall, rating, breakdown[], penalties[], disclaimer}`, `semantic{score, method}`,
`skills{required{matched, missing, partial}, preferred{…}}`, `keywords{found, missing}`, `experience`, `education`,
`structure{score, checks[]}`, `domain{label, group, top[]}`, `suggestions[]`, and for Pro: `fit_prediction`, `evidence[]`, `features`.

## Optimizer & versions
| Method | Path | Description |
|---|---|---|
| POST | `/api/optimizer/rewrite` | `{bullet, resume_id, analysis_id? \| job_description?}` → guarded alternatives + rejected ones with reasons |
| GET | `/api/optimizer/template/{resume_id}` | editable structured document from the parsed resume |
| POST | `/api/optimizer/save-version` | save a version (Free: 2) |
| GET | `/api/optimizer/versions` | list (`?resume_id=`) |
| GET / PUT / DELETE | `/api/optimizer/versions/{id}` | read / edit / delete |
| GET | `/api/optimizer/versions/{id}/download?format=pdf\|docx\|txt` | ATS-friendly export |
| POST | `/api/optimizer/versions/compare` | diff, skill differences, optional ATS for a JD |

## Applications & dashboard
| Method | Path | Description |
|---|---|---|
| POST / GET | `/api/applications` | create (Free: 25) / list |
| GET / PUT / DELETE | `/api/applications/{id}` | detail (incl. status history) / update / delete |
| POST / DELETE | `/api/applications/{id}/notes[/{note_id}]` | notes |
| POST / DELETE | `/api/applications/{id}/interviews[/{iid}]` | interviews (adding one moves the application to *interview*) |
| GET | `/api/dashboard/analytics` | stats, funnel, trend (MySQL stored procedures), upcoming interviews; Pro: missing-skill and component analytics |

## Subscriptions & payments
| Method | Path | Description |
|---|---|---|
| GET | `/api/subscriptions/plans` | plans, feature matrix, active payment provider |
| GET | `/api/subscriptions/current` | status (`free`, `pro_active`, `pro_expired`, `payment_pending`, `cancelled`), period, entitlements & usage |
| POST | `/api/subscriptions/cancel` | cancel at period end |
| POST | `/api/payments/create-order` | `{plan_code}` → gateway order (Razorpay Orders API) |
| POST | `/api/payments/verify` | `{razorpay_order_id, razorpay_payment_id, razorpay_signature}`: HMAC check + gateway confirmation → Pro. Idempotent |
| POST | `/api/payments/failed` | record a checkout failure |
| POST | `/api/payments/webhook` | Razorpay webhook (`X-Razorpay-Signature`, idempotent by `X-Razorpay-Event-Id`): `payment.captured`, `order.paid`, `payment.failed`, `refund.processed` |
| GET | `/api/payments/history` | payment history |
| GET | `/api/payments/{id}/receipt` | PDF receipt |
| POST | `/api/payments/{id}/refund` | admin only |
| POST | `/api/payments/dev/simulate` | **development only**: signs a simulated checkout response (404 with real Razorpay) |

## Pro career assistant (402 unless Pro)
Body for all: `{resume_id, target_role, target_company?, experience_level?, job_description?}`

| Method | Path | Description |
|---|---|---|
| GET | `/api/pro/meta` | companies, roles, data sources, official careers pages |
| POST | `/api/pro/project-recommendations` | ranked catalogue projects + optional AI-generated ideas, with "why for you" and coverage gain |
| POST | `/api/pro/company-optimization` | actual requirements (JD) vs market signals (postings), gaps, competencies, tailored edits |
| POST | `/api/pro/career-gap-analysis` | coverage by category, missing skills, project/experience/education/presentation gaps, action plan |
| POST | `/api/pro/skill-roadmap` | prioritised roadmap (high / medium / optional) stored as trackable items |
| POST | `/api/pro/resume-optimization` | summary/bullets/skills tailoring with before/after and guard results |
| GET | `/api/pro/reports[/{id}]` | saved reports |
| PATCH | `/api/pro/roadmap-items/{id}` | `{status: todo\|in_progress\|done}` |
| GET / POST / PATCH / DELETE | `/api/pro/saved-projects[/{id}]` | saved project ideas and their progress |

## System
| GET | `/api/system/health` | status, model readiness, DB dialect, LLM provider, payment provider |
|---|---|---|
| GET | `/api/system/models` | every artifact: loaded/error, algorithm, metrics |
