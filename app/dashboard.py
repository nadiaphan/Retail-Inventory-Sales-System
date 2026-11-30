from pathlib import Path
import sys

import pandas as pd
import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db import query_to_df


st.set_page_config(
    page_title="Retail Inventory & Sales System",
    layout="wide",
)


@st.cache_data(ttl=300, show_spinner=False)
def run_query(sql, params=None):
    """Cache database query results for five minutes."""
    return query_to_df(sql, params)


@st.cache_data(ttl=300, show_spinner=False)
def get_filter_options():
    """Read all shared filter values from the database."""
    date_limits = run_query(
        """
        SELECT MIN(date) AS minimum_date, MAX(date) AS maximum_date
        FROM daily_inventory_sales;
        """
    )

    stores = run_query(
        """
        SELECT DISTINCT store_id
        FROM daily_inventory_sales
        ORDER BY store_id;
        """
    )["store_id"].tolist()

    regions = run_query(
        """
        SELECT DISTINCT region
        FROM daily_inventory_sales
        ORDER BY region;
        """
    )["region"].tolist()

    categories = run_query(
        """
        SELECT DISTINCT category
        FROM daily_inventory_sales
        ORDER BY category;
        """
    )["category"].tolist()

    products = run_query(
        """
        SELECT DISTINCT product_id
        FROM daily_inventory_sales
        ORDER BY product_id;
        """
    )["product_id"].tolist()

    return {
        "minimum_date": date_limits.loc[0, "minimum_date"],
        "maximum_date": date_limits.loc[0, "maximum_date"],
        "stores": stores,
        "regions": regions,
        "categories": categories,
        "products": products,
    }


def build_where_clause(start_date, end_date, stores, regions, categories, products):
    """Build fixed SQL filter clauses and a separate parameter list."""
    clauses = ["date BETWEEN %s AND %s"]
    params = [start_date, end_date]

    if stores:
        clauses.append("store_id = ANY(%s)")
        params.append(stores)

    if regions:
        clauses.append("region = ANY(%s)")
        params.append(regions)

    if categories:
        clauses.append("category = ANY(%s)")
        params.append(categories)

    if products:
        clauses.append("product_id = ANY(%s)")
        params.append(products)

    return " WHERE " + " AND ".join(clauses), params


def get_breakdown(dimension, where_clause, params):
    """Return units sold and revenue proxy for one approved dimension."""
    approved_dimensions = {
        "store_id": "store_id",
        "region": "region",
        "category": "category",
        "product_id": "product_id",
    }

    if dimension not in approved_dimensions:
        raise ValueError("Unsupported performance breakdown.")

    column_name = approved_dimensions[dimension]
    sql = f"""
        SELECT
            {column_name} AS breakdown,
            SUM(units_sold)::bigint AS total_units_sold,
            ROUND(
                SUM(units_sold * price * (1 - discount / 100.0)),
                2
            ) AS revenue_proxy
        FROM daily_inventory_sales
        {where_clause}
        GROUP BY {column_name}
        ORDER BY total_units_sold DESC, {column_name};
    """

    result = run_query(sql, params)

    if not result.empty:
        result["total_units_sold"] = pd.to_numeric(result["total_units_sold"])
        result["revenue_proxy"] = pd.to_numeric(result["revenue_proxy"])

    return result


def show_breakdown(title, dimension, where_clause, params):
    """Show one breakdown as native Streamlit charts and a table."""
    st.subheader(title)
    result = get_breakdown(dimension, where_clause, params)

    if result.empty:
        st.info("No data matches the selected filters.")
        return

    chart_data = result.set_index("breakdown")
    units_column, revenue_column = st.columns(2)

    with units_column:
        st.write("Total Units Sold")
        st.bar_chart(chart_data[["total_units_sold"]])

    with revenue_column:
        st.write("Revenue Proxy ($)")
        st.bar_chart(chart_data[["revenue_proxy"]])

    table = result.rename(
        columns={
            "breakdown": title.replace("By ", ""),
            "total_units_sold": "Total Units Sold",
            "revenue_proxy": "Revenue Proxy ($)",
        }
    )
    st.dataframe(table, hide_index=True, use_container_width=True)


