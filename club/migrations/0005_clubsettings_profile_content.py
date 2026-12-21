from django.db import migrations, models


INTRO = {
    "intro_fr": "Nous sommes Afghan Volleyball Genève (AVG), une équipe de la communauté afghane de Genève. Notre équipe masculine évolue en 2L M régionale. Découvrez les joueurs, suivez les résultats et trouvez le chemin de la salle pour le prochain match. Nous serons heureux de vous voir au bord du terrain.",
    "intro_en": "We are Afghan Volleyball Genève (AVG), a team from Geneva's Afghan community. Our men's team plays in the regional 2L M division. Meet the players, follow the results and find the way to the venue for the next match. We would be delighted to see you courtside.",
    "intro_de": "Wir sind Afghan Volleyball Genève (AVG), ein Team aus der afghanischen Gemeinschaft in Genf. Unsere Herrenmannschaft spielt in der regionalen 2L M. Lernen Sie die Spieler kennen, verfolgen Sie die Resultate und finden Sie den Weg zur Halle für das nächste Spiel. Wir freuen uns, Sie am Spielfeldrand zu sehen.",
    "intro_fa": "ما افغان والیبال ژنو (AVG) هستیم؛ تیمی از جامعهٔ افغان‌های ژنو. تیم مردان ما در لیگ دستهٔ دوم منطقه بازی می‌کند. اینجا می‌توانید با بازیکنان آشنا شوید، نتیجهٔ بازی‌ها را ببینید و برای مسابقهٔ بعدی راه سالن را پیدا کنید. خوشحال می‌شویم کنار زمین ببینیمتان.",
}


def add_initial_profile(apps, schema_editor):
    ClubSettings = apps.get_model("club", "ClubSettings")
    club, _ = ClubSettings.objects.get_or_create(pk=1, defaults={"name": "Afghan Volleyball Genève", "short_name": "AVG"})
    changed = False
    for field, value in INTRO.items():
        if not getattr(club, field):
            setattr(club, field, value)
            changed = True
    if changed:
        club.save(update_fields=list(INTRO))


class Migration(migrations.Migration):
    dependencies = [("club", "0004_mediaasset_revision_mfarecoverycode")]

    operations = [
        migrations.AddField(model_name="clubsettings", name="intro_de", field=models.TextField(blank=True)),
        migrations.AddField(model_name="clubsettings", name="intro_en", field=models.TextField(blank=True)),
        migrations.AddField(model_name="clubsettings", name="intro_fa", field=models.TextField(blank=True)),
        migrations.AddField(model_name="clubsettings", name="intro_fr", field=models.TextField(blank=True)),
        migrations.AddField(model_name="clubsettings", name="logo", field=models.ImageField(blank=True, upload_to="club/")),
        migrations.RunPython(add_initial_profile, migrations.RunPython.noop),
    ]
