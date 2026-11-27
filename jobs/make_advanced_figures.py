import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.cm import ScalarMappable
from matplotlib.collections import PatchCollection
from matplotlib.colors import BoundaryNorm, ListedColormap, Normalize, TwoSlopeNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path as MplPath

ANALYTICS_DIR = Path("/workspace/output/analytics")
FIGURES_DIR = Path("/workspace/output/figures")
DISTRICT_GEOJSON = Path("/workspace/data/external/nepal_districts.geojson")
PROVINCE_GEOJSON = Path("/workspace/data/external/nepal_provinces.geojson")
SUMMARY_JSON = ANALYTICS_DIR / "summary.json"
VALIDATION_PATH = ANALYTICS_DIR / "advanced_figures_validation.json"

import viz_style as vs

LANDSLIDE_COLOR = vs.LANDSLIDE_COLOR
FLOOD_COLOR = vs.FLOOD_COLOR
TIE_COLOR = vs.TIE_COLOR
BASELINE_COLOR = vs.BASELINE_COLOR
ACCENT_COLOR = vs.ACCENT_COLOR
YEARS = vs.YEARS
MONTHS = vs.MONTHS
MONTH_LABELS = vs.MONTH_LABELS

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


def read_analytics(filename):
    path = ANALYTICS_DIR / filename
    if not path.exists():
        raise RuntimeError(f"File analitik belum ada: {path}. Jalankan scripts/13_run_analytics.sh.")
    return pd.read_csv(path)


def load_geojson_features(path, name_property, expected_count, normalizer=None):
    if not path.exists():
        raise RuntimeError(f"GeoJSON belum ada: {path}. Jalankan scripts/16_download_boundaries.sh.")

    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("type") != "FeatureCollection":
        raise RuntimeError(f"Bukan FeatureCollection: {path}")
    if len(payload.get("features", [])) != expected_count:
        raise RuntimeError(
            f"Jumlah fitur {path} adalah {len(payload.get('features', []))}, bukan {expected_count}."
        )

    features = []
    names = set()
    for feature in payload["features"]:
        properties = feature.get("properties") or {}
        raw_name = properties.get(name_property)
        if not raw_name:
            raise RuntimeError(f"Fitur tanpa properti {name_property}: {path}")
        name = normalizer(raw_name) if normalizer else raw_name
        if name in names:
            raise RuntimeError(f"Nama duplikat setelah normalisasi: {name}")
        names.add(name)

        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "Polygon":
            raise RuntimeError(f"Geometri {name} bukan Polygon: {geometry.get('type')}")
        rings = geometry.get("coordinates") or []
        if not rings or len(rings[0]) < 4:
            raise RuntimeError(f"Ring luar tidak valid untuk {name}.")

        features.append(
            {
                "name": name,
                "properties": properties,
                "rings": [
                    [(float(point[0]), float(point[1])) for point in ring]
                    for ring in rings
                    if len(ring) >= 4
                ],
            }
        )

    return features


def rings_to_path(rings):
    vertices = []
    codes = []
    for ring in rings:
        vertices.extend(ring)
        codes.extend([MplPath.MOVETO] + [MplPath.LINETO] * (len(ring) - 2) + [MplPath.CLOSEPOLY])
    return MplPath(vertices, codes)


def set_map_limits(ax, features, margin=0.15):
    xs = [point[0] for feature in features for ring in feature["rings"] for point in ring]
    ys = [point[1] for feature in features for ring in feature["rings"] for point in ring]
    ax.set_xlim(min(xs) - margin, max(xs) + margin)
    ax.set_ylim(min(ys) - margin, max(ys) + margin)
    ax.set_aspect("equal")
    ax.set_axis_off()


def add_features(ax, features, values, cmap, norm, linewidth=0.45):
    patches = []
    facecolors = []
    for feature in features:
        patches.append(PathPatch(rings_to_path(feature["rings"])))
        facecolors.append(cmap(norm(values.get(feature["name"], 0))))

    collection = PatchCollection(
        patches,
        facecolor=facecolors,
        edgecolor="#ffffff",
        linewidths=linewidth,
    )
    ax.add_collection(collection)
    set_map_limits(ax, features)
    return collection


def polygon_centroid(ring):
    area = 0.0
    cx = 0.0
    cy = 0.0
    for index in range(len(ring) - 1):
        x0, y0 = ring[index]
        x1, y1 = ring[index + 1]
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    area *= 0.5
    if abs(area) < 1e-12:
        xs = [point[0] for point in ring]
        ys = [point[1] for point in ring]
        return sum(xs) / len(xs), sum(ys) / len(ys)
    return cx / (6.0 * area), cy / (6.0 * area)


