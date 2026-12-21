from datetime import UTC, datetime
from io import BytesIO

from PIL import Image

from .base import FIVE_SETS, PUBLIC, STRAIGHT_SETS, ClubTestCase


class CalendarTests(ClubTestCase):
    def body(self, url="/matches/avg-leman/calendar/"):
        return self.client.get(url, **PUBLIC).content.decode()

    def test_event_is_valid(self):
        self.match.starts_at = datetime(2027, 7, 1, 17, 0, tzinfo=UTC)
        self.match.save()
        body = self.body()
        for line in ("DTSTART:20270701T170000Z", "DTEND:20270701T190000Z", "DTSTAMP:", "STATUS:CONFIRMED",
                     "LOCATION:Salle des Asters\\, Rue 1\\, Genève"):
            self.assertIn(line, body)
        self.assertTrue(all(len(line.encode()) <= 75 for line in body.split("\r\n")))

    def test_season_feed_reports_cancellations(self):
        self.make_match("off", 5, status="cancelled")
        self.make_match("hidden", 6, published=False)
        body = self.body("/calendar.ics")
        self.assertEqual(body.count("BEGIN:VEVENT"), 2)
        self.assertIn("STATUS:CANCELLED", body)


class PosterTests(ClubTestCase):
    def poster(self, kind="invitation", prefix=""):
        response = self.client.get(f"{prefix}/matches/avg-leman/poster/{kind}/", **PUBLIC)
        self.assertEqual(response.status_code, 200)
        return Image.open(BytesIO(response.content))

    def test_time_is_local_to_geneva(self):
        """Regression: posters printed UTC, one or two hours early."""
        self.match.starts_at = datetime(2027, 7, 1, 17, 0, tzinfo=UTC)
        self.match.save()
        self.assertEqual(self.poster().info["avg_starts"], "2027-07-01 19:00")

    def test_poster_follows_the_published_revision(self):
        self.publish(self.match, FIVE_SETS)
        before = self.poster("result")
        self.assertEqual((before.size, before.info["avg_score"]), ((1080, 1920), "3 – 2"))
        revision = self.publish(self.match, STRAIGHT_SETS)
        after = self.poster("result")
        self.assertEqual((after.info["avg_score"], after.info["avg_revision"]), ("3 – 0", str(revision.number)))

    def test_status_is_localized(self):
        self.match.status = "cancelled"
        self.match.save()
        info = self.poster(prefix="/fa").info
        self.assertEqual((info["avg_status"], info["avg_status_label"]), ("cancelled", "لغوشده"))

    def test_no_result_poster_without_a_result(self):
        self.assertEqual(self.client.get("/matches/avg-leman/poster/result/", **PUBLIC).status_code, 404)

    def test_renamed_team_refreshes_the_cached_poster(self):
        first = self.client.get("/matches/avg-leman/poster/invitation/", **PUBLIC).content
        self.other.name = "Renamed"
        self.other.save()
        self.assertNotEqual(first, self.client.get("/matches/avg-leman/poster/invitation/", **PUBLIC).content)


class CrawlerTests(ClubTestCase):
    def test_canonical_and_alternates(self):
        response = self.client.get("/fa/matches/avg-leman/", **PUBLIC)
        self.assertContains(response, 'rel="canonical" href="http://public.localhost/fa/matches/avg-leman/"')
        self.assertContains(response, 'hreflang="de" href="http://public.localhost/de/matches/avg-leman/"')

    def test_internal_server_port_never_leaks(self):
        """Regression: gunicorn's port appeared in canonical and sitemap URLs."""
        for url in ("/", "/sitemap.xml", "/robots.txt"):
            response = self.client.get(url, SERVER_PORT="18012", **PUBLIC)
            self.assertNotContains(response, "18012")

    def test_sitemap_lists_every_language_on_the_public_host(self):
        body = self.client.get("/sitemap.xml", **PUBLIC).content.decode()
        self.assertTrue(body.startswith("<?xml"))
        for prefix in ("", "/en", "/de", "/fa"):
            self.assertIn(f"<loc>http://public.localhost{prefix}/matches/avg-leman/</loc>", body)
        self.assertNotIn("panel.", body)

    def test_structured_data_cannot_close_its_script(self):
        self.other.name = "</script><script>alert(1)</script>"
        self.other.save()
        self.assertNotContains(self.client.get("/matches/avg-leman/", **PUBLIC), "<script>alert")
