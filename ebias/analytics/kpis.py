"""Financial logic. Profit is only reported when cost/expense data exists - never guessed."""
import numpy as np
import pandas as pd
from app import data_loader as dl

NONOP = {"tax", "finance cost", "interest"}
FREQ = {"day": "D", "month": "MS", "quarter": "QS", "year": "YS"}
_memo = {}


def num(x, d=2):
    return None if x is None or pd.isna(x) else round(float(x), d)


def _cost(s, c):
    out = pd.Series(np.nan, index=s.index)
    c = c.dropna(subset=["effective_from", "unit_cost"])
    if c.empty or s.empty:
        return out
    left = s[["invoice_date", "product_id"]].reset_index().sort_values("invoice_date")
    right = c.sort_values("effective_from")[["product_id", "effective_from", "effective_to", "unit_cost"]]
    m = pd.merge_asof(left, right, left_on="invoice_date", right_on="effective_from", by="product_id")
    expired = m.effective_to.notna() & (m.invoice_date > m.effective_to + pd.Timedelta(days=1))
    m.loc[expired, "unit_cost"] = np.nan
    return m.set_index("index").unit_cost.reindex(s.index)


def sales_frame():
    key = dl.version("sales_transactions", "product_master", "product_cost_history")
    if _memo.get("k") == key:
        return _memo["df"]
    raw = dl.load("sales_transactions")
    s = raw.dropna(subset=["invoice_date", "quantity", "unit_price"])
    s = s[s.product_id != ""].reset_index(drop=True)
    _memo["dropped"] = len(raw) - len(s)
    s["return_flag"] = s.return_flag.fillna(0).astype(int)
    s["discount"] = s.discount.fillna(0)
    p = dl.load("product_master")[["product_id", "product_name", "category"]].drop_duplicates("product_id")
    s = s.merge(p, on="product_id", how="left")
    s["product_name"] = s.product_name.fillna(s.product_id)
    s["category"] = s.category.replace("", np.nan).fillna("Uncategorised")
    s["date"] = s.invoice_date.dt.normalize()
    s["unit_cost"] = _cost(s, dl.load("product_cost_history"))
    rf, line = s.return_flag == 1, s.quantity * s.unit_price
    s["gross"], s["returns"] = line.where(~rf, 0.0), line.where(rf, 0.0)
    s["discount"] = s.discount.where(~rf, 0.0)
    s["net_sales"] = s.gross - s.discount - s.returns
    s["units"] = np.where(rf, -1, 1) * s.quantity
    s["cogs"] = s.units * s.unit_cost
    s["cost_missing"] = s.cogs.isna().astype(int)
    _memo.update(k=key, df=s)
    return s


def dropped_rows():
    sales_frame()
    return _memo.get("dropped", 0)


def expenses_frame():
    e = dl.load("operating_expenses").dropna(subset=["expense_date", "amount"]).copy()
    e["date"] = e.expense_date.dt.normalize()
    e["nonop"] = e.expense_category.str.lower().isin(NONOP)
    return e


def _f(df, start, end, branch):
    if df.empty:
        return df
    if start:
        df = df[df.date >= pd.to_datetime(start)]
    if end:
        df = df[df.date <= pd.to_datetime(end)]
    if branch and branch != "all":
        df = df[df.branch_id == branch]
    return df


def summary(start=None, end=None, branch=None):
    s, e = _f(sales_frame(), start, end, branch), _f(expenses_frame(), start, end, branch)
    notes = []
    net, gross, ret, disc = (float(s[c].sum()) for c in ("net_sales", "gross", "returns", "discount"))
    cost_ok = len(s) > 0 and s.cost_missing.sum() == 0
    if len(s) and not cost_ok:
        notes.append(f"COGS unavailable: {int(s.cost_missing.sum())} sale lines have no unit cost (product_cost_history.csv). Profit is not shown.")
    if e.empty:
        notes.append("No operating expenses in the selected range, so operating and net profit are not shown.")
    cogs = float(s.cogs.sum()) if cost_ok else None
    gp = net - cogs if cost_ok else None
    opex, nonop = float(e.loc[~e.nonop, "amount"].sum()), float(e.loc[e.nonop, "amount"].sum())
    op = gp - opex if gp is not None and not e.empty else None
    npf = op - nonop if op is not None else None
    orders = int(s.loc[s.return_flag == 0, "invoice_no"].nunique())
    div = lambda a, b: a / b if a is not None and b else None
    r = dict(gross_sales=gross, discounts=disc, returns=ret, net_sales=net, cogs=cogs, gross_profit=gp,
             operating_expenses=opex if not e.empty else None, operating_profit=op, net_profit=npf,
             gross_margin_pct=None if div(gp, net) is None else div(gp, net) * 100,
             net_margin_pct=None if div(npf, net) is None else div(npf, net) * 100,
             orders=orders, avg_order_value=div(net, orders), return_rate_pct=None if not gross else ret / gross * 100,
             units=float(s.units.sum()))
    return {"kpis": {k: num(v) for k, v in r.items()}, "notes": notes, "rows": len(s)}


