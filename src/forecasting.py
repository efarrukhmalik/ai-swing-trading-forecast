from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


@dataclass(slots=True)
class ForecastResult:
    model_name: str
    direction: str
    path: list[float]
    upper: list[float]
    lower: list[float]
    magnitude: float
    channel_width: str
    available: bool
    note: str


ADVANCED_MODELS = {
    "chronos_2",
    "chronos_bolt",
    "timesfm_2_5",
    "timegpt",
    "timegpt_2_1",
    "lag_llama",
    "moirai",
    "moirai_moe",
    "patchtst",
    "nbeats",
    "nhits",
    "temporal_fusion_transformer",
    "deepar",
    "granite_ttm",
    "time_moe",
    "prophet",
}

LOCAL_MODEL_CACHE = Path(os.getenv("AI_SWING_MODEL_CACHE", Path.cwd() / "work" / "hf-cache"))


def _direction(magnitude: float, close: float) -> str:
    pct = magnitude / close if close else 0
    if pct > 0.01:
        return "Bullish"
    if pct < -0.01:
        return "Bearish"
    if abs(pct) <= 0.003:
        return "Flat"
    return "Mixed"


def _band_label(width: float, atr: float) -> str:
    ratio = width / atr if atr else 0
    if ratio < 1.4:
        return "Narrow"
    if ratio < 3.0:
        return "Moderate"
    return "Wide"


def _build_result(name: str, base: float, deltas: np.ndarray, atr: float, note: str, available: bool = True) -> ForecastResult:
    path = (base + np.cumsum(deltas)).tolist()
    spread = max(atr, base * 0.01)
    upper = [float(value + spread) for value in path]
    lower = [float(value - spread) for value in path]
    magnitude = float(path[-1] - base)
    return ForecastResult(
        model_name=name,
        direction=_direction(magnitude, base),
        path=[float(value) for value in path],
        upper=upper,
        lower=lower,
        magnitude=magnitude,
        channel_width=_band_label(spread * 2, atr),
        available=available,
        note=note,
    )


def _build_result_from_path(
    name: str,
    base: float,
    median: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
    atr: float,
    note: str,
) -> ForecastResult:
    median = np.asarray(median, dtype=float)
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    magnitude = float(median[-1] - base)
    width = float(np.nanmean(upper - lower))
    return ForecastResult(
        model_name=name,
        direction=_direction(magnitude, base),
        path=[float(value) for value in median],
        upper=[float(value) for value in upper],
        lower=[float(value) for value in lower],
        magnitude=magnitude,
        channel_width=_band_label(width, atr),
        available=True,
        note=note,
    )


def _atr(df: pd.DataFrame) -> float:
    close = float(df["close"].iloc[-1])
    if "atr_14" in df and df["atr_14"].notna().any():
        return float(df["atr_14"].dropna().iloc[-1])
    return close * 0.02


def _local_snapshot(*parts: str) -> Path | None:
    base = LOCAL_MODEL_CACHE.joinpath(*parts, "snapshots")
    if not base.exists():
        return None
    snapshots = sorted([path for path in base.iterdir() if path.is_dir()], key=lambda path: path.stat().st_mtime, reverse=True)
    return snapshots[0] if snapshots else None


def _run_chronos(df: pd.DataFrame, horizon: int) -> ForecastResult:
    import torch
    from chronos import BaseChronosPipeline

    snapshot = _local_snapshot("hub", "models--amazon--chronos-bolt-small")
    model_path = snapshot or Path("amazon/chronos-bolt-small")
    series = df["close"].astype(float).dropna().tail(512).to_numpy()
    if len(series) < 20:
        raise RuntimeError("Chronos needs at least 20 close prices.")
    context = torch.tensor(series, dtype=torch.float32)
    pipeline = BaseChronosPipeline.from_pretrained(
        str(model_path),
        device_map="cpu",
        torch_dtype=torch.float32,
        local_files_only=bool(snapshot),
    )
    quantiles, _ = pipeline.predict_quantiles(
        inputs=context,
        prediction_length=horizon,
        quantile_levels=[0.1, 0.5, 0.9],
    )
    array = quantiles.detach().cpu().numpy()
    if array.ndim == 3:
        array = array[0]
    return _build_result_from_path(
        "chronos:amazon/chronos-bolt-small",
        float(series[-1]),
        array[:, 1],
        array[:, 0],
        array[:, 2],
        _atr(df),
        "Real Chronos-Bolt local inference.",
    )


