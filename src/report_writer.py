from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd
from docx import Document
from docx.shared import Inches, Pt


def write_tables(results: list[dict[str, Any]], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    chapter_rows = []
    forecast_rows = []
    decision_rows = []
    no_trade_rows = []
    best_rows = []
    for result in results:
        chapter_rows.append(
            {
                "chapter": result["chapter_number"],
                "title": result["chapter_title"],
                "symbol": result["symbol"],
                "final_decision": result["setup"]["final_decision"],
                "forecast_direction": result["forecast_summary"]["forecast_direction"],
                "synthetic_data": result["synthetic_data"],
                "data_sources": " | ".join(
                    f"{name}:{source}" for name, source in result.get("data_sources", {}).items()
                ),
            }
        )
        for forecast in result["forecasts"]:
            forecast_rows.append(
                {
                    "chapter": result["chapter_number"],
                    "model": forecast.model_name,
                    "direction": forecast.direction,
                    "magnitude": forecast.magnitude,
                    "channel_width": forecast.channel_width,
                    "note": forecast.note,
                }
            )
        decision_rows.append(
            {
                "chapter": result["chapter_number"],
                "pullback_system_status": result["setup"]["systems"]["ai_pullback_system"]["status"],
                "pullback_system_side": result["setup"]["systems"]["ai_pullback_system"]["side"],
                "breakout_system_status": result["setup"]["systems"]["ai_breakout_system"]["status"],
                "breakout_system_side": result["setup"]["systems"]["ai_breakout_system"]["side"],
                "long_entry": result["setup"]["long_case"]["entry_trigger"],
                "long_stop": result["setup"]["long_case"]["stop"],
                "long_target_1": result["setup"]["long_case"]["target"],
                "long_target_2": result["setup"]["long_case"]["target_2"],
                "short_entry": result["setup"]["short_case"]["entry_trigger"],
                "short_stop": result["setup"]["short_case"]["stop"],
                "short_target_1": result["setup"]["short_case"]["target"],
                "short_target_2": result["setup"]["short_case"]["target_2"],
                "final_decision": result["setup"]["final_decision"],
            }
        )
        for reason in result["setup"]["no_trade_case"]:
            no_trade_rows.append({"chapter": result["chapter_number"], "reason": reason})
        if result["setup"]["final_decision"] in {"Long candidate", "Short candidate"} and not result["synthetic_data"]:
            best_rows.append(
                {
                    "chapter": result["chapter_number"],
                    "symbol": result["symbol"],
                    "decision": result["setup"]["final_decision"],
                    "why": "Forecast, trendline, and target room produced one of the cleaner examples.",
                }
            )
    pd.DataFrame(chapter_rows).to_csv(output_dir / "chapter_results.csv", index=False)
    pd.DataFrame(forecast_rows).to_csv(output_dir / "model_forecasts.csv", index=False)
    pd.DataFrame(decision_rows).to_csv(output_dir / "setup_decisions.csv", index=False)
    pd.DataFrame(no_trade_rows).to_csv(output_dir / "no_trade_reasons.csv", index=False)
    pd.DataFrame(best_rows).to_csv(output_dir / "best_book_examples.csv", index=False)


def _save_with_lock_fallback(document: Document, output_path: Path) -> Path:
    try:
        document.save(output_path)
        return output_path
    except PermissionError:
        fallback = output_path.with_name(
            f"{output_path.stem}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}{output_path.suffix}"
        )
        document.save(fallback)
        return fallback


def _add_key_value_table(document: Document, rows: list[tuple[str, str]]) -> None:
    table = document.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.rows[0].cells[0].text = "Field"
    table.rows[0].cells[1].text = "Value"
    for key, value in rows:
        cells = table.add_row().cells
        cells[0].text = key
        cells[1].text = value


def _system_summary(system: dict[str, Any]) -> str:
    return (
        f"{system['status']} / {system['side']}. "
        f"Entry {float(system['entry_trigger']):.2f}; stop {float(system['stop']):.2f}; "
        f"Target 1 {float(system['target_1']):.2f}; Target 2 {float(system['target_2']):.2f}."
    )


def _template_as_docx(template_path: Path, temp_dir: Path) -> Path:
    converted = temp_dir / f"{template_path.stem}_converted.docx"
    template_content_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml"
    document_content_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
    with ZipFile(template_path, "r") as source, ZipFile(converted, "w", ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == "[Content_Types].xml":
                data = data.replace(template_content_type.encode("utf-8"), document_content_type.encode("utf-8"))
            target.writestr(item, data)
    return converted


def _clear_template_body(document: Document) -> None:
    body = document._element.body
    for child in list(body):
        if child.tag.endswith("}sectPr"):
            continue
        body.remove(child)


def _new_document(template_path: Path | None = None) -> Document:
    if template_path and template_path.exists():
        if template_path.suffix.lower() == ".dotx":
            temp_dir_obj = TemporaryDirectory()
            temp_dir = Path(temp_dir_obj.name)
            converted = _template_as_docx(template_path, temp_dir)
            document = Document(converted)
            document._template_temp_dir = temp_dir_obj  # keep temp files alive while python-docx reads parts
        else:
            document = Document(template_path)
        _clear_template_body(document)
        return document
    return Document()


def _content_width_inches(document: Document) -> float:
    section = document.sections[0]
    return max(
        1.0,
        section.page_width.inches - section.left_margin.inches - section.right_margin.inches,
    )


def write_docx(results: list[dict[str, Any]], output_path: Path, template_path: Path | None = None) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document = _new_document(template_path)
    styles = document.styles
    if "Normal" in styles:
        styles["Normal"].font.size = Pt(10)
    image_width = Inches(min(6.4, _content_width_inches(document)))
    document.add_heading("The AI Swing Trader", level=0)
    document.add_paragraph("Forecast the Trend & Trade: Stocks, Futures, Commodities, Forex, and Crypto")
    document.add_paragraph(
        "Methodology: daily structure drives the swing decision, hourly data carries the forecast path, "
        "and the 15-minute chart refines the entry trigger. The report favors practical long, short, "
        "watchlist, and no-trade conclusions over model-first calls."
    )
    for index, result in enumerate(results):
        custom_report = bool(result.get("custom_report"))
        if index > 0 or not custom_report:
            document.add_page_break()
        if custom_report:
            document.add_heading(f"Swing Trading Report: {result['symbol']}", level=1)
        else:
            document.add_heading(f"Chapter {result['chapter_number']}: {result['chapter_title']}", level=1)
        if result["synthetic_data"]:
            document.add_paragraph(
                "Synthetic code-path-test data was used because real data was unavailable. Do not use this example in the final book."
            )
        document.add_paragraph(result["chapter"]["main_test"])
        setup = result["setup"]
        forecast = result["forecast_summary"]
        summary_rows = [
            ("Symbol", result["symbol"]),
            ("Forecast direction", forecast["forecast_direction"]),
            ("Trendline agreement", forecast["trendline_agreement"]),
            ("Forecast decision", forecast["final_forecast_decision"]),
            ("Final trading decision", setup["final_decision"]),
        ]
        if custom_report:
            summary_rows.insert(0, ("Requested model", str(result.get("requested_model", ""))))
        else:
            summary_rows.insert(0, ("Chapter number", str(result["chapter_number"])))
        _add_key_value_table(document, summary_rows)
        document.add_heading("Long Case", level=2)
        document.add_paragraph("The long case improves if " + "; ".join(setup["long_case"]["confirms"]) + ".")
        document.add_paragraph("Blocks: " + "; ".join(setup["long_case"]["blocks"]) + ".")
        document.add_paragraph(
            f"Entry {setup['long_case']['entry_trigger']:.2f}; stop {setup['long_case']['stop']:.2f}; target {setup['long_case']['target']:.2f}."
        )
        document.add_heading("Short Case", level=2)
        document.add_paragraph("The short case becomes cleaner if " + "; ".join(setup["short_case"]["confirms"]) + ".")
        document.add_paragraph("Blocks: " + "; ".join(setup["short_case"]["blocks"]) + ".")
        document.add_paragraph(
            f"Entry {setup['short_case']['entry_trigger']:.2f}; stop {setup['short_case']['stop']:.2f}; target {setup['short_case']['target']:.2f}."
        )
        document.add_heading("AI Pullback System", level=2)
        pullback = setup["systems"]["ai_pullback_system"]
        document.add_paragraph(_system_summary(pullback))
        document.add_paragraph(pullback["logic"])
        document.add_heading("AI Breakout System", level=2)
        breakout = setup["systems"]["ai_breakout_system"]
        document.add_paragraph(_system_summary(breakout))
        document.add_paragraph(breakout["logic"])
        for chart_key in ("daily", "hourly_forecast", "entry_15m"):
            chart_path = result["charts"].get(chart_key)
            if not chart_path:
                continue
            path = Path(chart_path)
            if path.exists():
                document.add_picture(str(path), width=image_width)
        trade_chart_keys = ["long_case_15m", "short_case_15m", "ai_pullback_15m", "ai_breakout_15m"]
        trade_charts = [(key, result["charts"].get(key)) for key in trade_chart_keys if result["charts"].get(key)]
        if trade_charts:
            document.add_heading("Qualified 15-Minute Trade Charts", level=2)
            document.add_paragraph(setup["trade_logic"])
            for key, chart_path in trade_charts:
                document.add_heading(key.replace("_", " ").title(), level=3)
                path = Path(chart_path)
                if path.exists():
                    document.add_picture(str(path), width=image_width)
    return _save_with_lock_fallback(document, output_path)
