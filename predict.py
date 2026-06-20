import base64
import io
import json
import re
from datetime import datetime
import urllib.parse
import urllib3
import requests
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image
from flask import Blueprint, request, jsonify

from config import Config
from disease_matching import enrich_result
from mock_data import mock_predict
from extensions import db

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

try:
    import tensorflow as tf
except Exception:  # pragma: no cover - TF may not be available in some environments
    tf = None

predict_bp = Blueprint("predict", __name__)

LANG_NAMES = {"ta": "Tamil", "hi": "Hindi", "te": "Telugu", "kn": "Kannada"}

RESPONSE_SCHEMA = """{
  "predicted_class":"exact_class_from_list",
  "confidence":94.5,
  "disease_name":"Human readable disease name",
  "crop":"Crop name",
  "severity":"healthy|mild|moderate|severe",
  "is_healthy":false,
  "summary":"2-3 sentence clinical description",
  "symptoms":["symptom 1","symptom 2","symptom 3","symptom 4"],
  "causes":"Brief description of pathogen/cause",
  "conditions":"Environmental conditions favoring spread",
  "economic_impact":"Brief yield/loss potential note",
  "chemical_controls":[
    {"name":"Chemical name","type":"Fungicide/Bactericide/etc","dosage":"X ml/L","application":"Spray","frequency":"Every X days"}
  ],
  "organic_controls":["Organic option 1","Organic option 2"],
  "prevention":["Prevention tip 1","Prevention tip 2","Prevention tip 3"],
  "cultural_practices":["Practice 1","Practice 2"],
  "best_spray_time":"Early morning recommendation",
  "resistance_risk":"Low/Medium/High note",
  "companion_plants":["Plant 1","Plant 2"],
  "similar_diseases":["Disease 1","Disease 2"]
}"""


def scrape_chemical_image(chemical_name):
    """
    Scrapes a single pesticide/chemical image URL from Yahoo Image Search.
    Returns the URL string or None if not found.
    """
    if not chemical_name:
        return None
    query = f"{chemical_name} pesticide"
    url = f"https://images.search.yahoo.com/search/images?p={urllib.parse.quote(query)}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    }
    try:
        # Bypassing SSL verification as requested for local execution issues
        res = requests.get(url, headers=headers, verify=False, timeout=10)
        if res.status_code == 200:
            imgurls_encoded = re.findall(r'imgurl=([^&"\' >]+)', res.text)
            for enc in imgurls_encoded:
                dec = urllib.parse.unquote(enc)
                if dec.startswith("http") and any(dec.lower().endswith(ext) for ext in [".jpg", ".jpeg", ".png", ".webp"]):
                    return dec
    except Exception:
        pass
    return None


def add_chemical_images(result):
    """
    Enriches the chemical_controls list inside result with image_url by querying Yahoo.
    Uses ThreadPoolExecutor to query multiple chemicals in parallel to minimize latency.
    """
    chem_controls = result.get("chemical_controls", [])
    if not chem_controls:
        return result

    names = [c.get("name") for c in chem_controls if c.get("name")]
    if not names:
        return result

    with ThreadPoolExecutor(max_workers=len(names)) as executor:
        urls = list(executor.map(scrape_chemical_image, names))

    for c, url in zip(chem_controls, urls):
        c["image_url"] = url or ""

    return result


def _depth_instruction(depth):
    if depth == "quick":
        return "Provide a quick scan: disease name, confidence, one sentence description only."
    if depth == "chemical":
        return "Focus primarily on 5-6 chemical treatment options with dosages and application methods."
    return "Provide a comprehensive full report."


