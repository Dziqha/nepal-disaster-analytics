"""Dashboard interaktif satu file (Plotly HTML) untuk Nepal disaster analytics.

Mengikuti alur Shneiderman: overview (KPI) -> zoom/filter (tahun, tipe) ->
detail on-demand (tabel district). Tidak perlu server; buka file HTML langsung.
"""

import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.offline import get_plotlyjs

ANALYTICS_DIR = Path("/workspace/output/analytics")
FIGURES_DIR = Path("/workspace/output/figures")
DISTRICT_GEOJSON = Path("/workspace/data/external/nepal_districts.geojson")
SUMMARY_JSON = ANALYTICS_DIR / "summary.json"
OUTPUT_HTML = FIGURES_DIR / "interactive_dashboard.html"
VALIDATION_PATH = ANALYTICS_DIR / "dashboard_validation.json"

MONTHS = list(range(1, 13))
MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
YEARS = list(range(2011, 2020))

LANDSLIDE_COLOR = "#2f6f9f"
FLOOD_COLOR = "#c0504d"
TOTAL_COLOR = "#2f6f9f"
BASELINE_COLOR = "#5a5a5a"

ALIASES = {
    "chitawan": "chitwan",
    "dhanusha": "dhanusa",
    "kabhrepalanchok": "kavrepalanchok",
    "makawanpur": "makwanpur",
    "nawalparasi_e": "nawalparasi east",
    "nawalparasi_w": "nawalparasi west",
    "rukum_e": "rukum east",
    "rukum_w": "rukum west",
}


def normalize_district(name):
    key = str(name).strip().lower()
    return ALIASES.get(key, key)


def read_csv(name):
    path = ANALYTICS_DIR / name
    if not path.exists():
        raise RuntimeError(f"{path} belum ada. Jalankan scripts/13_run_analytics.sh.")
    return pd.read_csv(path)


def load_inputs():
    summary = json.loads(SUMMARY_JSON.read_text(encoding="utf-8"))
    by_district = read_csv("events_by_district.csv")
    by_district["district"] = by_district["district"].map(normalize_district)
    if by_district["district"].duplicated().any():
        raise RuntimeError("District duplikat pada events_by_district.csv.")

    district_year = read_csv("events_by_district_year.csv")
    district_year["district"] = district_year["district"].map(normalize_district)

    inputs = {
        "summary": summary,
        "by_district": by_district,
        "by_year": read_csv("events_by_year.csv"),
        "by_month": read_csv("events_by_month.csv"),
        "by_year_month": read_csv("events_by_year_month.csv"),
        "district_year": district_year,
        "seasonality": read_csv("district_seasonality.csv"),
        "geojson": json.loads(DISTRICT_GEOJSON.read_text(encoding="utf-8")),
    }

    forecast_path = ANALYTICS_DIR / "forecast_monthly.csv"
    inputs["forecast"] = pd.read_csv(forecast_path) if forecast_path.exists() else None

    if inputs["geojson"].get("type") != "FeatureCollection":
        raise RuntimeError("GeoJSON district bukan FeatureCollection.")

    # Normalisasi nama pada GeoJSON agar cocok dengan CSV tanpa mengubah data asli.
    names = []
    for feature in inputs["geojson"]["features"]:
        properties = feature.setdefault("properties", {})
        raw = properties.get("DISTRICT")
        if not raw:
            raise RuntimeError("Fitur GeoJSON tanpa properti DISTRICT.")
        normalized = normalize_district(raw)
        properties["DISTRICT_NORM"] = normalized
        properties["DISTRICT_LABEL"] = raw
        names.append(normalized)

    if len(names) != len(set(names)):
        raise RuntimeError("Nama district duplikat setelah normalisasi.")

    district_names = set(inputs["by_district"]["district"])
    if district_names != set(names):
        raise RuntimeError(
            "Join district dashboard gagal; "
            f"fitur tanpa data={sorted(set(names) - district_names)}; "
            f"data tanpa fitur={sorted(district_names - set(names))}"
        )

    if int(inputs["by_district"]["total"].sum()) != int(summary["curated_event_rows"]):
        raise RuntimeError("Total district tidak sama dengan summary curated_event_rows.")

    inputs["labels"] = {
        normalize_district(feature["properties"]["DISTRICT"]): feature["properties"]["DISTRICT"]
        for feature in inputs["geojson"]["features"]
    }
    return inputs


