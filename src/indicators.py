from __future__ import annotations

import numpy as np
import pandas as pd


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    result["ma_20"] = result["close"].rolling(20, min_periods=5).mean()
    result["ma_50"] = result["close"].rolling(50, min_periods=10).mean()
    previous_close = result["close"].shift(1)
    true_range = pd.concat(
        [
            result["high"] - result["low"],
            (result["high"] - previous_close).abs(),
            (result["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    result["atr_14"] = true_range.rolling(14, min_periods=5).mean()
    result["daily_returns"] = result["close"].pct_change()
    result["rolling_volatility"] = result["daily_returns"].rolling(20, min_periods=5).std()
    result["volume_average"] = result["volume"].rolling(20, min_periods=5).mean()
    result["relative_volume"] = result["volume"] / result["volume_average"].replace(0, np.nan)
    result["prior_swing_high"] = result["high"].rolling(20, min_periods=5).max().shift(1)
    result["prior_swing_low"] = result["low"].rolling(20, min_periods=5).min().shift(1)
    return result


def support_resistance(df: pd.DataFrame, lookback: int = 60) -> dict[str, float]:
    window = df.tail(min(lookback, len(df)))
    close = float(df["close"].iloc[-1])
    supports = window.loc[window["low"] < close, "low"]
    resistances = window.loc[window["high"] > close, "high"]
    return {
        "support": float(supports.quantile(0.25)) if not supports.empty else float(window["low"].min()),
        "resistance": float(resistances.quantile(0.75)) if not resistances.empty else float(window["high"].max()),
    }
