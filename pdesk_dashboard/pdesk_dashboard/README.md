# Pondesk Sales Dashboard

Interactive dashboard for exploring online order data of Pondesk (mini PCs, firewall routers,
industrial computers, graphics cards) between 2015 and 2026.

Built with **Dash** and **Plotly** (both listed on PyViz.org).

## Dataset and sources

| File | What it is | Source |
|---|---|---|
| `data/raw/pdesk_orders.xlsx` | 2,314 order lines, 18 columns (date, product, brand, category, price, quantity, currency, stock, country, city, status) | Pondesk web-shop order export (company data, used with permission) |
| `data/lookup/country_lookup.csv` | Country → ISO-3 code + world region | Created by the author (ISO 3166-1 alpha-3 codes) |
| `data/lookup/exchange_rates.csv` | Currency → rate to GBP (€ 0.86, $ 0.76) | Approximate average rates, fixed for simplicity (assumption) |

## How to run in PyCharm Community

1. **File → Open** and choose the `pdesk_dashboard` folder.
2. Set up a Python interpreter (3.10 or newer): **File → Settings → Project → Python Interpreter → Add Interpreter → Virtualenv**.
3. Open `requirements.txt` and click **Install requirements** in the yellow bar
   (or run `pip install -r requirements.txt` in the PyCharm Terminal).
4. Right-click `app.py` → **Run 'app'**.
5. Open the link shown in the Run window: <http://127.0.0.1:8050>

The first run creates `data/processed/orders_clean.csv` automatically.
To see the data-cleaning report on its own, run `data_prep.py`.

## Project structure

```
pdesk_dashboard/
├── app.py              dashboard (layout, charts, interactions)
├── data_prep.py        data cleaning and preparation
├── assets/style.css    dashboard styling (loaded by Dash automatically)
├── requirements.txt
└── data/
    ├── raw/            original Excel export
    ├── lookup/         country lookup + exchange rates
    └── processed/      cleaned data (generated)
```

## Data preparation (`data_prep.py`)

| Step | What was done | Result |
|---|---|---|
| Cleaning | Stripped spaces, title-cased city names | consistent text |
| Duplicates | Removed exact duplicate rows | 20 removed |
| Erroneous values | Removed lines with price 0; checked total = unit price × quantity | 2 removed, 0 mismatches |
| Type conversion | `order_id` mixed number/text → text; date + time → one datetime | |
| Missing values | Brand filled from product name (known brands only, else "Generic / unbranded"); missing category → "Uncategorised" | 728 brands, 126 categories |
| Brand spelling | GIGABYTE / Gigabyte Technology → Gigabyte, etc. | |
| Useless columns | Dropped `subcategory` (~90% empty) and `supplier` (one value only) | |
| Mixed column | `stock` had text and numbers → `stock_status` (In stock / Out of stock / Unknown) | |
| Combining sources | Joined country lookup (ISO code, region) and exchange rates; fixed country names ("FX" → France, "Hong Kong S.A.R." → Hong Kong) | 55 countries, 10 regions |
| Derived variables | `revenue_gbp`, `unit_price_gbp`, year, month, weekday, hour, `price_band`, `is_bulk_line` (qty ≥ 10) | |
| Aggregation | Order-level total `order_value_gbp` and `order_size` category | 2,114 orders |

Final dataset: 2,292 order lines.

## Analytical questions and how the dashboard answers them

| Question | Chart | Interaction |
|---|---|---|
| Q1 Where do customers come from, which markets bring the most revenue? | Choropleth world map | Hover; **click a country to filter all charts** |
| Q2 Which categories and brands drive sales? | Treemap (category → brand) | Hover shows share; **click a category to filter all charts** |
| Q3 How have sales developed over time? | Monthly line + 12-month average | Range slider / zoom, unified hover |
| Q4 When are orders placed? | Heatmap weekday × hour | Hover |
| Q5 How do price and quantity relate, who buys in bulk? | Bubble scatter (log axes, bubble = revenue) | Zoom, **box/lasso select → table shows those lines** |
| Q6 How large are orders in each region? | Box plot of order value | Hover on outliers shows order and country |
| Details | Data table | Search, sort, column filters, paging |

Global controls: year range, region, category, product/SKU/brand search, stock status,
order status, and a switch to show charts by **revenue, number of orders, or units**
(different perspectives on the same data). "Reset all filters" clears everything.

## Design decisions

- **Chart choice follows the data**: geography → map; hierarchy (category/brand) → treemap;
  two time dimensions (weekday × hour) → heatmap; two numeric skewed variables → log-scale
  scatter; distributions → box plot. Line chart only where time trend is the question.
- **Log scales** because prices and quantities are very skewed (1 to 350 units, £5 to £5,000+).
- **All money converted to GBP** so orders in €, £ and $ can be compared.
- **Linked views**: map and treemap clicks act as filters; scatter selection drives the table.
- **Consistent design**: one colour per region in every chart, one main colour, same
  white card layout, a hint under every chart explaining how to use it.

## Key insights (all data)

- The UK is the biggest market (~29% of revenue), followed by Hong Kong (~15%) and Germany (~10%).
- Mini firewall routers are the top category (~31% of revenue); PICOPC own-brand products bring ~54%.
- Revenue grew to a peak in 2022–2023, dipped in 2024, and 2026 is by far the strongest year —
  mostly a few very large graphics-card orders (try filtering 2026 and look at the treemap and scatter).
- Orders are placed mainly on weekdays, peaking around 9:00–11:00 → a B2B customer base.
- Only 120 bulk lines (quantity ≥ 10) produce about a third of all revenue.
- Asia & Pacific has the highest median order value (~£690); most European regions are around £270–400.
- About 22% of ordered lines are for products now out of stock.
