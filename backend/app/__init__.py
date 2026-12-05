"""ClaimFlow application factory."""

import os
from datetime import timedelta

from flask import Flask, jsonify
from dotenv import load_dotenv
from sqlalchemy.exc import SQLAlchemyError
from flask_cors import CORS

from .extensions import db, jwt


def create_app(test_config: dict | None = None) -> Flask:
    load_dotenv()
    app = Flask(__name__)
    secret_key = os.getenv("SECRET_KEY")
    jwt_secret_key = os.getenv("JWT_SECRET_KEY")
    if os.getenv("APP_ENV", "development").lower() in {"production", "prod"}:
        invalid = [
            name for name, value in (
                ("SECRET_KEY", secret_key),
                ("JWT_SECRET_KEY", jwt_secret_key),
            )
            if not value or len(value) < 32 or value.startswith(("replace-with-", "local-"))
        ]
        if secret_key and jwt_secret_key and secret_key == jwt_secret_key:
            invalid.append("JWT_SECRET_KEY (must differ from SECRET_KEY)")
        if invalid:
            raise RuntimeError(
                "Production startup requires distinct, strong SECRET_KEY and JWT_SECRET_KEY values. "
                f"Invalid settings: {', '.join(invalid)}."
            )
    app.config.from_mapping(
        SECRET_KEY=secret_key or "local-development-only-change-me",
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///claimflow.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        APP_TIMEZONE=os.getenv("APP_TIMEZONE", "Asia/Kolkata"),
        JWT_SECRET_KEY=jwt_secret_key or "local-jwt-secret-change-me",
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(hours=8),
        JWT_TOKEN_LOCATION=["headers"],
        JSON_SORT_KEYS=False,
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        OPENAI_API_KEY=os.getenv("OPENAI_API_KEY"),
        OPENAI_MODEL=os.getenv("OPENAI_MODEL", "gpt-5.5"),
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    jwt.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")}})

    @jwt.unauthorized_loader
    def missing_token(_reason):
        return jsonify({"error": {"code": "unauthorized", "message": "Authentication is required."}}), 401

    @jwt.invalid_token_loader
    def invalid_token(_reason):
        return jsonify({"error": {"code": "invalid_token", "message": "The access token is invalid."}}), 401

    @jwt.expired_token_loader
    def expired_token(_jwt_header, _jwt_payload):
        return jsonify({"error": {"code": "token_expired", "message": "The access token has expired. Sign in again."}}), 401

    @app.errorhandler(SQLAlchemyError)
    def database_error(_error):
        db.session.rollback()
        app.logger.exception("Unhandled database error")
        return jsonify({"error": {"code": "database_error", "message": "The database could not complete the request."}}), 503

    from .routes import api
    app.register_blueprint(api, url_prefix="/api")

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "service": "claimflow-api"})

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"error": {"code": "not_found", "message": "The requested resource was not found."}}), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return jsonify({"error": {"code": "method_not_allowed", "message": "This method is not allowed for the requested resource."}}), 405

    return app
