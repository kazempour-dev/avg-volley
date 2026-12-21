"""Hosts, languages, sign-in, accounts and roles."""
import re
from io import StringIO

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice

from ..models import MediaAsset, MfaRecoveryCode
from ..panel import RESOURCES
from ..services import create_revision, publish_revision
from ..views.account import _digest
from ..views.language import translated_path
from .base import PANEL, PASSWORD, PUBLIC, STRAIGHT_SETS, ClubTestCase, image_upload


class HostTests(ClubTestCase):
    def test_each_host_exposes_only_its_surface(self):
        for path in ("/dashboard/", "/dashboard/login/", "/admin/", "/fa/dashboard/"):
            self.assertEqual(self.client.get(path, **PUBLIC).status_code, 404, path)
        self.assertEqual(self.client.get("/matches/", **PANEL).status_code, 404)
        self.assertEqual(self.client.get("/dashboard/login/", **PANEL).status_code, 200)
        self.assertRedirects(self.client.get("/", **PANEL), "/dashboard/", fetch_redirect_response=False)
        self.assertIsNone(settings.SESSION_COOKIE_DOMAIN)

    def test_security_headers(self):
        self.assertIn("script-src 'self'", self.client.get("/", **PUBLIC)["Content-Security-Policy"])
        self.assertIn("noindex", self.client.get("/dashboard/login/", **PANEL)["X-Robots-Tag"])

    def test_missing_page_uses_the_site_design(self):
        response = self.client.get("/en/nothing/", **PUBLIC)
        self.assertContains(response, "That ball is out", status_code=404)


class LanguageTests(ClubTestCase):
    def test_direction_and_language(self):
        self.assertContains(self.client.get("/fa/", **PUBLIC), '<html lang="fa" dir="rtl">')
        self.assertContains(self.client.get("/de/", **PUBLIC), "Spiele")

    def test_switch_keeps_the_page(self):
        response = self.client.post("/i18n/setlang/", {"language": "de", "next": "/fa/matches/x/?page=2"}, **PUBLIC)
        self.assertEqual(response["Location"], "/de/matches/x/?page=2")

    def test_switch_never_leaves_the_site(self):
        for target in ("//evil.com", "/en//evil.com", "/\\evil.com", "https://evil.com/", "/en/\\/evil.com"):
            for language in ("fr", "en"):
                path = translated_path(target, language)
                self.assertTrue(path.startswith("/") and not path.startswith(("//", "/\\")), (target, path))


class SignInTests(ClubTestCase):
    def test_password_alone_is_not_enough_on_any_host(self):
        """Regression: MFA was skipped when the panel was opened on localhost."""
        self.client.force_login(self.make_user("Sports manager"))
        for host in ("panel.localhost", "localhost", "127.0.0.1"):
            for path in ("/dashboard/", "/fa/dashboard/roster/", "/de/admin/"):
                response = self.client.get(path, HTTP_HOST=host)
                self.assertEqual(response.status_code, 302, (host, path))
                self.assertIn("/dashboard/two-factor/", response.url)

    def test_first_sign_in_sets_up_the_authenticator(self):
        user = self.make_user("Sports manager")
        self.client.post("/dashboard/login/", {"username": user.username, "password": PASSWORD}, **PANEL)
        page = self.client.get("/dashboard/two-factor/", **PANEL)
        self.assertContains(page, "data:image/svg+xml")
        device = TOTPDevice.objects.get(user=user)
        token = TOTP(device.bin_key, device.step, device.t0, device.digits, device.drift).token()
        response = self.client.post("/dashboard/two-factor/", {"token": f"{token:06d}"}, **PANEL)
        self.assertIn("recovery-codes", response.url)
        self.assertEqual(len(self.client.get(response.url, **PANEL).context["codes"]), 8)
        self.assertEqual(self.client.get("/dashboard/", **PANEL).status_code, 200)

    def test_recovery_code_works_once_and_forces_a_new_device(self):
        user = self.make_user("Sports manager")
        TOTPDevice.objects.create(user=user, confirmed=True, name="lost phone")
        MfaRecoveryCode.objects.create(user=user, digest=_digest("CODE"))
        good = {"username": user.username, "password": PASSWORD, "recovery_code": "code"}
        self.assertEqual(self.client.post("/dashboard/recover/", good | {"password": "wrong"}, **PANEL).status_code, 200)
        response = self.client.post("/dashboard/recover/", good, **PANEL)
        self.assertIn("two-factor", response.url)
        self.assertFalse(TOTPDevice.objects.filter(user=user).exists())
        self.assertEqual(self.client.get("/dashboard/", **PANEL).status_code, 302)
        self.client.logout()
        self.assertEqual(self.client.post("/dashboard/recover/", good, **PANEL).status_code, 200)

    def test_sign_out_needs_a_post(self):
        self.sign_in("Club manager")
        self.assertEqual(self.client.get("/dashboard/logout/", **PANEL).status_code, 405)
        self.client.post("/dashboard/logout/", **PANEL)
        self.assertEqual(self.client.get("/dashboard/", **PANEL).status_code, 302)


