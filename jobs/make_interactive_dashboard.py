"""Dashboard interaktif satu file (Plotly HTML) untuk Nepal disaster analytics.

Mengikuti alur Shneiderman: overview (KPI) -> zoom/filter (tahun, tipe) ->
detail on-demand (tabel district). Tidak perlu server; buka file HTML langsung.

Tampilan: dashboard bergaya monitoring (panel, baris filter, stat panel). Data
dikirim ke halaman sebagai satu objek JSON dan digambar oleh JavaScript di
TEMPLATE. Peta digambar sebagai SVG dari GeoJSON, jadi tidak ada fetch ke
internet (Plotly geo biasanya mengunduh topojson dunia).

Lokasi workspace bisa diubah lewat env NEPAL_WORKSPACE (default /workspace).
"""

import json
import math
import os
from pathlib import Path

import pandas as pd
from plotly.offline import get_plotlyjs

WORKSPACE = Path(os.environ.get("NEPAL_WORKSPACE", "/workspace"))
ANALYTICS_DIR = WORKSPACE / "output/analytics"
FIGURES_DIR = WORKSPACE / "output/figures"
DISTRICT_GEOJSON = WORKSPACE / "data/external/nepal_districts.geojson"
SUMMARY_JSON = ANALYTICS_DIR / "summary.json"
OUTPUT_HTML = FIGURES_DIR / "interactive_dashboard.html"
VALIDATION_PATH = ANALYTICS_DIR / "dashboard_validation.json"

MONTHS = list(range(1, 13))
MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
YEARS = list(range(2011, 2020))
TOP_TABLE = 20
GEO_DECIMALS = 4  # ~11 m; cukup untuk peta district dan memangkas ukuran file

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



def stat_html(summary, total_districts):
    """Stat panel baris atas. Sparkline digambar JS dari data bulanan."""
    types = summary["event_type_counts"]
    total = int(summary["curated_event_rows"])
    landslide = int(types["Landslide"])
    flood = int(types["Flood"])

    def share(count):
        return f"{count / total * 100:.2f}".replace(".", ",") + "%"

    cards = [
        ("Event unik", f"{total:,}", "2011-2019", "", "sp0"),
        ("Landslide", f"{landslide:,}", share(landslide), "var(--ls)", "sp1"),
        ("Flood", f"{flood:,}", share(flood), "var(--fl)", "sp2"),
        ("District", f"{int(summary['districts_with_positive_events'])}/{total_districts}", "memiliki event", "var(--ok)", ""),
        ("Musim Jun-Sep", f"{summary['monsoon_share_pct']:.0f}%", "dari total event", "", ""),
        ("Baris mentah", f"{int(summary['raw_rows']):,}", "bukan jumlah kejadian", "", ""),
    ]
    out = []
    for label, value, note, color, spark in cards:
        style = f' style="color:{color}"' if color else ""
        svg = f'<svg id="{spark}" preserveAspectRatio="none"></svg>' if spark else ""
        out.append(
            f'  <div class="p stat s2"><div class="l">{label}</div>'
            f'<div class="v"{style}>{value}</div><div class="s">{note}</div>{svg}</div>'
        )
    return "\n".join(out)


def clean(values, digits=None):
    """List angka -> list JSON-aman (NaN menjadi null)."""
    out = []
    for value in values:
        if value is None or (isinstance(value, float) and math.isnan(value)):
            out.append(None)
        elif digits is not None:
            out.append(round(float(value), digits))
        else:
            out.append(value.item() if hasattr(value, "item") else value)
    return out


def round_coords(node):
    if isinstance(node, (list, tuple)):
        if node and isinstance(node[0], (int, float)):
            return [round(float(v), GEO_DECIMALS) for v in node]
        return [round_coords(item) for item in node]
    return node


def data_monthly(inputs):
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
    return {
        "x": list(frame["period"]),
        "total": clean(frame["total"]),
        "ls": clean(frame["landslide"]),
        "fl": clean(frame["flood"]),
    }


def data_annual(inputs):
    data = inputs["by_year"].sort_values("year")
    complete = data[data["year"].between(2012, 2018)]["total"].mean()
    top = data.loc[data["total"].idxmax(), "year"]
    low = data.loc[data["total"].idxmin(), "year"]
    return {
        "x": clean(data["year"]),
        "ls": clean(data["landslide"]),
        "fl": clean(data["flood"]),
        "avg": float(complete),
        "note": f"{int(top)} tertinggi, {int(low)} terendah",
    }


