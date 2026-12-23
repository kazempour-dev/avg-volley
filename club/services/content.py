"""Load the club's documents, photos and record of honours from `data/`.

People come first: anything showing or naming a person arrives hidden and is
switched on in the panel once that person has agreed.
"""
import json
from datetime import date

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction

from ..forms.uploads import clean_image
from ..models import Album, ClubDocument, ClubSettings, Honour, Match, MediaAsset, StaffMember, Venue
from .league import LANGUAGES, Report, fill_fields

DATA = settings.BASE_DIR / "data"
WITHOUT_PEOPLE = {"logo-avg.jpg", "2025-09-30_trophies.jpg"}
HOME_PHOTO = "2026-12-19_team-sponsor-toujoursplus.jpg"
POSTERS = "matchday-posters"
ALBUMS = {  # slug: position, then titles in the order of LANGUAGES
    "season-2026-27": (1, "Saison 2026/27", "Season 2026/27", "Saison 2026/27", "فصل 2026/27"),
    POSTERS: (2, "Affiches Match Day", "Match Day posters", "Matchday-Plakate", "پوسترهای روز مسابقه"),
    "tournaments": (3, "Tournois", "Tournaments", "Turniere", "تورنمنت‌ها"),
    "palmares": (4, "Palmarès", "Honours", "Erfolge", "افتخارات"),
    "club": (5, "Le club", "The club", "Der Verein", "باشگاه"),
}
HONOURS = (  # year, public, then texts in the order of LANGUAGES
    (2025, True, "2e place, tournoi en Autriche", "2nd place, tournament in Austria",
     "2. Platz, Turnier in Österreich", "مقام دوم، تورنمنت اتریش"),
    (2022, True, "3e place, tournoi en Argovie (14 équipes de Suisse et d’Autriche)",
     "3rd place, tournament in Aargau (14 teams from Switzerland and Austria)",
     "3. Platz, Turnier im Aargau (14 Teams aus der Schweiz und Österreich)",
     "مقام سوم، تورنمنت آرگاو (۱۴ تیم از سوئیس و اتریش)"),
    # Read from a picture; the club still has to confirm the final rank.
    (2022, False, "2e place, championnat SVRG 2021/22", "2nd place, SVRG championship 2021/22",
     "2. Platz, SVRG-Meisterschaft 2021/22", "مقام دوم، لیگ SVRG فصل 2021/22"),
)


def _by_language(prefix, values):
    return {f"{prefix}_{code}": value for code, value in zip(LANGUAGES, values, strict=True)}


@transaction.atomic
def import_content(pack, replace_texts=False, show_drafts=False):
    """`show_drafts` also publishes unfinished and unconfirmed content: preview only."""
    if show_drafts and not settings.DEBUG:
        raise ValueError("Drafts are never published when DEBUG=False.")
    report = Report()
    _import_contact_details(pack, report)
    _import_documents(replace_texts, show_drafts, report)
    _import_honours(report)
    _coach, created = StaffMember.objects.get_or_create(
        role=StaffMember.Role.COACH, defaults={"name": pack["club"]["coach"], "is_public": show_drafts})
    if created:
        report.changes.append("coach (hidden until confirmed)")
    _import_photos(show_drafts, report)
    return report


def _import_contact_details(pack, report):
    club = ClubSettings.objects.get(pk=1)
    fill_fields(club, {"phone": pack["club"]["phone"]}, False, report)
    if club.home_venue is None:
        club.home_venue = Venue.objects.filter(name=pack["club"]["home_hall"]["name"]).first()
        club.save(update_fields=["home_venue"])


def _import_documents(replace, show_drafts, report):
    for slug in ClubDocument.Slug.values:
        document = ClubDocument.objects.filter(slug=slug).first() or ClubDocument(slug=slug, published=show_drafts)
        files = {code: DATA / "documents" / f"{slug}.{code}.md" for code in LANGUAGES}
        texts = {f"body_{code}": path.read_text(encoding="utf-8") for code, path in files.items() if path.exists()}
        fill_fields(document, texts, replace and not document.published, report)


def _import_honours(report):
    for year, public, *texts in HONOURS:
        _honour, created = Honour.objects.get_or_create(
            year=year, text_fr=texts[0], defaults=_by_language("text", texts) | {"is_public": public})
        if created:
            report.changes.append(f"honour {year}")


def _import_photos(show_drafts, report):
    folder = DATA / "media"
    for photo in json.loads((folder / "captions.json").read_text(encoding="utf-8"))["photos"]:
        name, taken_on = photo["file"], date.fromisoformat(photo["date"])
        if MediaAsset.objects.filter(source_name=name).exists():
            continue
        if not (folder / name).exists():  # photos of people are kept out of the public repository
            report.notices.append(f"photo {name} is not in data/media; add it there to import it")
            continue
        position, *titles = ALBUMS[photo["album"]]
        album, _created = Album.objects.get_or_create(
            slug=photo["album"], defaults=_by_language("title", titles) | {"position": position})
        match = Match.objects.filter(starts_at__date=taken_on).first() if photo["album"] == POSTERS else None
        public = name in WITHOUT_PEOPLE or show_drafts
        alt, caption = photo["alt"], photo["caption"]
        MediaAsset.objects.create(
            source_name=name, title=alt["fr"], alt_text=alt["fr"], alt_en=alt["en"], alt_de=alt["de"], alt_fa=alt["fa"],
            **_by_language("caption", [caption[code] for code in LANGUAGES]),
            file=clean_image(SimpleUploadedFile(name, (folder / name).read_bytes())),
            album=album, match=match, taken_on=taken_on, is_public=public, on_home=name == HOME_PHOTO,
        )
        report.changes.append(f"photo {name}{'' if public else ' (hidden until the people shown agree)'}")
