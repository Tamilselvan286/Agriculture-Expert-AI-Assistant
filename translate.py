import hashlib
import json

from flask import Blueprint, request, jsonify
from deep_translator import GoogleTranslator

from extensions import db

translate_bp = Blueprint("translate", __name__)

# deep-translator's GoogleTranslator hits Google Translate's public web
# endpoint directly — no API key, no Anthropic dependency, genuinely free.
# It does need internet access and is rate-limited for heavy use, which is
# why every result is cached in MongoDB by content hash.
LANG_CODES = {"ta": "ta", "hi": "hi", "te": "te", "kn": "kn", "en": "en"}


def _hash_payload(lang, items):
    raw = json.dumps({"lang": lang, "items": items}, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


@translate_bp.route("/api/translate", methods=["POST"])
def translate():
    """
    Body: { "lang": "ta", "items": { "key1": "Some English text", "key2": "..." } }
    Returns: { "key1": "தமிழ் உரை", "key2": "..." }

    Free — no Anthropic API key required. Results are cached in MongoDB by
    content hash so repeat requests for the same text/language are instant.
    """
    data = request.get_json(silent=True) or {}
    lang = data.get("lang", "en")
    items = data.get("items")

    if not items or not isinstance(items, dict):
        return jsonify({"error": "items object is required"}), 400

    if lang == "en" or lang not in LANG_CODES:
        return jsonify(items)

    cache_key = _hash_payload(lang, items)
    cached = db.translations_cache.find_one({"_id": cache_key})
    if cached:
        return jsonify(cached["translated"])

    try:
        translator = GoogleTranslator(source="en", target=LANG_CODES[lang])
        translated = {}
        for key, text in items.items():
            translated[key] = translator.translate(text) if text else text
    except Exception as exc:
        return jsonify({"error": f"Translation failed: {exc}"}), 502

    db.translations_cache.insert_one({"_id": cache_key, "lang": lang, "translated": translated})
    return jsonify(translated)