def add_source_note(fig, note="Peta deskriptif, bukan peta risiko."):
    fig.text(
        0.01,
        0.01,
        "Sumber event: Nepal Landslide and Flood Historical Data. "
        f"Batas: Open Knowledge Nepal, LocalBoundaries (CC BY 4.0). {note}",
        fontsize=6.5,
        color="#555555",
    )


def save_figure(fig, path):
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"wrote={path}")


def load_inputs():
    counts = read_analytics("events_by_district.csv")
    counts["district"] = counts["district"].map(normalize_district)
    if counts["district"].duplicated().any():
        raise RuntimeError("District duplikat pada events_by_district.csv.")

    year_month = read_analytics("events_by_year_month.csv")
    district_year = read_analytics("events_by_district_year.csv")
    active = read_analytics("active_districts_by_year.csv")
    seasonality = read_analytics("district_seasonality.csv")
    temperature = read_analytics("temperature_monthly.csv")
    temperature_association = json.loads(
        (ANALYTICS_DIR / "temperature_association.json").read_text(encoding="utf-8")
    )
    summary = json.loads(SUMMARY_JSON.read_text(encoding="utf-8"))

    district_features = load_geojson_features(
        DISTRICT_GEOJSON, "DISTRICT", 77, normalize_district
    )
    province_features = load_geojson_features(PROVINCE_GEOJSON, "PR_NAME", 7)

    district_names = {feature["name"] for feature in district_features}
    count_names = set(counts["district"])
    if district_names != count_names:
        raise RuntimeError(
            f"Join district gagal; fitur tanpa data={sorted(district_names - count_names)}; "
            f"data tanpa fitur={sorted(count_names - district_names)}"
        )

    district_province = {
        feature["name"]: feature["properties"]["PR_NAME"] for feature in district_features
    }
    province_values = defaultdict(int)
    for row in counts.itertuples():
        province_values[district_province[row.district]] += int(row.total)

    province_names = {feature["name"] for feature in province_features}
    if province_names != set(province_values):
        raise RuntimeError(
            f"Join province gagal; fitur tanpa data={sorted(province_names - set(province_values))}; "
            f"data tanpa fitur={sorted(set(province_values) - province_names)}"
        )

    if int(counts["total"].sum()) != int(summary["curated_event_rows"]):
        raise RuntimeError("Total district tidak sama dengan summary curated_event_rows.")
    if int(year_month["total"].sum()) != int(summary["curated_event_rows"]):
        raise RuntimeError("Total year-month tidak sama dengan summary curated_event_rows.")
    if int(district_year["total"].sum()) != int(summary["curated_event_rows"]):
        raise RuntimeError("Total district-year tidak sama dengan summary curated_event_rows.")
    if int(province_values_sum := sum(province_values.values())) != int(summary["curated_event_rows"]):
        raise RuntimeError("Total province tidak sama dengan summary curated_event_rows.")
    if len(active) != len(YEARS):
        raise RuntimeError(f"Jumlah tahun active_districts_by_year {len(active)}, bukan {len(YEARS)}.")
    if int(seasonality["events"].sum()) != int(summary["curated_event_rows"]):
        raise RuntimeError("Total district_seasonality tidak sama dengan curated_event_rows.")
    if int(seasonality["district"].nunique()) != len(counts):
        raise RuntimeError("Jumlah district seasonality tidak sama dengan events_by_district.")
    monsoon_expected = int(
        year_month[year_month["month"].between(6, 9)]["total"].sum()
    )
    if int(seasonality["monsoon_events"].sum()) != monsoon_expected:
        raise RuntimeError("Total monsoon_events tidak sama dengan year_month Jun-Sep.")
    if int(temperature["events"].sum()) != int(summary["curated_event_rows"]):
        raise RuntimeError("Total events temperature_monthly tidak sama dengan curated_event_rows.")
    if len(temperature) != len(YEARS) * 12:
        raise RuntimeError(f"Jumlah baris temperature_monthly {len(temperature)}, bukan {len(YEARS) * 12}.")
    if "correlations" not in temperature_association:
        raise RuntimeError("temperature_association.json tidak memiliki field correlations.")

    return {
        "counts": counts,
        "year_month": year_month,
        "district_year": district_year,
        "active": active,
        "seasonality": seasonality,
        "temperature": temperature,
        "temperature_association": temperature_association,
        "summary": summary,
        "district_features": district_features,
        "province_features": province_features,
        "province_values": dict(province_values),
        "province_values_sum": province_values_sum,
    }


