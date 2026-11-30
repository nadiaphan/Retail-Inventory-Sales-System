# Data Dictionary - Retail Store Inventory Dataset

**Team notes for the DB project**

Dataset is from Kaggle: [Retail Store Inventory Forecasting Dataset](https://www.kaggle.com/datasets/anirudhchauhan/retail-store-inventory-forecasting-dataset) (by anirudhchauhan)

Basically each row = one product, at one store, on one day. So I'm going to use this list of columns to figure out our tables. The ID-type stuff (store, product) should be their own tables and the daily numbers go in one big fact table.

## Columns

| Column | Type | What it is | Notes |
|---|---|---|---|
| Date | DATE | the day of the observation | one row per day, so this is part of the key |
| Store ID | TEXT | store code | like S001. goes in **stores** table |
| Product ID | TEXT | product code | like P0001. goes in **products** table |
| Category | TEXT | what category the product is in | stored in **daily_inventory_sales** for each source row; good for grouping (Toys, Groceries, etc) |
| Region | TEXT | region listed for the source row | North / South / East / West. stored in **daily_inventory_sales** |
| Inventory Level | INTEGER | how many units are in stock at the store that day | use this to find low stock |
| Units Sold | INTEGER | units sold that day | main sales number |
| Units Ordered | INTEGER | units reordered that day | compare to Units Sold / forecast to see restocking |
| Demand Forecast | NUMERIC | predicted demand for that product/store/day | compare to actual Units Sold to check how accurate the forecast is |
| Price | NUMERIC ($) | price per unit | this is BEFORE the discount |
| Discount | INTEGER (%) | discount % that day | see if discounts actually increase sales |
| Weather Condition | TEXT | weather that day | Sunny / Rainy / Snowy / Cloudy |
| Holiday/Promotion | INTEGER (0/1) | 1 = holiday or promo that day, 0 = not | for seeing if promos help sales |
| Competitor Pricing | NUMERIC ($) | what competitors charge for a similar product | compare with our Price |
| Seasonality | TEXT | season label for the row | Spring / Summer / Autumn / Winter. NOT derived from Date in this dataset (every date has all 4 seasons across its rows) |

## Schema

- **stores**: Store ID (PK)
- **products**: Product ID (PK)
- **daily_inventory_sales**: Date + Store ID + Product ID together as the composite key, then Category, Region, Inventory Level, Units Sold, Units Ordered, Demand Forecast, Price, Discount, Weather Condition, Holiday/Promotion, Competitor Pricing, and Seasonality

The source dataset gives the same store multiple regions and the same product multiple categories, so Region and Category cannot be stable store or product attributes and are kept in the fact table.

Seasonality: we first thought it could be figured out from Date, but the data doesn't work that way. Every one of the 731 dates has all four seasonality values across its rows, so it can't be calculated from Date and isn't redundant. It stays as a column in the fact table, the same as Region and Category.
