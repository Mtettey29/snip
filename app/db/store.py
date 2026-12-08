import threading

import psycopg

from app.db.row import Link


class StoreError(Exception):
    pass


class DuplicateUrl(Exception):
    """The account already has a link for this exact address. Not an outage."""

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS links (
        code TEXT PRIMARY KEY,
        url TEXT NOT NULL,
        owner_id TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL,
        clicks INTEGER NOT NULL,
        UNIQUE (owner_id, url)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS clicks (
        code TEXT NOT NULL,
        clicked_at TIMESTAMPTZ NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS qr_codes (
        owner_id TEXT NOT NULL,
        url TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL
    )
    """,
    """
    ALTER TABLE qr_codes ADD COLUMN IF NOT EXISTS id BIGSERIAL PRIMARY KEY
    """,
)


class NeonStore:
    def __init__(self, dsn: str):
        self.dsn = dsn
        self._ready = False
        self._conn = None
        self._lock = threading.Lock()

    def _connect(self):
        if not self.dsn:
            raise StoreError("DATABASE_URL is not set.")
        # shortcut: one connection per process, reconnect when closed. Upgrade for multiple workers.
        if self._conn is not None and not self._conn.closed:
            return self._conn
        try:
            conn = psycopg.connect(self.dsn, autocommit=True)
        except psycopg.Error as err:
            raise StoreError("Snip can't reach the database.") from err
        if not self._ready:
            for statement in _SCHEMA:
                conn.execute(statement)
            self._ready = True
        self._conn = conn
        return conn

    def _execute(self, sql, params=(), fetch=None):
        with self._lock:
            for attempt in (1, 2):
                try:
                    cur = self._connect().execute(sql, params)
                except psycopg.OperationalError:
                    failed = self._conn
                    self._conn = None
                    if failed is not None:
                        failed.close()
                    if attempt == 2:
                        raise
                    continue
                if fetch == "one":
                    return cur.fetchone()
                if fetch == "all":
                    return cur.fetchall()
                return None

    def ping(self):
        try:
            self._execute("SELECT 1")
            return True
        except (psycopg.Error, OSError, StoreError):
            return False

    def get_by_code(self, code):
        row = self._execute(
            "SELECT code, url, owner_id, created_at, clicks FROM links WHERE code = %s",
            (code,),
            fetch="one",
        )
        return None if row is None else _link(row)

    def get_by_owner_and_url(self, owner_id, url):
        row = self._execute(
            """
            SELECT code, url, owner_id, created_at, clicks
            FROM links WHERE owner_id = %s AND url = %s
            """,
            (owner_id, url),
            fetch="one",
        )
        return None if row is None else _link(row)

    def insert(self, link):
        self._execute(
            """
            INSERT INTO links (code, url, owner_id, created_at, clicks)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (link.code, link.url, link.owner_id, link.created_at, link.clicks),
        )

    def increment_clicks(self, code):
        row = self._execute(
            """
            UPDATE links SET clicks = clicks + 1
            WHERE code = %s
            RETURNING code, url, owner_id, created_at, clicks
            """,
            (code,),
            fetch="one",
        )
        return _link(row)

    def list_by_owner(self, owner_id):
        rows = self._execute(
            """
            SELECT code, url, owner_id, created_at, clicks
            FROM links WHERE owner_id = %s
            ORDER BY created_at DESC
            """,
            (owner_id,),
            fetch="all",
        )
        return [_link(row) for row in rows]

    def add_click(self, code, clicked_at):
        self._execute(
            "INSERT INTO clicks (code, clicked_at) VALUES (%s, %s)",
            (code, clicked_at),
        )

    def clicks_since(self, owner_id, since):
        rows = self._execute(
            """
            SELECT clicks.clicked_at
            FROM clicks
            JOIN links ON links.code = clicks.code
            WHERE links.owner_id = %s AND clicks.clicked_at >= %s
            """,
            (owner_id, since),
            fetch="all",
        )
        return [row[0] for row in rows]

    def update_url(self, owner_id, code, url):
        try:
            row = self._execute(
                """
                UPDATE links SET url = %s WHERE code = %s AND owner_id = %s
                RETURNING code, url, owner_id, created_at, clicks
                """,
                (url, code, owner_id),
                fetch="one",
            )
        except psycopg.errors.UniqueViolation:
            raise DuplicateUrl() from None
        return None if row is None else _link(row)

    def delete_link(self, owner_id, code):
        # Link first, then clicks: a crash must not leave a live link with no history.
        row = self._execute(
            "DELETE FROM links WHERE code = %s AND owner_id = %s RETURNING code",
            (code, owner_id),
            fetch="one",
        )
        if row is None:
            return False
        self._execute("DELETE FROM clicks WHERE code = %s", (code,))
        return True

    def clicks_for_code_since(self, code, since):
        rows = self._execute(
            "SELECT clicked_at FROM clicks WHERE code = %s AND clicked_at >= %s",
            (code, since),
            fetch="all",
        )
        return [row[0] for row in rows]

    def insert_qr(self, owner_id, url, created_at):
        row = self._execute(
            """
            INSERT INTO qr_codes (owner_id, url, created_at)
            VALUES (%s, %s, %s) RETURNING id
            """,
            (owner_id, url, created_at),
            fetch="one",
        )
        return int(row[0])

    def list_qr(self, owner_id):
        rows = self._execute(
            """
            SELECT id, url, created_at FROM qr_codes
            WHERE owner_id = %s ORDER BY created_at DESC
            """,
            (owner_id,),
            fetch="all",
        )
        return [{"id": row[0], "url": row[1], "created_at": row[2]} for row in rows]

    def get_qr(self, owner_id, qr_id):
        row = self._execute(
            """
            SELECT id, url, created_at FROM qr_codes
            WHERE id = %s AND owner_id = %s
            """,
            (qr_id, owner_id),
            fetch="one",
        )
        if row is None:
            return None
        return {"id": row[0], "url": row[1], "created_at": row[2]}

    def delete_qr(self, owner_id, qr_id):
        row = self._execute(
            "DELETE FROM qr_codes WHERE id = %s AND owner_id = %s RETURNING id",
            (qr_id, owner_id),
            fetch="one",
        )
        return row is not None

    def delete_owner_data(self, owner_id):
        with self._lock:
            conn = self._connect()
            conn.autocommit = False
            try:
                conn.execute(
                    "DELETE FROM clicks WHERE code IN (SELECT code FROM links WHERE owner_id = %s)",
                    (owner_id,),
                )
                conn.execute("DELETE FROM links WHERE owner_id = %s", (owner_id,))
                conn.execute("DELETE FROM qr_codes WHERE owner_id = %s", (owner_id,))
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.autocommit = True

    def count_created_since(self, owner_id, since):
        row = self._execute(
            """
            SELECT COUNT(*) FROM links
            WHERE owner_id = %s AND created_at >= %s
            """,
            (owner_id, since),
            fetch="one",
        )
        return int(row[0])


def _link(row) -> Link:
    return Link(
        code=row[0],
        url=row[1],
        owner_id=row[2],
        created_at=row[3],
        clicks=row[4],
    )