def draw_year_month_heatmap(year_month, output):
    pivot = (
        year_month.pivot(index="year", columns="month", values="total")
        .reindex(index=YEARS, columns=MONTHS, fill_value=0)
        .fillna(0)
        .astype(int)
    )
    values = pivot.values
    max_value = int(values.max())
    peak_row, peak_col = np.unravel_index(np.argmax(values), values.shape)
    peak_year = YEARS[peak_row]
    peak_month_label = MONTH_LABELS[peak_col]

    fig, ax = plt.subplots(figsize=(10.5, 4.9))
    image = ax.imshow(values, aspect="auto", cmap="YlOrRd", vmin=0, vmax=max_value)
    ax.set_xticks(range(len(MONTHS)), MONTH_LABELS)
    ax.set_yticks(range(len(YEARS)), [str(year) for year in YEARS])
    ax.set_xlabel("Bulan")
    ax.set_ylabel("Tahun")
    ax.set_title(
        f"Kapan event terjadi? Puncak {peak_month_label} {peak_year}: {max_value} event",
        fontsize=12,
    )

    ax.add_patch(
        plt.Rectangle(
            (peak_col - 0.5, peak_row - 0.5),
            1,
            1,
            fill=False,
            edgecolor="#1f1f1f",
            linewidth=1.6,
        )
    )

    for row in range(values.shape[0]):
        for col in range(values.shape[1]):
            value = int(values[row, col])
            if value > 0:
                ax.text(
                    col,
                    row,
                    str(value),
                    ha="center",
                    va="center",
                    fontsize=6.2,
                    color="white" if value > max_value * 0.62 else "#222222",
                )

    colorbar = fig.colorbar(image, ax=ax, fraction=0.03, pad=0.02)
    colorbar.set_label("Jumlah event unik")
    fig.text(
        0.01,
        0.01,
        "2011 dan 2019 adalah tahun parsial. Nilai 0 tidak diberi label.",
        fontsize=7,
        color="#555555",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    save_figure(fig, output)


def draw_district_year_heatmap(counts, district_year, output):
    top_districts = list(counts.sort_values("total", ascending=False).head(20)["district"])
    pivot = (
        district_year.pivot(index="district", columns="year", values="total")
        .reindex(index=top_districts, columns=YEARS, fill_value=0)
        .fillna(0)
        .astype(int)
    )
    values = pivot.values
    max_value = int(values.max())
    labels = [name.title() for name in pivot.index]

    fig, ax = plt.subplots(figsize=(9.8, 7.4))
    image = ax.imshow(values, aspect="auto", cmap="YlOrRd", vmin=0, vmax=max_value)
    ax.set_xticks(range(len(YEARS)), [str(year) for year in YEARS])
    ax.set_yticks(range(len(labels)), labels)
    ax.set_xlabel("Tahun")
    ax.set_ylabel("District")
    ax.set_title("20 district teratas: kontribusi per tahun berbeda-beda", fontsize=12)

    for row in range(values.shape[0]):
        for col in range(values.shape[1]):
            value = int(values[row, col])
            if value > 0:
                ax.text(
                    col,
                    row,
                    str(value),
                    ha="center",
                    va="center",
                    fontsize=6.4,
                    color="white" if value > max_value * 0.62 else "#222222",
                )

    colorbar = fig.colorbar(image, ax=ax, fraction=0.03, pad=0.02)
    colorbar.set_label("Jumlah event unik")
    fig.text(
        0.01,
        0.01,
        "District diurutkan berdasarkan total event 2011-2019. 2011 dan 2019 parsial.",
        fontsize=7,
        color="#555555",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    save_figure(fig, output)


def draw_pareto(counts, output):
    ordered = counts.sort_values("total", ascending=False).reset_index(drop=True)
    top = ordered.head(20).copy()
    total_all = int(ordered["total"].sum())
    top_sum = int(top["total"].sum())
    cumulative = top["total"].cumsum() / total_all * 100.0
    cumulative_all = ordered["total"].cumsum() / total_all * 100.0
    crossing = int((cumulative_all < 80).sum()) + 1
    crossing_value = float(cumulative_all.iloc[crossing - 1])
    labels = [name.title() for name in top["district"]]
    positions = np.arange(len(top))

    fig, ax = plt.subplots(figsize=(11.5, 5.6))
    bars = ax.bar(positions, top["total"], color=LANDSLIDE_COLOR, width=0.72)
    ax.set_xticks(positions, labels, rotation=55, ha="right")
    ax.set_ylabel("Event unik")
    ax.set_xlabel("District")
    ax.set_title(
        f"Pareto: 20 district teratas menyumbang {top_sum / total_all * 100:.0f}% event",
        fontsize=11.5,
    )
    ax.grid(axis="y", alpha=0.25)
    ax.set_axisbelow(True)

    for bar in bars:
        value = int(bar.get_height())
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            value + 0.8,
            str(value),
            ha="center",
            va="bottom",
            fontsize=6.5,
        )

    ax2 = ax.twinx()
    line = ax2.plot(
        positions,
        cumulative,
        color=FLOOD_COLOR,
        marker="o",
        markersize=3.5,
        linewidth=1.6,
    )[0]
    ax2.set_ylim(0, 100)
    ax2.set_ylabel("Kumulatif (%)")
    ax2.axhline(
        cumulative.iloc[-1],
        color="#999999",
        linestyle="--",
        linewidth=0.8,
    )
    ax2.annotate(
        f"{cumulative.iloc[-1]:.1f}%",
        (positions[-1], cumulative.iloc[-1]),
        xytext=(-18, -14),
        textcoords="offset points",
        fontsize=7.5,
        color=FLOOD_COLOR,
    )

    ax.text(
        0.99,
        0.96,
        f"Top 20 = {top_sum:,} event ({top_sum / total_all * 100:.1f}%)\n"
        f"80% event dicapai oleh {crossing} district ({crossing_value:.1f}%)\n"
        f"Total = {total_all:,} event",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=8.5,
        bbox={"facecolor": "white", "edgecolor": "#cccccc", "boxstyle": "round,pad=0.4"},
    )

    fig.text(
        0.01,
        0.01,
        "Batang = event unik per district; garis = kumulatif terhadap total 2.365 event unik. "
        "Pareto deskriptif, bukan prioritas risiko.",
        fontsize=7,
        color="#555555",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    save_figure(fig, output)


def draw_scatter(counts, output):
    data = counts.copy()
    data["dominant"] = np.where(
        data["landslide"] > data["flood"],
        "Landslide dominan",
        np.where(data["flood"] > data["landslide"], "Flood dominan", "Seri"),
    )
    color_map = {
        "Landslide dominan": LANDSLIDE_COLOR,
        "Flood dominan": FLOOD_COLOR,
        "Seri": TIE_COLOR,
    }
    sizes = 24 + data["total"] * 1.8
    counts_by_dominant = data["dominant"].value_counts()

    fig, ax = plt.subplots(figsize=(8.6, 6.8))
    ax.scatter(
        data["landslide"],
        data["flood"],
        s=sizes,
        c=[color_map[value] for value in data["dominant"]],
        alpha=0.78,
        edgecolors="#ffffff",
        linewidths=0.5,
    )

    max_value = int(max(data["landslide"].max(), data["flood"].max())) + 3
    ax.plot([0, max_value], [0, max_value], color="#777777", linestyle="--", linewidth=1)
    ax.set_xlim(-1, 62)
    ax.set_ylim(-1, 60)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("Jumlah event Landslide")
    ax.set_ylabel("Jumlah event Flood")
    ax.set_title(
        f"Komposisi tipe: {counts_by_dominant.get('Landslide dominan', 0)} district "
        "dominan Landslide",
        fontsize=11.5,
    )
    ax.grid(alpha=0.22)
    ax.set_axisbelow(True)

    top_ten = data.sort_values("total", ascending=False).head(10)
    label_specs = {
        "sankhuwasabha": ((-8, 4), "right"),
        "baglung": ((8, -6), "left"),
        "nuwakot": ((0, 8), "center"),
        "sindhupalchok": ((8, 4), "left"),
        "jhapa": ((8, 4), "left"),
        "kaski": ((8, 4), "left"),
        "taplejung": ((8, -9), "left"),
        "kathmandu": ((-8, 4), "right"),
        "morang": ((8, 4), "left"),
        "ilam": ((8, 4), "left"),
    }
    for row in top_ten.itertuples():
        offset, alignment = label_specs.get(row.district, ((6, 4), "left"))
        ax.annotate(
            row.district.title(),
            (row.landslide, row.flood),
            xytext=offset,
            textcoords="offset points",
            ha=alignment,
            fontsize=6.6,
            color="#333333",
            bbox={"facecolor": "white", "alpha": 0.72, "edgecolor": "none", "pad": 0.7},
        )

    handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            linestyle="None",
            markerfacecolor=color_map[label],
            markeredgecolor="#ffffff",
            markersize=7,
            label=f"{label} ({counts_by_dominant.get(label, 0)})",
        )
        for label in ["Landslide dominan", "Flood dominan", "Seri"]
    ]
    handles.append(Line2D([0], [0], color="#777777", linestyle="--", label="Landslide = Flood"))
    ax.legend(handles=handles, loc="upper right", fontsize=8, frameon=True)
    fig.text(
        0.01,
        0.01,
        f"Ukuran titik = total event. {counts_by_dominant.get('Landslide dominan', 0)} district "
        f"dominan Landslide, {counts_by_dominant.get('Flood dominan', 0)} dominan Flood, "
        f"{counts_by_dominant.get('Seri', 0)} seri. Komposisi historis, bukan risiko.",
        fontsize=7,
        color="#555555",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    save_figure(fig, output)


def draw_small_multiples(district_features, district_year, output):
    district_names = [feature["name"] for feature in district_features]
    pivot = (
        district_year.pivot(index="district", columns="year", values="total")
        .reindex(index=district_names, columns=YEARS, fill_value=0)
        .fillna(0)
        .astype(int)
    )
    vmax = int(pivot.values.max())
    cmap = plt.get_cmap("YlOrRd")
    norm = Normalize(vmin=0, vmax=vmax)

    fig, axes = plt.subplots(3, 3, figsize=(12.5, 10.2))
    for ax, year in zip(axes.flat, YEARS):
        values = {name: int(pivot.loc[name, year]) for name in district_names}
        add_features(ax, district_features, values, cmap, norm, linewidth=0.35)
        label = f"{year}*" if year in (2011, 2019) else str(year)
        ax.set_title(label, fontsize=11, pad=4)

    colorbar = fig.colorbar(
        ScalarMappable(norm=norm, cmap=cmap),
        ax=axes.ravel().tolist(),
        fraction=0.025,
        pad=0.02,
    )
    colorbar.set_label("Jumlah event unik")
    fig.suptitle("Di mana event terkonsentrasi? Pola per district dan tahun", fontsize=14)
    add_source_note(fig, "* 2011 dan 2019 adalah tahun parsial.")
    fig.subplots_adjust(left=0.02, right=0.90, top=0.92, bottom=0.04, hspace=0.08, wspace=0.03)
    save_figure(fig, output)


def draw_province_map(province_features, province_values, output):
    values = {feature["name"]: province_values[feature["name"]] for feature in province_features}
    vmax = max(values.values())
    cmap = plt.get_cmap("YlOrRd")
    norm = Normalize(vmin=0, vmax=vmax)
    ranked = sorted(values.items(), key=lambda item: item[1], reverse=True)
    top_names = [name.replace(" Province", "") for name, _ in ranked[:2]]
    top_share = (ranked[0][1] + ranked[1][1]) / sum(values.values()) * 100.0

    fig, ax = plt.subplots(figsize=(9.2, 5.8))
    add_features(ax, province_features, values, cmap, norm, linewidth=0.8)
    ax.set_title(
        f"Di mana event terbanyak? {top_names[0]} dan {top_names[1]} "
        f"menyumbang {top_share:.0f}%",
        fontsize=12,
    )

    for feature in province_features:
        x, y = polygon_centroid(feature["rings"][0])
        name = feature["name"].replace(" Province", "")
        value = values[feature["name"]]
        ax.text(
            x,
            y,
            f"{name}\n{value:,}",
            ha="center",
            va="center",
            fontsize=7.6,
            color="#1f1f1f",
            bbox={"facecolor": "white", "alpha": 0.72, "edgecolor": "none", "pad": 1.3},
        )

    colorbar = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), ax=ax, fraction=0.035, pad=0.02)
    colorbar.set_label("Jumlah event unik")
    add_source_note(fig)
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    save_figure(fig, output)


