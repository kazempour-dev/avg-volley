"""Browser checks on a throwaway copy of the app (any operating system).

    python e2e/run.py [--shots DIR] [--only panel]

Creates a temporary database and media folder, starts the server on a free
port, drives a real browser and removes everything again. The development
database is never opened. Uses installed Chrome, else Playwright's Chromium.
"""
import argparse
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

from playwright.sync_api import Error, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGES = ("/", "/matches/", "/matches/demo-result-1/", "/players/", "/training/", "/news/", "/club/", "/contact/",
         "/standings/", "/gallery/", "/partners/", "/join/", "/documents/confidentialite/", "/documents/statuts/")
LANGUAGES = {"fr": "", "en": "/en", "de": "/de", "fa": "/fa"}
CREATE_MANAGER = """
import os
from django.contrib.auth.models import Group, User
user = User.objects.create_user("e2e", password=os.environ["E2E_PASSWORD"])
user.groups.add(Group.objects.get(name="Club manager"))
"""


def launch(playwright):
    try:
        return playwright.chromium.launch(channel="chrome")
    except Error:
        return playwright.chromium.launch()


# Chrome reports this (as a console error or a page error) when a page-to-page animation is skipped because the next
# navigation started first; the page itself is fine. Seen on slow CI machines.
SKIPPED_TRANSITION = "Transition was aborted because of invalid state"


def watch(page, problems):
    def report(text):
        if SKIPPED_TRANSITION not in text:
            problems.append(f"{page.url}: {text}")

    page.on("pageerror", lambda error: report(str(error)))
    page.on("console", lambda message: message.type == "error" and report(message.text))


def assert_fits(page):
    """No horizontal scrolling, and the page opens at its reading edge."""
    size = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth, scrollX]")
    assert size[0] <= size[1] + 1 and size[2] == 0, (page.url, size)


def check_language(public, language, shots):
    """Every page of one language at phone and desktop size."""
    problems = []
    with sync_playwright() as playwright:
        browser = launch(playwright)
        for width in (390, 1280):
            page = browser.new_page(viewport={"width": width, "height": 860})
            watch(page, problems)
            for path in PAGES:
                response = page.goto(public + LANGUAGES[language] + path)
                assert response.status == 200, page.url
                assert_fits(page)
                if shots:
                    page.emulate_media(reduced_motion="reduce")
                    page.reload()
                    name = path.strip("/").replace("/", "-") or "home"
                    page.screenshot(path=shots / f"{language}-{width}-{name}.png", full_page=True)
                    page.emulate_media(reduced_motion="no-preference")
        browser.close()
    assert not problems, problems


def check_motion(public):
    problems = []
    with sync_playwright() as playwright:
        browser = launch(playwright)
        page = browser.new_page(viewport={"width": 1280, "height": 860})
        watch(page, problems)
        page.goto(public + "/en/")
        # expect() polls from outside; wait_for_function needs eval, which the CSP blocks.
        seconds = page.locator("[data-unit=seconds]")
        expect(seconds).not_to_have_text(seconds.inner_text())
        page.locator("[data-serve]").click()
        assert page.locator(".rally.is-playing").count() == 1
        page.locator(".site-footer").scroll_into_view_if_needed()
        page.goto(public + "/en/players/")
        card = page.locator("[data-flip]").first
        card.locator("button").click()
        assert "is-flipped" in card.get_attribute("class")
        # Scrolling to the end must leave nothing invisible.
        page.goto(public + "/en/matches/demo-result-1/")
        page.mouse.wheel(0, 5000)
        expect(page.locator(".will-reveal, .is-armed")).to_have_count(0)
        # Switching language with the menu keeps the page.
        with page.expect_navigation():
            page.locator("select[name=language]").select_option("fa")
        assert page.url.endswith("/fa/matches/demo-result-1/"), page.url
        assert page.locator("html").get_attribute("dir") == "rtl"

        phone = browser.new_page(viewport={"width": 390, "height": 800})
        phone.goto(public + "/en/")
        phone.locator(".nav-toggle").click()
        phone.locator("#site-nav a").first.click()
        phone.wait_for_url("**/en/matches/")

        plain = browser.new_context(java_script_enabled=False).new_page()
        plain.goto(public + "/en/players/")
        assert plain.locator("#site-nav a").first.is_visible() and plain.locator(".player__back").first.is_visible()
        browser.close()
    assert not problems, problems


