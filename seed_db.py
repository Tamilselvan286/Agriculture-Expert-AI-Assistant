"""
Run once (and again any time data/disease_db.json or data/disease_classes.json change):

    python seed_db.py

Loads the 70-record disease knowledge base and the 44 model class labels
into MongoDB so the Flask routes can query them instead of relying on a
hardcoded JS array in the frontend.
"""
import json
from extensions import db


def seed():
    with open("disease_db.json", encoding="utf-8") as f:
        disease_db = json.load(f)

    with open("disease_classes.json", encoding="utf-8") as f:
        disease_classes = json.load(f)

    db.diseases.delete_many({})
    db.diseases.insert_many(disease_db)
    print(f"Seeded {len(disease_db)} disease records into db.diseases")

    db.disease_classes.delete_many({})
    class_docs = [
        {"disease_class": key, **value} for key, value in disease_classes.items()
    ]
    db.disease_classes.insert_many(class_docs)
    print(f"Seeded {len(class_docs)} disease classes into db.disease_classes")

    db.diseases.create_index("crop")
    db.diseases.create_index("disease")
    db.history.create_index("created_at")
    db.disease_classes.create_index("disease_class", unique=True)
    print("Indexes created.")


if __name__ == "__main__":
    seed()
