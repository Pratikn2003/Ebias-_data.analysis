"""AI business assistant. Only calls approved read-only tools (no SQL, no writes).
Numbers always come from the tools; an optional LLM (Gemini/OpenAI) only rewords them."""
import json
import os
import pandas as pd
import requests
import config
from analytics import kpis, forecasting, anomaly, inventory


def _m(v):
    return "not available" if v is None else f"{config.CURRENCY} {v:,.0f}"


def _chg(a, b):
    return "n/a" if a is None or b in (None, 0) else f"{(a - b) / abs(b) * 100:+.1f}%"


def _periods(kind, ref, last_year):
    n = {"month": 1, "quarter": 3, "year": 12}[kind]
    start = {"month": ref.replace(day=1), "quarter": ref.to_period("Q").start_time, "year": ref.replace(month=1, day=1)}[kind].normalize()
    off = pd.DateOffset(months=12 if last_year else n)
    return (start, ref), (start - off, ref - off)


def _llm(question, evidence):
    prompt = ("Answer the business question in 3-5 sentences using ONLY the verified results below. State the period and filters. "
              "If a value is null say it is not available. Never invent numbers or causes.\n"
              f"Question: {question}\nResults JSON: {json.dumps(evidence, default=str)[:12000]}")
    try:
        if os.getenv("GEMINI_API_KEY"):
            m = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                              headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=30)
            return r.json()["candidates"][0]["content"]["parts"][0]["text"]
        if os.getenv("OPENAI_API_KEY"):
            r = requests.post("https://api.openai.com/v1/chat/completions", headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
                              json={"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"), "messages": [{"role": "system", "content": "You are a careful business analyst."}, {"role": "user", "content": prompt}]}, timeout=30)
            return r.json()["choices"][0]["message"]["content"]
    except Exception:
        return None
    return None


def _llm_chat(question):
    system = ("You are a helpful general-purpose assistant. Answer the user's question directly. "
              "You do not have access to EBIAS sales data or dashboard tools in this conversation. "
              "Never claim to have checked business data or performed an action.")
    if os.getenv("GEMINI_API_KEY"):
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
            json={"contents": [{"parts": [{"text": f"{system}\n\nUser question: {question}"}]}]},
            timeout=30,
        )
        response.raise_for_status()
        text = response.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    elif os.getenv("OPENAI_API_KEY"):
        response = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
            json={
                "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}],
            },
            timeout=30,
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"].strip()
    else:
        return None
    if not text:
        raise ValueError("The AI provider returned an empty answer.")
    return text


