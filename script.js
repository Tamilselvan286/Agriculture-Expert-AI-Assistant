// ── Backend config ──
// Point this at your running Flask server (see leafscan-backend/README.md).
const BACKEND_URL = window.LEAFSCAN_BACKEND_URL || "http://localhost:5000";

let currentImageData = null, currentFile = null, scanHistory = [], chatHistory = [];
let diseaseClasses = {}; // populated from /api/disease-classes on load

// ── Static UI translations (instant, no API call) ──
const translations = {
  en: { diagnose: "🔍 Diagnose", library: "📚 Library", advisor: "🤖 AI Advisor", weather: "🌦️ Weather", dashboard: "📊 Dashboard", history: "🕐 History", upload: "Upload Leaf Image", analyze: "🔍 Analyze Leaf", settings: "⚙️ Analysis Settings", diseaseLibrary: "Disease Library", cropAdvisor: "AI Crop Advisor", farmerDashboard: "Farmer Dashboard", scanHistory: "Scan History" },
  ta: { diagnose: "🔍 நோய் கண்டறிதல்", library: "📚 நூலகம்", advisor: "🤖 AI ஆலோசகர்", weather: "🌦️ வானிலை", dashboard: "📊 டாஷ்போர்டு", history: "🕐 வரலாறு", upload: "இலை படத்தை பதிவேற்றவும்", analyze: "🔍 இலை பகுப்பாய்வு", settings: "⚙️ பகுப்பாய்வு அமைப்புகள்", diseaseLibrary: "நோய் நூலகம்", cropAdvisor: "AI பயிர் ஆலோசகர்", farmerDashboard: "விவசாயி டாஷ்போர்டு", scanHistory: "ஸ்கேன் வரலாறு" },
  te: { diagnose: "🔍 నిర్ధారణ", library: "📚 లైబ్రరీ", advisor: "🤖 AI సలహాదారు", weather: "🌦️ వాతావరణం", dashboard: "📊 డ్యాష్‌బోర్డ్", history: "🕐 చరిత్ర", upload: "ఆకు చిత్రాన్ని అప్లోడ్ చేయండి", analyze: "🔍 ఆకును విశ్లేషించండి", settings: "⚙️ విశ్లేషణ సెట్టింగులు", diseaseLibrary: "వ్యాధుల లైబ్రరీ", cropAdvisor: "AI పంట సలహాదారు", farmerDashboard: "రైతు డ్యాష్‌బోర్డ్", scanHistory: "స్కాన్ చరిత్ర" },
  kn: { diagnose: "🔍 ರೋಗ ಪತ್ತೆ", library: "📚 ಗ್ರಂಥಾಲಯ", advisor: "🤖 AI ಸಲಹೆಗಾರ", weather: "🌦️ ಹವಾಮಾನ", dashboard: "📊 ಡ್ಯಾಶ್‌ಬೋರ್ಡ್", history: "🕐 ಇತಿಹಾಸ", upload: "ಎಲೆಯ ಚಿತ್ರವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ", analyze: "🔍 ಎಲೆಯನ್ನು ವಿಶ್ಲೇಷಿಸಿ", settings: "⚙️ ವಿಶ್ಲೇಷಣಾ ಸೆಟ್ಟಿಂಗ್‌ಗಳು", diseaseLibrary: "ರೋಗ ಗ್ರಂಥಾಲಯ", cropAdvisor: "AI ಬೆಳೆ ಸಲಹೆಗಾರ", farmerDashboard: "ರೈತ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್", scanHistory: "ಸ್ಕ್ಯಾನ್ ಇತಿಹಾಸ" }
};

function translateUI(lang) {
  const t = translations[lang];
  if (!t) return;
  const navButtons = document.querySelectorAll("nav button");
  navButtons[0].textContent = t.diagnose;
  navButtons[1].textContent = t.library;
  navButtons[2].textContent = t.advisor;
  navButtons[3].textContent = t.weather;
  navButtons[4].textContent = t.dashboard;
  navButtons[5].textContent = t.history;
  document.querySelector(".upload-zone h3").textContent = t.upload;
  document.getElementById("predict-btn").textContent = t.analyze;
  localStorage.setItem("leafscan_lang", lang);
}