def data_map(inputs):
    counts = inputs["by_district"].set_index("district")
    district_year = inputs["district_year"]
    labels = inputs["labels"]
    names = list(counts.index)

    def values_for(year):
        if year is None:
            return [int(counts.loc[name, "total"]) for name in names]
        subset = district_year[district_year["year"] == year].set_index("district")["total"]
        return [int(subset.get(name, 0)) for name in names]

    z = {"Total": values_for(None)}
    for year in YEARS:
        z[str(year)] = values_for(year)

    features = []
    for feature in inputs["geojson"]["features"]:
        geometry = feature["geometry"]
        features.append(
            {
                "type": "Feature",
                "properties": {"k": feature["properties"]["DISTRICT_NORM"]},
                "geometry": {
                    "type": geometry["type"],
                    "coordinates": round_coords(geometry["coordinates"]),
                },
            }
        )
    return {
        "geo": {"type": "FeatureCollection", "features": features},
        "loc": names,
        "name": [labels[name] for name in names],
        "z": z,
        "zt": max(z["Total"]),
        # skala tetap antar tahun supaya peta tahunan bisa dibandingkan
        "zy": max(max(z[str(year)]) for year in YEARS),
    }


def data_heat(inputs):
    pivot = (
        inputs["by_year_month"]
        .pivot(index="year", columns="month", values="total")
        .reindex(index=YEARS, columns=MONTHS, fill_value=0)
        .fillna(0)
        .astype(int)
    )
    return {
        "x": MONTH_LABELS,
        "y": [str(year) for year in YEARS],
        "z": pivot.values.tolist(),
    }


def data_rows(inputs):
    data = inputs["by_district"].merge(
        inputs["seasonality"][
            ["district", "monsoon_share_pct", "peak_month", "peak_month_events"]
        ],
        on="district",
        how="left",
    )
    data = data.sort_values("total", ascending=False).head(TOP_TABLE)
    return [
        {
            "d": inputs["labels"][row.district],
            "l": int(row.landslide),
            "f": int(row.flood),
            "t": int(row.total),
            "s": round(float(row.monsoon_share_pct), 1),
            "m": MONTH_LABELS[int(row.peak_month) - 1],
            "p": int(row.peak_month_events),
        }
        for row in data.itertuples()
    ]


def data_forecast(inputs):
    data = inputs["forecast"]
    if data is None:
        return None
    return {
        "x": list(data["period"]),
        "u95": clean(data["upper_95"], 3),
        "l95": clean(data["lower_95"], 3),
        "u80": clean(data["upper_80"], 3),
        "l80": clean(data["lower_80"], 3),
        "act": clean(data["actual"], 3),
        "fc": clean(data["forecast"], 3),
    }


def build_html(inputs):
    summary = inputs["summary"]
    annual = data_annual(inputs)
    payload = {
        "monthly": data_monthly(inputs),
        "annual": annual,
        "map": data_map(inputs),
        "heat": data_heat(inputs),
        "rows": data_rows(inputs),
        "fc": data_forecast(inputs),
    }
    forecast_included = payload["fc"] is not None
    forecast_note = (
        "Forecast 2020 bersifat ilustratif dan tidak boleh dipakai sebagai prakiraan operasional."
        if forecast_included
        else "Forecast belum tersedia."
    )
    # "</" di dalam <script> bisa menutup tag lebih awal.
    data_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    data_json = data_json.replace("</", "<\\/")

    html = (
        TEMPLATE.replace("__STATS__", stat_html(summary, len(inputs["geojson"]["features"])))
        .replace("__ANNUAL_NOTE__", annual["note"])
        .replace("__FORECAST_NOTE__", forecast_note)
        .replace("__DATA__", data_json)
        .replace("__PLOTLY_JS__", get_plotlyjs())
    )
    OUTPUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_HTML.write_text(html, encoding="utf-8")
    return len(html.encode("utf-8")), forecast_included