def answer(question, start=None, end=None, branch=None):
    q, filt = question.lower(), dict(start=start, end=end, branch=branch)
    sf = kpis.sales_frame()
    if sf.empty:
        ai = _llm_chat(question)
        if ai:
            return dict(answer=ai, tool="general_chat", filters=filt, evidence={}, llm_used=True)
        return dict(answer="No sales data is loaded yet. Add rows to sales_transactions.csv.", tool=None, evidence={})
    ref = sf.date.max()
    if any(w in q for w in ("forecast", "predict", "next week", "next month")):
        h = 7 if "week" in q else 90 if "quarter" in q else 30
        ev, tool = forecasting.forecast(h, branch), "get_forecast"
        if not ev["available"]:
            text = ev["reason"]
        else:
            tot = sum(f["value"] for f in ev["forecast"])
            text = f"{ev['model']} forecasts net sales of about {_m(tot)} over the next {h} days (hold-out WAPE {ev['metrics']['wape_model']:.1%} vs baseline {ev['metrics']['wape_baseline']:.1%})."
        ev = {k: v for k, v in ev.items() if k != "history"}
    elif any(w in q for w in ("anomal", "unusual", "suspicious", "abnormal")):
        ev, tool = anomaly.detect(start, end, branch), "get_anomalies"
        top = ev.get("anomalies", [])[:3]
        text = ev.get("reason") or ("No unusual days found." if not top else "Most unusual days: " + "; ".join(f"{a['date']} - {a['reason']}" for a in top))
        ev = {"anomalies": ev.get("anomalies", [])[:10]} if ev["available"] else ev
    elif any(w in q for w in ("stock", "inventory", "reorder")):
        ev, tool = inventory.risk(branch), "get_inventory_risk"
        items = ev.get("items", [])[:5]
        text = ev.get("reason") or ("No stock risks found." if not items else f"As of {ev['as_of']}: " + "; ".join(f"{i['product']} at {i['branch_id']} - {i['status']} ({i['days_of_cover']} days cover)" for i in items))
        ev = {**ev, "items": items} if ev["available"] else ev
    elif any(w in q for w in ("margin", "best", "worst", "top", "bottom", "lowest", "highest")):
        ev, tool = kpis.products(start, end, branch, 5), "get_top_bottom_entities"
        key = "lowest_margin" if "margin" in q else "bottom" if any(w in q for w in ("worst", "bottom", "lowest")) else "top"
        rows = ev[key]
        text = (f"No data for that ranking (margin needs unit costs)." if not rows else f"{key.replace('_', ' ').title()} products: " + "; ".join(
            f"{r['product_name']} ({_m(r['net_sales'])}" + (f", margin {r['margin_pct']:.1f}%" if r['margin_pct'] is not None else "") + ")" for r in rows))
        ev = {key: rows}
    elif any(w in q for w in ("compare", "last month", "quarter", "year", "why", "fall", "drop", "decline", "versus", " vs ")):
        kind = "quarter" if "quarter" in q else "year" if "year" in q and "last year" not in q else "month"
        (a0, a1), (b0, b1) = _periods(kind, ref, "last year" in q)
        A, B = kpis.summary(a0, a1, branch), kpis.summary(b0, b1, branch)
        ev, tool = dict(period_a=f"{a0:%Y-%m-%d} to {a1:%Y-%m-%d}", period_b=f"{b0:%Y-%m-%d} to {b1:%Y-%m-%d}", a=A["kpis"], b=B["kpis"]), "compare_periods"
        ka, kb = A["kpis"], B["kpis"]
        lines = [f"{lab}: {_m(ka[k])} vs {_m(kb[k])} ({_chg(ka[k], kb[k])})" for lab, k in (("Net sales", "net_sales"), ("COGS", "cogs"), ("Operating expenses", "operating_expenses"), ("Net profit", "net_profit"))]
        d = {k: ka[k] - kb[k] for k in ("net_sales", "cogs", "operating_expenses") if ka[k] is not None and kb[k] is not None}
        mover = f" Largest absolute mover: {max(d, key=lambda k: abs(d[k])).replace('_', ' ')}." if d else ""
        text = f"{ev['period_a']} vs {ev['period_b']}. " + "; ".join(lines) + "." + mover + " (Causes beyond these figures cannot be determined from the data.)"
    elif any(w in q for w in ("sales", "revenue", "profit", "orders", "kpi", "summary", "performance", "transactions")):
        ev, tool = kpis.summary(start or str(ref - pd.Timedelta(days=29))[:10], end, branch), "get_kpi"
        k = ev["kpis"]
        text = f"Net sales {_m(k['net_sales'])}, gross profit {_m(k['gross_profit'])}, net profit {_m(k['net_profit'])}, {k['orders']} orders, average order value {_m(k['avg_order_value'])}."
        if ev["notes"]:
            text += " Note: " + " ".join(ev["notes"])
    else:
        ai = _llm_chat(question)
        if ai:
            return dict(answer=ai, tool="general_chat", filters=filt, evidence={}, llm_used=True)
        return dict(
            answer="General questions need a configured GEMINI_API_KEY or OPENAI_API_KEY. "
                   "Business-data questions are answered using the available read-only analytics.",
            tool="general_chat",
            filters=filt,
            evidence={},
            llm_used=False,
        )
    ai = _llm(question, ev)
    return dict(answer=ai or text, tool=tool, filters=filt, evidence=ev, llm_used=bool(ai))
