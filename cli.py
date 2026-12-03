"""learn-memory CLI for debugging and management.

Examples:
  python cli.py init
  python cli.py deck add 英语词汇
  python cli.py deck list
  python cli.py card add 英语词汇 "abandon" "放弃"
  python cli.py due --deck 英语词汇
  python cli.py review 1 5
  python cli.py review 1 2 --idem 7f3a-...   # retry-safe
  python cli.py history 1
  python cli.py stats
  python cli.py export
  python cli.py import data/exports/learn_export_xxx.json
  python cli.py profile show
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import db


def _out(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def cmd_init(args) -> None:
    with db.connect() as conn:
        conn.execute("SELECT 1")
    _out({"db": str(db.DB_PATH), "ok": True})


def cmd_deck(args) -> None:
    with db.connect() as conn:
        if args.action == "add":
            _out(db.deck_create(conn, args.name))
        else:
            _out({"decks": db.deck_list(conn)})


def cmd_card(args) -> None:
    with db.connect() as conn:
        if args.action == "add":
            _out(db.card_add(conn, args.deck, args.front, args.back))
        else:
            _out(db.due_cards(conn, args.deck))


def cmd_due(args) -> None:
    with db.connect() as conn:
        _out(db.due_cards(conn, args.deck, args.limit, args.max_new, args.max_review))


def cmd_install_skill(args) -> None:
    """Copy SKILL.md into an agent's skills directory (single source of truth is the repo)."""
    import shutil
    target_dir = Path(args.target).expanduser() / "learn-memory"
    target_dir.mkdir(parents=True, exist_ok=True)
    src = db.BASE_DIR / "SKILL.md"
    shutil.copy2(src, target_dir / "SKILL.md")
    _out({"installed": str(target_dir / "SKILL.md"), "source": str(src)})


def cmd_review(args) -> None:
    with db.connect() as conn:
        _out(db.submit_review(conn, args.card_id, args.rating, args.idem))


def cmd_history(args) -> None:
    with db.connect() as conn:
        _out(db.history_get(conn, args.card_id))


def cmd_stats(args) -> None:
    with db.connect() as conn:
        _out(db.stats(conn, args.deck))


def cmd_export(args) -> None:
    with db.connect() as conn:
        _out(db.export_data(conn, args.path))


def cmd_import(args) -> None:
    with db.connect() as conn:
        _out(db.import_data(conn, args.path))


def cmd_profile(args) -> None:
    with db.connect() as conn:
        if args.action == "show":
            _out(db.profile_get(conn))
        else:
            fields = {k: v for k, v in
                      (("daily_new_limit", args.daily_new_limit),
                       ("goal", args.goal), ("level", args.level))
                      if v is not None}
            _out(db.profile_update(conn, fields))


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    p = argparse.ArgumentParser(prog="learn-memory", description="Spaced repetition CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init")

    deck = sub.add_parser("deck")
    deck.add_argument("action", choices=["add", "list"])
    deck.add_argument("name", nargs="?", default="")

    card = sub.add_parser("card")
    card.add_argument("action", choices=["add", "list"])
    card.add_argument("deck")
    card.add_argument("front", nargs="?", default="")
    card.add_argument("back", nargs="?", default="")

    due = sub.add_parser("due")
    due.add_argument("--deck", default=None)
    due.add_argument("--limit", type=int, default=50)
    due.add_argument("--max-new", type=int, default=None)
    due.add_argument("--max-review", type=int, default=None)

    review = sub.add_parser("review")
    review.add_argument("card_id", type=int)
    review.add_argument("rating", type=int)
    review.add_argument("--idem", default=None, help="idempotency key for safe retries")

    history = sub.add_parser("history")
    history.add_argument("card_id", type=int)

    stats = sub.add_parser("stats")
    stats.add_argument("--deck", default=None)

    export = sub.add_parser("export")
    export.add_argument("path", nargs="?", default=None)

    imp = sub.add_parser("import")
    imp.add_argument("path")

    profile = sub.add_parser("profile")
    profile.add_argument("action", choices=["show", "set"])
    profile.add_argument("--daily-new-limit", type=int, default=None)
    profile.add_argument("--goal", default=None)
    profile.add_argument("--level", default=None)

    iskill = sub.add_parser("install-skill", help="copy SKILL.md into an agent skills dir")
    iskill.add_argument("--target", default="~/.claude/skills")

    args = p.parse_args()
    handlers = {
        "init": cmd_init, "deck": cmd_deck, "card": cmd_card, "due": cmd_due,
        "review": cmd_review, "history": cmd_history, "stats": cmd_stats,
        "export": cmd_export, "import": cmd_import, "profile": cmd_profile,
        "install-skill": cmd_install_skill,
    }
    try:
        handlers[args.cmd](args)
    except Exception as e:  # noqa: BLE001
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
