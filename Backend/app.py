from flask import Flask, request, jsonify, session
from flask_cors import CORS
from transformers.models.m2m_100 import (
    M2M100ForConditionalGeneration,
    M2M100Tokenizer,
)
from langdetect import detect
import logging
from datetime import datetime
from flask_caching import Cache
import os
import secrets
import traceback
import torch
import time
import hashlib
from functools import lru_cache
from threading import RLock

from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("app.log"), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(16))

# Configure CORS for the frontend origin in development and production
cors_origins = [
    origin.strip()
    for origin in os.environ.get(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]
CORS(app, resources={r"/*": {"origins": cors_origins}})


# Use both IP and session for rate limiting
def get_rate_limit_key():
    return f"{get_remote_address()}:{session.get('session_id', '')}"


session_limiter = Limiter(
    app=app, key_func=get_rate_limit_key, default_limits=["200 per day", "50 per hour"]
)

# Configure cache with more advanced settings
cache_config = {
    "CACHE_TYPE": "SimpleCache",
    "CACHE_DEFAULT_TIMEOUT": 3600,
    "CACHE_THRESHOLD": 1000,  # Maximum number of items the cache will store
}
cache = Cache(config=cache_config)
cache.init_app(app)


# Health check endpoint for Docker
@app.route("/health", methods=["GET"])
def health_check():
    return jsonify({"status": "healthy"}), 200


# Define model variables but don't load immediately
model_name = "facebook/m2m100_418M"
model = None
tokenizer = None
model_loaded_time = None
MODEL_MAX_AGE = 3600  # Unload model after 1 hour of inactivity to save memory
model_lock = RLock()

# Track last usage time for model unloading
last_model_usage = time.time()


# Lazy loading function for the model
def load_model():
    """
    Loads the translation model and tokenizer once, with thread-safe initialization.
    """
    global model, tokenizer, model_loaded_time, last_model_usage
    with model_lock:
        if model is None:
            try:
                logger.info(f"Loading model {model_name}...")
                start_time = time.time()
                model = M2M100ForConditionalGeneration.from_pretrained(model_name)
                tokenizer = M2M100Tokenizer.from_pretrained(model_name)
                model_loaded_time = time.time()
                load_time = model_loaded_time - start_time
                logger.info(f"Model loaded successfully in {load_time:.2f} seconds")
            except Exception as e:
                logger.error(f"Error loading model: {str(e)}")
                model = None
                tokenizer = None
                raise RuntimeError("Failed to load translation model") from e

    # Update last usage time
    last_model_usage = time.time()
    return model, tokenizer


def check_model_timeout():
    """Unload model if it hasn't been used for the maximum age period"""
    global model, tokenizer
    with model_lock:
        if model is not None and time.time() - last_model_usage > MODEL_MAX_AGE:
            logger.info(f"Unloading model due to inactivity ({MODEL_MAX_AGE} seconds)")
            model = None
            tokenizer = None
            if torch.cuda.is_available():
                torch.cuda.empty_cache()


# Add LRU cache for recent translations to avoid recomputing the same translations
@lru_cache(maxsize=100)
def cached_translate(text, source_lang_code, target_lang_code):
    """Cache translation results for frequently requested text"""
    with model_lock:
        return _translate(text, source_lang_code, target_lang_code)


def _translate(text, source_lang_code, target_lang_code):
    global model, tokenizer

    # Ensure model is loaded
    if model is None or tokenizer is None:
        try:
            load_model()
            # Double-check that model and tokenizer are loaded
            if model is None or tokenizer is None:
                logger.error("Failed to load translation model or tokenizer")
                raise RuntimeError("Translation model could not be loaded")
        except Exception as e:
            logger.error(f"Error loading model: {str(e)}")
            raise RuntimeError(f"Error loading translation model: {str(e)}")

    try:
        # Special handling for Arabic
        if source_lang_code == "ar" or target_lang_code == "ar":
            logger.info(
                f"Processing Arabic translation: src={source_lang_code}, tgt={target_lang_code}"
            )

        # Check if source language is valid
        if source_lang_code not in tokenizer.lang_code_to_id:
            logger.warning(
                f"Unknown source language code: {source_lang_code}, defaulting to English"
            )
            source_lang_code = "en"

        # Set source language
        tokenizer.src_lang = source_lang_code

        # Tokenize
        encoded = tokenizer(text, return_tensors="pt")

        # Generate translation with more efficient parameters
        with torch.inference_mode():
            generated_tokens = model.generate(
                **encoded,
                forced_bos_token_id=tokenizer.get_lang_id(target_lang_code),
                max_length=min(512, max(32, len(text) + 50)),
                num_beams=2 if len(text) > 100 else 4,
                early_stopping=True,
            )

        # Decode translation
        translated_text = tokenizer.batch_decode(
            generated_tokens, skip_special_tokens=True
        )[0]

        return translated_text

    except Exception as e:
        logger.error(f"Translation processing error: {str(e)}")
        raise RuntimeError(f"Translation processing error: {str(e)}")


# Validate request parameters
def validate_request(text, source_lang, target_lang):
    """
    Validates the input parameters for a translation request.
    Args:
        text (str): The text to be translated. Must be a non-empty string with a maximum length of 5000 characters.
        source_lang (str): The source language code. Must be either "auto" or a valid language code present in LANGUAGE_MAP.
        target_lang (str): The target language code. Must be a valid language code present in LANGUAGE_MAP.
    Returns:
        list: A list of error messages, if any validation checks fail. Returns an empty list if all inputs are valid.
    """
    errors = []

    # Validate text
    if not isinstance(text, str) or not text.strip():
        errors.append("Text is required")
    elif len(text) > 5000:
        errors.append("Text exceeds maximum length of 5000 characters")

    # Validate target language
    if not isinstance(target_lang, str) or target_lang not in LANGUAGE_MAP:
        errors.append(f"Invalid target language: {target_lang}")

    # Validate source language (if not auto)
    if not isinstance(source_lang, str) or (
        source_lang != "auto" and source_lang not in LANGUAGE_MAP
    ):
        errors.append(f"Invalid source language: {source_lang}")

    return errors


# Map of language codes for M2M100
LANGUAGE_MAP = {
    "English": "en",
    "Spanish": "es",
    "French": "fr",
    "German": "de",
    "Italian": "it",
    "Chinese": "zh",
    "Japanese": "ja",
    "Russian": "ru",
    "Arabic": "ar",
    "Hindi": "hi",
}

# Human-readable language names for detected language codes
DETECTED_LANGUAGE_NAMES = {
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "zh-cn": "Chinese",
    "zh-tw": "Chinese",
    "ja": "Japanese",
    "ru": "Russian",
    "ar": "Arabic",
    "hi": "Hindi",
}


@app.route("/")
def index():
    """Return a simple status response; the frontend is served separately."""
    return jsonify({"status": "ok", "service": "InstaLingo API"})


def translation_cache_key():
    """Hash request content so user text is not retained in cache keys."""
    return f"translate_{hashlib.sha256(request.get_data(cache=True)).hexdigest()}"


@app.route("/translate", methods=["POST"])
@session_limiter.limit("10/minute")
@cache.cached(timeout=600, make_cache_key=translation_cache_key)
def translate():
    """
    Handles translation requests by processing input text, detecting the source language (if set to auto),
    and translating the text into the target language using a pre-trained model.
    Added caching and performance optimizations.
    """
    start_time = datetime.now()

    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "A JSON object is required"}), 400

        text = data.get("text", "")
        source_lang = data.get("source_lang", "auto")
        target_lang = data.get("target_lang", "English")

        logger.info(
            "Translation request: %s -> %s, text length: %s",
            source_lang,
            target_lang,
            len(text) if isinstance(text, str) else 0,
        )

        # Validate request
        errors = validate_request(text, source_lang, target_lang)
        if errors:
            error_message = "; ".join(errors)
            logger.warning(f"Validation error: {error_message}")
            return jsonify({"error": error_message}), 400

        # Check model timeout on each request
        check_model_timeout()

        # Convert to M2M100 language codes
        target_lang_code = LANGUAGE_MAP.get(target_lang)
        if not target_lang_code:
            error_msg = f"Unknown target language: {target_lang}"
            logger.error(error_msg)
            return jsonify({"error": error_msg}), 400

        # Auto-detect source language if needed
        try:
            if source_lang == "auto":
                detected_lang_code = detect(text)
                source_lang_code = (
                    "zh"
                    if detected_lang_code in ("zh-cn", "zh-tw")
                    else detected_lang_code
                )
                logger.info(f"Detected language: {detected_lang_code}")
                detected_language_name = DETECTED_LANGUAGE_NAMES.get(
                    detected_lang_code, detected_lang_code
                )
            else:
                source_lang_code = LANGUAGE_MAP.get(source_lang)
                if not source_lang_code:
                    error_msg = f"Unknown source language: {source_lang}"
                    logger.error(error_msg)
                    return jsonify({"error": error_msg}), 400
                detected_language_name = None
        except Exception as e:
            logger.warning(f"Language detection failed: {str(e)}")
            source_lang_code = "en"  # Default to English if detection fails
            detected_language_name = "Unknown (defaulting to English)"

        # Perform translation with caching
        try:
            # Use the cached translation function
            translated_text = cached_translate(text, source_lang_code, target_lang_code)

            # Calculate processing time
            processing_time = (datetime.now() - start_time).total_seconds()
            logger.info(f"Translation completed in {processing_time:.2f} seconds")

            return jsonify(
                {
                    "translated_text": translated_text,
                    "detected_language": (
                        detected_language_name if source_lang == "auto" else None
                    ),
                    "processing_time": processing_time,
                }
            )
        except Exception as e:
            error_msg = f"Translation error: {str(e)}"
            logger.error(f"{error_msg}\n{traceback.format_exc()}")
            return jsonify({"error": error_msg}), 500

    except Exception as e:
        error_msg = f"Request processing error: {str(e)}"
        logger.error(f"{error_msg}\n{traceback.format_exc()}")
        return jsonify({"error": error_msg}), 400


