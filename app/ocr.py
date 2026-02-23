# app/ocr.py
# Handles document ingestion and OCR text extraction using locally installed Tesseract.
# Supports both PDF and image files (PNG, JPG, JPEG, TIFF, BMP).

import pytesseract
from PIL import Image
import fitz  # PyMuPDF — used to convert PDF pages into images
import io
import os
from typing import Tuple

# Point pytesseract to the local Tesseract installation on Windows.
# This MUST be set before any pytesseract calls are made.

pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# Supported file extensions
SUPPORTED_IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".tiff", ".bmp"}
SUPPORTED_TYPES       = SUPPORTED_IMAGE_TYPES | {".pdf"}


def _pdf_to_images(file_bytes: bytes) -> list[Image.Image]:
    """
    Converts each page of a PDF into a PIL Image using PyMuPDF (fitz).

    Args:
        file_bytes: Raw bytes of the uploaded PDF file.

    Returns:
        A list of PIL Image objects, one per PDF page.
    """
    images = []
    # Open the PDF from raw bytes (no temp file needed)
    pdf_document = fitz.open(stream=file_bytes, filetype="pdf")

    for page_num in range(len(pdf_document)):
        page = pdf_document[page_num]

        # Render page to a pixel map at 2x zoom for better OCR accuracy
        matrix = fitz.Matrix(2.0, 2.0)
        pix = page.get_pixmap(matrix=matrix)

        # Convert the pixmap to PNG bytes, then load into PIL
        img_bytes = pix.tobytes("png")
        image = Image.open(io.BytesIO(img_bytes))
        images.append(image)

    pdf_document.close()
    return images


def _extract_text_from_image(image: Image.Image) -> Tuple[str, float]:
    """
    Runs Tesseract OCR on a single PIL Image.

    Uses pytesseract.image_to_data() to get per-word confidence scores,
    which lets us compute a real aggregate confidence rather than simulating one.

    Args:
        image: A PIL Image object.

    Returns:
        A tuple of (extracted_text, average_confidence_score).
        Confidence is a float between 0.0 and 1.0.
    """
    # Get detailed OCR data including per-word confidence values
    ocr_data = pytesseract.image_to_data(
        image,
        output_type=pytesseract.Output.DICT,
        config="--psm 3"  # PSM 3 = fully automatic page segmentation (default)
    )

    words       = []
    confidences = []

    for i, word in enumerate(ocr_data["text"]):
        word = word.strip()
        conf = int(ocr_data["conf"][i])

        # Tesseract returns conf = -1 for non-text blocks (layout elements)
        # We only collect actual recognized words with conf >= 0
        if word and conf >= 0:
            words.append(word)
            confidences.append(conf)

    extracted_text = " ".join(words)

    # Compute average confidence and normalize to 0.0–1.0 range
    # Tesseract confidence is 0–100
    if confidences:
        avg_confidence = round(sum(confidences) / len(confidences) / 100, 4)
    else:
        avg_confidence = 0.0  # No words detected → zero confidence

    return extracted_text, avg_confidence


def run_ocr(file_bytes: bytes, filename: str) -> Tuple[str, float]:
    """
    Main entry point for OCR processing.

    Determines the file type, routes to the appropriate handler,
    and returns the full extracted text and overall confidence score.

    Args:
        file_bytes: Raw bytes of the uploaded file.
        filename:   Original filename (used to determine file type by extension).

    Returns:
        A tuple of (full_extracted_text, ocr_confidence_score).

    Raises:
        ValueError: If the file type is not supported.
        RuntimeError: If OCR extraction fails or produces no output.
    """
    ext = os.path.splitext(filename)[-1].lower()

    if ext not in SUPPORTED_TYPES:
        raise ValueError(
            f"Unsupported file type '{ext}'. "
            f"Accepted types: {', '.join(sorted(SUPPORTED_TYPES))}"
        )

    images = []

    if ext == ".pdf":
        # Convert all PDF pages to images first
        images = _pdf_to_images(file_bytes)
        if not images:
            raise RuntimeError("PDF appears to be empty — no pages could be rendered.")
    else:
        # Load image directly from bytes
        image = Image.open(io.BytesIO(file_bytes))
        images = [image]

    # Run OCR on each page/image and collect results
    all_texts       = []
    all_confidences = []

    for idx, image in enumerate(images):
        try:
            text, conf = _extract_text_from_image(image)
            if text:
                all_texts.append(text)
                all_confidences.append(conf)
        except Exception as e:
            # Log the page failure but continue processing remaining pages
            print(f"[OCR] Warning: Failed to process page {idx + 1} — {e}")

    # Combine all pages into one text block
    full_text = "\n\n".join(all_texts).strip()

    if not full_text:
        raise RuntimeError(
            "OCR extraction produced no text. "
            "The document may be blank, corrupted, or unreadable."
        )

    # Overall confidence = average across all successfully processed pages
    overall_confidence = (
        round(sum(all_confidences) / len(all_confidences), 4)
        if all_confidences else 0.0
    )

    return full_text, overall_confidence