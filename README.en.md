# learn-memory

[English](README.en.md) | [中文](README.md)

> A learning-memory coach you can plug into any agent — general-purpose knowledge cards + forgetting-curve scheduling + AI quizzing and grading.

**You do the learning. It remembers when you should review.**

Vocabulary, concepts, code APIs, textbook material — any field. The agent is your coach: it quizzes you, grades your recall, and explains instantly when you're wrong. Review dates are scheduled deterministically by SM-2 and stored in a local SQLite file.

## Why not existing apps?

| | Vocabulary apps | Anki | learn-memory |
|---|---|---|---|
| Content | Built-in word lists only | Anything, but you make cards and grade yourself | **Anything — the AI makes cards, quizzes you, grades you, explains** |
| Interaction | Multiple choice | Flip and self-rate | **Conversational: like a real coach testing you** |
| Integration | Closed app | Closed app | **Plug into any MCP agent** |
| Data | Vendor servers | Local | **Local SQLite, always yours** |

## Features

- 🧠 **SM-2 spaced repetition** — the classic algorithm, executed deterministically; FSRS upgrade path built in
- 🔁 **Learning steps** — a wrong answer on a new card re-tests it in 10 minutes (up to 3 times a day) before it joins the day-based queue
- 🎯 **Server-enforced new-card budget** — the daily new-card cap is computed from the profile minus what you already learned today, not left to the agent's self-discipline
- 🤖 **Works with any MCP agent** — Claude Code / Hermes / Cursor / any MCP-capable client
- 💬 **AI as coach** — quizzes on the spot, grades 0-5, explains mistakes immediately, occasionally asks "why?"
- 📦 **Local-first** — no cloud, no account, no telemetry; backup = copy one file
- 🔁 **JSON import/export** — your data follows you across agents and devices

## How it works

```
┌──────────────┐    MCP (stdio)    ┌────────────────┐
│  any agent   │ ←──────────────→ │   server.py    │
│ (Claude Code │                  │  ├─ due_get    │──→ SQLite
│  Hermes …)   │                  │  ├─ review     │    data/learn.db
└──────┬───────┘                  │  └─ stats      │
       │ SKILL.md (teaching method)└────────────────┘
       ▼
  quiz → user answers → grade (0-5) → explain → schedule update
```

Division of labor: **SKILL.md owns the teaching method** (when to quiz, how to phrase, how to grade and explain), **the MCP server owns the deterministic work** (storage, scheduling, stats) — review dates are computed by code, not improvised by the LLM.

## When does review actually trigger?

To be honest: **the skill is not always resident in a session.** SKILL.md describes the flow for when the user expresses a learning/review intent ("quiz me", "review my words", "what should I study today") — the agent loads it when it matches that intent.

If you want an **automatic** reminder of due cards at the start of every session, add a SessionStart hook (Claude Code example, in `~/.claude/settings.json`):

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python /absolute/path/to/learn-memory/cli.py due --limit 1"
          }
        ]
      }
    ]
  }
}
```

The hook's output is injected into the session context, so the agent opens every session knowing "N cards due today" and will ask whether to start. Without the hook everything still works — you just say "quiz me" yourself.

## Quick start

### Option A: one uvx command (recommended, no clone)

```bash
# run directly (uv installs dependencies automatically)
uvx --from git+https://github.com/gyp0927/learn-memory learn-memory-mcp
```

MCP client config:

```json
{
  "mcpServers": {
    "learn-memory": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/gyp0927/learn-memory", "learn-memory-mcp"]
    }
  }
}
```

One-liner for Claude Code:

```bash
claude mcp add -s user learn-memory -- uvx --from git+https://github.com/gyp0927/learn-memory learn-memory-mcp
```

### Option B: clone locally (easier to hack on)

```bash
git clone https://github.com/gyp0927/learn-memory.git
cd learn-memory
pip install -r requirements.txt
```

MCP config:

```json
{
  "mcpServers": {
    "learn-memory": {
      "command": "python",
      "args": ["/absolute/path/to/learn-memory/server.py"]
    }
  }
}
```

Claude Code:

```bash
claude mcp add -s user learn-memory -- python /absolute/path/to/learn-memory/server.py
```

### Install the teaching method (SKILL.md)

```bash
python cli.py install-skill                       # defaults to ~/.claude/skills/learn-memory/
python cli.py install-skill --target <skills-dir> # other agents' skills directories
```

The repo's SKILL.md is the single source of truth; re-run `install-skill` after upgrading and the copies never drift.

### Start learning

```
You: quiz me
AI:  3 cards due today. Card 1 — what does "abandon" mean?
You: give up
AI:  ✓ Correct (rating 5, see you tomorrow). Card 2 — "ephemeral"?
You: can't recall
AI:  ✓ Logged (rating 0). Ephemeral = lasting a very short time.
     Mnemonic: ephemera = things that don't last. I'll re-test this one in 10 minutes.