def draw_dominant_type_map(district_features, counts, output):
    data = counts.set_index("district")
    categories = {}
    for name in data.index:
        landslide = int(data.loc[name, "landslide"])
        flood = int(data.loc[name, "flood"])
        if landslide > flood:
            categories[name] = 0
        elif flood > landslide:
            categories[name] = 1
        else:
            categories[name] = 2

    cmap = ListedColormap([LANDSLIDE_COLOR, FLOOD_COLOR, TIE_COLOR])
    norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5], cmap.N)
    counts_by_category = {
        0: sum(value == 0 for value in categories.values()),
        1: sum(value == 1 for value in categories.values()),
        2: sum(value == 2 for value in categories.values()),
    }

    fig, ax = plt.subplots(figsize=(8.8, 5.6))
    add_features(ax, district_features, categories, cmap, norm, linewidth=0.4)
    ax.set_title(
        f"Pola tipe: {counts_by_category[0]} district dominan Landslide, "
        f"{counts_by_category[1]} dominan Flood",
        fontsize=12,
    )

    handles = [
        Patch(facecolor=LANDSLIDE_COLOR, label=f"Landslide dominan ({counts_by_category[0]})"),
        Patch(facecolor=FLOOD_COLOR, label=f"Flood dominan ({counts_by_category[1]})"),
        Patch(facecolor=TIE_COLOR, label=f"Seri ({counts_by_category[2]})"),
    ]
    fig.legend(
        handles=handles,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.055),
        ncol=3,
        fontsize=8,
        frameon=False,
    )
    add_source_note(fig)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.92, bottom=0.13)
    save_figure(fig, output)


