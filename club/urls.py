from django.urls import path

from .views import account, accounts, feeds, panel, public

public_patterns = [
    path("", public.home, name="home"),
    path("matches/", public.match_list, name="match-list"),
    path("matches/<slug:slug>/", public.match_detail, name="match-detail"),
    path("matches/<slug:slug>/calendar/", feeds.match_calendar, name="calendar"),
    path("matches/<slug:slug>/poster/<str:kind>/", feeds.poster, name="poster"),
    path("standings/", public.standings, name="standings"),
    path("gallery/", public.gallery, name="gallery"),
    path("partners/", public.partners, name="partners"),
    path("join/", public.join, name="join"),
    path("documents/<slug:slug>/", public.document, name="document"),
    path("players/", public.players, name="public-roster"),
    path("training/", public.trainings, name="trainings"),
    path("news/", public.story_list, name="story-list"),
    path("news/<int:pk>/", public.story_detail, name="story-detail"),
    path("club/", public.club, name="club"),
    path("contact/", public.contact, name="contact"),
    path("media/assets/<int:pk>/", feeds.media_asset_file, name="media-asset-file"),
    path("calendar.ics", feeds.season_calendar, name="season-calendar"),
    path("sitemap.xml", feeds.sitemap, name="sitemap"),
    path("robots.txt", feeds.robots, name="robots"),
]

panel_patterns = [
    path("dashboard/login/", account.sign_in, name="dashboard-login"),
    path("dashboard/logout/", account.sign_out, name="dashboard-logout"),
    path("dashboard/two-factor/", account.two_factor, name="dashboard-two-factor"),
    path("dashboard/two-factor/recovery-codes/", account.recovery_codes, name="dashboard-recovery-codes"),
    path("dashboard/recover/", account.recover, name="dashboard-recover"),
    path("dashboard/access/<uidb64>/<token>/", account.AccessView.as_view(), name="dashboard-access"),
    path("dashboard/account/", account.my_account, name="dashboard-account"),
    path("dashboard/account/recovery-codes/", account.renew_recovery_codes, name="dashboard-renew-codes"),
    path("dashboard/accounts/", accounts.account_list, name="dashboard-accounts"),
    path("dashboard/accounts/link/", accounts.account_link, name="dashboard-account-link"),
    path("dashboard/accounts/<int:pk>/", accounts.account_change, name="dashboard-account-change"),
    path("dashboard/", panel.overview, name="dashboard"),
    path("dashboard/history/", panel.history, name="dashboard-history"),
    path("dashboard/help/", panel.guide, name="dashboard-help"),
    path("dashboard/matches/", panel.matches, name="dashboard-matches"),
    path("dashboard/matches/sync/", panel.match_sync, name="dashboard-match-sync"),
    path("dashboard/matches/new/", panel.match_create, name="dashboard-create-match"),
    path("dashboard/matches/<uuid:pk>/edit/", panel.match_edit, name="dashboard-match-edit"),
    path("dashboard/matches/<uuid:pk>/score/", panel.match_score, name="dashboard-score"),
    path("dashboard/matches/<uuid:pk>/preview/<int:revision>/", panel.match_preview, name="dashboard-preview"),
    path("dashboard/club/edit/", panel.club_edit, name="dashboard-club-edit"),
    path("dashboard/inbox/", panel.inbox, name="dashboard-inbox"),
    path("dashboard/inbox/<int:pk>/toggle/", panel.inbox_toggle, name="dashboard-inbox-toggle"),
    # Generic pages last: "matches", "club" and "inbox" have their own views.
    path("dashboard/<slug:kind>/", panel.resource_list, name="dashboard-resource"),
    path("dashboard/<slug:kind>/new/", panel.resource_edit, name="dashboard-resource-new"),
    path("dashboard/<slug:kind>/<int:pk>/edit/", panel.resource_edit, name="dashboard-resource-edit"),
    path("dashboard/<slug:kind>/<int:pk>/delete/", panel.resource_delete, name="dashboard-resource-delete"),
]

urlpatterns = public_patterns + panel_patterns