def check_panel(public, panel, password, shots):
    """Sign in with OTP, announce a match, publish its result, sign out."""
    import base64
    from urllib.parse import parse_qs, urlparse

    from django_otp.oath import TOTP

    problems = []
    with sync_playwright() as playwright:
        browser = launch(playwright)
        context = browser.new_context(viewport={"width": 390, "height": 860})
        page = context.new_page()
        watch(page, problems)

        def shot(name):
            assert_fits(page)
            if shots:
                page.wait_for_timeout(500)
                page.screenshot(path=shots / f"panel-{name}.png", full_page=True)

        def submit():
            with page.expect_navigation():
                page.locator("main button[type=submit]").last.click()

        page.goto(panel + "/en/dashboard/login/")
        page.fill("[name=username]", "e2e")
        page.fill("[name=password]", password)
        submit()
        shot("two-factor")
        uri = page.locator("details code").text_content()
        secret = parse_qs(urlparse(uri).query)["secret"][0]
        otp = TOTP(base64.b32decode(secret + "=" * (-len(secret) % 8)))
        otp.time = time.time()
        page.fill("[name=token]", f"{otp.token():06d}")
        submit()
        expect(page.locator(".codes li")).to_have_count(8)

        page.goto(panel + "/en/dashboard/")
        shot("overview")
        for name in ("", "matches", "matches/new", "trainings/new", "players", "media/new", "inbox", "help", "club/edit",
                     "history", "account"):
            page.goto(f"{panel}/fa/dashboard/{name}/".replace("d//", "d/"))
            shot(name.replace("/", "-") or "overview-fa")
        if shots:
            wide = context.new_page()
            wide.set_viewport_size({"width": 1280, "height": 860})
            for name in ("", "matches", "documents", "honours/new", "help", "inbox"):
                wide.goto(f"{panel}/en/dashboard/{name}{'/' if name else ''}")
                wide.wait_for_timeout(500)
                assert_fits(wide)
                wide.screenshot(path=shots / f"panel-wide-{name.replace('/', '-') or 'overview'}.png", full_page=True)
            wide.close()

        page.goto(panel + "/en/dashboard/matches/new/")
        page.select_option("[name=away_team]", label="VBC Salève")
        page.select_option("[name=venue]", index=1)
        page.fill("[name=starts_at]", "2027-03-06T18:00")
        submit()
        with page.expect_navigation():
            page.locator(".rows li", has_text="6 March 2027").get_by_role("link", name="Enter result").click()
        score_url = page.url
        assert score_url.endswith("/score/"), score_url
        for name, value in {"home_1": 25, "away_1": 24, "home_2": 25, "away_2": 20, "home_3": 25, "away_3": 18}.items():
            page.fill(f"[name={name}]", str(value))
        # 25–24 does not end a set, so only two of three count.
        expect(page.locator("[data-side=home]")).to_have_text("2")
        submit()
        expect(page.locator(".errorlist").first).to_be_visible()
        expect(page.locator("[name=away_1]")).to_have_value("24")
        shot("score-error")
        page.fill("[name=away_1]", "23")
        submit()
        visitor = browser.new_context().new_page()
        address = public + "/en/matches/afghan-volley-geneve-vbc-saleve-2027-03-06/"
        visitor.goto(address)
        assert visitor.locator(".scoreboard").count() == 0, "a draft became public"
        shot("preview")
        submit()
        visitor.goto(address)
        expect(visitor.locator(".scoreboard__total")).to_have_text(["3", "0"])
        assert visitor.goto(score_url.replace("panel.", "public.")).status == 404

        page.locator(".nav-toggle").click()
        page.get_by_role("button", name="Sign out").click()
        page.wait_for_url("**/dashboard/login/")
        browser.close()
    assert not problems, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--shots", type=Path, help="save full-page screenshots in this folder")
    parser.add_argument("--only", default="", help="run only the groups whose name contains this word")
    options = parser.parse_args()
    shots = options.shots
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    password = secrets.token_urlsafe(16)
    public, panel = f"http://public.localhost:{port}", f"http://panel.localhost:{port}"

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        environment = os.environ | {
            "DJANGO_SETTINGS_MODULE": "avg_project.settings", "DJANGO_DEBUG": "True", "AVG_DATABASE_URL": "",
            "AVG_DB_PATH": str(Path(folder) / "e2e.sqlite3"), "AVG_MEDIA_ROOT": str(Path(folder) / "media"),
            "E2E_PASSWORD": password,
        }

        def manage(*arguments):
            subprocess.run([sys.executable, "manage.py", *arguments], cwd=ROOT, env=environment, check=True,
                           stdout=subprocess.DEVNULL)

        manage("migrate", "-v0")
        manage("import_avg_content", "--replace-texts", "--show-drafts")
        manage("seed_avg")
        manage("shell", "-v0", "-c", CREATE_MANAGER)
        server = subprocess.Popen([sys.executable, "manage.py", "runserver", f"127.0.0.1:{port}", "--noreload"],
                                  cwd=ROOT, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _attempt in range(50):
                try:
                    urlopen(Request(f"http://127.0.0.1:{port}/", headers={"Host": f"public.localhost:{port}"}))
                    break
                except OSError:
                    time.sleep(0.2)
            failed = False
            with ThreadPoolExecutor(max_workers=3) as pool:
                checks = {f"pages in {code}": (check_language, public, code, shots) for code in LANGUAGES}
                checks["motion and navigation"] = (check_motion, public)
                checks["panel workflow"] = (check_panel, public, panel, password, shots)
                jobs = {name: pool.submit(*check) for name, check in checks.items() if options.only in name}
                for name, job in jobs.items():
                    error = job.exception()
                    failed |= error is not None
                    print("FAIL" if error else "ok  ", name, repr(error) if error else "")
        finally:
            server.terminate()
            server.wait(timeout=10)
    return failed


if __name__ == "__main__":
    sys.exit(main())
