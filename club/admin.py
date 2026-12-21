from django.contrib import admin
from .models import AuditLog, ClubSettings, ClubStory, ContactRequest, Match, MediaAsset, Membership, Player, Season, SetScore, Sponsor, Team, Venue

class SetScoreInline(admin.TabularInline):
    model = SetScore
    extra = 0

@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ("slug", "home_team", "away_team", "starts_at", "status", "published")
    list_filter = ("status", "published")
    prepopulated_fields = {"slug": ("home_team", "away_team")}
    inlines = [SetScoreInline]

admin.site.register([ClubSettings, ContactRequest, Team, Venue, AuditLog, Season, Player, Membership, ClubStory, MediaAsset, Sponsor])
