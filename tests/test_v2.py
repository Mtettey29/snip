from datetime import UTC, datetime, timedelta

from app import create_app
from app.db.row import Link
from app.db.store import _SCHEMA, StoreError
from app.links.service import RESERVED
from app.web.routes import bucket_clicks
from tests.memory_store import MemoryStore
from tests.test_http import FixedAuth, client


def test_theme_shell_and_locked_pages():
    http, _store = client()
    home = http.get("/home").data.decode()
    assert "snip-theme" in home
    assert "theme.js" in home
    assert 'href="/qr"' in home
    assert 'href="/settings"' in home
    assert 'href="/sign-out"' in home
    assert 'aria-current="page"' in home
    assert home.count('id="nav-drawer"') == 1
    assert 'aria-label="Menu"' in home
    assert 'aria-labelledby="create-link-title"' in home
    assert 'aria-label="Close"' in home
    css = http.get("/static/app.css").data.decode()
    assert '[data-theme="dark"]' in css
    assert "prefers-color-scheme" in css
    assert "--short-link" in css
    signed_out, _store = client(user=None)
    sign_in = signed_out.get("/sign-in").data.decode()
    assert 'data-theme="dark"' in sign_in
    assert "data-locked" in sign_in
    landing = signed_out.get("/").data.decode()
    opening = landing.split("<head", 1)[0]
    assert "data-locked" not in opening
    assert 'data-theme="dark"' not in opening
    for line in (
        "Long links, snipped.",
        "Shorten a long link",
        "Snip it",
        "Short links, QR codes and click counts",
        "Short links you can name",
        "A QR code for any address",
        "See every click",
        "How it works",
        "Paste your link",
        "Share it and watch the clicks",
        "Open source, and",
        "yours to run.",
        "Questions,",
        "answered",
        "Make your first short link",
        "What is Snip?",
        "Do I need an account?",
        "Can I choose the short name?",
        "Can I run Snip myself?",
        "© 2026 Wɔte Digital",
    ):
        assert line in landing
    for gone in (
        "Get your link for free",
        "What you can count on",
        "Keep every link in one list",
        "Frequently asked questions",
        "See what is getting clicked",
    ):
        assert gone not in landing
    assert 'action="/home"' in landing
    assert 'method="get"' in landing
    assert 'data-tab="qr"' in landing
    assert signed_out.get("/", headers={"Cookie": "x=1"}).status_code == 200
    signed_in, _store = client()
    assert signed_in.get("/").status_code == 302


def test_recent_links_and_home_errors():
    http, _store = client()
    bare = http.get("/home").data.decode()
    assert "Recent links" not in bare
    for name in ("a-one", "b-two", "c-three", "d-four"):
        http.post("/home", data={"url": f"https://example.com/{name}", "code": name})
    page = http.get("/home").data.decode()
    assert page.count('class="recent-row"') == 3
    assert "Total links" in page
    assert "Clicks, last 7 days" in page
    assert page.index("http://localhost/d-four") < page.index("http://localhost/c-three")
    assert "http://localhost/a-one" not in page
    taken = http.post("/home", data={"url": "https://example.com/new", "code": "b-two"})
    assert 'class="name-field bad"' in taken.data.decode()
    bad = http.post("/home", data={"url": "notaurl", "code": "hey"})
    assert bad.status_code == 400
    body = bad.data.decode()
    assert 'class="url bad"' in body
    assert 'value="notaurl"' in body
    assert 'value="hey"' in body
    assert 'data-copy=' in http.post(
        "/home", data={"url": "https://example.com/fresh", "code": "fresh"}
    ).data.decode()
    assert 'data-toast="Copied"' in page
    limited, _store = client(limit=1)
    limited.post("/home", data={"url": "https://example.com/one", "code": "one"})
    again = limited.post("/home", data={"url": "https://example.com/two", "code": "two"})
    assert again.status_code == 429


