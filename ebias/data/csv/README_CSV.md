# Editing the CSV files

These seven files are the only data the dashboard reads. Edit them any time; the next page refresh uses the new values.

| File | One row is... | Needed for |
|---|---|---|
| sales_transactions.csv | an invoice line | all sales KPIs |
| product_master.csv | a product | names, categories |
| product_cost_history.csv | a unit cost valid from/to a date | COGS and all profit figures |
| operating_expenses.csv | an expense | operating/net profit |
| inventory_snapshots.csv | stock of a product at a branch on a day | inventory risk |
| budgets.csv | a monthly budget per branch | reserved for budget vs actual |
| branches.csv | a branch/channel | names in filters |

Rules: dates as YYYY-MM-DD (time allowed in invoice_date); numbers without thousands separators; return_flag = 1 for returned lines with positive quantity; leave effective_to empty for a current cost; categories Tax / Finance Cost / Interest are non-operating.
The demo files are SYNTHETIC (source column says so). Replace them with real data, then remove "synthetic" from product_cost_history.source to hide the demo banner.
Backups of anything saved or uploaded through the app are in `_backups/`.
