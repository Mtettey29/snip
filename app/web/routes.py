import io
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import segno
from flask import (
    Blueprint,
    current_app,
    redirect,
    render_template,
    request,
    send_file,
)

from app.auth.clerk import current_user_id, publishable_key
from app.links.service import (
    LinkError,
    clean_qr_url,
    create_link,
    create_qr,
    delete_account,
    delete_link,
    list_links,
    public_link,
    stats,
    update_link_url,
)
from app.links.service import redirect as follow

bp = Blueprint("web", __name__)


@bp.get("/")
def marketing():
    if current_user_id():
        return redirect("/home")
    shot = segno.make("https://michaeltettey.dev").svg_inline(scale=4, dark="#111111", light="#ffffff")
    return render_template("marketing.html", shot=shot)


@bp.get("/sign-in")
def sign_in():
    if current_user_id():
        return redirect("/home")
    return _gate("sign-in")


@bp.get("/sign-up")
def sign_up():
    if current_user_id():
        return redirect("/home")
    return _gate("sign-up")


@bp.get("/sign-out")
def sign_out():
    return render_template("sign_out.html", clerk_key=publishable_key())


@bp.get("/create")
def create_page():
    _user, denied = _begin("/create")
    if denied:
        return denied
    return render_template("create.html", nav="")


@bp.get("/qr/preview.svg")
def qr_preview():
    return _preview("svg")


@bp.get("/qr/preview.png")
def qr_preview_png():
    return _preview("png")


@bp.get("/qr")
def qr_page():
    user, denied = _begin("/qr")
    if denied:
        return denied
    return _qr_page(user, url=request.args.get("url", ""))


@bp.get("/preview/qr")
def preview_qr_list():
    samples = (
        ("https://example.org/events/devops-meetup-december", "6 Dec 2026, 18:40"),
        ("https://example.com/handbook", "4 Dec 2026, 09:05"),
        ("https://example.net/menu/lunch", "28 Nov 2026, 13:22"),
        ("https://example.com/docs/getting-started", "19 Nov 2026, 15:47"),
    )
    codes = [
        {
            "id": index,
            "url": url,
            "when": when,
            "svg": segno.make(url).svg_inline(scale=2, light="#ffffff", dark="#111111"),
        }
        for index, (url, when) in enumerate(samples, start=1)
    ]
    return render_template(
        "qr.html",
        codes=codes,
        query="",
        range_="any",
        count_label="4 QR codes",
        empty=False,
        filtered=False,
        qr_url="",
        qr_error=None,
        open_qr=False,
        nav="qr",
    )


@bp.post("/qr")
def qr_submit():
    user, denied = _begin("/qr", write=True)
    if denied:
        return denied
    url = request.form.get("url", "")
    try:
        qr_id = create_qr(current_app.config["STORE"], user, url, now=datetime.now(UTC))
    except LinkError as err:
        return _qr_page(user, url=url, error=err.message), err.status
    return redirect(f"/qr/{qr_id}", code=302)


@bp.get("/qr/<int:qr_id>")
def qr_detail(qr_id):
    user, denied = _begin(f"/qr/{qr_id}")
    if denied:
        return denied
    return _qr_detail(user, qr_id)


@bp.get("/qr/<int:qr_id>/code.png")
def qr_png(qr_id):
    return _qr_file(qr_id, "png")


@bp.get("/qr/<int:qr_id>/code.svg")
def qr_svg(qr_id):
    return _qr_file(qr_id, "svg")


@bp.post("/qr/<int:qr_id>/delete")
def qr_delete(qr_id):
    user, denied = _begin(f"/qr/{qr_id}/delete", write=True)
    if denied:
        return denied
    if not current_app.config["STORE"].delete_qr(user, qr_id):
        return _missing()
    return redirect("/qr", code=302)


@bp.get("/home")
def home():
    user, denied = _begin("/home")
    if denied:
        return denied
    return _home(user, url=request.args.get("url", ""), code="")


