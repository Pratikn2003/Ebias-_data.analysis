-- Optional PostgreSQL star schema (future step). The app currently reads CSV files directly.
CREATE TABLE dim_date(date_key INT PRIMARY KEY, date DATE, day INT, week INT, month INT, quarter INT, calendar_year INT, fiscal_year INT);
CREATE TABLE dim_product(product_key SERIAL PRIMARY KEY, product_id TEXT UNIQUE, name TEXT, category TEXT, brand TEXT, sku TEXT);
CREATE TABLE dim_customer(customer_key SERIAL PRIMARY KEY, customer_id TEXT UNIQUE, geography TEXT, first_purchase_date DATE);
CREATE TABLE dim_branch(branch_key SERIAL PRIMARY KEY, branch_id TEXT UNIQUE, name TEXT, city TEXT, state TEXT, region TEXT);
CREATE TABLE fact_sales(sale_line_id BIGSERIAL PRIMARY KEY, invoice_no TEXT, date_key INT REFERENCES dim_date, product_key INT REFERENCES dim_product,
  customer_key INT REFERENCES dim_customer, branch_key INT REFERENCES dim_branch, quantity NUMERIC, unit_price NUMERIC, discount NUMERIC, net_sales NUMERIC, return_flag BOOLEAN);
CREATE TABLE fact_expenses(expense_id TEXT PRIMARY KEY, date_key INT REFERENCES dim_date, branch_key INT REFERENCES dim_branch, category TEXT, amount NUMERIC);
CREATE TABLE fact_inventory_daily(date_key INT, product_key INT, branch_key INT, opening_qty NUMERIC, received_qty NUMERIC, sold_qty NUMERIC, closing_qty NUMERIC);
CREATE TABLE data_quality_log(file_id TEXT, rule_name TEXT, failed_rows INT, severity TEXT, run_timestamp TIMESTAMPTZ DEFAULT now(), status TEXT);
CREATE TABLE audit_log(user_id TEXT, action TEXT, entity TEXT, ts TIMESTAMPTZ DEFAULT now(), request_id TEXT);
CREATE INDEX ON fact_sales(date_key); CREATE INDEX ON fact_sales(branch_key, product_key);
