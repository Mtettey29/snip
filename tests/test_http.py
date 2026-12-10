from datetime import UTC, datetime, timedelta

from app import create_app
from tests.memory_store import MemoryStore


class FixedAuth:
    def __init__(self, user_id, publishable_key=""):
        self._user_id = user_id
        self.publishable_key = publishable_key

    def user_id(self, flask_request):
        return self._user_id


def client(user="user_a", limit=30):
    store = MemoryStore()
    app = create_app(store=store, auth=FixedAuth(user), limit=limit)
    app.config["TESTING"] = True
    return app.test_client(), store


def test_create_list_and_existing_link():
    http, _store = client()
    created = http.post("/api/links", json={"url": "https://example.com/handbook", "code": "docs"})
    assert created.status_code == 201
    assert created.get_json()["existing"] is False
    assert created.get_json()["code"] == "docs"
    again = http.post("/api/links", json={"url": "https://example.com/handbook", "code": "other"})
    assert again.status_code == 200
    assert again.get_json()["existing"] is True
    assert again.get_json()["code"] == "docs"
    listing = http.get("/api/links")
    assert [item["code"] for item in listing.get_json()["links"]] == ["docs"]


def test_api_requires_a_session_and_stats_hide_other_accounts():
    signed_out, _store = client(user=None)
    denied = signed_out.post("/api/links", json={"url": "https://example.com"})
    assert denied.status_code == 401
    assert denied.get_json()["error"] == "Sign in to do that."

    store = MemoryStore()
    owner = create_app(store=store, auth=FixedAuth("user_a"), limit=30).test_client()
    stranger = create_app(store=store, auth=FixedAuth("user_b"), limit=30).test_client()
    owner.post("/api/links", json={"url": "https://example.com/handbook", "code": "docs"})
    assert owner.get("/docs/stats").status_code == 200
    hidden = stranger.get("/docs/stats")
    assert hidden.status_code == 404
    assert "url" not in hidden.get_json()


