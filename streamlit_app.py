import streamlit as st
import os
import io
import json
import hashlib
import requests
import datetime
import urllib.parse
import urllib3
import numpy as np
from PIL import Image
from bson import ObjectId

# Set page config first
st.set_page_config(
    page_title="LeafScan AI — Plant Disease Intelligence Platform",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Disable SSL warnings for local environment
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Import existing backend modules
from config import Config
from extensions import db
from disease_matching import enrich_result
from weather import _build_risks
from predict import add_chemical_images
from claude_service import call_claude, WEB_SEARCH_TOOL
from mock_data import mock_predict, mock_chat_reply

try:
    import tensorflow as tf
except ImportError:
    tf = None

# Check database connection and verify seeding
try:
    diseases_count = db.diseases.count_documents({})
    classes_count = db.disease_classes.count_documents({})
except Exception as e:
    st.error(f"Error connecting to MongoDB: {e}")
    diseases_count = 0
    classes_count = 0

# ── Google Translator Integration & Caching ──
from deep_translator import GoogleTranslator

LANG_CODES = {"ta": "ta", "hi": "hi", "te": "te", "kn": "kn", "en": "en"}
LANG_NAMES = {"en": "English", "ta": "தமிழ் (Tamil)", "te": "తెలుగు (Telugu)", "kn": "ಕನ್ನಡ (Kannada)", "hi": "Hindi"}

def translate_text(text, target_lang):
    if not text or target_lang == "en" or target_lang not in LANG_CODES:
        return text
    
    # Generate content hash key for caching
    cache_key = hashlib.sha256(f"{target_lang}:{text}".encode('utf-8')).hexdigest()
    try:
        cached = db.translations_cache.find_one({"_id": cache_key})
        if cached:
            return cached["translated"]
    except Exception:
        pass
    
    try:
        translated = GoogleTranslator(source="en", target=LANG_CODES[target_lang]).translate(text)
        try:
            db.translations_cache.insert_one({"_id": cache_key, "lang": target_lang, "translated": translated})
        except Exception:
            pass
        return translated
    except Exception:
        return text

def translate_result(result, target_lang):
    if target_lang == "en":
        return result
    
    translated = dict(result)
    for field in ["disease_name", "crop", "severity", "summary", "causes", "conditions", "economic_impact", "best_spray_time", "resistance_risk"]:
        if result.get(field):
            translated[field] = translate_text(result[field], target_lang)
            
    if result.get("symptoms"):
        translated["symptoms"] = [translate_text(s, target_lang) for s in result["symptoms"]]
    if result.get("organic_controls"):
        translated["organic_controls"] = [translate_text(o, target_lang) for o in result["organic_controls"]]
    if result.get("prevention"):
        translated["prevention"] = [translate_text(p, target_lang) for p in result["prevention"]]
    if result.get("cultural_practices"):
        translated["cultural_practices"] = [translate_text(c, target_lang) for c in result["cultural_practices"]]
    if result.get("companion_plants"):
        translated["companion_plants"] = [translate_text(p, target_lang) for p in result["companion_plants"]]
    if result.get("similar_diseases"):
        translated["similar_diseases"] = [translate_text(d, target_lang) for d in result["similar_diseases"]]
        
    if result.get("chemical_controls"):
        translated_chems = []
        for chem in result["chemical_controls"]:
            translated_chem = dict(chem)
            for f in ["name", "type", "dosage", "application", "frequency"]:
                if chem.get(f):
                    translated_chem[f] = translate_text(chem[f], target_lang)
            translated_chems.append(translated_chem)
        translated["chemical_controls"] = translated_chems
        
    return translated

# ── Model Loading & Caching ──
@st.cache_resource
def load_prediction_model():
    if not tf:
        return None
    model_path = "model/plant_disease_model.keras"
    if not os.path.exists(model_path):
        os.makedirs("model", exist_ok=True)
        # Check if local h5 model exists
        if os.path.exists("model/plant_disease_model.h5"):
            try:
                return tf.keras.models.load_model("model/plant_disease_model.h5")
            except Exception:
                pass
        
        # Download from Google Drive (new link file ID)
        file_id = "1d5CuK4ah9ac941RHJJ_5xrpjgwLH7O-t"
        url = "https://docs.google.com/uc?export=download"
        session = requests.Session()
        
        try:
            response = session.get(url, params={'id': file_id}, verify=False, stream=True)
            token = None
            for key, value in response.cookies.items():
                if key.startswith('download_warning'):
                    token = value
                    break
            
            if token:
                response = session.get(url, params={'id': file_id, 'confirm': token}, verify=False, stream=True)
            else:
                response = session.get(url, params={'id': file_id}, verify=False, stream=True)
            
            with open(model_path, "wb") as f:
                for chunk in response.iter_content(32768):
                    if chunk:
                        f.write(chunk)
        except Exception as e:
            st.warning(f"Failed to download model from Google Drive: {e}. Model predictions will run in fallback mock mode.")
            return None
            
    try:
        return tf.keras.models.load_model(model_path)
    except Exception as e:
        st.warning(f"Failed to load Keras model: {e}. Falling back to mock predictions.")
        return None

# Load model early (cached)
keras_model = load_prediction_model()

def clean_html(html_str):
    if not html_str:
        return ""
    return "\n".join(line.strip() for line in html_str.split("\n"))

# ── CSS Styling Injection ──
def inject_custom_css():
    st.markdown("""
    <style>
    /* Custom styles for LeafScan AI forest green theme */
    @import url('https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,300;0,9..144,500;0,9..144,700&family=DM+Sans:wght@300;400;500;700&display=swap');
    
    .stApp {
        background-color: #f5f0e8;
        color: #1a1a14;
        font-family: 'DM Sans', sans-serif;
    }
    
    /* Header logo */
    .header-logo {
        font-size: 28px;
        font-weight: bold;
        color: #f5f0e8;
        font-family: 'Fraunces', serif;
        margin-bottom: 20px;
        text-align: center;
    }
    .header-logo span {
        color: #7aad7f;
    }
    
    /* Sleek Cards */
    .premium-card {
        background: #fefefe;
        border: 1px solid rgba(26,58,42,0.12);
        border-radius: 12px;
        padding: 20px;
        margin-bottom: 20px;
        box-shadow: 0 4px 16px rgba(26,58,42,0.06);
    }
    
    .badge {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 20px;
        font-size: 11px;
        font-weight: bold;
        margin-right: 5px;
    }
    .badge-green { background: rgba(30,132,73,0.15); color: #1e8449; }
    .badge-blue { background: rgba(41,128,185,0.15); color: #2980b9; }
    .badge-amber { background: rgba(214,137,16,0.15); color: #d68910; }
    .badge-red { background: rgba(192,57,43,0.15); color: #c0392b; }
    .badge-sage { background: rgba(74,140,92,0.15); color: #2d5a3d; }
    
    /* Alerts */
    .alert-card {
        padding: 15px;
        border-radius: 8px;
        margin-bottom: 15px;
        font-size: 14px;
        font-weight: 500;
    }
    .alert-success { background: #d4edda; color: #155724; border-left: 5px solid #28a745; }
    .alert-danger { background: #f8d7da; color: #721c24; border-left: 5px solid #dc3545; }
    .alert-warning { background: #fff3cd; color: #856404; border-left: 5px solid #ffc107; }
    
    /* Grid layout items */
    .info-card-label {
        font-size: 11px;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #7a7a64;
        font-weight: bold;
        margin-bottom: 4px;
    }
    .info-card-value {
        font-size: 14px;
        color: #1a1a14;
        font-weight: 500;
    }
    
    /* Chemical Control Grid styling */
    .chem-grid {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
        gap: 15px;
        margin-top: 15px;
    }
    .chem-card {
        background: #fdfdfd;
        border: 1px solid rgba(26,58,42,0.08);
        border-radius: 8px;
        overflow: hidden;
        display: flex;
        flex-direction: column;
    }
    .chem-img-wrap {
        height: 120px;
        background: #ede6d6;
        display: flex;
        align-items: center;
        justify-content: center;
    }
    .chem-body {
        padding: 10px;
    }
    .chem-name {
        font-size: 13px;
        font-weight: bold;
        color: #1a3a2a;
        margin-bottom: 5px;
    }
    .chem-info-text {
        font-size: 11px;
        color: #3d3d30;
        margin-bottom: 3px;
    }
    
    /* List item controls */
    .prev-card {
        display: flex;
        align-items: flex-start;
        gap: 10px;
        background: #fdfdfd;
        border: 1px solid rgba(26,58,42,0.06);
        border-radius: 8px;
        padding: 10px 12px;
        margin-bottom: 8px;
    }
    
    /* Sidebar colors */
    [data-testid="stSidebar"] {
        background-color: #1a3a2a !important;
    }
    [data-testid="stSidebar"] * {
        color: #f5f0e8 !important;
    }
    [data-testid="stSidebar"] input {
        color: #1a1a14 !important;
    }
    [data-testid="stSidebar"] select {
        color: #1a1a14 !important;
    }
    
    /* Buttons */
    .stButton>button {
        background-color: #1a3a2a !important;
        color: #f5f0e8 !important;
        border-radius: 8px !important;
        border: none !important;
    }
    .stButton>button:hover {
        background-color: #2d5a3d !important;
        color: #ffffff !important;
    }
    </style>
    """, unsafe_allow_html=True)

inject_custom_css()

# ── Session State Initialization ──
if "page" not in st.session_state:
    st.session_state.page = "diagnose"
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "weather_city" not in st.session_state:
    st.session_state.weather_city = "Bengaluru"
if "selected_history_record" not in st.session_state:
    st.session_state.selected_history_record = None

# Sidebar navigation
with st.sidebar:
    st.markdown('<div class="header-logo">🌿 Leaf<span>Scan</span> AI</div>', unsafe_allow_html=True)
    
    menu_options = [
        "🔍 Diagnose", 
        "📚 Library", 
        "🤖 AI Advisor", 
        "🌦️ Weather", 
        "📊 Dashboard", 
        "🕐 History"
    ]
    page_to_key = {opt.split()[-1].lower(): opt for opt in menu_options}
    current_key_idx = list(page_to_key.keys()).index(st.session_state.page)
    
    selected_page_opt = st.radio(
        "Navigation",
        menu_options,
        index=current_key_idx,
        label_visibility="collapsed"
    )
    st.session_state.page = selected_page_opt.split()[-1].lower()
    
    st.markdown("---")
    st.markdown(f"**Database:** {'🟢 Connected' if diseases_count > 0 else '🔴 Disconnected'}")
    st.markdown(f"**Knowledge Base:** {diseases_count} Diseases")
    st.markdown(f"**Model Status:** {'🟢 Keras Loaded' if keras_model else '🟡 Mock Fallback'}")

# ── PAGE: DIAGNOSE ──
if st.session_state.page == "diagnose":
    st.markdown('<div class="hero-badge" style="background:rgba(74,140,92,0.15); border:1px solid rgba(74,140,92,0.3); color:#2d5a3d; display:inline-block; padding:4px 12px; border-radius:20px; font-size:11px; font-weight:bold; margin-bottom:10px;">🤖 AI-POWERED · 43 DISEASES · 7 CROPS · CSV KNOWLEDGE BASE</div>', unsafe_allow_html=True)
    st.title("Diagnose plant diseases instantly")
    st.write("Upload a leaf photo. The AI identifies the disease, matches it against a curated agricultural database, and delivers a full treatment report in seconds.")
    
    col_uploader, col_settings = st.columns([3, 2])
    
    with col_settings:
        st.markdown('<div class="premium-card">', unsafe_allow_html=True)
        st.subheader("⚙️ Analysis Settings")
        
        # Language Selection
        lang = st.selectbox("Preferred Language", list(LANG_NAMES.keys()), format_func=lambda x: LANG_NAMES[x])
        
        # Depth
        depth = st.selectbox("Analysis Depth", ["full", "quick", "chemical"], format_func=lambda x: {
            "full": "Full Report (Symptoms + Treatment + Prevention)",
            "quick": "Quick Scan (Disease name only)",
            "chemical": "Chemical Controls Focus"
        }[x])
        
        # Toggles
        web_search = st.toggle("Fetch live web insights", value=True)
        weather_advice = st.toggle("Include weather advice", value=True)
        db_enrich = st.toggle("Enrich from CSV database", value=True)
        st.markdown('</div>', unsafe_allow_html=True)
        
    with col_uploader:
        uploaded_file = st.file_uploader("Upload Leaf Image", type=["jpg", "jpeg", "png", "webp"])
        
        # Show preset or selected image details
        record_to_render = None
        if st.session_state.selected_history_record:
            st.info("Displaying details for historical record. Upload a new file to run a new diagnosis.")
            record_to_render = st.session_state.selected_history_record
            # Reset this so we don't lock the UI
            if st.button("✕ Clear historical report view"):
                st.session_state.selected_history_record = None
                st.rerun()
        
        # Show image preview
        img_preview = None
        if record_to_render and record_to_render.get("image_base64"):
            try:
                import base64
                img_data = base64.b64decode(record_to_render["image_base64"])
                img_preview = Image.open(io.BytesIO(img_data))
            except Exception:
                pass
        elif uploaded_file:
            img_preview = Image.open(uploaded_file)
            
        if img_preview:
            st.image(img_preview, caption="Uploaded Leaf Image", width=400)
            
        # Diagnosis Trigger
        if uploaded_file and not record_to_render:
            if st.button("🔍 Analyze Leaf", use_container_width=True):
                with st.spinner("Analyzing leaf disease patterns..."):
                    # Process prediction
                    try:
                        img_bytes = uploaded_file.getvalue()
                        img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
                        
                        if keras_model:
                            # Run inference
                            img_resized = img.resize((224, 224))
                            arr = np.array(img_resized).astype("float32") / 255.0
                            inp = np.expand_dims(arr, axis=0)
                            
                            preds = keras_model.predict(inp)
                            probs = preds[0] if preds.ndim == 2 else np.array(preds).ravel()
                            
                            with open("disease_classes.json", encoding="utf-8") as f:
                                class_map = list(json.load(f).keys())
                                
                            top_idx = int(np.argmax(probs))
                            confidence = float(round(float(probs[top_idx]) * 100.0, 1))
                            predicted_class = class_map[top_idx] if top_idx < len(class_map) else "unknown"
                            
                            # Read class details
                            with open("disease_classes.json", encoding="utf-8") as f:
                                disease_classes = json.load(f)
                            class_info = disease_classes.get(predicted_class, {"crop": "Unknown", "disease": "Unknown Disease", "severity": "moderate"})
                            
                            result = {
                                "predicted_class": predicted_class,
                                "confidence": confidence,
                                "disease_name": class_info["disease"],
                                "crop": class_info["crop"],
                                "severity": class_info["severity"] if class_info.get("severity") != "na" else "moderate",
                                "is_healthy": class_info["disease"].lower() == "healthy",
                                "summary": class_info.get("desc", ""),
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
                        else:
                            # Fallback to mock predict
                            result = mock_predict(lang="en", depth=depth)
                            
                        # Enrich details from DB
                        result = enrich_result(result, db_enrich=db_enrich)
                        result = add_chemical_images(result)
                        
                        # Save base64 image in DB record
                        import base64
                        b64_str = base64.b64encode(img_bytes).decode('utf-8')
                        
                        record = {
                            **result, 
                            "image_base64": b64_str, 
                            "lang": lang, 
                            "created_at": datetime.datetime.utcnow()
                        }
                        
                        try:
                            inserted = db.history.insert_one(record)
                            result["_history_id"] = str(inserted.inserted_id)
                        except Exception as e:
                            st.warning(f"Could not save diagnosis to database history: {e}")
                            
                        record_to_render = result
                        
                    except Exception as e:
                        st.error(f"Inference error: {e}")
                        
    # Render Results Section
    if record_to_render:
        st.markdown("---")
        st.subheader("🔬 Diagnosis Results")
        
        # Translate dynamic text to target language
        r = translate_result(record_to_render, lang)
        
        sev_class = "healthy" if r.get("is_healthy") else r.get("severity", "moderate")
        sev_emoji = "🌱" if r.get("is_healthy") else ("🔴" if sev_class == "severe" else ("🟡" if sev_class == "mild" else "🟠"))
        conf_pct = r.get("confidence", 87.0)
        
        # Header Box
        badge_html = f'<span class="badge badge-sage">🌿 {r.get("crop")}</span>'
        if r.get("is_healthy"):
            badge_html += ' <span class="badge badge-green">HEALTHY</span>'
        else:
            sev_badge = "badge-red" if sev_class == "severe" else ("badge-amber" if sev_class == "moderate" else "badge-blue")
            badge_html += f' <span class="badge {sev_badge}">{sev_class.upper()}</span>'
        badge_html += f' <span class="badge badge-blue">Confidence: {conf_pct}%</span>'
        
        st.markdown(clean_html(f"""
        <div class="premium-card">
            <div style="display: flex; align-items: center; gap: 15px; margin-bottom: 12px;">
                <div style="font-size: 32px;">{sev_emoji}</div>
                <div>
                    <h3 style="margin: 0; color: #1a3a2a; font-family: 'Fraunces', serif;">{r.get("disease_name", "Unknown Disease")}</h3>
                    <div style="margin-top: 6px;">{badge_html}</div>
                </div>
            </div>
            <div class="alert-card alert-success" style="margin-top: 15px;">
                📋 <strong>{translate_text("Clinical Summary", lang)}:</strong> {r.get("summary")}
            </div>
        </div>
        """), unsafe_allow_html=True)
        
        if not r.get("is_healthy"):
            # Info Grid
            st.markdown(clean_html(f"""
            <div class="premium-card">
                <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px;">
                    <div>
                        <div class="info-card-label">🦠 {translate_text("Causal Organism", lang)}</div>
                        <div class="info-card-value">{r.get("causes", "N/A")}</div>
                    </div>
                    <div>
                        <div class="info-card-label">🌦️ {translate_text("Favorable Conditions", lang)}</div>
                        <div class="info-card-value">{r.get("conditions", "N/A")}</div>
                    </div>
                    <div>
                        <div class="info-card-label">📉 {translate_text("Economic Impact", lang)}</div>
                        <div class="info-card-value">{r.get("economic_impact", "N/A")}</div>
                    </div>
                    <div>
                        <div class="info-card-label">⏰ {translate_text("Best Spray Time", lang)}</div>
                        <div class="info-card-value">{r.get("best_spray_time", "N/A")}</div>
                    </div>
                </div>
            </div>
            """), unsafe_allow_html=True)
            
            # Symptoms Page
            if r.get("symptoms"):
                st.markdown(clean_html(f"""
                <div class="premium-card">
                    <h4 style="color:#1a3a2a; margin-top:0;">🔍 {translate_text("Symptoms", lang)}</h4>
                    <ul style="padding-left: 20px;">
                        {"".join(f'<li style="margin-bottom:6px;">{s}</li>' for s in r["symptoms"])}
                    </ul>
                </div>
                """), unsafe_allow_html=True)
                
            # Chemical Controls
            if r.get("chemical_controls") and depth != "quick":
                chem_cards_html = ""
                for c in r["chemical_controls"]:
                    img_html = ""
                    if c.get("image_url"):
                        img_html = f'<img src="{c["image_url"]}" style="width:100%; height:100%; object-fit:cover;" onerror="this.style.display=\'none\'; this.nextElementSibling.style.display=\'flex\';" />'
                    
                    chem_cards_html += clean_html(f"""
                    <div class="chem-card">
                        <div class="chem-img-wrap">
                            {img_html}
                            <div class="chem-fallback" style="display:none; color:#7a7a64; font-size:11px; font-weight:bold;">Image Not Found</div>
                        </div>
                        <div class="chem-body">
                            <div class="chem-name">{c.get("name")}</div>
                            <div class="chem-info-text">🏷️ {c.get("type", "Chemical")}</div>
                            <div class="chem-info-text">📏 {c.get("dosage", "As labeled")}</div>
                            <div class="chem-info-text">🔄 {c.get("frequency", "As needed")}</div>
                            <div class="chem-info-text">💧 {c.get("application", "Spray")}</div>
                        </div>
                    </div>
                    """)
                    
                risk_alert = ""
                if r.get("resistance_risk"):
                    risk_alert = f'<div class="alert-card alert-warning">⚠️ {translate_text("Resistance Risk", lang)}: {r["resistance_risk"]}</div>'
                
                st.markdown(clean_html(f"""
                <div class="premium-card">
                    <h4 style="color:#1a3a2a; margin-top:0;">🧪 {translate_text("Chemical Controls", lang)}</h4>
                    {risk_alert}
                    <div class="chem-grid">
                        {chem_cards_html}
                    </div>
                </div>
                """), unsafe_allow_html=True)
                
            # Organic controls
            if r.get("organic_controls") and depth != "quick":
                organic_cards_html = "".join(f"""
                <div class="prev-card">
                    <span style="font-size:18px;">🌿</span>
                    <div>
                        <div style="font-size:14px; font-weight:500; color:#1a3a2a;">{o}</div>
                    </div>
                </div>
                """ for o in r["organic_controls"])
                
                st.markdown(clean_html(f"""
                <div class="premium-card">
                    <h4 style="color:#1a3a2a; margin-top:0;">🌿 {translate_text("Organic / Biological Controls", lang)}</h4>
                    <div style="margin-top:10px;">
                        {organic_cards_html}
                    </div>
                </div>
                """), unsafe_allow_html=True)
                
            # Prevention & Cultural
            if (r.get("prevention") or r.get("cultural_practices")) and depth != "quick":
                prev_html = ""
                for p in r.get("prevention", []):
                    prev_html += f"""
                    <div class="prev-card">
                        <span style="color:#1e8449; font-weight:bold;">✓</span>
                        <span style="font-size:13px; color:#1a1a14;">{p}</span>
                    </div>
                    """
                for c in r.get("cultural_practices", []):
                    prev_html += f"""
                    <div class="prev-card">
                        <span style="font-size:16px;">🌾</span>
                        <span style="font-size:13px; color:#1a1a14;">{c}</span>
                    </div>
                    """
                    
                st.markdown(clean_html(f"""
                <div class="premium-card">
                    <h4 style="color:#1a3a2a; margin-top:0;">🛡️ {translate_text("Prevention & Cultural Practices", lang)}</h4>
                    <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap:10px; margin-top:10px;">
                        {prev_html}
                    </div>
                </div>
                """), unsafe_allow_html=True)
        else:
            # Healthy Plant Tips
            st.markdown(f"""
            <div class="alert-card alert-success">
                ✅ {translate_text("Your plant appears healthy! Continue regular monitoring and maintain good agricultural practices.", lang)}
            </div>
            <div class="premium-card">
                <strong>{translate_text("Maintenance Tips", lang)}:</strong> Water at the base to prevent leaf wetting, avoid overhead irrigation, ensure good plant spacing for air circulation, and check leaf undersides weekly for signs of insect pests.
            </div>
            """, unsafe_allow_html=True)
            
        # Raw JSON output collapsible
        with st.expander("🗂️ Raw AI Response"):
            st.json(record_to_render)

# ── PAGE: LIBRARY ──
elif st.session_state.page == "library":
    st.title("Disease Library")
    st.write("Browse all 43 supported plant diseases across 7 crops. Click any card to ask the AI advisor for a full report.")
    
    # Stats Row
    col_stat1, col_stat2, col_stat3, col_stat4 = st.columns(4)
    with col_stat1:
        st.markdown(f'<div class="premium-card" style="text-align:center;"><div style="font-size:24px; font-weight:bold; color:#1a3a2a;">43</div><div style="font-size:11px; color:#7a7a64;">DISEASES</div></div>', unsafe_allow_html=True)
    with col_stat2:
        st.markdown(f'<div class="premium-card" style="text-align:center;"><div style="font-size:24px; font-weight:bold; color:#1a3a2a;">7</div><div style="font-size:11px; color:#7a7a64;">CROPS</div></div>', unsafe_allow_html=True)
    with col_stat3:
        st.markdown(f'<div class="premium-card" style="text-align:center;"><div style="font-size:24px; font-weight:bold; color:#1a3a2a;">70</div><div style="font-size:11px; color:#7a7a64;">DB RECORDS</div></div>', unsafe_allow_html=True)
    with col_stat4:
        st.markdown(f'<div class="premium-card" style="text-align:center;"><div style="font-size:24px; font-weight:bold; color:#1a3a2a;">&lt;2s</div><div style="font-size:11px; color:#7a7a64;">AVG ANALYSIS</div></div>', unsafe_allow_html=True)
        
    # Search Box & Filter
    search_q = st.text_input("Search disease, crop, or pathogen...", "")
    
    # Query database for classes
    try:
        classes = list(db.disease_classes.find({}, {"_id": 0}))
        crops = sorted(list(set(c["crop"] for c in classes if c.get("crop"))))
    except Exception:
        classes = []
        crops = []
        
    # Crop Pills
    selected_crop_filter = st.selectbox("Filter by Crop", ["All Crops"] + crops)
    
    # Filtering classes list
    filtered_classes = [c for c in classes if c["disease_class"] != "non_leaf"]
    if selected_crop_filter != "All Crops":
        filtered_classes = [c for c in filtered_classes if c.get("crop") == selected_crop_filter]
        
    if search_q:
        q_low = search_q.lower()
        filtered_classes = [
            c for c in filtered_classes 
            if q_low in c.get("disease", "").lower() 
            or q_low in c.get("crop", "").lower() 
            or q_low in c.get("desc", "").lower()
        ]
        
    # Display cards in columns
    if not filtered_classes:
        st.warning("No diseases match your search criteria.")
    else:
        # Arrange in a grid
        cols = st.columns(3)
        for idx, d in enumerate(filtered_classes):
            with cols[idx % 3]:
                st.markdown(f"""
                <div class="premium-card" style="min-height: 180px; display: flex; flex-direction: column; justify-content: space-between;">
                    <div>
                        <div style="font-size: 11px; font-weight: bold; color: #7a7a64; text-transform: uppercase;">{d.get("crop")}</div>
                        <h4 style="margin: 4px 0 8px 0; color: #1a3a2a; font-family: 'Fraunces', serif;">{d.get("emoji", "🦠")} {d.get("disease")}</h4>
                        <p style="font-size: 12px; color: #3d3d30; margin-bottom: 8px; line-height: 1.4;">{d.get("desc", "")}</p>
                    </div>
                </div>
                """, unsafe_allow_html=True)
                
                # Button to ask advisor
                btn_lbl = f"Ask AI about {d.get('disease')}"
                if st.button(btn_lbl, key=f"lib_btn_{idx}"):
                    # Pre-populate AI Advisor query
                    st.session_state.page = "advisor"
                    query = f"Tell me everything about {d.get('crop')} {d.get('disease')}: symptoms, causal organism, treatment options (chemical and organic), and prevention strategies."
                    st.session_state.chat_history.append({"role": "user", "content": query})
                    st.rerun()

# ── PAGE: AI ADVISOR ──
elif st.session_state.page == "advisor":
    st.title("AI Crop Advisor")
    st.write("Ask anything about diseases, treatments, pesticide dosages, or farming practices. Powered by Claude/Gemini AI.")
    
    col_chat, col_tips = st.columns([3, 1])
    
    with col_tips:
        st.markdown("""
        <div class="premium-card" style="margin-bottom: 15px;">
            <div style="font-weight:bold; color:#1a3a2a; margin-bottom:10px;">💡 Smart Tips</div>
            <div style="font-size: 12px; line-height: 1.5; color:#3d3d30; display:flex; flex-direction:column; gap:8px;">
                <div>🌅 Inspect leaves early morning when symptoms are most visible and dew aids identification.</div>
                <div>📷 Take photos from multiple angles and distances for more accurate AI diagnosis.</div>
                <div>🌦️ Humidity >80% combined with warm temps rapidly accelerates fungal disease spread.</div>
                <div>🔄 Rotate crops annually to break pest and disease cycles in soil pathogens.</div>
                <div>⚠️ Always wear PPE (gloves, mask, goggles) when applying any chemical treatments.</div>
                <div>🧪 Alternate between different active ingredients to prevent resistance development.</div>
            </div>
        </div>
        """, unsafe_allow_html=True)
        
    with col_chat:
        st.markdown('<div class="premium-card" style="min-height: 400px; display: flex; flex-direction: column;">', unsafe_allow_html=True)
        
        # Display chat conversation
        chat_container = st.container(height=350)
        
        with chat_container:
            # Default welcome message
            st.chat_message("assistant").write("👋 Hello! I'm your AI crop advisor. Ask me about plant diseases, chemical treatments, organic alternatives, irrigation, crop management — anything agriculture-related.\n\nI can also give you guidance in Tamil, Hindi, Telugu, or Kannada if you prefer!")
            
            for msg in st.session_state.chat_history:
                st.chat_message(msg["role"]).write(msg["content"])
                
        # Chat input
        user_input = st.chat_input("Ask about any plant disease or treatment...")
        
        if user_input:
            # Append user message
            st.session_state.chat_history.append({"role": "user", "content": user_input})
            # Run AI call
            with st.spinner("AI Crop Advisor is thinking..."):
                try:
                    if Config.ANTHROPIC_API_KEY:
                        # Construct conversation payload
                        messages_payload = []
                        for msg in st.session_state.chat_history:
                            messages_payload.append({"role": msg["role"], "content": msg["content"]})
                        
                        system_prompt = (
                            "You are an expert agricultural advisor and plant pathologist. Answer ONLY "
                            "agriculture-related questions about plant diseases, crop management, pesticide "
                            "selection, irrigation, fertilizer guidance, pest control, and seasonal farming. "
                            "Be concise but thorough. If asked in an Indian language, respond in that language. "
                            "Format with short paragraphs. If relevant, mention specific chemical names and dosages. "
                            "If the question is unrelated to agriculture, politely redirect the user back to "
                            "farming/crop topics."
                        )
                        reply = call_claude(
                            system_prompt,
                            messages_payload,
                            tools=[WEB_SEARCH_TOOL]
                        )
                    else:
                        reply = mock_chat_reply(user_input)
                        
                    # Save to DB history
                    try:
                        db.chat_messages.insert_one(
                            {"user_message": user_input, "ai_reply": reply, "created_at": datetime.datetime.utcnow()}
                        )
                    except Exception:
                        pass
                        
                    st.session_state.chat_history.append({"role": "assistant", "content": reply})
                    st.rerun()
                except Exception as e:
                    st.error(f"Chat failed: {e}")
                    
        # Chips for quick queries
        st.write("**Quick Topics:**")
        chips_cols = st.columns(3)
        chip_queries = [
            ("Tomato Blight signs & treatment", "What are the early signs of tomato late blight and how to treat it?"),
            ("Organic mango mildew solutions", "Best organic fungicide options for mango powdery mildew?"),
            ("Prevent rice blast guidelines", "How to prevent rice blast disease? Give me prevention and treatment steps.")
        ]
        for c_idx, (c_lbl, c_query) in enumerate(chip_queries):
            with chips_cols[c_idx % 3]:
                if st.button(c_lbl, key=f"chip_{c_idx}"):
                    st.session_state.chat_history.append({"role": "user", "content": c_query})
                    # Run AI call immediately
                    with st.spinner("AI Advisor is thinking..."):
                        try:
                            if Config.ANTHROPIC_API_KEY:
                                system_prompt = (
                                    "You are an expert agricultural advisor and plant pathologist. Answer ONLY "
                                    "agriculture-related questions about plant diseases, crop management, pesticide "
                                    "selection, irrigation, fertilizer guidance, pest control, and seasonal farming. "
                                    "Be concise but thorough. If asked in an Indian language, respond in that language."
                                )
                                reply = call_claude(system_prompt, [{"role": "user", "content": c_query}])
                            else:
                                reply = mock_chat_reply(c_query)
                            
                            st.session_state.chat_history.append({"role": "assistant", "content": reply})
                            st.rerun()
                        except Exception as e:
                            st.error(f"Chat failed: {e}")
        st.markdown('</div>', unsafe_allow_html=True)

# ── PAGE: WEATHER ──
elif st.session_state.page == "weather":
    st.title("Weather Advisory")
    st.write("Enter your location to get real-time weather data and disease risk alerts for your crops.")
    
    city = st.text_input("Enter city name (e.g. Bengaluru, Mumbai, Delhi)", st.session_state.weather_city)
    
    if st.button("🌦️ Get Weather"):
        st.session_state.weather_city = city
        with st.spinner(f"Fetching weather for {city}..."):
            try:
                GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
                FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
                
                geo = requests.get(GEOCODE_URL, params={"name": city, "count": 1, "language": "en", "format": "json"}, timeout=10, verify=False).json()
                if not geo.get("results"):
                    st.error("City not found. Try a different spelling.")
                else:
                    place = geo["results"][0]
                    lat, lon = place["latitude"], place["longitude"]
                    
                    wx = requests.get(FORECAST_URL, params={
                        "latitude": lat, "longitude": lon,
                        "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code",
                        "timezone": "auto",
                    }, timeout=10, verify=False).json()
                    
                    c = wx["current"]
                    temp, hum = c["temperature_2m"], c["relative_humidity_2m"]
                    precip, wind = c["precipitation"], c["wind_speed_10m"]
                    
                    risks = _build_risks(temp, hum, precip, wind)
                    
                    # Display Weather Cards
                    st.markdown(f"### Weather for {place['name']}, {place.get('country', '')}")
                    
                    w_col1, w_col2, w_col3, w_col4 = st.columns(4)
                    with w_col1:
                        st.markdown(f'<div class="premium-card" style="text-align:center;"><div style="font-size:22px; font-weight:bold; color:#1a3a2a;">{temp} °C</div><div style="font-size:11px; color:#7a7a64;">TEMPERATURE</div></div>', unsafe_allow_html=True)
                    with w_col2:
                        st.markdown(f'<div class="premium-card" style="text-align:center;"><div style="font-size:22px; font-weight:bold; color:#1a3a2a;">{hum} %</div><div style="font-size:11px; color:#7a7a64;">HUMIDITY</div></div>', unsafe_allow_html=True)
                    with w_col3:
                        st.markdown(f'<div class="premium-card" style="text-align:center;"><div style="font-size:22px; font-weight:bold; color:#1a3a2a;">{precip} mm</div><div style="font-size:11px; color:#7a7a64;">PRECIPITATION</div></div>', unsafe_allow_html=True)
                    with w_col4:
                        st.markdown(f'<div class="premium-card" style="text-align:center;"><div style="font-size:22px; font-weight:bold; color:#1a3a2a;">{wind} km/h</div><div style="font-size:11px; color:#7a7a64;">WIND SPEED</div></div>', unsafe_allow_html=True)
                        
                    # Display risks
                    st.markdown("#### 🦠 Disease Risk Analysis")
                    for risk in risks:
                        r_level = risk["level"]
                        alert_class = "alert-success" if r_level == "low" else ("alert-warning" if r_level == "moderate" else "alert-danger")
                        
                        st.markdown(f"""
                        <div class="alert-card {alert_class}">
                            <div style="font-size: 16px; font-weight: bold; display: flex; align-items: center; gap: 8px;">
                                <span>{risk["icon"]}</span>
                                <span>{risk["title"]}</span>
                            </div>
                            <div style="margin-top: 6px; font-size: 13px; font-weight: normal;">{risk["msg"]}</div>
                        </div>
                        """, unsafe_allow_html=True)
            except Exception as e:
                st.error(f"Could not load weather data: {e}")

# ── PAGE: DASHBOARD ──
elif st.session_state.page == "dashboard":
    st.title("Farmer Dashboard")
    st.write("Track your diagnostic activity, frequently detected diseases, and platform statistics.")
    
    # Query Database
    try:
        total_scans = db.history.count_documents({})
        
        # Pipeline for most frequent diseases
        pipeline_freq = [
            {"$group": {"_id": "$disease_name", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 5},
        ]
        freq = list(db.history.aggregate(pipeline_freq))
        
        # Pipeline for top chemicals
        pipeline_chems = [
            {"$unwind": "$chemical_controls"},
            {"$group": {"_id": "$chemical_controls.name", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 5},
        ]
        chems = list(db.history.aggregate(pipeline_chems))
        
        # Fetch 5 recent scans
        recent = list(db.history.find().sort("created_at", -1).limit(5))
    except Exception as e:
        total_scans = 0
        freq = []
        chems = []
        recent = []
        st.warning(f"Error compiling dashboard metrics: {e}")
        
    d_col1, d_col2 = st.columns([1, 1])
    
    with d_col1:
        st.markdown(f"""
        <div class="premium-card" style="text-align: center; padding: 30px;">
            <h3 style="margin: 0 0 10px 0; color: #7a7a64; font-size: 14px; text-transform: uppercase;">Total Diagnoses Run</h3>
            <div style="font-size: 64px; font-weight: bold; color: #1a3a2a; font-family: 'Fraunces', serif;">{total_scans}</div>
            <p style="font-size: 13px; color: #3d3d30; margin-top: 10px; margin-bottom: 0;">Scan history is updated live whenever a leaf image is analyzed.</p>
        </div>
        """, unsafe_allow_html=True)
        
        # Recent Scan List
        st.subheader("🦠 Recent Diagnoses")
        if not recent:
            st.info("No diagnoses run yet. Go to the Diagnose page to analyze a leaf!")
        else:
            for r_idx, r in enumerate(recent):
                crop_lbl = r.get("crop", "Unknown")
                disease_lbl = r.get("disease_name", "Unknown Disease")
                created_at = r.get("created_at")
                time_str = created_at.strftime("%Y-%m-%d %H:%M") if created_at else "Unknown Time"
                
                col_rec1, col_rec2 = st.columns([4, 1])
                with col_rec1:
                    st.markdown(f"""
                    <div style="padding: 10px; background:#fefefe; border: 1px solid rgba(26,58,42,0.08); border-radius: 8px; margin-bottom: 8px;">
                        <div style="font-weight: bold; color: #1a3a2a; font-size: 14px;">{disease_lbl}</div>
                        <div style="font-size: 11px; color: #7a7a64;">{time_str} · {crop_lbl} · <span class="badge badge-sage">{r.get("severity", "moderate").upper()}</span></div>
                    </div>
                    """, unsafe_allow_html=True)
                with col_rec2:
                    if st.button("View report", key=f"rec_btn_{r_idx}"):
                        st.session_state.page = "diagnose"
                        st.session_state.selected_history_record = r
                        st.rerun()
                        
    with d_col2:
        st.subheader("📈 Frequently Detected Diseases")
        if not freq:
            st.info("No disease frequency data available yet.")
        else:
            freq_html = ""
            for f in freq:
                name = f.get("_id", "Unknown")
                count = f.get("count", 0)
                freq_html += f"""
                <div style="display:flex; justify-content:space-between; align-items:center; padding: 10px 0; border-bottom:1px solid rgba(26,58,42,0.06);">
                    <span style="font-size:14px; font-weight:500; color:#1a1a14;">🦠 {name}</span>
                    <span class="badge badge-sage" style="font-size:12px;">{count} scans</span>
                </div>
                """
            st.markdown(f'<div class="premium-card">{freq_html}</div>', unsafe_allow_html=True)
            
        st.subheader("🧪 Most Recommended Chemical Actions")
        if not chems:
            st.info("No recommended chemicals data available yet.")
        else:
            chems_html = ""
            for c in chems:
                name = c.get("_id", "Unknown")
                count = c.get("count", 0)
                chems_html += f"""
                <div style="display:flex; justify-content:space-between; align-items:center; padding: 10px 0; border-bottom:1px solid rgba(26,58,42,0.06);">
                    <span style="font-size:14px; font-weight:500; color:#1a1a14;">🧪 {name}</span>
                    <span class="badge badge-blue" style="font-size:12px;">{count} suggestions</span>
                </div>
                """
            st.markdown(f'<div class="premium-card">{chems_html}</div>', unsafe_allow_html=True)

# ── PAGE: HISTORY ──
elif st.session_state.page == "history":
    st.title("Scan History")
    st.write("Your plant disease diagnoses from this session. Click any entry to revisit the full report.")
    
    # Query Database history
    try:
        history_records = list(db.history.find().sort("created_at", -1).limit(50))
    except Exception as e:
        history_records = []
        st.warning(f"Error fetching history records: {e}")
        
    if not history_records:
        st.info("No scans recorded yet. Go to the Diagnose page and upload a leaf image to start scanning!")
    else:
        for h_idx, record in enumerate(history_records):
            import base64
            
            crop = record.get("crop", "Unknown")
            disease = record.get("disease_name", "Unknown Disease")
            created_at = record.get("created_at")
            time_str = created_at.strftime("%Y-%m-%d %H:%M") if created_at else "Unknown Time"
            severity = record.get("severity", "moderate")
            is_healthy = record.get("is_healthy", False)
            
            col_img, col_info, col_btn = st.columns([1, 4, 1])
            
            with col_img:
                # Render base64 image thumbnail
                b64_str = record.get("image_base64")
                if b64_str:
                    try:
                        img_data = base64.b64decode(b64_str)
                        thumb_img = Image.open(io.BytesIO(img_data))
                        st.image(thumb_img, width=80)
                    except Exception:
                        st.write("🖼️")
                else:
                    st.write("🖼️")
                    
            with col_info:
                badge_lbl = "HEALTHY" if is_healthy else severity.upper()
                badge_type = "badge-green" if is_healthy else ("badge-red" if severity == "severe" else ("badge-amber" if severity == "moderate" else "badge-blue"))
                
                st.markdown(f"""
                <div style="margin-top: 10px;">
                    <div style="font-size:16px; font-weight:bold; color:#1a3a2a;">{disease}</div>
                    <div style="font-size:12px; color:#7a7a64; margin-top:4px;">
                        🕐 {time_str} · Crop: {crop} · <span class="badge {badge_type}">{badge_lbl}</span>
                    </div>
                </div>
                """, unsafe_allow_html=True)
                
            with col_btn:
                st.markdown("<div style='height:15px;'></div>", unsafe_allow_html=True)
                if st.button("View Report", key=f"hist_btn_{h_idx}"):
                    st.session_state.page = "diagnose"
                    st.session_state.selected_history_record = record
                    st.rerun()
                    
            st.markdown("---")
