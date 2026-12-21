from django.core.exceptions import ValidationError
from django.utils.translation import override

from ..forms.panel import ScoreForm
from ..models import AuditLog, SetScore
from ..presentation import status_label
from ..services import create_revision, publish_revision, validate_score_rows
from .base import FIVE_SETS, STRAIGHT_SETS, ClubTestCase


def score_data(rows, version=1):
    data = {"version": version}
    for number, (home, away) in enumerate(rows, 1):
        data |= {f"home_{number}": home, f"away_{number}": away}
    return data


class ScoringRuleTests(ClubTestCase):
    def test_set_scores_follow_the_rules(self):
        cases = {
            (1, 25, 23): True, (1, 25, 0): True, (1, 31, 29): True, (5, 15, 13): True, (5, 17, 15): True,
            (1, 25, 24): False, (1, 40, 10): False, (1, 24, 20): False, (1, 25, 25): False, (5, 25, 20): False,
        }
        for (number, home, away), valid in cases.items():
            with self.subTest(number=number, home=home, away=away):
                score = SetScore(number=number, home_score=home, away_score=away)
                if valid:
                    score.full_clean(exclude=["match"])
                else:
                    with self.assertRaises(ValidationError):
                        score.full_clean(exclude=["match"])

    def test_match_ends_at_three_won_sets(self):
        self.assertEqual(validate_score_rows(FIVE_SETS), (3, 2))
        self.assertEqual(validate_score_rows(STRAIGHT_SETS), (3, 0))
        for rows in (FIVE_SETS[:4], FIVE_SETS[:2], STRAIGHT_SETS + [[20, 25]]):
            with self.subTest(rows=rows), self.assertRaises(ValidationError):
                validate_score_rows(rows)


class ScoreFormTests(ClubTestCase):
    def test_error_stays_on_the_edited_set_in_persian(self):
        with override("fa"):
            form = ScoreForm(score_data([[25, 24], [25, 20], [25, 21]]))
            self.assertFalse(form.is_valid())
            self.assertIn("ست 1", " ".join(form.errors["home_1"]))
        self.assertEqual(form.data["away_1"], 24)

    def test_labels_follow_the_language(self):
        with override("fa"):
            self.assertIn("میزبان", ScoreForm().fields["home_1"].label)
        with override("fr"):
            self.assertIn("Extérieur", ScoreForm().fields["away_1"].label)

    def test_a_skipped_set_is_refused(self):
        data = score_data([[25, 20], [20, 25], [25, 20]]) | {"home_5": 15, "away_5": 10}
        self.assertIn("home_5", ScoreForm(data).errors)


class RevisionTests(ClubTestCase):
    def test_draft_stays_private_until_published(self):
        first = self.publish(self.match, FIVE_SETS)
        draft = create_revision(self.match, STRAIGHT_SETS, None, self.match.version)
        self.match.refresh_from_db()
        self.assertEqual(self.match.published_revision, first)
        self.assertEqual(self.match.result.away_sets, 2)
        publish_revision(draft, self.match.version)
        self.match.refresh_from_db()
        self.assertEqual(self.match.result.away_sets, 0)

    def test_stale_editor_is_rejected(self):
        old_version = self.match.version
        create_revision(self.match, FIVE_SETS, None, old_version)
        with self.assertRaises(ValidationError):
            create_revision(self.match, STRAIGHT_SETS, None, old_version)

    def test_published_revision_wins_over_legacy_sets(self):
        SetScore.objects.create(match=self.match, number=1, home_score=10, away_score=25)
        self.publish(self.match, STRAIGHT_SETS)
        self.assertEqual(self.match.result.sets[0], (25, 17))

    def test_legacy_sets_still_produce_a_result(self):
        self.match.status = "finished"
        self.match.save()
        for number in (1, 2, 3):
            SetScore.objects.create(match=self.match, number=number, home_score=25, away_score=20)
        self.assertEqual((self.match.result.home_sets, self.match.result.away_sets), (3, 0))

    def test_outcome_is_seen_from_the_club_side(self):
        self.publish(self.match, STRAIGHT_SETS)
        self.assertIs(self.match.avg_won, True)
        away = self.make_match("away", -3, home_team=self.other, away_team=self.avg)
        self.publish(away, STRAIGHT_SETS)
        self.assertIs(away.avg_won, False)

    def test_publication_is_logged(self):
        self.publish(self.match, STRAIGHT_SETS)
        self.assertTrue(AuditLog.objects.filter(action="score.publish", match=self.match).exists())

    def test_status_labels_in_every_language(self):
        expected = {"fr": "Terminé", "en": "Finished", "de": "Beendet", "fa": "پایان‌یافته"}
        for language, label in expected.items():
            self.assertEqual(status_label("finished", language), label)
        self.assertEqual(status_label("cancelled", "fa"), "لغوشده")