@app.route("/keyboard-shortcuts")
def keyboard_shortcuts():
    shortcuts = {
        "Ctrl+Enter": "Translate text",
        "Ctrl+Shift+C": "Copy translation",
        "Ctrl+Shift+X": "Swap languages",
        "Ctrl+Shift+S": "Speak translation",
    }
    return jsonify(shortcuts)


@app.errorhandler(404)
def page_not_found(e):
    """Return a JSON 404 response for unknown API routes."""
    return jsonify({"error": "Not found"}), 404


@app.errorhandler(500)
def server_error(e):
    """Return a JSON 500 response without depending on optional templates."""
    logger.error("Server error: %s", e)
    return jsonify({"error": "Internal server error"}), 500


# Add new endpoint to get model status
@app.route("/api/model-status", methods=["GET"])
def model_status():
    """Return current status of the translation model"""
    global model, model_loaded_time

    if model is None:
        status = "unloaded"
        load_time = None
    else:
        status = "loaded"
        load_time = model_loaded_time

    return jsonify(
        {
            "status": status,
            "load_time": load_time,
            "last_used": last_model_usage if model is not None else None,
            "memory_usage": (
                f"{torch.cuda.memory_allocated() / 1024**2:.2f}MB"
                if torch.cuda.is_available()
                else "N/A"
            ),
        }
    )


# Add endpoint to get available languages with codes
@app.route("/api/languages", methods=["GET"])
def get_languages():
    """Return available languages for translation"""
    return jsonify(
        {
            "languages": [{"name": k, "code": v} for k, v in LANGUAGE_MAP.items()],
            "detected_languages": DETECTED_LANGUAGE_NAMES,
        }
    )


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG", "0") == "1",
    )