def test_redirect_counts_and_unknown_code_is_not_found():
    http, store = client()
    http.post("/api/links", json={"url": "https://example.com/handbook", "code": "docs"})
    response = http.get("/docs", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"] == "https://example.com/handbook"
    assert store.get_by_code("docs").clicks == 1
    since = datetime.now(UTC) - timedelta(minutes=1)
    assert len(store.clicks_since("user_a", since)) == 1
    missing = http.get("/missing")
    assert missing.status_code == 404
    assert b"Link not found." in missing.data
    assert len(store.clicks_since("user_a", since)) == 1


def test_taken_name_and_limit_use_the_page_words():
    http, _store = client(limit=1)
    http.post("/api/links", json={"url": "https://example.com/one", "code": "docs"})
    taken = http.post("/api/links", json={"url": "https://example.com/two", "code": "docs"})
    assert taken.status_code == 400
    assert taken.get_json()["error"].startswith("That short name is already taken.")
    limited = http.post("/api/links", json={"url": "https://example.com/two", "code": "other"})
    assert limited.status_code == 429
    assert "1 new links this hour" in limited.get_json()["error"]


def test_health_follows_the_store():
    http, store = client()
    assert http.get("/health").status_code == 200
    store.alive = False
    down = http.get("/health")
    assert down.status_code == 503
    assert down.get_json() == {"ok": False}


def test_neon_store_reuses_one_connection(monkeypatch):
    import psycopg
    from app.db.store import NeonStore

    selects = {"n": 0}
    opened = []

    class Conn:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

        def execute(self, sql, params=None):
            if sql == "SELECT 1":
                selects["n"] += 1
                if selects["n"] == 1:
                    raise psycopg.OperationalError("dropped")
            return self

        def fetchone(self):
            return (1,)

    def connect(dsn, **kwargs):
        opened.append(dsn)
        return Conn()

    monkeypatch.setattr("app.db.store.psycopg.connect", connect)
    store = NeonStore("postgres://example")
    assert store.ping() is True
    assert store.ping() is True
    assert opened == ["postgres://example", "postgres://example"]
    store._conn.closed = True
    assert store.ping() is True
    assert len(opened) == 3


def test_missing_database_is_a_clear_503_not_a_crash():
    from app.db.store import NeonStore

    app = create_app(store=NeonStore(""), auth=FixedAuth(None), limit=30)
    app.config["TESTING"] = True
    http = app.test_client()
    missing = http.get("/missing")
    assert missing.status_code == 503
    assert b"Snip is unavailable." in missing.data
    assert b"Snip can't reach the database." in missing.data
    assert b"DATABASE_URL" not in missing.data
    assert missing.headers["Retry-After"] == "30"
    assert http.get("/health").status_code == 503


def test_pages_for_a_signed_in_account():
    http, _store = client()
    create = http.get("/create").data.decode()
    assert "What do you want to create?" in create
    assert "Shorten a link" in create
    assert "Create a QR Code" in create
    assert 'href="/home"' in create
    assert 'href="/qr"' in create
    assert 'href="/create"' in create
    assert "page-title" in create
    home = http.get("/home").data.decode()
    assert "Shorten a link" in home
    assert "Create a QR Code" in home
    assert "What do you want to create?" not in home
    assert 'name="url"' in home
    dialog = home[home.index('id="create-link"'):]
    assert dialog.index("Paste a long link") < dialog.index("snip.example") < dialog.index(">Snip<")
    assert "Collapse sidebar" in home
    assert "Expand sidebar" in home
    assert "snip-sidebar" in home
    assert "collapsed" in home
    http.post("/home", data={"url": "https://example.com/handbook", "code": "docs"})
    links = http.get("/links")
    assert b"https://example.com/handbook" in links.data
    analytics = http.get("/analytics").data.decode()
    assert "Top link" in analytics
    assert "Clicks this week" in analytics
    assert 'class="mini-chart"' in analytics
    assert 'class="chart-tip"' in analytics
    assert " clicks</text>" in analytics
    assert "page-title" in analytics
    stats = http.get("/links/docs")
    assert b"https://example.com/handbook" in stats.data
    qr = http.get("/qr").data.decode()
    assert 'name="url"' in qr
    assert ">Create QR code</button>" in qr
    assert 'name="tag"' not in qr
    assert 'class="segno"' not in qr
    assert "http://localhost/docs" not in qr
    assert "Create a short link first." not in qr
    css = http.get("/static/app.css").data.decode()
    assert "--control: 36px" in css
    assert "height: var(--control)" in css
    empty, _store = client()
    bare = empty.get("/analytics").data.decode()
    assert "This account has no links." in bare
    bare_qr = empty.get("/qr").data.decode()
    assert 'name="url"' in bare_qr
    assert ">Create QR code</button>" in bare_qr
    assert 'class="segno"' not in bare_qr
    assert "Create a short link first." not in bare_qr
    assert "Clicks this week" not in bare
    assert 'class="chart"' not in bare
    outsider, _store = client(user=None)
    for path in ("/home", "/create", "/qr"):
        denied = outsider.get(path)
        assert denied.status_code == 302
        assert denied.headers["Location"].startswith("/sign-in?next=%2F")
    marketing = outsider.get("/")
    assert b"Long links, snipped." in marketing.data


def test_qr_encodes_any_url_for_this_account_only():
    from html import unescape

    import segno

    http, store = client()
    url = "https://example.com/not-a-short-link"
    made = http.post("/qr", data={"url": url})
    assert made.status_code == 302
    assert made.headers["Location"].startswith("/qr/")
    page = http.get(made.headers["Location"]).data.decode()
    assert segno.make(url).svg_inline(scale=4, light="#fff", border=0, omitsize=True) in page
    assert url in page
    assert store.rows == {}
    http.post("/qr", data={"url": "https://example.com/later"})
    later = http.get("/qr").data.decode()
    assert later.index("https://example.com/later") < later.index(url)
    bad = http.post("/qr", data={"url": "notaurl"})
    assert bad.status_code == 400
    shown = unescape(bad.data.decode())
    assert "That doesn't look like a valid URL. It should start with http:// or https://." in shown
    assert len(store.qrs) == 2

    shared = MemoryStore()
    owner = create_app(store=shared, auth=FixedAuth("user_a"), limit=30).test_client()
    stranger = create_app(store=shared, auth=FixedAuth("user_b"), limit=30).test_client()
    owner.post("/qr", data={"url": "https://example.com/secret"})
    hidden = stranger.get("/qr").data.decode()
    assert "https://example.com/secret" not in hidden
    assert 'class="segno"' not in hidden


def test_links_page_rows():
    http, _store = client()
    http.post("/home", data={"url": "https://example.com/handbook", "code": "docs"})
    http.post("/home", data={"url": "https://example.com/notes", "code": "notes"})
    page = http.get("/links").data.decode()
    assert ">Create link</a>" in page
    assert 'placeholder="Search links"' in page
    assert 'id="link-search"' in page
    notes_at = page.index(">localhost/notes")
    docs_at = page.index(">localhost/docs")
    assert notes_at < docs_at
    row = page[notes_at:docs_at]
    assert row.index('data-copy="http://localhost/notes"') < row.index("https://example.com/notes")
    assert row.index("https://example.com/notes") < row.index(" clicks")
    assert 'href="/links/notes"' in row
    assert "You've reached the end of your links." in page
    assert "This account has no links." not in page
    matched = http.get("/links?q=handbook").data.decode()
    assert "https://example.com/handbook" in matched
    assert "https://example.com/notes" not in matched
    blank, _store = client()
    empty = blank.get("/links").data.decode()
    assert "This account has no links." in empty
    assert "You've reached the end of your links." not in empty


def test_links_page_shows_qr_for_this_account_only():
    store = MemoryStore()
    owner = create_app(store=store, auth=FixedAuth("user_a"), limit=30).test_client()
    stranger = create_app(store=store, auth=FixedAuth("user_b"), limit=30).test_client()
    owner.post("/home", data={"url": "https://example.com/handbook", "code": "docs"})
    owner.post("/qr", data={"url": "https://example.com/poster"})
    page = owner.get("/links").data.decode()
    assert page.count('class="card link-card"') == 2
    assert page.index("https://example.com/poster") < page.index("http://localhost/docs")
    qr = _article(page, "https://example.com/poster")
    link = _article(page, "http://localhost/docs")
    assert ">QR</span>" in qr
    assert "clicks" not in qr
    assert "View stats" not in qr
    assert "data-copy" not in qr
    assert " clicks" in link
    assert 'href="/links/docs"' in link
    assert 'data-copy="http://localhost/docs"' in link
    hidden = stranger.get("/links").data.decode()
    assert "https://example.com/poster" not in hidden
    assert "http://localhost/docs" not in hidden
    assert list(store.rows) == ["docs"]
    assert [row["url"] for row in store.qrs] == ["https://example.com/poster"]
    matched = owner.get("/links?q=poster").data.decode()
    assert "https://example.com/poster" in matched
    assert "handbook" not in matched


def _article(page, needle):
    start = page.rindex("<article", 0, page.index(needle))
    return page[start:page.index("</article>", start)]


def test_paste_waits_for_sign_in_and_clerk_can_mount():
    app = create_app(
        store=MemoryStore(),
        auth=FixedAuth(None, publishable_key="pk_test_example"),
        limit=30,
    )
    app.config["TESTING"] = True
    http = app.test_client()
    marketing = http.get("/")
    assert b"Paste a long link and get a short one to share." in marketing.data
    assert b"save the short one" not in marketing.data
    pasted = http.get("/home?url=https://example.com/article")
    assert pasted.status_code == 302
    assert pasted.headers["Location"].startswith("/sign-in?next=")
    sign_in = http.get("/sign-in").data.decode()
    sign_up = http.get("/sign-up").data.decode()
    sign_out = http.get("/sign-out").data.decode()
    assert "Sign in to create the short link." not in sign_in
    assert "Sign up to create the short link." not in sign_up
    assert "Sign in, then create your short link." not in sign_in
    assert "Sign up, then create your short link." not in sign_up
    assert "links you snip" not in sign_in
    assert "links you snip" not in sign_up
    for page in (sign_in, sign_up, sign_out):
        assert "new window.Clerk" not in page
        assert "@clerk/ui@1.47.2/dist/ui.browser.js" in page
        assert "@clerk/clerk-js@6.50.1/" in page
        assert page.index("__clerk_publishable_key") < page.index("clerk.browser.js")
        assert "pk_test_example" in page
    assert "mountSignIn" in sign_in
    assert "clerkUICtor" in sign_in
    assert 'const page = "#111111"' in sign_in
    assert "colorBackground: page" in sign_in
    assert "colorInputBackground: paper" in sign_in
    assert "colorInputText: ink" in sign_in
    assert "colorPrimary: green" in sign_in
    assert "mountSignUp" in sign_up
    assert "colorBackground: page" in sign_up
