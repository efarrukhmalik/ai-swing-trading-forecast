from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from .custom_runner import SwingReportRequest, normalize_model_name, run_custom_swing_report
from .utils import load_yaml, safe_symbol, setup_logging


MODEL_LABELS = {
    "Chronos": "chronos",
    "TimeGPT": "timegpt",
    "TimeGPT 2.1": "timegpt-2.1",
}


class SwingTraderForm(tk.Tk):
    def __init__(self, project_root: Path) -> None:
        super().__init__()
        self.project_root = project_root
        self.result_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.report_path: Path | None = None

        self.title("AI Swing Trading Forecast")
        self.geometry("680x520")
        self.minsize(620, 500)
        self.configure(bg="#eef2f7")

        self.symbol_var = tk.StringVar(value="SPY")
        self.model_var = tk.StringVar(value="Chronos")
        self.title_var = tk.StringVar()
        self.api_key_var = tk.StringVar()
        self.output_path_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Ready")

        self._set_default_names()
        self._build_ui()
        self.symbol_var.trace_add("write", self._refresh_default_names)
        self.model_var.trace_add("write", self._refresh_default_names)
        self.after(100, self._poll_results)

    def _symbol(self) -> str:
        return self.symbol_var.get().strip().upper() or "SPY"

    def _model_value(self) -> str:
        return MODEL_LABELS.get(self.model_var.get(), "chronos")

    def _default_report_title(self) -> str:
        return f"{self._symbol()} Swing Trading Report - {self.model_var.get()}"

    def _default_output_path(self) -> Path:
        reports_dir = self.project_root / "outputs" / "reports"
        model_name = normalize_model_name(self._model_value())
        return reports_dir / f"AI_Swing_Trader_Custom_{safe_symbol(self._symbol())}_{model_name}.docx"

    def _set_default_names(self) -> None:
        self.title_var.set(self._default_report_title())
        self.output_path_var.set(str(self._default_output_path()))

    def _refresh_default_names(self, *_args: object) -> None:
        self._set_default_names()

    def _build_ui(self) -> None:
        container = ttk.Frame(self, padding=22)
        container.pack(fill="both", expand=True)

        style = ttk.Style(self)
        style.configure("TLabel", font=("Segoe UI", 10))
        style.configure("Header.TLabel", font=("Segoe UI", 19, "bold"))
        style.configure("Hint.TLabel", foreground="#5c6878")
        style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"))

        ttk.Label(container, text="AI Swing Trading Forecast", style="Header.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(
            container,
            text="Create a swing-trading Word report from real Yahoo Finance data using Chronos or TimeGPT.",
            style="Hint.TLabel",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 18))

        ttk.Label(container, text="Yahoo Symbol").grid(row=2, column=0, sticky="w")
        ttk.Entry(container, textvariable=self.symbol_var).grid(row=3, column=0, sticky="ew", padx=(0, 14), pady=(4, 14))

        ttk.Label(container, text="Forecast Model").grid(row=2, column=1, sticky="w")
        model_box = ttk.Combobox(container, textvariable=self.model_var, values=list(MODEL_LABELS), state="readonly")
        model_box.grid(row=3, column=1, sticky="ew", pady=(4, 14))

        ttk.Label(container, text="Report Title").grid(row=4, column=0, columnspan=2, sticky="w")
        ttk.Entry(container, textvariable=self.title_var).grid(row=5, column=0, columnspan=2, sticky="ew", pady=(4, 14))

        ttk.Label(container, text="TimeGPT API Key").grid(row=6, column=0, columnspan=2, sticky="w")
        ttk.Entry(container, textvariable=self.api_key_var, show="*").grid(row=7, column=0, columnspan=2, sticky="ew", pady=(4, 14))
        ttk.Label(container, text="Only needed when TimeGPT is selected.", style="Hint.TLabel").grid(
            row=8, column=0, columnspan=2, sticky="w", pady=(0, 14)
        )

        ttk.Label(container, text="Output Word File").grid(row=9, column=0, columnspan=2, sticky="w")
        ttk.Entry(container, textvariable=self.output_path_var).grid(row=10, column=0, sticky="ew", padx=(0, 10), pady=(4, 14))
        ttk.Button(container, text="Browse", command=self._browse_output).grid(row=10, column=1, sticky="ew", pady=(4, 14))

        actions = ttk.Frame(container)
        actions.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(6, 18))
        self.generate_button = ttk.Button(actions, text="Generate Word Report", style="Accent.TButton", command=self._start_run)
        self.generate_button.pack(side="left")
        self.open_button = ttk.Button(actions, text="Open Report", command=self._open_report, state="disabled")
        self.open_button.pack(side="left", padx=(10, 0))

        status_frame = ttk.LabelFrame(container, text="Status", padding=14)
        status_frame.grid(row=12, column=0, columnspan=2, sticky="nsew")
        self.status_label = tk.Label(
            status_frame,
            textvariable=self.status_var,
            anchor="nw",
            justify="left",
            wraplength=590,
            bg="#ffffff",
            fg="#172033",
            padx=10,
            pady=10,
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 10),
        )
        self.status_label.pack(anchor="w", fill="both", expand=True)

        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=1)
        container.rowconfigure(12, weight=1)

    def _set_status(self, text: str, tone: str = "neutral") -> None:
        colors = {
            "neutral": ("#ffffff", "#172033"),
            "running": ("#fff7ed", "#9a3412"),
            "done": ("#ecfdf5", "#065f46"),
            "error": ("#fef2f2", "#991b1b"),
        }
        bg, fg = colors.get(tone, colors["neutral"])
        self.status_var.set(text)
        self.status_label.configure(bg=bg, fg=fg)
        self.update_idletasks()

    def _browse_output(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Save Word report",
            defaultextension=".docx",
            filetypes=[("Word Document", "*.docx")],
            initialdir=str(self.project_root / "outputs" / "reports"),
        )
        if path:
            self.output_path_var.set(path)

    def _set_running_state(self, symbol: str, model: str, output_path: Path | None) -> None:
        self.generate_button.configure(state="disabled", text="Generating...")
        self.open_button.configure(state="disabled")
        self.report_path = None
        file_text = str(output_path) if output_path else str(self._default_output_path())
        self._set_status(
            "Generating Word report...\n"
            f"Symbol: {symbol.upper()}\n"
            f"Model: {model}\n"
            f"Output file: {file_text}",
            "running",
        )

    def _set_idle_state(self) -> None:
        self.generate_button.configure(state="normal", text="Generate Word Report")

    def _start_run(self) -> None:
        symbol = self.symbol_var.get().strip()
        if not symbol:
            messagebox.showerror("Missing Symbol", "Enter a Yahoo Finance symbol.")
            return
        model = MODEL_LABELS[self.model_var.get()]
        output_text = self.output_path_var.get().strip()
        request = SwingReportRequest(
            symbol=symbol,
            model=model,
            title=self.title_var.get().strip() or None,
            output_path=Path(output_text) if output_text else None,
        )
        api_key = self.api_key_var.get().strip()
        self._set_running_state(symbol, model, request.output_path)
        thread = threading.Thread(target=self._run_report, args=(request, api_key), daemon=True)
        thread.start()

    def _run_report(self, request: SwingReportRequest, api_key: str) -> None:
        previous_key = os.environ.get("NIXTLA_API_KEY")
        if api_key:
            os.environ["NIXTLA_API_KEY"] = api_key
        try:
            settings = load_yaml(self.project_root / "configs" / "settings.yaml")
            logger = setup_logging(self.project_root / "outputs" / "logs" / "run.log")
            result = run_custom_swing_report(self.project_root, request, settings, logger)
            self.result_queue.put(("success", result))
        except Exception as exc:
            self.result_queue.put(("error", str(exc)))
        finally:
            if api_key:
                if previous_key is None:
                    os.environ.pop("NIXTLA_API_KEY", None)
                else:
                    os.environ["NIXTLA_API_KEY"] = previous_key

    def _poll_results(self) -> None:
        handled = False
        while True:
            try:
                status, payload = self.result_queue.get_nowait()
            except queue.Empty:
                break
            self._apply_report_result(status, payload)
            handled = True
        self.after(1000 if handled else 100, self._poll_results)

    def _apply_report_result(self, status: str, payload: Any) -> None:
        self._set_idle_state()
        if status == "success":
            result = payload
            self.report_path = Path(str(result["output_docx"])).resolve()
            setup = result["setup"]
            forecast = result["forecast_summary"]
            file_name = self.report_path.name
            self._set_status(
                "Done. Document generated without errors.\n"
                f"Symbol: {result['symbol']}\n"
                f"Forecast: {forecast['forecast_direction']}\n"
                f"Decision: {setup['final_decision']}\n"
                f"File name: {file_name}\n"
                f"File: {self.report_path}",
                "done",
            )
            self.open_button.configure(state="normal")
        else:
            self._set_status(f"Report was not created.\n{payload}", "error")
            self.open_button.configure(state="disabled")

    def _open_report(self) -> None:
        if not self.report_path or not self.report_path.exists():
            messagebox.showerror("Missing Report", "The report file is not available.")
            return
        os.startfile(self.report_path)  # type: ignore[attr-defined]


def launch_windows_form(project_root: Path) -> None:
    app = SwingTraderForm(project_root)
    app.mainloop()
