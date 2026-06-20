import re
from extensions import db


def _normalize(text):
    return re.sub(r"[^a-z0-9 ]", " ", (text or "").lower())


def lookup_disease(crop, disease_name):
    """
    Finds the best-matching record in db.diseases for a (crop, disease_name) pair,
    the same scoring approach as the original client-side lookupDisease().
    """
    cn = (crop or "").lower()
    dn = _normalize(disease_name)
    dn_words = [w for w in dn.split(" ") if len(w) > 2]

    best, best_score = None, 0
    for record in db.diseases.find({}, {"_id": 0}):
        rc = (record.get("crop") or "").lower()
        rd = _normalize(record.get("disease"))

        score = 0
        if rc == cn or rc in cn or cn in rc:
            score += 3
        for w in dn_words:
            if w in rd:
                score += 2
        if rd == dn:
            score += 10

        if score > best_score:
            best_score, best = score, record

    return best if best_score >= 2 else None


def enrich_result(result, db_enrich=True):
    """Mirrors the client-side DB-enrichment block from runPrediction()."""
    if not db_enrich:
        return result

    match = lookup_disease(result.get("crop"), result.get("disease_name"))
    if not match:
        return result

    result["_db_match"] = match
    result["_db_enriched"] = True

    if not result.get("symptoms") or len(result["symptoms"]) < 2:
        result["symptoms"] = match.get("symptoms", [])

    chem_controls = result.get("chemical_controls") or []
    db_chems = match.get("chemicals", [])
    if not chem_controls:
        result["chemical_controls"] = [
            {
                "name": c["name"],
                "type": "Chemical",
                "dosage": c.get("dosage", ""),
                "application": "Foliar spray",
                "frequency": "As needed",
            }
            for c in db_chems
        ]
    elif db_chems:
        existing = {c["name"].lower()[:8] for c in chem_controls}
        for c in db_chems:
            if not any(c["name"].lower().find(e) != -1 for e in existing):
                chem_controls.append(
                    {
                        "name": c["name"],
                        "type": "Chemical",
                        "dosage": c.get("dosage", ""),
                        "application": "Foliar spray",
                        "frequency": "As needed",
                    }
                )
        result["chemical_controls"] = chem_controls

    if not result.get("cultural_practices"):
        result["cultural_practices"] = match.get("cultural", [])
    if not result.get("conditions") and match.get("conditions"):
        result["conditions"] = "; ".join(match["conditions"])
    if not result.get("causes") and match.get("causal"):
        result["causes"] = match["causal"]

    return result
