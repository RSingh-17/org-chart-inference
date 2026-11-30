"""Render clean job titles from the true tree, then make them messy like real-world data."""
from __future__ import annotations

import random
from datetime import date

from . import config as C
from .tree import Node

FUNC_NAMES = {
    "Engineering": ["Engineering", "Software Engineering", "Platform Engineering", "R&D"],
    "Data": ["Data", "Data Engineering", "Analytics", "Data Science"],
    "Product": ["Product", "Product Management"],
    "Design": ["Design", "UX", "Product Design"],
    "Sales": ["Sales", "Revenue", "Business Development", "Enterprise Sales"],
    "Marketing": ["Marketing", "Growth Marketing", "Demand Generation"],
    "Customer Success": ["Customer Success", "Client Success", "Account Management"],
    "Support": ["Support", "Customer Support", "Technical Support"],
    "Operations": ["Operations", "Business Operations", "Supply Chain", "Logistics"],
    "Finance": ["Finance", "Accounting", "FP&A"],
    "People": ["People", "HR", "Talent", "Human Resources"],
    "Legal": ["Legal", "Compliance", "Risk"],
    "Security": ["Security", "InfoSec", "Cybersecurity"],
    "IT": ["IT", "Information Technology", "IT Infrastructure"],
}

ROLES = {
    "Engineering": ["Software Engineer", "Backend Engineer", "Frontend Engineer", "QA Engineer", "DevOps Engineer", "Site Reliability Engineer"],
    "Data": ["Data Engineer", "Data Analyst", "Data Scientist", "Analytics Engineer", "Machine Learning Engineer"],
    "Product": ["Product Manager", "Product Analyst", "Product Owner"],
    "Design": ["Product Designer", "UX Researcher", "UI Designer"],
    "Sales": ["Account Executive", "Sales Development Representative", "Business Development Representative", "Sales Engineer"],
    "Marketing": ["Content Marketer", "Demand Generation Specialist", "Marketing Analyst", "Product Marketing Specialist"],
    "Customer Success": ["Customer Success Manager", "Onboarding Specialist", "Account Manager"],
    "Support": ["Support Specialist", "Customer Support Agent", "Technical Support Engineer"],
    "Operations": ["Operations Analyst", "Operations Coordinator", "Logistics Coordinator", "Process Specialist"],
    "Finance": ["Accountant", "Financial Analyst", "Payroll Specialist", "Accounts Payable Specialist"],
    "People": ["HR Generalist", "Recruiter", "Talent Partner", "People Operations Specialist"],
    "Legal": ["Legal Counsel", "Paralegal", "Compliance Analyst"],
    "Security": ["Security Engineer", "Security Analyst", "GRC Analyst"],
    "IT": ["IT Support Specialist", "Systems Administrator", "Network Engineer"],
}

# Function-specific senior titles (still carry a function signal)
SYNONYMS = {
    ("Security", C.RANK_VP): ["CISO", "Head of Information Security"],
    ("Data", C.RANK_VP): ["Chief Data Officer", "Head of Data"],
    ("Legal", C.RANK_DIR): ["General Counsel"],
    ("Legal", C.RANK_VP): ["General Counsel", "Chief Legal Officer"],
    ("Finance", C.RANK_MGR): ["Controller"],
    ("Finance", C.RANK_DIR): ["Financial Controller", "Director of Finance"],
    ("People", C.RANK_MGR): ["HR Manager"],
    ("People", C.RANK_VP): ["Head of People", "VP People"],
    ("IT", C.RANK_MGR): ["IT Manager"],
    ("IT", C.RANK_VP): ["Head of IT", "CIO"],
}

DEPT_VARIANTS = {
    "Engineering": ["Engineering", "Eng", "R&D", "Engg", "Technology"],
    "Data": ["Data", "Data & Analytics", "Analytics", "Data Science"],
    "Product": ["Product", "Product Management", "Prod"],
    "Design": ["Design", "UX", "Creative"],
    "Sales": ["Sales", "Revenue", "Sales & BD", "Commercial"],
    "Marketing": ["Marketing", "Mktg", "Growth"],
    "Customer Success": ["Customer Success", "CS", "Client Services"],
    "Support": ["Support", "Customer Support", "Service Desk"],
    "Operations": ["Operations", "Ops", "Supply Chain", "Business Ops"],
    "Finance": ["Finance", "Accounting", "Finance & Accounting"],
    "People": ["People", "HR", "Human Resources", "People & Culture"],
    "Legal": ["Legal", "Legal & Compliance", "Risk"],
    "Security": ["Security", "InfoSec", "IT Security"],
    "IT": ["IT", "Information Technology", "IT Ops"],
    "Executive": ["Executive", "Leadership", "Management"],
}

