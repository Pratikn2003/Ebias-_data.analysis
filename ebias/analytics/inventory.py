import numpy as np
import pandas as pd
from app import data_loader as dl
from analytics.kpis import num


def risk(branch=None, low_days=7, high_days=90):
    inv = dl.load("inventory_snapshots").dropna(subset=["snapshot_date", "closing_qty"])
    if branch and branch != "all":
        inv = inv[inv.branch_id == branch]
    if inv.empty:
        return dict(available=False, reason="No inventory_snapshots.csv data.")
    last = inv.snapshot_date.max()
    avg = inv[inv.snapshot_date > last - pd.Timedelta(days=30)].groupby(["branch_id", "product_id"]).sold_qty.mean()
    cur = inv[inv.snapshot_date == last].set_index(["branch_id", "product_id"]).closing_qty
    names = dl.load("product_master").set_index("product_id").product_name.to_dict()
    rows = []
    for (b, p), q in cur.items():
        a = avg.get((b, p), np.nan)
        cover = q / a if a and a > 0 else np.nan
        status = "Out of stock" if q <= 0 else "Stockout risk" if cover < low_days else "Overstock" if cover > high_days else "No movement" if pd.isna(cover) else "OK"
        if status != "OK":
            rows.append(dict(branch_id=b, product_id=p, product=names.get(p, p), closing_qty=num(q, 0), avg_daily_sales=num(a), days_of_cover=num(cover, 1), status=status))
    order = {"Out of stock": 0, "Stockout risk": 1, "Overstock": 2, "No movement": 3}
    rows.sort(key=lambda r: (order[r["status"]], r["days_of_cover"] if r["days_of_cover"] is not None else 1e9))
    return dict(available=True, as_of=last.strftime("%Y-%m-%d"), items=rows)
