"""Build the TRUE org tree for one company. This is the ground truth; titles/noise are applied later."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Optional

from . import config as C

# Small team vocabularies: a team name shared by a manager and their reports is a (weak) matching signal.
TEAMS = {
    "Engineering": ["Platform", "Payments", "Mobile", "Core", "Infrastructure", "Growth", "Search", "Integrations"],
    "Data": ["Analytics", "Data Platform", "ML", "BI", "Data Quality"],
    "Product": ["Core", "Growth", "Enterprise", "Platform", "Mobile"],
    "Design": ["Brand", "Product", "Research", "Web"],
    "Sales": ["Enterprise", "Mid-Market", "SMB", "Inside Sales", "Strategic Accounts", "Channel"],
    "Marketing": ["Demand Gen", "Content", "Brand", "Product Marketing", "Events"],
    "Customer Success": ["Enterprise", "Onboarding", "Renewals", "SMB"],
    "Support": ["Tier 1", "Tier 2", "Technical", "Enterprise"],
    "Operations": ["Supply Chain", "Fulfilment", "Planning", "Procurement", "Facilities", "Quality"],
    "Finance": ["Accounting", "FP&A", "Payroll", "Treasury", "Tax"],
    "People": ["Talent", "HR Ops", "Learning", "Total Rewards"],
    "Legal": ["Commercial", "Compliance", "Corporate", "Privacy"],
    "Security": ["AppSec", "GRC", "SecOps", "Cloud Security"],
    "IT": ["Infrastructure", "Helpdesk", "Corporate IT", "Network"],
}


@dataclass(eq=False)
class Node:
    idx: int
    function: str            # "Executive" for CEO and C-levels
    rank: int
    kind: str                # ceo | exec | head | manager | lead | ic
    manager: Optional["Node"] = None
    region: Optional[str] = None
    exec_code: Optional[str] = None
    team: Optional[str] = None
    is_function_head: bool = False
    dotted_manager: Optional["Node"] = None
    n_reports: int = 0
    # filled later
    attrs: dict = field(default_factory=dict)


def sample_archetype(rng: random.Random, size: int) -> str:
    w = dict(C.ARCHETYPES)
    if size > 300:
        w["flat_startup"] = 0.0
    if size < 250:
        w["regional"] = 0.0
    names, weights = zip(*w.items())
    return rng.choices(names, weights=weights)[0]


def exec_probability(size: int) -> float:
    for max_size, p in C.EXEC_PRESENCE:
        if size <= max_size:
            return p
    return 0.95


def allocate_headcount(rng: random.Random, total: int, industry: str) -> dict:
    mult = C.INDUSTRIES[industry][1]
    weights = {f: C.BASE_SHARE[f] * mult.get(f, 1.0) * rng.uniform(0.7, 1.3) for f in C.FUNCTIONS}
    s = sum(weights.values())
    counts = {f: int(total * w / s) for f, w in weights.items()}
    for f in ("Finance", "People", "Operations", "Sales", "Engineering"):
        counts[f] = max(counts[f], 1)
    diff = total - sum(counts.values())
    order = sorted(counts, key=lambda f: -counts[f])
    i = 0
    while diff != 0:
        f = order[i % 5]  # adjust the largest functions only
        if diff > 0:
            counts[f] += 1
            diff -= 1
        elif counts[f] > 1:
            counts[f] -= 1
            diff += 1
        i += 1
    return {f: n for f, n in counts.items() if n > 0}


def head_rank(rng: random.Random, n: int, has_exec: bool) -> int:
    if n == 1:
        return C.RANK_IC
    if has_exec:
        r = C.RANK_VP if n >= 40 else C.RANK_DIR if n >= 15 else C.RANK_MGR if n >= 5 else C.RANK_LEAD
    else:
        r = C.RANK_VP if n >= 25 else C.RANK_DIR if n >= 12 else C.RANK_MGR if n >= 4 else C.RANK_LEAD
    if rng.random() < 0.15 and C.RANK_VP < r < C.RANK_LEAD:
        r += rng.choice([-1, 1])
    return r


class _Builder:
    def __init__(self, rng: random.Random, archetype: str, regions: list[str]):
        self.rng = rng
        self.archetype = archetype
        self.regions = regions
        self.nodes: list[Node] = []

    def new(self, function, rank, kind, manager, **kw) -> Node:
        n = Node(idx=len(self.nodes), function=function, rank=rank, kind=kind, manager=manager, **kw)
        if manager is not None:
            manager.n_reports += 1
            if n.region is None:
                n.region = manager.region
        self.nodes.append(n)
        return n

    def span(self) -> int:
        base = {"hierarchical": (4, 8), "flat_startup": (7, 14), "matrix": (5, 9), "regional": (5, 9)}[self.archetype]
        return self.rng.randint(*base)

    def ic_rank(self, parent: Node) -> int:
        choices, weights = ([C.RANK_IC, C.RANK_JR], [0.75, 0.25]) if parent.rank >= C.RANK_LEAD \
            else ([C.RANK_LEAD, C.RANK_IC, C.RANK_JR], [0.2, 0.55, 0.25])
        return self.rng.choices(choices, weights)[0]

    def split(self, count: int, k: int) -> list[int]:
        """Randomly split `count` into k non-negative shares."""
        if k <= 0:
            return []
        w = [self.rng.random() + 0.5 for _ in range(k)]
        s = sum(w)
        shares = [int(count * x / s) for x in w]
        for i in range(count - sum(shares)):
            shares[i % k] += 1
        return shares

    def assign_team(self, parent: Node, count: int, regional_split: bool = False) -> None:
        if count <= 0:
            return
        fn = parent.function
        span = self.span()

        if regional_split and len(self.regions) >= 2:
            k = len(self.regions)
            rank = min(parent.rank + 1, C.RANK_MGR)
            subs = []
            for region in self.regions:
                m = self.new(fn, rank, "manager", parent, region=region, team=self.rng.choice(TEAMS[fn]))
                subs.append(m)
            rest = count - k
            for m, share in zip(subs, self.split(max(rest, 0), k)):
                self.assign_team(m, share)
            return

        if parent.rank >= C.RANK_LEAD or count <= int(span * 1.4):
            for _ in range(count):
                self.new(fn, self.ic_rank(parent), "ic", parent, team=parent.team or self.rng.choice(TEAMS[fn]))
            return

        # create sub-managers
        if self.archetype == "flat_startup":
            next_rank = C.RANK_LEAD
        else:
            next_rank = max(parent.rank + 1, C.RANK_VP)
        next_rank = min(next_rank, C.RANK_LEAD)
        m_count = max(2, min(round(count / (span + 1)), span + 2))
        m_count = min(m_count, count)
        kind = "lead" if next_rank == C.RANK_LEAD else "manager"
        subs = [self.new(fn, next_rank, kind, parent, team=self.rng.choice(TEAMS[fn])) for _ in range(m_count)]
        for m, share in zip(subs, self.split(count - m_count, m_count)):
            self.assign_team(m, share)


def build_company_tree(rng: random.Random, size: int, industry: str, archetype: str,
                       regions: list[str]) -> list[Node]:
    """Return the nodes of the true org tree (exactly `size` nodes; node 0 is the CEO)."""
    b = _Builder(rng, archetype, regions)
    ceo = b.new("Executive", C.RANK_CEO, "ceo", None, region=regions[0])

    # C-level execs
    p = exec_probability(size)
    execs: dict[str, Node] = {}
    for code in C.EXEC_CLUSTERS:
        if rng.random() < p:
            execs[code] = b.new("Executive", C.RANK_EXEC, "exec", ceo, exec_code=code, region=regions[0])

    remaining = size - 1 - len(execs)
    counts = allocate_headcount(rng, remaining, industry)

    for fn, n in counts.items():
        code = C.FUNCTION_TO_EXEC[fn]
        parent = execs.get(code, ceo)
        rank = head_rank(rng, n, has_exec=code in execs)
        kind = "head" if rank <= C.RANK_MGR else "lead" if rank == C.RANK_LEAD else "ic"
        head = b.new(fn, rank, kind, parent, is_function_head=True, region=regions[0],
                     team=rng.choice(TEAMS[fn]))
        regional = (archetype == "regional" and fn in C.REGIONAL_FUNCTIONS and n >= 30
                    and rank <= C.RANK_DIR)
        b.assign_team(head, n - 1, regional_split=regional)

    # matrix: a share of non-exec people also have a dotted-line functional manager
    if archetype == "matrix":
        leaders = [x for x in b.nodes if C.RANK_VP <= x.rank <= C.RANK_MGR]
        for x in b.nodes:
            if x.rank >= C.RANK_MGR and leaders and rng.random() < 0.12:
                cand = [l for l in leaders if l.function != x.function]
                if cand:
                    x.dotted_manager = rng.choice(cand)

    assert len(b.nodes) == size, (len(b.nodes), size)
    return b.nodes
