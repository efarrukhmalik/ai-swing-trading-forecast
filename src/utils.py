from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def setup_logging(path: Path) -> logging.Logger:
    path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("ai_swing_trader_lab")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    file_handler = logging.FileHandler(path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


def safe_symbol(symbol: str) -> str:
    return (
        symbol.upper()
        .replace("=F", "F")
        .replace("=X", "X")
        .replace("-", "")
        .replace("/", "")
        .replace("^", "")
    )


def ensure_dirs(project_root: Path) -> None:
    for relative in (
        "data/raw",
        "data/processed",
        "outputs/charts",
        "outputs/tables",
        "outputs/reports",
        "outputs/logs",
    ):
        (project_root / relative).mkdir(parents=True, exist_ok=True)
