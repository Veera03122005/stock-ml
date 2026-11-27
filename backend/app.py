"""Flask application entry point and health endpoint."""

from flask import Flask, jsonify
from flask_cors import CORS

from backend.config import Config
from backend.db import SessionLocal, check_db_health, init_db


def create_app() -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = Config.SECRET_KEY

    CORS(app, resources={r"/api/*": {"origins": Config.CORS_ORIGINS}})

    init_db()

    @app.get("/api/health")
    def health():
        db_ok = check_db_health()
        status_code = 200 if db_ok else 503
        return jsonify({"status": "ok" if db_ok else "degraded", "db": "ok" if db_ok else "error"}), status_code

    @app.teardown_appcontext
    def remove_session(_exception=None):
        SessionLocal.remove()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=Config.PORT, debug=(Config.FLASK_ENV == "development"))