ABBREVIATIONS = [
    ("Vice President", ["VP"]), ("Chief Technology Officer", ["CTO"]), ("Chief Executive Officer", ["CEO"]),
    ("Business Development", ["BD", "Biz Dev"]), ("Customer Success", ["CS"]), ("Human Resources", ["HR"]),
    ("Information Technology", ["IT"]), ("Account Executive", ["AE"]), ("Product Manager", ["PM"]),
    ("Representative", ["Rep"]), ("Engineering", ["Eng.", "Eng", "Engg"]), ("Engineer", ["Eng.", "Engr", "Eng"]),
    ("Operations", ["Ops"]), ("Marketing", ["Mktg"]), ("Development", ["Dev"]), ("Senior", ["Sr.", "Sr", "Snr"]),
    ("Director", ["Dir.", "Dir"]), ("Manager", ["Mgr", "Mgr.", "Mngr"]), ("Associate", ["Assoc."]),
    ("Coordinator", ["Coord."]), ("Specialist", ["Spec."]), ("Software", ["SW"]), ("Customer", ["Cust."]),
    ("Administrator", ["Admin"]), ("Technology", ["Tech"]), ("Junior", ["Jr.", "Jr"]),
]

VAGUE = ["Manager", "Associate", "Specialist", "Team Member", "Consultant", "Analyst", "Coordinator", "Executive"]
PLACEHOLDERS = ["", "N/A", "TBD", "-", "Unknown", "n.a."]


def _pick(rng: random.Random, seq):
    return seq[rng.randrange(len(seq))]


def clean_title(rng: random.Random, node: Node) -> str:
    """The clean, canonical-ish title for a node (before any noise)."""
    fn = node.function
    F = _pick(rng, FUNC_NAMES.get(fn, [fn]))
    if node.kind == "ceo":
        return _pick(rng, ["CEO", "Chief Executive Officer", "Founder & CEO", "Managing Director", "President & CEO"])
    if node.kind == "exec":
        code = node.exec_code
        return _pick(rng, [code, C.EXEC_LONG[code], C.EXEC_LONG[code], f"{code} & Co-founder"])

    syn = SYNONYMS.get((fn, node.rank))
    if node.kind in ("head", "manager") and syn and rng.random() < 0.5:
        base = _pick(rng, syn)
    elif node.rank == C.RANK_VP:
        base = _pick(rng, [f"VP of {F}", f"Vice President, {F}", f"Head of {F}", f"VP {F}", f"Head of {F}"])
    elif node.rank == C.RANK_DIR:
        base = _pick(rng, [f"Director of {F}", f"{F} Director", f"Director, {F}", f"Senior Director, {F}"])
    elif node.rank == C.RANK_MGR:
        base = _pick(rng, [f"{F} Manager", f"Manager, {F}", f"{F} Manager", f"Senior Manager, {F}"])
    elif node.kind == "lead":
        base = _pick(rng, [f"Team Lead, {F}", f"{F} Team Lead", f"Lead, {F}"])
    else:
        role = node.attrs.setdefault("role", _pick(rng, ROLES[fn]))
        if node.rank == C.RANK_LEAD:
            base = _pick(rng, [f"Senior {role}", f"Senior {role}", f"Staff {role}", f"Lead {role}", f"Principal {role}"])
        elif node.rank == C.RANK_JR:
            base = _pick(rng, [f"Junior {role}", f"Associate {role}", f"{role} Intern", f"{role} Trainee"])
        else:
            base = role

    if node.team and node.kind not in ("ceo", "exec"):
        p = 0.30 if node.rank <= C.RANK_LEAD else 0.22
        if rng.random() < p:
            base = _pick(rng, [f"{base}, {node.team}", f"{base} ({node.team})", f"{base} - {node.team}"])
    if node.dotted_manager is not None and rng.random() < 0.5:
        base = f"{base} ({node.dotted_manager.function})"
    return base


