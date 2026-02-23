# app/extractor.py
# Extracts structured fields from translated English OCR text.
# Fields targeted: name, date, identifier, address.
#
# Approach:
#   - Regex patterns for structured data (dates, IDs)
#   - Keyword-context scanning for names and addresses
#   - Each field gets a confidence score (0.0 to 1.0)
#   - Missing fields are returned as None (serialized to null in JSON)
#
# No values are hardcoded — all extraction is pattern/context driven.

import re
from typing import Optional
from typing import Tuple
from dataclasses import dataclass


# Data container for a single extracted field result

@dataclass
class FieldResult:
    value:      Optional[str]   # Extracted value, or None if not found
    confidence: float           # Confidence score: 0.0 (not found) to 1.0 (high confidence)


# Date extraction


# Ordered list of (pattern, confidence) tuples.
# More specific / unambiguous formats get higher confidence scores.
DATE_PATTERNS = [
    # ISO format: 2024-01-31 or 2024/01/31
    (r"\b(\d{4}[-/]\d{2}[-/]\d{2})\b", 0.95),

    # Written month: January 31, 2024 / 31 January 2024
    (r"\b(\d{1,2}\s+(?:January|February|March|April|May|June|July|August|"
     r"September|October|November|December)\s+\d{4})\b", 0.92),
    (r"\b((?:January|February|March|April|May|June|July|August|"
     r"September|October|November|December)\s+\d{1,2},?\s+\d{4})\b", 0.92),

    # Abbreviated month: Jan 31, 2024 / 31 Jan 2024
    (r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?\s+\d{4})\b", 0.88),
    (r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?\s+\d{1,2},?\s+\d{4})\b", 0.88),

    # Numeric: DD/MM/YYYY or MM/DD/YYYY or DD-MM-YYYY
    (r"\b(\d{2}[-/]\d{2}[-/]\d{4})\b", 0.75),

    # Partial: Month Year only — e.g. "March 2024"
    (r"\b((?:January|February|March|April|May|June|July|August|"
     r"September|October|November|December)\s+\d{4})\b", 0.65),
]


def extract_date(text: str) -> FieldResult:
    """
    Attempts to extract a date value from the text.
    Tries patterns from most to least specific, returns the first match.
    """
    for pattern, confidence in DATE_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return FieldResult(value=match.group(1).strip(), confidence=confidence)

    return FieldResult(value=None, confidence=0.0)


# Identifier extraction

# Patterns for common document ID formats
IDENTIFIER_PATTERNS = [
    # Passport number: 1–2 letters + 6–7 digits
    (r"\b([A-Z]{1,2}\d{6,7})\b", 0.92),

    # National ID / SSN-like: XXX-XX-XXXX
    (r"\b(\d{3}-\d{2}-\d{4})\b", 0.95),

    # Generic alphanumeric ID: mix of letters and digits, 6–16 chars
    # Must have at least 2 letters and 2 digits to avoid false positives
    (r"\b([A-Z]{2,4}\d{4,10})\b", 0.85),
    (r"\b(\d{4,6}[A-Z]{2,4}\d{2,6})\b", 0.80),

    # Reference / tracking numbers with label context
    (r"(?:ID|Ref|No|Number|#)[:\s#]*([A-Z0-9\-]{5,20})\b", 0.88),

    # Pure numeric IDs with keyword context (invoice, policy, case, etc.)
    (r"(?:Invoice|Policy|Case|File|Account|Registration|License)"
     r"[\s#:]*([A-Z0-9\-]{4,20})\b", 0.82),

    # Long pure numeric IDs (8–16 digits) — lower confidence, easy false positive
    (r"\b(\d{8,16})\b", 0.55),
]


def extract_identifier(text: str) -> FieldResult:
    """
    Attempts to extract an ID-like value from the text.
    Tries patterns from most to least specific.
    """
    for pattern, confidence in IDENTIFIER_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            # Use group(1) to capture just the ID value, not keyword context
            value = match.group(1).strip()
            return FieldResult(value=value, confidence=confidence)

    return FieldResult(value=None, confidence=0.0)


# Name extraction

# Keywords that commonly precede a person's name in documents
NAME_TRIGGER_KEYWORDS = [
    "name", "full name", "applicant", "patient", "employee",
    "candidate", "holder", "issued to", "owner", "client",
    "customer", "member", "bearer", "resident", "student"
]

# Regex for a basic proper-noun name: 2–4 capitalized words
# Allows hyphens and apostrophes (e.g. "Mary-Jane O'Brien")
NAME_PATTERN = re.compile(
    r"\b([A-Z][a-z'-]+(?:\s+[A-Z][a-z'-]+){1,3})\b"
)


