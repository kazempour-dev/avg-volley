"""Repeatable browser proof against the isolated AVG browser sandbox only.

Run after RUN_BROWSER_SANDBOX.ps1 in the same shell; it never opens db.sqlite3
or the development media directory and intentionally prints neither password
nor OTP/recovery values.
"""
import os
import time
import base64
import sys
from urllib.parse import parse_qs, urlparse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "avg_project.settings")
import django
django.setup()
from django_otp.oath import TOTP
from playwright.sync_api import sync_playwright

password = os.environ["AVG_BROWSER_PASSWORD"]
base = os.environ.get("AVG_BROWSER_BASE", "http://public.localhost:8013")
panel_base = base.replace("public.localhost", "panel.localhost")
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)
    public = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    panel = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    public.goto(f"{base}/")
    assert public.goto(f"{base}/admin/").status == 404
    assert public.goto(f"{base}/dashboard/").status == 404
    panel.goto(f"{panel_base}/dashboard/login/")
    panel.locator("input[name=username]").fill("browser_manager")
    panel.locator("input[name=password]").fill(password)
    panel.locator("button").click(); panel.wait_for_url("**/dashboard/two-factor/")
    uri = panel.locator("code").inner_text()
    secret = parse_qs(urlparse(uri).query)["secret"][0]
    totp = TOTP(base64.b32decode(secret + "=" * (-len(secret) % 8)), 30, 0, 6, 0); totp.time = time.time()
    panel.locator("input[name=token]").fill(str(totp.token()).zfill(6))
    panel.locator("button").click(); panel.wait_for_url("**/recovery-codes/")
    # Do not persist or print this value. Use it once in the real recovery form.
    recovery_code = panel.locator("li code").first.inner_text()
    panel.locator("a.button").click(); panel.wait_for_url("**/dashboard/")
    sizes = panel.evaluate("({clientWidth:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth})")
    assert sizes["scrollWidth"] <= sizes["clientWidth"] + 1
    # Follow the real in-panel guide to the venue form. The invalid POST must
    # keep its field value, then a save must be visible on the public match.
    panel.goto(f"{panel_base}/dashboard/help/")
    panel.locator("a[href*='venue/edit']").click()
    panel.locator("input[name=directions_url]").fill("not a url")
    panel.locator("button[type=submit]").click()
    assert panel.locator("input[name=directions_url]").input_value() == "not a url"
    assert panel.locator("ul.errorlist").count() > 0
    destination = "https://maps.example.test/venue-after-save"
    panel.locator("input[name=directions_url]").fill(destination)
    panel.locator("button[type=submit]").click(); panel.wait_for_url("**/dashboard/")
    anonymous = browser.new_page(viewport={"width": 390, "height": 844})
    anonymous.goto(f"{base}/matches/browser-sandbox/")
    assert anonymous.locator("a.button").first.get_attribute("href") == destination
    panel.goto(f"{panel_base}/dashboard/logout/")
    panel.goto(f"{panel_base}/dashboard/recover/")
    panel.locator("input[name=username]").fill("browser_manager")
    panel.locator("input[name=password]").fill(password)
    panel.locator("input[name=recovery_code]").fill(recovery_code)
    panel.locator("button").click(); panel.wait_for_url("**/dashboard/")
    panel.goto(f"{panel_base}/dashboard/logout/")
    panel.goto(f"{panel_base}/dashboard/recover/")
    panel.locator("input[name=username]").fill("browser_manager")
    panel.locator("input[name=password]").fill(password)
    panel.locator("input[name=recovery_code]").fill(recovery_code)
    panel.locator("button").click()
    assert panel.locator("[role=alert]").is_visible()
    print("security sandbox browser: public 404s, OTP, one-time recovery, venue guide/form/public map, mobile width: PASS")
    browser.close()