def draw_landslide_share_map(district_features, counts, output):
    data = counts.set_index("district")
    shares = {
        name: (int(data.loc[name, "landslide"]) / int(data.loc[name, "total"]) * 100.0)
        for name in data.index
    }
    cmap = plt.get_cmap("RdBu")
    norm = TwoSlopeNorm(vmin=0, vcenter=50, vmax=100)

    fig, ax = plt.subplots(figsize=(8.8, 5.6))
    add_features(ax, district_features, shares, cmap, norm, linewidth=0.4)
    ax.set_title("District utara cenderung dominan Landslide, selatan dominan Flood", fontsize=11.5)

    colorbar = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), ax=ax, fraction=0.035, pad=0.02)
    colorbar.set_label("Share Landslide (%)")
    colorbar.set_ticks([0, 25, 50, 75, 100])
    fig.text(
        0.01,
        0.01,
        "Merah = dominan Flood; biru = dominan Landslide; putih = seimbang. "
        "Batas: Open Knowledge Nepal, LocalBoundaries (CC BY 4.0).",
        fontsize=6.5,
        color="#555555",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    save_figure(fig, output)


def draw_active_districts(active, output):
    years = active["year"].astype(int).tolist()
    districts = active["active_districts"].astype(int).tolist()
    events = active["total_events"].astype(int).tolist()

    fig, ax = plt.subplots(figsize=(9.4, 5.2))
    bars = ax.bar(years, districts, color="#4c78a8", width=0.68)
    ax.set_ylim(0, max(districts) * 1.22)
    ax.set_xticks(years)
    ax.set_xlabel("Tahun")
    ax.set_ylabel("District aktif")
    ax.set_title("Cakupan district melebar pada 2019; 2015 paling sedikit", fontsize=11.5)
    ax.grid(axis="y", alpha=0.22)
    ax.set_axisbelow(True)

    for bar, value in zip(bars, districts):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            value + 1.2,
            str(value),
            ha="center",
            va="bottom",
            fontsize=8,
        )

    ax2 = ax.twinx()
    ax2.plot(years, events, color=FLOOD_COLOR, marker="o", linewidth=1.7)
    ax2.set_ylim(0, max(events) * 1.22)
    ax2.set_ylabel("Event unik")

    handles = [
        Patch(facecolor="#4c78a8", label="District aktif"),
        Line2D([0], [0], color=FLOOD_COLOR, marker="o", label="Event unik"),
    ]
    ax.legend(handles=handles, loc="upper left", fontsize=8)
    fig.text(
        0.01,
        0.01,
        "2011 dan 2019 adalah tahun parsial.",
        fontsize=7,
        color="#555555",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    save_figure(fig, output)


def draw_district_monsoon_share(seasonality, output):
    data = seasonality.copy().sort_values("events", ascending=False)
    total_share = data["monsoon_events"].sum() / data["events"].sum() * 100.0

    fig, ax = plt.subplots(figsize=(9.8, 6.1))
    scatter = ax.scatter(
        data["events"],
        data["monsoon_share_pct"],
        s=18 + data["events"] * 1.6,
        c=data["peak_month"],
        cmap="twilight",
        alpha=0.86,
        edgecolors="white",
        linewidths=0.5,
    )
    ax.axhline(total_share, color=BASELINE_COLOR, linestyle="--", linewidth=1.1)
    ax.text(
        data["events"].min() * 0.9,
        total_share - 1.4,
        f"Rata-rata: {total_share:.1f}%",
        ha="left",
        va="top",
        fontsize=7.5,
        color=BASELINE_COLOR,
    )
    ax.set_xscale("log")
    ax.set_xlim(data["events"].min() * 0.8, data["events"].max() * 1.2)
    ax.set_ylim(70, 103)
    ax.set_xlabel("Total event district (skala log)")
    ax.set_ylabel("Share event Jun-Sep (%)")
    ax.set_title(
        f"Konsentrasi musiman: {total_share:.0f}% event terjadi Jun-Sep",
        fontsize=11.5,
    )
    ax.grid(alpha=0.2)
    ax.set_axisbelow(True)

    focus = data[data["events"] >= 20]
    annotated = pd.concat(
        [focus.nsmallest(3, "monsoon_share_pct"), focus.nlargest(2, "monsoon_share_pct")]
    )
    label_offsets = {
        "mustang": (8, -2, "left"),
        "dolpa": (8, -12, "left"),
        "chitwan": (8, 8, "left"),
        "kaski": (-10, 10, "right"),
        "morang": (8, -14, "left"),
        "kalikot": (8, 8, "left"),
        "terhathum": (8, -12, "left"),
    }
    for row in annotated.itertuples():
        offset_x, offset_y, alignment = label_offsets.get(
            row.district, (6, 5, "left")
        )
        ax.annotate(
            f"{row.district.title()} ({row.monsoon_share_pct:.0f}%)",
            (row.events, row.monsoon_share_pct),
            xytext=(offset_x, offset_y),
            textcoords="offset points",
            ha=alignment,
            fontsize=6.8,
            bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "none", "pad": 0.7},
        )

    colorbar = fig.colorbar(scatter, ax=ax, fraction=0.03, pad=0.02)
    colorbar.set_ticks(MONTHS)
    colorbar.set_ticklabels(MONTH_LABELS)
    colorbar.set_label("Bulan puncak", fontsize=8)
    colorbar.ax.tick_params(labelsize=6.5)
    add_source_note(
        fig,
        "Diagnostik deskriptif: district dengan event banyak juga paling musiman; bukan klaim kausalitas.",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    save_figure(fig, output)


def draw_quality_dashboard(summary, output):
    fig, axes = plt.subplots(2, 2, figsize=(11.2, 7.2))
    ax_volume, ax_duplicates, ax_rainfall, ax_coverage = axes.flat

    volume_labels = ["Raw rows", "Positive rows", "Positive unique", "Curated events"]
    volume_values = [
        int(summary["raw_rows"]),
        int(summary["raw_positive_rows"]),
        int(summary["positive_unique_rows"]),
        int(summary["curated_event_rows"]),
    ]
    volume_colors = ["#8c8c8c", "#4c78a8", "#72a0c1", LANDSLIDE_COLOR]
    ax_volume.barh(volume_labels, volume_values, color=volume_colors)
    ax_volume.set_xscale("log")
    ax_volume.invert_yaxis()
    ax_volume.set_title("Volume dan Grain Data")
    ax_volume.set_xlabel("Jumlah baris (skala log)")
    for index, value in enumerate(volume_values):
        ax_volume.text(value * 1.10, index, f"{value:,}", va="center", fontsize=8)

    duplicate_labels = ["Raw duplicate", "Positive duplicate"]
    duplicate_values = [int(summary["raw_duplicate_rows"]), int(summary["positive_duplicate_rows"])]
    duplicate_bars = ax_duplicates.bar(duplicate_labels, duplicate_values, color=["#b07aa1", "#e15759"])
    ax_duplicates.set_title("Baris Duplikat")
    ax_duplicates.set_ylabel("Jumlah baris")
    for bar, value in zip(duplicate_bars, duplicate_values):
        ax_duplicates.text(
            bar.get_x() + bar.get_width() / 2,
            value + 45,
            f"{value:,}",
            ha="center",
            va="bottom",
            fontsize=8.5,
        )

    ax_rainfall.axis("off")
    ax_rainfall.set_title("Kualitas Curah Hujan")
    ax_rainfall.text(0.5, 0.62, "0", ha="center", va="center", fontsize=48, color=FLOOD_COLOR)
    ax_rainfall.text(0.5, 0.38, "baris dengan curah hujan non-nol", ha="center", va="center", fontsize=9)
    ax_rainfall.text(
        0.5,
        0.20,
        "4 kolom rainfall tidak dipakai",
        ha="center",
        va="center",
        fontsize=8,
        color="#555555",
    )

    ax_coverage.axis("off")
    ax_coverage.set_title("Cakupan Data")
    ax_coverage.text(0.5, 0.58, "77/77", ha="center", va="center", fontsize=38, color=LANDSLIDE_COLOR)
    ax_coverage.text(0.5, 0.38, "district dengan event", ha="center", va="center", fontsize=9)
    ax_coverage.text(
        0.5,
        0.18,
        f"{int(summary['curated_event_rows']):,} event unik",
        ha="center",
        va="center",
        fontsize=10,
        color="#333333",
    )

    fig.suptitle("Kualitas data: 2.365 event dari 210.197 baris mentah", fontsize=14)
    fig.text(
        0.01,
        0.01,
        "Grain berbeda: baris mentah bukan jumlah kejadian. Angka diambil dari summary.json.",
        fontsize=7,
        color="#555555",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 0.95))
    save_figure(fig, output)


