# VoltCheck: project instructions

Read this file first. It applies to every task in this repo.

## What we are building

A free web app that works like a health checkup for a used electric vehicle's battery. A buyer enters simple battery and usage details (no specific car model needed). The app returns:

1. A battery health score with an honest range (e.g. 82%, likely 78-86%)
2. Real-world driving range for hot/cool days and city/highway driving
3. A verdict: BUY, NEGOTIATE or AVOID, with a suggested price discount
4. A shareable one-page report

It is an online hackathon project (problem: "Used EV battery health and real-world range estimator"). Team of 2. Submission deadline: 20 December. Judges open a link, watch a short video, and skim the repo.

## Read order

Load only what the task needs.

| Task | Read |
|---|---|
| Anything | `docs/prd.md` |
| API, model, backend | `docs/architecture.md` |
| Any UI work | `docs/design-principles.md` then `docs/design.md` |
| Writing or running tests | `docs/test.md` |
| Starting a new work session | `docs/prompts.md` |
| Branching, commits, pull requests, conflicts | `docs/git-workflow.md` |
| Training the ML model (local, VS Code) | `ml/train_prompt_local.txt` |
| Starting a session with an AI agent | `docs/master-prompt.md` (or `docs/master-prompt-all-in-one.md`) |

## Hard rules

- **No authentication, no accounts, no database.** Shareable reports encode the result in the URL.
- **Free tier only.** Frontend on Vercel, backend on Hugging Face Spaces or Render, training in Colab or Kaggle.
- **English only.** No translations.
- **The API contract in `docs/architecture.md` is the source of truth.** Never change field names or shapes without updating that file first. Both people depend on it.
- **Keep business logic out of route handlers.** Range, pricing and verdict logic live in `backend/app/services/`.
- **All tunable numbers live in one config file** (`backend/app/config.py`). No magic numbers in logic code.
- **Be honest in the UI and README.** Training data is lab data. Real-world adjustments are modeled assumptions. Say so.
- **UI palette: dark green and amber only.** No blue, no purple, no gradients, no glassmorphism, no rounded corners, no emoji icons. Full rules in `docs/design-principles.md`.
- **Copy sounds like a person, not a brochure.** See the tone section in `docs/design-principles.md`.
- **Git:** work on a branch named `part/short-task`, never commit straight to `main`, use `type(scope): message` commits, stage only your own folder. Details in `docs/git-workflow.md`.

## Repo layout

```
voltcheck/
├── AGENTS.md
├── README.md
├── docs/            prd, design-principles, architecture, design, test, prompts, git-workflow, colab-ml-prompt
├── ml/              Part A: data prep and training (notebooks + src)
│   ├── data/raw, data/processed
│   ├── notebooks/
│   ├── src/         features.py, train.py, evaluate.py
│   └── models/      *.joblib
├── backend/         Part A: FastAPI service
│   ├── app/         main.py, config.py, schemas.py, routes/, services/, models/
│   ├── tests/
│   └── Dockerfile
└── frontend/        Part B: Next.js (App Router) + Tailwind
    ├── app/         layout.tsx, page.tsx, check/, report/
    ├── components/
    └── lib/         api.ts, types.ts, encodeReport.ts, exportReport.ts
```

## Working in parts

Two people work in parallel.

- **Part A (backend + ML):** may edit `ml/`, `backend/`. Must not edit `frontend/`.
- **Part B (frontend):** may edit `frontend/`. Must not edit `ml/` or `backend/`.
- **Shared:** `docs/` and this file. Tell the other person before changing the API contract.
- Part B builds against `frontend/lib/mockResponse.ts` (matches the contract) until the real API is live.

## Commands

```
# backend
cd backend && pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
pytest

# frontend
cd frontend && npm install
npm run dev
npm run build
```

Frontend reads the API base URL from `NEXT_PUBLIC_API_URL`.

## Definition of done (per task)

- Matches the contract and the design docs
- Runs locally with the commands above
- Relevant tests in `docs/test.md` pass
- No new dependencies unless the task needs them
- No secrets committed. `.env.local` is gitignored