def test_links_filters():
    http, store = client()
    old = datetime.now(UTC) - timedelta(days=10)
    new = datetime.now(UTC) - timedelta(days=1)
    store.rows["old"] = Link("old", "https://example.com/old", "user_a", old, 0)
    store.rows["new"] = Link("new", "https://example.com/new", "user_a", new, 0)
    store.qrs.append({"id": 1, "owner_id": "user_a", "url": "https://example.com/poster", "created_at": new})
    week = http.get("/links?range=7").data.decode()
    assert "https://example.com/new" in week
    assert "https://example.com/old" not in week
    only_qr = http.get("/links?type=qr").data.decode()
    assert "https://example.com/poster" in only_qr
    assert "https://example.com/new" not in only_qr
    only_links = http.get("/links?type=links").data.decode()
    assert "https://example.com/new" in only_links
    assert "https://example.com/poster" not in only_links
    blank, _store = client()
    empty = blank.get("/links").data.decode()
    assert "This account has no links." in empty
    assert "No matching links." not in empty
    missed = http.get("/links?q=missing").data.decode()
    assert "No matching links." in missed
    listed = http.get("/links").data.decode()
    assert 'aria-label="Created date"' in listed
    assert "Created date" in listed
    assert 'aria-label="Filter"' in listed


def test_link_details_chart_and_downloads():
    http, store = client()
    http.post("/home", data={"url": "https://example.com/handbook", "code": "docs"})
    before = len(store.events)
    page = http.get("/links/docs")
    assert page.status_code == 200
    assert b"http://localhost/docs" in page.data
    assert len(store.events) == before
    png = http.get("/links/docs/qr.png")
    assert png.status_code == 200
    assert png.mimetype == "image/png"
    assert png.data[:8] == b"\x89PNG\r\n\x1a\n"
    svg = http.get("/links/docs/qr.svg")
    assert svg.mimetype == "image/svg+xml"
    other = create_app(store=store, auth=FixedAuth("user_b"), limit=30).test_client()
    assert other.get("/links/docs").status_code == 404
    assert other.get("/links/docs/qr.png").status_code == 404
    assert http.get("/links/missing").status_code == 404
    signed_out, _store = client(user=None)
    assert signed_out.get("/links/docs").status_code == 302
    now = datetime(2026, 12, 7, 15, tzinfo=UTC)
    late = datetime(2026, 12, 7, 23, 59, tzinfo=UTC)
    dots, _points = bucket_clicks([late], now)
    assert len(dots) == 7
    assert dots[-1]["n"] == 1
    assert dots[0]["n"] == 0


def test_edit_and_delete_link():
    http, store = client()
    http.post("/home", data={"url": "https://example.com/old", "code": "docs"})
    store.add_click("docs", datetime.now(UTC))
    created = store.get_by_code("docs").created_at
    clicks = store.get_by_code("docs").clicks
    saved = http.post("/links/docs/edit", data={"url": "https://example.com/new"})
    assert saved.status_code == 302
    assert saved.headers["Location"].endswith("/links/docs")
    row = store.get_by_code("docs")
    assert row.url == "https://example.com/new"
    assert row.created_at == created
    assert row.clicks == clicks
    opened = http.get("/docs", follow_redirects=False)
    assert opened.status_code == 302
    assert opened.headers["Location"] == "https://example.com/new"
    taken = http.post("/home", data={"url": "https://example.com/other", "code": "other"})
    assert taken.status_code == 200
    clash = http.post("/links/docs/edit", data={"url": "https://example.com/other"})
    assert clash.status_code == 400
    assert b"You already have a short link for that address." in clash.data
    empty = http.post("/links/docs/edit", data={"url": ""})
    assert empty.status_code == 400
    assert b"Enter a URL." in empty.data
    stranger = create_app(store=store, auth=FixedAuth("user_b"), limit=30).test_client()
    assert stranger.post("/links/docs/edit", data={"url": "https://example.com/nope"}).status_code == 404
    assert store.get_by_code("docs").url == "https://example.com/new"
    foreign = http.post(
        "/links/docs/delete",
        headers={"Origin": "https://evil.example"},
    )
    assert foreign.status_code == 403
    assert store.get_by_code("docs") is not None
    signed_out, _store = client(user=None)
    assert signed_out.post("/links/docs/delete").status_code == 302
    gone = http.post("/links/docs/delete")
    assert gone.status_code == 302
    assert gone.headers["Location"].endswith("/links")
    assert store.get_by_code("docs") is None
    assert all(code != "docs" for code, _at in store.events)
    assert http.get("/docs").status_code == 404


