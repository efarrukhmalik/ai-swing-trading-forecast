from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from time import sleep
from typing import Any

import numpy as np
import pandas as pd


@dataclass(slots=True)
class MarketFrame:
    timeframe: str
    data: pd.DataFrame
    source: str
    synthetic: bool = False


COLUMN_ALIASES = {
    "date": "datetime",
    "timestamp": "datetime",
    "time": "datetime",
    "open": "open",
    "high": "high",
    "low": "low",
    "close": "close",
    "adj close": "close",
    "volume": "volume",
}


def normalize_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    renamed = {}
    for column in df.columns:
        key = str(column).strip().lower()
        if key in COLUMN_ALIASES and COLUMN_ALIASES[key] not in renamed.values():
            renamed[column] = COLUMN_ALIASES[key]
    result = df.rename(columns=renamed).copy()
    required = {"datetime", "open", "high", "low", "close"}
    missing = required - set(result.columns)
    if missing:
        raise ValueError(f"Missing required OHLCV columns: {sorted(missing)}")
    if "volume" not in result.columns:
        result["volume"] = 0.0
    result["datetime"] = pd.to_datetime(result["datetime"], utc=True, errors="coerce")
    result = result.dropna(subset=["datetime", "open", "high", "low", "close"])
    for column in ("open", "high", "low", "close", "volume"):
        result[column] = pd.to_numeric(result[column], errors="coerce")
    result["volume"] = result["volume"].fillna(0.0)
    result = result.dropna(subset=["open", "high", "low", "close"])
    result = result.sort_values("datetime").drop_duplicates("datetime")
    return result[["datetime", "open", "high", "low", "close", "volume"]].reset_index(drop=True)


def _minutes(value: str) -> int:
    hour, minute = value.split(":", 1)
    return int(hour) * 60 + int(minute)


def filter_market_session(df: pd.DataFrame, timeframe: str, settings: dict[str, Any]) -> pd.DataFrame:
    session = settings.get("market_session", {})
    if not session:
        return df
    result = df.copy()
    local = pd.to_datetime(result["datetime"], utc=True).dt.tz_convert(session.get("timezone", "America/New_York"))
    if session.get("weekdays_only", True):
        result = result.loc[local.dt.weekday < 5].copy()
        local = local.loc[result.index]
    if timeframe != "daily":
        minutes = local.dt.hour * 60 + local.dt.minute
        start = _minutes(str(session.get("start", "09:30")))
        end = _minutes(str(session.get("end", "16:00")))
        result = result.loc[(minutes >= start) & (minutes <= end)].copy()
    return result.reset_index(drop=True)


def _csv_candidates(raw_dir: Path, symbol: str, timeframe: str) -> list[Path]:
    safe = symbol.replace("=", "").replace("-", "").replace("/", "").upper()
    patterns = [f"*{symbol}*{timeframe}*.csv", f"*{safe}*{timeframe}*.csv"]
    files: list[Path] = []
    for pattern in patterns:
        files.extend(raw_dir.glob(pattern))
    return sorted(set(files), key=lambda path: path.stat().st_mtime, reverse=True)


def load_csv_if_present(
    raw_dir: Path,
    symbol: str,
    timeframe: str,
    settings: dict[str, Any],
) -> MarketFrame | None:
    for path in _csv_candidates(raw_dir, symbol, timeframe):
        try:
            data = filter_market_session(normalize_ohlcv(pd.read_csv(path)), timeframe, settings)
            if data.empty:
                continue
            return MarketFrame(timeframe=timeframe, data=data, source=str(path))
        except Exception:
            continue
    return None


def download_yahoo(
    project_root: Path,
    symbol: str,
    interval: str,
    period: str,
    timeframe: str,
) -> MarketFrame:
    import yfinance as yf

    cache_dir = project_root / "work" / "yfinance-cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    yf.set_tz_cache_location(str(cache_dir))
    try:
        yf.cache.set_cache_location(str(cache_dir))
    except AttributeError:
        pass
    source = f"yahoo:{symbol}:{interval}:yfinance"
    try:
        downloaded = yf.download(symbol, interval=interval, period=period, progress=False, auto_adjust=False)
        if downloaded.empty:
            raise RuntimeError(f"Yahoo returned no rows for {symbol} {interval} {period}")
        if isinstance(downloaded.columns, pd.MultiIndex):
            downloaded.columns = [col[0] for col in downloaded.columns]
        downloaded = downloaded.reset_index()
        data = normalize_ohlcv(downloaded)
    except Exception as exc:
        data = _download_yahoo_chart_api(symbol, interval, period, verify_ssl=False, original_error=exc)
        source = f"yahoo:{symbol}:{interval}:direct_chart_api_ssl_verify_false"
    safe = symbol.replace("=", "").replace("-", "").replace("/", "").upper()
    return MarketFrame(timeframe=timeframe, data=data, source=source)


