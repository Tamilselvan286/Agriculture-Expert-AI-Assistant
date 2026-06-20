from flask import Blueprint, request, jsonify
from extensions import db

diseases_bp = Blueprint("diseases", __name__)


@diseases_bp.route("/api/diseases", methods=["GET"])
def list_diseases():
    """Optional ?q=search&crop=Mango filters, used by the Library page."""
    q = request.args.get("q", "").strip()
    crop = request.args.get("crop", "").strip()

    query = {}
    if crop:
        query["crop"] = crop
    if q:
        query["$or"] = [
            {"disease": {"$regex": q, "$options": "i"}},
            {"crop": {"$regex": q, "$options": "i"}},
            {"causal": {"$regex": q, "$options": "i"}},
        ]

    records = list(db.diseases.find(query, {"_id": 0}))
    return jsonify(records)


@diseases_bp.route("/api/diseases/crops", methods=["GET"])
def list_crops():
    crops = sorted(db.diseases.distinct("crop"))
    return jsonify(crops)


@diseases_bp.route("/api/diseases/stats", methods=["GET"])
def disease_stats():
    crops = db.diseases.distinct("crop")
    chemicals = set()
    for rec in db.diseases.find({}, {"_id": 0, "chemicals": 1}):
        for c in rec.get("chemicals", []):
            chemicals.add(c["name"])
    return jsonify({
        "records": db.diseases.count_documents({}),
        "crops": len(crops),
        "chemicals": len(chemicals),
        "classes": db.disease_classes.count_documents({}),
    })


@diseases_bp.route("/api/disease-classes", methods=["GET"])
def list_classes():
    """The 44 model class labels (used to build the prompt's valid class list)."""
    return jsonify(list(db.disease_classes.find({}, {"_id": 0})))
