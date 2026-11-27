import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.cm import ScalarMappable
from matplotlib.collections import PolyCollection
from matplotlib.colors import Normalize

GEOJSON_PATH = Path("/workspace/data/external/nepal_districts.geojson")
DISTRICT_CSV = Path("/workspace/output/analytics/events_by_district.csv")
FIGURES_DIR = Path("/workspace/output/figures")
VALIDATION_PATH = Path("/workspace/output/analytics/district_map_validation.json")

GEOJSON_URL = "https://localboundries.oknp.org/data/district/nepal.geojson"
GEOJSON_LICENSE = "CC BY 4.0"
GEOJSON_ATTRIBUTION = (
    "Open Knowledge Nepal, LocalBoundaries of Nepal, CC BY 4.0, "
    "https://localboundries.oknp.org, diakses 2026-10-27"
)
EXPECTED_DISTRICTS = 77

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
    key = name.strip().lower()
    return ALIASES.get(key, key)


def load_boundaries():
    raw_bytes = GEOJSON_PATH.read_bytes()
    payload = json.loads(raw_bytes.decode("utf-8"))

    if payload.get("type") != "FeatureCollection":
        raise RuntimeError("GeoJSON bukan FeatureCollection.")
    if len(payload.get("features", [])) != EXPECTED_DISTRICTS:
        raise RuntimeError(
            f"Jumlah fitur GeoJSON {len(payload.get('features', []))}, "
            f"bukan {EXPECTED_DISTRICTS}."
        )

    boundaries = {}
    geometry_types = set()
    all_x = []
    all_y = []

    for feature in payload["features"]:
        properties = feature.get("properties") or {}
        raw_name = properties.get("DISTRICT")
        if not raw_name:
            raise RuntimeError("Ada fitur GeoJSON tanpa properti DISTRICT.")

        name = normalize_district(raw_name)
        if name in boundaries:
            raise RuntimeError(f"District duplikat setelah normalisasi: {name}")

        geometry = feature.get("geometry") or {}
        geometry_type = geometry.get("type")
        geometry_types.add(geometry_type)
        if geometry_type != "Polygon":
            raise RuntimeError(f"Geometri {raw_name} bukan Polygon: {geometry_type}")

        rings = geometry.get("coordinates") or []
        if not rings or len(rings[0]) < 4:
            raise RuntimeError(f"Ring luar tidak valid untuk district {raw_name}.")

        exterior = [(float(point[0]), float(point[1])) for point in rings[0]]
        for lon, lat in exterior:
            all_x.append(lon)
            all_y.append(lat)

        boundaries[name] = {
            "raw_name": raw_name,
            "province": properties.get("PR_NAME"),
            "state_code": properties.get("STATE_CODE"),
            "exterior": exterior,
        }

    bbox = [min(all_x), min(all_y), max(all_x), max(all_y)]
    if not (79.0 <= bbox[0] <= 81.0 and 25.0 <= bbox[1] <= 28.0):
        raise RuntimeError(f"Bbox GeoJSON tidak berada di Nepal: {bbox}")
    if not (87.0 <= bbox[2] <= 89.0 and 29.0 <= bbox[3] <= 32.0):
        raise RuntimeError(f"Bbox GeoJSON tidak berada di Nepal: {bbox}")

    crs_name = ((payload.get("crs") or {}).get("properties") or {}).get("name")

    return boundaries, {
        "path": str(GEOJSON_PATH),
        "source_url": GEOJSON_URL,
        "license": GEOJSON_LICENSE,
        "attribution": GEOJSON_ATTRIBUTION,
        "sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "bytes": len(raw_bytes),
        "crs": crs_name,
        "geometry_types": sorted(geometry_types),
        "feature_count": len(boundaries),
        "bbox": bbox,
    }


def load_counts():
    if not DISTRICT_CSV.exists():
        raise RuntimeError(
            f"File analitik belum ada: {DISTRICT_CSV}. Jalankan scripts/13_run_analytics.sh."
        )

    counts = {}
    with DISTRICT_CSV.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            name = normalize_district(row["district"])
            if name in counts:
                raise RuntimeError(f"District duplikat pada CSV: {name}")

            landslide = int(row["landslide"])
            flood = int(row["flood"])
            total = int(row["total"])
            if min(landslide, flood, total) < 0:
                raise RuntimeError(f"Nilai negatif untuk district {name}.")
            if landslide + flood != total:
                raise RuntimeError(f"Total tidak konsisten untuk district {name}.")

            counts[name] = {
                "district": name,
                "landslide": landslide,
                "flood": flood,
                "total": total,
            }

    if len(counts) != EXPECTED_DISTRICTS:
        raise RuntimeError(
            f"Jumlah district pada CSV {len(counts)}, bukan {EXPECTED_DISTRICTS}."
        )
    if any(row["total"] <= 0 for row in counts.values()):
        raise RuntimeError("Ada district tanpa event positif pada CSV.")

    return counts


