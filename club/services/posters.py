"""Server-side 1080×1920 PNG posters, ready for Instagram/WhatsApp stories."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from django.conf import settings
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext, override
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

SIZE = (1080, 1920)
MARGIN = 90
NAVY, COURT, WHITE, YELLOW, MUTED = "#0D1B2A", "#0B7484", "#FFFFFF", "#F4E04D", "#B9CBD6"
# Vazirmatn covers both Latin and Persian, so mixed-script names stay whole.
FONT = Path(settings.BASE_DIR) / "static" / "club" / "fonts" / "Vazirmatn-Bold.ttf"


@lru_cache(maxsize=64)
def _font(size):
    # BASIC layout: shaping is done by arabic_reshaper + bidi, so the output
    # does not depend on whether the host has libraqm installed.
    return ImageFont.truetype(str(FONT), size, layout_engine=ImageFont.Layout.BASIC)


def _shape(text):
    return get_display(arabic_reshaper.reshape(str(text)))


class _Canvas:
    def __init__(self, rtl):
        self.image = Image.new("RGB", SIZE, NAVY)
        self.draw = ImageDraw.Draw(self.image)
        self.rtl = rtl

    def width(self, text, size):
        return self.draw.textlength(_shape(text), font=_font(size))

    def text(self, y, text, size, fill=WHITE, limit=SIZE[0] - 2 * MARGIN, end=False):
        """Draw one line at the reading edge, shrinking it until it fits."""
        while size > 24 and self.width(text, size) > limit:
            size -= 2
        right = self.rtl != end
        x = SIZE[0] - MARGIN if right else MARGIN
        self.draw.text((x, y), _shape(text), fill=fill, font=_font(size), anchor="rs" if right else "ls")

    def court(self, top, bottom):
        draw = self.draw
        draw.rectangle((0, top, SIZE[0], bottom), fill=COURT)
        for y in (top, (top + bottom) // 2, bottom):
            draw.line((0, y, SIZE[0], y), fill=WHITE, width=6)


def render_poster(match, kind, language):
    """Return PNG bytes. `kind` is "invitation" or "result"."""
    result = match.result if kind == "result" else None
    with override(language):
        canvas = _Canvas(rtl=language == "fa")
        canvas.text(170, "AVG", 96, YELLOW)
        canvas.text(230, "Afghan Volleyball Genève", 36, MUTED)
        canvas.text(480, gettext("Result") if result else gettext("Next match"), 84)
        status = match.get_status_display()
        canvas.text(545, status, 38, YELLOW)

        canvas.court(640, 1300)
        name_limit = SIZE[0] - 2 * MARGIN - (190 if result else 0)
        canvas.text(850, match.home_team, 88, limit=name_limit)
        canvas.text(1150, match.away_team, 88, limit=name_limit)
        if result:
            winner, other = (YELLOW, WHITE)
            canvas.text(865, result.home_sets, 170, winner if result.home_won else other, end=True)
            canvas.text(1165, result.away_sets, 170, other if result.home_won else winner, end=True)
            # Points stand under their own team, first set at the reading edge.
            for y, points in ((930, [h for h, _ in result.sets]), (1230, [a for _, a in result.sets])):
                canvas.text(y, "    ".join(map(str, points[::-1] if canvas.rtl else points)), 44)

        moment = timezone.localtime(match.starts_at)
        canvas.text(1530, date_format(moment, "l j F Y"), 56)
        canvas.text(1620, date_format(moment, "H:i"), 76, YELLOW)
        canvas.text(1720, match.venue.name, 44)
        canvas.text(1785, match.venue.address, 36, MUTED)

        score = f"{result.home_sets} – {result.away_sets}" if result else "VS"
        # Machine-readable copy of the content, used by tests instead of OCR.
        metadata = PngImagePlugin.PngInfo()
        for key, value in {
            "avg_match": match.pk, "avg_kind": kind, "avg_status": match.status, "avg_status_label": status,
            "avg_score": score, "avg_starts": moment.strftime("%Y-%m-%d %H:%M"),
            "avg_revision": match.published_revision.number if result and match.published_revision else 0,
        }.items():
            metadata.add_itxt(key, str(value))
    stream = BytesIO()
    canvas.image.save(stream, "PNG", pnginfo=metadata, optimize=True)
    return stream.getvalue()