@bp.post("/home")
def home_submit():
    user, denied = _begin("/home", write=True)
    if denied:
        return denied
    url = request.form.get("url", "")
    code = request.form.get("code", "")
    dialog = request.form.get("dialog") == "1"
    try:
        link, existing = create_link(
            current_app.config["STORE"],
            user,
            url,
            code,
            now=datetime.now(UTC),
            limit=current_app.config["LINK_LIMIT"],
            site_host=request.host,
        )
    except LinkError as err:
        page = _home(
            user, url=url, code=code, error=err.message, dialog=dialog, error_field=err.field
        )
        return page, err.status
    return _home(
        user,
        url=url if existing else "",
        code=code if existing else "",
        result=public_link(link, request.host_url, existing),
        dialog=dialog,
    )


@bp.get("/links")
def links_page():
    user, denied = _begin("/links")
    if denied:
        return denied
    kind = request.args.get("type", "all")
    if kind not in {"all", "links", "qr"}:
        kind = "all"
    range_ = _range_arg()
    query = request.args.get("q", "").strip().lower()
    rows = _link_rows(current_app.config["STORE"], user, query, kind, range_)
    filtered = bool(query) or kind != "all" or range_ != "any"
    doomed = request.args.get("delete", "")
    return render_template(
        "links.html",
        rows=rows,
        doomed=stats(current_app.config["STORE"], user, doomed) if doomed else None,
        query=request.args.get("q", ""),
        kind=kind,
        range_=range_,
        filtered=filtered,
        count_label=_mix_count(len(rows)),
        nav="links",
    )


@bp.get("/analytics")
def analytics():
    user, denied = _begin("/analytics")
    if denied:
        return denied
    links = list_links(current_app.config["STORE"], user)
    cards = [_card(link) for link in links]
    top = max(links, key=lambda link: (link.clicks, link.created_at)) if links else None
    days = 30 if request.args.get("range") == "30" else 7
    dots = []
    if links:
        dots, _points = _owner_week(current_app.config["STORE"], user, datetime.now(UTC), days)
    busiest = _busiest(dots)
    top_links = sorted((c for c in cards if c["clicks"] > 0), key=lambda c: c["clicks"], reverse=True)
    week_title = "Last 30 days" if days == 30 else "Clicks this week"
    return render_template(
        "analytics.html",
        links=cards,
        click_total=sum(link.clicks for link in links),
        link_total=len(links),
        top_code=top.code if top else None,
        week_total=sum(dot["n"] for dot in dots),
        range_label=_span(dots),
        range_short=_short_span(dots),
        desk_plot=mini_plot(dots, 48, 846, 18, 222, steps=4),
        phone_plot=mini_plot(dots, 40, 330, 22, 126),
        week_title=week_title,
        total_label="TOTAL CLICKS · LAST 30 DAYS" if days == 30 else "TOTAL CLICKS · THIS WEEK",
        days=days,
        busiest=busiest[:3],
        top_links=top_links[:3],
        nav="analytics",
    )


@bp.get("/links/<code>/qr.png")
def link_qr_png(code):
    return _link_file(code, "png")


@bp.get("/links/<code>/qr.svg")
def link_qr_svg(code):
    return _link_file(code, "svg")


@bp.get("/links/<code>")
def stats_page(code):
    user, denied = _begin(f"/links/{code}")
    if denied:
        return denied
    row = stats(current_app.config["STORE"], user, code)
    if row is None:
        return _missing()
    return _details(user, row)


@bp.post("/links/<code>/edit")
def edit_link(code):
    user, denied = _begin(f"/links/{code}/edit", write=True)
    if denied:
        return denied
    url = request.form.get("url", "")
    try:
        updated = update_link_url(
            current_app.config["STORE"], user, code, url, site_host=request.host
        )
    except LinkError as err:
        row = stats(current_app.config["STORE"], user, code)
        if row is None:
            return _missing()
        return _details(user, row, edit_error=err.message, edit_url=url, open_edit=True), err.status
    if updated is None:
        return _missing()
    return redirect(f"/links/{code}", code=302)


@bp.post("/links/<code>/delete")
def remove_link(code):
    user, denied = _begin(f"/links/{code}/delete", write=True)
    if denied:
        return denied
    if not delete_link(current_app.config["STORE"], user, code):
        return _missing()
    return redirect("/links", code=302)


@bp.get("/settings")
def settings_page():
    _user, denied = _begin("/settings")
    if denied:
        return denied
    return _settings()


