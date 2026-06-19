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

If `python` is already installed and available in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

`python main.py` opens the Windows form.

## Install Python On Windows

If PowerShell says `Python was not found`, install Python globally:

1. Go to [python.org/downloads/windows](https://www.python.org/downloads/windows/).
2. Download the latest `Windows installer 64-bit`.
3. Run the installer.
4. On the first installer screen, check `Add python.exe to PATH`.
5. Click `Install Now`.
6. Close and reopen VS Code or PowerShell.
7. Test the install:

```powershell
python --version
pip --version
```

If Windows still opens the Microsoft Store instead of Python:

1. Open Windows `Settings`.
2. Go to `Apps`.
3. Go to `Advanced app settings`.
4. Open `App execution aliases`.
5. Turn off `python.exe` and `python3.exe`.
6. Close and reopen VS Code or PowerShell.

Then run the quick start commands again.

If PowerShell blocks virtual environment activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

You can also run a report from the command line:

```powershell
python main.py --symbol SPY --model chronos
python main.py --symbol AAPL --model timegpt
```

## Sample Yahoo Symbols

Use these examples in the form's `Yahoo Symbol` field.

Stocks and ETFs:

```text
SPY    S&P 500 ETF
QQQ    Nasdaq 100 ETF
AAPL   Apple
MSFT   Microsoft
NVDA   Nvidia
TSLA   Tesla
AMZN   Amazon
META   Meta
IWM    Russell 2000 ETF
DIA    Dow Jones ETF
```

Futures:

```text
ES=F   S&P 500 E-mini futures
NQ=F   Nasdaq 100 E-mini futures
YM=F   Dow futures
RTY=F  Russell 2000 futures
```

Commodities:

```text
GC=F   Gold futures
SI=F   Silver futures
CL=F   Crude oil futures
NG=F   Natural gas futures
HG=F   Copper futures
ZC=F   Corn futures
ZS=F   Soybean futures
ZW=F   Wheat futures
```

Forex:

```text
EURUSD=X   Euro / US dollar
GBPUSD=X   British pound / US dollar
USDJPY=X   US dollar / Japanese yen
AUDUSD=X   Australian dollar / US dollar
USDCAD=X   US dollar / Canadian dollar
USDCHF=X   US dollar / Swiss franc
```

Crypto:

```text
BTC-USD   Bitcoin
ETH-USD   Ethereum
SOL-USD   Solana
XRP-USD   XRP
ADA-USD   Cardano
DOGE-USD  Dogecoin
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
