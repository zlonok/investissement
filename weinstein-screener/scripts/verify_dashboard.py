"""Headless check of the generated dashboard (Playwright + Chromium).

Usage: python scripts/verify_dashboard.py [output/weinstein_dashboard.html] [--ticker AAPL]
Checks: no console errors, table rows rendered, detail view shows 3 chart panes.
Saves screenshots of the table and detail views in light and dark themes.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("html", nargs="?", default=str(ROOT / "output" / "weinstein_dashboard.html"))
    ap.add_argument("--ticker", action="append", help="ticker(s) to open (default: first table row)")
    ap.add_argument("--shots", default=str(ROOT / "output" / "screenshots"))
    args = ap.parse_args()
    html = Path(args.html).resolve()
    shots = Path(args.shots)
    shots.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    ok = True

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for theme in ("light", "dark"):
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme=theme, accept_downloads=True)
            page = ctx.new_page()
            page.on("console", lambda m: m.type == "error" and errors.append(f"[{theme}] console: {m.text}"))
            page.on("pageerror", lambda e: errors.append(f"[{theme}] pageerror: {e}"))
            page.goto(html.as_uri())
            page.wait_for_selector("#tbody tr[data-t]", timeout=10000)
            rows = page.locator("#tbody tr[data-t]").count()
            print(f"[{theme}] lignes du tableau : {rows}")
            ok &= rows > 0
            page.screenshot(path=str(shots / f"table_{theme}.png"), full_page=False)

            tickers = args.ticker or [page.locator("#tbody tr[data-t]").first.get_attribute("data-t")]
            for t in tickers:
                row = page.locator(f'#tbody tr[data-t="{t}"]')
                if row.count():
                    row.first.click()
                else:  # not on the current page: open through the URL hash
                    page.evaluate("t => { location.hash = t; }", t)
                page.wait_for_selector("#drawer.open #chart canvas", timeout=10000)
                page.wait_for_timeout(600)
                panes = page.evaluate("window.__weinstein.paneCount()")
                per_pane = page.evaluate("window.__weinstein.paneSeries()")
                hash_ok = page.evaluate("location.hash") == f"#{t}"
                print(f"[{theme}] {t} : {panes} panneaux, séries par panneau {per_pane}, URL #{t} : {hash_ok}")
                heights = page.evaluate("[...document.querySelectorAll('#chart table tr')].map(tr => Math.round(tr.getBoundingClientRect().height))")
                print(f"[{theme}] {t} : hauteurs des lignes du graphique (px) {heights}")
                ok &= panes == 3 and hash_ok and all(n > 0 for n in per_pane)
                # crosshair over the chart updates the OHLC legend
                box = page.locator("#chart").bounding_box()
                page.mouse.move(box["x"] + box["width"] * 0.6, box["y"] + box["height"] * 0.3)
                page.wait_for_timeout(200)
                page.screenshot(path=str(shots / f"detail_{t.replace('^', '')}_{theme}.png"))
                page.keyboard.press("ArrowDown")
                page.wait_for_timeout(300)
                moved = page.evaluate("window.__weinstein.open()")
                page.keyboard.press("Escape")
                page.wait_for_timeout(250)
                closed = page.evaluate("window.__weinstein.open()") is None
                print(f"[{theme}] ↓ → {moved}, Échap ferme : {closed}")
                ok &= closed and moved is not None
            # theme toggle round-trip must not throw
            page.click("#themeBtn")
            page.wait_for_timeout(100)
            page.click("#themeBtn")
            # CSV export of the filtered view
            with page.expect_download() as dl:
                page.click("#csvBtn")
            print(f"[{theme}] export CSV : {dl.value.suggested_filename}")
            ctx.close()
        browser.close()

    if errors:
        ok = False
        print("Erreurs navigateur :")
        for e in errors:
            print("  ", e)
    else:
        print("Aucune erreur console.")
    print(f"Captures : {shots}")
    print("✓ Vérification OK" if ok else "✗ Vérification en échec")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
