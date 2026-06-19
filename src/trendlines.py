from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def _swing_points(df: pd.DataFrame, column: str, left_right: int = 3) -> pd.DataFrame:
    rows = []
    values = df[column].to_numpy()
    for idx in range(left_right, len(df) - left_right):
        window = values[idx - left_right : idx + left_right + 1]
        if column == "high" and values[idx] >= window.max():
            rows.append(idx)
        if column == "low" and values[idx] <= window.min():
            rows.append(idx)
    return df.iloc[rows].copy()


def _fit(points: pd.DataFrame, price_col: str, total_rows: int) -> dict[str, Any]:
    if len(points) < 2:
        return {"slope": None, "line_value": None, "points": []}
    tail = points.tail(3)
    x = tail.index.to_numpy(dtype=float)
    y = tail[price_col].to_numpy(dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    return {
        "slope": float(slope),
        "intercept": float(intercept),
        "line_value": float(slope * (total_rows - 1) + intercept),
        "points": [
            {"datetime": str(row.datetime), "value": float(row[price_col]), "index": int(idx)}
            for idx, row in tail.iterrows()
        ],
    }


def _parallel_channel(df: pd.DataFrame, fit: dict[str, Any], anchor: str, atr: float) -> dict[str, Any] | None:
    slope = fit.get("slope")
    intercept = fit.get("intercept")
    if slope is None or intercept is None:
        return None
    start_index = int(fit["points"][0]["index"]) if fit.get("points") else max(0, len(df) - 120)
    segment = df.iloc[start_index:].copy()
    if len(segment) < 8:
        segment = df.tail(min(len(df), 80)).copy()
        start_index = int(segment.index[0]) if len(segment) else 0
    x = segment.index.to_numpy(dtype=float)
    baseline = slope * x + intercept
    high_residual = segment["high"].to_numpy(dtype=float) - baseline
    low_residual = segment["low"].to_numpy(dtype=float) - baseline
    fallback_width = max(float(atr) * 2.0, float(df["close"].iloc[-1]) * 0.01)
    if anchor == "low":
        lower_offset = min(float(np.nanmin(low_residual)), 0.0)
        upper_offset = float(np.nanmax(high_residual))
        if upper_offset - lower_offset <= 0:
            upper_offset = lower_offset + fallback_width
    else:
        upper_offset = max(float(np.nanmax(high_residual)), 0.0)
        lower_offset = float(np.nanmin(low_residual))
        if upper_offset - lower_offset <= 0:
            lower_offset = upper_offset - fallback_width
    end_index = len(df) - 1

    def line(offset: float) -> dict[str, float]:
        return {
            "start_index": float(start_index),
            "end_index": float(end_index),
            "start_value": float(slope * start_index + intercept + offset),
            "end_value": float(slope * end_index + intercept + offset),
        }

    return {
        "lower": line(lower_offset),
        "upper": line(upper_offset),
        "width": float(upper_offset - lower_offset),
        "anchor": anchor,
    }


def analyze_trendline(df: pd.DataFrame) -> dict[str, Any]:
    working = df.reset_index(drop=True)
    close = float(working["close"].iloc[-1])
    atr = float(working["atr_14"].dropna().iloc[-1]) if "atr_14" in working and working["atr_14"].notna().any() else close * 0.02
    lows = _swing_points(working, "low")
    highs = _swing_points(working, "high")
    low_fit = _fit(lows, "low", len(working))
    high_fit = _fit(highs, "high", len(working))
    recent = working["close"].tail(min(40, len(working))).to_numpy(dtype=float)
    recent_slope = float(np.polyfit(np.arange(len(recent)), recent, 1)[0]) if len(recent) > 1 else 0.0
    anchor = "low" if recent_slope >= 0 else "high"
    selected = low_fit if anchor == "low" else high_fit
    line_value = selected["line_value"]
    slope = selected["slope"]
    if slope is None or line_value is None:
        status = "Unclear"
        kind = "unclear"
    else:
        tolerance = max(atr * 0.25, close * 0.002)
        kind = "rising support" if slope > 0 else "falling resistance" if slope < 0 else "flat"
        if abs(close - line_value) <= tolerance:
            status = "Holding"
        elif close > line_value and slope < 0:
            status = "Breaking"
        elif close > line_value and slope >= 0:
            status = "Reclaiming"
        elif close < line_value and slope < 0:
            status = "Rejecting"
        elif close < line_value and slope >= 0:
            status = "Breaking"
        else:
            status = "Unclear"
    return {
        "kind": kind,
        "status": status,
        "current_value": line_value,
        "slope": slope,
        "points": selected["points"],
        "channel": _parallel_channel(working, selected, anchor, atr),
    }