def main():
    inputs = load_inputs()
    html_bytes, forecast_included = build_html(inputs)

    panels = [
        "Event bulanan",
        "Komposisi tahunan",
        "Peta event per district",
        "District teratas",
        "Heatmap tahun-bulan",
    ]
    if forecast_included:
        panels.append("Forecast ilustratif 2020")
    panels.append("Tabel detail district")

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
            "figures": panels,
        },
        "outputs": [str(OUTPUT_HTML)],
    }
    VALIDATION_PATH.write_text(
        json.dumps(validation, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"wrote={OUTPUT_HTML} ({html_bytes:,} bytes)")
    print(f"wrote={VALIDATION_PATH}")
    print(json.dumps(validation, indent=2, ensure_ascii=False))



TEMPLATE = r"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nepal Disaster Analytics</title>
<style>
:root{
  --bg:#111217; --panel:#181b1f; --line:#2a2d33; --line2:#34383f; --head:#22252b;
  --ink:#d8d9da; --mute:#9fa4ab; --dim:#6e747c;
  --ls:#5794f2; --fl:#ff9830; --tot:#c8ccd1; --ok:#73bf69;
  --sans:Inter,"Segoe UI",Roboto,"Helvetica Neue",Arial,system-ui,sans-serif;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:13px/1.45 var(--sans);font-variant-numeric:tabular-nums}
.top{height:48px;display:flex;align-items:center;gap:10px;padding:0 16px;background:var(--panel);border-bottom:1px solid var(--line)}
.top .t{font-size:15px;font-weight:600}
.top .c{color:var(--dim)}
.top .r{margin-left:auto;color:var(--mute);font-size:12px}
.vars{display:flex;flex-wrap:wrap;gap:16px;align-items:center;padding:10px 16px;border-bottom:1px solid var(--line)}
.vars label{display:flex;align-items:stretch;font-size:12px;color:var(--mute)}
.vars label span{display:flex;align-items:center;padding:0 10px;background:var(--head);border:1px solid var(--line2);border-right:0;border-radius:2px 0 0 2px;color:var(--ink)}
.vars select{background:var(--bg);color:var(--ink);border:1px solid var(--line2);border-radius:0 2px 2px 0;padding:6px 26px 6px 10px;font:13px var(--sans);min-width:130px;outline:none}
.vars select:focus{border-color:var(--ls)}
.vars .n{margin-left:auto;font-size:12px;color:var(--dim)}
main{padding:12px 16px 24px;max-width:1700px;margin:0 auto}
.row{display:flex;align-items:center;gap:8px;margin:14px 0 8px;font-size:15px;font-weight:600}
.row:first-child{margin-top:0}
.row:before{content:"";width:6px;height:6px;border-right:2px solid var(--mute);border-bottom:2px solid var(--mute);transform:rotate(45deg) translate(-2px,-2px)}
.g{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:8px}
.p{background:var(--panel);border:1px solid var(--line);border-radius:2px;display:flex;flex-direction:column;min-width:0;position:relative}
.s2{grid-column:span 2}.s3{grid-column:span 3}.s4{grid-column:span 4}.s5{grid-column:span 5}.s6{grid-column:span 6}.s7{grid-column:span 7}.s8{grid-column:span 8}.s12{grid-column:span 12}
.ph{display:flex;align-items:baseline;gap:10px;padding:10px 14px 0;min-height:34px}
.ph h2{margin:0;font-size:14px;font-weight:500;color:var(--ink)}
.ph small{color:var(--dim);font-size:12px;margin-left:auto}
.plot{flex:1 1 0;min-height:0;width:100%;overflow:hidden}
.stat{height:116px;overflow:hidden}
.stat .l{padding:10px 14px 0;font-size:12.5px;color:var(--mute)}
.stat .v{padding:2px 14px 0;font-size:34px;font-weight:500;line-height:1.15;position:relative;z-index:1}
.stat .s{padding:0 14px;font-size:12px;color:var(--dim);position:relative;z-index:1}
.stat svg{position:absolute;left:0;right:0;bottom:0;width:100%;height:46px}
.tools{display:flex;gap:12px;align-items:center;padding:8px 14px}
.tools input{background:var(--bg);border:1px solid var(--line2);color:var(--ink);font:13px var(--sans);padding:6px 10px;width:230px;outline:none;border-radius:2px}
.tools input:focus{border-color:var(--ls)}
.tools span{margin-left:auto;color:var(--dim);font-size:12px}
.tw{overflow:auto;max-height:620px}
table{width:100%;border-collapse:collapse;font-size:13px}
th{position:sticky;top:0;background:var(--head);text-align:right;font-weight:600;font-size:12.5px;color:var(--ink);padding:8px 12px;border-bottom:1px solid var(--line2);cursor:pointer;user-select:none;white-space:nowrap}
th[data-k="d"],td:nth-child(2){text-align:left}
th:hover{color:#fff}
th .ar{display:inline-block;width:10px;color:var(--ls)}
td{padding:7px 12px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
tr:hover td{background:rgba(255,255,255,.03)}
td.rk{color:var(--dim);width:36px;padding-right:6px}
.tb{display:flex;height:10px;margin-left:auto}
.tb i{display:block;height:100%}
.tot{display:flex;align-items:center;gap:10px;justify-content:flex-end}
.tot span{width:28px;text-align:right}
.sh{display:inline-block;min-width:54px;padding:2px 8px;text-align:right;color:#fff}
.txt{padding:12px 14px 14px;color:var(--mute);font-size:12.5px;line-height:1.65}
.txt p{margin:0 0 6px}.txt b{color:var(--ink);font-weight:600}
#g-map{position:relative}
@media (max-width:1100px){.s2,.s3{grid-column:span 4}.s4,.s5,.s6,.s7,.s8{grid-column:span 12}.vars .n{display:none}}
@media (max-width:640px){.s2,.s3{grid-column:span 6}.top .r{display:none}.tb{width:80px}.ph small{display:none}}
</style>
<script>__PLOTLY_JS__</script>
</head>
<body>
<div class="top"><span class="t">Nepal Disaster Analytics</span><span class="c">/</span><span>Dashboard</span><span class="r">Landslide &amp; Flood · 2011-2019</span></div>
<div class="vars">
  <label><span>Tipe event</span><select id="sel-m"><option>Total</option><option>Landslide</option><option>Flood</option><option>Landslide + Flood</option></select></label>
  <label><span>Tahun (peta)</span><select id="sel-y"></select></label>
  <div class="n">Sumber: Nepal Landslide and Flood Historical Data · HDFS, Spark, Iceberg, Parquet</div>
</div>
<main>
<div class="row">Ringkasan</div>
<div class="g">
__STATS__
</div>

<div class="row">Kapan dan di mana</div>
<div class="g">
  <section class="p s8" style="height:400px"><div class="ph"><h2>Apa yang terjadi? Event bulanan, 2011-2019</h2></div><div class="plot" id="g-month"></div></section>
  <section class="p s4" style="height:400px"><div class="ph"><h2>Komposisi tahunan</h2><small>__ANNUAL_NOTE__</small></div><div class="plot" id="g-year"></div></section>
  <section class="p s7" style="height:540px"><div class="ph"><h2>Di mana event terkonsentrasi? Peta event per district</h2><small>total di peta: <span id="map-sum">-</span></small></div><div class="plot" id="g-map"></div></section>
  <section class="p s5" style="height:540px"><div class="ph"><h2>District teratas</h2></div><div class="plot" id="g-top"></div></section>
</div>

<div class="row">Pola musiman dan proyeksi</div>
<div class="g">
  <section class="p s6" id="p-heat" style="height:400px"><div class="ph"><h2>Heatmap tahun-bulan</h2><small>terkonsentrasi Juni-September</small></div><div class="plot" id="g-heat"></div></section>
  <section class="p s6" id="p-fc" style="height:400px"><div class="ph"><h2>Forecast ilustratif 2020</h2></div><div class="plot" id="g-fc"></div></section>
</div>

<div class="row">Detail</div>
<div class="g">
  <section class="p s12"><div class="ph"><h2>Tabel detail district</h2><small>20 district teratas, klik header untuk urutkan</small></div>
    <div class="tools"><input id="q" type="search" placeholder="Cari district" autocomplete="off"><span id="rc"></span></div>
    <div class="tw"><table id="tbl"><thead></thead><tbody></tbody></table></div></section>
  <section class="p s12"><div class="txt">
    <p><b>Batas interpretasi.</b> Angka ini komposisi historis, bukan tingkat risiko atau kausalitas. __FORECAST_NOTE__ Curah hujan tidak dipakai karena seluruh kolom rainfall bernilai nol. Baris mentah bukan jumlah kejadian.</p>
    <p><b>Sumber.</b> Event: Nepal Landslide and Flood Historical Data. Batas wilayah: Open Knowledge Nepal, LocalBoundaries (CC BY 4.0). Dibuat dari output/analytics dan data/external. Dashboard ini tidak memerlukan server.</p></div></section>
</div>
</main>

<script>
const D=__DATA__;
const C={ls:'#5794f2',fl:'#ff9830',ink:'#c8ccd1',grid:'#262a30',axis:'#34383f',mute:'#9fa4ab',bg:'#181b1f'};
const MONO='Inter,"Segoe UI",Roboto,Arial,sans-serif';
const HEAT=[[0,'#23272d'],[.2,'#4d4720'],[.4,'#8f7a1e'],[.6,'#d9a521'],[.8,'#f2761f'],[1,'#e02f44']];
const cfg={displaylogo:false,responsive:true,displayModeBar:'hover',modeBarButtonsToRemove:['select2d','lasso2d','autoScale2d']};
const nf=n=>n.toLocaleString('en-US');
const ax=(o={})=>Object.assign({gridcolor:C.grid,zerolinecolor:C.axis,linecolor:C.axis,tickcolor:C.axis,ticks:'outside',ticklen:4,tickfont:{size:10.5},automargin:true,title:{standoff:8,font:{size:10.5,color:'#6e747c'}}},o);
const base=(o={})=>Object.assign({autosize:true,paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',
  font:{family:MONO,size:12,color:C.mute},margin:{l:52,r:16,t:12,b:36},
  hoverlabel:{bgcolor:'#0b0c0f',bordercolor:C.axis,font:{family:MONO,size:12,color:'#e6e8ea'},align:'left'},
  legend:{orientation:'h',x:0,y:1.0,yanchor:'bottom',font:{size:10.5},bgcolor:'rgba(0,0,0,0)'}},o);

/* ---------- KPI sparklines + district cells ---------- */
function spark(id,arr,color){
  const w=200,h=26,mx=Math.max(...arr),n=arr.length;
  const pts=arr.map((v,i)=>[(i/(n-1)*w).toFixed(1),(h-1-v/mx*(h-3)).toFixed(1)]);
  const el=document.getElementById(id);el.setAttribute('viewBox',`0 0 ${w} ${h}`);
  el.innerHTML=`<polygon points="0,${h} ${pts.map(p=>p.join(',')).join(' ')} ${w},${h}" fill="${color}" opacity=".22"/><polyline points="${pts.map(p=>p.join(',')).join(' ')}" fill="none" stroke="${color}" stroke-width="1.5" vector-effect="non-scaling-stroke"/>`;
}
spark('sp0',D.monthly.total,'#8e939a');spark('sp1',D.monthly.ls,C.ls);spark('sp2',D.monthly.fl,C.fl);

/* ---------- segmented controls ---------- */
function seg(id,items,on,cb){
  const el=document.getElementById(id);
  items.forEach((t,i)=>{const b=document.createElement('button');b.textContent=t[0];if(i===on)b.className='on';
    b.onclick=()=>{[...el.children].forEach(x=>x.className='');b.className='on';cb(t[1],t[0])};el.appendChild(b)});
}

/* ---------- P01 monthly ---------- */
const M=D.monthly;
const mt=(name,y,color,vis,fill)=>({type:'scatter',mode:'lines',name,x:M.x,y,visible:vis,line:{color,width:1.6,shape:'linear'},fill:'tozeroy',fillcolor:fill,hovertemplate:'%{x|%Y-%m}<br>'+name+' <b>%{y}</b><extra></extra>'});
Plotly.newPlot('g-month',[
  mt('Total',M.total,C.ink,true,'rgba(200,204,209,.10)'),
  mt('Landslide',M.ls,C.ls,false,'rgba(87,148,242,.12)'),
  mt('Flood',M.fl,C.fl,false,'rgba(255,152,48,.12)')],
  base({margin:{l:52,r:16,t:10,b:20},showlegend:false,hovermode:'x unified',
    xaxis:ax({type:'date',tickformat:'%Y',dtick:'M12',rangeslider:{visible:true,thickness:.08,bgcolor:'#111217',bordercolor:C.axis,borderwidth:1},showspikes:true,spikecolor:'#6e747c',spikethickness:1,spikedash:'dot',spikemode:'across'}),
    yaxis:ax({title:{text:'event unik',standoff:8,font:{size:10.5,color:'#6e747c'}},rangemode:'tozero'})}),cfg);
(function(){const V={'Total':[1,0,0],'Landslide':[0,1,0],'Flood':[0,0,1],'Landslide + Flood':[0,1,1]};document.getElementById('sel-m').onchange=e=>Plotly.restyle('g-month',{visible:V[e.target.value].map(Boolean)})})();

/* ---------- P02 annual ---------- */
const A=D.annual,tot=A.ls.map((v,i)=>v+A.fl[i]);
Plotly.newPlot('g-year',[
  {type:'bar',name:'Landslide',x:A.x,y:A.ls,marker:{color:C.ls},hovertemplate:'%{x}<br>Landslide <b>%{y}</b><extra></extra>'},
  {type:'bar',name:'Flood',x:A.x,y:A.fl,marker:{color:C.fl},hovertemplate:'%{x}<br>Flood <b>%{y}</b><extra></extra>'},
  {type:'scatter',mode:'text',x:A.x,y:tot,text:tot.map(String),textposition:'top center',textfont:{size:10,color:C.ink},hoverinfo:'skip',showlegend:false}],
  base({barmode:'stack',legend:{orientation:'h',x:0,y:1.0,yanchor:'bottom',traceorder:'normal'},bargap:.28,margin:{l:48,r:14,t:30,b:30},
    xaxis:ax({type:'category',ticks:''}),yaxis:ax({rangemode:'tozero'}),
    shapes:[{type:'line',xref:'paper',x0:0,x1:1,yref:'y',y0:A.avg,y1:A.avg,line:{color:'#9fa4ab',width:1,dash:'dash'}}],
    annotations:[{xref:'paper',x:0.01,yref:'y',y:A.avg,text:'μ '+Math.round(A.avg),showarrow:false,xanchor:'left',yanchor:'bottom',font:{size:10,color:'#9fa4ab'}}]}),cfg);

/* ---------- P03 map ---------- */
const MP=D.map;
const zsum=z=>z.reduce((a,b)=>a+b,0);
(function(){
  const el=document.getElementById('g-map');
  el.style.position='relative';
  const feats=MP.geo.features;let minx=1e9,maxx=-1e9,miny=1e9,maxy=-1e9;
  const rings=f=>f.geometry.type==='Polygon'?[f.geometry.coordinates]:f.geometry.coordinates;
  feats.forEach(f=>rings(f).forEach(pg=>pg[0].forEach(([x,y])=>{minx=Math.min(minx,x);maxx=Math.max(maxx,x);miny=Math.min(miny,y);maxy=Math.max(maxy,y)})));
  const k=Math.cos((miny+maxy)/2*Math.PI/180),W=1000,H=(maxy-miny)/((maxx-minx)*k)*W;
  const px=x=>((x-minx)*k/((maxx-minx)*k)*W).toFixed(1),py=y=>((maxy-y)/(maxy-miny)*H).toFixed(1);
  const idx={};MP.loc.forEach((l,i)=>idx[l]=i);
  const paths=feats.map(f=>{const d=rings(f).map(pg=>pg.map(r=>'M'+r.map(([x,y])=>px(x)+','+py(y)).join('L')+'Z').join('')).join('');
    return `<path data-i="${idx[f.properties.k]}" d="${d}"/>`}).join('');
  el.innerHTML=`<svg id="mapsvg" viewBox="0 0 ${W} ${H.toFixed(0)}" preserveAspectRatio="xMidYMid meet" style="position:absolute;inset:0;width:100%;height:100%">${paths}</svg>
  <div id="mtip" style="position:absolute;display:none;pointer-events:none;background:#0b0c0f;border:1px solid #34383f;padding:6px 9px;font:12px Inter,'Segoe UI',Arial,sans-serif;color:#e6e8ea;white-space:nowrap;z-index:5"></div>
  <div style="position:absolute;left:14px;bottom:14px;font:11px Inter,'Segoe UI',Arial,sans-serif;color:#9fa4ab;width:160px"><div style="height:8px;background:linear-gradient(90deg,${HEAT.map(h=>h[1]+' '+h[0]*100+'%').join(',')})"></div><div style="display:flex;justify-content:space-between;margin-top:3px"><span>0</span><span id="mmax">-</span></div></div>`;
  const svg=el.querySelector('svg'),tip=el.querySelector('#mtip');
  const hx=h=>[1,3,5].map(i=>parseInt(h.substr(i,2),16));
  function col(t){t=Math.max(0,Math.min(1,t));for(let i=1;i<HEAT.length;i++){if(t<=HEAT[i][0]){const a=HEAT[i-1],b=HEAT[i],u=(t-a[0])/(b[0]-a[0]),c1=hx(a[1]),c2=hx(b[1]);return 'rgb('+c1.map((v,j)=>Math.round(v+(c2[j]-v)*u)).join(',')+')'}}return HEAT[HEAT.length-1][1]}
  window.paintMap=(z,zmax)=>{svg.querySelectorAll('path').forEach(p=>{p.style.fill=col(z[p.dataset.i]/zmax);p.dataset.z=z[p.dataset.i]});document.getElementById('mmax').textContent=zmax;};
  svg.addEventListener('mousemove',e=>{const p=e.target.closest('path');if(!p){tip.style.display='none';return}
    const r=el.getBoundingClientRect();tip.style.display='block';tip.innerHTML=`<b>${MP.name[p.dataset.i]}</b><br>event <b>${p.dataset.z}</b>`;
    tip.style.left=Math.min(e.clientX-r.left+14,r.width-130)+'px';tip.style.top=(e.clientY-r.top+14)+'px'});
  svg.addEventListener('mouseleave',()=>tip.style.display='none');
  paintMap(MP.z.Total,MP.zt);document.getElementById('map-sum').textContent=nf(zsum(MP.z.Total));
})();
(function(){const sel=document.getElementById('sel-y');['Total'].concat(Object.keys(MP.z).filter(k=>k!=='Total')).forEach(k=>{const o=document.createElement('option');o.textContent=k;sel.appendChild(o)});
sel.onchange=e=>{const k=e.target.value,z=MP.z[k];paintMap(z,k==='Total'?MP.zt:MP.zy);document.getElementById('map-sum').textContent=nf(zsum(z))}})();

/* ---------- P04 top districts ---------- */
const R=D.rows.slice(0,15).reverse(),cap=s=>s.charAt(0)+s.slice(1).toLowerCase();
const rmax=Math.max(...R.map(r=>r.t)),rrange=Math.ceil(rmax*1.15);
const tcd=R.map(r=>[r.t,r.s,r.m]);
Plotly.newPlot('g-top',[
  {type:'bar',orientation:'h',name:'Landslide',y:R.map(r=>cap(r.d)),x:R.map(r=>r.l),marker:{color:C.ls},customdata:tcd,hovertemplate:'<b>%{y}</b><br>Landslide %{x}<br>Total %{customdata[0]}<br>Share Jun-Sep %{customdata[1]:.1f}%<br>Puncak %{customdata[2]}<extra></extra>'},
  {type:'bar',orientation:'h',name:'Flood',y:R.map(r=>cap(r.d)),x:R.map(r=>r.f),marker:{color:C.fl},customdata:tcd,hovertemplate:'<b>%{y}</b><br>Flood %{x}<br>Total %{customdata[0]}<br>Share Jun-Sep %{customdata[1]:.1f}%<br>Puncak %{customdata[2]}<extra></extra>'},
  {type:'scatter',mode:'text',y:R.map(r=>cap(r.d)),x:R.map(r=>r.t),text:R.map(r=>String(r.t)),textposition:'middle right',textfont:{size:10,color:C.ink},hoverinfo:'skip',showlegend:false,cliponaxis:false}],
  base({barmode:'stack',bargap:.3,margin:{l:104,r:30,t:34,b:30},legend:{orientation:'h',x:0,y:1.02,yanchor:'bottom',font:{size:10.5}},
    xaxis:ax({range:[0,rrange]}),yaxis:ax({ticks:'',gridcolor:'rgba(0,0,0,0)',tickfont:{size:10.5,color:C.ink}})}),cfg);

/* ---------- P05 heatmap ---------- */
const H=D.heat;
Plotly.newPlot('g-heat',[{type:'heatmap',x:H.x,y:H.y,z:H.z,text:H.z.map(r=>r.map(v=>v?String(v):'')),texttemplate:'%{text}',textfont:{size:10},
  colorscale:HEAT,xgap:2,ygap:2,
  colorbar:{thickness:8,len:.9,outlinewidth:0,tickfont:{size:10,color:C.mute},ticklen:3,tickcolor:C.axis},
  hovertemplate:'%{y} %{x}<br>event <b>%{z}</b><extra></extra>'}],
  base({margin:{l:46,r:10,t:10,b:30},xaxis:ax({side:'bottom',ticks:'',showgrid:false,type:'category'}),yaxis:ax({type:'category',autorange:'reversed',ticks:'',showgrid:false})}),cfg);

/* ---------- P06 forecast ---------- */
if(D.fc){
const FC=D.fc;
const band=(y,fill,name,show)=>({type:'scatter',mode:'lines',x:FC.x,y,line:{width:0},fill:fill?'tonexty':'none',fillcolor:fill,name,showlegend:!!show,hoverinfo:'skip'});
Plotly.newPlot('g-fc',[
  band(FC.u95,null,'',false),band(FC.l95,'rgba(255,152,48,.12)','Interval 95%',true),
  band(FC.u80,null,'',false),band(FC.l80,'rgba(255,152,48,.22)','Interval 80%',true),
  {type:'scatter',mode:'lines',name:'Aktual',x:FC.x,y:FC.act,line:{color:C.ink,width:1.5},hovertemplate:'%{x|%Y-%m}<br>Aktual <b>%{y}</b><extra></extra>'},
  {type:'scatter',mode:'lines+markers',name:'Forecast 2020',x:FC.x,y:FC.fc,line:{color:C.fl,width:1.6,dash:'dot'},marker:{size:4,color:C.fl},hovertemplate:'%{x|%Y-%m}<br>Forecast <b>%{y}</b><extra></extra>'}],
  base({margin:{l:52,r:16,t:34,b:30},legend:{orientation:'h',x:0,y:1.02,yanchor:'bottom',font:{size:10.5}},
    xaxis:ax({type:'date',tickformat:'%b %Y',dtick:'M6',range:['2017-01-01','2020-12-31']}),yaxis:ax({rangemode:'tozero',title:{text:'event unik',standoff:8,font:{size:10.5,color:'#6e747c'}}}),
    shapes:[{type:'rect',xref:'x',yref:'paper',x0:'2020-01-01',x1:'2020-12-31',y0:0,y1:1,fillcolor:'rgba(255,152,48,.05)',line:{width:0},layer:'below'},
            {type:'line',xref:'x',yref:'paper',x0:'2020-01-01',x1:'2020-01-01',y0:0,y1:1,line:{color:'#6e747c',width:1,dash:'dot'}}]}),cfg);
}else{document.getElementById('p-fc').remove();document.getElementById('p-heat').className='p s12'}

/* ---------- P07 table ---------- */
const cols=[['d','District',0],['l','Landslide',1],['f','Flood',1],['t','Total',1],['s','Share Jun-Sep',1],['m','Bulan puncak',0],['p','Event puncak',1]];
const mx=Math.max(...D.rows.map(r=>r.t));
let sk='t',sd=-1,flt='';
const thead=document.querySelector('#tbl thead'),tbody=document.querySelector('#tbl tbody');
function shade(v){const a=Math.max(0,(v-75)/25);return `background:rgba(224,47,68,${(.25+a*.55).toFixed(2)})`}
function draw(){
  thead.innerHTML='<tr><th style="width:36px">#</th>'+cols.map(c=>`<th data-k="${c[0]}">${c[1]} <span class="ar">${sk===c[0]?(sd>0?'▲':'▼'):''}</span></th>`).join('')+'</tr>';
  let rows=D.rows.filter(r=>r.d.toLowerCase().includes(flt)).slice().sort((a,b)=>{const x=a[sk],y=b[sk];return (typeof x==='string'?x.localeCompare(y):x-y)*sd});
  tbody.innerHTML=rows.map((r,i)=>`<tr><td class="rk">${i+1}</td><td>${r.d}</td><td>${r.l}</td><td>${r.f}</td>
   <td><div class="tot"><div class="tb" style="width:${Math.round(r.t/mx*160)}px"><i style="width:${r.l/r.t*100}%;background:var(--ls)"></i><i style="width:${r.f/r.t*100}%;background:var(--fl)"></i></div><span>${r.t}</span></div></td>
   <td><span class="sh" style="${shade(r.s)}">${r.s.toFixed(1)}</span></td><td>${r.m}</td><td>${r.p}</td></tr>`).join('');
  document.getElementById('rc').textContent=rows.length+' / '+D.rows.length+' baris';
  thead.querySelectorAll('th[data-k]').forEach(th=>th.onclick=()=>{const k=th.dataset.k;if(sk===k)sd*=-1;else{sk=k;sd=k==='d'||k==='m'?1:-1}draw()});
}
document.getElementById('q').oninput=e=>{flt=e.target.value.trim().toLowerCase();draw()};
draw();

window.addEventListener('load',()=>setTimeout(()=>document.querySelectorAll('.js-plotly-plot').forEach(d=>Plotly.Plots.resize(d)),200));
/* ---------- scrollspy ---------- */
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()