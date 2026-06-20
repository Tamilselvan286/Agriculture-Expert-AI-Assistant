# LeafScan AI — Backend (Flask + MongoDB + Claude)

This backend takes your existing frontend and gives it a real server:

- **Disease diagnosis**: leaf image → Claude's vision model (server-side, no
  exposed API key) → enriched with your 70-record MongoDB disease database.
- **AI Crop Advisor chat**: same idea, text-only, agriculture-restricted system prompt.
- **Weather**: proxies Open-Meteo and computes the fungal/bacterial/heat/wind
  disease-risk alerts server-side.
- **Translation**: translates the disease library, AI results, and static UI
  into Tamil / Telugu / Kannada on demand, cached in MongoDB so each unique
  piece of content is only translated once.

## 1. Architecture

```
leafscan-frontend/        ← your existing site (unchanged design, updated script.js)
  index.html
  style.css
  script.js                → calls BACKEND_URL instead of api.anthropic.com directly

leafscan-backend/
  app.py                   → Flask app, registers all routes
  config.py                → reads .env
  extensions.py            → MongoDB connection
  seed_db.py                → one-time script to load disease_db.json into MongoDB
  data/
    disease_db.json         → your 70 disease records (symptoms/chemicals/conditions)
    disease_classes.json    → your 44 model class labels (crop/disease/severity/emoji)
  services/
    claude_service.py       → wraps the Anthropic SDK (API key lives only here)
    disease_matching.py     → fuzzy-matches a prediction to a DB record
  routes/
    predict.py               POST /api/predict       leaf image → diagnosis
    chat.py                   POST /api/chat          advisor chat
    weather.py                GET  /api/weather       weather + risk alerts
    translate.py              POST /api/translate     translate any {key:text} map
    diseases.py                GET  /api/diseases ...  disease library + stats
    history.py                 GET  /api/history, /api/dashboard
```

## 2. Why this matters (what was broken before)

Your original `script.js` called `https://api.anthropic.com/v1/messages`
straight from the browser. That only worked inside this sandbox, where the
key is injected for you. Outside of it, there is no key, and even if you
hardcoded one, **anyone who opens dev tools could steal it and run up your
bill.** All AI calls now go through Flask, where the key lives in a `.env`
file that never reaches the browser.

## 3. Run without an API key (free)

Leave `ANTHROPIC_API_KEY` blank in `.env`. The app auto-enables **MOCK_MODE**:

- `/api/predict` returns a realistic sample diagnosis pulled from your real
  70-record MongoDB database (random class each time, real symptoms/chemicals/
  cultural practices attached) instead of actually analyzing the uploaded
  pixels. The result is tagged `"_mock": true` and the summary says MOCK MODE.
- `/api/chat` returns a canned agricultural tip instead of a real AI answer.
- `/api/translate` works for real either way — it uses the free
  **deep-translator** library (hits Google Translate's public endpoint
  directly, no API key needed), so Tamil/Telugu/Kannada translation is fully
  functional even with zero dollars spent.

This lets you build and demo the entire flow — upload, history, dashboard,
library, weather, translation — for $0. Flip `MOCK_MODE=0` (and add a real
key) in `.env` whenever you want actual AI vision diagnosis and chat.

## 4. Setup

### Prerequisites
- Python 3.10+
- MongoDB running locally (`mongod`) **or** a free MongoDB Atlas cluster
- (Optional, only for real AI mode) An Anthropic API key — **paid, no free
  tier**: https://console.anthropic.com/settings/keys. New accounts
  sometimes get a small promotional credit; check the Billing page after
  signup. Set a spend limit there before testing.

### Steps

```bash
cd leafscan-backend

# 1. Create a virtual environment
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment variables
cp .env.example .env
# then edit .env and paste in:
#   ANTHROPIC_API_KEY=sk-ant-...
#   MONGO_URI=mongodb://localhost:27017   (or your Atlas connection string)

# 4. Start MongoDB if running locally (skip if using Atlas)
mongod --dbpath /path/to/your/db

# 5. Seed the database (loads the 70 disease records + 44 class labels)
python seed_db.py

# 6. Run the Flask server
python app.py
# → Running on http://localhost:5000
```

Verify it's alive:
```bash
curl http://localhost:5000/api/health
# {"status":"ok"}
```

### 4. Run the frontend

The frontend is plain HTML/CSS/JS — no build step. Just serve the folder:

```bash
cd leafscan-frontend
python3 -m http.server 8080
# open http://localhost:8080
```

`script.js` defaults to `http://localhost:5000` for the backend. If you serve
the frontend from a different host later, set this before `script.js` loads:
```html
<script>window.LEAFSCAN_BACKEND_URL = "https://api.yourdomain.com";</script>
```

### 5. Try it

1. Open the site, go to **Diagnose**, upload a leaf photo, click **Analyze Leaf**.
   Watch the network tab — the request now goes to `localhost:5000/api/predict`.
2. Go to **AI Advisor** and ask a question — calls `/api/chat`.
3. Go to **Weather**, type a city — calls `/api/weather`.
4. Go to **Library** — disease cards are now fetched live from MongoDB via `/api/disease-classes`.
5. Pick a language (Tamil/Telugu/Kannada) and click **🌐 Translate Page** —
   headings/subtitles get translated via `/api/translate` (cached after the first call).
6. Go to **Dashboard** — scan counts and most-detected diseases are aggregated
   live from MongoDB scan history via `/api/dashboard`.

## 6. Production notes (read before deploying)

- **CORS**: set `CORS_ORIGINS` in `.env` to your actual frontend domain, not `*`.
- **WSGI server**: don't use `python app.py` in production — use gunicorn:
  `gunicorn -w 4 -b 0.0.0.0:5000 app:app`
- **HTTPS**: put the Flask app behind Nginx/Caddy or a platform like Render/Railway/Fly.io.
- **MongoDB Atlas**: free tier is enough to start; just swap `MONGO_URI`.
- **Rate limiting**: add `flask-limiter` on `/api/predict` and `/api/chat`
  before going public — both call a paid API per request.
- **Plugging in your own trained model later**: if you eventually train your
  own CNN (TensorFlow/PyTorch) instead of using Claude's vision model, swap
  the body of `predict.py`'s `predict()` function to run inference on your
  model and map the output class to `data/disease_classes.json` — everything
  downstream (DB enrichment, history, dashboard) stays the same.

## 7. What still needs your input

- An `ANTHROPIC_API_KEY` (the one used inside this sandbox won't work outside it).
- A running MongoDB instance.
- If you deploy the frontend somewhere other than localhost, update `CORS_ORIGINS`
  on the backend and `LEAFSCAN_BACKEND_URL` on the frontend.
