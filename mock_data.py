"""
MOCK_MODE implementations. These let you run and demo the entire app —
upload flow, DB enrichment, history, dashboard, library — without spending
a cent on the Anthropic API. They draw from your real 70-record disease
database and 44 class labels so the output looks like a genuine diagnosis,
it's just not actually looking at the uploaded pixels.

Swap MOCK_MODE off in .env the moment you want real vision-based diagnosis.
"""
import random
from extensions import db


def mock_predict(lang="en", depth="full"):
    classes = list(db.disease_classes.find({}, {"_id": 0}))
    classes = [c for c in classes if c["disease_class"] != "non_leaf"]
    if not classes:
        raise RuntimeError("No disease classes found — did you run seed_db.py?")

    chosen = random.choice(classes)
    is_healthy = chosen["disease"].lower() == "healthy"
    confidence = round(random.uniform(78, 98), 1)

    db_match = db.diseases.find_one(
        {"crop": chosen["crop"], "disease": {"$regex": chosen["disease"], "$options": "i"}},
        {"_id": 0},
    )

    result = {
        "predicted_class": chosen["disease_class"],
        "confidence": confidence,
        "disease_name": chosen["disease"],
        "crop": chosen["crop"],
        "severity": chosen["severity"] if chosen["severity"] != "na" else "moderate",
        "is_healthy": is_healthy,
        "summary": chosen["desc"] + (" (MOCK MODE — random sample, not a real analysis of your image.)" if True else ""),
        "symptoms": db_match["symptoms"] if db_match else [],
        "causes": db_match.get("causal", "") if db_match else "",
        "conditions": "; ".join(db_match.get("conditions", [])) if db_match else "",
        "economic_impact": "" if is_healthy else "Mock estimate — connect a real model or API key for accurate figures.",
        "chemical_controls": [
            {"name": c["name"], "type": "Chemical", "dosage": c.get("dosage", ""), "application": "Foliar spray", "frequency": "As needed"}
            for c in (db_match.get("chemicals", []) if db_match else [])
        ],
        "organic_controls": [] if is_healthy else ["Neem oil spray", "Compost tea foliar application"],
        "prevention": ["Maintain field sanitation", "Avoid overhead irrigation", "Monitor plants weekly"],
        "cultural_practices": db_match.get("cultural", []) if db_match else [],
        "best_spray_time": "" if is_healthy else "Early morning (6–9 AM)",
        "resistance_risk": "" if is_healthy else "Medium — rotate chemical groups",
        "companion_plants": [],
        "similar_diseases": [],
        "_mock": True,
    }
    return result


_MOCK_CHAT_REPLIES = [
    "For fungal issues like blight or mildew, a copper-based fungicide applied every 7–10 days "
    "during humid weather is a solid starting point. Make sure to spray in the early morning "
    "and rotate chemical groups to avoid resistance buildup.",
    "Crop rotation with non-host species for 2–3 seasons is one of the most effective ways to "
    "break soil-borne disease cycles. Pair it with removing and destroying infected debris "
    "after harvest.",
    "High humidity above 80% combined with warm temperatures is the classic trigger for rapid "
    "fungal spread. Keep an eye on the Weather tab — it'll flag high-risk conditions "
    "automatically.",
    "Always confirm chemical dosages against the product label for your region — rates can "
    "vary between formulations even for the same active ingredient.",
]


def mock_chat_reply(user_message):
    reply = random.choice(_MOCK_CHAT_REPLIES)
    return (
        f"{reply}\n\n_(MOCK MODE: this is a canned sample response, not a real answer to "
        f'"{user_message[:80]}". Add an ANTHROPIC_API_KEY and set MOCK_MODE=0 in .env for real '
        f"AI-generated advice.)_"
    )
