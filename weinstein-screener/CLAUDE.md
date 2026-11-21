# CLAUDE.md — weinstein-screener

Self-contained sub-project of `~/Projects/investissement`. Do not modify files outside `weinstein-screener/`.

## Commands (run from `weinstein-screener/`)
- Setup: `uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt`
  then `.venv/bin/python -m playwright install chromium` (only for the headless check)
- Run: `.venv/bin/python -m weinstein run --universe tickers.txt --out output/`
  options: `--universe sp500|<watchlist>|<file>[,...]`, `--benchmark`, `--refresh`, `--include-partial-week`,
  `--diagnose TICKER`, `--config`, `--no-names`
- Tests: `.venv/bin/python -m pytest -q`
- Dashboard check: `.venv/bin/python scripts/verify_dashboard.py --ticker AAPL` (screenshots in `output/screenshots/`)
- Resilience run: `.venv/bin/python -m weinstein run --universe verification` (includes an invalid ticker)

## Layout
- `weinstein/data.py` download (yfinance batch, retry, parquet cache in `cache/`), W-FRI resample, partial week, benchmark alignment
- `weinstein/indicators.py` MA30/slope, Mansfield RS, breakouts + volume, stop — rolling/shift only
- `weinstein/stages.py` stage state machine with `confirm_weeks` anti-flicker
- `weinstein/signals.py` checklist (ok/ko/na), signal, weighted score
- `weinstein/pipeline.py` per-ticker analysis -> `TickerResult(frame, summary)`
- `weinstein/report.py` JSON payload + HTML rendering (string placeholders in `templates/dashboard.html`)
- `assets/` vendored Lightweight Charts 5.3.0 standalone build, inlined into the HTML

## Conventions
- Code, identifiers and comments in English; console messages, HTML UI and README in French.
- `pathlib` everywhere; relative paths resolve against the config file's directory (`Config.resolve`).
- No look-ahead: any new indicator must only use rows <= t. `tests/test_indicators.py::test_no_look_ahead` must keep passing.
- All thresholds live in `config.yaml` / `DEFAULTS` in `weinstein/config.py`; no magic numbers in logic.
- Missing data is "not evaluable" (`na` / NaN), never a silent False. Per-ticker errors go to the failure recap; never crash the run.
- The dashboard must stay a single offline file: no CDN, data embedded as JSON (`</` escaped), storage access wrapped in try/catch.
- Template placeholders: `__TITLE__`, `/*__LWC_LIBRARY__*/`, `__DATA_JSON__`. `window.__weinstein` is a read-only test hook used by the verify script.
- Global gitignore excludes `test*`; `.gitignore` here re-includes `tests/`. `cache/` and `output/` are not committed.
- Document any methodological deviation in README.md ("Déviations et cas limites").