def show_sales_forecast_page(where_clause, params):
    """Render Question 2: actual sales compared with forecasted demand."""
    st.title("Sales vs. Forecast")

    sql = f"""
        SELECT date,
               SUM(units_sold) AS actual_units,
               SUM(demand_forecast) AS forecast_units
        FROM daily_inventory_sales
        {where_clause}
        GROUP BY date
        ORDER BY date;
    """
    result = run_query(sql, params)

    if result.empty:
        st.info("No data matches the selected filters.")
        return

    result["date"] = pd.to_datetime(result["date"])
    result["actual_units"] = pd.to_numeric(result["actual_units"])
    result["forecast_units"] = pd.to_numeric(result["forecast_units"])

    actual = result["actual_units"].sum()
    forecast = result["forecast_units"].sum()

    actual_col, forecast_col, gap_col = st.columns(3)
    actual_col.metric("Actual Units Sold", f"{actual:,.0f}")
    forecast_col.metric("Forecasted Demand", f"{forecast:,.0f}")
    gap_col.metric("Actual Minus Forecast", f"{actual - forecast:+,.0f}")

    chart_data = result.set_index("date").rename(
        columns={
            "actual_units": "Actual Units Sold",
            "forecast_units": "Forecasted Demand",
        }
    )
    st.line_chart(chart_data)
    st.caption("A negative gap means actual sales were below forecast.")

    st.write(
        "Forecast error is measured per row (one store, product, and day). "
        "Average absolute error = average of |Units Sold − Demand Forecast|. "
        "Average bias = average of (Units Sold − Demand Forecast); a negative "
        "bias means the forecast was usually too high."
    )
    show_forecast_error("Forecast Error By Category", "category", where_clause, params)
    show_forecast_error("Forecast Error By Product", "product_id", where_clause, params)


def get_forecast_error(dimension, where_clause, params):
    """Return forecast error for one approved dimension."""
    approved_dimensions = {
        "category": "category",
        "product_id": "product_id",
    }

    if dimension not in approved_dimensions:
        raise ValueError("Unsupported forecast error breakdown.")

    column_name = approved_dimensions[dimension]
    sql = f"""
        SELECT
            {column_name} AS breakdown,
            ROUND(AVG(ABS(units_sold - demand_forecast)), 2)
                AS average_absolute_error,
            ROUND(AVG(units_sold - demand_forecast), 2) AS average_bias,
            COUNT(*) AS row_count
        FROM daily_inventory_sales
        {where_clause}
        GROUP BY {column_name}
        ORDER BY average_absolute_error DESC, {column_name};
    """

    result = run_query(sql, params)

    if not result.empty:
        for column in ["average_absolute_error", "average_bias", "row_count"]:
            result[column] = pd.to_numeric(result[column])

    return result


def show_forecast_error(title, dimension, where_clause, params):
    """Show forecast error as a bar chart and a table."""
    st.subheader(title)
    result = get_forecast_error(dimension, where_clause, params)

    if result.empty:
        st.info("No data matches the selected filters.")
        return

    label = "Category" if dimension == "category" else "Product"
    st.bar_chart(
        result,
        x="breakdown",
        y="average_absolute_error",
        x_label=label,
        y_label="Average Absolute Error (units per day)",
        sort="-average_absolute_error",
    )

    table = result.rename(
        columns={
            "breakdown": label,
            "average_absolute_error": "Average Absolute Error",
            "average_bias": "Average Bias",
            "row_count": "Rows",
        }
    )
    st.dataframe(table, hide_index=True, width="stretch")

def show_performance_page(where_clause, params, start_date, end_date):
    """Render Question 4: performance breakdowns."""
    st.title("Performance Breakdowns")
    st.write(
        "Revenue proxy = Units Sold * Price * (1 − Discount / 100)."
    )

    count_sql = f"""
        SELECT COUNT(*) AS row_count
        FROM daily_inventory_sales
        {where_clause};
    """
    row_count = int(run_query(count_sql, params).loc[0, "row_count"])

    date_column, row_column = st.columns(2)
    date_column.metric(
        "Date Range",
        f"{start_date:%Y-%m-%d} to {end_date:%Y-%m-%d}",
    )
    row_column.metric("Rows", f"{row_count:,}")

    show_breakdown("By Store", "store_id", where_clause, params)
    show_breakdown("By Region", "region", where_clause, params)
    show_breakdown("By Category", "category", where_clause, params)
    show_breakdown("By Product", "product_id", where_clause, params)


