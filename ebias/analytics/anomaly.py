import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from analytics.kpis import sales_frame, _f, num

LABEL = {"net": "Net sales", "return_rate": "Return rate", "discount_rate": "Discount rate"}


def detect(start=None, end=None, branch=None, contamination=0.03):
    s = _f(sales_frame(), start, end, branch)
    if s.empty:
        return dict(available=False, reason="No sales data.")
    d = s.groupby("date").agg(net=("net_sales", "sum"), ret=("returns", "sum"), gross=("gross", "sum"), disc=("discount", "sum"))
    if len(d) < 30:
        return dict(available=False, reason="Need at least 30 days of data.")
    d["return_rate"] = (d.ret / d.gross.replace(0, np.nan)).fillna(0)
    d["discount_rate"] = (d.disc / d.gross.replace(0, np.nan)).fillna(0)
    X = d[["net", "return_rate", "discount_rate"]]
    med = X.median()
    scale = (1.4826 * (X - med).abs().median()).replace(0, np.nan).fillna(X.std()).replace(0, 1)
    Z = (X - med) / scale
    iso = IsolationForest(contamination=contamination, random_state=0).fit(Z)
    d["score"], d["flag"] = -iso.score_samples(Z), iso.predict(Z) == -1
    out = []
    for dt, r in d[d.flag].sort_values("score", ascending=False).head(30).iterrows():
        col = Z.loc[dt].abs().idxmax()
        z = float(Z.loc[dt, col])
        out.append(dict(date=dt.strftime("%Y-%m-%d"), net_sales=num(r.net), return_rate_pct=num(r.return_rate * 100),
                        severity="high" if abs(z) > 6 else "medium",
                        reason=f"{LABEL[col]} unusually {'high' if z > 0 else 'low'} ({z:+.1f} robust SD from normal)"))
    return dict(available=True, anomalies=out, series=[{"date": i.strftime("%Y-%m-%d"), "net_sales": num(r.net), "flag": bool(r.flag)} for i, r in d.iterrows()])
