"""CSV data layer. Every dataset is a plain CSV in data/csv/.
Edit a file (Excel, VS Code or the in-app CSV Manager) and the dashboard picks it up automatically."""
import pandas as pd
import config

SCHEMAS = {
    "sales_transactions": dict(
        cols=["invoice_no", "invoice_date", "product_id", "quantity", "unit_price", "discount", "return_flag", "customer_id", "branch_id", "channel"],
        required=["invoice_no", "invoice_date", "product_id", "quantity", "unit_price", "branch_id"],
        dates=["invoice_date"], nums=["quantity", "unit_price", "discount", "return_flag"],
        help="One row per invoice line. discount = money amount for the line. return_flag: 1 = returned/cancelled line (keep quantity positive), 0 = normal sale."),
    "product_master": dict(
        cols=["product_id", "product_name", "category", "brand", "sku"],
        required=["product_id", "product_name"], dates=[], nums=[],
        help="One row per product."),
    "product_cost_history": dict(
        cols=["product_id", "effective_from", "effective_to", "unit_cost", "currency", "source"],
        required=["product_id", "effective_from", "unit_cost"],
        dates=["effective_from", "effective_to"], nums=["unit_cost"],
        help="Purchase/production cost per unit. Leave effective_to empty for the current cost. Profit is only shown when every sold product has a cost. Use source=synthetic for demo values."),
    "operating_expenses": dict(
        cols=["expense_id", "expense_date", "branch_id", "expense_category", "amount", "vendor"],
        required=["expense_date", "branch_id", "expense_category", "amount"],
        dates=["expense_date"], nums=["amount"],
        help="Categories 'Tax', 'Finance Cost' and 'Interest' are treated as non-operating; everything else is operating expense."),
    "inventory_snapshots": dict(
        cols=["snapshot_date", "branch_id", "product_id", "opening_qty", "received_qty", "sold_qty", "returned_qty", "closing_qty"],
        required=["snapshot_date", "branch_id", "product_id", "closing_qty"],
        dates=["snapshot_date"], nums=["opening_qty", "received_qty", "sold_qty", "returned_qty", "closing_qty"],
        help="Daily stock per branch and product. Used for stockout/overstock risk."),
    "budgets": dict(
        cols=["period", "branch_id", "revenue_budget", "cogs_budget", "expense_budget", "profit_target"],
        required=["period", "branch_id"], dates=[], nums=["revenue_budget", "cogs_budget", "expense_budget", "profit_target"],
        help="period like 2026-11. Reserved for budget-vs-actual reports."),
    "branches": dict(
        cols=["branch_id", "branch_name", "city", "state", "region", "opened_date"],
        required=["branch_id", "branch_name"], dates=[], nums=[],
        help="One row per branch / channel."),
}
_cache = {}


def path(name):
    if name not in SCHEMAS:
        raise KeyError(name)
    return config.CSV_DIR / f"{name}.csv"


def version(*names):
    return tuple((str(path(n)), path(n).stat().st_mtime if path(n).exists() else 0) for n in names)


def raw(name):
    """File content exactly as text (what the CSV Manager shows)."""
    p, cols = path(name), SCHEMAS[name]["cols"]
    if not p.exists():
        return pd.DataFrame(columns=cols)
    df = pd.read_csv(p, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    for c in cols:
        if c not in df:
            df[c] = ""
    return df[cols]


def _dt(s):
    d = pd.to_datetime(s, errors="coerce", format="ISO8601")
    bad = d.isna() & (s != "")
    if bad.any():
        d[bad] = pd.to_datetime(s[bad], errors="coerce", format="mixed")
    return d


def load(name):
    """Typed DataFrame, cached until the file changes."""
    key = version(name)
    if name in _cache and _cache[name][0] == key:
        return _cache[name][1].copy()
    sch, df = SCHEMAS[name], raw(name).apply(lambda c: c.str.strip())
    for c in sch["dates"]:
        df[c] = _dt(df[c])
    for c in sch["nums"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    _cache[name] = (key, df)
    return df.copy()


def validate(name):
    """Human-readable problems with a CSV, including row numbers (as seen in Excel)."""
    if not path(name).exists():
        return [dict(level="error", msg="File is missing - upload it or add rows.")]
    sch, r, d, out = SCHEMAS[name], raw(name), load(name), []
    if r.empty:
        return [dict(level="warning", msg="File has no rows.")]

    def add(level, mask, text):
        if mask.any():
            rows = [int(i) + 2 for i in r.index[mask][:5]]
            out.append(dict(level=level, msg=f"{int(mask.sum())} rows {text} (e.g. row {', '.join(map(str, rows))})"))
    for c in sch["required"]:
        add("error", r[c].str.strip() == "", f"have an empty required value in '{c}'")
    for c in sch["dates"] + sch["nums"]:
        add("error", (r[c].str.strip() != "") & d[c].isna(), f"have an invalid value in '{c}'")
    add("warning", r.duplicated(), "are exact duplicates")
    if name == "sales_transactions":
        add("warning", d.quantity < 0, "have negative quantity (use return_flag=1 with positive quantity)")
    return out