def show_replenishment_page(where_clause, params, start_date, end_date):
    """Render Question 3: replenishment check."""
    st.title("Replenishment Check")

    summary_sql = f"""
        SELECT
            COUNT(*) AS row_count,
            SUM(units_sold)::bigint AS total_units_sold,
            SUM(units_ordered)::bigint AS total_units_ordered,
            (SUM(units_ordered) - SUM(units_sold))::bigint AS order_gap
        FROM daily_inventory_sales
        {where_clause};
    """
    summary = run_query(summary_sql, params).iloc[0]

    trend_sql = f"""
        SELECT
            date,
            SUM(units_sold)::bigint AS units_sold,
            SUM(units_ordered)::bigint AS units_ordered
        FROM daily_inventory_sales
        {where_clause}
        GROUP BY date
        ORDER BY date;
    """
    trend = run_query(trend_sql, params)

    risk_sql = f"""
        WITH filtered_data AS (
            SELECT
                date,
                store_id,
                product_id,
                inventory_level,
                units_sold,
                units_ordered
            FROM daily_inventory_sales
            {where_clause}
        ),
        totals AS (
            SELECT
                store_id,
                product_id,
                SUM(units_sold)::bigint AS total_units_sold,
                SUM(units_ordered)::bigint AS total_units_ordered,
                (SUM(units_ordered) - SUM(units_sold))::bigint AS order_gap,
                MIN(date) AS first_date,
                MAX(date) AS latest_date
            FROM filtered_data
            GROUP BY store_id, product_id
        )
        SELECT
            totals.store_id,
            totals.product_id,
            totals.total_units_sold,
            totals.total_units_ordered,
            totals.order_gap,
            first_day.inventory_level AS starting_inventory,
            latest_day.inventory_level AS latest_inventory,
            (latest_day.inventory_level - first_day.inventory_level)
                AS inventory_change
        FROM totals
        JOIN filtered_data AS first_day
            ON totals.store_id = first_day.store_id
            AND totals.product_id = first_day.product_id
            AND totals.first_date = first_day.date
        JOIN filtered_data AS latest_day
            ON totals.store_id = latest_day.store_id
            AND totals.product_id = latest_day.product_id
            AND totals.latest_date = latest_day.date
        WHERE totals.total_units_ordered < totals.total_units_sold
          AND latest_day.inventory_level < first_day.inventory_level
        ORDER BY totals.order_gap, inventory_change,
                 totals.store_id, totals.product_id;
    """
    risk = run_query(risk_sql, params)

    date_column, row_column, risk_column = st.columns(3)
    date_column.metric(
        "Date Range",
        f"{start_date:%Y-%m-%d} to {end_date:%Y-%m-%d}",
    )
    row_column.metric("Rows", f"{int(summary['row_count']):,}")
    risk_column.metric("At-Risk Pairs", f"{len(risk):,}")

    sold_column, ordered_column, gap_column = st.columns(3)
    sold_column.metric("Total Units Sold", f"{int(summary['total_units_sold']):,}")
    ordered_column.metric(
        "Total Units Ordered",
        f"{int(summary['total_units_ordered']):,}",
    )
    gap_column.metric("Order Gap", f"{int(summary['order_gap']):,}")

    st.subheader("Units Sold and Ordered")
    if trend.empty:
        st.info("No data matches the selected filters.")
    else:
        trend["units_sold"] = pd.to_numeric(trend["units_sold"])
        trend["units_ordered"] = pd.to_numeric(trend["units_ordered"])
        st.line_chart(trend.set_index("date")[["units_sold", "units_ordered"]])

    st.subheader("Orders Lag Sales While Inventory Falls")
    st.write(
        "This table lists store and product pairs that sold more units than "
        "they ordered and ended the period with less inventory than they "
        "started with."
    )
    if risk.empty:
        st.info("No store-product combinations meet both risk conditions.")
    else:
        risk_table = risk.rename(
            columns={
                "store_id": "Store",
                "product_id": "Product",
                "total_units_sold": "Units Sold",
                "total_units_ordered": "Units Ordered",
                "order_gap": "Order Gap",
                "starting_inventory": "Starting Inventory",
                "latest_inventory": "Latest Inventory",
                "inventory_change": "Inventory Change",
            }
        )
        st.dataframe(risk_table, hide_index=True, width="stretch")


