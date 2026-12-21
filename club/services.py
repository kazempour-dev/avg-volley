from django.core.exceptions import ValidationError
from .models import Match, MatchRevision, SetScore

def validate_match_result(match):
    scores = list(match.sets.all())
    if not 3 <= len(scores) <= 5:
        raise ValidationError("A completed volleyball match has three to five sets.")
    for score in scores: score.full_clean()
    home_wins = sum(s.home_score > s.away_score for s in scores)
    away_wins = len(scores) - home_wins
    if max(home_wins, away_wins) != 3:
        raise ValidationError("A completed match requires three winning sets.")
    if len(scores) == 5 and (home_wins, away_wins) not in ((3, 2), (2, 3)):
        raise ValidationError("Five sets must finish 3–2.")
    if len(scores) < 5 and min(home_wins, away_wins) > 1:
        raise ValidationError("Match ended before a team reached three wins.")


def validate_score_rows(rows):
    """Validate submitted numeric rows and return the shared derived set score."""
    if not 3 <= len(rows) <= 5:
        raise ValidationError("A completed volleyball match has three to five sets.")
    home_wins = away_wins = 0
    for number, pair in enumerate(rows, 1):
        home, away = int(pair[0]), int(pair[1])
        score = SetScore(number=number, home_score=home, away_score=away)
        score.full_clean(exclude=["match"])
        if home > away: home_wins += 1
        else: away_wins += 1
    if max(home_wins, away_wins) != 3 or (len(rows) == 5 and min(home_wins, away_wins) != 2):
        raise ValidationError("The result must end when one team reaches three sets (3–0, 3–1 or 3–2).")
    return home_wins, away_wins


def create_revision(match, rows, user, expected_version):
    from django.db import transaction
    with transaction.atomic():
        # Serialize two managers editing the same fixture. A stale browser
        # receives the domain error after the first transaction commits.
        match = Match.objects.select_for_update().get(pk=match.pk)
        if match.version != expected_version:
            raise ValidationError("This match was changed by another manager. Reload before saving.")
        home_sets, away_sets = validate_score_rows(rows)
        revision = MatchRevision.objects.create(match=match, number=match.revisions.count()+1, base_version=match.version, scores=rows, computed_home_sets=home_sets, computed_away_sets=away_sets, created_by=user)
        match.version += 1
        match.save(update_fields=["version", "updated_at"])
        return revision


def publish_revision(revision, expected_version):
    from django.db import transaction
    with transaction.atomic():
        match = Match.objects.select_for_update().get(pk=revision.match_id)
        if match.version != expected_version:
            raise ValidationError("This match was changed by another manager. Reload before publishing.")
        revision.is_published = True; revision.save(update_fields=["is_published"])
        match.published_revision = revision; match.published = True; match.status = match.Status.FINISHED; match.version += 1
        match.save(update_fields=["published_revision", "published", "status", "version", "updated_at"])
        return match
