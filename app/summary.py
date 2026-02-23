# app/summary.py
# Generates a human-readable summary of the document processing result.
#
# The summary covers:
#   OCR quality assessment
#   Language detection result
#   Which fields were successfully extracted
#   Which fields are missing
#   A manual review recommendation based on overall confidence

from typing import Optional, Tuple, List


# Confidence thresholds used for assessment labels


OCR_HIGH_THRESHOLD    = 0.75   # OCR is reliable above this
OCR_LOW_THRESHOLD     = 0.40   # OCR is poor below this

FIELD_HIGH_THRESHOLD  = 0.80   # Field extraction is confident above this
FIELD_LOW_THRESHOLD   = 0.50   # Field extraction is uncertain below this

# If this many or more fields are missing/low-confidence → recommend manual review
REVIEW_TRIGGER_COUNT  = 2


def _assess_ocr_quality(ocr_confidence: float) -> str:
    """
    Returns a human-readable label for the OCR confidence score.

    Args:
        ocr_confidence: Float between 0.0 and 1.0.

    Returns:
        A descriptive quality label string.
    """
    if ocr_confidence >= OCR_HIGH_THRESHOLD:
        return f"high ({ocr_confidence:.0%})"
    elif ocr_confidence >= OCR_LOW_THRESHOLD:
        return f"moderate ({ocr_confidence:.0%})"
    else:
        return f"low ({ocr_confidence:.0%})"


def _assess_field(
    field_name: str,
    value: Optional[str],
    confidence: float
) -> Tuple[str, bool, bool]:
    """
    Produces a status sentence for a single extracted field.

    Args:
        field_name:  Display name of the field (e.g. "Name", "Date").
        value:       The extracted value, or None if not found.
        confidence:  Confidence score for this field (0.0 to 1.0).

    Returns:
        A tuple of:
            sentence     → Human-readable status string for this field.
            is_extracted → True if the field has a value.
            needs_review → True if this field warrants manual review.
    """
    if value is None:
        sentence     = f"• {field_name}: Not found in the document."
        is_extracted = False
        needs_review = True  # Missing fields always flag for review

    elif confidence >= FIELD_HIGH_THRESHOLD:
        sentence     = (
            f"• {field_name}: Extracted successfully — \"{value}\" "
            f"(confidence: {confidence:.0%})."
        )
        is_extracted = True
        needs_review = False

    elif confidence >= FIELD_LOW_THRESHOLD:
        sentence     = (
            f"• {field_name}: Extracted with moderate confidence — \"{value}\" "
            f"(confidence: {confidence:.0%}). Consider verifying."
        )
        is_extracted = True
        needs_review = True  # Moderate confidence → flag for review

    else:
        sentence     = (
            f"• {field_name}: Extracted with low confidence — \"{value}\" "
            f"(confidence: {confidence:.0%}). Manual verification strongly advised."
        )
        is_extracted = True
        needs_review = True  # Low confidence → always flag

    return sentence, is_extracted, needs_review


def _build_review_recommendation(
    needs_review_flags: List[bool],
    ocr_confidence: float,
    detected_language: str
) -> str:
    """
    Determines whether manual review is recommended and explains why.

    Args:
        needs_review_flags: List of booleans, one per field, indicating if
                            that field needs review.
        ocr_confidence:     Overall OCR quality score.
        detected_language:  Language code of the source document.

    Returns:
        A recommendation string to include at the end of the summary.
    """
    reasons = []

    # Count how many fields need attention
    flagged_count = sum(needs_review_flags)

    if ocr_confidence < OCR_LOW_THRESHOLD:
        reasons.append("OCR quality was poor, which may have corrupted the source text")

    if detected_language != "en":
        reasons.append(
            f"the document was translated from {detected_language}, "
            "and translation may have introduced minor inaccuracies"
        )

    if flagged_count >= REVIEW_TRIGGER_COUNT:
        reasons.append(
            f"{flagged_count} out of 4 fields were missing or extracted "
            "with low/moderate confidence"
        )

    if reasons:
        reason_text = "; ".join(reasons).capitalize() + "."
        return (
            f"⚠ Manual review is recommended. {reason_text} "
            f"Please verify the extracted data against the original document."
        )
    else:
        return (
            "✓ Extraction appears reliable. Manual review is not required, "
            "but spot-checking is always good practice."
        )


def generate_summary(
    ocr_confidence:    float,
    detected_language: str,
    language_name:     str,
    extracted_fields:  dict,
    field_confidence:  dict,
) -> str:
    """
    Generates the full human-readable summary for a processed document.

    Args:
        ocr_confidence:    Overall OCR quality score (0.0 to 1.0).
        detected_language: Detected language code (e.g. "fr", "en").
        language_name:     Human-readable language name (e.g. "French").
        extracted_fields:  Dict of { name, date, identifier, address } values.
        field_confidence:  Dict of { name, date, identifier, address } scores.

    Returns:
        A multi-line string summary of the processing result.
    """

    lines = []

    
    # Section 1: OCR Quality
    
    ocr_quality = _assess_ocr_quality(ocr_confidence)
    lines.append("=== Document Processing Summary ===\n")
    lines.append(f"OCR Quality: {ocr_quality}.")

    if ocr_confidence < OCR_LOW_THRESHOLD:
        lines.append(
            "  The document image quality appears poor. Extracted text may "
            "contain errors or be incomplete. Results should be treated with caution."
        )

    
    # Section 2: Language
    
    lines.append("")  # Blank line for readability
    if detected_language == "en":
        lines.append(f"Language: {language_name}. No translation was required.")
    else:
        lines.append(
            f"Language: {language_name} detected. "
            f"The document content was automatically translated into English "
            f"for further processing."
        )

    # Section 3: Field Extraction Results

    lines.append("")
    lines.append("Extracted Fields:")

    field_display_names = {
        "name":       "Name",
        "date":       "Date",
        "identifier": "Identifier",
        "address":    "Address",
    }

    needs_review_flags = []
    extracted_count    = 0

    for field_key, display_name in field_display_names.items():
        value      = extracted_fields.get(field_key)
        confidence = field_confidence.get(field_key, 0.0)

        sentence, is_extracted, needs_review = _assess_field(
            display_name, value, confidence
        )

        lines.append(sentence)
        needs_review_flags.append(needs_review)

        if is_extracted:
            extracted_count += 1

    
    # Section 4: Overall Statistics
    
    lines.append("")
    missing_count = 4 - extracted_count
    lines.append(
        f"Result: {extracted_count}/4 fields extracted successfully, "
        f"{missing_count}/4 field(s) not found."
    )

    # Section 5: Manual Review Recommendation

    lines.append("")
    recommendation = _build_review_recommendation(
        needs_review_flags,
        ocr_confidence,
        detected_language
    )
    lines.append(recommendation)

    return "\n".join(lines)