def main():
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    VALIDATION_PATH.parent.mkdir(parents=True, exist_ok=True)
    inputs = load_inputs()

    counts = inputs["counts"]
    output_paths = {
        "year_month_heatmap": FIGURES_DIR / "year_month_heatmap.png",
        "district_year_heatmap": FIGURES_DIR / "district_year_heatmap.png",
        "district_pareto": FIGURES_DIR / "district_pareto.png",
        "landslide_flood_scatter": FIGURES_DIR / "landslide_flood_scatter.png",
        "district_event_map_by_year": FIGURES_DIR / "district_event_map_by_year.png",
        "province_event_map": FIGURES_DIR / "province_event_map.png",
        "district_dominant_type_map": FIGURES_DIR / "district_dominant_type_map.png",
        "district_landslide_share_map": FIGURES_DIR / "district_landslide_share_map.png",
        "active_districts_by_year": FIGURES_DIR / "active_districts_by_year.png",
        "district_monsoon_share": FIGURES_DIR / "district_monsoon_share.png",
        "data_quality_dashboard": FIGURES_DIR / "data_quality_dashboard.png",
    }

    draw_year_month_heatmap(inputs["year_month"], output_paths["year_month_heatmap"])
    draw_district_year_heatmap(counts, inputs["district_year"], output_paths["district_year_heatmap"])
    draw_pareto(counts, output_paths["district_pareto"])
    draw_scatter(counts, output_paths["landslide_flood_scatter"])
    draw_small_multiples(
        inputs["district_features"], inputs["district_year"], output_paths["district_event_map_by_year"]
    )
    draw_province_map(
        inputs["province_features"], inputs["province_values"], output_paths["province_event_map"]
    )
    draw_dominant_type_map(
        inputs["district_features"], counts, output_paths["district_dominant_type_map"]
    )
    draw_landslide_share_map(
        inputs["district_features"], counts, output_paths["district_landslide_share_map"]
    )
    draw_active_districts(inputs["active"], output_paths["active_districts_by_year"])
    draw_district_monsoon_share(
        inputs["seasonality"], output_paths["district_monsoon_share"]
    )
    draw_quality_dashboard(inputs["summary"], output_paths["data_quality_dashboard"])

    top20_share = (
        counts.sort_values("total", ascending=False).head(20)["total"].sum()
        / counts["total"].sum()
        * 100.0
    )
    dominant_counts = counts.assign(
        dominant=np.where(
            counts["landslide"] > counts["flood"],
            "landslide",
            np.where(counts["flood"] > counts["landslide"], "flood", "tie"),
        )
    )["dominant"].value_counts()

    validation = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "inputs": {
            "district_geojson": str(DISTRICT_GEOJSON),
            "province_geojson": str(PROVINCE_GEOJSON),
            "summary": str(SUMMARY_JSON),
        },
        "checks": {
            "district_count": int(counts["district"].nunique()),
            "sum_total": int(counts["total"].sum()),
            "sum_landslide": int(counts["landslide"].sum()),
            "sum_flood": int(counts["flood"].sum()),
            "year_month_sum": int(inputs["year_month"]["total"].sum()),
            "district_year_sum": int(inputs["district_year"]["total"].sum()),
            "active_years": int(len(inputs["active"])),
            "active_districts_min": int(inputs["active"]["active_districts"].min()),
            "active_districts_max": int(inputs["active"]["active_districts"].max()),
            "province_count": int(len(inputs["province_features"])),
            "province_sum": int(inputs["province_values_sum"]),
            "seasonality_districts": int(inputs["seasonality"]["district"].nunique()),
            "seasonality_total": int(inputs["seasonality"]["events"].sum()),
            "monsoon_share_pct": round(
                float(
                    inputs["seasonality"]["monsoon_events"].sum()
                    / inputs["seasonality"]["events"].sum()
                    * 100.0
                ),
                2,
            ),
            "temperature_months": int(len(inputs["temperature"])),
            "temperature_association": inputs["temperature_association"]["correlations"],
            "top20_share_pct": round(float(top20_share), 2),
            "dominant_counts": {
                "landslide": int(dominant_counts.get("landslide", 0)),
                "flood": int(dominant_counts.get("flood", 0)),
                "tie": int(dominant_counts.get("tie", 0)),
            },
        },
        "outputs": [str(path) for path in output_paths.values()],
    }
    VALIDATION_PATH.write_text(
        json.dumps(validation, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote={VALIDATION_PATH}")
    print(json.dumps(validation, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
