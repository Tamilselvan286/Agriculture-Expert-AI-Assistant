import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # Get this from https://console.anthropic.com/settings/keys (paid, no free tier).
    # Leave this blank to run the whole app in MOCK_MODE for free — see README "Run
    # without an API key" section.
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

    # Auto-enabled when no key is set. Force it on/off with MOCK_MODE=1 / MOCK_MODE=0
    # in .env (e.g. force mock mode on even with a key present, to avoid spending credits).
    MOCK_MODE = os.getenv("MOCK_MODE", "1" if not ANTHROPIC_API_KEY else "0") == "1"

    # Local MongoDB by default. For Atlas use:
    # mongodb+srv://<user>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "leafscan")

    CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")

    PORT = int(os.getenv("PORT", 5000))
    DEBUG = os.getenv("FLASK_DEBUG", "1") == "1"

    # Comma-separated list of origins allowed to call this API.
    # Use "*" while developing locally with file:// or a dev server.
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*")