def test_qr_pages_preview_and_delete():
    assert any("ADD COLUMN IF NOT EXISTS id" in sql for sql in _SCHEMA)
    http, store = client()
    made = http.post("/qr", data={"url": "https://example.com/poster"})
    assert made.status_code == 302
    qr_id = store.qrs[0]["id"]
    page = http.get(f"/qr/{qr_id}")
    assert page.status_code == 200
    assert b"https://example.com/poster" in page.data
    png = http.get(f"/qr/{qr_id}/code.png")
    assert png.mimetype == "image/png"
    assert png.data[:8] == b"\x89PNG\r\n\x1a\n"
    preview = http.get("/qr/preview.svg?url=https://example.com/preview")
    assert preview.status_code == 200
    assert b"<svg" in preview.data
    assert store.list_qr("user_a")[0]["url"] == "https://example.com/poster"
    assert http.get("/qr/preview.svg?url=notaurl").status_code == 400
    preview_png = http.get("/qr/preview.png?url=https://example.com/preview")
    assert preview_png.status_code == 200
    assert preview_png.mimetype == "image/png"
    assert preview_png.data[:8] == b"\x89PNG\r\n\x1a\n"
    bad = http.post("/qr", data={"url": "notaurl"})
    assert bad.status_code == 400
    assert len(store.qrs) == 1
    empty, _store = client()
    assert "This account has no QR codes." in empty.get("/qr").data.decode()
    assert "No matching QR codes." in http.get("/qr?q=nope").data.decode()
    old = datetime.now(UTC) - timedelta(days=40)
    fresh = datetime.now(UTC) - timedelta(days=1)
    store.qrs.append({"id": 8, "owner_id": "user_a", "url": "https://example.com/old-qr", "created_at": old})
    store.qrs.append({"id": 9, "owner_id": "user_a", "url": "https://example.com/new-qr", "created_at": fresh})
    listed = http.get("/qr").data.decode()
    assert 'aria-label="Created date"' in listed
    assert "Created date" in listed
    assert 'aria-label="Delete QR code"' in listed
    assert 'data-action="/qr/9/delete"' in listed
    week = http.get("/qr?range=7").data.decode()
    assert "https://example.com/new-qr" in week
    assert "https://example.com/old-qr" not in week
    removed = http.post("/qr/9/delete")
    assert removed.status_code == 302
    assert http.post("/qr/8/delete").status_code == 302
    assert all(row["id"] != 9 for row in store.list_qr("user_a"))
    http.post("/home", data={"url": "https://example.com/keep", "code": "keep"})
    stranger = create_app(store=store, auth=FixedAuth("user_b"), limit=30).test_client()
    assert stranger.get(f"/qr/{qr_id}").status_code == 404
    assert stranger.post(f"/qr/{qr_id}/delete").status_code == 404
    listed = http.get("/links").data.decode()
    assert f'href="/qr/{qr_id}"' in listed
    deleted = http.post(f"/qr/{qr_id}/delete")
    assert deleted.status_code == 302
    assert store.list_qr("user_a") == []
    assert store.get_by_code("keep") is not None
    assert f'href="/qr/{qr_id}"' not in http.get("/links").data.decode()
    signed_out, _store = client(user=None)
    assert signed_out.get("/qr/preview.svg?url=https://example.com").status_code == 302


def test_analytics_settings_account_and_errors():
    http, store = client()
    bare = http.get("/analytics").data.decode()
    assert "This account has no links." in bare
    assert "Clicks show up here once a short link is opened." in bare
    assert "7 days" in bare
    assert "30 days" in bare
    assert 'class="chart"' not in bare
    assert "Busiest days" not in bare
    http.post("/home", data={"url": "https://example.com/a", "code": "alpha"})
    http.post("/home", data={"url": "https://example.com/b", "code": "beta"})
    http.get("/alpha")
    http.get("/alpha")
    page = http.get("/analytics").data.decode()
    assert "Busiest days" in page
    assert "Top links" in page
    top = page[page.index("Top links"):page.index("Clicks by link")]
    assert "alpha" in top
    assert "beta" not in top
    quiet = client()[0].get("/analytics").data.decode()
    assert "Top links" not in quiet
    settings = http.get("/settings")
    assert settings.status_code == 200
    assert b"Color scheme" in settings.data
    assert b"Delete account" in settings.data
    signed_out, _store = client(user=None)
    denied = signed_out.get("/settings")
    assert denied.status_code == 302
    assert "next=%2Fsettings" in denied.headers["Location"]
    assert "settings" in RESERVED
    reserved = http.post("/home", data={"url": "https://example.com/s", "code": "settings"})
    assert reserved.status_code == 400
    assert b"reserved" in reserved.data
    http.post("/qr", data={"url": "https://example.com/code"})
    assert http.post("/settings/delete-account", data={"confirm": "delete"}).status_code == 400
    assert store.get_by_code("alpha") is not None
    foreign = http.post(
        "/settings/delete-account",
        data={"confirm": "DELETE"},
        headers={"Origin": "https://evil.example"},
    )
    assert foreign.status_code == 403
    assert store.get_by_code("alpha") is not None
    gone = http.post("/settings/delete-account", data={"confirm": "DELETE"})
    assert gone.status_code == 200
    assert store.rows == {}
    assert store.qrs == []
    assert store.events == []
    assert "static" in _SCHEMA or "settings" in RESERVED