class RoleTests(ClubTestCase):
    def test_every_menu_link_opens_for_every_role(self):
        """Regression: menus offered pages that answered 403 or 404."""
        def links(html):
            return set(re.findall(r'href="(/dashboard[^"#]*)"', html))
        for role, sections, pages in (("Club manager", 5, 20), ("Sports manager", 3, 10), ("Media manager", 2, 7)):
            self.sign_in(role)
            page = self.client.get("/dashboard/", **PANEL).content.decode()
            menu = page[page.index('id="site-nav"'):page.index("</nav>")]
            self.assertIn("/dashboard/logout/", menu)
            first = links(menu) - {"/dashboard/help/", "/dashboard/account/"}
            self.assertEqual(len(first), sections, (role, first))
            found = set()
            for link in first:
                html = self.client.get(link, **PANEL).content.decode()
                tabs = html[html.index("</header>"):html.index("<main")]
                found |= {link} | links(tabs)
                self.assertEqual(tabs.count("aria-current"), tabs.count("<nav"), link)
            self.assertEqual(len(found), pages, (role, found))
            guide = self.client.get("/dashboard/help/", **PANEL).content.decode()
            for link in found | links(page) | links(guide):
                self.assertEqual(self.client.get(link.replace("&amp;", "&"), **PANEL).status_code, 200, (role, link))

    def test_role_matrix(self):
        sports = {"trainings", "players", "staff", "roster", "seasons", "standings", "teams", "venues"}
        content = {"stories", "media", "texts", "sponsors", "albums", "honours"}
        club = {"documents", "applications"}
        self.assertEqual(sports | content | club, set(RESOURCES))
        for role, allowed in (
            ("Club manager", sports | content | club), ("Sports manager", sports), ("Media manager", content),
        ):
            self.sign_in(role)
            for kind in RESOURCES:
                for suffix in ("", "new/"):
                    status = self.client.get(f"/dashboard/{kind}/{suffix}", **PANEL).status_code
                    self.assertEqual(status, 200 if kind in allowed else 403, (role, kind))

    def test_account_without_a_role_is_refused(self):
        user = self.make_user()
        self.client.force_login(user)
        self.verify_session(user)
        self.assertEqual(self.client.get("/dashboard/", **PANEL).status_code, 403)

    def test_media_manager_cannot_publish_a_result(self):
        revision = create_revision(self.match, STRAIGHT_SETS, None, self.match.version)
        self.sign_in("Media manager")
        url = f"/dashboard/matches/{self.match.pk}/preview/{revision.number}/"
        self.assertEqual(self.client.get(url, **PANEL).status_code, 200)
        self.assertEqual(self.client.post(url, {"version": 2}, **PANEL).status_code, 403)

    def test_draft_media_needs_a_verified_manager_on_the_panel(self):
        draft = create_revision(self.match, STRAIGHT_SETS, None, self.match.version)
        asset = MediaAsset.objects.create(title="d", alt_text="d", is_public=True, revision=draft, file=image_upload())
        url = f"/media/assets/{asset.pk}/"
        self.assertEqual(self.client.get(url, **PUBLIC).status_code, 404)
        user = self.make_user("Media manager")
        self.client.force_login(user)
        self.assertEqual(self.client.get(url, **PANEL).status_code, 404)
        self.verify_session(user)
        self.assertEqual(self.client.get(url, **PANEL).status_code, 200)
        self.client.logout()
        publish_revision(draft, self.match.version + 1)
        self.assertEqual(self.client.get(url, **PUBLIC).status_code, 200)