def _run_timesfm(df: pd.DataFrame, horizon: int) -> ForecastResult:
    import timesfm

    snapshot = _local_snapshot("models--google--timesfm-2.5-200m-pytorch")
    if not snapshot:
        raise RuntimeError("TimesFM local snapshot was not found.")
    series = df["close"].astype(float).dropna().to_numpy(dtype=float)
    if len(series) < 20:
        raise RuntimeError("TimesFM needs at least 20 close prices.")
    model = timesfm.TimesFM_2p5_200M_torch(torch_compile=False)
    model.model.load_checkpoint(str(snapshot / timesfm.TimesFM_2p5_200M_torch.WEIGHTS_FILENAME), torch_compile=False)
    config = timesfm.ForecastConfig(
        max_context=min(max(len(series), 64), 2048),
        max_horizon=horizon,
        normalize_inputs=True,
        per_core_batch_size=1,
        fix_quantile_crossing=True,
    )
    model.compile(config)
    point_forecast, quantile_forecast = model.forecast(horizon, [series])
    median = np.asarray(point_forecast[0], dtype=float)[:horizon]
    quantiles = np.asarray(quantile_forecast[0], dtype=float)[:horizon]
    if quantiles.ndim == 2 and quantiles.shape[1] > 1:
        lower = quantiles[:, 1]
        upper = quantiles[:, -1]
    else:
        atr = _atr(df)
        band = atr * np.sqrt(np.arange(1, horizon + 1) / max(horizon, 1))
        lower = median - band
        upper = median + band
    return _build_result_from_path(
        "timesfm:google/timesfm-2.5-200m-pytorch",
        float(series[-1]),
        median,
        lower,
        upper,
        _atr(df),
        "Real TimesFM 2.5 local inference.",
    )


def _timegpt_model_name(requested_model: str) -> tuple[str | None, str | None, str]:
    normalized = str(requested_model).lower().replace("-", "_").replace(".", "_").replace(" ", "_")
    if normalized in {"timegpt_2_1", "timegpt_21"}:
        return "timegpt-2.1", "https://api-preview.nixtla.io", "timegpt:timegpt-2.1"
    if normalized in {"timegpt_2_pro"}:
        return "timegpt-2-pro", "https://api-preview.nixtla.io", "timegpt:timegpt-2-pro"
    if normalized in {"timegpt_2_lab"}:
        return "timegpt-2-lab", "https://api-preview.nixtla.io", "timegpt:timegpt-2-lab"
    if normalized in {"timegpt_2_mini"}:
        return "timegpt-2-mini", "https://api-preview.nixtla.io", "timegpt:timegpt-2-mini"
    return None, None, "timegpt:timegpt-1"


def _forecast_columns(frame: pd.DataFrame) -> tuple[str, str | None, str | None]:
    numeric = [column for column in frame.columns if pd.api.types.is_numeric_dtype(frame[column])]
    median_candidates = [
        column
        for column in numeric
        if str(column).lower() in {"timegpt", "timegpt-q-50", "timegpt-q-50.0", "timegpt-q-50-0"}
    ]
    median_col = median_candidates[0] if median_candidates else numeric[-1]
    lower_col = next((column for column in numeric if str(column).lower() in {"timegpt-q-10", "timegpt-q-10.0"}), None)
    upper_col = next((column for column in numeric if str(column).lower() in {"timegpt-q-90", "timegpt-q-90.0"}), None)
    return str(median_col), str(lower_col) if lower_col else None, str(upper_col) if upper_col else None


