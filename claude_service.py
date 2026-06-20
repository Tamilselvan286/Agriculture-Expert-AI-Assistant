"""
Redirects call_claude requests to the Google Gemini API using requests with SSL verification disabled.
"""
import requests
from config import Config

WEB_SEARCH_TOOL = {"type": "web_search_20250305", "name": "web_search"}


def call_claude(system, messages, tools=None, max_tokens=1200):
    """
    Simulates calling Claude by making a request to the Google Gemini API (gemini-2.5-flash).
    Converts inputs from Anthropic's format to Gemini's format.
    """
    contents = []
    for msg in messages:
        role = "model" if msg.get("role") == "assistant" else "user"
        contents.append({
            "role": role,
            "parts": [{"text": msg.get("content", "")}]
        })

    # Prepare system instruction
    system_instruction = {
        "parts": [{"text": system}]
    } if system else None

    # Prepare payload
    payload = {
        "contents": contents,
        "generationConfig": {
            "maxOutputTokens": max_tokens
        }
    }
    if system_instruction:
        payload["systemInstruction"] = system_instruction

    if tools:
        payload["tools"] = [{"googleSearch": {}}]

    api_key = Config.ANTHROPIC_API_KEY
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"

    try:
        # Disable SSL verification for development/sandboxed environment where certs fail
        response = requests.post(url, json=payload, verify=False, timeout=30)
        response.raise_for_status()
        data = response.json()
        
        candidates = data.get("candidates", [])
        if not candidates:
            raise RuntimeError(f"No response candidates from Gemini API: {data}")
            
        content_parts = candidates[0].get("content", {}).get("parts", [])
        if not content_parts:
            finish_reason = candidates[0].get("finishReason")
            raise RuntimeError(f"Empty content parts from Gemini API (finish reason: {finish_reason})")
            
        return "".join(part.get("text", "") for part in content_parts)
    except Exception as e:
        raise RuntimeError(f"Gemini API request failed: {e}")