```

First run asks three questions (daily new cards / goal / current level) and stores them in your learner profile.

## CLI (management/debugging)

```bash
python cli.py init                          # initialize database
python cli.py deck add 英语词汇              # create a deck
python cli.py card add 英语词汇 "abandon" "放弃"   # add a card (dedupes + rejects answer leaks)
python cli.py due                           # what's due today (includes new-card budget)
python cli.py due --max-new 5 --max-review 20    # override new/review caps
python cli.py review 1 5                    # submit a rating (0-5)
python cli.py review 1 2 --idem abc-123     # retry-safe with an idempotency key
python cli.py history 1                     # full review trail for one card
python cli.py stats                         # statistics
python cli.py export                        # export JSON backup
python cli.py import backup.json            # import (dedupes)
python cli.py profile show                  # view profile
python cli.py install-skill                 # sync SKILL.md into a skills dir
```

## MCP tools

| Tool | Purpose |
|---|---|
| `deck_create` / `deck_list` | Create / list decks (with due counts) |
| `card_add` / `card_add_bulk` | Add one / many cards (dedupes, rejects empty, identical sides, answer leaks) |
| `due_get` | Cards due now; new-card budget defaults to profile limit minus learned today, overridable via `max_new`/`max_review`; returns `due_total`/`new_total`/`review_total`/`new_budget_left`/`truncated` |
| `review_submit` | Submit rating 0-5, get the new schedule; low ratings return `learning_step_retry: true` (re-test in 10 minutes); pass `idempotency_key` so retries never double-apply |
| `history_get` | Full review trail for one card: every rating, EF/interval progression, lapse count |
| `stats_get` | Totals / state distribution / today's activity / streak / accuracy / 7-day forecast (learning steps broken out) / most-forgotten cards |
| `profile_get` / `profile_update` | Learner profile (daily new limit / goal / level) |
| `export_data` / `import_data` | JSON export / import (dedupe merge) |

## Scheduling algorithm

SM-2:

```
EF' = EF + (0.1 - (5-q) × (0.08 + (5-q) × 0.02))    # ease factor, floor 1.3
Interval: 1st success → 1 day, 2nd → 6 days, then interval × EF'
Rating < 3: repetitions reset to 0, interval reset to 1 day (lapse)
```

Learning steps: when a new or in-learning card is rated < 3, instead of day-based scheduling it becomes due again **in 10 minutes** (up to 3 consecutive times per day); only after passing (≥ 3) does it join the normal day-based SM-2 queue.

State machine:

```
new ──first rating──→ learning ──interval > 21 days──→ mastered
                        ↑                                │
                        └────────── rating < 3 ───────────┘
```

Grading scale (how the agent maps your answer to 0-5): 5 instant recall / 4 correct with slight hesitation / 3 correct with effort / 2 recalled after a hint / 1 wrong but "oh right!" on seeing the answer / 0 blank.

To upgrade to FSRS, just replace `srs.py::update` — callers depend only on the return shape.

## Project structure

```
learn-memory/
├── server.py      # MCP server entry (stdio, 12 tools)
├── srs.py         # SM-2 scheduling engine
├── db.py          # SQLite storage (WAL + busy_timeout + schema migration)
├── cli.py         # command-line tool (incl. install-skill)
├── SKILL.md       # agent teaching method (behavior guide, single source of truth)
├── test_srs.py    # SM-2 unit tests (10 cases)
├── test_db.py     # storage-layer unit tests (17 cases, isolated temp DBs)
├── test_smoke.py  # MCP connection smoke test
├── .github/workflows/ci.yml  # CI: unit tests on 3.10/3.12 + wheel build
└── data/          # generated at runtime: learn.db, exports/
```

## Data & privacy

- Everything lives in local `data/learn.db` (single SQLite file)
- Override the data directory with the `LEARN_MEMORY_DATA_DIR` environment variable
- No network requests, no telemetry, no accounts
- Backup: copy `data/learn.db`, or `python cli.py export`
- Concurrent access from multiple agents is safe (WAL + busy_timeout)
- **Timestamps use the local timezone of the machine**: single-machine use only; moving between machines or changing timezones shifts day boundaries. Multi-device sync (Roadmap) will store UTC

## Roadmap

- [ ] FSRS scheduler (better memory-stability modeling)
- [ ] Image / audio cards
- [ ] Multi-device sync (HTTP transport mode)
- [ ] Forgetting-curve visualization