def join_data(boundaries, counts):
    boundary_names = set(boundaries)
    count_names = set(counts)
    missing = sorted(boundary_names - count_names)
    extra = sorted(count_names - boundary_names)

    if missing or extra:
        raise RuntimeError(
            f"Join district gagal; fitur tanpa data={missing}; data tanpa fitur={extra}"
        )

    return {name: {**counts[name], **boundaries[name]} for name in sorted(counts)}


def ring_centroid(ring):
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


def draw_map(joined, value_key, title, cmap, output_path):
    polygons = [row["exterior"] for row in joined.values()]
    values = [row[value_key] for row in joined.values()]
    vmin = min(values)
    vmax = max(values)

    fig, ax = plt.subplots(figsize=(8.4, 5.6))
    collection = PolyCollection(
        polygons,
        array=values,
        cmap=cmap,
        edgecolors="#ffffff",
        linewidths=0.45,
    )
    collection.set_norm(Normalize(vmin=vmin, vmax=vmax))
    ax.add_collection(collection)
    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_title(title, fontsize=13, pad=12)

    colorbar = fig.colorbar(
        ScalarMappable(norm=collection.norm, cmap=collection.cmap),
        ax=ax,
        fraction=0.035,
        pad=0.02,
    )
    colorbar.set_label("Jumlah event unik", fontsize=9)
    colorbar.ax.tick_params(labelsize=8)

    top_rows = sorted(joined.values(), key=lambda row: row[value_key], reverse=True)[:3]
    for row in top_rows:
        x, y = ring_centroid(row["exterior"])
        ax.text(
            x,
            y,
            f"{row['district'].title()}\n{row[value_key]}",
            ha="center",
            va="center",
            fontsize=6.8,
            color="#1f1f1f",
            bbox={"facecolor": "white", "alpha": 0.78, "edgecolor": "none", "pad": 1.1},
        )

    fig.text(
        0.01,
        0.01,
        "Sumber event: Nepal Landslide and Flood Historical Data. "
        "Batas district: Open Knowledge Nepal, LocalBoundaries (CC BY 4.0). "
        "Peta deskriptif, bukan peta risiko.",
        fontsize=6.5,
        color="#555555",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    fig.savefig(output_path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_type_map(joined, output_path):
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.6))
    panels = [
        ("landslide", "Landslide", "Blues"),
        ("flood", "Flood", "Reds"),
    ]

    for ax, (value_key, label, cmap) in zip(axes, panels):
        polygons = [row["exterior"] for row in joined.values()]
        values = [row[value_key] for row in joined.values()]
        vmin = min(values)
        vmax = max(values)

        collection = PolyCollection(
            polygons,
            array=values,
            cmap=cmap,
            edgecolors="#ffffff",
            linewidths=0.45,
        )
        collection.set_norm(Normalize(vmin=vmin, vmax=vmax))
        ax.add_collection(collection)
        ax.autoscale_view()
        ax.set_aspect("equal")
        ax.set_axis_off()
        ax.set_title(f"Event {label} per District", fontsize=12, pad=10)

        colorbar = fig.colorbar(
            ScalarMappable(norm=collection.norm, cmap=collection.cmap),
            ax=ax,
            fraction=0.035,
            pad=0.02,
        )
        colorbar.set_label("Jumlah event unik", fontsize=8)
        colorbar.ax.tick_params(labelsize=7)

    fig.suptitle("Landslide dan Flood: komposisi berbeda antar district", fontsize=13)
    fig.text(
        0.01,
        0.01,
        "Sumber event: Nepal Landslide and Flood Historical Data. "
        "Batas district: Open Knowledge Nepal, LocalBoundaries (CC BY 4.0). "
        "Peta deskriptif, bukan peta risiko.",
        fontsize=6.5,
        color="#555555",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 0.95))
    fig.savefig(output_path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main():
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    VALIDATION_PATH.parent.mkdir(parents=True, exist_ok=True)

    boundaries, boundary_meta = load_boundaries()
    counts = load_counts()
    joined = join_data(boundaries, counts)

    total_map = FIGURES_DIR / "district_event_map.png"
    type_map = FIGURES_DIR / "district_event_map_by_type.png"

    draw_map(
        joined,
        "total",
        "Di mana event terbanyak? Sebaran event unik per district, 2011-2019",
        "YlOrRd",
        total_map,
    )
    draw_type_map(joined, type_map)

    validation = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "geojson": boundary_meta,
        "analytics": {
            "path": str(DISTRICT_CSV),
            "district_count": len(counts),
            "sum_landslide": sum(row["landslide"] for row in counts.values()),
            "sum_flood": sum(row["flood"] for row in counts.values()),
            "sum_total": sum(row["total"] for row in counts.values()),
        },
        "join": {
            "matched": len(joined),
            "missing_from_geojson": [],
            "extra_in_geojson": [],
            "aliases": ALIASES,
        },
        "outputs": [str(total_map), str(type_map)],
    }
    VALIDATION_PATH.write_text(
        json.dumps(validation, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(f"wrote={total_map}")
    print(f"wrote={type_map}")
    print(f"wrote={VALIDATION_PATH}")
    print(json.dumps(validation, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
