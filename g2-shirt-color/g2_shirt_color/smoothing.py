"""Temporal smoothing: majority vote per tracked person and per trigger burst."""
from __future__ import annotations

from collections import Counter, deque


def majority(values: list) -> tuple[object, int]:
    """Most common value (ties -> the most recent of the tied values) and its count."""
    vals = [v for v in values if v is not None]
    if not vals:
        return None, 0
    counts = Counter(vals)
    top = max(counts.values())
    for v in reversed(vals):
        if counts[v] == top:
            return v, top
    return None, 0  # unreachable


class TrackVoter:
    """Keeps the last `window` labels per track id and forgets tracks unseen for `max_age` frames."""

    def __init__(self, window: int = 10, max_age: int = 30):
        self.window, self.max_age = window, max_age
        self._hist: dict[int, deque] = {}
        self._last_seen: dict[int, int] = {}
        self._frame = 0

    def step(self) -> None:
        """Call once per processed frame."""
        self._frame += 1
        for tid in [t for t, f in self._last_seen.items() if self._frame - f > self.max_age]:
            self._hist.pop(tid, None)
            self._last_seen.pop(tid, None)

    def vote(self, track_id: int, label) -> tuple[object, int, int]:
        """Add `label` for `track_id`; returns (majority label, its count, history length)."""
        h = self._hist.setdefault(track_id, deque(maxlen=self.window))
        h.append(label)
        self._last_seen[track_id] = self._frame
        winner, count = majority(list(h))
        return winner, count, len(h)
