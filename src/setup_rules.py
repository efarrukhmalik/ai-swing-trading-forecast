from __future__ import annotations

from typing import Any

import pandas as pd

from .indicators import support_resistance


def stop_target_plan(df: pd.DataFrame, side: str, levels: dict[str, float]) -> dict[str, Any]:
    close = float(df["close"].iloc[-1])
    atr = float(df["atr_14"].dropna().iloc[-1]) if df["atr_14"].notna().any() else close * 0.02
    if side == "long":
        stop = min(levels["support"], close - atr)
        target = max(levels["resistance"], close + atr * 2)
        target_2 = max(target + atr, close + atr * 3)
        trigger = max(close, float(df["prior_swing_high"].iloc[-1]) if pd.notna(df["prior_swing_high"].iloc[-1]) else close)
    else:
        stop = max(levels["resistance"], close + atr)
        target = min(levels["support"], close - atr * 2)
        target_2 = min(target - atr, close - atr * 3)
        trigger = min(close, float(df["prior_swing_low"].iloc[-1]) if pd.notna(df["prior_swing_low"].iloc[-1]) else close)
    risk = abs(trigger - stop)
    reward = abs(target - trigger)
    return {
        "entry_trigger": trigger,
        "stop": stop,
        "target": target,
        "target_2": target_2,
        "invalidation": stop,
        "reward_risk": reward / risk if risk else 0.0,
        "atr": atr,
    }


def _status(score: int, blocks: list[str]) -> str:
    if score >= 4 and not blocks:
        return "Qualified"
    if score >= 2:
        return "Watchlist"
    return "Rejected"


