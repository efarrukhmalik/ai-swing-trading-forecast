from __future__ import annotations

from pathlib import Path
from typing import Any

import os

os.environ.setdefault("MPLCONFIGDIR", str(Path("outputs") / "matplotlib-cache"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Rectangle

from .trendlines import analyze_trendline
from .utils import safe_symbol


def _plot_candles(ax: Any, df: pd.DataFrame) -> None:
    x_values = list(range(len(df)))
    width = 0.65
    for x_value, row in zip(x_values, df.itertuples(index=False)):
        open_price = float(row.open)
        high_price = float(row.high)
        low_price = float(row.low)
        close_price = float(row.close)
        rising = close_price >= open_price
        color = "#15803d" if rising else "#b91c1c"
        ax.vlines(x_value, low_price, high_price, color=color, linewidth=0.9, alpha=0.95)
        body_bottom = min(open_price, close_price)
        body_height = max(abs(close_price - open_price), max(high_price - low_price, 0.01) * 0.02)
        ax.add_patch(
            Rectangle(
                (x_value - width / 2, body_bottom),
                width,
                body_height,
                facecolor=color,
                edgecolor=color,
                linewidth=0.7,
                alpha=0.88,
            )
        )
    ax.set_xlim(-1, len(df))
    _set_compressed_time_labels(ax, df)


def _set_compressed_time_labels(ax: Any, df: pd.DataFrame) -> None:
    count = len(df)
    if count == 0:
        return
    step = max(1, count // 7)
    ticks = list(range(0, count, step))
    if ticks[-1] != count - 1:
        ticks.append(count - 1)
    times = pd.to_datetime(df["datetime"], utc=True).dt.tz_convert("America/New_York")
    intraday = count > 1 and times.dt.date.nunique() <= max(2, count // 10)
    labels = [
        times.iloc[index].strftime("%m-%d\n%H:%M") if intraday else times.iloc[index].strftime("%m-%d")
        for index in ticks
    ]
    ax.set_xticks(ticks)
    ax.set_xticklabels(labels)


def _line_points(df: pd.DataFrame, line: dict[str, float]) -> tuple[list[int], list[float]]:
    start_index = max(0, min(int(line["start_index"]), len(df) - 1))
    end_index = max(0, min(int(line["end_index"]), len(df) - 1))
    return [start_index, end_index], [
        float(line["start_value"]),
        float(line["end_value"]),
    ]


def _plot_parallel_channel(ax: Any, df: pd.DataFrame, trendline: dict[str, Any]) -> None:
    channel = trendline.get("channel") or {}
    upper = channel.get("upper")
    lower = channel.get("lower")
    if not upper or not lower:
        return
    upper_x, upper_values = _line_points(df, upper)
    lower_x, lower_values = _line_points(df, lower)
    slope = trendline.get("slope") or 0
    color = "#16a34a" if slope >= 0 else "#dc2626"
    ax.plot(upper_x, upper_values, color=color, linewidth=1.4, linestyle="-", label="Parallel trend channel")
    ax.plot(lower_x, lower_values, color=color, linewidth=1.4, linestyle="-")
    ax.fill_between(upper_x, lower_values, upper_values, color=color, alpha=0.06)


def _plot_price(ax: Any, df: pd.DataFrame, label: str, trendline: dict[str, Any]) -> None:
    _plot_candles(ax, df)
    if "ma_20" in df:
        ax.plot(range(len(df)), df["ma_20"], color="#2563eb", linewidth=1.2, label="20 MA")
    if "ma_50" in df:
        ax.plot(range(len(df)), df["ma_50"], color="#d97706", linewidth=1.2, label="50 MA")
    _plot_parallel_channel(ax, df, trendline)
    ax.grid(True, color="#e5e7eb", linewidth=0.8)
    ax.legend(loc="best", fontsize=8)


def _trade_plans(setup: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    decision = setup.get("final_decision")
    if decision not in {"Long candidate", "Short candidate"}:
        return []
    plans: list[tuple[str, dict[str, Any]]] = []
    case_key = "long_case" if decision == "Long candidate" else "short_case"
    case = setup[case_key]
    side = "Long" if decision == "Long candidate" else "Short"
    plans.append(
        (
            f"{side.lower()}_case_15m",
            {
                "name": f"{side} Case",
                "side": side,
                "entry_trigger": case["entry_trigger"],
                "stop": case["stop"],
                "target_1": case["target"],
                "target_2": case["target_2"],
                "logic": case["journal_note"],
            },
        )
    )
    systems = setup.get("systems", {})
    for key, chart_key in (("ai_pullback_system", "ai_pullback_15m"), ("ai_breakout_system", "ai_breakout_15m")):
        system = systems.get(key)
        if system and system.get("status") == "Qualified" and system.get("side") in {"Long", "Short"}:
            plans.append((chart_key, system))
    return plans


def _plot_trade_levels(ax: Any, df: pd.DataFrame, plan: dict[str, Any]) -> None:
    levels = [
        ("Entry", plan["entry_trigger"], "#2563eb", "-"),
        ("Stop", plan["stop"], "#b91c1c", "--"),
        ("Target 1", plan["target_1"], "#15803d", "--"),
        ("Target 2", plan["target_2"], "#047857", ":"),
    ]
    last_x = len(df) - 1
    for label, value, color, linestyle in levels:
        ax.axhline(float(value), color=color, linestyle=linestyle, linewidth=1.8, label=f"{label} {float(value):.2f}")
        ax.text(
            last_x,
            float(value),
            f" {label} {float(value):.2f}",
            color=color,
            fontsize=8,
            va="center",
            ha="left",
            bbox={"facecolor": "white", "edgecolor": color, "alpha": 0.8, "pad": 2},
        )


def _set_price_window(ax: Any, df: pd.DataFrame, padding_pct: float = 0.02) -> None:
    high = float(df["high"].max())
    low = float(df["low"].min())
    if high <= low:
        pad = max(abs(high) * padding_pct, 0.01)
    else:
        pad = (high - low) * padding_pct
    ax.set_ylim(low - pad, high + pad)


def _finish(fig: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=180, facecolor="white")
    plt.close(fig)


def make_charts(
    chapter: dict[str, Any],
    frames: dict[str, pd.DataFrame],
    forecast_summary: dict[str, Any],
    setup: dict[str, Any],
    output_dir: Path,
) -> dict[str, str]:
    chapter_num = int(chapter["chapter_number"])
    symbol = safe_symbol(str(chapter["symbol"]))
    chart_prefix = str(chapter.get("chart_prefix") or f"chapter_{chapter_num:02d}_{symbol}")
    paths: dict[str, str] = {}
    for chart_type, timeframe in (("daily", "daily"), ("hourly_forecast", "hourly"), ("entry_15m", "fifteen_minute")):
        df = frames[timeframe].tail(120 if timeframe != "daily" else 180)
        fig, ax = plt.subplots(figsize=(10, 5.6))
        chart_trendline = analyze_trendline(df)
        _plot_price(ax, df, timeframe.replace("_", " ").title(), chart_trendline)
        if chart_type == "hourly_forecast":
            horizon = len(forecast_summary["median_path"])
            future_x = list(range(len(df), len(df) + horizon))
            ax.plot(future_x, forecast_summary["median_path"], color="#059669", linewidth=2.0, label="Forecast median")
            ax.fill_between(
                future_x,
                forecast_summary["lower_channel"],
                forecast_summary["upper_channel"],
                color="#a7f3d0",
                alpha=0.35,
                label="Forecast channel",
            )
        if chart_type in {"daily", "entry_15m"}:
            ax.axhline(setup["levels"]["support"], color="#16a34a", linestyle="--", linewidth=1.0, label="Support")
            ax.axhline(setup["levels"]["resistance"], color="#dc2626", linestyle="--", linewidth=1.0, label="Resistance")
            ax.axhline(setup["long_case"]["stop"], color="#991b1b", linestyle=":", linewidth=1.0, label="Long stop")
            ax.axhline(setup["long_case"]["target"], color="#15803d", linestyle=":", linewidth=1.0, label="Long target")
        _set_price_window(ax, df)
        title_prefix = (
            str(chapter["chapter_title"])
            if chapter.get("custom_report")
            else f"Chapter {chapter_num}: {chapter['chapter_title']}"
        )
        ax.set_title(f"{title_prefix} - {chart_type.replace('_', ' ').title()}")
        ax.set_ylabel("Price")
        ax.legend(loc="best", fontsize=8)
        path = output_dir / f"{chart_prefix}_{chart_type}.png"
        _finish(fig, path)
        paths[chart_type] = str(path)
    active_trade_paths: set[Path] = set()
    for chart_key, plan in _trade_plans(setup):
        trade_path = output_dir / f"{chart_prefix}_{chart_key}.png"
        active_trade_paths.add(trade_path)
        df = frames["fifteen_minute"].tail(120)
        fig, ax = plt.subplots(figsize=(10, 5.6))
        chart_trendline = analyze_trendline(df)
        _plot_price(ax, df, "15-Minute Trade Setup", chart_trendline)
        _plot_trade_levels(ax, df, plan)
        _set_price_window(ax, df)
        title_prefix = (
            str(chapter["chapter_title"])
            if chapter.get("custom_report")
            else f"Chapter {chapter_num}: {chapter['chapter_title']}"
        )
        ax.set_title(f"{title_prefix} - {plan['side']} Trade Setup")
        ax.set_ylabel("Price")
        ax.legend(loc="best", fontsize=8)
        _finish(fig, trade_path)
        paths[chart_key] = str(trade_path)
    for stale_path in output_dir.glob(f"{chart_prefix}_*_15m.png"):
        if stale_path.name.endswith(("entry_15m.png",)) or stale_path in active_trade_paths:
            continue
        stale_path.unlink()
    return paths
