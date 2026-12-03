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

## Quick start

### 1. Clone and install

```bash
git clone https://github.com/gyp0927/learn-memory.git
cd learn-memory
pip install -r requirements.txt
```

### 2. Connect your agent

Generic config for any MCP client:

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

One-liner for Claude Code:

```bash
claude mcp add -s user learn-memory -- python /absolute/path/to/learn-memory/server.py
```

Then drop `SKILL.md` into your agent's skills directory (Claude Code: `~/.claude/skills/learn-memory/SKILL.md`) to activate the teaching method.

### 3. Start learning

```
You: quiz me
AI:  3 cards due today. Card 1 — what does "abandon" mean?
You: give up
AI:  ✓ Correct (rating 5, see you tomorrow). Card 2 — "ephemeral"?
You: can't recall
AI:  ✓ Logged (rating 0). Ephemeral = lasting a very short time.
     Mnemonic: ephemera = things that don't last. Re-testing in 30 seconds.
```

First run asks three questions (daily new cards / goal / current level) and stores them in your learner profile.

## CLI (management/debugging)

```bash
python cli.py init                          # initialize database
python cli.py deck add 英语词汇              # create a deck
python cli.py card add 英语词汇 "abandon" "放弃"   # add a card
python cli.py due                           # what's due today
python cli.py review 1 5                    # submit a rating (0-5)
python cli.py stats                         # statistics
python cli.py export                        # export JSON backup
python cli.py import backup.json            # import (dedupes)
python cli.py profile show                  # view profile
```

## MCP tools

| Tool | Purpose |
|---|---|
| `deck_create` / `deck_list` | Create / list decks (with due counts) |
| `card_add` / `card_add_bulk` | Add one / many cards |
| `due_get` | Cards due today (including never-reviewed new cards) |
| `review_submit` | Submit rating 0-5, get the new schedule |
| `stats_get` | Totals / state distribution / today's activity / streak / accuracy / 7-day forecast |
| `profile_get` / `profile_update` | Learner profile (daily new limit / goal / level) |
| `export_data` / `import_data` | JSON export / import (dedupe merge) |

## Scheduling algorithm

SM-2:

```
EF' = EF + (0.1 - (5-q) × (0.08 + (5-q) × 0.02))    # ease factor, floor 1.3
Interval: 1st success → 1 day, 2nd → 6 days, then interval × EF'
Rating < 3: repetitions reset to 0, interval reset to 1 day (lapse)
```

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
├── server.py      # MCP server entry (stdio, 11 tools)
├── srs.py         # SM-2 scheduling engine
├── db.py          # SQLite storage layer
├── cli.py         # command-line tool
├── SKILL.md       # agent teaching method (behavior guide)
├── test_smoke.py  # MCP connection smoke test
└── data/          # generated at runtime: learn.db, exports/
```

## Data & privacy

- Everything lives in local `data/learn.db` (single SQLite file)
- No network requests, no telemetry, no accounts
- Backup: copy `data/learn.db`, or `python cli.py export`

## Roadmap

- [ ] FSRS scheduler (better memory-stability modeling)
- [ ] Image / audio cards
- [ ] Multi-device sync (HTTP transport mode)
- [ ] Forgetting-curve visualization