def _system_assessments(
    *,
    close: float,
    ma20: float,
    ma50: float,
    relvol: float,
    forecast_direction: str,
    trend_status: str,
    channel_width: str,
    long_plan: dict[str, Any],
    short_plan: dict[str, Any],
    settings: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    min_reward_risk = float(settings["rules"]["min_reward_risk"])
    wide_channel = channel_width == "Wide"
    pullback_long_confirms = [
        "daily price is above the 50-period average" if close > ma50 else "",
        "price is working from the 20-period average area" if close >= ma20 * 0.985 else "",
        "forecast supports upside" if forecast_direction in {"Bullish", "Mixed"} else "",
        "trendline is holding or reclaiming" if trend_status in {"Holding", "Reclaiming"} else "",
        "relative volume is acceptable" if relvol >= 0.7 else "",
    ]
    pullback_short_confirms = [
        "daily price is below the 50-period average" if close < ma50 else "",
        "rally is failing near the 20-period average" if close <= ma20 * 1.015 else "",
        "forecast supports downside" if forecast_direction in {"Bearish", "Mixed"} else "",
        "trendline is breaking or rejecting" if trend_status in {"Breaking", "Rejecting"} else "",
        "relative volume is acceptable" if relvol >= 0.7 else "",
    ]
    breakout_long_confirms = [
        "price is above the prior swing high trigger" if close >= long_plan["entry_trigger"] else "",
        "20-period average is above the 50-period average" if ma20 > ma50 else "",
        "forecast supports upside" if forecast_direction in {"Bullish", "Mixed"} else "",
        "trendline is not breaking" if trend_status in {"Holding", "Reclaiming"} else "",
        "relative volume confirms participation" if relvol >= 1.0 else "",
    ]
    breakout_short_confirms = [
        "price is below the prior swing low trigger" if close <= short_plan["entry_trigger"] else "",
        "20-period average is below the 50-period average" if ma20 < ma50 else "",
        "forecast supports downside" if forecast_direction in {"Bearish", "Mixed"} else "",
        "trendline is breaking or rejecting" if trend_status in {"Breaking", "Rejecting"} else "",
        "relative volume confirms participation" if relvol >= 1.0 else "",
    ]

    def build(name: str, long_confirms: list[str], short_confirms: list[str]) -> dict[str, Any]:
        long_confirms = [item for item in long_confirms if item]
        short_confirms = [item for item in short_confirms if item]
        long_blocks = []
        short_blocks = []
        if wide_channel:
            long_blocks.append("forecast channel is too wide")
            short_blocks.append("forecast channel is too wide")
        if long_plan["reward_risk"] < min_reward_risk:
            long_blocks.append("target room is not large enough")
        if short_plan["reward_risk"] < min_reward_risk:
            short_blocks.append("target room is not large enough")
        if len(long_confirms) >= len(short_confirms):
            side = "Long"
            plan = long_plan
            confirms = long_confirms
            blocks = long_blocks
        else:
            side = "Short"
            plan = short_plan
            confirms = short_confirms
            blocks = short_blocks
        status = _status(len(confirms), blocks)
        return {
            "name": name,
            "status": status,
            "side": side if status != "Rejected" else "Neutral",
            "confirms": confirms or ["system conditions are incomplete"],
            "blocks": blocks or ["none if trigger confirms"],
            "entry_trigger": plan["entry_trigger"],
            "stop": plan["stop"],
            "target_1": plan["target"],
            "target_2": plan["target_2"],
            "logic": (
                f"{name} is {status.lower()} because "
                + "; ".join(confirms or ["the required price, forecast, and structure conditions are incomplete"])
                + "."
            ),
        }

    return {
        "ai_pullback_system": build("AI Pullback System", pullback_long_confirms, pullback_short_confirms),
        "ai_breakout_system": build("AI Breakout System", breakout_long_confirms, breakout_short_confirms),
    }


def evaluate_setup(
    chapter: dict[str, Any],
    daily: pd.DataFrame,
    hourly: pd.DataFrame,
    fifteen: pd.DataFrame,
    trendline: dict[str, Any],
    forecast_summary: dict[str, Any],
    settings: dict[str, Any],
) -> dict[str, Any]:
    levels = support_resistance(daily)
    close = float(daily["close"].iloc[-1])
    ma20 = float(daily["ma_20"].iloc[-1])
    ma50 = float(daily["ma_50"].iloc[-1])
    relvol = float(daily["relative_volume"].iloc[-1]) if pd.notna(daily["relative_volume"].iloc[-1]) else 1.0
    forecast_direction = forecast_summary["forecast_direction"]
    channel_width = forecast_summary["channel_width"]
    trend_status = trendline["status"]
    long_plan = stop_target_plan(daily, "long", levels)
    short_plan = stop_target_plan(daily, "short", levels)
    systems = _system_assessments(
        close=close,
        ma20=ma20,
        ma50=ma50,
        relvol=relvol,
        forecast_direction=forecast_direction,
        trend_status=trend_status,
        channel_width=channel_width,
        long_plan=long_plan,
        short_plan=short_plan,
        settings=settings,
    )

    long_confirms = [
        "price above the 20-period average" if close > ma20 else "",
        "20-period average above the 50-period average" if ma20 > ma50 else "",
        "forecast supports upside" if forecast_direction in {"Bullish", "Mixed"} else "",
        "trendline is holding or reclaiming" if trend_status in {"Holding", "Reclaiming"} else "",
    ]
    short_confirms = [
        "price below the 20-period average" if close < ma20 else "",
        "20-period average below the 50-period average" if ma20 < ma50 else "",
        "forecast supports downside" if forecast_direction in {"Bearish", "Mixed"} else "",
        "trendline is breaking or rejecting" if trend_status in {"Breaking", "Rejecting"} else "",
    ]
    long_confirms = [item for item in long_confirms if item]
    short_confirms = [item for item in short_confirms if item]
    long_blocks = []
    short_blocks = []
    if channel_width == "Wide":
        long_blocks.append("forecast channel is too wide")
        short_blocks.append("forecast channel is too wide")
    if long_plan["reward_risk"] < settings["rules"]["min_reward_risk"]:
        long_blocks.append("target room is not large enough")
    if short_plan["reward_risk"] < settings["rules"]["min_reward_risk"]:
        short_blocks.append("target room is not large enough")
    if relvol < 0.7:
        long_blocks.append("relative volume is light")
        short_blocks.append("relative volume is light")
    trapped = levels["support"] < close < levels["resistance"] and (levels["resistance"] - levels["support"]) < long_plan["atr"] * 2
    no_trade_reasons = []
    if trend_status == "Unclear":
        no_trade_reasons.append("trendline is unclear")
    if forecast_direction in {"Flat", "Mixed"}:
        no_trade_reasons.append("forecast is flat or mixed")
    if channel_width == "Wide":
        no_trade_reasons.append("forecast channel is too wide")
    if trapped:
        no_trade_reasons.append("price is trapped between nearby support and resistance")

    qualified_systems = [system for system in systems.values() if system["status"] == "Qualified"]
    selected_system = qualified_systems[0] if qualified_systems else None

    if selected_system and selected_system["side"] == "Long":
        final = "Long candidate"
    elif selected_system and selected_system["side"] == "Short":
        final = "Short candidate"
    elif len(long_confirms) >= 3 and not long_blocks:
        final = "Long candidate"
    elif len(short_confirms) >= 3 and not short_blocks:
        final = "Short candidate"
    elif no_trade_reasons and len(long_confirms) < 2 and len(short_confirms) < 2:
        final = "No trade"
    else:
        final = "Watchlist"

    return {
        "levels": levels,
        "long_case": {
            "confirms": long_confirms or ["needs price, trendline, and forecast confirmation"],
            "blocks": long_blocks or ["none if trigger confirms"],
            "entry_trigger": long_plan["entry_trigger"],
            "stop": long_plan["stop"],
            "target": long_plan["target"],
            "target_2": long_plan["target_2"],
            "invalidation": long_plan["invalidation"],
            "journal_note": "The long case improves if price confirms above structure with acceptable target room.",
        },
        "short_case": {
            "confirms": short_confirms or ["needs breakdown, rejection, and forecast confirmation"],
            "blocks": short_blocks or ["none if trigger confirms"],
            "entry_trigger": short_plan["entry_trigger"],
            "stop": short_plan["stop"],
            "target": short_plan["target"],
            "target_2": short_plan["target_2"],
            "invalidation": short_plan["invalidation"],
            "journal_note": "The short case becomes cleaner if price loses support and cannot reclaim the trendline.",
        },
        "systems": systems,
        "selected_system": selected_system,
        "trade_logic": (
            selected_system["logic"]
            if selected_system
            else "No 15-minute trade chart is created because neither the AI Pullback System nor the AI Breakout System produced a qualified long or short candidate."
        ),
        "watchlist_case": "The setup remains watchlist until forecast, trendline, and entry trigger align.",
        "no_trade_case": no_trade_reasons or ["No hard rejection, but confirmation is incomplete."],
        "final_decision": final,
    }