class AccountTests(ClubTestCase):
    NEW = {"new_password1": "a-long-new-password", "new_password2": "a-long-new-password"}

    def administrator(self):
        user = self.make_user(username="boss")
        user.is_superuser = True
        user.save()
        self.client.force_login(user)
        self.verify_session(user)
        return user

    def open_link(self, link):
        """The first visit moves the secret from the address into the session."""
        path = "/" + link.strip().split("/", 3)[3]
        return self.client.get(path, follow=True, **PANEL)

    def test_new_person_chooses_a_password_with_a_link_that_works_once(self):
        self.administrator()
        response = self.client.post("/dashboard/accounts/", {"username": "coach", "role": "Sports manager"}, **PANEL)
        page = self.client.get(response.url, **PANEL)
        link = page.context["link"]
        self.assertTrue(link.startswith("http://panel.localhost/dashboard/access/"))
        self.assertEqual(self.client.get(response.url, **PANEL).status_code, 302)  # shown once
        self.client.logout()
        form = self.open_link(link)
        self.assertContains(form, "coach")
        self.assertRedirects(self.client.post(form.request["PATH_INFO"], self.NEW, **PANEL), "/dashboard/login/",
                             fetch_redirect_response=False)
        coach = User.objects.get(username="coach")
        self.assertTrue(coach.check_password(self.NEW["new_password1"]))
        self.assertEqual((coach.is_superuser, coach.groups.get().name), (False, "Sports manager"))
        self.assertFalse(self.open_link(link).context["validlink"])

    def test_new_link_ends_the_old_password_phone_and_sessions(self):
        person = self.make_user("Media manager", "person")
        TOTPDevice.objects.create(user=person, confirmed=True, name="lost")
        visitor = self.client_class()
        visitor.force_login(person)
        self.administrator()
        self.client.post(f"/dashboard/accounts/{person.pk}/", {"action": "link"}, **PANEL)
        person.refresh_from_db()
        self.assertFalse(person.has_usable_password())
        self.assertFalse(TOTPDevice.objects.filter(user=person).exists())
        self.assertIn("/login/", visitor.get("/dashboard/", **PANEL).url)

    def test_switching_off_but_never_oneself(self):
        person = self.make_user("Media manager", "person")
        boss = self.administrator()
        for user, active in ((person, False), (boss, True)):
            self.client.post(f"/dashboard/accounts/{user.pk}/", {"action": "disable"}, **PANEL)
            user.refresh_from_db()
            self.assertEqual(user.is_active, active)

    def test_only_administrators_manage_accounts(self):
        user = self.sign_in("Club manager")
        for method, path in (("get", ""), ("post", ""), ("post", f"{user.pk}/"), ("get", "link/")):
            self.assertEqual(getattr(self.client, method)(f"/dashboard/accounts/{path}", **PANEL).status_code, 403)
        self.assertNotContains(self.client.get("/dashboard/club/edit/", **PANEL), "/dashboard/accounts/")

    def test_command_creates_and_recovers(self):
        with self.assertRaises(CommandError):
            call_command("panel_access", "owner")
        out = StringIO()
        call_command("panel_access", "owner", role="Administrator", stdout=out)
        call_command("panel_access", "owner", stdout=out)
        old, new = out.getvalue().split()
        self.assertFalse(self.open_link(old).context["validlink"])
        self.assertTrue(self.open_link(new).context["validlink"])
        self.assertTrue(User.objects.get(username="owner").is_superuser)

    def test_own_password_and_codes(self):
        user = self.sign_in("Media manager")
        data = {"old_password": PASSWORD, **self.NEW}
        self.assertEqual(self.client.post("/dashboard/account/", data | {"old_password": "x"}, **PANEL).status_code, 200)
        self.assertEqual(self.client.post("/dashboard/account/", data, **PANEL).status_code, 302)
        self.assertEqual(self.client.get("/dashboard/account/", **PANEL).status_code, 200)
        self.client.post("/dashboard/account/recovery-codes/", **PANEL)
        self.assertEqual(MfaRecoveryCode.objects.filter(user=user).count(), 8)
