---
name: git-workflow
description: Git setup and daily commands for two people working on VoltCheck in parallel. Branching, commits, pull requests, conflicts, ignore rules, submission tag.
use_when: Setting up the repo, starting a task, committing, merging, fixing a conflict, or preparing the final submission.
---

# Git workflow (2 people, 7 days)

Keep it simple. One repo, `main` always works, everything else happens on short branches.

## Why this works with few conflicts

Part A only edits `ml/` and `backend/`. Part B only edits `frontend/`. The shared files are `docs/` and `AGENTS.md`. If you stick to that, you will almost never touch the same file.

## 1. One-time setup

**Person A (creates the repo)**

```bash
# create an empty repo on GitHub first (no README), then:
cd voltcheck
git init
git branch -M main
git add .
git commit -m "chore: add project docs and instructions"
git remote add origin https://github.com/<A-username>/voltcheck.git
git push -u origin main
```

On GitHub: Settings, Collaborators, add Person B.

**Person B (joins)**

```bash
git clone https://github.com/<A-username>/voltcheck.git
cd voltcheck
```

**Both: set your identity once**

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

## 2. Branch rules

- `main` is the working version. Never commit straight to it after day one.
- One branch per task, named `part/short-task`:

| Branch | Owner |
|---|---|
| `backend/api-skeleton` | A |
| `ml/train-quantile-models` | A |
| `frontend/home-page` | B |
| `frontend/report-gauge` | B |
| `docs/contract-change` | whoever changes the contract |

Keep branches short-lived. Merge back the same day if you can.

## 3. Daily loop

```bash
# 1. start the day from the latest main
git checkout main
git pull origin main

# 2. start a task
git checkout -b frontend/home-page

# 3. work, then check what changed
git status
git diff

# 4. stage only your folder (avoids dragging in stray files)
git add frontend/

# 5. commit with a clear message
git commit -m "feat(frontend): add home page hero and ticker"

# 6. stay up to date with main before pushing
git fetch origin
git rebase origin/main        # or: git merge origin/main

# 7. push the branch
git push -u origin frontend/home-page
```

Then open a Pull Request on GitHub into `main`. The other person takes a quick look, then merge with "Squash and merge" or "Merge". After merging:

```bash
git checkout main
git pull origin main
git branch -d frontend/home-page
```

Commit often, push at least at the end of every work session. Do not sit on a day of unpushed work.

## 4. Commit message format

`type(scope): short description`

| Type | Use for |
|---|---|
| `feat` | new feature |
| `fix` | bug fix |
| `docs` | docs only |
| `test` | tests |
| `chore` | setup, config, dependencies |
| `style` | formatting, no logic change |

Examples:

```
feat(backend): add /predict endpoint with contract schema
feat(ml): train quantile models and save joblib files
fix(frontend): stop gauge counting past the score
docs: update api contract with remaining_life field
```

## 5. Changing the API contract

The contract in `docs/architecture.md` binds both of you.

```bash
git checkout -b docs/contract-add-field
# edit docs/architecture.md (and backend/schemas.py or frontend/lib/types.ts as needed)
git add docs/ backend/ frontend/lib/types.ts
git commit -m "docs: add field X to /predict response"
git push -u origin docs/contract-add-field
```

Message the other person before merging. Merge only after they say OK.

## 6. Fixing a conflict

```bash
git fetch origin
git rebase origin/main
# Git stops and lists conflicted files. Open each one, find <<<<<<<, =======, >>>>>>>,
# keep the right version, delete the markers, then:
git add <file>
git rebase --continue
```

If it gets messy and you want out: `git rebase --abort` and ask your teammate. If you used merge instead of rebase: fix the files, `git add`, then `git commit`.

## 7. Handy commands

```bash
git status                       # what changed
git log --oneline --graph -15    # recent history
git diff origin/main             # difference from remote main
git stash                        # park unfinished work
git stash pop                    # bring it back
git restore <file>               # throw away uncommitted changes to a file
git branch -a                    # list branches
git checkout <branch>            # switch branch
git pull origin main             # update main
```

Undo the last commit but keep the changes:

```bash
git reset --soft HEAD~1
```

Never force-push (`git push --force`) to `main`. Use `--force-with-lease` only on your own branch, and only if you know why.

## 8. `.gitignore` (put in the repo root)

```gitignore
# python
__pycache__/
*.pyc
.venv/
venv/
.pytest_cache/
.ipynb_checkpoints/

# node
node_modules/
.next/
out/

# env and secrets
.env
.env.*
!.env.example

# data (do not commit big raw datasets)
ml/data/raw/
ml/data/processed/*.csv

# os and editor
.DS_Store
Thumbs.db
.vscode/
.idea/
```

Notes:

- The three small `.joblib` model files in `ml/models/` and `backend/app/models/` are OK to commit so the deploy works. Keep them small.
- Add a short note in the README on where to download the raw dataset instead of committing it.
- Add `frontend/.env.example` with `NEXT_PUBLIC_API_URL=http://localhost:8000` so setup is obvious.

## 9. Before you submit

```bash
git checkout main
git pull origin main
git tag -a v1.0-submission -m "Hackathon submission"
git push origin v1.0-submission
```

Check on GitHub that:

- [ ] The repo is public (or shared with the organizers if they asked)
- [ ] `main` has the final code and the README is filled in
- [ ] No `.env` file or secrets are in the history
- [ ] The tag exists

If a secret was committed by accident, rotate it first, then clean the history. Deleting the file in a new commit is not enough.
