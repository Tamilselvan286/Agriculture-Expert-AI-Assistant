from flask import Flask, jsonify
from flask_cors import CORS

from config import Config
from predict import predict_bp
from chat import chat_bp
from weather import weather_bp
from translate import translate_bp
from diseases import diseases_bp
from history import history_bp


def create_app():
    app = Flask(__name__)
    CORS(app, origins=Config.CORS_ORIGINS.split(",") if Config.CORS_ORIGINS != "*" else "*")

    app.register_blueprint(predict_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(weather_bp)
    app.register_blueprint(translate_bp)
    app.register_blueprint(diseases_bp)
    app.register_blueprint(history_bp)

    @app.route("/api/health", methods=["GET"])
    def health():
        return jsonify({"status": "ok"})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=Config.PORT, debug=Config.DEBUG)
