from __future__ import annotations

import pandas as pd

from src.indicators import add_indicators


def test_add_indicators_creates_required_columns() -> None:
    df = pd.DataFrame(
        {
            "datetime": pd.date_range("2026-01-01", periods=80, freq="D", tz="UTC"),
            "open": range(80),
            "high": [value + 1 for value in range(80)],
            "low": [value - 1 for value in range(80)],
            "close": range(80),
            "volume": [1000] * 80,
        }
    )
    result = add_indicators(df)
    for column in ("ma_20", "ma_50", "atr_14", "daily_returns", "rolling_volatility", "relative_volume"):
        assert column in result.columns
    assert result["atr_14"].dropna().iloc[-1] > 0
