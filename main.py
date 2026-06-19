from __future__ import annotations

import argparse
from pathlib import Path

from src.custom_runner import SwingReportRequest, run_custom_swing_report
from src.utils import load_yaml, setup_logging
from src.windows_form import launch_windows_form


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI Swing Trading Forecast Windows form.")
    parser.add_argument("--form", action="store_true", help="Open the Windows form.")
    parser.add_argument("--symbol", help="Run a custom swing-trading report for any Yahoo Finance symbol.")
    parser.add_argument("--model", choices=["chronos", "chronos-bolt", "timegpt", "timegpt-2.1"], help="Forecast model.")
    parser.add_argument("--report-title", help="Optional title for the Word report.")
    parser.add_argument("--output-path", type=Path, help="Optional DOCX output path.")
    parser.add_argument("--no-download", action="store_true", help="Use CSV data only; do not download market data.")
    parser.add_argument(
        "--allow-model-fallback",
        action="store_true",
        help="Allow statistical fallback output if the selected real model cannot run.",
    )
    return parser.parse_args()


def main() -> None:
    project_root = Path(__file__).resolve().parent
    settings = load_yaml(project_root / "configs" / "settings.yaml")
    logger = setup_logging(project_root / "outputs" / "logs" / "run.log")
    args = parse_args()

    if args.form or not args.symbol:
        launch_windows_form(project_root)
        return

    if not args.model:
        raise SystemExit("--model is required when --symbol is used.")
    request = SwingReportRequest(
        symbol=args.symbol,
        model=args.model,
        title=args.report_title,
        output_path=args.output_path,
        allow_download=not args.no_download,
        strict_real_model=not args.allow_model_fallback,
    )
    result = run_custom_swing_report(project_root, request, settings, logger)
    print(f"Report created: {result['output_docx']}")


if __name__ == "__main__":
    main()
