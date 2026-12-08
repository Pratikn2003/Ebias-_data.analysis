import hmac
import io
import secrets
import shutil
import time
from functools import wraps
import pandas as pd
from flask import Blueprint, Response, jsonify, render_template, request, send_file, session
import config
from app import data_loader as dl
from analytics import anomaly, assistant, forecasting, inventory, kpis

bp = Blueprint("api", __name__)

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def _csrf_is_valid(token):
    expected = session.get("_csrf_token")
    return bool(expected and token and hmac.compare_digest(expected, token))


@bp.app_context_processor
def auth_template_context():
    return {"csrf_token": _csrf_token}


@bp.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.before_request
def protect_unsafe_requests():
    if request.method in _UNSAFE_METHODS:
        token = request.headers.get("X-CSRFToken") or request.form.get("csrf_token")
        if not _csrf_is_valid(token):
            return jsonify(error="Security token expired. Refresh the page and try again."), 400


def admin(f):
    @wraps(f)
    def w(*a, **k):
        if not config.ADMIN_PASSWORD:
            return Response("CSV Manager is disabled until EBIAS_ADMIN_PASSWORD is configured.", 503)
        au = request.authorization
        if not au or not hmac.compare_digest(au.password or "", config.ADMIN_PASSWORD):
            return Response("Admin login required", 401, {"WWW-Authenticate": 'Basic realm="EBIAS admin"'})
        return f(*a, **k)
    return w


@bp.errorhandler(KeyError)
def _unknown(e):
    return jsonify(error=f"Unknown dataset {e}"), 404


@bp.errorhandler(Exception)
def _err(e):
    code = getattr(e, "code", 500)
    return jsonify(error=str(e)), code if isinstance(code, int) else 500


def flt():
    g = request.args
    return dict(start=g.get("from") or None, end=g.get("to") or None, branch=g.get("branch") or None)


@bp.get("/")
def index():
    return render_template("index.html")


@bp.get("/api/v1/meta")
def meta():
    sf = kpis.sales_frame()
    names = dl.load("branches").set_index("branch_id").branch_name.to_dict()
    ids = sorted(sf.branch_id.unique()) if not sf.empty else []
    cost = dl.load("product_cost_history")
    notices = []
    if not cost.empty and cost.source.str.lower().str.contains("synthetic").any():
        notices.append("Demo mode: product costs are SYNTHETIC. Profit figures are simulated, not real company results.")
    if kpis.dropped_rows():
        notices.append(f"{kpis.dropped_rows()} sales rows were ignored because of invalid dates/numbers. See CSV Manager.")
    return jsonify(currency=config.CURRENCY, notices=notices, branches=[{"id": i, "name": names.get(i, i)} for i in ids],
                   date_min=None if sf.empty else str(sf.date.min())[:10], date_max=None if sf.empty else str(sf.date.max())[:10],
                   admin_protected=bool(config.ADMIN_PASSWORD))


@bp.get("/api/v1/kpis")
def api_kpis():
    return jsonify(kpis.summary(**flt()))


@bp.get("/api/v1/finance/pnl")
def api_pnl():
    return jsonify(kpis.pnl(request.args.get("level", "month"), **flt()))


@bp.get("/api/v1/sales/trends")
def api_trends():
    keys = ("period", "date", "net_sales", "units", "orders", "returns")
    return jsonify([{k: r[k] for k in keys} for r in kpis.pnl(request.args.get("level", "day"), **flt())])


@bp.get("/api/v1/products/performance")
def api_products():
    return jsonify(kpis.products(**flt()))


@bp.get("/api/v1/sales/branches")
def api_branches():
    return jsonify(kpis.branches(**flt()))


@bp.get("/api/v1/forecast")
def api_forecast():
    return jsonify(forecasting.forecast(int(request.args.get("horizon", 30)), flt()["branch"]))


@bp.get("/api/v1/anomalies")
def api_anomalies():
    return jsonify(anomaly.detect(**flt()))


@bp.get("/api/v1/inventory/risk")
def api_inventory():
    return jsonify(inventory.risk(flt()["branch"]))


@bp.post("/api/v1/assistant/chat")
def api_chat():
    b = request.get_json(force=True)
    return jsonify(assistant.answer(str(b.get("question", ""))[:500], b.get("from") or None, b.get("to") or None, b.get("branch") or None))


def _safe(df):  # stop spreadsheet formula injection in exports
    return df.apply(lambda c: c.map(lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v))


