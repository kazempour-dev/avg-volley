"""Local end-to-end proof for distinct public and manager hostnames."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

PUBLIC = "http://public.localhost:8012"
PANEL = "http://panel.localhost:8012"
PHOTO = str(Path("artifacts") / "home-fr-390.png")
OUT = Path("artifacts")

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    anonymous = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    anon = anonymous.new_page()
    for path in ("/dashboard/", "/dashboard/login/", "/admin/"):
        response = anon.goto(PUBLIC + path)
        assert response.status == 404, (path, response.status)

    panel_context = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    panel = panel_context.new_page()
    panel.goto(PANEL + "/dashboard/login/", wait_until="networkidle")
    panel.locator("input[name='username']").fill("avg_manager")
    panel.locator("input[name='password']").fill(os.environ["AVG_BROWSER_PASSWORD"])
    panel.get_by_role("button", name="Sign in").click()
    panel.goto(PANEL + "/fa/dashboard/", wait_until="networkidle")
    panel.screenshot(path=str(OUT / "panel-home-fa-390.png"), full_page=True)
    assert panel.locator("a[href$='/dashboard/help/']").count() == 1
    panel.locator("a[href$='/dashboard/help/']").click()
    panel.screenshot(path=str(OUT / "panel-help-photo-fa-390.png"), full_page=True)
    panel.goto(PANEL + "/fa/dashboard/roster/", wait_until="networkidle")
    panel.locator("a[href$='/dashboard/players/1/edit/']").click()
    panel.locator("input[type='file']").set_input_files(PHOTO)
    panel.locator("button[type='submit']").click()
    panel.wait_for_load_state("networkidle")
    assert panel.get_by_text("View on website").count() == 1
    panel.screenshot(path=str(OUT / "panel-photo-success-fa-390.png"), full_page=True)
    cookies = panel_context.cookies()
    assert any(cookie["name"] == "sessionid" and cookie["domain"] == "panel.localhost" for cookie in cookies)
    assert not any(cookie["name"] == "sessionid" for cookie in anonymous.cookies())

    anon.goto(PUBLIC + "/fa/players/", wait_until="networkidle")
    assert anon.locator("img[alt='Local Demo Player']").count() == 1
    # A panel-only preview cannot be reached from the public host.
    response = anon.goto(PUBLIC + "/dashboard/matches/d19ed234-bc65-445b-b635-b108dd0aea33/preview/1/")
    assert response.status == 404
    browser.close()

print("host split, panel photo flow, public image, and private-route blocking verified")