def _label(ts, level):
    return {"day": ts.strftime("%Y-%m-%d"), "month": ts.strftime("%Y-%m"), "quarter": f"{ts.year}-Q{ts.quarter}", "year": str(ts.year)}[level]


def pnl(level="month", start=None, end=None, branch=None):
    s, e = _f(sales_frame(), start, end, branch), _f(expenses_frame(), start, end, branch)
    if s.empty:
        return []
    f = FREQ[level]
    g = s.groupby(pd.Grouper(key="date", freq=f)).agg(lines=("invoice_no", "size"), gross=("gross", "sum"), discount=("discount", "sum"),
        returns=("returns", "sum"), net_sales=("net_sales", "sum"), cogs=("cogs", "sum"), cost_missing=("cost_missing", "sum"), units=("units", "sum"))
    g = g[g.lines > 0]  # a period with no data is not a period with zero sales
    g["orders"] = s[s.return_flag == 0].groupby(pd.Grouper(key="date", freq=f)).invoice_no.nunique().reindex(g.index).fillna(0)
    g["opex"], g["nonop"] = np.nan, np.nan
    if not e.empty:
        eg = e.groupby([pd.Grouper(key="date", freq=f), "nonop"]).amount.sum().unstack(fill_value=0).reindex(columns=[False, True], fill_value=0)
        g["opex"], g["nonop"] = eg[False].reindex(g.index), eg[True].reindex(g.index).fillna(0)
    ok = g.cost_missing == 0
    g["cogs"] = g.cogs.where(ok)
    g["gross_profit"] = (g.net_sales - g.cogs).where(ok)
    g["operating_profit"] = g.gross_profit - g.opex
    g["net_profit"] = g.operating_profit - g.nonop
    g["margin_pct"] = g.gross_profit / g.net_sales.replace(0, np.nan) * 100
    g["growth_pct"] = g.net_sales.pct_change() * 100
    cols = ["gross", "discount", "returns", "net_sales", "cogs", "gross_profit", "opex", "operating_profit", "net_profit", "margin_pct", "growth_pct", "orders", "units"]
    return [{"period": _label(ts, level), "date": ts.strftime("%Y-%m-%d"), **{c: num(r[c]) for c in cols}} for ts, r in g.iterrows()]


def products(start=None, end=None, branch=None, limit=10):
    s = _f(sales_frame(), start, end, branch)
    if s.empty:
        return dict(top=[], bottom=[], lowest_margin=[], categories=[])
    g = s.groupby(["product_id", "product_name"]).agg(net_sales=("net_sales", "sum"), units=("units", "sum"), cogs=("cogs", "sum"), cm=("cost_missing", "sum")).reset_index()
    g["gross_profit"] = (g.net_sales - g.cogs).where(g.cm == 0)
    g["margin_pct"] = g.gross_profit / g.net_sales.replace(0, np.nan) * 100
    rec = lambda d: [{k: v if isinstance(v, str) else num(v) for k, v in r.items()} for r in d[["product_id", "product_name", "net_sales", "units", "gross_profit", "margin_pct"]].to_dict("records")]
    cats = s.groupby("category").net_sales.sum().reset_index()
    return dict(top=rec(g.nlargest(limit, "net_sales")), bottom=rec(g.nsmallest(limit, "net_sales")),
                lowest_margin=rec(g.dropna(subset=["margin_pct"]).nsmallest(limit, "margin_pct")),
                categories=[{"category": r.category, "net_sales": num(r.net_sales)} for r in cats.itertuples()])


def branches(start=None, end=None, branch=None):
    s = _f(sales_frame(), start, end, None)
    names = dl.load("branches").set_index("branch_id").branch_name.to_dict()
    g = s.groupby("branch_id").net_sales.sum().sort_values(ascending=False)
    return [{"branch_id": b, "name": names.get(b, b), "net_sales": num(v)} for b, v in g.items()]
