"""Browser evidence for the public AVG identity without touching development data."""
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE = os.environ["AVG_BROWSER_BASE"]
MATCH = "browser-sandbox"
ARTIFACT = Path(os.environ["AVG_DB_PATH"]).parent


def snapshot(page):
    return page.evaluate("""() => ({
        url: location.pathname,
        lang: document.documentElement.lang,
        dir: document.documentElement.dir,
        clientWidth: document.documentElement.clientWidth,
        scrollWidth: document.documentElement.scrollWidth,
        scoreTable: Boolean(document.querySelector('table')),
        logo: Boolean(document.querySelector('.brand img')),
    })""")


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    evidence = {"sizes": [], "languages": []}
    for width in (390, 768, 1440):
        context = browser.new_context(viewport={"width": width, "height": 844}, device_scale_factor=1)
        page = context.new_page()
        page.goto(f"{BASE}/", wait_until="networkidle")
        row = snapshot(page)
        assert row["logo"], row
        assert row["scrollWidth"] <= row["clientWidth"] + 1, row
        page.screenshot(path=str(ARTIFACT / f"home-fr-{width}.png"), full_page=True)
        page.goto(f"{BASE}/matches/{MATCH}/", wait_until="networkidle")
        match = snapshot(page)
        assert match["scoreTable"], match
        assert match["scrollWidth"] <= match["clientWidth"] + 1, match
        page.screenshot(path=str(ARTIFACT / f"match-fr-{width}.png"), full_page=True)
        evidence["sizes"].append({"width": width, "home": row, "match": match})
        context.close()

    context = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    page = context.new_page()
    page.goto(f"{BASE}/matches/{MATCH}/", wait_until="networkidle")
    for language, direction in (("fr", "ltr"), ("en", "ltr"), ("de", "ltr"), ("fa", "rtl")):
        # The rendered select is the user-facing language control; select_option
        # dispatches its change event, which submits the actual form.
        with page.expect_navigation(wait_until="networkidle"):
            page.locator("select[name='language']").select_option(language)
        row = snapshot(page)
        assert row["lang"] == language and row["dir"] == direction, row
        assert MATCH in row["url"] and row["scoreTable"], row
        evidence["languages"].append(row)
    page.screenshot(path=str(ARTIFACT / "match-fa-390.png"), full_page=True)
    context.close()
    browser.close()

(ARTIFACT / "branding-ui-evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(evidence, ensure_ascii=False))