@bp.post("/settings/delete-account")
def delete_account_page():
    user, denied = _begin("/settings/delete-account", write=True)
    if denied:
        return denied
    confirm = request.form.get("confirm", "")
    if confirm != "DELETE":
        return _settings(open_delete=True, confirm=confirm), 400
    delete_account(current_app.config["STORE"], user)
    return render_template("deleted.html", clerk_key=publishable_key())


@bp.get("/<code>")
def open_code(code):
    url = follow(current_app.config["STORE"], code)
    if url is None:
        return _missing()
    return redirect(url, code=302)


def bucket_clicks(times, now, days=7):
    now = now.astimezone(UTC)
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    counts = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        nxt = day + timedelta(days=1)
        counts.append(sum(day <= moment.astimezone(UTC) < nxt for moment in times))
    highest = max(counts) or 1
    dots = []
    for index, count in enumerate(counts):
        day = start + timedelta(days=index)
        span = 784 / (days - 1) if days > 1 else 0
        dots.append(
            {
                "x": round(48 + index * span, 1),
                "y": round(168 - (count / highest) * 140, 1),
                "n": count,
                "label": f"{day.day} {day.strftime('%b')}",
                "weekday": day.strftime("%a"),
                "year": day.year,
            }
        )
    points = " ".join(f"{dot['x']},{dot['y']}" for dot in dots)
    return dots, points


def not_found_body():
    try:
        signed_in = bool(current_user_id())
    except Exception:  # noqa: BLE001 — a 404 page must still render
        signed_in = False
    tried = request.host + request.path
    if len(tried) > 60:
        tried = tried[:59] + "…"
    return {"signed_in": signed_in, "tried": tried, "nav": ""}


def _gate(mode):
    return render_template(
        "sign_in.html",
        next_path=_safe_next(request.args.get("next")),
        mode=mode,
        clerk_key=publishable_key(),
    )


def _begin(path, *, write=False):
    user = current_user_id()
    if not user:
        return None, redirect(_sign_in_for(path))
    if write and not _same_origin():
        return None, ("This request was refused.", 403)
    return user, None


def _same_origin():
    origin = request.headers.get("Origin")
    if not origin:
        return True
    return origin.rstrip("/") == request.host_url.rstrip("/")


