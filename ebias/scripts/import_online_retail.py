"""Convert the UCI 'Online Retail II' CSV into data/csv/sales_transactions.csv + product_master.csv.
Usage: python scripts/import_online_retail.py data/raw/online_retail_II.csv
UCI licence: CC BY 4.0 (Chen, D. 2012, DOI 10.24432/C5CG6D) - keep attribution.
The dataset has no costs or expenses, so profit stays 'not available' until you fill the other CSVs."""
import sys
from pathlib import Path
import pandas as pd

src = Path(sys.argv[1])
out = Path(__file__).resolve().parent.parent / "data" / "csv"
df = pd.read_csv(src, dtype=str, encoding="latin-1").rename(columns=lambda c: c.strip())
df = df.rename(columns={"Invoice": "invoice_no", "InvoiceNo": "invoice_no", "StockCode": "product_id", "Quantity": "quantity",
                        "InvoiceDate": "invoice_date", "Price": "unit_price", "UnitPrice": "unit_price", "Customer ID": "customer_id", "CustomerID": "customer_id"})
df["return_flag"] = df.invoice_no.str.upper().str.startswith("C").astype(int)
df["quantity"] = pd.to_numeric(df.quantity, errors="coerce").abs()
df["discount"], df["branch_id"], df["channel"] = 0, "ONLINE", "online"
df["customer_id"] = df.customer_id.str.replace(".0", "", regex=False)
cols = ["invoice_no", "invoice_date", "product_id", "quantity", "unit_price", "discount", "return_flag", "customer_id", "branch_id", "channel"]
df[cols].to_csv(out / "sales_transactions.csv", index=False)
pm = df.drop_duplicates("product_id")[["product_id", "Description"]].rename(columns={"Description": "product_name"})
pm.assign(category="Uncategorised", brand="", sku=pm.product_id).to_csv(out / "product_master.csv", index=False)
print(f"Imported {len(df):,} lines. Now add a branch row 'ONLINE' in branches.csv and fill cost/expense CSVs for profit.")
