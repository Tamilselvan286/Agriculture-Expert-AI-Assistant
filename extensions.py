from pymongo import MongoClient
from config import Config

_client = MongoClient("mongodb+srv://LeafDisease:yasisvQUPDZlzrdX@cluster0.sausgkt.mongodb.net/?appName=Cluster0")
db = _client[Config.MONGO_DB_NAME]

# Collections used across the app:
#   db.diseases            -> the 70-record disease knowledge base (seeded from CSV/JSON)
#   db.disease_classes     -> the 44 model class labels -> display info
#   db.history             -> every diagnosis a user has run (per-session, no auth yet)
#   db.chat_messages       -> AI advisor conversation logs (optional, for the dashboard)
#   db.translations_cache  -> cached translations so we don't call Claude twice for the
#                              same (lang, content_hash) pair
