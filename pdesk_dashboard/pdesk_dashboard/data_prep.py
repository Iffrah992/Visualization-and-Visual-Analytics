"""
data_prep.py - cleans and prepares the Pondesk order data for the dashboard.

Inputs  (3 data sources):
    data/raw/pdesk_orders.xlsx          - order lines exported from the Pondesk shop
    data/lookup/country_lookup.csv      - country -> ISO-3 code + region
    data/lookup/exchange_rates.csv      - currency symbol -> rate to GBP

Output:
    data/processed/orders_clean.csv     - one row per order line, cleaned + derived columns

Run on its own (python data_prep.py) to see the data quality report,
or let app.py call it automatically.
"""
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
RAW_FILE = BASE / "data" / "raw" / "pdesk_orders.xlsx"
COUNTRY_FILE = BASE / "data" / "lookup" / "country_lookup.csv"
RATES_FILE = BASE / "data" / "lookup" / "exchange_rates.csv"
OUT_FILE = BASE / "data" / "processed" / "orders_clean.csv"

# Raw country names that need fixing before joining with the lookup table
COUNTRY_FIXES = {
    "FX": "France",                      # "FX" = Metropolitan France code
    "Hong Kong S.A.R.": "Hong Kong",
    "Guernsey and Alderney": "Guernsey",
}

# Different spellings of the same brand -> one name
BRAND_FIXES = {
    "GIGABYTE": "Gigabyte",
    "Gigabyte Technology": "Gigabyte",
    "ASUSTeK COMPUTER": "ASUS",
    "Asus": "ASUS",
    "Picopc": "PICOPC",
    "Kingston Technology": "Kingston",
}

# Brands that appear only inside product names (used when the brand column is empty)
EXTRA_BRANDS = ["GL.iNet", "XGIMI", "HooDisk", "pfSense", "Stonkam", "Kingston", "KONX",
                "Sierra", "KingSpec", "Delta", "ShiMeta", "Crucial", "COMFAST", "AMD", "KingFast"]

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def brand_from_name(name, known_brands):
    """Use the first word of the product name as brand if it is a known brand
    (e.g. 'Intel® J1900 ...' -> 'Intel'), otherwise 'Generic / unbranded'."""
    first = str(name).split()[0]
    first = first.replace("®", "").replace("™", "").replace("Â", "").strip(",").lower()
    return known_brands.get(first, "Generic / unbranded")


def stock_status(value):
    """The stock column mixes text ('In Stock') and numbers (9, 0) -> one clean category."""
    if pd.isna(value):
        return "Unknown"
    if isinstance(value, str):
        return "In stock" if value.strip().lower() == "in stock" else "Out of stock"
    return "In stock" if value > 0 else "Out of stock"