def extract_name(text: str) -> FieldResult:
    """
    Attempts to extract a person's name from the text.

    Strategy:
    1. Look for name-trigger keywords followed by a capitalized name nearby.
    2. Fall back to finding the first plausible proper-noun name sequence
       in the document if no keyword context is found.
    """
    lines = text.split("\n")

    # --- Pass 1: Keyword-context search ---
    for i, line in enumerate(lines):
        line_lower = line.lower()
        for keyword in NAME_TRIGGER_KEYWORDS:
            if keyword in line_lower:
                # Search for a name on the same line or the next line
                search_scope = line + " " + (lines[i + 1] if i + 1 < len(lines) else "")
                # Remove the keyword itself from scope to avoid matching it
                search_scope = re.sub(re.escape(keyword), "", search_scope, flags=re.IGNORECASE)

                match = NAME_PATTERN.search(search_scope)
                if match:
                    candidate = match.group(1).strip()
                    # Sanity check: reject overly short or common false positives
                    if _is_plausible_name(candidate):
                        return FieldResult(value=candidate, confidence=0.85)

    # --- Pass 2: First plausible proper-noun sequence in the document ---
    for match in NAME_PATTERN.finditer(text):
        candidate = match.group(1).strip()
        if _is_plausible_name(candidate):
            # Lower confidence since there's no keyword context to validate it
            return FieldResult(value=candidate, confidence=0.50)

    return FieldResult(value=None, confidence=0.0)


# Common non-name capitalized phrases to filter out during name extraction
_FALSE_POSITIVE_NAMES = {
    "United States", "New York", "Los Angeles", "San Francisco",
    "Date Of", "Date Of Birth", "Place Of", "Republic Of",
    "Ministry Of", "Department Of", "Government Of",
    "January", "February", "March", "April", "June",
    "July", "August", "September", "October", "November", "December",
}


def _is_plausible_name(candidate: str) -> bool:
    """
    Heuristic filter to reject common false positives for names.

    Rules:
    - Must be at least 2 words
    - Must not be a known false-positive phrase
    - Must not be entirely uppercase (likely a heading/label, not a name)
    - Each word must be reasonably short (names are rarely > 20 chars per part)
    """
    if not candidate or candidate in _FALSE_POSITIVE_NAMES:
        return False

    words = candidate.split()
    if len(words) < 2:
        return False
    if candidate.isupper():
        return False
    if any(len(w) > 20 for w in words):
        return False

    return True


# Address extraction

# Keywords that commonly appear near addresses in documents
ADDRESS_TRIGGER_KEYWORDS = [
    "address", "residence", "location", "street", "avenue", "road",
    "lane", "blvd", "boulevard", "place", "city", "state", "zip",
    "postal", "po box", "district", "province", "county", "apt",
    "suite", "floor", "building", "flat", "plot"
]

# Pattern to detect a line that looks like it contains address components
# Looks for: number + street name, or city/state/zip combinations
ADDRESS_LINE_PATTERN = re.compile(
    r"\b\d{1,5}\s+[A-Za-z0-9\s,\.'-]{5,60}"   # Street number + name
    r"|\b[A-Z][a-z]+(?:,\s*[A-Z]{2})?\s+\d{5}(?:-\d{4})?\b"  # City, ST 12345
    r"|\bP\.?\s*O\.?\s*Box\s+\d+\b",           # PO Box
    re.IGNORECASE
)


def extract_address(text: str) -> FieldResult:
    """
    Attempts to extract an address from the text.

    Strategy:
    1. Look for address-trigger keywords and capture nearby content.
    2. Fall back to pattern-matching for address-like structures.
    """
    lines = text.split("\n")

    # --- Pass 1: Keyword-context search ---
    for i, line in enumerate(lines):
        line_lower = line.lower()
        for keyword in ADDRESS_TRIGGER_KEYWORDS:
            if keyword in line_lower:
                # Collect this line and up to 2 following lines as the address block
                address_lines = [line.strip()]
                for j in range(1, 3):
                    if i + j < len(lines) and lines[i + j].strip():
                        address_lines.append(lines[i + j].strip())

                address_candidate = ", ".join(
                    l for l in address_lines if l
                )

                # Clean up the trigger keyword label itself from the value
                for kw in ADDRESS_TRIGGER_KEYWORDS:
                    address_candidate = re.sub(
                        rf"(?i)^{re.escape(kw)}\s*[:\-]?\s*", "",
                        address_candidate
                    ).strip()

                if len(address_candidate) > 5:
                    return FieldResult(value=address_candidate, confidence=0.80)

    # --- Pass 2: Structural pattern match ---
    match = ADDRESS_LINE_PATTERN.search(text)
    if match:
        return FieldResult(value=match.group(0).strip(), confidence=0.55)

    return FieldResult(value=None, confidence=0.0)


# Main extractor entry point

def extract_fields(text: str) -> Tuple[dict, dict]:
    """
    Runs all field extractors on the provided text and returns
    both the extracted values and their confidence scores.

    Args:
        text: Translated English text from OCR output.

    Returns:
        A tuple of two dicts:
            extracted_fields  → { name, date, identifier, address }
            field_confidence  → { name, date, identifier, address }
        Missing fields have value None and confidence 0.0.
    """
    if not text or not text.strip():
        # Return all-null result if text is empty
        empty_fields = {"name": None, "date": None, "identifier": None, "address": None}
        zero_conf    = {"name": 0.0,  "date": 0.0,  "identifier": 0.0,  "address": 0.0}
        return empty_fields, zero_conf

    name_result       = extract_name(text)
    date_result       = extract_date(text)
    identifier_result = extract_identifier(text)
    address_result    = extract_address(text)

    extracted_fields = {
        "name":       name_result.value,
        "date":       date_result.value,
        "identifier": identifier_result.value,
        "address":    address_result.value,
    }

    field_confidence = {
        "name":       name_result.confidence,
        "date":       date_result.confidence,
        "identifier": identifier_result.confidence,
        "address":    address_result.confidence,
    }

    return extracted_fields, field_confidence