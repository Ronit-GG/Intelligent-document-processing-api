# app/schemas.py
# Pydantic models for request/response validation and serialization.
# FastAPI uses these to auto-validate inputs, serialize outputs, and generate OpenAPI docs.

from pydantic import BaseModel
from pydantic import ConfigDict
from typing import Optional


# Nested models


class ExtractedFields(BaseModel):
    """
    Represents the four key fields we attempt to extract from the document.
    All fields are Optional since the document may not contain all of them.
    """
    name:       Optional[str] = None
    date:       Optional[str] = None
    identifier: Optional[str] = None
    address:    Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class FieldConfidence(BaseModel):
    """
    Confidence scores (0.0 to 1.0) for each extracted field.
    A score of 0.0 means the field was not found / very uncertain.
    A score of 1.0 means high confidence in the extracted value.
    """
    name:       float = 0.0
    date:       float = 0.0
    identifier: float = 0.0
    address:    float = 0.0

    model_config = ConfigDict(from_attributes=True)


# API response models

class ProcessDocumentResponse(BaseModel):
    """
    Immediate response returned by POST /process-document.
    The client should use the request_id to poll GET /result/{request_id}.
    """
    request_id:    str
    message:       str
    ocr_confidence: float  # Approximate OCR quality score (0.0 to 1.0)


class DocumentResultResponse(BaseModel):
    """
    Full result returned by GET /result/{request_id}.
    Contains all processed data for the uploaded document.
    """
    request_id:        str
    original_text:     str
    detected_language: str
    translated_text:   str
    extracted_fields:  ExtractedFields
    field_confidence:  FieldConfidence
    summary:           str


# Error response model

class ErrorResponse(BaseModel):
    """
    Standard error response shape used across all error cases.
    Keeps error responses consistent and machine-readable.
    """
    error:   str   # Short error code or category  e.g. "not_found"
    detail:  str   # Human-readable explanation of what went wrong