// ── Full-site translation via backend (covers everything translateUI doesn't) ──
// Collects every element with [data-i18n-dynamic] plus a curated set of
// section headings, builds a key->text map, sends it to /api/translate once
// per language (cached server-side by content hash), then writes results back.
async function translatePage() {
  const lang = document.getElementById("lang-select").value;
  translateUI(lang);

  const cacheKey = `leafscan_site_translation_${lang}`;
  const selectors = ".section-heading, .section-sub, .hero-badge, h1, .page-hero-inner p";
  const nodes = Array.from(document.querySelectorAll(selectors)).filter(el => el.textContent.trim());

  if (lang === "en") {
    nodes.forEach(el => { if (el.dataset.origText) el.textContent = el.dataset.origText; });
    showToast("Switched to English");
    return;
  }

  // Build {key: text} from current (original English) text, caching originals
  // the first time so re-translating back to English always works.
  const items = {};
  nodes.forEach((el, i) => {
    if (!el.dataset.origText) el.dataset.origText = el.textContent;
    const key = `n${i}`;
    el.dataset.i18nKey = key;
    items[key] = el.dataset.origText;
  });

  const cached = sessionStorage.getItem(cacheKey);
  if (cached) {
    applyTranslations(JSON.parse(cached), nodes);
    showToast("🌐 Page translated");
    return;
  }

  showToast("🌐 Translating page…");
  try {
    const res = await fetch(`${BACKEND_URL}/api/translate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lang, items })
    });
    const translated = await res.json();
    if (translated.error) throw new Error(translated.error);
    sessionStorage.setItem(cacheKey, JSON.stringify(translated));
    applyTranslations(translated, nodes);
    showToast("✅ Page translated");
  } catch (err) {
    showToast("❌ Translation failed: " + (err.message || "try again"));
  }
}
function applyTranslations(map, nodes) {
  nodes.forEach(el => {
    const key = el.dataset.i18nKey;
    if (key && map[key]) el.textContent = map[key];
  });
}

document.addEventListener("DOMContentLoaded", () => {
  const langSelect = document.getElementById("lang-select");
  const saved = localStorage.getItem("leafscan_lang") || "en";
  langSelect.value = saved;
  translateUI(saved);
  langSelect.addEventListener("change", () => translateUI(langSelect.value));
});

// ── Navigation ──
function switchTab(tab, btn) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('nav button').forEach(b => b.classList.remove('active'));
  document.getElementById('page-' + tab).classList.add('active');
  if (btn) btn.classList.add('active');
  if (tab === 'dashboard') refreshDashboard();
}

// ── File Handling ──
function handleFile(e) { const f = e.target.files[0]; if (f) loadFile(f); }
function handleDrag(e) { e.preventDefault(); document.getElementById('upload-zone').classList.add('drag-over'); }
function handleDrop(e) {
  e.preventDefault(); document.getElementById('upload-zone').classList.remove('drag-over');
  const f = e.dataTransfer.files[0]; if (f && f.type.startsWith('image/')) loadFile(f);
}
function loadFile(file) {
  currentFile = file;
  const reader = new FileReader();
  reader.onload = (ev) => {
    currentImageData = ev.target.result;
    document.getElementById('preview-img').src = currentImageData;
    document.getElementById('preview-name').textContent = file.name;
    document.getElementById('preview-size').textContent = (file.size / 1024).toFixed(1) + ' KB';
    document.getElementById('preview-box').classList.add('show');
    document.getElementById('predict-btn').disabled = false;
    document.getElementById('results-section').classList.remove('show');
    document.getElementById('results-section').innerHTML = '';
  };
  reader.readAsDataURL(file);
}
function clearImage() {
  currentImageData = null; currentFile = null;
  document.getElementById('preview-box').classList.remove('show');
  document.getElementById('predict-btn').disabled = true;
  document.getElementById('file-input').value = '';
  document.getElementById('results-section').classList.remove('show');
  document.getElementById('results-section').innerHTML = '';
}

// ── Run Prediction (now calls the Flask backend, not Anthropic directly) ──
async function runPrediction() {
  if (!currentImageData) return;
  const btn = document.getElementById('predict-btn');
  btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Analyzing…';
  const stepsDiv = document.getElementById('analysis-steps');
  stepsDiv.style.display = 'block';
  document.getElementById('results-section').classList.remove('show');

  const lang = document.getElementById('lang-select').value;
  const depth = document.getElementById('depth-select').value;
  const webSearch = document.getElementById('toggle-web').classList.contains('on');
  const dbEnrich = document.getElementById('toggle-db').classList.contains('on');

  const delays = [0, 600, 1400, 2200, 3000];
  delays.forEach((d, i) => {
    setTimeout(() => {
      document.querySelectorAll('.step-item').forEach((el, idx) => {
        if (idx < i) el.className = 'step-item done';
        else if (idx === i) el.className = 'step-item active';
        else el.className = 'step-item';
      });
    }, d);
  });

  try {
    const base64 = currentImageData.split(',')[1];
    const mimeMatch = currentImageData.match(/data:(image\/\w+);/);
    const mimeType = mimeMatch ? mimeMatch[1] : 'image/jpeg';

    const res = await fetch(`${BACKEND_URL}/api/predict`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        image_base64: base64,
        mime_type: mimeType,
        lang, depth,
        web_search: webSearch,
        db_enrich: dbEnrich
      })
    });
    const result = await res.json();
    if (result.error) throw new Error(result.error);

    document.querySelectorAll('.step-item').forEach(el => el.className = 'step-item done');
    setTimeout(() => {
      stepsDiv.style.display = 'none';
      renderResults(result);
      addToHistory(result);
      showToast('✅ Analysis complete!');
    }, 400);
  } catch (err) {
    stepsDiv.style.display = 'none';
    showError(err.message || "Analysis failed. Please try again.");
  } finally {
    btn.disabled = false; btn.innerHTML = '🔍 Analyze Leaf';
  }
}

// ── Render Results ──
function renderResults(r) {
  const section = document.getElementById('results-section');
  section.classList.add('show');
  const sevClass = r.is_healthy ? 'healthy' : r.severity === 'severe' ? 'severe' : 'moderate';
  const sevEmoji = r.is_healthy ? '🌱' : r.severity === 'severe' ? '🔴' : r.severity === 'mild' ? '🟡' : '🟠';
  const confPct = Math.min(99.9, Math.max(60, r.confidence || 87));
  const confColor = confPct > 85 ? 'var(--good)' : confPct > 70 ? 'var(--warn)' : 'var(--danger)';

  let html = `<div class="result-card fade-in">
    <div class="result-header">
      <div class="severity-icon ${sevClass}">${sevEmoji}</div>
      <div style="flex:1">
        <div class="result-title">${esc(r.disease_name || (r.crop + ' — Healthy'))}</div>
        <div class="result-meta">
          <span class="badge badge-sage">🌿 ${esc(r.crop)}</span>
          ${!r.is_healthy ? `<span class="badge ${sevClass === 'severe' ? 'badge-red' : sevClass === 'moderate' ? 'badge-amber' : 'badge-blue'}">${(r.severity || 'N/A').toUpperCase()}</span>` : ' <span class="badge badge-green">HEALTHY</span>'}
          <span class="badge badge-blue">Confidence: ${confPct.toFixed(1)}%</span>
          ${r._db_enriched ? '<span class="badge badge-sage">🗄️ DB Enriched</span>' : ''}
        </div>
        <div class="confidence-bar" style="margin-top:8px;max-width:320px;"><div class="confidence-fill" style="width:${confPct}%;background:${confColor};"></div></div>
      </div>
    </div>`;

  if (r.summary) html += `<div class="web-summary">📋 <strong>Clinical Summary:</strong> ${esc(r.summary)}</div>`;

  if (!r.is_healthy) {
    html += `<div class="info-grid">
      ${r.causes ? `<div class="info-card"><div class="info-card-label">🦠 Causal Organism</div><div class="info-card-value">${esc(r.causes)}</div></div>` : ''}
      ${r.conditions ? `<div class="info-card"><div class="info-card-label">🌦️ Favorable Conditions</div><div class="info-card-value">${esc(r.conditions)}</div></div>` : ''}
      ${r.economic_impact ? `<div class="info-card"><div class="info-card-label">📉 Economic Impact</div><div class="info-card-value">${esc(r.economic_impact)}</div></div>` : ''}
      ${r.best_spray_time ? `<div class="info-card"><div class="info-card-label">⏰ Best Spray Time</div><div class="info-card-value">${esc(r.best_spray_time)}</div></div>` : ''}
    </div>`;
  }
  html += '</div>';

  if (r.symptoms && r.symptoms.length && !r.is_healthy) {
    html += `<div class="result-card fade-in">
      <div class="section-title">🔍 Symptoms</div>
      <ul class="symptom-list">${r.symptoms.map(s => `<li>${esc(s)}</li>`).join('')}</ul>
      ${r.similar_diseases && r.similar_diseases.length ? `<div style="margin-top:0.5rem;"><span style="font-size:0.72rem;text-transform:uppercase;letter-spacing:0.06em;color:var(--text-muted);">Also consider: </span>${r.similar_diseases.map(d => `<span class="badge badge-blue" style="margin:2px;">${esc(d)}</span>`).join('')}</div>` : ''}
    </div>`;
  }

  if (r.chemical_controls && r.chemical_controls.length && !r.is_healthy) {
    html += `<div class="result-card fade-in">
      <div class="section-title">🧪 Chemical Controls</div>
      ${r.resistance_risk ? `<div class="alert alert-warn">⚠️ Resistance Risk: ${esc(r.resistance_risk)}</div>` : ''}
      <div class="chemicals-grid">
        ${r.chemical_controls.map(c => `
          <div class="chem-card">
            <div class="chem-img-wrap">
              ${c.image_url 
                ? `<img src="${esc(c.image_url)}" alt="${esc(c.name)}" class="chem-img" onerror="this.style.display='none'; this.nextElementSibling.style.display='flex';" /><div class="chem-img-fallback" style="display:none;width:100%;height:100%;align-items:center;justify-content:center;font-size:0.7rem;color:var(--text-muted);text-align:center;padding:4px;background:var(--cream-dark);font-weight:500;">Image not found</div>` 
                : `<div class="chem-img-fallback" style="display:flex;width:100%;height:100%;align-items:center;justify-content:center;font-size:0.7rem;color:var(--text-muted);text-align:center;padding:4px;background:var(--cream-dark);font-weight:500;">Image not found</div>`}
            </div>
            <div class="chem-body">
              <div class="chem-name">${esc(c.name)}</div>
              ${c.type ? `<div class="chem-dosage">${esc(c.type)}</div>` : ''}
              ${c.dosage ? `<div class="chem-dosage">📏 ${esc(c.dosage)}</div>` : ''}
              ${c.frequency ? `<div class="chem-dosage">🔄 ${esc(c.frequency)}</div>` : ''}
              ${c.application ? `<div class="chem-dosage">💧 ${esc(c.application)}</div>` : ''}
            </div>
          </div>`).join('')}
      </div>
    </div>`;
  }

  if (r.organic_controls && r.organic_controls.length && !r.is_healthy) {
    html += `<div class="result-card fade-in">
      <div class="section-title">🌿 Organic / Biological Controls</div>
      <div class="prevention-grid">${r.organic_controls.map(o => `<div class="prev-card"><span>🌱</span><span>${esc(o)}</span></div>`).join('')}</div>
    </div>`;
  }

  if ((r.prevention && r.prevention.length) || (r.cultural_practices && r.cultural_practices.length)) {
    html += `<div class="result-card fade-in">
      <div class="section-title">🛡️ Prevention & Cultural Practices</div>
      <div class="prevention-grid">
        ${(r.prevention || []).map(p => `<div class="prev-card"><span>✓</span><span>${esc(p)}</span></div>`).join('')}
        ${(r.cultural_practices || []).map(p => `<div class="prev-card"><span>🌾</span><span>${esc(p)}</span></div>`).join('')}
      </div>
      ${r.companion_plants && r.companion_plants.length ? `<div style="margin-top:0.5rem;"><span style="font-size:0.72rem;text-transform:uppercase;letter-spacing:0.06em;color:var(--text-muted);">Companion Plants: </span>${r.companion_plants.map(p => `<span class="badge badge-green" style="margin:2px;">${esc(p)}</span>`).join('')}</div>` : ''}
    </div>`;
  }

  if (r.is_healthy) {
    html += `<div class="result-card fade-in">
      <div class="alert alert-success">✅ Your plant appears healthy! Continue regular monitoring and maintain good agricultural practices.</div>
      <div class="tip-box"><strong>Maintenance Tips:</strong> Water at the base, avoid overhead irrigation, ensure good air circulation, and monitor regularly for early signs of stress.</div>
    </div>`;
  }

  html += `<div class="result-card fade-in"><details>
    <summary>🗂️ Raw AI Response <span>▾</span></summary>
    <pre>${JSON.stringify(r, null, 2)}</pre>
  </details></div>`;

  section.innerHTML = html;
  section.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function showError(msg) {
  const s = document.getElementById('results-section');
  s.classList.add('show');
  s.innerHTML = `<div class="alert alert-danger">❌ ${esc(msg)}</div>`;
}
function esc(str) {
  if (typeof str !== 'string') return String(str || '');
  return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

// ── History (kept client-side so thumbnails stay available without re-upload) ──
function addToHistory(result) {
  scanHistory.unshift({ result, img: currentImageData, time: new Date().toLocaleTimeString() });
  renderHistory();
}
function renderHistory() {
  const list = document.getElementById('history-list');
  if (!scanHistory.length) { list.innerHTML = '<div class="no-results"><span class="icon">🌱</span>No scans yet. Upload a leaf image to get started!</div>'; return; }
  list.innerHTML = `<div class="history-list">${scanHistory.map((item, i) => `
    <div class="history-item" onclick="viewHistory(${i})">
      <img class="history-thumb" src="${item.img}" alt="scan">
      <div class="history-info">
        <div class="history-disease">${esc(item.result.disease_name || item.result.crop)}</div>
        <div class="history-time">🕐 ${item.time} · ${esc(item.result.crop)} · <span class="badge ${item.result.is_healthy ? 'badge-green' : item.result.severity === 'severe' ? 'badge-red' : 'badge-amber'}" style="font-size:0.68rem;">${item.result.severity || 'healthy'}</span></div>
      </div>
      <span style="color:var(--text-muted);font-size:0.8rem;">View →</span>
    </div>`).join('')}</div>`;
}
function viewHistory(idx) {
  const item = scanHistory[idx];
  switchTab('diagnose', document.querySelector('nav button'));
  document.getElementById('preview-img').src = item.img;
  document.getElementById('preview-box').classList.add('show');
  renderResults(item.result);
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ── Library (fetched from the backend / MongoDB, not a hardcoded JS array) ──
let activeCropFilter = '';
async function buildLibrary() {
  const grid = document.getElementById('library-grid');
  try {
    const res = await fetch(`${BACKEND_URL}/api/disease-classes`);
    const classes = await res.json();
    diseaseClasses = {};
    classes.forEach(c => { diseaseClasses[c.disease_class] = c; });

    const entries = classes.filter(c => c.disease_class !== 'non_leaf');
    grid.innerHTML = entries.map(d => `
      <div class="lib-card" data-crop="${(d.crop || '').toLowerCase()}" data-key="${d.disease_class}" onclick="askAboutDisease('${esc(d.crop)} ${esc(d.disease)}')">
        <div class="lib-card-crop">${esc(d.crop)}</div>
        <div class="lib-card-disease">${d.emoji} ${esc(d.disease)}</div>
        <div class="lib-card-desc">${esc(d.desc)}</div>
        <div style="margin-top:8px;">
          <span class="badge ${d.severity === 'healthy' ? 'badge-green' : d.severity === 'severe' ? 'badge-red' : d.severity === 'mild' ? 'badge-blue' : 'badge-amber'}">${d.severity}</span>
        </div>
      </div>`).join('');

    const crops = [...new Set(entries.map(d => d.crop))].sort();
    const pillsEl = document.getElementById('crop-pills');
    pillsEl.innerHTML = `<button class="crop-pill active" onclick="setCropFilter('',this)">All Crops</button>` +
      crops.map(c => `<button class="crop-pill" onclick="setCropFilter('${c.toLowerCase()}',this)">${c}</button>`).join('');
  } catch (err) {
    grid.innerHTML = `<div class="no-results"><span class="icon">⚠️</span>Could not load disease library from backend. Is the Flask server running?</div>`;
  }
}
function setCropFilter(crop, btn) {
  activeCropFilter = crop;
  document.querySelectorAll('.crop-pill').forEach(p => p.classList.remove('active'));
  btn.classList.add('active');
  filterLibrary(document.getElementById('lib-search').value);
}
function filterLibrary(q) {
  const qLow = q.toLowerCase();
  document.querySelectorAll('.lib-card').forEach(card => {
    const matchSearch = !qLow || card.textContent.toLowerCase().includes(qLow);
    const matchCrop = !activeCropFilter || card.dataset.crop === activeCropFilter;
    card.style.display = (matchSearch && matchCrop) ? '' : 'none';
  });
}
function askAboutDisease(name) {
  switchTab('advisor', document.querySelectorAll('nav button')[2]);
  quickAsk(`Tell me everything about ${name}: symptoms, causal organism, treatment options (chemical and organic), and prevention strategies.`);
}

// ── AI Chat (now calls the Flask backend, not Anthropic directly) ──
async function sendChat() {
  const input = document.getElementById('chat-input');
  const msg = input.value.trim();
  if (!msg) return;
  input.value = '';
  quickAsk(msg);
}
async function quickAsk(msg) {
  const area = document.getElementById('chat-area');
  switchTab('advisor', document.querySelectorAll('nav button')[2]);
  area.innerHTML += `<div class="msg user fade-in">${esc(msg)}</div>`;
  const tid = 't' + Date.now();
  area.innerHTML += `<div class="msg ai fade-in" id="${tid}"><span class="spinner" style="border-color:rgba(0,0,0,0.15);border-top-color:var(--forest-light);width:14px;height:14px;border-width:2px;"></span> Thinking…</div>`;
  area.scrollTop = area.scrollHeight;
  chatHistory.push({ role: 'user', content: msg });
  try {
    const res = await fetch(`${BACKEND_URL}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages: chatHistory, web_search: true })
    });
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    chatHistory.push({ role: 'assistant', content: data.reply });
    const el = document.getElementById(tid);
    if (el) el.outerHTML = `<div class="msg ai fade-in">${esc(data.reply)}</div>`;
    area.scrollTop = area.scrollHeight;
  } catch (err) {
    const el = document.getElementById(tid);
    if (el) el.outerHTML = `<div class="msg ai fade-in" style="color:var(--danger);">Sorry, I encountered an error. Please try again.</div>`;
  }
}

