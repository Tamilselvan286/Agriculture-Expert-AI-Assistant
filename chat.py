from flask import Blueprint, request, jsonify

from config import Config
from claude_service import call_claude, WEB_SEARCH_TOOL
from mock_data import mock_chat_reply
from extensions import db
from datetime import datetime

chat_bp = Blueprint("chat", __name__)

SYSTEM_PROMPT = (
    "You are an expert agricultural advisor and plant pathologist. Answer ONLY "
    "agriculture-related questions about plant diseases, crop management, pesticide "
    "selection, irrigation, fertilizer guidance, pest control, and seasonal farming. "
    "Be concise but thorough. If asked in an Indian language, respond in that language. "
    "Format with short paragraphs. If relevant, mention specific chemical names and dosages. "
    "If the question is unrelated to agriculture, politely redirect the user back to "
    "farming/crop topics."
)


@chat_bp.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    messages = data.get("messages")  # [{role:'user'|'assistant', content:'...'}, ...]
    web_search = bool(data.get("web_search", True))

    if not messages or not isinstance(messages, list):
        return jsonify({"error": "messages array is required"}), 400

    if Config.MOCK_MODE or not Config.ANTHROPIC_API_KEY:
        reply = mock_chat_reply(messages[-1].get("content", ""))
        db.chat_messages.insert_one(
            {"user_message": messages[-1].get("content"), "ai_reply": reply, "created_at": datetime.utcnow(), "mock": True}
        )
        return jsonify({"reply": reply})

    try:
        reply = call_claude(
            SYSTEM_PROMPT,
            messages,
            tools=[WEB_SEARCH_TOOL] if web_search else None,
        )
    except Exception as exc:
        return jsonify({"error": f"Chat failed: {exc}"}), 502

    db.chat_messages.insert_one(
        {"user_message": messages[-1].get("content"), "ai_reply": reply, "created_at": datetime.utcnow()}
    )

    return jsonify({"reply": reply})
