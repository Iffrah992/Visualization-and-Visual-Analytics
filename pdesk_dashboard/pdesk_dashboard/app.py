"""
app.py - Interactive sales dashboard for Pondesk order data (Dash + Plotly).

Run:  python app.py   then open http://127.0.0.1:8050 in the browser.

Analytical questions the dashboard answers:
  Q1  Where do our customers come from and which markets bring the most revenue?
  Q2  Which product categories and brands drive the sales?
  Q3  How have sales developed over time (trend, peaks, drops)?
  Q4  When (weekday / hour) do customers place orders?
  Q5  How do price and quantity relate - who are the bulk (B2B) buyers?
  Q6  How large are orders in each region, and where are the big orders?
"""
import pandas as pd
import plotly.express as px
from dash import Dash, Input, Output, State, ctx, dash_table, dcc, html

from data_prep import load_clean

# ---------------------------------------------------------------- data
DF = load_clean()
DF["row_id"] = range(len(DF))

YEARS = sorted(int(y) for y in DF["year"].unique())
REGIONS = sorted(DF["region"].unique())
CATEGORIES = sorted(DF["category"].unique())
STOCK = ["In stock", "Out of stock", "Unknown"]
STATUS = sorted(DF["order_status"].unique())

METRICS = {"revenue": "Revenue (£)", "orders": "Number of orders", "units": "Units sold"}

# One fixed colour per region so every chart uses the same colours
PALETTE = px.colors.qualitative.Safe
REGION_COLORS = {r: PALETTE[i % len(PALETTE)] for i, r in enumerate(REGIONS)}
MAIN_COLOR = "#1f6f8b"
TEMPLATE = "plotly_white"


# ---------------------------------------------------------------- helpers
def aggregate(df, by, metric):
    """Group the data and compute the selected metric into a column called 'value'."""
    g = df.groupby(by, observed=True)
    if metric == "revenue":
        out = g["revenue_gbp"].sum()
    elif metric == "orders":
        out = g["order_id"].nunique()
    else:
        out = g["quantity"].sum()
    return out.reset_index(name="value")


def filter_data(years, regions, categories, stock, status, search, selection):
    df = DF[(DF["year"] >= years[0]) & (DF["year"] <= years[1])]
    if regions:
        df = df[df["region"].isin(regions)]
    if categories:
        df = df[df["category"].isin(categories)]
    df = df[df["stock_status"].isin(stock or [])]
    df = df[df["order_status"].isin(status or [])]
    if search:
        text = search.strip()
        mask = (df["product_name"].str.contains(text, case=False, regex=False)
                | df["sku"].str.contains(text, case=False, regex=False)
                | df["brand"].str.contains(text, case=False, regex=False))
        df = df[mask]
    # selections made by clicking on the map / treemap (linked views)
    selection = selection or {}
    if selection.get("iso3"):
        df = df[df["iso3"] == selection["iso3"]]
    if selection.get("category"):
        df = df[df["category"] == selection["category"]]
    return df


def empty_fig(title):
    fig = px.scatter(title=title, template=TEMPLATE)
    fig.update_layout(xaxis_visible=False, yaxis_visible=False, height=380,
                      annotations=[dict(text="No data for this selection", showarrow=False,
                                        font=dict(size=16, color="grey"))])
    return fig


def style(fig, height=380):
    fig.update_layout(template=TEMPLATE, height=height, margin=dict(l=20, r=20, t=50, b=20),
                      font=dict(family="Arial", size=12), title_font=dict(size=15))
    return fig


def kpi(label, value):
    return html.Div([html.Div(value, className="kpi-value"),
                     html.Div(label, className="kpi-label")], className="kpi")


def card(children):
    return html.Div(children, className="card")


# ---------------------------------------------------------------- layout
app = Dash(__name__, title="Pondesk Sales Dashboard")

