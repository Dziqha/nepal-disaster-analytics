"""Forecast ilustratif jumlah event bulanan dengan Holt-Winters.

Model utama: ExponentialSmoothing (trend aditif + musiman aditif).
Baseline: seasonal naive (nilai bulan yang sama tahun sebelumnya).
Pemilihan model memakai backtest, bukan asumsi bahwa Holt-Winters selalu
lebih baik. Hasil forecast 2020 adalah ilustrasi, bukan prakiraan operasional.
"""

import json
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from statsmodels.tools.sm_exceptions import ConvergenceWarning
from statsmodels.tsa.holtwinters import ExponentialSmoothing

import viz_style as vs

ANALYTICS_DIR = Path("/workspace/output/analytics")
FIGURES_DIR = Path("/workspace/output/figures")
INPUT_CSV = ANALYTICS_DIR / "events_by_year_month.csv"
OUTPUT_CSV = ANALYTICS_DIR / "forecast_monthly.csv"
METRICS_PATH = ANALYTICS_DIR / "forecast_metrics.json"
VALIDATION_PATH = ANALYTICS_DIR / "forecast_validation.json"
FIGURE_PATH = FIGURES_DIR / "forecast_monthly.png"

SERIES_START = "2011-05"
SERIES_END = "2019-12"
TRAIN_START = "2012-01"
TRAIN_END = "2019-11"
FORECAST_YEAR = 2020
SEASON = 12
Z80 = 1.2816
Z95 = 1.9600

SPLITS = [
    {
        "name": "2018_holdout",
        "train_start": "2012-01",
        "train_end": "2017-12",
        "test_start": "2018-01",
        "test_end": "2018-12",
    },
    {
        "name": "2019_holdout",
        "train_start": "2012-01",
        "train_end": "2018-12",
        "test_start": "2019-01",
        "test_end": "2019-11",
    },
]

HW_CONFIGS = {
    "hw_add_nodamp": {"damped_trend": False},
    "hw_add_damp": {"damped_trend": True},
}


def period(value):
    return pd.Period(value, freq="M")


def load_series():
    if not INPUT_CSV.exists():
        raise RuntimeError(
            f"{INPUT_CSV} belum ada. Jalankan scripts/13_run_analytics.sh terlebih dahulu."
        )
    data = pd.read_csv(INPUT_CSV)
    grid = pd.period_range(SERIES_START, SERIES_END, freq="M")
    series = pd.Series(0.0, index=grid, dtype=float)
    for row in data.itertuples():
        current = period(f"{int(row.year)}-{int(row.month):02d}")
        if current in series.index:
            series.loc[current] = float(row.total)
    return series


def to_datetime(series):
    index = pd.date_range(
        start=series.index[0].start_time, periods=len(series), freq="MS"
    )
    return pd.Series(series.values.astype(float), index=index)


def slice_series(series, start, end):
    mask = (series.index >= period(start)) & (series.index <= period(end))
    return series.loc[mask]


def seasonal_naive(train, steps):
    values = train.values
    if len(values) < SEASON:
        raise RuntimeError("Data latih kurang dari satu siklus musiman.")
    return np.array([values[-SEASON + (i % SEASON)] for i in range(steps)], dtype=float)


def fit_holt_winters(train, damped):
    data = to_datetime(train)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        model = ExponentialSmoothing(
            data,
            trend="add",
            seasonal="add",
            seasonal_periods=SEASON,
            damped_trend=damped,
            initialization_method="estimated",
        )
        fitted = model.fit(optimized=True)
    return fitted


def metric_block(actual, predicted, train_values):
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    error = actual - predicted
    mae = float(np.mean(np.abs(error)))
    rmse = float(np.sqrt(np.mean(error**2)))
    naive_scale = float(
        np.mean(np.abs(train_values[SEASON:] - train_values[:-SEASON]))
    )
    mase = float(mae / naive_scale) if naive_scale > 0 else float("nan")
    smape = float(
        np.mean(2.0 * np.abs(error) / (np.abs(actual) + np.abs(predicted) + 1e-9))
        * 100.0
    )
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "mase": round(mase, 4),
        "smape_pct": round(smape, 4),
        "n_test": int(len(actual)),
    }