@predict_bp.route("/api/predict", methods=["POST"])
def predict():
    data = request.get_json(silent=True) or {}
    image_b64 = data.get("image_base64")
    mime_type = data.get("mime_type", "image/jpeg")
    lang = data.get("lang", "en")
    depth = data.get("depth", "full")
    web_search = bool(data.get("web_search", True))
    db_enrich = bool(data.get("db_enrich", True))

    if not image_b64:
        return jsonify({"error": "image_base64 is required"}), 400

    if Config.MOCK_MODE:
        result = mock_predict(lang=lang, depth=depth)
        result = enrich_result(result, db_enrich=db_enrich)
        result = add_chemical_images(result)
        record = {**result, "lang": lang, "created_at": datetime.utcnow()}
        inserted = db.history.insert_one(record)
        result["_history_id"] = str(inserted.inserted_id)
        return jsonify(result)

    class_names = ", ".join(c["disease_class"] for c in db.disease_classes.find({}, {"_id": 0, "disease_class": 1}))
    if not class_names:
        return jsonify({"error": "Disease class list is empty. Run seed_db.py first."}), 500

    lang_inst = (
        f"IMPORTANT: Translate ALL user-facing text in your JSON response to {LANG_NAMES.get(lang, 'English')}. "
        f"Keep JSON keys in English."
        if lang != "en"
        else ""
    )

    # If MOCK_MODE is enabled we already returned earlier.
    # Use a local Keras model (if available) to predict the class and build the
    # same JSON response shape the Claude-based flow used to produce.

    # Lazy-load disease class order from disease_classes.json (must match model)
    with open("disease_classes.json", encoding="utf-8") as f:
        class_map = list(json.load(f).keys())

    def _load_model():
        if not tf:
            raise RuntimeError("TensorFlow is not available in this environment")
        model_path = "model/plant_disease_model.keras"
        
        import os
        if not os.path.exists(model_path):
            os.makedirs("model", exist_ok=True)
            print("Model not found locally. Downloading from Google Drive...")
            try:
                # File ID: 1HLTkq0dkZpt2jZv0LH87f94ZdKGWeSx_
                file_id = "1HLTkq0dkZpt2jZv0LH87f94ZdKGWeSx_"
                url = "https://docs.google.com/uc?export=download"
                session = requests.Session()
                
                # First request to get cookies/token
                response = session.get(url, params={'id': file_id}, verify=False, stream=True)
                token = None
                for key, value in response.cookies.items():
                    if key.startswith('download_warning'):
                        token = value
                        break
                
                # Second request if confirmation warning cookie is set
                if token:
                    response = session.get(url, params={'id': file_id, 'confirm': token}, verify=False, stream=True)
                else:
                    response = session.get(url, params={'id': file_id}, verify=False, stream=True)
                
                # Stream download to disk
                with open(model_path, "wb") as f:
                    for chunk in response.iter_content(32768):
                        if chunk:
                            f.write(chunk)
                print("Model downloaded successfully!")
            except Exception as e:
                raise RuntimeError(f"Failed to download model from Google Drive: {e}")
                
        return tf.keras.models.load_model(model_path)

    # cache model on the module to avoid reloading on every request
    if not hasattr(predict, "_local_model"):
        try:
            predict._local_model = _load_model()
        except Exception as e:
            return jsonify({"error": f"Local model load failed: {e}"}), 500

    model = predict._local_model

    # decode base64 image and preprocess to model input
    try:
        header, data = (image_b64.split(",", 1) + [None])[:2]
        img_bytes = base64.b64decode(data or image_b64)
        img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        img = img.resize((224, 224))
        arr = np.array(img).astype("float32") / 255.0
        inp = np.expand_dims(arr, axis=0)
    except Exception as e:
        return jsonify({"error": f"Invalid image data: {e}"}), 400

    try:
        preds = model.predict(inp)
    except Exception as e:
        return jsonify({"error": f"Model inference failed: {e}"}), 500

    # preds expected shape (1, N)
    if preds.ndim == 2:
        probs = preds[0]
    else:
        probs = np.array(preds).ravel()

    top_idx = int(np.argmax(probs))
    confidence = float(round(float(probs[top_idx]) * 100.0, 1))
    predicted_class = class_map[top_idx] if top_idx < len(class_map) else "unknown"

    # Basic result skeleton — enrichment will fill details from DB
    result = {
        "predicted_class": predicted_class,
        "confidence": confidence,
        "disease_name": predicted_class.replace("_", " ").title(),
        "crop": "",
        "severity": "",
        "is_healthy": predicted_class.endswith("_healthy"),
        "summary": "",
        "symptoms": [],
        "causes": "",
        "conditions": "",
        "economic_impact": "",
        "chemical_controls": [],
        "organic_controls": [],
        "prevention": [],
        "cultural_practices": [],
        "best_spray_time": "",
        "resistance_risk": "",
        "companion_plants": [],
        "similar_diseases": [],
    }

    result = enrich_result(result, db_enrich=db_enrich)
    result = add_chemical_images(result)

    record = {**result, "lang": lang, "created_at": datetime.utcnow()}
    inserted = db.history.insert_one(record)
    result["_history_id"] = str(inserted.inserted_id)

    return jsonify(result)
