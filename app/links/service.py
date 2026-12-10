import re
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from app.db.row import Link
from app.db.store import DuplicateUrl

RESERVED = frozenset(
    {
        "health",
        "sign-in",
        "sign-up",
        "sign-out",
        "home",
        "links",
        "analytics",
        "api",
        "create",
        "settings",
        "static",
        "brand",
    }
)
_CODE = re.compile(r"^[A-Za-z0-9-]{3,32}$")
_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_TAKEN = "That short name is already taken. Choose another name, or clear the field."
_BAD_CHAR = "That short code has a character Snip can't use. Use letters, digits, and hyphens."
_BAD_LENGTH = "That short code must be 3 to 32 characters. Change the length, or clear the field."
_RESERVED = "That short code is reserved. Choose another name, or clear the field."
_BAD_URL = "That doesn't look like a valid URL. It should start with http:// or https://."
_EMPTY_URL = "Enter a URL. It should start with http:// or https://."
_LONG_URL = "That URL is longer than 2048 characters. Shorten it and try again."
_OWN_HOST = "That URL points at Snip. Paste a different address."
_SAME_URL = (
    "You already have a short link for that address. Use that one, or choose a different address."
)


class LinkError(Exception):
    def __init__(self, status: int, message: str, field: str = "url"):
        super().__init__(message)
        self.status = status
        self.message = message
        self.field = field


def create_link(store, owner_id, url, code, *, now, limit, site_host):
    url = "" if url is None else str(url).strip()
    code = "" if code is None else str(code).strip()
    if url:
        existing = store.get_by_owner_and_url(owner_id, url)
        if existing is not None:
            return existing, True
    _validate_url(url, site_host)
    if code:
        _validate_code(code)
        if store.get_by_code(code) is not None:
            raise LinkError(400, _TAKEN, "code")
        chosen = code
    else:
        chosen = _generate(store)
    window_start = now - timedelta(hours=1)
    if store.count_created_since(owner_id, window_start) >= limit:
        message = f"This account has reached {limit} new links this hour. Wait, then try again."
        raise LinkError(429, message, "")
    link = Link(code=chosen, url=url, owner_id=owner_id, created_at=now, clicks=0)
    store.insert(link)
    return link, False


def redirect(store, code, *, now=None):
    row = store.get_by_code(code)
    if row is None:
        return None
    url = store.increment_clicks(code).url
    store.add_click(code, datetime.now(UTC) if now is None else now)
    return url


def stats(store, owner_id, code):
    row = store.get_by_code(code)
    if row is None or row.owner_id != owner_id:
        return None
    return row


def list_links(store, owner_id):
    return store.list_by_owner(owner_id)


def clean_qr_url(url):
    url = "" if url is None else str(url).strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise LinkError(400, _BAD_URL)
    if len(url) > 2048:
        raise LinkError(400, _LONG_URL)
    return url


def create_qr(store, owner_id, url, *, now):
    return store.insert_qr(owner_id, clean_qr_url(url), now)


def update_link_url(store, owner_id, code, url, *, site_host):
    row = stats(store, owner_id, code)
    if row is None:
        return None
    url = "" if url is None else str(url).strip()
    _validate_url(url, site_host)
    if url == row.url:
        return row
    if store.get_by_owner_and_url(owner_id, url) is not None:
        raise LinkError(400, _SAME_URL)
    try:
        return store.update_url(owner_id, code, url)
    except DuplicateUrl:
        raise LinkError(400, _SAME_URL) from None


def delete_link(store, owner_id, code):
    if stats(store, owner_id, code) is None:
        return False
    return store.delete_link(owner_id, code)


def delete_account(store, owner_id):
    store.delete_owner_data(owner_id)


def public_link(link, origin, existing=None):
    moment = link.created_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = {
        "code": link.code,
        "url": link.url,
        "short_url": origin.rstrip("/") + "/" + link.code,
        "created_at": moment,
        "clicks": link.clicks,
    }
    if existing is not None:
        body["existing"] = existing
    return body


def _validate_url(url, site_host):
    if not url:
        raise LinkError(400, _EMPTY_URL)
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise LinkError(400, _BAD_URL)
    if len(url) > 2048:
        raise LinkError(400, _LONG_URL)
    site_name = site_host.split(":")[0].lower()
    if parsed.hostname.lower() == site_name:
        raise LinkError(400, _OWN_HOST)


def _validate_code(code):
    if not _CODE.fullmatch(code):
        if len(code) < 3 or len(code) > 32:
            raise LinkError(400, _BAD_LENGTH, "code")
        raise LinkError(400, _BAD_CHAR, "code")
    if code in RESERVED:
        raise LinkError(400, _RESERVED, "code")


def _generate(store):
    for _ in range(32):
        candidate = _random_code()
        if candidate in RESERVED or store.get_by_code(candidate) is not None:
            continue
        return candidate
    raise LinkError(500, "Snip could not pick a short code. Try again.")


def _random_code():
    return "".join(secrets.choice(_ALPHABET) for _ in range(7))