def _run_timegpt(df: pd.DataFrame, horizon: int, requested_model: str) -> ForecastResult:
    api_key = os.getenv("NIXTLA_API_KEY")
    if not api_key:
        raise RuntimeError("NIXTLA_API_KEY is not set.")
    from nixtla import NixtlaClient

    model_name, base_url, result_name = _timegpt_model_name(requested_model)
    client_kwargs: dict[str, Any] = {"api_key": api_key}
    if base_url:
        client_kwargs["base_url"] = base_url
    client = NixtlaClient(**client_kwargs)

    series = df["close"].astype(float).dropna().tail(512).to_numpy(dtype=float)
    if len(series) < 20:
        raise RuntimeError("TimeGPT needs at least 20 close prices.")
    # TimeGPT requires a continuous time axis. We feed only regular-session bars,
    # then map them to a compact hourly index so overnight/weekend gaps do not leak in.
    timegpt_df = pd.DataFrame(
        {
            "timestamp": pd.date_range("2000-01-01", periods=len(series), freq="h"),
            "value": series,
        }
    )
    forecast_kwargs: dict[str, Any] = {
        "df": timegpt_df,
        "h": horizon,
        "freq": "h",
        "time_col": "timestamp",
        "target_col": "value",
        "quantiles": [0.1, 0.5, 0.9],
    }
    if model_name:
        forecast_kwargs["model"] = model_name
    forecast = client.forecast(**forecast_kwargs)
    median_col, lower_col, upper_col = _forecast_columns(forecast)
    median = forecast[median_col].astype(float).to_numpy()[:horizon]
    if lower_col and upper_col:
        lower = forecast[lower_col].astype(float).to_numpy()[:horizon]
        upper = forecast[upper_col].astype(float).to_numpy()[:horizon]
    else:
        atr = _atr(df)
        band = atr * np.sqrt(np.arange(1, horizon + 1) / max(horizon, 1))
        lower = median - band
        upper = median + band
    return _build_result_from_path(
        result_name,
        float(series[-1]),
        median,
        lower,
        upper,
        _atr(df),
        "Real TimeGPT API inference.",
    )


def run_real_model_forecasts(df: pd.DataFrame, configured_models: list[str], horizon: int, logger: Any) -> list[ForecastResult]:
    results: list[ForecastResult] = []
    normalized = {str(model).lower().replace("-", "_").replace(".", "_") for model in configured_models}
    for model in configured_models:
        model_key = str(model).lower().replace("-", "_").replace(".", "_").replace(" ", "_")
        if model_key in {"timegpt", "timegpt_2_1", "timegpt_21", "timegpt_2_pro", "timegpt_2_lab", "timegpt_2_mini"}:
            try:
                results.append(_run_timegpt(df, horizon, model_key))
            except Exception as exc:
                logger.warning("TimeGPT real model unavailable: %s", exc)
    if normalized & {"chronos_2", "chronos_bolt", "chronos"}:
        try:
            results.append(_run_chronos(df, horizon))
        except Exception as exc:
            logger.warning("Chronos real model unavailable: %s", exc)
    if normalized & {"timesfm_2_5", "timesfm"}:
        try:
            results.append(_run_timesfm(df, horizon))
        except Exception as exc:
            logger.warning("TimesFM real model unavailable: %s", exc)
    if len(results) >= 2:
        base = float(df["close"].iloc[-1])
        median = np.mean(np.asarray([item.path for item in results]), axis=0)
        lower = np.mean(np.asarray([item.lower for item in results]), axis=0)
        upper = np.mean(np.asarray([item.upper for item in results]), axis=0)
        results.append(
            _build_result_from_path(
                "real_model_ensemble",
                base,
                median,
                lower,
                upper,
                _atr(df),
                "Ensemble of real local model forecasts.",
            )
        )
    return results


def _requested_real_models(configured_models: list[str]) -> set[str]:
    return {str(model).lower().replace("-", "_").replace(".", "_").replace(" ", "_") for model in configured_models}


