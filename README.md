# AI Swing Trading Forecast

A Windows desktop form that generates a swing-trading Word report for any Yahoo Finance symbol.

The app uses:

- Real Yahoo Finance OHLCV data
- NYSE regular session filtering, 9:30 AM to 4:00 PM New York time
- Daily, hourly, and 15-minute candlestick charts
- Chronos or TimeGPT forecasts
- AI Pullback and AI Breakout setup checks
- Word `.docx` output

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

`python main.py` opens the Windows form.

You can also run a report from the command line:

```powershell
python main.py --symbol SPY --model chronos
python main.py --symbol AAPL --model timegpt
```

## TimeGPT

TimeGPT requires a Nixtla API key. You can paste the key into the form for a single run, or set it in PowerShell:

```powershell
$env:NIXTLA_API_KEY="your_timegpt_api_key"
python main.py --symbol MSFT --model timegpt
```

Do not commit real API keys. `.env` is ignored by Git.

## Chronos

Chronos support is included in the code path. If the model is not already cached locally, the Hugging Face libraries may need internet access to download it.

## Output

Generated files are written under:

```text
outputs/reports/
outputs/charts/
outputs/tables/
outputs/logs/
```

Generated reports, charts, tables, raw market data, logs, and model caches are ignored so the public repo stays clean.

## Publish With GitHub Desktop

1. Open GitHub Desktop.
2. Click `File` > `Add local repository`.
3. Choose the local folder that contains this project.
4. If GitHub Desktop says it is not a Git repository, click `create a repository`.
5. Use this repository name:

   ```text
   ai-swing-trading-forecast-windows-form
   ```

6. Keep the repository local path pointed at this folder.
7. Make sure `Keep this code private` is unchecked if you want a public repo.
8. Click `Create repository`.
9. Review the changed files list. You should see source files, configs, tests, README, `.gitignore`, and `.env.example`.
10. In the summary box, type:

    ```text
    Initial Windows form swing forecast app
    ```

11. Click `Commit to main`.
12. Click `Publish repository`.
13. Confirm the repository name.
14. Make sure `Keep this code private` is unchecked.
15. Click `Publish repository`.

After publishing, GitHub Desktop will show the public GitHub URL for the repo.

## Run Tests

```powershell
pytest tests
```