def run_backtests(series):
    results = []
    for split in SPLITS:
        train = slice_series(series, split["train_start"], split["train_end"])
        test = slice_series(series, split["test_start"], split["test_end"])

        models = {
            "seasonal_naive": metric_block(
                test.values, seasonal_naive(train, len(test)), train.values
            )
        }

        for name, config in HW_CONFIGS.items():
            try:
                fitted = fit_holt_winters(train, config["damped_trend"])
                prediction = fitted.forecast(len(test))
                models[name] = metric_block(test.values, prediction.values, train.values)
            except Exception as exc:  # noqa: BLE001 - laporkan kegagalan model, jangan hentikan job
                models[name] = {"error": f"{type(exc).__name__}: {exc}"}

        valid = {
            name: values
            for name, values in models.items()
            if "mae" in values
        }
        best = min(valid, key=lambda name: valid[name]["mae"]) if valid else None
        results.append(
            {
                "name": split["name"],
                "train": f"{split['train_start']} s.d. {split['train_end']}",
                "test": f"{split['test_start']} s.d. {split['test_end']}",
                "models": models,
                "best_model": best,
            }
        )
    return results


def select_model(backtests):
    all_models = set()
    for split in backtests:
        all_models.update(
            name for name, values in split["models"].items() if "mae" in values
        )
    scores = {}
    for name in all_models:
        values = [
            split["models"][name]["mae"]
            for split in backtests
            if name in split["models"] and "mae" in split["models"][name]
        ]
        if len(values) == len(backtests):
            scores[name] = float(np.mean(values))
    if not scores:
        raise RuntimeError("Tidak ada model yang berhasil di-backtest.")
    selected = min(scores, key=scores.get)
    return selected, scores


def final_forecast(series, selected):
    train = slice_series(series, TRAIN_START, TRAIN_END)
    if selected == "seasonal_naive":
        values = np.array(
            [train.values[-SEASON + (i % SEASON)] for i in range(SEASON)], dtype=float
        )
        residual_std = float(
            np.std(train.values[SEASON:] - train.values[:-SEASON], ddof=1)
        )
        fitted_values = pd.Series(index=train.index, dtype=float)
        config = {"model": "seasonal_naive"}
    else:
        config = {"model": selected, **HW_CONFIGS[selected]}
        fitted = fit_holt_winters(train, config["damped_trend"])
        values = fitted.forecast(SEASON).values.astype(float)
        residual_std = float(
            np.std(train.values - np.asarray(fitted.fittedvalues), ddof=1)
        )
        fitted_dt = pd.Series(
            np.asarray(fitted.fittedvalues, dtype=float),
            index=pd.date_range(
                start=train.index[0].start_time, periods=len(train), freq="MS"
            ),
        )
        fitted_values = pd.Series(
            fitted_dt.values,
            index=pd.period_range(TRAIN_START, TRAIN_END, freq="M"),
        )

    values = np.clip(values, 0, None)
    forecast_index = pd.period_range(
        f"{FORECAST_YEAR}-01", f"{FORECAST_YEAR}-12", freq="M"
    )
    forecast = pd.DataFrame(
        {
            "period": forecast_index.astype(str),
            "year": forecast_index.year,
            "month": forecast_index.month,
            "forecast": np.round(values, 3),
            "lower_80": np.round(np.clip(values - Z80 * residual_std, 0, None), 3),
            "upper_80": np.round(values + Z80 * residual_std, 3),
            "lower_95": np.round(np.clip(values - Z95 * residual_std, 0, None), 3),
            "upper_95": np.round(values + Z95 * residual_std, 3),
        }
    )
    return forecast, fitted_values, residual_std, config


def build_output(series, final, fitted_values):
    rows = []
    for current, value in series.items():
        is_partial = (current.year == 2011) or (str(current) == "2019-12")
        rows.append(
            {
                "period": str(current),
                "year": current.year,
                "month": current.month,
                "actual": float(value),
                "fitted": (
                    float(fitted_values.loc[current])
                    if current in fitted_values.index
                    else np.nan
                ),
                "forecast": np.nan,
                "lower_80": np.nan,
                "upper_80": np.nan,
                "lower_95": np.nan,
                "upper_95": np.nan,
                "is_partial": bool(is_partial),
                "is_forecast": False,
            }
        )
    for row in final.itertuples():
        rows.append(
            {
                "period": row.period,
                "year": int(row.year),
                "month": int(row.month),
                "actual": np.nan,
                "fitted": np.nan,
                "forecast": float(row.forecast),
                "lower_80": float(row.lower_80),
                "upper_80": float(row.upper_80),
                "lower_95": float(row.lower_95),
                "upper_95": float(row.upper_95),
                "is_partial": False,
                "is_forecast": True,
            }
        )
    return pd.DataFrame(rows)