def show_average_breakdown(title, result, label_column):
    """Show one driver average as a bar chart and a table."""
    st.subheader(title)

    if result.empty:
        st.info("No data matches the selected filters.")
        return

    result["average_units_sold"] = pd.to_numeric(
        result["average_units_sold"]
    )
    chart_data = result.set_index("driver_group")[["average_units_sold"]]
    st.bar_chart(chart_data)

    table = result.rename(
        columns={
            "driver_group": label_column,
            "average_units_sold": "Average Units Sold",
            "row_count": "Rows",
        }
    )
    st.dataframe(table, hide_index=True, width="stretch")


def show_driver_page(where_clause, params, start_date, end_date):
    """Render Question 5: driver analysis."""
    st.title("Driver Analysis")

    count_sql = f"""
        SELECT COUNT(*) AS row_count
        FROM daily_inventory_sales
        {where_clause};
    """
    row_count = int(run_query(count_sql, params).loc[0, "row_count"])

    date_column, row_column = st.columns(2)
    date_column.metric(
        "Date Range",
        f"{start_date:%Y-%m-%d} to {end_date:%Y-%m-%d}",
    )
    row_column.metric("Rows", f"{row_count:,}")

    promotion_sql = f"""
        SELECT
            CASE
                WHEN holiday_promotion = 1 THEN 'Holiday/Promotion'
                ELSE 'No Holiday/Promotion'
            END AS driver_group,
            ROUND(AVG(units_sold), 2) AS average_units_sold,
            COUNT(*) AS row_count
        FROM daily_inventory_sales
        {where_clause}
        GROUP BY holiday_promotion
        ORDER BY holiday_promotion;
    """
    promotion = run_query(promotion_sql, params)
    show_average_breakdown(
        "Promotion",
        promotion,
        "Holiday/Promotion",
    )

    discount_sql = f"""
        SELECT
            CASE
                WHEN discount = 0 THEN '0%%'
                WHEN discount BETWEEN 1 AND 10 THEN '1-10%%'
                WHEN discount BETWEEN 11 AND 19 THEN '11-19%%'
                ELSE '20%%+'
            END AS driver_group,
            ROUND(AVG(units_sold), 2) AS average_units_sold,
            COUNT(*) AS row_count
        FROM daily_inventory_sales
        {where_clause}
        GROUP BY
            CASE
                WHEN discount = 0 THEN '0%%'
                WHEN discount BETWEEN 1 AND 10 THEN '1-10%%'
                WHEN discount BETWEEN 11 AND 19 THEN '11-19%%'
                ELSE '20%%+'
            END
        ORDER BY MIN(discount);
    """
    discount = run_query(discount_sql, params)
    show_average_breakdown("By Discount Band", discount, "Discount Band")

    weather_sql = f"""
        SELECT
            weather_condition AS driver_group,
            ROUND(AVG(units_sold), 2) AS average_units_sold,
            COUNT(*) AS row_count
        FROM daily_inventory_sales
        {where_clause}
        GROUP BY weather_condition
        ORDER BY weather_condition;
    """
    weather = run_query(weather_sql, params)
    show_average_breakdown("Weather", weather, "Weather")

    seasonality_sql = f"""
        SELECT
            seasonality AS driver_group,
            ROUND(AVG(units_sold), 2) AS average_units_sold,
            COUNT(*) AS row_count
        FROM daily_inventory_sales
        {where_clause}
        GROUP BY seasonality
        ORDER BY seasonality;
    """
    seasonality = run_query(seasonality_sql, params)
    show_average_breakdown("Season", seasonality, "Season")

    price_gap_sql = f"""
        SELECT
            ROUND(price - competitor_pricing, 0) AS price_gap,
            ROUND(AVG(units_sold), 2) AS average_units_sold,
            COUNT(*) AS row_count
        FROM daily_inventory_sales
        {where_clause}
        GROUP BY ROUND(price - competitor_pricing, 0)
        ORDER BY price_gap;
    """
    price_gap = run_query(price_gap_sql, params)

    st.subheader("Price Difference")
    st.write(
        "Price difference is our price minus the competitor price."
    )
    if price_gap.empty:
        st.info("No data matches the selected filters.")
    else:
        price_gap["price_gap"] = pd.to_numeric(price_gap["price_gap"])
        price_gap["average_units_sold"] = pd.to_numeric(
            price_gap["average_units_sold"]
        )
        st.scatter_chart(
            price_gap,
            x="price_gap",
            y="average_units_sold",
        )
        price_gap_table = price_gap.rename(
            columns={
                "price_gap": "Price Gap ($)",
                "average_units_sold": "Average Units Sold",
                "row_count": "Rows",
            }
        )
        st.dataframe(price_gap_table, hide_index=True, width="stretch")