sidebar = html.Div([
    html.H3("Filters"),
    html.Label("Year range"),
    dcc.RangeSlider(id="f-years", min=YEARS[0], max=YEARS[-1], step=1,
                    value=[YEARS[0], YEARS[-1]],
                    marks={int(y): str(y)[2:] for y in YEARS}),
    html.Label("Region"),
    dcc.Dropdown(id="f-region", options=REGIONS, multi=True, placeholder="All regions"),
    html.Label("Product category"),
    dcc.Dropdown(id="f-category", options=CATEGORIES, multi=True, placeholder="All categories"),
    html.Label("Search product / SKU / brand"),
    dcc.Input(id="f-search", type="text", placeholder="e.g. firewall, N100, Intel",
              debounce=True, className="search"),
    html.Label("Stock status"),
    dcc.Checklist(id="f-stock", options=STOCK, value=STOCK, inline=True),
    html.Label("Order status"),
    dcc.Checklist(id="f-status", options=STATUS, value=STATUS, inline=True),
    html.Hr(),
    html.Label("Show charts by"),
    dcc.RadioItems(id="f-metric", options=[{"label": v, "value": k} for k, v in METRICS.items()],
                   value="revenue"),
    html.Hr(),
    html.Div(id="selection-text", className="selection"),
    html.Button("Reset all filters", id="reset", n_clicks=0, className="reset"),
], className="sidebar")

main = html.Div([
    html.Div(id="kpis", className="kpi-row"),
    html.Div([
        card([dcc.Graph(id="g-map", config={"displaylogo": False}),
              html.P("Q1 - Click a country to filter the whole dashboard.", className="hint")]),
        card([dcc.Graph(id="g-treemap", config={"displaylogo": False}),
              html.P("Q2 - Click a category to filter the whole dashboard.", className="hint")]),
    ], className="row"),
    html.Div([
        card([dcc.Graph(id="g-trend", config={"displaylogo": False}),
              html.P("Q3 - Drag the slider under the chart to zoom into a period.", className="hint")]),
        card([dcc.Graph(id="g-heatmap", config={"displaylogo": False}),
              html.P("Q4 - Darker cells = more orders at that weekday and hour.", className="hint")]),
    ], className="row"),
    html.Div([
        card([dcc.Graph(id="g-scatter", config={"displaylogo": False}),
              html.P("Q5 - Use box/lasso select to show those order lines in the table below.",
                     className="hint")]),
        card([dcc.Graph(id="g-box", config={"displaylogo": False}),
              html.P("Q6 - Box = middle 50% of orders, dots = unusually large orders.",
                     className="hint")]),
    ], className="row"),
    card([
        html.H3("Order lines", style={"marginTop": 0}),
        html.P("Sort by clicking a column name, filter by typing in the row under the header "
               "(e.g. > 1000).", className="hint"),
        dash_table.DataTable(
            id="table", page_size=10, sort_action="native", filter_action="native",
            style_table={"overflowX": "auto"},
            style_cell={"fontFamily": "Arial", "fontSize": 12, "textAlign": "left",
                        "maxWidth": 320, "overflow": "hidden", "textOverflow": "ellipsis"},
            style_header={"backgroundColor": MAIN_COLOR, "color": "white", "fontWeight": "bold"},
            columns=[
                {"name": "Date", "id": "date"},
                {"name": "Order", "id": "order_id"},
                {"name": "Product", "id": "product_name"},
                {"name": "Brand", "id": "brand"},
                {"name": "Category", "id": "category"},
                {"name": "Country", "id": "country"},
                {"name": "Qty", "id": "quantity", "type": "numeric"},
                {"name": "Unit price £", "id": "unit_price_gbp", "type": "numeric"},
                {"name": "Revenue £", "id": "revenue_gbp", "type": "numeric"},
                {"name": "Stock", "id": "stock_status"},
            ]),
    ]),
], className="main")

app.layout = html.Div([
    html.Div([
        html.H1("Pondesk Sales Dashboard"),
        html.P("Online orders of mini PCs, firewall routers and industrial computers, 2015-2026. "
               "Source: Pondesk / PICOPC web-shop order export (own company data), "
               "country lookup and exchange rates prepared by the author. All values in GBP."),
    ], className="header"),
    dcc.Store(id="selection", data={}),
    html.Div([sidebar, main], className="body"),
])