def draw_figure(series, final, fitted_values, backtests, selected, residual_std):
    all_index = pd.period_range(
        SERIES_START, f"{FORECAST_YEAR}-12", freq="M"
    )
    x = np.array([p.start_time for p in all_index])
    actual = series.reindex(all_index)
    fitted = fitted_values.reindex(all_index)
    forecast_values = final.set_index("period")["forecast"]
    forecast_map = {
        period(row.period): (
            float(row.forecast),
            float(row.lower_80),
            float(row.upper_80),
            float(row.lower_95),
            float(row.upper_95),
        )
        for row in final.itertuples()
    }
    forecast_series = pd.Series(
        [forecast_map.get(p, (np.nan,) * 5)[0] for p in all_index], index=all_index
    )
    lower_80 = pd.Series(
        [forecast_map.get(p, (np.nan,) * 5)[1] for p in all_index], index=all_index
    )
    upper_80 = pd.Series(
        [forecast_map.get(p, (np.nan,) * 5)[2] for p in all_index], index=all_index
    )
    lower_95 = pd.Series(
        [forecast_map.get(p, (np.nan,) * 5)[3] for p in all_index], index=all_index
    )
    upper_95 = pd.Series(
        [forecast_map.get(p, (np.nan,) * 5)[4] for p in all_index], index=all_index
    )

    fig, (ax_series, ax_error) = plt.subplots(
        2, 1, figsize=(12.4, 8.4), gridspec_kw={"height_ratios": [2.1, 1]}
    )

    # Arsir periode parsial.
    for label, start, end in [
        ("2011 parsial", "2011-05", "2011-12"),
        ("Des 2019 parsial", "2019-12", "2019-12"),
    ]:
        mask = (all_index >= period(start)) & (all_index <= period(end))
        if mask.any():
            ax_series.axvspan(
                x[mask][0],
                x[mask][-1] + pd.Timedelta(days=20),
                color=vs.PARTIAL_FILL,
                zorder=0,
            )

    ax_series.plot(x, actual.values, color=vs.LANDSLIDE_COLOR, linewidth=1.6, label="Aktual")
    ax_series.plot(
        x,
        fitted.values,
        color=vs.BASELINE_COLOR,
        linestyle="--",
        linewidth=1.1,
        label="Fitted (in-sample)",
    )
    ax_series.fill_between(
        x, lower_95.values, upper_95.values, color=vs.FLOOD_COLOR, alpha=0.12, label="Interval 95%"
    )
    ax_series.fill_between(
        x, lower_80.values, upper_80.values, color=vs.FLOOD_COLOR, alpha=0.22, label="Interval 80%"
    )
    ax_series.plot(
        x,
        forecast_series.values,
        color=vs.FLOOD_COLOR,
        linewidth=1.8,
        label=f"Forecast {FORECAST_YEAR}",
    )
    ax_series.axvline(
        pd.Timestamp(f"{FORECAST_YEAR}-01-01"),
        color="#999999",
        linestyle=":",
        linewidth=1,
    )
    ax_series.set_ylabel("Jumlah event unik per bulan")
    ax_series.set_ylim(0, 290)
    ax_series.set_title(
        f"Forecast ilustratif {FORECAST_YEAR}: pola musiman berlanjut, "
        f"model terpilih = {selected}",
        fontsize=12,
    )
    ax_series.legend(fontsize=8, ncol=3, loc="upper left")
    vs.style_axis(ax_series)
    ax_series.annotate(
        f"2015: {int(series.loc[period('2015-01'):period('2015-12')].sum())}",
        (pd.Timestamp("2015-07-01"), float(series.loc[period("2015-07")])),
        xytext=(0, 26),
        textcoords="offset points",
        fontsize=7.5,
        ha="center",
        color="#444444",
    )
    ax_series.annotate(
        f"2019: {int(series.loc[period('2019-01'):period('2019-12')].sum())}",
        (pd.Timestamp("2019-07-01"), float(series.loc[period("2019-07")])),
        xytext=(9, 10),
        textcoords="offset points",
        fontsize=7.8,
        ha="left",
        bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "none", "pad": 0.8},
    )

    # Panel error backtest.
    model_names = sorted(
        {
            name
            for split in backtests
            for name, values in split["models"].items()
            if "mae" in values
        }
    )
    split_names = [split["name"] for split in backtests]
    width = 0.8 / max(len(model_names), 1)
    positions = np.arange(len(split_names))
    for offset, model_name in enumerate(model_names):
        values = [
            split["models"].get(model_name, {}).get("mae", np.nan)
            for split in backtests
        ]
        bars = ax_error.bar(
            positions + offset * width, values, width=width, label=model_name
        )
        for bar, value in zip(bars, values):
            if np.isfinite(value):
                ax_error.text(
                    bar.get_x() + bar.get_width() / 2,
                    value + 1.0,
                    f"{value:.1f}",
                    ha="center",
                    va="bottom",
                    fontsize=6.8,
                )
    ax_error.set_xticks(positions + width * (len(model_names) - 1) / 2, split_names)
    ax_error.set_ylabel("MAE backtest")
    max_mae = max(
        values["mae"]
        for split in backtests
        for values in split["models"].values()
        if "mae" in values
    )
    ax_error.set_ylim(0, max_mae * 1.2)
    ax_error.set_title("Error backtest: model dipilih dari MAE terendah", fontsize=10)
    ax_error.legend(fontsize=7.5, ncol=3)
    vs.style_axis(ax_error)

    fig.suptitle(
        "Perkiraan ilustratif, bukan prakiraan operasional: "
        f"residual std = {residual_std:.1f} event",
        fontsize=11,
    )
    vs.add_source_note(
        fig,
        "Data positif hanya tersedia 2011-05 s.d. 2019-12; 2011 dan Des 2019 parsial.",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 0.95))
    vs.save_figure(fig, FIGURE_PATH, dpi=180)


