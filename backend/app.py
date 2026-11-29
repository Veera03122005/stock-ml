"""Flask application entry point, error handlers, SPA static serving, and seed hook."""

from pathlib import Path
import os
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS

from backend.auth.access import error_response
from backend.config import BASE_DIR, Config, parse_cors_origins, validate_production_config
from backend.db import SessionLocal, check_db_health, configure_db, init_db
from backend.llm.gemini import get_gemini_health_status
from backend.models import User
from backend.routes.auth import auth_bp
from backend.routes.alerts import alerts_bp
from backend.routes.devices import devices_bp
from backend.routes.entries import entries_bp
from backend.routes.imports import imports_bp
from backend.routes.insights import insights_bp
from backend.routes.items import items_bp
from backend.routes.orders import orders_bp
from backend.routes.predictions import predictions_bp
from backend.routes.prep import prep_bp
from backend.routes.reports import reports_bp
from backend.routes.weekly_reports import weekly_reports_bp
from backend.routes.restaurants import restaurants_bp
from backend.routes.suppliers import suppliers_bp
from backend.routes.users import users_bp


def seed_if_empty() -> bool:
    """Run Agent A's demo seed once if the users table is empty (cloud/first-run helper)."""
    db = SessionLocal()
    try:
        if db.query(User).count() > 0:
            return False
    finally:
        db.close()

    try:
        from backend.seed.demo import seed_demo  # type: ignore

        seed_demo()
        return True
    except ImportError:
        return False


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the Flask application."""
    frontend_dist = BASE_DIR / "frontend" / "dist"
    static_folder = str(frontend_dist) if frontend_dist.is_dir() else None
    app = Flask(__name__, static_folder=static_folder, static_url_path="/")
    app.config["SECRET_KEY"] = Config.SECRET_KEY

    if test_config:
        app.config.update(test_config)
        if "DATABASE_URL" in test_config:
            configure_db(test_config["DATABASE_URL"])

    CORS(app, resources={r"/api/*": {"origins": parse_cors_origins()}})

    if not app.config.get("TESTING"):
        validate_production_config()

    init_db()
    flask_env = os.getenv("FLASK_ENV", Config.FLASK_ENV).strip().lower()
    if not app.config.get("TESTING") and flask_env != "production":
        seed_if_empty()

    app.register_blueprint(auth_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(devices_bp)
    app.register_blueprint(restaurants_bp)
    app.register_blueprint(items_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(entries_bp)
    app.register_blueprint(imports_bp)
    app.register_blueprint(predictions_bp)
    app.register_blueprint(prep_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(suppliers_bp)
    app.register_blueprint(insights_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(weekly_reports_bp)

    @app.get("/api/health")
    def health():
        db_ok = check_db_health()
        status_code = 200 if db_ok else 503
        return (
            jsonify(
                {
                    "status": "ok" if db_ok else "degraded",
                    "db": "ok" if db_ok else "error",
                    "gemini": get_gemini_health_status(),
                }
            ),
            status_code,
        )

    @app.get("/")
    def serve_index():
        if frontend_dist.is_dir() and (frontend_dist / "index.html").is_file():
            return send_from_directory(frontend_dist, "index.html")
        return jsonify({"service": "SmartStock AI API", "health": "/api/health"}), 200

    @app.errorhandler(404)
    def handle_404(err):
        from flask import request as req

        if not req.path.startswith("/api/") and frontend_dist.is_dir() and (frontend_dist / "index.html").is_file():
            candidate = frontend_dist / req.path.lstrip("/")
            if candidate.is_file():
                return send_from_directory(frontend_dist, req.path.lstrip("/"))
            return send_from_directory(frontend_dist, "index.html")
        return error_response("NOT_FOUND", "Endpoint or resource not found.", 404)

    @app.errorhandler(405)
    def handle_405(_err):
        return error_response("METHOD_NOT_ALLOWED", "Method not allowed.", 405)

    @app.teardown_appcontext
    def remove_session(_exception=None):
        SessionLocal.remove()

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(
        host="0.0.0.0",
        port=Config.PORT,
        debug=(Config.FLASK_ENV == "development"),
    )