def test_delete_account_leaves_the_other_user():
    store = MemoryStore()
    owner = create_app(store=store, auth=FixedAuth("user_a"), limit=30).test_client()
    other = create_app(store=store, auth=FixedAuth("user_b"), limit=30).test_client()
    owner.post("/home", data={"url": "https://example.com/a", "code": "alpha"})
    other.post("/home", data={"url": "https://example.com/b", "code": "beta"})
    owner.post("/qr", data={"url": "https://example.com/qr"})
    owner.post("/settings/delete-account", data={"confirm": "DELETE"})
    assert store.get_by_code("alpha") is None
    assert store.get_by_code("beta") is not None
    assert [row["url"] for row in store.qrs] == []


def test_sign_out_and_error_pages():
    app = create_app(
        store=MemoryStore(),
        auth=FixedAuth("user_a", publishable_key="pk_test_example"),
        limit=30,
    )
    app.config["TESTING"] = True
    page = app.test_client().get("/sign-out").data.decode()
    assert "Signing you out…" in page
    assert "Snip is closing your session." in page
    assert "You're signed out." in page
    assert "Your session is closed. Come back any time." in page
    assert "Clerk.signOut()" in page
    assert "topbar" not in page
    assert 'id="out-done" hidden' in page
    http, _store = client()
    plain = create_app(store=MemoryStore(), auth=FixedAuth(None), limit=30)
    plain.config["TESTING"] = True
    bare = plain.test_client().get("/sign-out").data.decode()
    assert 'id="out-done" hidden' not in bare
    assert "You're signed out." in bare
    missing = http.get("/nope123")
    assert missing.status_code == 404
    body = missing.data.decode()
    assert "Link not found." in body
    assert "That link was not found. Check the code and try again." in body
    assert "localhost/nope123" in body
    assert "Go home" in body
    assert 'class="snip" href="/"' in body
    assert "View your links" in body
    assert 'id="snip-bar"' in body
    outsider, _store = client(user=None)
    public = outsider.get("/does/not/exist")
    assert public.status_code == 404
    text = public.data.decode()
    assert "Create a link" in text
    assert "localhost/does/not/exist" in text
    assert "View your links" not in text
    assert ">Shorten<" in text
    assert ">Sign up<" in text
    nasty = outsider.get("/nope<script>")
    assert b"nope<script>" not in nasty.data
    assert b"nope&lt;script" in nasty.data or b"nope%3Cscript" in nasty.data


def test_store_and_server_errors(monkeypatch):
    http, store = client()

    def boom(*_args, **_kwargs):
        raise StoreError("DATABASE_URL is not set.")

    monkeypatch.setattr(store, "list_by_owner", boom)
    down = http.get("/links")
    assert down.status_code == 503
    assert b"Snip is unavailable." in down.data
    assert b"Snip can't reach the database." in down.data
    assert b"DATABASE_URL" not in down.data
    assert down.headers["Retry-After"] == "30"
    preview = http.get("/preview/unavailable")
    assert preview.status_code == 503
    assert preview.headers["Retry-After"] == "30"
    assert b"Snip can't reach the database." in preview.data

    import psycopg

    def dropped(*_args, **_kwargs):
        raise psycopg.OperationalError("down")

    monkeypatch.setattr(store, "list_by_owner", dropped)
    again = http.get("/analytics")
    assert again.status_code == 503

    app = create_app(store=MemoryStore(), auth=FixedAuth("user_a"), limit=30)
    app.config["TESTING"] = True
    app.config["PROPAGATE_EXCEPTIONS"] = False

    @app.get("/boom")
    def boom_route():
        raise RuntimeError("traceback-marker-xyz")

    crashed = app.test_client().get("/boom")
    assert crashed.status_code == 500
    assert b"Something went wrong." in crashed.data
    assert b"traceback-marker-xyz" not in crashed.data