# ---------------------------------------------------------------- callbacks
@app.callback(
    Output("selection", "data"),
    Input("g-map", "clickData"),
    Input("g-treemap", "clickData"),
    Input("reset", "n_clicks"),
    State("selection", "data"),
    prevent_initial_call=True,
)
def update_selection(map_click, tree_click, _reset, selection):
    """Linked views: clicking the map or the treemap stores a selection that filters everything."""
    selection = dict(selection or {})
    if ctx.triggered_id == "reset":
        return {}
    if ctx.triggered_id == "g-map" and map_click:
        iso3 = map_click["points"][0]["location"]
        # clicking the selected country again removes the selection
        selection["iso3"] = None if selection.get("iso3") == iso3 else iso3
    if ctx.triggered_id == "g-treemap" and tree_click:
        point = tree_click["points"][0]
        parent = point.get("parent") or ""
        # a top-level box is a category; a brand box has its category as parent
        selection["category"] = point["label"] if parent == "" else parent
    return selection


@app.callback(
    Output("f-years", "value"), Output("f-region", "value"), Output("f-category", "value"),
    Output("f-search", "value"), Output("f-stock", "value"), Output("f-status", "value"),
    Input("reset", "n_clicks"),
    prevent_initial_call=True,
)
def reset_filters(_):
    return [YEARS[0], YEARS[-1]], None, None, "", STOCK, STATUS


FILTER_INPUTS = [
    Input("f-years", "value"), Input("f-region", "value"), Input("f-category", "value"),
    Input("f-stock", "value"), Input("f-status", "value"), Input("f-search", "value"),
    Input("selection", "data"),
]


