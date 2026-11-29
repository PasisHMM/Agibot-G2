"""Which person gets the spoken answer: closest facing person, else closest."""
from __future__ import annotations


def _closeness(p: dict, use_depth: bool) -> float:
    if use_depth:
        return -p["distance_m"]
    x1, y1, x2, y2 = p["box"]
    return (x2 - x1) * (y2 - y1)


def select_target(persons: list[dict], image_width: int, tie_ratio: float = 0.1) -> int | None:
    """Index into `persons` of the target, or None. Needs keys status, facing, box, distance_m."""
    cands = [i for i, p in enumerate(persons) if p.get("status") == "ok"]
    if not cands:
        return None
    facing = [i for i in cands if persons[i].get("facing")]
    pool = facing or cands
    use_depth = all(persons[i].get("distance_m") is not None for i in pool)
    scores = {i: _closeness(persons[i], use_depth) for i in pool}
    best = max(scores.values())
    margin = abs(best) * tie_ratio
    near = [i for i in pool if scores[i] >= best - margin]

    def center_dist(i: int) -> float:
        x1, _, x2, _ = persons[i]["box"]
        return abs((x1 + x2) / 2 - image_width / 2)

    return min(near, key=lambda i: (center_dist(i), -scores[i]))