def test_not_found_previews_skip_auth_and_show_the_request_host():
    class BoomAuth:
        publishable_key = ""

        def user_id(self, _request):
            raise RuntimeError("auth down")

    app = create_app(store=MemoryStore(), auth=BoomAuth(), limit=30)
    app.config["TESTING"] = True
    app.config["PROPAGATE_EXCEPTIONS"] = False
    http = app.test_client()
    public = http.get("/preview/not-found")
    assert public.status_code == 404
    page = public.data.decode()
    assert "Create a link" in page
    assert 'class="btn outline" href="/home"' in page
    assert "localhost/preview/not-found" in page
    assert "snip.app" not in page
    assert 'id="snip-bar"' not in page
    signed = http.get("/preview/not-found-app")
    assert signed.status_code == 404
    shell = signed.data.decode()
    assert 'id="snip-bar"' in shell
    assert "View your links" in shell
    assert 'class="btn outline" href="/links"' in shell
    assert "localhost/preview/not-found-app" in shell
    assert "snip.app" not in shell
    assert "Create a link" not in shell


def test_qr_list_preview_skips_auth():
    class BoomAuth:
        publishable_key = "pk_live_secret"

        def user_id(self, _request):
            raise RuntimeError("auth down")

    app = create_app(store=MemoryStore(), auth=BoomAuth(), limit=30)
    app.config["TESTING"] = True
    app.config["PROPAGATE_EXCEPTIONS"] = False
    page = app.test_client().get("/preview/qr")
    assert page.status_code == 200
    text = page.data.decode()
    assert "QR Codes" in text
    assert "https://example.org/events/devops-meetup-december" in text
    assert "https://example.com/handbook" in text
    assert "You've reached the end of your QR codes." in text
    assert "4 QR codes" in text
    assert "snip.app" not in text
    assert "pk_live_secret" not in text
    assert "Ama Mensah" not in text


def test_delete_confirm_preview_opens_without_clerk():
    class BoomAuth:
        publishable_key = "pk_live_secret"

        def user_id(self, _request):
            raise RuntimeError("auth down")

    app = create_app(store=MemoryStore(), auth=BoomAuth(), limit=30)
    app.config["TESTING"] = True
    app.config["PROPAGATE_EXCEPTIONS"] = False
    page = app.test_client().get("/preview/delete-confirm")
    assert page.status_code == 200
    text = page.data.decode()
    assert 'id="delete-account"' in text
    assert "data-show" in text
    assert "Delete your account?" in text
    assert "Type DELETE to confirm" in text
    assert "Every short link. Anyone who opens one will see Link not found." in text
    assert 'id="confirm-delete-btn" type="submit" disabled' in text
    assert "pk_live_secret" not in text
    assert "Ama Mensah" not in text
    assert "clerk" not in text.lower()


def test_404_still_renders_when_auth_raises():
    class BoomAuth:
        publishable_key = ""

        def user_id(self, _request):
            raise RuntimeError("auth down")

    app = create_app(store=MemoryStore(), auth=BoomAuth(), limit=30)
    app.config["TESTING"] = True
    app.config["PROPAGATE_EXCEPTIONS"] = False
    missing = app.test_client().get("/no-such")
    assert missing.status_code == 404
    assert b"Link not found." in missing.data


def test_schema_mentions_the_qr_id():
    assert any("BIGSERIAL PRIMARY KEY" in sql for sql in _SCHEMA)


def test_delete_confirm_opens_from_the_list_pages():
    http, store = client()
    http.post("/home", data={"url": "https://example.com/talk", "code": "talk"})
    http.post("/qr", data={"url": "https://example.com/poster"})
    qr_id = store.qrs[0]["id"]
    links = http.get("/links?delete=talk").data.decode()
    assert 'id="delete-link"' in links
    assert 'action="/links/talk/delete"' in links
    assert 'id="delete-link"' not in http.get("/links").data.decode()
    codes = http.get(f"/qr?delete={qr_id}").data.decode()
    assert 'id="qr-delete-now"' in codes
    assert f'action="/qr/{qr_id}/delete"' in codes
    assert 'id="qr-delete-now"' not in http.get("/qr?delete=999").data.decode()


def test_bare_preview_drops_the_quiet_zone():
    http, _store = client()
    full = http.get("/qr/preview.svg?url=https://example.com/a").data
    bare = http.get("/qr/preview.svg?url=https://example.com/a&bare=1").data
    assert b"<svg" in bare
    assert b'width="' in full
    assert b'width="' not in bare.split(b">", 1)[0]

