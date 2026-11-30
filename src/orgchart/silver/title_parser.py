"""Rule-based job-title parser (reference implementation of the dbt silver layer).

Reads the SAME mapping files that dbt loads as seeds (dbt/seeds/*.csv), so the rules live in data,
not in code. Output per (job_title, department):

    function, function_source, rank, rank_confidence, exec_code, title_status, flags

Principle: when the evidence is missing or contradictory, return NULL. Never guess.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

SEEDS = Path(__file__).resolve().parents[3] / "dbt" / "seeds"
PROTECTED = {"r&d": "rnd", "fp&a": "fpa"}          # '&' inside these tokens must survive normalisation
FLAG_WORDS = {"acting", "interim", "contract"}


def _read(name):
    with open(SEEDS / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _tok(s: str) -> tuple:
    return tuple(s.split())


@dataclass
class Parsed:
    title_status: str                 # ok | missing | vague
    function: Optional[str] = None
    function_source: str = "none"     # agree | title_only | dept_only | title_over_dept | exec_title | none
    rank: Optional[int] = None
    rank_confidence: str = "none"     # high | medium | low | none
    exec_code: Optional[str] = None
    flags: list = field(default_factory=list)


class TitleParser:
    def __init__(self):
        self.abbr = {r["token"]: r["expansion"] for r in _read("title_abbreviations.csv")}
        self.fn_phrases = [(_tok(r["phrase"]), r["function_name"], r["weak"] == "1") for r in _read("function_keywords.csv")]
        self.rank_phrases = [(_tok(r["phrase"]), int(r["rank_level"]), r["confidence"]) for r in _read("rank_keywords.csv")]
        self.ic_roles = [_tok(r["phrase"]) for r in _read("ic_role_phrases.csv")]
        self.execs = {_tok(r["phrase"]): r["exec_code"] for r in _read("exec_titles.csv")}
        self.vague = {r["title"] for r in _read("vague_titles.csv")}
        self.missing = {r["placeholder"] for r in _read("missing_title_values.csv")} | {""}   # blank is always missing
        self.dept_map = {r["department"]: r["function_name"] for r in _read("department_map.csv")}
        # vocabulary for typo repair: every word that appears in any mapping phrase
        vocab = set()
        for ph, *_ in self.fn_phrases + self.rank_phrases:
            vocab.update(ph)
        for ph in self.execs:
            vocab.update(ph)
        for exp in self.abbr.values():
            vocab.update(exp.split())
        self.vocab = {w for w in vocab if len(w) >= 5}
        # short real words / abbreviations must never be "repaired" into something else
        self.known_short = {w for w in vocab if len(w) < 5} | set(self.abbr)
        self.typo_fix = _typo_variants(self.vocab)
        self.max_ph = 4
        self.fn_idx, self.rank_idx = {}, {}
        for ph, fn, weak in self.fn_phrases:
            self.fn_idx.setdefault(ph, []).append((fn, weak))
        for ph, rk, conf in self.rank_phrases:
            self.rank_idx.setdefault(ph, []).append((rk, conf, len(ph)))

    # ---------- normalisation ----------
    def _repair(self, w: str) -> str:
        """Fix a single typo by exact lookup in precomputed variants of the vocabulary.

        A variant is a vocabulary word with one letter dropped, doubled, or swapped with its neighbour.
        A token is repaired only if it maps to exactly ONE vocabulary word. (Same logic as the SQL model.)
        """
        if len(w) < 4 or w in self.vocab or w in self.known_short or not w.isalpha():
            return w
        return self.typo_fix.get(w, w)

    def normalise(self, text: str) -> tuple[str, list, str]:
        """Returns (clean_text, flags, parenthetical_text)."""
        t = (text or "").lower().strip()
        paren = " ".join(re.findall(r"\(([^)]*)\)", t))
        t = re.sub(r"\([^)]*\)", " ", t)
        flags = [f for f in FLAG_WORDS if f in paren]
        for k, v in PROTECTED.items():
            t = t.replace(k, v)
        t = t.replace(" and ", " & ")
        t = re.sub(r"[,|/\-]+|\s&\s", " , ", t)       # separators become a comma marker
        words = []
        for tok in t.replace(".", " ").split():
            if tok == ",":
                words.append(tok)
                continue
            tok = self.abbr.get(tok, tok)
            words.extend(self._repair(x) for x in tok.split())
        return " ".join(words), flags, paren

    # ---------- phrase matching ----------
    def _matches(self, tokens, table):
        for i in range(len(tokens)):
            for n in range(min(self.max_ph, len(tokens) - i), 0, -1):
                yield i, tuple(tokens[i:i + n])

    def _function(self, words: list) -> Optional[str]:
        """Longest non-weak phrase wins; ties go to the leftmost; weak keywords only as a last resort."""
        best = None
        for i, ph in self._matches(words, None):
            for fn, weak in self.fn_idx.get(ph, ()):
                key = (weak, -len(ph), i)
                if best is None or key < best[0]:
                    best = (key, fn)
        return best[1] if best else None

    def _rank(self, words: list):
        """Most senior matching tier wins; default individual contributor = 6."""
        text = " ".join(words)
        had_role = False
        for p in self.ic_roles:                       # 'product manager' is a role, not a rank
            if " ".join(p) in text:
                had_role = True
                text = text.replace(" ".join(p), "ROLE")
        toks = text.split()
        found, used = [], set()
        for n in range(self.max_ph, 0, -1):            # longest phrases claim their words first
            for i in range(len(toks) - n + 1):
                span = set(range(i, i + n))
                ph = tuple(toks[i:i + n])
                if ph in self.rank_idx and not (span & used):
                    found.extend(self.rank_idx[ph])
                    used |= span
        if not found:
            # "Customer Success Manager" is an IC at most companies but a manager at some: say so.
            return 6, ("low" if had_role else "medium")
        senior = [f for f in found if f[0] != 7]
        if senior:
            best = min(senior, key=lambda f: (f[0], -f[2]))
        else:
            best = found[0]
        return best[0], best[1]

    # ---------- public ----------
    @lru_cache(maxsize=None)
    def parse(self, title: str, department: str) -> Parsed:
        raw = (title or "").strip().lower()
        if raw in self.missing:
            p = Parsed("missing")
            return self._with_department(p, department)

        norm, flags, _paren = self.normalise(title)
        full = [w for w in norm.split() if w != ","]
        if " ".join(full) in self.vague:
            p = Parsed("vague", flags=flags)
            return self._with_department(p, department)

        p = Parsed("ok", flags=flags)
        for ph, code in self.execs.items():
            if any(tuple(full[i:i + len(ph)]) == ph for i in range(len(full))):
                p.exec_code, p.rank, p.rank_confidence = code, 1, "high"
                p.function, p.function_source = "Executive", "exec_title"
                return p
        # primary segment (before the first comma) first, then the full title
        primary = [w for w in norm.split(" , ")[0].split() if w != ","]
        fn = self._function(primary) or self._function(full)
        p.rank, p.rank_confidence = self._rank(full)
        if p.rank == 0:
            p.function, p.function_source = "Executive", "exec_title"
            return p
        p.function = fn
        p.function_source = "title_only" if fn else "none"
        return self._with_department(p, department)

    def _dept_function(self, department: str) -> Optional[str]:
        d = (department or "").strip().lower()
        if not d:
            return None
        if d in self.dept_map:
            fn = self.dept_map[d]
            return None if fn == "Executive" else fn
        norm, _, _ = self.normalise(department)
        words = [w for w in norm.split() if w != ","]
        return self._function(words)

    def _with_department(self, p: Parsed, department: str) -> Parsed:
        dfn = self._dept_function(department)
        if p.function == "Executive":
            return p
        if p.function and dfn:
            if p.function == dfn:
                p.function_source = "agree"
            else:
                p.function_source = "title_over_dept"     # conflict: trust the title, lower confidence downstream
        elif dfn:
            p.function, p.function_source = dfn, "dept_only"
        return p


def _typo_variants(vocab) -> dict:
    """variant -> vocabulary word, keeping only variants that point to exactly one word."""
    seen: dict = {}
    for w in vocab:
        for i in range(len(w)):
            cands = [w[:i] + w[i + 1:], w[:i + 1] + w[i] + w[i + 1:]]          # dropped, doubled
            if i < len(w) - 1:
                cands.append(w[:i] + w[i + 1] + w[i] + w[i + 2:])             # swapped neighbours
            for v in cands:
                if v != w and len(v) >= 4:
                    seen.setdefault(v, set()).add(w)
    return {v: next(iter(ws)) for v, ws in seen.items() if len(ws) == 1}