def _typo(rng: random.Random, title: str) -> str:
    words = title.split(" ")
    cand = [i for i, w in enumerate(words) if len(w) >= 5 and w.isalpha()]
    if not cand:
        return title
    i = _pick(rng, cand)
    w = words[i]
    j = rng.randrange(1, len(w) - 1)
    op = rng.choice(["drop", "swap", "double"])
    if op == "drop":
        w = w[:j] + w[j + 1:]
    elif op == "swap":
        w = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    else:
        w = w[:j] + w[j] + w[j:]
    words[i] = w
    return " ".join(words)


def noisy_title(rng: random.Random, node: Node, title: str, n: float) -> tuple[str, bool]:
    """Apply real-world mess. Returns (raw_title, function_signal_kept)."""
    function_kept = True
    top = node.kind in ("ceo", "exec")

    # missing / placeholder
    if rng.random() < 0.01 + 0.06 * n:
        return _pick(rng, PLACEHOLDERS), False
    # vague generic title (loses function, and often rank)
    if not top and rng.random() < (0.12 if node.rank >= C.RANK_IC else 0.05) * (0.4 + 2 * n):
        return _pick(rng, VAGUE), False

    t = title
    for phrase, abbrs in ABBREVIATIONS:
        if phrase in t and rng.random() < 0.55 * (0.3 + 1.6 * n):
            t = t.replace(phrase, _pick(rng, abbrs), 1)
    if rng.random() < 0.10 * (0.3 + 2 * n):
        t = t.replace(" of ", " - ", 1) if " of " in t else t.replace(", ", " | ", 1)
    if rng.random() < 0.15 * (0.3 + 2 * n):
        t = t.replace(" & ", " and ", 1) if " & " in t else t.replace(" and ", " & ", 1)
    if rng.random() < 0.08 * (0.3 + 2 * n):
        t = _typo(rng, t)
    if rng.random() < 0.10 * (0.3 + 2 * n) and not top:
        tag = _pick(rng, ["(Acting)", "(Interim)", "(Contract)", f"({node.region})" if node.region else "(Acting)"])
        t = f"{t} {tag}"
    case = rng.random()
    if case < 0.08 * (0.3 + 2 * n):
        t = t.upper()
    elif case < 0.14 * (0.3 + 2 * n):
        t = t.lower()
    if rng.random() < 0.04 * (0.3 + 2 * n):
        t = "  " + t.replace(" ", "  ", 1)
    return t, function_kept


def noisy_department(rng: random.Random, node: Node, n: float) -> tuple[str, str]:
    """Returns (department_raw, status) with status in {ok, missing, conflicting}."""
    if rng.random() > 0.92 - 0.55 * n:
        return "", "missing"
    if node.kind in ("ceo",) or (node.kind == "exec" and rng.random() < 0.6):
        return _pick(rng, DEPT_VARIANTS["Executive"]), "ok"
    if node.kind != "exec" and rng.random() < 0.04 * (0.3 + 2 * n):
        other = _pick(rng, [f for f in C.FUNCTIONS if f != node.function])
        return _pick(rng, DEPT_VARIANTS[other]), "conflicting"
    fn = node.function if node.function in DEPT_VARIANTS else "Executive"
    return _pick(rng, DEPT_VARIANTS[fn]), "ok"


def noisy_location(rng: random.Random, city: str, country: str, n: float) -> str:
    if rng.random() > 0.90 - 0.40 * n:
        return ""
    return _pick(rng, [f"{city}, {country}", f"{city}", f"{city}, {country}", f"Greater {city} Area", country])


def noisy_date(rng: random.Random, d: date, n: float) -> str:
    if rng.random() < 0.05 + 0.20 * n:
        return ""
    fmt = rng.random()
    if fmt < 0.55:
        return d.isoformat()
    if fmt < 0.75:
        return d.strftime("%b %Y")
    if fmt < 0.90:
        return d.strftime("%m/%Y")
    return str(d.year)


def noisy_name(rng: random.Random, first: str, last: str, n: float) -> str:
    r = rng.random()
    if r < 0.06 * (0.3 + 2 * n):
        return f"{last}, {first}"
    if r < 0.12 * (0.3 + 2 * n):
        return f"{first[0]}. {last}"
    if r < 0.15 * (0.3 + 2 * n):
        return f"{first} {last}".lower()
    return f"{first} {last}"
