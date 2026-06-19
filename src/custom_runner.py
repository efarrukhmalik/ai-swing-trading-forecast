from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .charting import make_charts
from .data_loader import load_market_frames
from .forecasting import ForecastResult, run_forecasts, summarize_forecast
from .indicators import add_indicators
from .report_writer import write_docx, write_tables
from .setup_rules import evaluate_setup
from .trendlines import analyze_trendline
from .utils import ensure_dirs, safe_symbol


MODEL_ALIASES = {
    "chronos": "chronos_bolt",
    "chronos-bolt": "chronos_bolt",
    "chronos_bolt": "chronos_bolt",
    "timegpt": "timegpt",
    "timegpt-1": "timegpt",
    "timegpt_1": "timegpt",
    "timegpt-2.1": "timegpt_2_1",
    "timegpt_2_1": "timegpt_2_1",
    "timegpt-2-pro": "timegpt_2_pro",
    "timegpt-2-lab": "timegpt_2_lab",
    "timegpt-2-mini": "timegpt_2_mini",
}


@dataclass(slots=True)
class SwingReportRequest:
    symbol: str
    model: str
    title: str | None = None
    output_path: Path | None = None
    allow_download: bool = True
    strict_real_model: bool = True


def normalize_model_name(model: str) -> str:
    key = str(model).strip().lower().replace(" ", "_")
    if key not in MODEL_ALIASES:
        valid = ", ".join(sorted(MODEL_ALIASES))
        raise ValueError(f"Unsupported model '{model}'. Use one of: {valid}")
    return MODEL_ALIASES[key]


def model_ran(forecasts: list[ForecastResult], model: str) -> bool:
    normalized = normalize_model_name(model)
    if normalized == "chronos_bolt":
        return any(item.model_name.startswith("chronos:") for item in forecasts)
    if normalized.startswith("timegpt"):
        return any(item.model_name.startswith("timegpt:") for item in forecasts)
    return False


def build_custom_chapter(request: SwingReportRequest) -> dict[str, Any]:
    symbol = request.symbol.strip().upper()
    model = normalize_model_name(request.model)
    title = request.title or f"{symbol} Swing Trading Report ({model.replace('_', '-')})"
    return {
        "chapter_number": 0,
        "chapter_title": title,
        "symbol": symbol,
        "models": [model],
        "main_test": (
            f"This modular swing-trading report tests {symbol} with the selected "
            f"{model.replace('_', '-')} forecast model. Daily structure sets the swing bias, "
            "hourly data carries the model forecast, and the 15-minute chart defines the trade trigger."
        ),
        "custom_report": True,
        "chart_prefix": f"custom_{safe_symbol(symbol)}_{model}",
    }


def run_custom_swing_report(
    project_root: Path,
    request: SwingReportRequest,
    settings: dict[str, Any],
    logger: Any,
) -> dict[str, Any]:
    ensure_dirs(project_root)
    chapter = build_custom_chapter(request)
    symbol = str(chapter["symbol"])
    logger.info("Running custom swing report for %s with %s.", symbol, chapter["models"][0])

    loaded = load_market_frames(project_root, symbol, settings, request.allow_download, logger)
    frames = {name: add_indicators(frame.data) for name, frame in loaded.items()}
    processed_dir = project_root / "data" / "processed"
    for name, df in frames.items():
        df.to_csv(processed_dir / f"custom_{safe_symbol(symbol)}_{chapter['models'][0]}_{name}.csv", index=False)

    trendline = analyze_trendline(frames["daily"])
    horizon = int(settings["forecast"]["horizon_steps"])
    forecasts, forecast_notes = run_forecasts(
        frames["hourly"],
        list(chapter["models"]),
        horizon,
        force_fallback_models=False,
        logger=logger,
        real_model_fallbacks=[],
    )
    if request.strict_real_model and not model_ran(forecasts, request.model):
        raise RuntimeError(
            f"The selected real model '{request.model}' did not run. "
            "For Chronos, confirm the local model cache is present. "
            "For TimeGPT, install nixtla and set NIXTLA_API_KEY."
        )

    forecast_summary = summarize_forecast(forecasts, trendline)
    setup = evaluate_setup(
        chapter=chapter,
        daily=frames["daily"],
        hourly=frames["hourly"],
        fifteen=frames["fifteen_minute"],
        trendline=trendline,
        forecast_summary=forecast_summary,
        settings=settings,
    )
    charts = make_charts(chapter, frames, forecast_summary, setup, project_root / "outputs" / "charts")
    synthetic = any(frame.synthetic for frame in loaded.values())
    if request.strict_real_model and synthetic:
        raise RuntimeError(f"Real market data was not available for {symbol}; report was not written.")

    result = {
        "chapter": chapter,
        "chapter_number": chapter["chapter_number"],
        "chapter_title": chapter["chapter_title"],
        "symbol": symbol,
        "frames": frames,
        "trendline": trendline,
        "forecasts": forecasts,
        "forecast_notes": forecast_notes,
        "forecast_summary": forecast_summary,
        "setup": setup,
        "charts": charts,
        "synthetic_data": synthetic,
        "data_sources": {name: frame.source for name, frame in loaded.items()},
        "custom_report": True,
        "requested_model": chapter["models"][0],
    }

    write_tables([result], project_root / "outputs" / "tables")
    output_path = request.output_path or (
        project_root
        / "outputs"
        / "reports"
        / f"AI_Swing_Trader_Custom_{safe_symbol(symbol)}_{chapter['models'][0]}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.docx"
    )
    template_value = settings.get("output", {}).get("word_template")
    template_path = Path(template_value) if template_value else None
    result["output_docx"] = str(write_docx([result], output_path, template_path=template_path))
    logger.info("Wrote custom swing report: %s", result["output_docx"])
    return result
