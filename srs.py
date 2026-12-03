"""SM-2 spaced repetition engine.

Card states: new -> learning -> mastered
  - new      : never reviewed
  - learning : reviewed, interval <= 21 days
  - mastered : interval > 21 days (still gets scheduled; a lapse drops it back)

SM-2 rules:
  EF' = EF + (0.1 - (5-q) * (0.08 + (5-q) * 0.02)),  floor 1.3
  q < 3  -> repetitions reset to 0, interval reset to 1 day (lapse)
  q >= 3 -> 1st success: 1 day, 2nd: 6 days, then: interval * EF'

FSRS upgrade point: replace update() with an FSRS implementation later;
callers only depend on the returned dict shape (ease_factor, interval_days,
repetitions, state, lapses).
"""
from __future__ import annotations

MIN_EF = 1.3
MASTERED_INTERVAL = 21.0  # days


def update(ease_factor: float, interval: float, repetitions: int,
           state: str, lapses: int, q: int) -> dict:
    """Apply one SM-2 review. q is the quality rating 0-5."""
    q = max(0, min(5, int(q)))

    ef = ease_factor + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    ef = max(MIN_EF, round(ef, 4))

    if q < 3:
        return {
            "ease_factor": ef,
            "interval_days": 1.0,
            "repetitions": 0,
            "state": "learning",
            "lapses": lapses + 1,
        }

    reps = repetitions + 1
    if reps == 1:
        new_interval = 1.0
    elif reps == 2:
        new_interval = 6.0
    else:
        new_interval = float(round(interval * ef))

    new_state = "mastered" if new_interval > MASTERED_INTERVAL else "learning"

    return {
        "ease_factor": ef,
        "interval_days": new_interval,
        "repetitions": reps,
        "state": new_state,
        "lapses": lapses,
    }
