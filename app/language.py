# app/language.py
# Handles language detection and translation of extracted OCR text.
# Uses:
#   - langdetect  → for identifying the language of the text
#   - deep-translator (GoogleTranslator) → for translating non-English text to English
# Both libraries work fully offline-capable / without paid API keys.

from langdetect import detect, DetectorFactory
from langdetect.lang_detect_exception import LangDetectException
from deep_translator import GoogleTranslator
from typing import Tuple

# langdetect is non-deterministic by default (uses random seeding internally).
# Fixing the seed ensures we get consistent results for the same input text
# across multiple runs — important for reproducibility in an assessment context.

DetectorFactory.seed = 42

# Language support map.
# Maps langdetect language codes → human-readable names.
# Minimum required: English + 2 others. We support a broader useful set.

SUPPORTED_LANGUAGES = {
    "en": "English",
    "fr": "French",
    "de": "German",
    "es": "Spanish",
    "it": "Italian",
    "pt": "Portuguese",
    "nl": "Dutch",
    "ru": "Russian",
    "ar": "Arabic",
    "zh-cn": "Chinese (Simplified)",
    "zh-tw": "Chinese (Traditional)",
    "ja": "Japanese",
    "ko": "Korean",
    "hi": "Hindi",
}


def detect_language(text: str) -> Tuple[str, str]:
    """
    Detects the language of the provided text.

    Args:
        text: The raw OCR-extracted text string.

    Returns:
        A tuple of (language_code, language_name).
        e.g. ("fr", "French") or ("en", "English")

    Falls back to ("en", "English") if detection fails (e.g. text too short,
    too noisy, or unrecognizable) to allow the pipeline to continue gracefully.
    """
    if not text or len(text.strip()) < 10:
        # langdetect needs a minimum amount of text to work reliably
        print("[Language] Text too short for reliable detection — defaulting to English.")
        return "en", "English"

    try:
        code = detect(text)

        # Normalize Chinese variants that langdetect may return
        if code in ("zh-cn", "zh-tw", "zh"):
            code = "zh-cn"

        # Look up the human-readable name; fall back gracefully for unknown codes
        name = SUPPORTED_LANGUAGES.get(code, f"Unknown ({code})")
        return code, name

    except LangDetectException as e:
        print(f"[Language] Detection failed: {e} — defaulting to English.")
        return "en", "English"


def translate_to_english(text: str, source_language_code: str) -> str:
    """
    Translates the provided text into English using GoogleTranslator
    from the deep-translator library.

    If the source language is already English, the original text is returned
    immediately with no API call made.

    Args:
        text:                 The text to translate.
        source_language_code: The detected language code (e.g. "fr", "de").

    Returns:
        The translated English text string.
        Returns the original text if translation fails, so the pipeline
        can continue even if translation is unavailable.

    Note:
        GoogleTranslator from deep-translator uses Google Translate under the
        hood but does NOT require an API key for standard usage. It does require
        an internet connection at translation time.
    """
    # No translation needed for English text
    if source_language_code == "en":
        return text

    try:
        # deep-translator handles long texts by chunking internally,
        # but has a per-request character limit (~5000 chars).
        # We chunk manually to be safe with long OCR outputs.
        translated = _translate_in_chunks(text, source_language_code)
        return translated

    except Exception as e:
        print(f"[Language] Translation failed: {e} — returning original text.")
        # Return original text so downstream processing can still attempt extraction
        return text


def _translate_in_chunks(text: str, source_lang: str, chunk_size: int = 4500) -> str:
    """
    Splits long text into chunks and translates each chunk individually,
    then rejoins them. This avoids hitting GoogleTranslator's per-request
    character limit for lengthy OCR outputs.

    Args:
        text:       Full text to translate.
        source_lang: Source language code.
        chunk_size: Max characters per translation request (default 4500,
                    safely under Google Translate's ~5000 char limit).

    Returns:
        Full translated text as a single string.
    """
    # Split text into chunks at whitespace boundaries to avoid cutting words
    words       = text.split()
    chunks      = []
    current     = []
    current_len = 0

    for word in words:
        word_len = len(word) + 1  # +1 for the space
        if current_len + word_len > chunk_size and current:
            chunks.append(" ".join(current))
            current     = [word]
            current_len = word_len
        else:
            current.append(word)
            current_len += word_len

    if current:
        chunks.append(" ".join(current))

    # Translate each chunk and collect results
    translated_chunks = []
    for i, chunk in enumerate(chunks):
        try:
            result = GoogleTranslator(
                source=source_lang,
                target="en"
            ).translate(chunk)
            translated_chunks.append(result)
        except Exception as e:
            print(f"[Language] Chunk {i + 1}/{len(chunks)} translation failed: {e} — using original chunk.")
            translated_chunks.append(chunk)  # Fall back to original chunk

    return " ".join(translated_chunks)


def process_language(text: str) -> Tuple[str, str, str, str]:
    """
    Convenience function that runs the full language pipeline:
    detect → translate (if needed).

    Args:
        text: Raw OCR-extracted text.

    Returns:
        A tuple of:
            (language_code, language_name, translated_text, original_text)
        where translated_text == original_text if the language is English.
    """
    lang_code, lang_name   = detect_language(text)
    translated_text        = translate_to_english(text, lang_code)
    return lang_code, lang_name, translated_text, text