def _owner_week(store, owner_id, now, days=7):
    start = (now.astimezone(UTC) - timedelta(days=days - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    times = store.clicks_since(owner_id, start)
    return bucket_clicks(times, now, days=days)


def _details(user, row, edit_error=None, edit_url=None, open_edit=None, open_delete=None):
    now = datetime.now(UTC)
    start = (now - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)
    times = current_app.config["STORE"].clicks_for_code_since(row.code, start)
    dots, _points = bucket_clicks(times, now)
    link = _card(row)
    link["svg"] = segno.make(link["short_url"]).svg_inline(scale=4, light="#fff", border=0, omitsize=True)
    if open_edit is None:
        open_edit = request.args.get("edit") == "1"
    if open_delete is None:
        open_delete = request.args.get("delete") == "1"
    return render_template(
        "link_details.html",
        link=link,
        week_total=sum(dot["n"] for dot in dots),
        range_label=_span(dots),
        range_short=_short_span(dots),
        desk_plot=mini_plot(dots, 28, 482, 25, 161, unit=10),
        phone_plot=mini_plot(dots, 24, 314, 86, 178, unit=10),
        edit_error=edit_error,
        edit_url=link["url"] if edit_url is None else edit_url,
        open_edit=open_edit,
        open_delete=open_delete,
        nav="links",
    )


def _qr_page(user, url="", error=None):
    store = current_app.config["STORE"]
    all_codes = store.list_qr(user)
    query = "" if error else request.args.get("q", "").strip().lower()
    range_ = "any" if error else _range_arg()
    now = datetime.now(UTC)
    shown = [dict(code) for code in all_codes if _in_range(code["created_at"], range_, now)]
    if query:
        shown = [code for code in shown if query in code["url"].lower()]
    for code in shown:
        code["svg"] = segno.make(code["url"]).svg_inline(scale=2, light="#fff", border=0, omitsize=True)
        code["when"] = _created_label(code["created_at"])
    pasted = url or ("" if error else request.args.get("url", ""))
    doomed = next((c for c in all_codes if str(c["id"]) == request.args.get("delete")), None)
    return render_template(
        "qr.html",
        doomed=doomed,
        codes=shown,
        query="" if error else request.args.get("q", ""),
        range_=range_,
        count_label=_qr_count(len(shown)),
        empty=not all_codes,
        filtered=bool(query) or range_ != "any",
        qr_url=url if error else pasted,
        qr_error=error,
        open_qr=bool(error or pasted),
        sample_qr=segno.make("https://snip.example/qr").svg_inline(light=None, border=0, omitsize=True, svgclass="sample") if not all_codes else "",
        nav="qr",
    )


def _preview(kind):
    _user, denied = _begin("/qr")
    if denied:
        return denied
    try:
        url = clean_qr_url(request.args.get("url", ""))
    except LinkError:
        return "", 400
    if kind == "svg":
        bare = bool(request.args.get("bare"))
        svg = segno.make(url).svg_inline(scale=4, light="#fff", border=0 if bare else 4, omitsize=bare)
        return svg, 200, {"Content-Type": "image/svg+xml; charset=utf-8"}
    return _file(url, "snip-qr-preview.png", "png")


def _range_arg():
    range_ = request.args.get("range", "any")
    return range_ if range_ in {"any", "7", "30", "year"} else "any"


def _in_range(moment, range_, now):
    if range_ == "any":
        return True
    moment = _aware(moment)
    now = _aware(now)
    if range_ == "7":
        return moment >= now - timedelta(days=7)
    if range_ == "30":
        return moment >= now - timedelta(days=30)
    if range_ == "year":
        return moment.year == now.year
    return True


def _qr_detail(user, qr_id, open_delete=None):
    row = current_app.config["STORE"].get_qr(user, qr_id)
    if row is None:
        return _missing()
    item = dict(row)
    item["svg"] = segno.make(item["url"]).svg_inline(scale=4, light="#fff", border=0, omitsize=True)
    item["when"] = _created_label(item["created_at"])
    if open_delete is None:
        open_delete = request.args.get("delete") == "1"
    return render_template("qr_details.html", qr=item, open_delete=open_delete, nav="qr")


def _qr_file(qr_id, kind):
    user, denied = _begin(f"/qr/{qr_id}/code.{kind}")
    if denied:
        return denied
    row = current_app.config["STORE"].get_qr(user, qr_id)
    if row is None:
        return _missing()
    return _file(row["url"], f"snip-qr-{qr_id}.{kind}", kind)


def _link_file(code, kind):
    user, denied = _begin(f"/links/{code}/qr.{kind}")
    if denied:
        return denied
    row = stats(current_app.config["STORE"], user, code)
    if row is None:
        return _missing()
    short = request.host_url.rstrip("/") + "/" + code
    return _file(short, f"snip-{code}.{kind}", kind)


def _file(url, filename, kind):
    buf = io.BytesIO()
    segno.make(url).save(buf, kind=kind, scale=10, border=4)
    buf.seek(0)
    mime = "image/png" if kind == "png" else "image/svg+xml"
    return send_file(buf, mimetype=mime, as_attachment=True, download_name=filename)


def _home(user, url, code, error=None, result=None, dialog=False, error_field="url"):
    store = current_app.config["STORE"]
    links = list_links(store, user)
    top = max(links, key=lambda link: (link.clicks, link.created_at)) if links else None
    dots = []
    if links:
        dots, _points = _owner_week(store, user, datetime.now(UTC))
    return render_template(
        "home.html",
        url="" if dialog else url,
        code="" if dialog else code,
        error=None if dialog else error,
        error_field=error_field,
        result=None if dialog else result,
        dialog_url=url if dialog else "",
        dialog_code=code if dialog else "",
        dialog_error=error if dialog else None,
        dialog_result=result if dialog else None,
        open_link=bool(dialog and (error or result)),
        recent=[_card(link) for link in links[:3]],
        latest=links[0].code if links else None,
        link_total=len(links),
        click_total=sum(link.clicks for link in links),
        qr_total=len(store.list_qr(user)),
        top=top,
        week_total=sum(dot["n"] for dot in dots),
        desk_plot=mini_plot(dots, 54, 372, 112, 340),
        phone_plot=mini_plot(dots, 20, 338, 62, 208),
        nav="home",
    )


def mini_plot(dots, x0, x1, y0, y1, unit=20, steps=2):
    """Place a week of click counts inside a box. The top tick rounds up to a multiple of unit."""
    if not dots:
        return None
    peak = max(dot["n"] for dot in dots)
    top = max(unit, -(-peak // unit) * unit)
    step = (x1 - x0) / (len(dots) - 1)
    marks = [
        {"x": round(x0 + i * step, 1), "y": round(y1 - (y1 - y0) * dot["n"] / top, 1),
         "n": dot["n"], "label": dot["label"],
         "day": f"{dot['weekday']} {dot['label']}"}
        for i, dot in enumerate(dots)
    ]
    line = " ".join(f"{m['x']},{m['y']}" for m in marks)
    ticks = [{"y": round(y1 - (y1 - y0) * v / top, 1), "v": v} for v in range(0, top + 1, top // steps)]
    return {"marks": marks, "line": line, "floor": y1, "ticks": ticks}


def _settings(open_delete=False, confirm=""):
    return render_template(
        "settings.html",
        nav="settings",
        clerk_key=publishable_key(),
        open_delete=open_delete,
        confirm=confirm,
    )


def _link_rows(store, user, query, kind="all", range_="any", now=None):
    now = (now or datetime.now(UTC)).astimezone(UTC)
    rows = []
    for link in list_links(store, user):
        card = _card(link)
        rows.append(
            {
                "kind": "link",
                "when": link.created_at,
                "search": f"{card['code']} {card['url']}",
                "title": card["short_url"],
                "copy_url": card["short_url"],
                "code": card["code"],
                "qr_id": None,
                "clicks": card["clicks"],
                "detail": card["url"],
                "when_label": card["created_label"],
                "meta": f"{card['clicks']} clicks · {card['created_label']}",
            }
        )
    for qr in store.list_qr(user):
        rows.append(
            {
                "kind": "qr",
                "when": qr["created_at"],
                "search": f"{qr['url']} QR",
                "title": qr["url"],
                "copy_url": "",
                "code": "",
                "qr_id": qr["id"],
                "clicks": None,
                "detail": "QR",
                "svg": segno.make(qr["url"]).svg_inline(scale=2, light="#fff", border=0, omitsize=True),
                "when_label": _created_label(qr["created_at"]),
                "meta": _created_label(qr["created_at"]),
            }
        )
    rows.sort(key=lambda row: _aware(row["when"]), reverse=True)
    if kind == "links":
        rows = [row for row in rows if row["kind"] == "link"]
    elif kind == "qr":
        rows = [row for row in rows if row["kind"] == "qr"]
    rows = [row for row in rows if _in_range(row["when"], range_, now)]
    if query:
        rows = [row for row in rows if query in row["search"].lower()]
    return rows


def _aware(moment):
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def _busiest(dots):
    ranked = sorted((dot for dot in dots if dot["n"] > 0), key=lambda dot: dot["n"], reverse=True)
    peak = max((dot["n"] for dot in ranked), default=1) or 1
    for dot in ranked:
        dot["pct"] = round(dot["n"] / peak * 100)
    return ranked


def _span(dots):
    if not dots:
        return ""
    return f"{dots[0]['label']} – {dots[-1]['label']} {dots[-1]['year']}"


def _short_span(dots):
    if not dots:
        return ""
    first, last = dots[0]["label"].split(), dots[-1]["label"].split()
    if first[1] == last[1]:
        return f"{first[0]}–{last[0]} {last[1]}"
    return f"{dots[0]['label']} – {dots[-1]['label']}"


def _card(link):
    body = public_link(link, request.host_url)
    body["created_label"] = _created_label(link.created_at)
    return body


def _created_label(moment):
    moment = _aware(moment)
    return f"{moment.day} {moment.strftime('%b %Y, %H:%M')}"


def _mix_count(count):
    if count == 1:
        return "1 link or QR code"
    return f"{count} links and QR codes"


def _qr_count(count):
    if count == 1:
        return "1 QR code"
    return f"{count} QR codes"


def _missing():
    return render_template("not_found.html", **not_found_body()), 404


def _sign_in_for(path):
    target = path
    url = request.args.get("url")
    if url and path in {"/home", "/qr"}:
        target = path + "?url=" + quote(url, safe="")
    return "/sign-in?next=" + quote(target, safe="")


def _safe_next(value):
    if not value or not value.startswith("/") or value.startswith("//"):
        return "/home"
    return value
