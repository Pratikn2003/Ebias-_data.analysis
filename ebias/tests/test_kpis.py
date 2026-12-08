import pandas as pd
import pytest
import config
from analytics import kpis


@pytest.fixture
def csvdir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CSV_DIR", tmp_path)
    (tmp_path / "sales_transactions.csv").write_text(
        "invoice_no,invoice_date,product_id,quantity,unit_price,discount,return_flag,customer_id,branch_id,channel\n"
        "I1,2026-01-05,P1,10,100,50,0,C1,B1,store\n"
        "I2,2026-01-06,P1,2,100,0,0,C2,B1,store\n"
        "R1,2026-01-07,P1,1,100,0,1,C2,B1,store\n")
    (tmp_path / "product_cost_history.csv").write_text("product_id,effective_from,effective_to,unit_cost,currency,source\nP1,2026-01-01,,60,INR,synthetic\n")
    (tmp_path / "operating_expenses.csv").write_text("expense_id,expense_date,branch_id,expense_category,amount,vendor\n1,2026-01-10,B1,Rent,100,x\n2,2026-01-31,B1,Tax,20,x\n")
    return tmp_path


def test_profit_chain(csvdir):
    k = kpis.summary()["kpis"]
    assert k["gross_sales"] == 1200 and k["discounts"] == 50 and k["returns"] == 100
    assert k["net_sales"] == 1050                      # 1200 - 50 - 100
    assert k["cogs"] == 660                            # (10+2-1) * 60
    assert k["gross_profit"] == 390 and k["operating_profit"] == 290 and k["net_profit"] == 270
    assert k["orders"] == 2                            # returns are not orders


def test_missing_cost_means_no_profit(csvdir):
    (csvdir / "product_cost_history.csv").write_text("product_id,effective_from,effective_to,unit_cost,currency,source\n")
    r = kpis.summary()
    assert r["kpis"]["gross_profit"] is None and r["kpis"]["net_profit"] is None and r["notes"]


def test_monthly_pnl_has_no_empty_periods(csvdir):
    rows = kpis.pnl("month")
    assert len(rows) == 1 and rows[0]["period"] == "2026-01"
