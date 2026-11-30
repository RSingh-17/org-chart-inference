"""Static configuration for the synthetic org-chart dataset generator."""
from datetime import date

# The dataset is "as of" this date (used for start dates).
AS_OF = date(2026, 11, 28)

# Seniority ranks. Lower = more senior. A manager always has a strictly lower rank than its reports.
RANK_CEO, RANK_EXEC, RANK_VP, RANK_DIR, RANK_MGR, RANK_LEAD, RANK_IC, RANK_JR = range(8)

FUNCTIONS = [
    "Engineering", "Data", "Product", "Design", "Sales", "Marketing", "Customer Success",
    "Support", "Operations", "Finance", "People", "Legal", "Security", "IT",
]

BASE_SHARE = {
    "Engineering": 0.20, "Data": 0.05, "Product": 0.05, "Design": 0.03, "Sales": 0.16,
    "Marketing": 0.07, "Customer Success": 0.07, "Support": 0.07, "Operations": 0.09,
    "Finance": 0.05, "People": 0.04, "Legal": 0.02, "Security": 0.02, "IT": 0.03,
}

# name: (weight, {function: headcount multiplier})
INDUSTRIES = {
    "SaaS": (0.22, {"Engineering": 1.5, "Data": 1.4, "Product": 1.5, "Operations": 0.5}),
    "Fintech": (0.10, {"Security": 2.5, "Legal": 2.5, "Data": 1.8, "Finance": 1.5}),
    "Healthcare": (0.10, {"Operations": 1.8, "Legal": 1.6, "Support": 1.2, "Engineering": 0.5, "Sales": 0.7}),
    "Manufacturing": (0.12, {"Operations": 3.5, "Engineering": 0.6, "Product": 0.5, "Design": 0.4, "Data": 0.4}),
    "Retail & eCommerce": (0.12, {"Sales": 1.6, "Operations": 2.0, "Marketing": 1.6, "Support": 1.5, "Engineering": 0.6}),
    "Logistics": (0.08, {"Operations": 4.0, "IT": 1.6, "Support": 1.4, "Engineering": 0.4, "Design": 0.2}),
    "Energy & Resources": (0.06, {"Operations": 3.0, "Legal": 1.5, "Security": 1.4, "Engineering": 0.7}),
    "Education": (0.06, {"Support": 1.5, "Marketing": 1.3, "Operations": 1.4, "Sales": 0.8}),
    "Media & Marketing": (0.07, {"Marketing": 3.0, "Design": 2.5, "Sales": 1.3, "Engineering": 0.5}),
    "Professional Services": (0.07, {"Sales": 1.4, "Finance": 1.5, "Customer Success": 1.5, "Engineering": 0.4}),
}

# Which C-level owns which functions. Missing C-level => function heads report to the CEO.
EXEC_CLUSTERS = {
    "CTO": ["Engineering", "Data", "Security", "IT"],
    "CPO": ["Product", "Design"],
    "CRO": ["Sales", "Customer Success"],
    "CMO": ["Marketing"],
    "COO": ["Operations", "Support"],
    "CFO": ["Finance", "Legal"],
    "CHRO": ["People"],
}
EXEC_LONG = {
    "CTO": "Chief Technology Officer", "CPO": "Chief Product Officer", "CRO": "Chief Revenue Officer",
    "CMO": "Chief Marketing Officer", "COO": "Chief Operating Officer", "CFO": "Chief Financial Officer",
    "CHRO": "Chief People Officer",
}
# Probability that a given C-level exists, by company size band: (max_size, probability)
EXEC_PRESENCE = [(150, 0.0), (250, 0.35), (500, 0.75), (10**9, 0.95)]

FUNCTION_TO_EXEC = {f: e for e, fs in EXEC_CLUSTERS.items() for f in fs}

ARCHETYPES = {"hierarchical": 0.45, "flat_startup": 0.20, "matrix": 0.15, "regional": 0.20}
REGIONAL_FUNCTIONS = {"Sales", "Customer Success", "Support", "Operations"}

CITIES = {
    "AMER": [("New York", "US"), ("San Francisco", "US"), ("Austin", "US"), ("Chicago", "US"),
             ("Boston", "US"), ("Seattle", "US"), ("Toronto", "CA"), ("Vancouver", "CA")],
    "APAC": [("Sydney", "AU"), ("Melbourne", "AU"), ("Brisbane", "AU"), ("Auckland", "NZ"),
             ("Singapore", "SG"), ("Bengaluru", "IN"), ("Mumbai", "IN"), ("Tokyo", "JP")],
    "EMEA": [("London", "GB"), ("Dublin", "IE"), ("Berlin", "DE")],
}
HQ_REGION_WEIGHTS = {"AMER": 0.45, "APAC": 0.45, "EMEA": 0.10}

NOISE_LEVELS = {"low": 0.08, "medium": 0.25, "high": 0.50}
NOISE_WEIGHTS = {"low": 0.30, "medium": 0.45, "high": 0.25}

# source system: (sampling weight, noise multiplier)
SOURCE_SYSTEMS = {
    "hris_export": (0.30, 0.6),
    "crm_contacts": (0.25, 1.2),
    "linkedin_import": (0.25, 1.0),
    "web_scrape": (0.20, 1.4),
}

MIN_EMPLOYEES = 100