def kpi_html(summary):
    cards = [
        ("Event unik", f"{int(summary['curated_event_rows']):,}", "2011-2019"),
        ("Landslide", f"{int(summary['event_type_counts']['Landslide']):,}", "53,96%"),
        ("Flood", f"{int(summary['event_type_counts']['Flood']):,}", "46,04%"),
        ("District", f"{int(summary['districts_with_positive_events'])}/77", "memiliki event"),
        ("Musim Jun-Sep", f"{summary['monsoon_share_pct']:.0f}%", "dari total event"),
        ("Baris mentah", f"{int(summary['raw_rows']):,}", "bukan jumlah kejadian"),
    ]
    items = "".join(
        f"""<div class="kpi"><div class="kpi-label">{label}</div>
        <div class="kpi-value">{value}</div><div class="kpi-note">{note}</div></div>"""
        for label, value, note in cards
    )
    return f'<div class="kpi-grid">{items}</div>'


def fig_monthly(inputs):
    data = inputs["by_year_month"].copy()
    grid = pd.period_range("2011-05", "2019-12", freq="M")
    frame = pd.DataFrame({"period": grid.astype(str), "year": grid.year, "month": grid.month})
    frame = frame.merge(
        data[["year", "month", "total", "landslide", "flood"]],
        on=["year", "month"],
        how="left",
    )
    frame[["total", "landslide", "flood"]] = (
        frame[["total", "landslide", "flood"]].fillna(0).astype(int)
    )

    traces = []
    for column, label, color in [
        ("total", "Total", TOTAL_COLOR),
        ("landslide", "Landslide", LANDSLIDE_COLOR),
        ("flood", "Flood", FLOOD_COLOR),
    ]:
        traces.append(
            go.Scatter(
                x=frame["period"],
                y=frame[column],
                mode="lines+markers",
                name=label,
                line={"color": color, "width": 2},
                marker={"size": 3},
                visible=(column == "total"),
                hovertemplate="%{x}<br>" + label + ": %{y}<extra></extra>",
            )
        )

    fig = go.Figure(data=traces)
    buttons = []
    for index, (column, label, _) in enumerate(
        [("total", "Total", None), ("landslide", "Landslide", None), ("flood", "Flood", None)]
    ):
        buttons.append(
            {
                "label": label,
                "method": "update",
                "args": [
                    {"visible": [i == index for i in range(3)]},
                    {"title": f"Event bulanan: {label} (2011-2019)"},
                ],
            }
        )
    fig.update_layout(
        title="Apa yang terjadi? Event bulanan, 2011-2019",
        xaxis_title="Bulan",
        yaxis_title="Jumlah event unik",
        template="plotly_white",
        height=420,
        margin={"l": 50, "r": 20, "t": 80, "b": 40},
        updatemenus=[
            {
                "buttons": buttons,
                "direction": "down",
                "showactive": True,
                "x": 0.0,
                "y": 1.22,
            }
        ],
        legend={"orientation": "h", "y": 1.08},
    )
    return fig


def fig_annual(inputs):
    data = inputs["by_year"].sort_values("year")
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=data["year"],
            y=data["landslide"],
            name="Landslide",
            marker_color=LANDSLIDE_COLOR,
            hovertemplate="%{x}<br>Landslide: %{y}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=data["year"],
            y=data["flood"],
            name="Flood",
            marker_color=FLOOD_COLOR,
            hovertemplate="%{x}<br>Flood: %{y}<extra></extra>",
        )
    )
    complete = data[data["year"].between(2012, 2018)]["total"].mean()
    fig.add_hline(
        y=complete,
        line_dash="dash",
        line_color=BASELINE_COLOR,
        annotation_text=f"Rata-rata 2012-2018: {complete:.0f}",
        annotation_position="top right",
    )
    fig.update_layout(
        title="Event per tahun: 2019 tertinggi, 2015 terendah",
        barmode="stack",
        xaxis_title="Tahun",
        yaxis_title="Jumlah event unik",
        template="plotly_white",
        height=420,
        margin={"l": 50, "r": 20, "t": 60, "b": 40},
        legend={"orientation": "h", "y": 1.1},
    )
    return fig


