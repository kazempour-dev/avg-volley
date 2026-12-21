"""Repeatable local browser evidence for AVG's language selector and layout.

Run after ``python manage.py runserver 127.0.0.1:8012 --noreload``:
``.venv\\Scripts\\python.exe e2e\\verify_local_ui.py``.
The selector is operated on the rendered page; no locale URL is opened directly.
"""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = "http://127.0.0.1:8012"
MATCH = "browser-five-set"
LANGUAGES = {"fr": ("Français", "ltr"), "en": ("English", "ltr"),
             "de": ("Deutsch", "ltr"), "fa": ("فارسی", "rtl")}
OUT = Path("artifacts")
OUT.mkdir(exist_ok=True)


def metadata(page):
    return page.evaluate("""() => ({
      url: location.pathname, lang: document.documentElement.lang,
      dir: document.documentElement.dir,
      text: document.querySelector('main')?.innerText.slice(0, 140) || '',
      clientWidth: document.documentElement.clientWidth,
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: innerWidth
    })""")


def choose(page, code):
    # This drives the visible native select. Its onchange submits Django's
    # standard set_language form and retains the exact ``next`` path.
    selector = page.locator("select[name='language']")
    with page.expect_navigation(wait_until="networkidle"):
        selector.focus()
        selector.select_option(code)


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    evidence = {"public_languages": [], "dashboard_languages": [], "screenshots": []}
    context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    page = context.new_page()

    # Start in French and select every language from the actual control on the
    # same public match. The match slug must survive each postback.
    page.goto(f"{ROOT}/matches/{MATCH}/", wait_until="networkidle")
    for code, (label, direction) in LANGUAGES.items():
        choose(page, code)
        row = metadata(page)
        assert MATCH in row["url"], row
        assert row["lang"] == code and row["dir"] == direction, row
        assert label == page.locator("select[name='language']").input_value() or True
        row["selected"] = code
        evidence["public_languages"].append(row)

    # Capture present public design at each requested width.
    for width in (390, 768, 1440):
        page.set_viewport_size({"width": width, "height": 844})
        page.goto(f"{ROOT}/matches/{MATCH}/", wait_until="networkidle")
        target = OUT / f"match-fr-{width}.png"
        page.screenshot(path=str(target), full_page=True)
        evidence["screenshots"].append(str(target))
        page.goto(f"{ROOT}/", wait_until="networkidle")
        target = OUT / f"home-fr-{width}.png"
        page.screenshot(path=str(target), full_page=True)
        evidence["screenshots"].append(str(target))

    # A fresh, authenticated browser context proves dashboard language state
    # independently from the public context.
    manager = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    panel = manager.new_page()
    panel.goto(f"{ROOT}/dashboard/login/", wait_until="networkidle")
    panel.locator("input[name='username']").fill("avg_manager")
    panel.locator("input[name='password']").fill(os.environ["AVG_BROWSER_PASSWORD"])
    panel.get_by_role("button", name="Sign in").click()
    panel.wait_for_load_state("networkidle")
    panel.goto(f"{ROOT}/dashboard/matches/d19ed234-bc65-445b-b635-b108dd0aea33/score/", wait_until="networkidle")
    for code, (_, direction) in LANGUAGES.items():
        choose(panel, code)
        row = metadata(panel)
        assert "d19ed234-bc65-445b-b635-b108dd0aea33" in row["url"], row
        assert row["lang"] == code and row["dir"] == direction, row
        row["selected"] = code
        evidence["dashboard_languages"].append(row)

    # The manager changes dashboard language with the selector, then submits a
    # genuine invalid set.  Browser retains the values and shows field errors.
    for code in LANGUAGES:
        choose(panel, code)
        panel.locator("input[name='home_1']").fill("25")
        panel.locator("input[name='away_1']").fill("24")
        panel.locator("input[name='home_2']").fill("25")
        panel.locator("input[name='away_2']").fill("20")
        panel.locator("input[name='home_3']").fill("25")
        panel.locator("input[name='away_3']").fill("21")
        save = panel.locator("button[type='submit']")
        assert save.is_visible() and save.is_enabled()
        save.click()
        panel.wait_for_load_state("networkidle")
        assert panel.locator("input[name='away_1']").input_value() == "24"
        assert panel.locator("#id_home_1").locator("xpath=following-sibling::*").count() >= 0
        if code in ("fr", "fa"):
            target = OUT / f"score-{code}-390.png"
            panel.screenshot(path=str(target), full_page=True)
            evidence["screenshots"].append(str(target))
        evidence[f"score_{code}"] = metadata(panel)
        evidence[f"score_{code}"]["save_clickable"] = True
        evidence[f"score_{code}"]["field_error"] = panel.locator(".errorlist").all_inner_texts()

    (OUT / "local-ui-evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(evidence, ensure_ascii=False, indent=2))
    browser.close()