@bp.get("/api/v1/reports/export")
def api_export():
    kind, fmt = request.args.get("type", "pnl"), request.args.get("format", "csv")
    if kind == "products":
        p = kpis.products(limit=50, **flt())
        df = pd.DataFrame(p["top"])
    else:
        df = pd.DataFrame(kpis.pnl(request.args.get("level", "month"), **flt()))
    df = _safe(df)
    if fmt == "xlsx":
        buf = io.BytesIO(); df.to_excel(buf, index=False); buf.seek(0)
        return send_file(buf, as_attachment=True, download_name=f"ebias_{kind}.xlsx")
    if fmt == "pdf":
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib import colors
        buf, d = io.BytesIO(), df.head(40).fillna("N/A")
        d = d.map(lambda v: f"{v:,.1f}" if isinstance(v, float) else v)
        t = Table([list(d.columns)] + d.values.tolist(), repeatRows=1)
        t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 6), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey), ("GRID", (0, 0), (-1, -1), .25, colors.grey)]))
        SimpleDocTemplate(buf, pagesize=landscape(A4)).build([Paragraph(f"EBIAS report: {kind} ({config.CURRENCY})", getSampleStyleSheet()["Title"]), t])
        buf.seek(0)
        return send_file(buf, as_attachment=True, download_name=f"ebias_{kind}.pdf", mimetype="application/pdf")
    return Response(df.to_csv(index=False), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename=ebias_{kind}.csv"})


# ---------------- CSV Manager ----------------
def _backup(name):
    p = dl.path(name)
    if p.exists():
        config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, config.BACKUP_DIR / f"{name}_{time.strftime('%Y%m%d_%H%M%S')}.csv")
        for old in sorted(config.BACKUP_DIR.glob(f"{name}_*.csv"))[:-config.KEEP_BACKUPS]:
            old.unlink()


@bp.get("/api/v1/csv")
@admin
def csv_list():
    out = []
    for n, s in dl.SCHEMAS.items():
        p = dl.path(n)
        rows = sum(1 for _ in open(p, "rb")) - 1 if p.exists() else 0
        out.append(dict(name=n, exists=p.exists(), rows=max(rows, 0), columns=s["cols"], required=s["required"], help=s["help"],
                        modified=time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime)) if p.exists() else None))
    return jsonify(out)


@bp.get("/api/v1/csv/<name>")
@admin
def csv_get(name):
    r = dl.raw(name)
    return jsonify(columns=dl.SCHEMAS[name]["cols"], rows=r.head(config.MAX_EDIT_ROWS).to_dict("records"), total=len(r),
                   editable=len(r) <= config.MAX_EDIT_ROWS, issues=dl.validate(name), help=dl.SCHEMAS[name]["help"])


@bp.put("/api/v1/csv/<name>")
@admin
def csv_put(name):
    cols = dl.SCHEMAS[name]["cols"]
    df = pd.DataFrame(request.get_json(force=True)["rows"], columns=cols).fillna("").astype(str)
    df = df[(df.apply(lambda c: c.str.strip()) != "").any(axis=1)]
    _backup(name)
    tmp = dl.path(name).with_suffix(".tmp")
    config.CSV_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(tmp, index=False)
    tmp.replace(dl.path(name))
    return jsonify(saved=len(df), issues=dl.validate(name))


@bp.post("/api/v1/csv/<name>/upload")
@admin
def csv_upload(name):
    f = request.files.get("file")
    if not f or not f.filename.lower().endswith(".csv"):
        return jsonify(error="Please choose a .csv file."), 400
    config.CSV_DIR.mkdir(parents=True, exist_ok=True)
    tmp = dl.path(name).with_suffix(".upload")
    f.save(tmp)
    try:
        head = pd.read_csv(tmp, nrows=0, encoding="utf-8-sig").columns.str.strip()
    except Exception as e:
        tmp.unlink(); return jsonify(error=f"Cannot read CSV: {e}"), 400
    missing = [c for c in dl.SCHEMAS[name]["required"] if c not in head]
    if missing:
        tmp.unlink(); return jsonify(error=f"Missing required columns: {', '.join(missing)}"), 400
    _backup(name)
    tmp.replace(dl.path(name))
    return jsonify(ok=True, issues=dl.validate(name))


@bp.get("/api/v1/csv/<name>/download")
@admin
def csv_download(name):
    p = dl.path(name)
    if not p.exists():
        return jsonify(error="File does not exist yet"), 404
    return send_file(p, as_attachment=True, download_name=p.name)


@bp.get("/api/v1/csv/<name>/template")
@admin
def csv_template(name):
    return Response(",".join(dl.SCHEMAS[name]["cols"]) + "\n", mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={name}_template.csv"})