def main():
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    series = load_series()
    backtests = run_backtests(series)
    selected, scores = select_model(backtests)
    final, fitted_values, residual_std, config = final_forecast(series, selected)

    output = build_output(series, final, fitted_values)
    output.to_csv(OUTPUT_CSV, index=False)
    print(f"wrote={OUTPUT_CSV}")

    forecast_total = float(final["forecast"].sum())
    forecast_peak = final.sort_values("forecast", ascending=False).iloc[0]
    metrics = {
        "generated_at": vs.utc_now(),
        "method": "Holt-Winters ExponentialSmoothing (statsmodels)",
        "series": "jumlah event unik per bulan dari curated_events",
        "train": {"start": TRAIN_START, "end": TRAIN_END, "months": len(slice_series(series, TRAIN_START, TRAIN_END))},
        "seasonal_periods": SEASON,
        "backtests": backtests,
        "selection": {
            "criterion": "rata-rata MAE backtest terendah",
            "mean_mae": {name: round(value, 4) for name, value in scores.items()},
            "selected_model": selected,
            "selected_config": config,
        },
        "forecast": {
            "year": FORECAST_YEAR,
            "horizon_months": SEASON,
            "total_events": round(forecast_total, 2),
            "peak_month": int(forecast_peak["month"]),
            "peak_month_events": round(float(forecast_peak["forecast"]), 2),
            "residual_std": round(residual_std, 4),
            "label": "ilustratif",
        },
        "interpretation": (
            "Forecast memakai pola musiman dan tren historis 2012-2019. "
            "Angka 2020 adalah ilustrasi metode, bukan prakiraan operasional."
        ),
        "limitations": [
            "Hanya 95 bulan latih (2012-01 s.d. 2019-11).",
            "2011 dan Desember 2019 parsial dan tidak dipakai untuk estimasi.",
            "Tidak ada variabel cuaca yang valid; curah hujan seluruhnya nol.",
            "Tidak ada klaim kausalitas atau risiko.",
        ],
    }
    METRICS_PATH.write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"wrote={METRICS_PATH}")

    validation = {
        "generated_at": vs.utc_now(),
        "checks": {
            "input_months": int(len(series)),
            "train_months": int(len(slice_series(series, TRAIN_START, TRAIN_END))),
            "forecast_rows": int(len(final)),
            "forecast_no_nan": bool(final["forecast"].notna().all()),
            "forecast_non_negative": bool((final["forecast"] >= 0).all()),
            "actual_total": int(series.sum()),
            "selected_model": selected,
            "selected_mean_mae": round(float(scores[selected]), 4),
        },
        "outputs": [str(OUTPUT_CSV), str(METRICS_PATH), str(FIGURE_PATH)],
    }
    VALIDATION_PATH.write_text(
        json.dumps(validation, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"wrote={VALIDATION_PATH}")

    draw_figure(series, final, fitted_values, backtests, selected, residual_std)
    print(json.dumps(validation, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()