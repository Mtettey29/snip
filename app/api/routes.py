from datetime import UTC, datetime

from flask import Blueprint, current_app, jsonify, request

from app.auth.clerk import current_user_id
from app.links.service import LinkError, create_link, list_links, public_link, stats

bp = Blueprint("api", __name__)
_NOT_FOUND = "That link was not found. Check the code and try again."
_SIGN_IN = "Sign in to do that."


@bp.get("/health")
def health():
    ok = current_app.config["STORE"].ping()
    return jsonify({"ok": ok}), 200 if ok else 503


@bp.post("/api/links")
def create():
    owner = current_user_id()
    if not owner:
        return jsonify({"error": _SIGN_IN}), 401
    payload = request.get_json(silent=True) or {}
    try:
        link, existing = create_link(
            current_app.config["STORE"],
            owner,
            payload.get("url"),
            payload.get("code"),
            now=datetime.now(UTC),
            limit=current_app.config["LINK_LIMIT"],
            site_host=request.host,
        )
    except LinkError as err:
        return jsonify({"error": err.message}), err.status
    return jsonify(public_link(link, request.host_url, existing)), 200 if existing else 201


@bp.get("/api/links")
def index():
    owner = current_user_id()
    if not owner:
        return jsonify({"error": _SIGN_IN}), 401
    links = list_links(current_app.config["STORE"], owner)
    return jsonify({"links": [public_link(link, request.host_url) for link in links]})


@bp.get("/<code>/stats")
def one(code):
    owner = current_user_id()
    row = stats(current_app.config["STORE"], owner, code) if owner else None
    if row is None:
        return jsonify({"error": _NOT_FOUND}), 404
    return jsonify(public_link(row, request.host_url))