def run_fallback_forecasts(df: pd.DataFrame, horizon: int) -> list[ForecastResult]:
    close = df["close"].astype(float)
    base = float(close.iloc[-1])
    atr = float(df["atr_14"].dropna().iloc[-1]) if "atr_14" in df and df["atr_14"].notna().any() else base * 0.02
    drift = close.diff().tail(20).mean()
    ma_slope = (df["ma_20"].iloc[-1] - df["ma_20"].dropna().iloc[0]) / max(len(df["ma_20"].dropna()), 1)
    results = [
        _build_result("naive_drift", base, np.repeat(float(drift or 0), horizon), atr, "Local naive drift fallback."),
        _build_result("moving_average_slope", base, np.repeat(float(ma_slope or 0), horizon), atr, "Local MA slope fallback."),
    ]
    try:
        from statsmodels.tsa.holtwinters import SimpleExpSmoothing

        fitted = SimpleExpSmoothing(close.tail(120), initialization_method="estimated").fit()
        values = np.asarray(fitted.forecast(horizon), dtype=float)
        results.append(_build_result("exponential_smoothing", base, np.diff(np.insert(values, 0, base)), atr, "Statsmodels fallback."))
    except Exception:
        pass
    ensemble_path = np.mean(np.asarray([item.path for item in results]), axis=0)
    results.append(_build_result("fallback_ensemble", base, np.diff(np.insert(ensemble_path, 0, base)), atr, "Simple ensemble fallback."))
    return results


def run_forecasts(
    df: pd.DataFrame,
    configured_models: list[str],
    horizon: int,
    force_fallback_models: bool,
    logger: Any,
    real_model_fallbacks: list[str] | None = None,
) -> tuple[list[ForecastResult], list[str]]:
    notes: list[str] = []
    real_results: list[ForecastResult] = []
    if configured_models and not force_fallback_models:
        real_results = run_real_model_forecasts(df, configured_models, horizon, logger)
        if real_results:
            notes.append("Real local model inference completed for this chapter.")
        else:
            requested = _requested_real_models(configured_models)
            if requested & {"timegpt", "timegpt_2_1"}:
                logger.info("TimeGPT requested but NIXTLA_API_KEY/nixtla runtime is not configured; using local real model fallbacks.")
            fallback_requests = real_model_fallbacks if real_model_fallbacks is not None else ["timesfm_2_5", "chronos_bolt"]
            real_results = run_real_model_forecasts(df, fallback_requests, horizon, logger) if fallback_requests else []
            if real_results:
                notes.append(
                    "Requested model unavailable; real local TimesFM/Chronos fallback inference completed for this chapter."
                )
            else:
                unavailable = [model for model in configured_models if model in ADVANCED_MODELS]
                if unavailable:
                    note = "Advanced model unavailable. Using fallback ensemble for this chapter."
                    notes.append(note)
                    logger.info("%s Requested: %s", note, ", ".join(unavailable))
    fallbacks = run_fallback_forecasts(df, horizon)
    return [*real_results, *fallbacks], notes


def summarize_forecast(forecasts: list[ForecastResult], trendline: dict[str, Any]) -> dict[str, Any]:
    ensemble = next(
        (item for item in forecasts if item.model_name == "real_model_ensemble"),
        next(
            (item for item in forecasts if item.model_name.startswith(("chronos:", "timesfm:"))),
            next((item for item in forecasts if item.model_name == "fallback_ensemble"), forecasts[-1]),
        ),
    )
    trend_status = str(trendline.get("status", "Unclear"))
    direction = ensemble.direction
    confirms = (
        direction == "Bullish" and trend_status in {"Holding", "Reclaiming"}
    ) or (
        direction == "Bearish" and trend_status in {"Breaking", "Rejecting"}
    )
    conflicts = (
        direction == "Bullish" and trend_status in {"Breaking", "Rejecting"}
    ) or (
        direction == "Bearish" and trend_status in {"Holding", "Reclaiming"}
    )
    agreement = "Confirms" if confirms else "Conflicts" if conflicts else "Unclear"
    final = "Useful" if agreement == "Confirms" and ensemble.channel_width != "Wide" else "Reject" if conflicts else "Watchlist"
    return {
        "forecast_direction": direction,
        "forecast_horizon": len(ensemble.path),
        "median_path": ensemble.path,
        "upper_channel": ensemble.upper,
        "lower_channel": ensemble.lower,
        "channel_width": ensemble.channel_width,
        "forecast_magnitude": ensemble.magnitude,
        "trendline_agreement": agreement,
        "final_forecast_decision": final,
    }