// ── Weather (proxied through the Flask backend, which also computes the risk alerts) ──
async function fetchWeather() {
  const city = document.getElementById('weather-city').value.trim();
  if (!city) return;
  const content = document.getElementById('weather-content');
  content.innerHTML = '<div class="no-results"><span class="spinner" style="border-color:rgba(0,0,0,0.15);border-top-color:var(--forest-light);width:28px;height:28px;border-width:3px;"></span></div>';

  try {
    const res = await fetch(`${BACKEND_URL}/api/weather?city=${encodeURIComponent(city)}`);
    const data = await res.json();
    if (data.error) throw new Error(data.error);

    const { temperature: temp, humidity: hum, precipitation: precip, wind_speed: wind } = data.current;
    const wxIcon = temp > 35 ? '☀️' : temp > 25 ? '🌤️' : precip > 5 ? '🌧️' : hum > 80 ? '🌫️' : '⛅';

    content.innerHTML = `
      <div class="alert alert-info" style="margin-bottom:1rem;">📍 Showing weather for <strong>${esc(data.location.name)}, ${esc(data.location.country)}</strong></div>
      <div class="weather-grid">
        <div class="weather-card"><div class="weather-icon">${wxIcon}</div><div class="weather-val">${temp}°C</div><div class="weather-label">Temperature</div></div>
        <div class="weather-card"><div class="weather-icon">💧</div><div class="weather-val">${hum}%</div><div class="weather-label">Humidity</div></div>
        <div class="weather-card"><div class="weather-icon">🌧️</div><div class="weather-val">${precip}mm</div><div class="weather-label">Precipitation</div></div>
        <div class="weather-card"><div class="weather-icon">💨</div><div class="weather-val">${wind}</div><div class="weather-label">Wind km/h</div></div>
      </div>
      <div class="section-title" style="margin-bottom:1rem;">🦠 Disease Risk Alerts</div>
      ${data.risks.map(r => `<div class="risk-card risk-${r.level}"><strong>${r.icon} ${esc(r.title)}</strong><p style="font-size:0.85rem;margin-top:6px;color:var(--text-mid);">${esc(r.msg)}</p></div>`).join('')}
      <div class="tip-box" style="margin-top:1rem;"><strong>💡 General Advisory:</strong> Best spray time is early morning (6–9 AM) when wind is calm. Avoid spraying before rain or in temperatures above 35°C. Maintain field hygiene after rain events.</div>
    `;
  } catch (err) {
    content.innerHTML = `<div class="alert alert-danger">❌ ${esc(err.message || 'Could not load weather data.')}</div>`;
  }
}

