"""Technical back office. Daily work happens in the panel (club/panel.py)."""
from django.contrib import admin

from .models import (
    AuditLog,
    ClubSettings,
    ClubStory,
    ContactRequest,
    Match,
    MediaAsset,
    Membership,
    Player,
    Season,
    Sponsor,
    Team,
    TrainingSession,
    Venue,
)


@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ("slug", "home_team", "away_team", "starts_at", "status", "published")
    list_filter = ("status", "published")
    # Scores and versions only change through club.services, which locks,
    # validates and logs them.
    readonly_fields = ("version", "published_revision")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "detail")
    list_filter = ("action",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


admin.site.register([
    ClubSettings, ClubStory, ContactRequest, MediaAsset, Membership, Player, Season, Sponsor, Team, TrainingSession, Venue,
])