@app.callback(
    Output("kpis", "children"), Output("selection-text", "children"),
    Output("g-map", "figure"), Output("g-treemap", "figure"), Output("g-trend", "figure"),
    Output("g-heatmap", "figure"), Output("g-scatter", "figure"), Output("g-box", "figure"),
    *FILTER_INPUTS,
    Input("f-metric", "value"),
)
def update_charts(years, regions, categories, stock, status, search, selection, metric):
    df = filter_data(years, regions, categories, stock, status, search, selection)
    label = METRICS[metric]

    # --- selection text
    selection = selection or {}
    parts = []
    if selection.get("iso3"):
        parts.append("Country: " + DF.loc[DF["iso3"] == selection["iso3"], "country"].iloc[0])
    if selection.get("category"):
        parts.append("Category: " + selection["category"])
    sel_text = ["Click selection: ", html.B(", ".join(parts) if parts else "none")]

    # --- KPIs
    n_orders = df["order_id"].nunique()
    revenue = df["revenue_gbp"].sum()
    kpis = [
        kpi("Revenue", f"£{revenue:,.0f}"),
        kpi("Orders", f"{n_orders:,}"),
        kpi("Avg order value", f"£{revenue / n_orders:,.0f}" if n_orders else "-"),
        kpi("Units sold", f"{df['quantity'].sum():,}"),
        kpi("Countries", f"{df['country'].nunique()}"),
    ]

    if df.empty:
        empties = [empty_fig(t) for t in ["Sales by country", "Categories & brands", "Trend",
                                          "Order timing", "Price vs quantity", "Order size"]]
        return (kpis, sel_text, *empties)

    # --- Q1 choropleth map
    geo = aggregate(df, ["iso3", "country"], metric)
    fig_map = px.choropleth(geo, locations="iso3", color="value", hover_name="country",
                            color_continuous_scale="Blues", projection="natural earth",
                            labels={"value": label}, title=f"{label} by country")
    fig_map.update_geos(showcountries=True, countrycolor="#bbbbbb", showframe=False)
    fig_map.update_layout(clickmode="event")
    style(fig_map)

    # --- Q2 treemap category -> brand
    tree = aggregate(df, ["category", "brand"], metric)
    tree = tree[tree["value"] > 0]
    fig_tree = px.treemap(tree, path=["category", "brand"], values="value",
                          color="value", color_continuous_scale="Teal",
                          labels={"value": label}, title=f"{label} by category and brand")
    fig_tree.update_traces(hovertemplate="<b>%{label}</b><br>" + label + ": %{value:,.0f}"
                                         "<br>Share: %{percentRoot:.1%}<extra></extra>")
    fig_tree.update_layout(coloraxis_showscale=False)
    style(fig_tree)

    # --- Q3 monthly trend with range slider (zoom)
    trend = aggregate(df, ["month"], metric).sort_values("month")
    trend = trend.rename(columns={"value": "Monthly total"})
    trend["12-month average"] = trend["Monthly total"].rolling(12, min_periods=1).mean().round(1)
    fig_trend = px.line(trend, x="month", y=["Monthly total", "12-month average"],
                        labels={"month": "", "variable": ""},
                        color_discrete_sequence=[MAIN_COLOR, "#e07a5f"],
                        title=f"Monthly {label.lower()}")
    fig_trend.update_layout(yaxis_title=label, hovermode="x unified",
                            legend=dict(orientation="h", y=1.08, x=0))
    fig_trend.update_xaxes(rangeslider_visible=True)
    style(fig_trend)

    # --- Q4 heatmap weekday x hour (number of orders)
    orders = df.drop_duplicates("order_id")
    heat = (orders.groupby(["weekday", "hour"], observed=False).size()
            .unstack(fill_value=0).reindex(columns=range(24), fill_value=0))
    heat.index = heat.index.astype(str)
    fig_heat = px.imshow(heat, aspect="auto", color_continuous_scale="YlOrRd",
                         labels=dict(x="Hour of day", y="", color="Orders"),
                         title="When are orders placed? (orders per weekday and hour)")
    fig_heat.update_xaxes(dtick=2)
    style(fig_heat)

    # --- Q5 bubble scatter price vs quantity (log scales)
    fig_sc = px.scatter(df, x="unit_price_gbp", y="quantity", size="revenue_gbp",
                        color="region", color_discrete_map=REGION_COLORS,
                        log_x=True, log_y=True, size_max=30, opacity=0.7,
                        custom_data=["row_id"],
                        hover_name="product_name",
                        hover_data={"country": True, "order_id": True, "revenue_gbp": ":,.0f",
                                    "unit_price_gbp": ":,.0f", "region": False},
                        labels={"unit_price_gbp": "Unit price (£, log)",
                                "quantity": "Quantity (log)", "revenue_gbp": "Revenue £"},
                        title="Unit price vs quantity per order line (bubble = revenue)")
    fig_sc.update_layout(dragmode="select", legend_title_text="")
    style(fig_sc)

    # --- Q6 box plot order value by region
    order_size = orders.sort_values("region")
    fig_box = px.box(order_size, x="region", y="order_value_gbp", color="region",
                     color_discrete_map=REGION_COLORS, log_y=True, points="outliers",
                     hover_data={"order_id": True, "country": True, "region": False},
                     labels={"order_value_gbp": "Order value (£, log)", "region": ""},
                     title="Order value distribution by region")
    fig_box.update_layout(showlegend=False)
    style(fig_box)

    return kpis, sel_text, fig_map, fig_tree, fig_trend, fig_heat, fig_sc, fig_box


@app.callback(
    Output("table", "data"),
    *FILTER_INPUTS,
    Input("g-scatter", "selectedData"),
)
def update_table(years, regions, categories, stock, status, search, selection, scatter_sel):
    df = filter_data(years, regions, categories, stock, status, search, selection)
    # linked brushing: rows selected in the scatter plot
    if scatter_sel and scatter_sel.get("points"):
        ids = [p["customdata"][0] for p in scatter_sel["points"] if "customdata" in p]
        if ids:
            df = df[df["row_id"].isin(ids)]
    out = df.sort_values("order_datetime", ascending=False).copy()
    out["date"] = out["order_datetime"].dt.strftime("%Y-%m-%d")
    cols = ["date", "order_id", "product_name", "brand", "category", "country",
            "quantity", "unit_price_gbp", "revenue_gbp", "stock_status"]
    return out[cols].to_dict("records")


if __name__ == "__main__":
    app.run(debug=False)
