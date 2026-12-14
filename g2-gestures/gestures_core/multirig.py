"""Several articulations as one joint name space (pure Python; works with isaac_rig.Rig or fakes)."""
from __future__ import annotations


class MultiRig:
    """Several articulations (robot + hands in 'multi' mode) as one name space. Joint ids are the plain joint names
    unless a name occurs in more than one articulation; then '<articulation root>|<joint>' is used for all of them,
    so identical left/right names can never be confused."""

    def __init__(self, rigs: list):
        self.rigs = rigs
        self.names: list[str] = []
        self.where: dict = {}

    def post_reset(self) -> None:
        for r in self.rigs:
            r.post_reset()
        count = {}
        for r in self.rigs:
            for n in r.names:
                count[n] = count.get(n, 0) + 1
        self.names, self.where = [], {}
        for r in self.rigs:
            for n in r.names:
                q = n if count[n] == 1 else f"{r.root}|{n}"
                self.names.append(q)
                self.where[q] = (r, n)
        self.duplicates = sorted(n for n, c in count.items() if c > 1)

    def limits(self) -> dict:
        out = {}
        for q, (r, n) in self.where.items():
            lim = r.limits()
            if n in lim:
                out[q] = lim[n]
        return out

    def positions(self) -> dict:
        cache = {id(r): r.positions() for r in self.rigs}
        return {q: cache[id(r)][n] for q, (r, n) in self.where.items() if n in cache[id(r)]}

    def command(self, targets: dict) -> None:
        per = {}
        for q, v in targets.items():
            if q in self.where:
                r, n = self.where[q]
                per.setdefault(id(r), (r, {}))[1][n] = v
        for r, t in per.values():
            r.command(t)