def _download_yahoo_chart_api(
    symbol: str,
    interval: str,
    period: str,
    verify_ssl: bool,
    original_error: Exception,
) -> pd.DataFrame:
    import requests
    import urllib3

    if not verify_ssl:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
        ),
        "Accept": "application/json,text/plain,*/*",
    }
    params = {"range": period, "interval": interval, "includePrePost": "false", "events": "history"}
    last_response_text = ""
    for attempt in range(3):
        response = requests.get(url, params=params, headers=headers, timeout=30, verify=verify_ssl)
        last_response_text = response.text[:200]
        if response.status_code == 429:
            sleep(2 * (attempt + 1))
            continue
        response.raise_for_status()
        payload = response.json()
        result = payload.get("chart", {}).get("result", [])
        if not result:
            break
        item = result[0]
        timestamps = item.get("timestamp") or []
        quote = (item.get("indicators", {}).get("quote") or [{}])[0]
        frame = pd.DataFrame(
            {
                "datetime": pd.to_datetime(timestamps, unit="s", utc=True),
                "open": quote.get("open", []),
                "high": quote.get("high", []),
                "low": quote.get("low", []),
                "close": quote.get("close", []),
                "volume": quote.get("volume", []),
            }
        )
        if not frame.empty:
            return normalize_ohlcv(frame)
    raise RuntimeError(
        f"Yahoo direct chart API returned no usable rows for {symbol} {interval} {period}; "
        f"last response: {last_response_text}; yfinance error: {original_error}"
    )


def make_synthetic(symbol: str, timeframe: str, rows: int, seed: int) -> MarketFrame:
    rng = np.random.default_rng(seed + sum(ord(char) for char in symbol + timeframe))
    freq = {"daily": "B", "hourly": "h", "fifteen_minute": "15min"}[timeframe]
    end = pd.Timestamp.utcnow().floor("15min")
    dates = pd.date_range(end=end, periods=rows, freq=freq)
    drift = rng.normal(0.02, 0.05)
    returns = rng.normal(drift / rows, 0.012, rows)
    base = 100 + rng.uniform(-10, 40)
    close = base * np.exp(np.cumsum(returns))
    spread = np.maximum(close * rng.uniform(0.003, 0.012, rows), 0.01)
    open_ = close * (1 + rng.normal(0, 0.003, rows))
    high = np.maximum(open_, close) + spread
    low = np.minimum(open_, close) - spread
    volume = rng.integers(100_000, 5_000_000, rows)
    data = pd.DataFrame(
        {"datetime": dates, "open": open_, "high": high, "low": low, "close": close, "volume": volume}
    )
    return MarketFrame(timeframe=timeframe, data=normalize_ohlcv(data), source="synthetic-code-path-test", synthetic=True)


def load_market_frames(
    project_root: Path,
    symbol: str,
    settings: dict[str, Any],
    allow_download: bool,
    logger: Any,
) -> dict[str, MarketFrame]:
    raw_dir = project_root / "data" / "raw"
    frames: dict[str, MarketFrame] = {}
    for timeframe, config in settings["data_windows"].items():
        frame = load_csv_if_present(raw_dir, symbol, timeframe, settings)
        if frame is None and allow_download:
            try:
                frame = download_yahoo(project_root, symbol, config["interval"], config["period"], timeframe)
                frame.data = filter_market_session(frame.data, timeframe, settings)
                if frame.data.empty:
                    raise RuntimeError(
                        f"Yahoo data for {symbol} {timeframe} had no rows inside the configured NYSE session."
                    )
                safe = symbol.replace("=", "").replace("-", "").replace("/", "").upper()
                raw_path = raw_dir / f"yahoo_{safe}_{timeframe}_{config['interval']}.csv"
                frame.data.to_csv(raw_path, index=False)
            except Exception as exc:
                logger.warning("Download failed for %s %s: %s", symbol, timeframe, exc)
        if frame is None:
            rows = {"daily": 220, "hourly": 420, "fifteen_minute": 520}[timeframe]
            frame = make_synthetic(symbol, timeframe, rows, int(settings["synthetic_data"]["seed"]))
            logger.warning("Using synthetic code-path-test data for %s %s.", symbol, timeframe)
        limit = int(config["trading_days"])
        if timeframe == "daily":
            frame.data = frame.data.tail(limit).reset_index(drop=True)
        frames[timeframe] = frame
    return frames
