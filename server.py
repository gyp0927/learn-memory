"""learn-memory MCP server (stdio).

Run:  python server.py
Agent config (any MCP client):
  {
    "mcpServers": {
      "learn-memory": {
        "command": "python",
        "args": ["E:\\mem\\server.py"]
      }
    }
  }
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

import db

mcp = FastMCP("learn-memory")


# ---------------------------------------------------------------- decks

@mcp.tool()
def deck_create(name: str) -> dict:
    """Create a deck (card collection). Idempotent: existing deck is returned as-is."""
    with db.connect() as conn:
        return db.deck_create(conn, name)


@mcp.tool()
def deck_list() -> dict:
    """List all decks with card counts and due counts."""
    with db.connect() as conn:
        return {"decks": db.deck_list(conn)}


# ---------------------------------------------------------------- cards

@mcp.tool()
def card_add(deck: str, front: str, back: str) -> dict:
    """Add one card. front = question/prompt side, back = answer side."""
    with db.connect() as conn:
        return db.card_add(conn, deck, front, back)


@mcp.tool()
def card_add_bulk(deck: str, cards: list[dict]) -> dict:
    """Add many cards at once. cards = [{"front": "...", "back": "..."}, ...]"""
    with db.connect() as conn:
        return db.card_add_bulk(conn, deck, cards)


@mcp.tool()
def due_get(deck: str | None = None, limit: int = 50,
            max_new: int | None = None, max_review: int | None = None) -> dict:
    """Get cards due for review now (including never-reviewed new cards).
    New-card intake defaults to the remaining daily budget from the profile
    (daily_new_limit minus learned today). Override with max_new/max_review."""
    with db.connect() as conn:
        return db.due_cards(conn, deck, limit, max_new, max_review)


@mcp.tool()
def review_submit(card_id: int, rating: int, idempotency_key: str | None = None) -> dict:
    """Submit a review rating (0-5) for a card and get its new schedule.
    5=perfect instant recall, 4=correct slight hesitation, 3=correct with effort,
    2=partial/wrong but familiar, 1=wrong but answer felt known, 0=blank.
    Pass a unique idempotency_key per review to make retries safe: replaying the
    same key never applies the review twice."""
    with db.connect() as conn:
        return db.submit_review(conn, card_id, rating, idempotency_key)


@mcp.tool()
def history_get(card_id: int) -> dict:
    """Full review trail for one card: every past rating, the interval and
    ease factor after each, plus current state and lapse count.
    Use it to answer "how has this card been going?" and to spot chronic leeches."""
    with db.connect() as conn:
        return db.history_get(conn, card_id)


# ---------------------------------------------------------------- stats / profile

@mcp.tool()
def stats_get(deck: str | None = None) -> dict:
    """Study statistics: totals, state distribution, today's activity, streak,
    accuracy, a 7-day due forecast (learning-step re-tests broken out), and the
    most-forgotten (highest-lapse) cards."""
    with db.connect() as conn:
        return db.stats(conn, deck)


@mcp.tool()
def profile_get() -> dict:
    """Get the learner profile (daily_new_limit, goal, level, onboarded)."""
    with db.connect() as conn:
        return db.profile_get(conn)


@mcp.tool()
def profile_update(daily_new_limit: int | None = None,
                   goal: str | None = None,
                   level: str | None = None) -> dict:
    """Update learner profile fields. Only pass the fields you want to change."""
    fields = {}
    if daily_new_limit is not None:
        fields["daily_new_limit"] = daily_new_limit
    if goal is not None:
        fields["goal"] = goal
    if level is not None:
        fields["level"] = level
    with db.connect() as conn:
        return db.profile_update(conn, fields)


# ---------------------------------------------------------------- export / import

@mcp.tool()
def export_data(path: str | None = None) -> dict:
    """Export everything to a JSON file (default: data/exports/ with a timestamp)."""
    with db.connect() as conn:
        return db.export_data(conn, path)


@mcp.tool()
def import_data(path: str) -> dict:
    """Merge an exported JSON file into the current database (dedupes cards)."""
    with db.connect() as conn:
        return db.import_data(conn, path)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