def fig_choropleth(inputs):
    geojson = inputs["geojson"]
    counts = inputs["by_district"].set_index("district")
    district_year = inputs["district_year"]
    labels = inputs["labels"]
    names = list(counts.index)

    def values_for(year):
        if year is None:
            return [int(counts.loc[name, "total"]) for name in names]
        subset = district_year[district_year["year"] == year].set_index("district")["total"]
        return [int(subset.get(name, 0)) for name in names]

    fixed_max = max(max(values_for(year)) for year in YEARS)
    fig = go.Figure(
        go.Choropleth(
            geojson=geojson,
            locations=names,
            z=values_for(None),
            zmin=0,
            zmax=fixed_max,
            featureidkey="properties.DISTRICT_NORM",
            customdata=[labels[name] for name in names],
            colorscale="YlOrRd",
            marker_line_color="white",
            marker_line_width=0.5,
            colorbar={"title": "Event", "thickness": 12},
            hovertemplate="<b>%{customdata}</b><br>Event: %{z}<extra></extra>",
        )
    )

    buttons = []
    for year in [None] + YEARS:
        label = "Total 2011-2019" if year is None else str(year)
        buttons.append(
            {
                "label": label,
                "method": "update",
                "args": [
                    {"z": values_for(year)},
                    {"title": f"Di mana event terkonsentrasi? {label}"},
                ],
            }
        )

    fig.update_geos(fitbounds="locations", visible=False)
    fig.update_layout(
        title="Di mana event terkonsentrasi? Total 2011-2019",
        template="plotly_white",
        height=620,
        margin={"l": 10, "r": 10, "t": 80, "b": 10},
        updatemenus=[
            {
                "buttons": buttons,
                "direction": "down",
                "showactive": True,
                "x": 0.0,
                "y": 1.12,
            }
        ],
    )
    return fig


def fig_heatmap(inputs):
    data = inputs["by_year_month"]
    pivot = (
        data.pivot(index="year", columns="month", values="total")
        .reindex(index=YEARS, columns=MONTHS, fill_value=0)
        .fillna(0)
        .astype(int)
    )
    fig = go.Figure(
        go.Heatmap(
            z=pivot.values,
            x=MONTH_LABELS,
            y=[str(year) for year in YEARS],
            colorscale="YlOrRd",
            hovertemplate="%{y} %{x}<br>Event: %{z}<extra></extra>",
            colorbar={"title": "Event", "thickness": 12},
        )
    )
    fig.update_layout(
        title="Kapan? Event terkonsentrasi Juni-September",
        xaxis_title="Bulan",
        yaxis_title="Tahun",
        template="plotly_white",
        height=430,
        margin={"l": 60, "r": 20, "t": 60, "b": 40},
    )
    return fig


