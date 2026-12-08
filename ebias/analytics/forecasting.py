"""Chronological hold-out; the ML model must beat a seasonal-naive baseline to be used."""
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from analytics.kpis import sales_frame, _f, num


def _X(idx, t0):
    return np.c_[(idx - t0).days, idx.dayofweek, idx.month, idx.day]


def _naive(train, idx):
    last = train.groupby(train.index.dayofweek).last()
    return pd.Series(idx.dayofweek, index=idx).map(last).fillna(train.mean()).values


def forecast(horizon=30, branch=None):
    s = _f(sales_frame(), None, None, branch)
    y = s.groupby("date").net_sales.sum().sort_index() if not s.empty else pd.Series(dtype=float)
    if len(y) < 60:
        return dict(available=False, reason="Need at least 60 days of sales history to forecast.")
    hold = 28
    tr, te = y.iloc[:-hold], y.iloc[-hold:]
    fit = lambda t: GradientBoostingRegressor(n_estimators=150, max_depth=3, random_state=0).fit(_X(t.index, t.index[0]), t.values)
    p_ml, p_nv = fit(tr).predict(_X(te.index, tr.index[0])), _naive(tr, te.index)
    wape = lambda p: float(np.abs(te.values - p).sum() / np.abs(te.values).sum())
    w_ml, w_nv = wape(p_ml), wape(p_nv)
    use_ml = w_ml < w_nv
    sd = float(np.std(te.values - (p_ml if use_ml else p_nv)))
    fut = pd.date_range(y.index[-1] + pd.Timedelta(days=1), periods=horizon)
    pred = fit(y).predict(_X(fut, y.index[0])) if use_ml else _naive(y, fut)
    pred = np.clip(pred, 0, None)
    return dict(available=True, model="GradientBoosting" if use_ml else "SeasonalNaive",
                metrics=dict(wape_model=num(w_ml, 4), wape_baseline=num(w_nv, 4), holdout_days=hold),
                history=[{"date": d.strftime("%Y-%m-%d"), "value": num(v)} for d, v in y.iloc[-120:].items()],
                forecast=[{"date": d.strftime("%Y-%m-%d"), "value": num(v), "lower": num(max(v - 1.96 * sd, 0)), "upper": num(v + 1.96 * sd)} for d, v in zip(fut, pred)])
