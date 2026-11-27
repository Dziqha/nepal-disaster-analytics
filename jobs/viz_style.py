"""Gaya visual bersama untuk figure Nepal disaster analytics.

Modul ini menyatukan palet, label bulan, dan helper anotasi agar figure
mengikuti prinsip Cleveland & McGill (encoding yang akurat) dan storytelling
(satu pesan per tampilan, pembanding eksplisit, anotasi langsung).
"""

from datetime import datetime, timezone
from pathlib import Path

LANDSLIDE_COLOR = "#2f6f9f"
FLOOD_COLOR = "#c0504d"
TIE_COLOR = "#7f7f7f"
BASELINE_COLOR = "#5a5a5a"
ACCENT_COLOR = "#d98c00"
PARTIAL_FILL = "#f1f1f1"
NEUTRAL_BAR = "#9aa7b4"

MONTHS = list(range(1, 13))
MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
MONTH_FULL = [
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
]
YEARS = list(range(2011, 2020))
PARTIAL_YEARS = (2011, 2019)

SOURCE_NOTE = (
    "Sumber event: Nepal Landslide and Flood Historical Data. "
    "Batas: Open Knowledge Nepal, LocalBoundaries (CC BY 4.0)."
)


def style_axis(ax, grid_axis="y", alpha=0.22):
    """Grid tipis di belakang data agar posisi/panjang tetap mudah dibaca."""
    ax.grid(axis=grid_axis, alpha=alpha)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def add_source_note(fig, note="", y=0.01):
    """Footer sumber + disclaimer. Satu tempat untuk seluruh figure."""
    text = SOURCE_NOTE
    if note:
        text = f"{text} {note}"
    fig.text(0.01, y, text, fontsize=6.8, color="#555555")


def save_figure(fig, path, dpi=200, tight=True):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=dpi, bbox_inches="tight", facecolor="white")
    import matplotlib.pyplot as plt

    plt.close(fig)
    print(f"wrote={path}")


def add_baseline(ax, value, label, color=BASELINE_COLOR, y_text=None):
    """Garis pembanding horizontal (mis. rata-rata tahun lengkap)."""
    line = ax.axhline(value, color=color, linestyle="--", linewidth=1.1, label=label)
    if y_text is not None:
        ax.text(
            ax.get_xlim()[1],
            value,
            f" {label}",
            color=color,
            fontsize=7.5,
            va="bottom",
            ha="right",
        )
    return line


def annotate_point(ax, x, y, text, offset=(8, 6), color="#222222", fontsize=7.5, ha="left"):
    """Anotasi langsung pada titik data (bukan legenda terpisah)."""
    return ax.annotate(
        text,
        (x, y),
        xytext=offset,
        textcoords="offset points",
        ha=ha,
        fontsize=fontsize,
        color=color,
        bbox={"facecolor": "white", "alpha": 0.78, "edgecolor": "none", "pad": 0.8},
    )


def utc_now():
    return datetime.now(timezone.utc).isoformat()