def fig_top_districts(inputs):
    data = (
        inputs["by_district"]
        .sort_values("total", ascending=False)
        .head(15)
        .sort_values("total")
    )
    season = inputs["seasonality"].set_index("district")
    monsoon = [float(season.loc[name, "monsoon_share_pct"]) for name in data["district"]]
    peak = [int(season.loc[name, "peak_month"]) for name in data["district"]]
    labels = [inputs["labels"][name] for name in data["district"]]

    fig = go.Figure(
        go.Bar(
            x=data["total"],
            y=labels,
            orientation="h",
            marker_color=TOTAL_COLOR,
            customdata=list(zip(monsoon, peak)),
            hovertemplate=(
                "<b>%{y}</b><br>Event: %{x}<br>"
                "Share Jun-Sep: %{customdata[0]:.1f}%<br>"
                "Puncak: bulan %{customdata[1]}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        title="District mana yang paling sering tercatat?",
        xaxis_title="Jumlah event unik",
        yaxis_title="District",
        template="plotly_white",
        height=460,
        margin={"l": 130, "r": 20, "t": 60, "b": 40},
    )
    return fig


def fig_forecast(inputs):
    data = inputs["forecast"]
    if data is None:
        return None, False

    x = data["period"]
    fig = go.Figure()
    # Band 95 lalu 80; urutan penting agar area bertumpuk benar.
    for lower, upper, alpha, name in [
        ("lower_95", "upper_95", 0.10, "Interval 95%"),
        ("lower_80", "upper_80", 0.18, "Interval 80%"),
    ]:
        fig.add_trace(
            go.Scatter(
                x=x,
                y=data[upper],
                mode="lines",
                line={"width": 0},
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=x,
                y=data[lower],
                mode="lines",
                line={"width": 0},
                fill="tonexty",
                fillcolor=f"rgba(192,80,77,{alpha})",
                name=name,
                hoverinfo="skip",
            )
        )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=data["actual"],
            mode="lines+markers",
            name="Aktual",
            line={"color": LANDSLIDE_COLOR, "width": 2},
            marker={"size": 3},
            hovertemplate="%{x}<br>Aktual: %{y}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=data["forecast"],
            mode="lines+markers",
            name="Forecast 2020",
            line={"color": FLOOD_COLOR, "width": 2},
            marker={"size": 4},
            hovertemplate="%{x}<br>Forecast: %{y}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Apa yang mungkin terjadi? Forecast ilustratif 2020",
        xaxis_title="Bulan",
        yaxis_title="Jumlah event unik",
        template="plotly_white",
        height=430,
        margin={"l": 50, "r": 20, "t": 60, "b": 40},
        legend={"orientation": "h", "y": 1.1},
    )
    return fig, True


def fig_table(inputs):
    data = inputs["by_district"].merge(
        inputs["seasonality"][
            ["district", "monsoon_share_pct", "peak_month", "peak_month_events"]
        ],
        on="district",
        how="left",
    )
    data = data.sort_values("total", ascending=False).head(20)
    labels = [inputs["labels"][name] for name in data["district"]]
    peak_labels = [MONTH_LABELS[int(month) - 1] for month in data["peak_month"]]

    fig = go.Figure(
        go.Table(
            header={
                "values": [
                    "District",
                    "Landslide",
                    "Flood",
                    "Total",
                    "Share Jun-Sep (%)",
                    "Bulan puncak",
                    "Event puncak",
                ],
                "fill_color": "#1f3b4d",
                "font": {"color": "white", "size": 12},
                "align": "left",
            },
            cells={
                "values": [
                    labels,
                    data["landslide"],
                    data["flood"],
                    data["total"],
                    [round(float(value), 1) for value in data["monsoon_share_pct"]],
                    peak_labels,
                    data["peak_month_events"],
                ],
                "fill_color": ["#f7f9fb", "white"],
                "align": "left",
                "font": {"size": 11},
            },
        )
    )
    fig.update_layout(
        title="Detail on-demand: 20 district teratas (klik header untuk urutkan)",
        template="plotly_white",
        height=620,
        margin={"l": 20, "r": 20, "t": 60, "b": 20},
    )
    return fig


def build_html(figures, kpi, summary, forecast_included):
    plotly_js = get_plotlyjs()
    sections = []
    for index, (title, figure) in enumerate(figures):
        if figure is None:
            continue
        div = pio.to_html(
            figure,
            full_html=False,
            include_plotlyjs=False,
            div_id=f"fig-{index}",
            config={"displaylogo": False, "responsive": True},
        )
        sections.append(f'<section class="card"><h2>{title}</h2>{div}</section>')

    forecast_note = (
        "Forecast 2020 bersifat ilustratif dan tidak boleh dipakai sebagai prakiraan operasional."
        if forecast_included
        else "Forecast belum tersedia."
    )

    template = """<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nepal Disaster Analytics - Dashboard</title>
<style>
  :root { --ink:#1c2b33; --muted:#5b6b73; --line:#dde5e9; --bg:#f4f7f8; --accent:#2f6f9f; }
  * { box-sizing: border-box; }
  body { margin:0; font-family: "Segoe UI", Roboto, Helvetica, Arial, sans-serif; color:var(--ink); background:var(--bg); }
  header { padding:26px 24px 18px; background:linear-gradient(135deg,#1f3b4d,#2f6f9f); color:white; }
  header h1 { margin:0 0 6px; font-size:24px; letter-spacing:0.2px; }
  header p { margin:0; opacity:0.9; font-size:13.5px; max-width:1100px; line-height:1.5; }
  main { max-width:1280px; margin:0 auto; padding:20px 18px 48px; }
  .kpi-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:10px; margin:0 0 18px; }
  .kpi { background:white; border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
  .kpi-label { font-size:11px; text-transform:uppercase; letter-spacing:0.6px; color:var(--muted); }
  .kpi-value { font-size:22px; font-weight:700; margin:6px 0 2px; }
  .kpi-note { font-size:11.5px; color:var(--muted); }
  .card { background:white; border:1px solid var(--line); border-radius:12px; padding:12px 14px 6px; margin:0 0 16px; }
  .card h2 { font-size:15px; margin:4px 4px 0; color:#22343d; }
  .grid-2 { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
  @media (max-width: 900px) { .grid-2 { grid-template-columns:1fr; } }
  footer { max-width:1280px; margin:0 auto; padding:0 18px 40px; color:var(--muted); font-size:11.5px; line-height:1.6; }
  .badge { display:inline-block; background:#e8f1f6; color:#245a7a; border-radius:999px; padding:2px 9px; font-size:11px; margin-left:6px; }
</style>
<script>__PLOTLY_JS__</script>
</head>
<body>
<header>
  <h1>Nepal Disaster Analytics <span class="badge">HDFS - Spark - Iceberg - Parquet</span></h1>
  <p>Dashboard deskriptif dan diagnostik untuk 2.365 event unik Landslide/Flood (2011-2019).
  Gunakan filter tahun pada peta, tombol tipe pada grafik bulanan, dan tabel di bagian bawah untuk detail.
  README: angka ini komposisi historis, bukan tingkat risiko atau kausalitas.</p>
</header>
<main>
  __KPI__
  __SECTIONS__
</main>
<footer>
  <p><b>Batas interpretasi.</b> __FORECAST_NOTE__ Curah hujan tidak dipakai karena seluruh kolom rainfall bernilai nol.
  Baris mentah bukan jumlah kejadian. Sumber event: Nepal Landslide and Flood Historical Data.
  Batas wilayah: Open Knowledge Nepal, LocalBoundaries (CC BY 4.0).</p>
  <p>Dibuat dari output/analytics dan data/external. Dashboard ini tidak memerlukan server.</p>
</footer>
</body>
</html>
"""
    html = (
        template.replace("__KPI__", kpi)
        .replace("__SECTIONS__", "\n".join(sections))
        .replace("__FORECAST_NOTE__", forecast_note)
        .replace("__PLOTLY_JS__", plotly_js)
    )
    OUTPUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_HTML.write_text(html, encoding="utf-8")
    return len(html.encode("utf-8"))


def main():
    inputs = load_inputs()
    monthly = fig_monthly(inputs)
    annual = fig_annual(inputs)
    choropleth = fig_choropleth(inputs)
    heatmap = fig_heatmap(inputs)
    top_districts = fig_top_districts(inputs)
    forecast, forecast_included = fig_forecast(inputs)
    table = fig_table(inputs)

    figures = [
        ("Ringkasan bulanan dan tahunan", monthly),
        ("Komposisi tahunan", annual),
        ("Peta interaktif per district", choropleth),
        ("Heatmap tahun-bulan", heatmap),
        ("District teratas", top_districts),
        ("Forecast ilustratif 2020", forecast),
        ("Tabel detail district", table),
    ]

    html_bytes = build_html(
        figures, kpi_html(inputs["summary"]), inputs["summary"], forecast_included
    )

    validation = {
        "generated_at": inputs["summary"]["generated_at"],
        "checks": {
            "district_count": int(inputs["by_district"]["district"].nunique()),
            "sum_total": int(inputs["by_district"]["total"].sum()),
            "sum_landslide": int(inputs["by_district"]["landslide"].sum()),
            "sum_flood": int(inputs["by_district"]["flood"].sum()),
            "curated_event_rows": int(inputs["summary"]["curated_event_rows"]),
            "geojson_features": int(len(inputs["geojson"]["features"])),
            "forecast_included": bool(forecast_included),
            "html_bytes": int(html_bytes),
            "figures": [name for name, figure in figures if figure is not None],
        },
        "outputs": [str(OUTPUT_HTML)],
    }
    VALIDATION_PATH.write_text(
        json.dumps(validation, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"wrote={OUTPUT_HTML} ({html_bytes:,} bytes)")
    print(f"wrote={VALIDATION_PATH}")
    print(json.dumps(validation, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()