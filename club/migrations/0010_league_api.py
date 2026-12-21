import datetime

from django.db import migrations, models


def keep_summary_date(apps, schema_editor):
    """The summary was valid up to the date of the hand-copied table."""
    season = apps.get_model("club", "Season").objects.filter(active=True).first()
    if season and season.standings_as_of:
        apps.get_model("club", "SiteText").objects.filter(key="season_summary").update(updated_on=season.standings_as_of)


class Migration(migrations.Migration):

    dependencies = [
        ("club", "0009_message_retention"),
    ]

    operations = [
        migrations.CreateModel(
            name="LeagueSync",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("checked_at", models.DateTimeField(null=True)),
                ("succeeded_at", models.DateTimeField(null=True)),
                ("source", models.CharField(blank=True, choices=[("api", "API"), ("calendar", "Calendar")], max_length=10)),
                ("error", models.CharField(blank=True, max_length=255)),
                ("notices", models.JSONField(default=list)),
            ],
        ),
        migrations.AddField(
            model_name="team",
            name="league_id",
            field=models.PositiveIntegerField(blank=True, editable=False, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="sitetext",
            name="updated_on",
            field=models.DateField(auto_now=True, default=datetime.date(2026, 12, 21)),
            preserve_default=False,
        ),
        migrations.RunPython(keep_summary_date, migrations.RunPython.noop),
    ]
