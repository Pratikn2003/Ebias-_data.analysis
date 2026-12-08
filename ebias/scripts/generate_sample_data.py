"""Creates SYNTHETIC demo CSVs in data/csv/. Re-run any time (existing files are overwritten; backups are NOT made)."""
import numpy as np
import pandas as pd
from pathlib import Path

rng = np.random.default_rng(42)
OUT = Path(__file__).resolve().parent.parent / "data" / "csv"
OUT.mkdir(parents=True, exist_ok=True)

branches = [("BR01", "Kolkata Central", "Kolkata", "West Bengal", "East", "2018-04-01"),
            ("BR02", "Mumbai West", "Mumbai", "Maharashtra", "West", "2019-09-15"),
            ("ONLINE", "Online Store", "", "", "National", "2020-01-01")]
cats = {"Electronics": (800, 5000), "Home": (200, 1500), "Fashion": (300, 2500), "Grocery": (40, 400), "Beauty": (100, 900)}
prod = []
for i in range(30):
    c = list(cats)[i % 5]
    lo, hi = cats[c]
    price = round(float(rng.uniform(lo, hi)), -1)
    prod.append((f"P{i+1:03d}", f"{c} item {i+1}", c, f"Brand{i % 4 + 1}", f"SKU-{i+1:04d}", price, round(price * float(rng.uniform(.55, .8)), 2)))
pd.DataFrame([p[:5] for p in prod], columns=["product_id", "product_name", "category", "brand", "sku"]).to_csv(OUT / "product_master.csv", index=False)
pd.DataFrame(branches, columns=["branch_id", "branch_name", "city", "state", "region", "opened_date"]).to_csv(OUT / "branches.csv", index=False)

cost = []
for p in prod:
    if rng.random() < .3:  # cost change mid-2026
        cost += [(p[0], "2025-01-01", "2026-05-31", p[6], "INR", "synthetic"), (p[0], "2026-06-01", "", round(p[6] * 1.08, 2), "INR", "synthetic")]
    else:
        cost.append((p[0], "2025-01-01", "", p[6], "INR", "synthetic"))
pd.DataFrame(cost, columns=["product_id", "effective_from", "effective_to", "unit_cost", "currency", "source"]).to_csv(OUT / "product_cost_history.csv", index=False)

days = pd.date_range("2025-01-01", "2026-11-30")
low_days = set(rng.choice(len(days), 4, replace=False))
rows, inv_no = [], 1000
for di, d in enumerate(days):
    lam = 18 * (1 + .25 * np.sin(2 * np.pi * d.dayofyear / 365)) * (1.2 if d.dayofweek >= 5 else 1) * (1.5 if d.month in (10, 11, 12) else 1) * (1 + .15 * di / len(days))
    if di in low_days:
        lam *= .2
    for _ in range(rng.poisson(lam)):
        p = prod[rng.integers(30)]
        b = rng.choice(["BR01", "BR02", "ONLINE"], p=[.4, .3, .3])
        q = int(rng.integers(1, 6 if p[2] != "Grocery" else 11))
        disc = round(p[5] * q * float(rng.uniform(0, .15)), 2) if rng.random() < .3 else 0
        inv_no += 1
        t = d + pd.Timedelta(minutes=int(rng.integers(540, 1260)))
        cust = f"C{rng.integers(1, 301):04d}"
        rows.append((f"INV{inv_no}", t.strftime("%Y-%m-%d %H:%M:%S"), p[0], q, p[5], disc, 0, cust, b, "online" if b == "ONLINE" else "store"))
        if rng.random() < (.03 if di != 500 else .5):  # one day with a return spike
            rows.append((f"RET{inv_no}", t.strftime("%Y-%m-%d %H:%M:%S"), p[0], q, p[5], 0, 1, cust, b, "online" if b == "ONLINE" else "store"))
sales = pd.DataFrame(rows, columns=["invoice_no", "invoice_date", "product_id", "quantity", "unit_price", "discount", "return_flag", "customer_id", "branch_id", "channel"])
sales.to_csv(OUT / "sales_transactions.csv", index=False)

base = {"Rent": 40000, "Salaries": 60000, "Utilities": 10000, "Marketing": 20000, "Logistics": 15000}
exp, k = [], 0
for m in pd.period_range("2025-01", "2026-11", freq="M"):
    for b in ("BR01", "BR02", "ONLINE"):
        for c, a in base.items():
            k += 1
            exp.append((f"E{k:05d}", f"{m}-01", b, c, round(a * (.4 if (b == "ONLINE" and c == "Rent") else 1) * float(rng.uniform(.95, 1.05)), 2), "Vendor"))
        if m.month % 3 == 0:
            k += 1; exp.append((f"E{k:05d}", f"{m}-28", b, "Tax", 15000, "Govt"))
pd.DataFrame(exp, columns=["expense_id", "expense_date", "branch_id", "expense_category", "amount", "vendor"]).to_csv(OUT / "operating_expenses.csv", index=False)

sales["d"] = pd.to_datetime(sales.invoice_date).dt.normalize()
last = sales[(sales.d >= "2026-11-01") & (sales.return_flag == 0)].groupby(["d", "branch_id", "product_id"]).quantity.sum()
inv = []
for b in ("BR01", "BR02", "ONLINE"):
    for p in prod:
        stock = int(rng.choice([8, 40, 120, 400], p=[.1, .35, .4, .15]))
        for d in pd.date_range("2026-11-01", "2026-11-30"):
            sold = int(last.get((d, b, p[0]), 0))
            rec = int(rng.integers(20, 80)) if (rng.random() < .05 and stock < 60) else 0
            close = max(stock + rec - sold, 0)
            inv.append((d.strftime("%Y-%m-%d"), b, p[0], stock, rec, min(sold, stock + rec), 0, close)); stock = close
pd.DataFrame(inv, columns=["snapshot_date", "branch_id", "product_id", "opening_qty", "received_qty", "sold_qty", "returned_qty", "closing_qty"]).to_csv(OUT / "inventory_snapshots.csv", index=False)

sales["net"] = sales.quantity * sales.unit_price - sales.discount
mb = sales[sales.return_flag == 0].assign(period=sales.d.dt.strftime("%Y-%m")).groupby(["period", "branch_id"]).net.sum().reset_index()
mb["revenue_budget"] = (mb.net * rng.uniform(.9, 1.1, len(mb))).round(0)
mb["cogs_budget"] = (mb.revenue_budget * .7).round(0)
mb["expense_budget"] = 145000
mb["profit_target"] = (mb.revenue_budget * .3 - 145000).round(0)
mb[["period", "branch_id", "revenue_budget", "cogs_budget", "expense_budget", "profit_target"]].to_csv(OUT / "budgets.csv", index=False)
print("Synthetic demo data written to", OUT, "-", len(sales), "sales lines")
