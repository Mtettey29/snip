from dataclasses import replace

from app.db.store import DuplicateUrl


class MemoryStore:
    def __init__(self):
        self.rows = {}
        self.events = []
        self.qrs = []
        self.alive = True

    def get_by_code(self, code):
        row = self.rows.get(code)
        return None if row is None else replace(row)

    def get_by_owner_and_url(self, owner_id, url):
        for row in self.rows.values():
            if row.owner_id == owner_id and row.url == url:
                return replace(row)
        return None

    def insert(self, link):
        self.rows[link.code] = replace(link)

    def increment_clicks(self, code):
        row = self.rows[code]
        updated = replace(row, clicks=row.clicks + 1)
        self.rows[code] = updated
        return replace(updated)

    def list_by_owner(self, owner_id):
        rows = [replace(row) for row in self.rows.values() if row.owner_id == owner_id]
        rows.sort(key=lambda row: row.created_at, reverse=True)
        return rows

    def add_click(self, code, clicked_at):
        self.events.append((code, clicked_at))

    def clicks_since(self, owner_id, since):
        owned = {row.code for row in self.rows.values() if row.owner_id == owner_id}
        return [at for code, at in self.events if code in owned and at >= since]

    def update_url(self, owner_id, code, url):
        row = self.rows.get(code)
        if row is None or row.owner_id != owner_id:
            return None
        for other in self.rows.values():
            if other.code != code and other.owner_id == owner_id and other.url == url:
                raise DuplicateUrl()
        updated = replace(row, url=url)
        self.rows[code] = updated
        return replace(updated)

    def delete_link(self, owner_id, code):
        row = self.rows.get(code)
        if row is None or row.owner_id != owner_id:
            return False
        del self.rows[code]
        self.events = [event for event in self.events if event[0] != code]
        return True

    def clicks_for_code_since(self, code, since):
        return [at for owned, at in self.events if owned == code and at >= since]

    def insert_qr(self, owner_id, url, created_at):
        qr_id = max((row["id"] for row in self.qrs), default=0) + 1
        self.qrs.append({"id": qr_id, "owner_id": owner_id, "url": url, "created_at": created_at})
        return qr_id

    def list_qr(self, owner_id):
        rows = [row for row in self.qrs if row["owner_id"] == owner_id]
        rows.sort(key=lambda row: row["created_at"], reverse=True)
        return [{"id": row["id"], "url": row["url"], "created_at": row["created_at"]} for row in rows]

    def get_qr(self, owner_id, qr_id):
        for row in self.qrs:
            if row["id"] == qr_id and row["owner_id"] == owner_id:
                return {"id": row["id"], "url": row["url"], "created_at": row["created_at"]}
        return None

    def delete_qr(self, owner_id, qr_id):
        kept = [row for row in self.qrs if not (row["id"] == qr_id and row["owner_id"] == owner_id)]
        gone = len(kept) != len(self.qrs)
        self.qrs = kept
        return gone

    def delete_owner_data(self, owner_id):
        codes = {code for code, row in self.rows.items() if row.owner_id == owner_id}
        for code in codes:
            del self.rows[code]
        self.events = [event for event in self.events if event[0] not in codes]
        self.qrs = [row for row in self.qrs if row["owner_id"] != owner_id]

    def count_created_since(self, owner_id, since):
        return sum(
            1
            for row in self.rows.values()
            if row.owner_id == owner_id and row.created_at >= since
        )

    def ping(self):
        return self.alive
