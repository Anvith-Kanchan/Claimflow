"""ClaimFlow application factory."""

import os
from datetime import timedelta
from time import perf_counter
import re
import uuid

from flask import Flask, jsonify, g, request
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_limiter.errors import RateLimitExceeded

from .extensions import db, jwt, limiter, migrate


def create_app(test_config: dict | None = None) -> Flask:
    load_dotenv()
    app = Flask(__name__)
    secret_key = os.getenv("SECRET_KEY")
    jwt_secret_key = os.getenv("JWT_SECRET_KEY")
    production = os.getenv("APP_ENV", "development").lower() in {"production", "prod"}
    rate_limit_storage = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    if production and rate_limit_storage.startswith("memory://"):
        raise RuntimeError("Production startup requires shared RATELIMIT_STORAGE_URI storage (for example Redis).")
    if production:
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
        JWT_TOKEN_LOCATION=["headers", "cookies"],
        JWT_COOKIE_CSRF_PROTECT=True,
        JWT_COOKIE_SECURE=production,
        JWT_COOKIE_SAMESITE=os.getenv("JWT_COOKIE_SAMESITE", "Lax"),
        JWT_ACCESS_COOKIE_PATH="/api/",
        JWT_ACCESS_CSRF_COOKIE_PATH="/",
        RETURN_ACCESS_TOKEN=os.getenv("RETURN_ACCESS_TOKEN", "false" if production else "true").lower() in {"1", "true", "yes"},
        JSON_SORT_KEYS=False,
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        RATELIMIT_STORAGE_URI=rate_limit_storage,
        RATELIMIT_ENABLED=True,
        RATELIMIT_HEADERS_ENABLED=True,
        RATELIMIT_DEFAULT=["300 per hour"],
        OPENAI_API_KEY=os.getenv("OPENAI_API_KEY"),
        OPENAI_MODEL=os.getenv("OPENAI_MODEL", "gpt-5.6"),
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    jwt.init_app(app)
    limiter.init_app(app)
    migrate.init_app(app, db)
    trusted_proxy_hops = int(os.getenv("TRUSTED_PROXY_HOPS", "0"))
    if trusted_proxy_hops > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=trusted_proxy_hops, x_proto=trusted_proxy_hops, x_host=trusted_proxy_hops)
    CORS(
        app,
        resources={r"/api/*": {"origins": os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")}},
        supports_credentials=True,
    )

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

    @app.before_request
    def attach_request_context():
        g.request_started = perf_counter()
        incoming = request.headers.get("X-Request-ID", "")
        g.request_id = incoming if re.fullmatch(r"[A-Za-z0-9._-]{1,80}", incoming) else uuid.uuid4().hex

    @app.after_request
    def add_request_headers(response):
        request_id = getattr(g, "request_id", None)
        if request_id:
            response.headers["X-Request-ID"] = request_id
            elapsed_ms = round((perf_counter() - getattr(g, "request_started", perf_counter())) * 1000, 2)
            app.logger.info(
                "http_request request_id=%s method=%s path=%s status_code=%s duration_ms=%s",
                request_id, request.method, request.path, response.status_code, elapsed_ms,
            )
        return response

    from .routes import api
    app.register_blueprint(api, url_prefix="/api")

    @app.get("/api/health")
    def health():
        # Liveness: the process can answer requests.
        return jsonify({"status": "ok", "service": "claimflow-api"})

    @app.get("/api/ready")
    def ready():
        # Readiness: the relational database can answer a trivial query.
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify({"status": "ready", "database": "reachable"})
        except SQLAlchemyError:
            db.session.rollback()
            return jsonify({"status": "not_ready", "database": "unavailable"}), 503

    @app.errorhandler(RateLimitExceeded)
    def rate_limit_exceeded(_error):
        return jsonify({"error": {"code": "rate_limit_exceeded", "message": "Too many requests. Please retry after the rate-limit window."}}), 429

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"error": {"code": "not_found", "message": "The requested resource was not found."}}), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return jsonify({"error": {"code": "method_not_allowed", "message": "This method is not allowed for the requested resource."}}), 405

    return app