def prepare(save=True, verbose=True):
    report = []
    df = pd.read_excel(RAW_FILE)
    report.append(f"Raw rows: {len(df)}, columns: {df.shape[1]}")

    # 1. Tidy text columns (strip spaces)
    for col in ["brand", "product_name", "category", "subcategory", "currency",
                "supplier", "country", "city", "order_status"]:
        df[col] = df[col].astype("string").str.strip()
    df["city"] = df["city"].str.title()

    # 2. Remove exact duplicate rows
    dups = int(df.duplicated().sum())
    df = df.drop_duplicates()
    report.append(f"Removed exact duplicate rows: {dups}")

    # 3. Remove invalid rows (price of 0 = test/free orders)
    invalid = int((df["unit_price"] <= 0).sum())
    df = df[df["unit_price"] > 0]
    report.append(f"Removed rows with zero price: {invalid}")

    # 4. Check total = unit price x quantity
    mismatch = int(((df["unit_price"] * df["quantity"] - df["total_price"]).abs() > 0.05).sum())
    report.append(f"Rows where total != unit_price x quantity: {mismatch}")

    # 5. Data types: order_id mixed int/text -> text; date + time -> one datetime
    df["order_id"] = df["order_id"].astype(str)
    df["order_datetime"] = pd.to_datetime(
        df["order_date"].dt.strftime("%Y-%m-%d") + " " + df["order_time"].astype(str)
    )

    # 6. Missing values
    missing_brand = int(df["brand"].isna().sum())
    known = {b.lower(): b for b in list(df["brand"].dropna().unique()) + EXTRA_BRANDS}
    df["brand"] = df["brand"].fillna(df["product_name"].map(lambda n: brand_from_name(n, known)))
    df["brand"] = df["brand"].replace(BRAND_FIXES)
    report.append(f"Missing brands filled from product name: {missing_brand}")

    missing_cat = int(df["category"].isna().sum())
    df["category"] = df["category"].fillna("Uncategorised")
    report.append(f"Missing categories set to 'Uncategorised': {missing_cat}")

    # subcategory is ~90% empty and supplier has only one value -> no analytical value
    df = df.drop(columns=["subcategory", "supplier"])
    report.append("Dropped columns: subcategory (mostly empty), supplier (single value)")

    # 7. Stock: mixed text/numbers -> clean category
    df["stock_status"] = df["stock"].map(stock_status)
    df = df.drop(columns=["stock"])

    # 8. Combine with country lookup (ISO code + region)
    df["country"] = df["country"].replace(COUNTRY_FIXES)
    countries = pd.read_csv(COUNTRY_FILE)
    df = df.merge(countries, on="country", how="left")
    unmatched = df.loc[df["iso3"].isna(), "country"].unique().tolist()
    report.append(f"Countries not found in lookup: {unmatched or 'none'}")
    df["region"] = df["region"].fillna("Other")

    # 9. Combine with exchange rates -> all revenue in GBP so orders can be compared
    rates = pd.read_csv(RATES_FILE)
    df = df.merge(rates, left_on="currency", right_on="currency_symbol", how="left")
    df["revenue_gbp"] = (df["total_price"] * df["rate_to_gbp"]).round(2)
    df["unit_price_gbp"] = (df["unit_price"] * df["rate_to_gbp"]).round(2)
    df = df.drop(columns=["currency_symbol"])

    # 10. Derived time variables
    df["year"] = df["order_datetime"].dt.year
    df["month"] = df["order_datetime"].dt.to_period("M").dt.to_timestamp()
    df["weekday"] = pd.Categorical(df["order_datetime"].dt.day_name(), categories=WEEKDAYS, ordered=True)
    df["hour"] = df["order_datetime"].dt.hour

    # 11. Derived categories
    df["price_band"] = pd.cut(
        df["unit_price_gbp"], bins=[0, 100, 300, 600, 1500, float("inf")],
        labels=["< £100", "£100-300", "£300-600", "£600-1.5k", "> £1.5k"],
    )
    df["is_bulk_line"] = df["quantity"] >= 10   # B2B / bulk purchase flag

    # 12. Aggregation to order level (an order can have several lines)
    order_value = df.groupby("order_id")["revenue_gbp"].transform("sum")
    df["order_value_gbp"] = order_value.round(2)
    df["order_size"] = pd.cut(
        order_value, bins=[0, 250, 500, 1000, 5000, float("inf")],
        labels=["Small (<£250)", "Medium (£250-500)", "Large (£500-1k)",
                "Very large (£1-5k)", "Bulk (>£5k)"],
    )

    report.append(f"Clean rows: {len(df)}, orders: {df['order_id'].nunique()}, "
                  f"countries: {df['country'].nunique()}, period: "
                  f"{df['order_datetime'].min():%Y-%m-%d} to {df['order_datetime'].max():%Y-%m-%d}")

    if save:
        OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(OUT_FILE, index=False)
        report.append(f"Saved: {OUT_FILE}")
    if verbose:
        print("=== Data preparation report ===")
        print("\n".join(" - " + line for line in report))
    return df


def load_clean():
    """Used by app.py: read the processed file (create it first if missing)."""
    if not OUT_FILE.exists():
        prepare()
    df = pd.read_csv(OUT_FILE, parse_dates=["order_datetime", "month"])
    df["weekday"] = pd.Categorical(df["weekday"], categories=WEEKDAYS, ordered=True)
    df["order_id"] = df["order_id"].astype(str)
    return df


if __name__ == "__main__":
    prepare()
