from __future__ import annotations

import pytest

from src.custom_runner import SwingReportRequest, build_custom_chapter, normalize_model_name


def test_normalize_model_name_accepts_form_values() -> None:
    assert normalize_model_name("chronos") == "chronos_bolt"
    assert normalize_model_name("chronos-bolt") == "chronos_bolt"
    assert normalize_model_name("timegpt") == "timegpt"
    assert normalize_model_name("timegpt-2.1") == "timegpt_2_1"


def test_normalize_model_name_rejects_unknown_model() -> None:
    with pytest.raises(ValueError):
        normalize_model_name("not-a-model")


def test_build_custom_chapter_marks_report_as_custom() -> None:
    chapter = build_custom_chapter(SwingReportRequest(symbol="spy", model="chronos"))
    assert chapter["symbol"] == "SPY"
    assert chapter["models"] == ["chronos_bolt"]
    assert chapter["custom_report"] is True
    assert chapter["chart_prefix"] == "custom_SPY_chronos_bolt"
