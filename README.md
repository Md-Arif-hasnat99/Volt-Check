# VoltCheck

A health checkup for a used electric vehicle's battery. Enter a few details, get a health score with an honest range, real-world driving range, and a Buy / Negotiate / Avoid verdict with a price suggestion.

Built for an online hackathon. Problem: used EV battery health and real-world range estimator.

- Live demo: _add link_
- Demo video: _add link_

## How it works

_Fill in at the end (see docs/prompts.md, step S1)._

## Data and honest limitations

_State the dataset, its license, MAE vs baseline, and that real-world adjustments are modeled assumptions._

## Run locally

```
# backend
cd backend && pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# frontend
cd frontend && npm install
npm run dev
```

Set `NEXT_PUBLIC_API_URL` in `frontend/.env.local`.

## Docs

Project docs live in `docs/`: prd, design-principles, architecture, design, test, prompts, git-workflow, master-prompt, colab-ml-prompt.
