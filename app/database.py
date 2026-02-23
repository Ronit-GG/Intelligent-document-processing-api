# app/database.py
# Handles all SQLite database operations for storing and retrieving OCR results.

import sqlite3
import json
import os
from datetime import datetime
from typing import Optional

# Force absolute DB path resolution
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "results.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS results (
                request_id      TEXT PRIMARY KEY,
                original_text   TEXT,
                detected_language TEXT,
                translated_text TEXT,
                extracted_fields TEXT,
                field_confidence TEXT,
                summary         TEXT,
                created_at      TEXT
            )
        """)
        conn.commit()
    finally:
        conn.close()


def save_result(
    request_id: str,
    original_text: str,
    detected_language: str,
    translated_text: str,
    extracted_fields: dict,
    field_confidence: dict,
    summary: str
):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO results (
                request_id, original_text, detected_language, translated_text,
                extracted_fields, field_confidence, summary, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            request_id,
            original_text,
            detected_language,
            translated_text,
            json.dumps(extracted_fields),
            json.dumps(field_confidence),
            summary,
            datetime.utcnow().isoformat()
        ))
        conn.commit()
    finally:
        conn.close()


def get_result(request_id: str) -> Optional[dict]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM results WHERE request_id = ?", (request_id,)
        )
        row = cursor.fetchone()

        if row is None:
            return None

        result = dict(row)
        result["extracted_fields"] = json.loads(result["extracted_fields"])
        result["field_confidence"] = json.loads(result["field_confidence"])
        return result
    finally:
        conn.close()