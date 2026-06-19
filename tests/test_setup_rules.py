from __future__ import annotations

import pandas as pd

from src.indicators import add_indicators
from src.setup_rules import evaluate_setup


def _frame() -> pd.DataFrame:
    rows = 90
    close = [100 + idx * 0.4 for idx in range(rows)]
    return add_indicators(
        pd.DataFrame(
            {
                "datetime": pd.date_range("2026-01-01", periods=rows, freq="D", tz="UTC"),
                "open": [value - 0.2 for value in close],
                "high": [value + 1 for value in close],
                "low": [value - 1 for value in close],
                "close": close,
                "volume": [1_000_000] * rows,
            }
        )
    )


def test_evaluate_setup_returns_final_decision() -> None:
    df = _frame()
    result = evaluate_setup(
        chapter={"chapter_number": 1},
        daily=df,
        hourly=df,
        fifteen=df,
        trendline={"status": "Holding"},
        forecast_summary={"forecast_direction": "Bullish", "channel_width": "Moderate"},
        settings={"rules": {"min_reward_risk": 1.0}},
    )
    assert result["final_decision"] in {"Long candidate", "Short candidate", "Watchlist", "No trade"}
    assert "long_case" in result