def show_inventory_health_page(where_clause, params):
    """Render Question 1: inventory health and low-stock items."""
    st.title("Inventory Health")
    st.caption(
        "Uses the latest matching inventory record for each store and product "
        "within the selected filters."
    )

    threshold = st.number_input(
        "Low-stock threshold (units)",
        min_value=0,
        value=50,
        step=1,
    )

    sql = f"""
        SELECT DISTINCT ON (store_id, product_id)
            date, store_id, product_id, category, region, inventory_level
        FROM daily_inventory_sales
        {where_clause}
        ORDER BY store_id, product_id, date DESC;
    """
    inventory = run_query(sql, params)
    if inventory.empty:
        st.info("No inventory records match the selected filters.")
        return

    inventory["inventory_level"] = pd.to_numeric(inventory["inventory_level"])
    known_stock = inventory.dropna(subset=["inventory_level"])
    if known_stock.empty:
        st.info("The latest matching records have no inventory levels.")
        return

    low_stock = known_stock.loc[
        known_stock["inventory_level"] <= threshold
    ].sort_values(["inventory_level", "store_id", "product_id"])

    units, tracked, flagged = st.columns(3)
    units.metric("Total Units in Stock", f"{known_stock['inventory_level'].sum():,.0f}")
    tracked.metric("Store–Product Pairs With Stock Data", f"{len(known_stock):,}")
    flagged.metric("Low-Stock Pairs", f"{len(low_stock):,}")

    st.subheader("Low-Stock List")
    st.caption(f"Showing products with {threshold:,} units or fewer at a store.")
    if low_stock.empty:
        st.info("No store–product pairs meet the low-stock threshold.")
        return

    st.dataframe(
        low_stock.rename(
            columns={
                "date": "Inventory Date",
                "store_id": "Store",
                "product_id": "Product",
                "category": "Category",
                "region": "Region",
                "inventory_level": "Units in Stock",
            }
        ),
        hide_index=True,
        width="stretch",
    )
st.sidebar.title("Dashboard")
page = st.sidebar.radio(
    "Section",
    [
        "1. Inventory Health",
        "2. Sales vs. Forecast",
        "3. Replenishment Check",
        "4. Performance Breakdowns",
        "5. Driver Analysis",
    ],
    index=2,
)

try:
    filter_options = get_filter_options()
except Exception as error:
    st.error(f"Database connection failed: {error}")
    st.stop()

st.sidebar.header("Filters")
selected_dates = st.sidebar.date_input(
    "Date Range",
    value=(filter_options["minimum_date"], filter_options["maximum_date"]),
    min_value=filter_options["minimum_date"],
    max_value=filter_options["maximum_date"],
)

if isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 2:
    start_date, end_date = selected_dates
else:
    start_date = selected_dates
    end_date = selected_dates

selected_stores = st.sidebar.multiselect("Store", filter_options["stores"])
selected_regions = st.sidebar.multiselect("Region", filter_options["regions"])
selected_categories = st.sidebar.multiselect(
    "Category", filter_options["categories"]
)
selected_products = st.sidebar.multiselect("Product", filter_options["products"])

where_clause, query_params = build_where_clause(
    start_date,
    end_date,
    selected_stores,
    selected_regions,
    selected_categories,
    selected_products,
)

if page == "1. Inventory Health":
    show_inventory_health_page(where_clause, query_params)
elif page == "2. Sales vs. Forecast":
    show_sales_forecast_page(where_clause, query_params)
elif page == "3. Replenishment Check":
    show_replenishment_page(
        where_clause,
        query_params,
        start_date,
        end_date,
    )
elif page == "4. Performance Breakdowns":
    show_performance_page(
        where_clause,
        query_params,
        start_date,
        end_date,
    )
else:
    show_driver_page(
        where_clause,
        query_params,
        start_date,
        end_date,
    )
