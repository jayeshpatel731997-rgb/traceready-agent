"""Central business-rule configuration; never hide rule values in code."""

# FDA requests generally require records/sortable output within 24 hours.
FDA_REQUEST_RESPONSE_HOURS = 24

# Prototype operational threshold: escalate unresolved requests with four hours
# or less remaining. This is a workflow assumption, not an FDA rule.
NEAR_DEADLINE_HOURS = 4

# Prototype forcing-function date. See DECISIONS.md for the enforcement caveat.
COMPLIANCE_DATE = "2028-07-20"

# CTE names defined by 21 CFR Part 1, Subpart S.
CTE_TYPES = (
    "harvesting",
    "cooling",
    "initial_packing",
    "first_receiving",
    "shipping",
    "receiving",
    "transformation",
)

# Conservative prototype proxy only; FDA does not mandate one universal syntax.
TLC_FORMAT_PATTERN = r"^[A-Z0-9][A-Z0-9._-]{2,49}$"

# Sample, not exhaustive, categories from FDA's Food Traceability List.
FOOD_TRACEABILITY_LIST = (
    "leafy greens",
    "fresh-cut produce",
    "shell eggs",
    "certain cheeses",
    "nut butters",
    "melons",
    "tomatoes",
    "peppers",
    "sprouts",
    "tropical tree fruits",
    "specific seafood",
)

# CFR-aligned baseline plus explicit romaine-demo profiles. Requirements vary by
# CTE and circumstance; this prototype mapping is not universal legal advice.
REQUIRED_KDES_BY_CTE = {
    "harvesting": ("tlc", "product_description", "quantity", "unit_of_measure", "location", "event_date"),
    "cooling": ("tlc", "product_description", "quantity", "unit_of_measure", "location", "event_date"),
    "initial_packing": ("tlc", "tlc_source", "tlc_source_location", "product_description", "quantity", "unit_of_measure", "location", "event_date", "reference_doc_type", "reference_doc_number"),
    "first_receiving": ("tlc", "tlc_source", "tlc_source_location", "product_description", "quantity", "unit_of_measure", "location", "event_date", "reference_doc_type", "reference_doc_number"),
    "shipping": ("tlc", "tlc_source", "tlc_source_location", "product_description", "quantity", "unit_of_measure", "ship_from", "ship_to", "event_date", "reference_doc_type", "reference_doc_number"),
    "receiving": ("tlc", "tlc_source", "tlc_source_location", "product_description", "quantity", "unit_of_measure", "ship_from", "ship_to", "event_date", "reference_doc_type", "reference_doc_number"),
    "transformation": ("input_tlcs", "output_tlc", "tlc_source", "tlc_source_location", "product_description", "quantity", "unit_of_measure", "location", "event_date", "reference_doc_type", "reference_doc_number"),
}

KDE_PROFILES = {"baseline": REQUIRED_KDES_BY_CTE, "romaine_demo": REQUIRED_KDES_BY_CTE}

# Extraction values below this confidence remain visible in ExtractedCTE but
# are withheld from canonical CTERecord payloads so deterministic rules see a gap.
MIN_EXTRACTION_CONFIDENCE = 0.80

# Verified against OpenAI's current GPT-5.6 and Structured Outputs docs. This
# path is dormant unless a user supplies OPENAI_API_KEY in their own environment.
OPENAI_MODEL = "gpt-5.6-sol"

# Deterministic identifier normalization. Only known separator variants collapse;
# other punctuation survives so potentially distinct identifiers do not merge.
IDENTIFIER_SEPARATOR_PATTERN = r"[\s._/\\]+"
IDENTIFIER_CANONICAL_SEPARATOR = "-"
DATE_INPUT_FORMATS = (
    "%Y-%m-%d",  # ISO 8601, preferred.
    "%Y.%m.%d",  # Synthetic receiving fixture format.
    "%m/%d/%Y",  # Explicit U.S. partner-document assumption; see DECISIONS.md.
)

# Local Vite development origins only; no wildcard browser access.
FRONTEND_DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")
