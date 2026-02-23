# app/main.py
# FastAPI application entry point.
# Exposes two endpoints:
#   POST /process-document  → Upload a document, trigger OCR + processing pipeline
#   GET  /result/{request_id} → Retrieve the full result for a processed document
#
# Pipeline flow:
#   Upload → OCR → Language Detection → Translation → Field Extraction → Summary → Store → Respond

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import JSONResponse

from app.database  import init_db, save_result, get_result
from app.ocr       import run_ocr, SUPPORTED_TYPES
from app.language  import process_language
from app.extractor import extract_fields
from app.summary   import generate_summary
from app.schemas   import (
    ProcessDocumentResponse,
    DocumentResultResponse,
    ExtractedFields,
    FieldConfidence,
    ErrorResponse,
)


# Lifespan — runs startup/shutdown logic around the app's lifetime

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan context manager.
    Code before `yield` runs at startup; code after runs at shutdown.
    """
    # Initialize the SQLite database (creates table if not exists)
    init_db()
    print("[Startup] Database initialized.")
    yield
    # Nothing to clean up on shutdown for SQLite, but hook is here if needed
    print("[Shutdown] Application shutting down.")



# App instance


app = FastAPI(
    title="Intelligent Document & Language Processing Service",
    description=(
        "Accepts uploaded PDF or image documents, extracts text via Tesseract OCR, "
        "detects language, translates to English if needed, extracts structured fields, "
        "and stores results retrievable by a unique request ID."
    ),
    version="1.0.0",
    lifespan=lifespan,
)



# POST /process-document

@app.post(
    "/process-document",
    response_model=ProcessDocumentResponse,
    status_code=202,
    summary="Upload a document for OCR and intelligent field extraction",
    responses={
        400: {"model": ErrorResponse, "description": "Unsupported file type or empty file"},
        422: {"model": ErrorResponse, "description": "Validation error"},
        500: {"model": ErrorResponse, "description": "Internal processing error"},
    }
)
async def process_document(file: UploadFile = File(...)):
    """
    Accepts a PDF or image file upload and runs the full processing pipeline:

    1. Read uploaded file bytes
    2. Run Tesseract OCR → extract raw text + OCR confidence score
    3. Detect language of extracted text
    4. Translate to English if not already English
    5. Extract structured fields (name, date, identifier, address)
    6. Generate a human-readable summary
    7. Store all results in SQLite with a unique request_id
    8. Return request_id + OCR confidence score immediately
    """

    # --- Step 0: Validate file was actually uploaded ---
    if not file or not file.filename:
        raise HTTPException(
            status_code=400,
            detail="No file was uploaded. Please attach a PDF or image file."
        )

    filename = file.filename.strip()

    # --- Step 1: Read file bytes ---
    try:
        file_bytes = await file.read()
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to read uploaded file: {str(e)}"
        )

    if not file_bytes:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is empty. Please upload a valid document."
        )

    # --- Step 2: Run OCR ---
    try:
        raw_text, ocr_confidence = run_ocr(file_bytes, filename)
    except ValueError as e:
        # Unsupported file type
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        # OCR produced no output (blank/corrupt document)
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"OCR processing failed unexpectedly: {str(e)}"
        )

    # --- Step 3 & 4: Language detection + Translation ---
    try:
        lang_code, lang_name, translated_text, original_text = process_language(raw_text)
    except Exception as e:
        # Non-fatal: fall back to treating text as English if language processing fails
        print(f"[Warning] Language processing failed: {e} — treating as English.")
        lang_code       = "en"
        lang_name       = "English"
        translated_text = raw_text
        original_text   = raw_text

    # --- Step 5: Field extraction ---
    try:
        extracted_fields, field_confidence = extract_fields(translated_text)
    except Exception as e:
        print(f"[Warning] Field extraction failed: {e} — returning null fields.")
        extracted_fields = {"name": None, "date": None, "identifier": None, "address": None}
        field_confidence = {"name": 0.0,  "date": 0.0,  "identifier": 0.0,  "address": 0.0}

    # --- Step 6: Generate summary ---
    try:
        summary = generate_summary(
            ocr_confidence    = ocr_confidence,
            detected_language = lang_code,
            language_name     = lang_name,
            extracted_fields  = extracted_fields,
            field_confidence  = field_confidence,
        )
    except Exception as e:
        print(f"[Warning] Summary generation failed: {e}")
        summary = "Summary could not be generated due to an internal error."

    # --- Step 7: Generate unique request ID and persist result ---
    request_id = str(uuid.uuid4())

    try:
        save_result(
            request_id        = request_id,
            original_text     = original_text,
            detected_language = f"{lang_code} ({lang_name})",
            translated_text   = translated_text,
            extracted_fields  = extracted_fields,
            field_confidence  = field_confidence,
            summary           = summary,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to store processing result: {str(e)}"
        )

    # --- Step 8: Return immediate response ---
    return ProcessDocumentResponse(
        request_id     = request_id,
        message        = (
            "Document processed successfully. "
            f"Use GET /result/{request_id} to retrieve the full result."
        ),
        ocr_confidence = ocr_confidence,
    )


# GET /result/{request_id}

@app.get(
    "/result/{request_id}",
    response_model=DocumentResultResponse,
    status_code=200,
    summary="Retrieve the full processing result for a given request ID",
    responses={
        404: {"model": ErrorResponse, "description": "Request ID not found"},
        500: {"model": ErrorResponse, "description": "Internal retrieval error"},
    }
)
async def get_document_result(request_id: str):
    """
    Retrieves the full stored processing result for the given request_id.

    Returns:
        - original_text
        - detected_language
        - translated_text
        - extracted_fields (name, date, identifier, address)
        - field_confidence scores
        - human-readable summary
    """

    # --- Fetch from database ---
    try:
        result = get_result(request_id)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Database retrieval failed: {str(e)}"
        )

    # --- Return 404 if not found ---
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No result found for request_id '{request_id}'. "
                "Please ensure the ID is correct and the document has been processed."
            )
        )

    # --- Deserialize and build response ---
    try:
        fields = result["extracted_fields"]
        confs  = result["field_confidence"]

        return DocumentResultResponse(
            request_id        = result["request_id"],
            original_text     = result["original_text"],
            detected_language = result["detected_language"],
            translated_text   = result["translated_text"],
            extracted_fields  = ExtractedFields(
                name       = fields.get("name"),
                date       = fields.get("date"),
                identifier = fields.get("identifier"),
                address    = fields.get("address"),
            ),
            field_confidence  = FieldConfidence(
                name       = confs.get("name",       0.0),
                date       = confs.get("date",       0.0),
                identifier = confs.get("identifier", 0.0),
                address    = confs.get("address",    0.0),
            ),
            summary           = result["summary"],
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to serialize result: {str(e)}"
        )


# Health check endpoint (bonus — useful for testing the service is alive)

@app.get("/health", include_in_schema=True, summary="Health check")
async def health_check():
    """Returns a simple alive confirmation."""
    return {"status": "ok", "service": "Document Processing API"}