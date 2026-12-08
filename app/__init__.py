import os
import time
from pathlib import Path

import psycopg
from flask import Flask, jsonify, render_template, request, send_from_directory

from app.api.routes import bp as api_bp
from app.auth.clerk import from_env
from app.db.store import NeonStore, StoreError
from app.web.routes import bp as web_bp

ROOT = Path(__file__).resolve().parent.parent


def create_app(store=None, auth=None, limit=None):
    app = Flask(
        __name__,
        template_folder="web/templates",
        static_folder="web/static",
    )
    app.config["STORE"] = store if store is not None else NeonStore(os.environ.get("DATABASE_URL", ""))
    app.config["AUTH"] = auth if auth is not None else from_env()
    if limit is None:
        limit = os.environ.get("NEW_LINK_LIMIT", "30")
    app.config["LINK_LIMIT"] = int(limit)
    app.config["SITE_LINKS"] = {
        "github": os.environ.get("SNIP_GITHUB_URL", "https://github.com"),
        "docs": os.environ.get("SNIP_DOCS_URL", "https://github.com"),
        "licence": os.environ.get("SNIP_LICENCE_URL", "https://github.com"),
        "issues": os.environ.get("SNIP_ISSUES_URL", "https://github.com"),
    }
    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp)

    @app.context_processor
    def _public():
        return {
            "site_links": app.config["SITE_LINKS"],
            "has_license": (ROOT / "LICENSE").is_file(),
            "display_host": os.environ.get("SNIP_DISPLAY_HOST", "snip.example"),
        }

    @app.before_request
    def _started():
        request.environ["snip_start"] = time.perf_counter()

    @app.after_request
    def _logged(response):
        started = request.environ.get("snip_start", time.perf_counter())
        duration_ms = (time.perf_counter() - started) * 1000
        app.logger.info(
            "%s %s %s %.1fms",
            request.method,
            request.path,
            response.status_code,
            duration_ms,
        )
        return response

    @app.get("/brand/<path:name>")
    def brand(name):
        return send_from_directory(ROOT / "assets", name)

    @app.errorhandler(404)
    def missing(_err):
        if request.path.startswith("/api"):
            return jsonify({"error": "That link was not found. Check the code and try again."}), 404
        from app.web.routes import not_found_body

        return render_template("not_found.html", **not_found_body()), 404

    @app.errorhandler(500)
    def crashed(_err):
        return render_template("error.html", retry=_retry("/")), 500

    @app.get("/preview/server-error")
    def preview_server_error():
        return render_template("error.html", retry=_retry("/")), 500

    @app.get("/preview/unavailable")
    def preview_unavailable():
        return render_template("unavailable.html", retry=_retry("/home")), 503, {"Retry-After": "30"}

    @app.get("/preview/not-found")
    def preview_not_found():
        tried = request.host + request.path
        return render_template("not_found.html", signed_in=False, tried=tried, nav=""), 404

    @app.get("/preview/not-found-app")
    def preview_not_found_app():
        tried = request.host + request.path
        return render_template("not_found.html", signed_in=True, tried=tried, nav=""), 404

    @app.get("/preview/delete-confirm")
    def preview_delete_confirm():
        return render_template(
            "settings.html",
            nav="settings",
            clerk_key="",
            open_delete=True,
            confirm="",
        )

    @app.errorhandler(StoreError)
    @app.errorhandler(psycopg.OperationalError)
    def unavailable(err):
        app.logger.warning("store unavailable: %s", err)
        headers = {"Retry-After": "30"}
        if request.path.startswith("/api") or request.path == "/health":
            body = jsonify({"ok": False, "error": "Snip can't reach the database."})
            return body, 503, headers
        return render_template("unavailable.html", retry=_retry("/home")), 503, headers

    return app


def _retry(after_post):
    if request.method != "GET":
        return after_post
    return request.full_path.removesuffix("?")
