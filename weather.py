import requests
import urllib3
from flask import Blueprint, request, jsonify

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

weather_bp = Blueprint("weather", __name__)

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


def _build_risks(temp, hum, precip, wind):
    risks = []
    if hum > 85 and temp > 22:
        risks.append({
            "level": "high", "icon": "🍄", "title": "High Fungal Disease Risk",
            "msg": f"Humidity {hum}% + Temperature {temp}°C — ideal for late blight, anthracnose, and leaf mold. Apply preventive fungicide immediately.",
        })
    elif hum > 70:
        risks.append({
            "level": "moderate", "icon": "⚠️", "title": "Moderate Fungal Risk",
            "msg": f"Humidity {hum}% is elevated. Monitor plants daily for early disease signs. Consider prophylactic spray.",
        })
    if precip > 10:
        risks.append({
            "level": "high", "icon": "🌧️", "title": "Heavy Rain — Bacterial Spread Alert",
            "msg": f"{precip}mm rain can spread bacterial diseases via splashing. Avoid spraying and inspect post-rain.",
        })
    if temp > 35:
        risks.append({
            "level": "moderate", "icon": "🌡️", "title": "Heat Stress Risk",
            "msg": f"{temp}°C exceeds most crops' optimal range. Ensure irrigation and watch for heat-stress symptoms.",
        })
    if wind > 30:
        risks.append({
            "level": "moderate", "icon": "💨", "title": "High Wind — Spray Drift Risk",
            "msg": f"Wind {wind} km/h — avoid pesticide application. Wait for calm conditions (<15 km/h).",
        })
    if not risks:
        risks.append({
            "level": "low", "icon": "✅", "title": "Low Disease Risk",
            "msg": "Current conditions are relatively favorable for crop health. Continue routine monitoring.",
        })
    return risks


@weather_bp.route("/api/weather", methods=["GET"])
def weather():
    city = request.args.get("city", "").strip()
    if not city:
        return jsonify({"error": "city query param is required"}), 400

    try:
        geo = requests.get(GEOCODE_URL, params={"name": city, "count": 1, "language": "en", "format": "json"}, timeout=10, verify=False).json()
        if not geo.get("results"):
            return jsonify({"error": "City not found. Try a different spelling."}), 404
        place = geo["results"][0]
        lat, lon = place["latitude"], place["longitude"]

        wx = requests.get(FORECAST_URL, params={
            "latitude": lat, "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code",
            "daily": "precipitation_sum,temperature_2m_max,temperature_2m_min",
            "forecast_days": 3, "timezone": "auto",
        }, timeout=10, verify=False).json()

        c = wx["current"]
        temp, hum = c["temperature_2m"], c["relative_humidity_2m"]
        precip, wind = c["precipitation"], c["wind_speed_10m"]

        return jsonify({
            "location": {"name": place["name"], "country": place.get("country", "")},
            "current": {"temperature": temp, "humidity": hum, "precipitation": precip, "wind_speed": wind},
            "daily": wx.get("daily", {}),
            "risks": _build_risks(temp, hum, precip, wind),
        })
    except requests.RequestException as exc:
        return jsonify({"error": f"Could not load weather data: {exc}"}), 502