// ── Dashboard (fetched from the backend, aggregated from MongoDB scan history) ──
async function refreshDashboard() {
  const statsEl = document.getElementById('dash-stats');
  const recentEl = document.getElementById('dash-recent');
  const freqEl = document.getElementById('dash-freq');
  const chemEl = document.getElementById('dash-chems');

  try {
    const [dashRes, statsRes] = await Promise.all([
      fetch(`${BACKEND_URL}/api/dashboard`),
      fetch(`${BACKEND_URL}/api/diseases/stats`)
    ]);
    const dash = await dashRes.json();
    const stats = await statsRes.json();

    statsEl.innerHTML = `
      <div class="dash-card"><div class="dash-card-icon">🔬</div><div class="dash-card-val">${dash.total_scans}</div><div class="dash-card-label">Total Scans</div></div>
      <div class="dash-card"><div class="dash-card-icon">🗄️</div><div class="dash-card-val">${stats.records}</div><div class="dash-card-label">DB Records</div></div>
      <div class="dash-card"><div class="dash-card-icon">🧪</div><div class="dash-card-val">${stats.chemicals}</div><div class="dash-card-label">Chemicals in DB</div></div>
      <div class="dash-card"><div class="dash-card-icon">🌿</div><div class="dash-card-val">${stats.classes}</div><div class="dash-card-label">Diseases Supported</div></div>
    `;

    recentEl.innerHTML = dash.recent.length ? `<div class="recent-list">${dash.recent.map(item => `
      <div class="recent-item">
        <div class="recent-dot" style="background:${item.is_healthy ? '#2e7d32' : item.severity === 'severe' ? '#c62828' : '#ef6c00'};"></div>
        <div style="flex:1"><strong>${esc(item.disease_name || 'Healthy')}</strong> — ${esc(item.crop)}</div>
        <span style="font-size:0.72rem;color:var(--text-muted);">${new Date(item.created_at).toLocaleTimeString()}</span>
      </div>`).join('')}</div>` : '<div class="no-results" style="padding:1rem;"><span class="icon" style="font-size:1.5rem;">🌱</span>No diagnoses yet.</div>';

    freqEl.innerHTML = dash.frequent_diseases.length ? dash.frequent_diseases.map(f => `<div class="recent-item"><div class="recent-dot" style="background:var(--amber);"></div><div style="flex:1">${esc(f.name)}</div><span class="badge badge-amber">${f.count}x</span></div>`).join('') : '<div class="no-results" style="padding:1rem;"><span class="icon" style="font-size:1.5rem;">📊</span>No data yet.</div>';

    chemEl.innerHTML = dash.top_chemicals.length ? dash.top_chemicals.map(c => `<div class="recent-item"><div class="recent-dot" style="background:var(--forest-light);"></div><div style="flex:1">${esc(c.name)}</div><span class="badge badge-sage">${c.count}x</span></div>`).join('') : '<div class="no-results" style="padding:1rem;"><span class="icon" style="font-size:1.5rem;">🔬</span>No data yet.</div>';

    buildDbStatsFromStats(stats);
  } catch (err) {
    statsEl.innerHTML = `<div class="no-results"><span class="icon">⚠️</span>Could not reach backend.</div>`;
  }
}

// ── DB stats (used on the AI Advisor page) ──
function buildDbStatsFromStats(stats) {
  document.getElementById('db-stat-row').innerHTML = `
    <div class="stat-item"><div class="stat-value">${stats.records}</div><div class="stat-label">Records</div></div>
    <div class="stat-item"><div class="stat-value">${stats.crops}</div><div class="stat-label">Crops</div></div>
    <div class="stat-item"><div class="stat-value">${stats.chemicals}</div><div class="stat-label">Chemicals</div></div>
  `;
}
async function buildDbStats() {
  try {
    const res = await fetch(`${BACKEND_URL}/api/diseases/stats`);
    buildDbStatsFromStats(await res.json());
  } catch (err) { /* advisor page just shows no stats if backend is down */ }
}

// ── Toast ──
function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg; t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 3000);
}

// ── Init ──
buildLibrary();
buildDbStats();
refreshDashboard();
