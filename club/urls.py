from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"), path("matches/", views.match_list, name="match-list"),
    path("matches/<slug:slug>/", views.match_detail, name="match-detail"),
    path("matches/<slug:slug>/calendar/", views.calendar, name="calendar"),
    path("matches/<slug:slug>/poster/<str:kind>/", views.poster, name="poster"),
    path("media/assets/<int:pk>/", views.media_asset_file, name="media-asset-file"),
    path("contact/", views.contact, name="contact"), path("sitemap.xml", views.sitemap, name="sitemap"),
    path("players/", views.public_roster, name="public-roster"),
    path("dashboard/login/", views.dashboard_login, name="dashboard-login"), path("dashboard/logout/", views.dashboard_logout, name="dashboard-logout"), path("dashboard/two-factor/", views.dashboard_two_factor, name="dashboard-two-factor"), path("dashboard/two-factor/recovery-codes/", views.dashboard_recovery_codes, name="dashboard-recovery-codes"), path("dashboard/recover/", views.dashboard_recover, name="dashboard-recover"), path("dashboard/", views.dashboard, name="dashboard"),
    path("dashboard/matches/new/", views.dashboard_create_match, name="dashboard-create-match"), path("dashboard/matches/<uuid:pk>/score/", views.dashboard_score, name="dashboard-score"), path("dashboard/matches/<uuid:pk>/preview/<int:revision>/", views.dashboard_preview, name="dashboard-preview"),
    path("dashboard/club/edit/", views.dashboard_club_edit, name="dashboard-club-edit"),
    path("dashboard/stories/", views.dashboard_content, {"kind": "stories"}, name="dashboard-stories"), path("dashboard/media/", views.dashboard_content, {"kind": "media"}, name="dashboard-media"), path("dashboard/sponsors/", views.dashboard_content, {"kind": "sponsors"}, name="dashboard-sponsors"),
    path("dashboard/roster/", views.dashboard_roster, name="dashboard-roster"), path("dashboard/seasons/new/", views.dashboard_season_new, name="dashboard-season-new"), path("dashboard/players/new/", views.dashboard_player_new, name="dashboard-player-new"), path("dashboard/players/<int:pk>/edit/", views.dashboard_player_edit, name="dashboard-player-edit"), path("dashboard/team/edit/", views.dashboard_team_edit, name="dashboard-team-edit"), path("dashboard/venue/edit/", views.dashboard_venue_edit, name="dashboard-venue-edit"), path("dashboard/help/", views.dashboard_help, name="dashboard-help"), path("dashboard/memberships/new/", views.dashboard_membership_new, name="dashboard-membership-new"),
]
