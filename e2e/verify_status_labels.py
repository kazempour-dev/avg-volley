"""Browser check that stored match states render consistently in all locales."""
import json
import os
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = "http://127.0.0.1:8012"
EXPECTED = {
    "fr": {"finished": "Terminé", "cancelled": "Annulé"},
    "en": {"finished": "Finished", "cancelled": "Cancelled"},
    "de": {"finished": "Beendet", "cancelled": "Abgesagt"},
    "fa": {"finished": "پایان‌یافته", "cancelled": "لغوشده"},
}
MATCHES = {"finished": "browser-five-set", "cancelled": "browser-cancelled"}


def choose(page, language):
    with page.expect_navigation(wait_until="networkidle"):
        page.locator("select[name='language']").select_option(language)


result = []
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for language, labels in EXPECTED.items():
        context = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        page = context.new_page()
        page.goto(f"{ROOT}/", wait_until="networkidle")
        choose(page, language)
        home = page.locator("main").inner_text()
        # The cancelled fixture is the nearest published fixture and therefore
        # its translated state is visible on the home scoreboard/hero.
        assert labels["cancelled"].casefold() in home.casefold(), (language, home)
        for stored, slug in MATCHES.items():
            prefix = "" if language == "fr" else f"/{language}"
            page.goto(f"{ROOT}{prefix}/matches/{slug}/", wait_until="networkidle")
            assert labels[stored].casefold() in page.locator("main").inner_text().casefold()
            with page.expect_download() as downloaded:
                page.locator("a[href$='/poster/invitation/']").click()
            download = downloaded.value
            poster_path = Path("artifacts") / f"status-{language}-{stored}.png"
            download.save_as(str(poster_path))
            poster = Image.open(poster_path)
            assert poster.info["avg_status"] == stored
            assert poster.info["avg_status_label"] == labels[stored]
            result.append({"language": language, "stored": stored,
                           "url": f"{prefix}/matches/{slug}/",
                           "label": labels[stored], "poster_status": poster.info["avg_status_label"]})
        context.close()
    # The same status labels are rendered in the protected manager list.
    manager = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    panel = manager.new_page()
    panel.goto(f"{ROOT}/dashboard/login/", wait_until="networkidle")
    panel.locator("input[name='username']").fill("avg_manager")
    panel.locator("input[name='password']").fill(os.environ["AVG_BROWSER_PASSWORD"])
    panel.get_by_role("button", name="Sign in").click()
    for language, labels in EXPECTED.items():
        panel.goto(f"{ROOT}/dashboard/", wait_until="networkidle")
        choose(panel, language)
        text = panel.locator("main").inner_text()
        assert labels["finished"].casefold() in text.casefold()
        assert labels["cancelled"].casefold() in text.casefold()
        result.append({"language": language, "stored": "dashboard", "url": panel.url,
                       "label": f"{labels['finished']} / {labels['cancelled']}"})
    manager.close()
    browser.close()

Path("artifacts/status-label-evidence.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=2))
