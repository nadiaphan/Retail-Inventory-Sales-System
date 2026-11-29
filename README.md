# Retail Inventory & Sales Management System

## Project Overview
This project will develop a retail inventory and sales management system that helps retail managers monitor sales, inventory levels, product demand, and replenishment activity across multiple stores.

## Data Source
### Retail Store Inventory Forecasting Dataset

**Source:** Kaggle  
**Dataset Link:** https://www.kaggle.com/datasets/anirudhchauhan/retail-store-inventory-forecasting-dataset?

This dataset contains retail sales and inventory information across multiple stores and products. The data includes:

- Date
- Store ID
- Product ID
- Product Category
- Region
- Inventory Level
- Units Sold
- Units Ordered
- Demand Forecast
- Price
- Discount
- Weather Condition
- Holiday/Promotion
- Competitor Pricing
- Seasonality

## System Components
- SQL relational database
- Docker containerization
- Interactive dashboard
- Retail sales and inventory analysis

## Expected Capabilities
- Monitor inventory levels
- Identify low-stock products
- Analyze units sold and units ordered
- Compare sales with demand forecasts
- Analyze performance by store, product, category, and region
- Examine the effects of discounts, promotions, and seasonality

## Repository Guide

- `docs/`: Project documentation, including the dataset data dictionary.
- `sql/`: SQL files for the normalized database schema.
- `.env.example`: Example environment configuration.
- `Dockerfile` and `docker-compose.yml`: Docker configuration files.
- `retail_inventory_setup.ipynb`: Retail inventory setup notebook.
- `retail_store_inventory_cleaned.csv`: Cleaned retail inventory dataset.

## Quick start (Docker)

Run these commands from the repository root. Docker Desktop must be running.

1. Copy `.env.example` to `.env` and replace the example passwords with a real local password. Keep `.env` out of GitHub.

   ```powershell
   Copy-Item .env.example .env
   ```

2. Start everything with one command.

   ```powershell
   docker compose up -d
   ```

   This starts three services:

   - `db`: PostgreSQL 16, with data kept in the `postgres_data` volume.
   - `loader`: a one-time job that loads `retail_store_inventory_cleaned.csv` into the database and then exits. If the data is already loaded, it skips the load.
   - `app`: the Streamlit dashboard. It starts only after the loader finishes successfully.

   The first start builds the image and loads 73,100 rows, so it takes longer than later starts.

3. Open http://localhost:8501.

To check the load, run `docker compose logs loader`. On a first start it prints:

```text
Load complete
CSV data rows: 73100
raw_retail_data rows: 73100
daily_inventory_sales rows: 73100
stores rows: 5
products rows: 20
Minimum date: 2022-01-01
Maximum date: 2024-01-01
```

To stop the containers, run `docker compose down`. To also delete the loaded data, run `docker compose down -v`.

The containers always connect to the database at `db:5432`; `docker-compose.yml` sets this. The `DB_HOST` value in `.env` is used only when scripts run on the host (below).

## Running scripts on the host (optional)

To reload the data or run the dashboard outside Docker, first start the database with `docker compose up -d db`. Then set `DB_HOST=localhost` in `.env` and install the packages for Python 3.12.

```powershell
python -m pip install -r requirements.txt
```

To force a full reload from the CSV, run the loader. To load a different CSV, pass its path as an argument or set `CSV_PATH`.

```powershell
python scripts/load_data.py
```

To run the dashboard on the host, use Streamlit.

```powershell
python -m streamlit run app/dashboard.py
```

The dashboard shows the question pages and the shared filters (date range, store, region, category, product) in the left sidebar.
