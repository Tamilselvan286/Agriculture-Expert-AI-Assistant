from flask import Blueprint, jsonify
from bson import ObjectId
from extensions import db

history_bp = Blueprint("history", __name__)


def _serialize(doc):
    doc["_id"] = str(doc["_id"])
    doc["created_at"] = doc["created_at"].isoformat() if doc.get("created_at") else None
    return doc


@history_bp.route("/api/history", methods=["GET"])
def get_history():
    docs = db.history.find().sort("created_at", -1).limit(50)
    return jsonify([_serialize(d) for d in docs])


@history_bp.route("/api/history/<history_id>", methods=["GET"])
def get_history_item(history_id):
    doc = db.history.find_one({"_id": ObjectId(history_id)})
    if not doc:
        return jsonify({"error": "not found"}), 404
    return jsonify(_serialize(doc))


@history_bp.route("/api/dashboard", methods=["GET"])
def dashboard():
    total_scans = db.history.count_documents({})

    pipeline_freq = [
        {"$group": {"_id": "$disease_name", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 5},
    ]
    freq = list(db.history.aggregate(pipeline_freq))

    pipeline_chems = [
        {"$unwind": "$chemical_controls"},
        {"$group": {"_id": "$chemical_controls.name", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 5},
    ]
    chems = list(db.history.aggregate(pipeline_chems))

    recent = [_serialize(d) for d in db.history.find().sort("created_at", -1).limit(5)]

    return jsonify({
        "total_scans": total_scans,
        "frequent_diseases": [{"name": f["_id"], "count": f["count"]} for f in freq if f["_id"]],
        "top_chemicals": [{"name": c["_id"], "count": c["count"]} for c in chems if c["_id"]],
        "recent": recent,
    })
