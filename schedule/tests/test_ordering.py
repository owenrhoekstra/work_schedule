"""Tests for schedule.ordering (shared display_order helpers)."""

from datetime import date

from django.test import TestCase

from schedule.models import Company, Team, TeamRole
from schedule.ordering import move_to_position, next_display_order


class OrderingHelperTests(TestCase):
    def setUp(self):
        company = Company.objects.create(
            name="Acme", slug="acme", cycle_epoch=date(2026, 1, 5)
        )
        self.team = Team.objects.create(company=company, name="Kitchen")
        self.other_team = Team.objects.create(company=company, name="Front")

    def _role(self, name, order, team=None):
        return TeamRole.objects.create(
            team=team or self.team, name=name, display_order=order
        )

    def _ordered(self):
        return list(self.team.team_roles.order_by("display_order", "name"))

    def _names(self):
        return [r.name for r in self._ordered()]

    def _move(self, role, position):
        move_to_position(self.team, self.team.team_roles, role, position)

    # --- move_to_position --------------------------------------------

    def test_move_up(self):
        self._role("A", 10), self._role("B", 20)
        c = self._role("C", 30)
        self._move(c, 0)
        self.assertEqual(self._names(), ["C", "A", "B"])

    def test_move_down(self):
        a = self._role("A", 10)
        self._role("B", 20), self._role("C", 30)
        self._move(a, 2)
        self.assertEqual(self._names(), ["B", "C", "A"])

    def test_position_past_end_clamps_to_last(self):
        a = self._role("A", 10)
        self._role("B", 20)
        self._move(a, 99)
        self.assertEqual(self._names(), ["B", "A"])

    def test_negative_position_clamps_to_first(self):
        self._role("A", 10)
        b = self._role("B", 20)
        self._move(b, -3)
        self.assertEqual(self._names(), ["B", "A"])

    def test_renumbers_in_steps_of_ten_and_closes_gaps(self):
        self._role("A", 10), self._role("B", 55)
        c = self._role("C", 90)
        self._move(c, 1)
        self.assertEqual(
            [(r.name, r.display_order) for r in self._ordered()],
            [("A", 10), ("C", 20), ("B", 30)],
        )

    def test_all_zero_ties_resolve_by_name_then_move(self):
        self._role("A", 0), self._role("B", 0)
        c = self._role("C", 0)
        self.assertEqual(self._names(), ["A", "B", "C"])
        self._move(c, 0)
        self.assertEqual(self._names(), ["C", "A", "B"])

    def test_move_to_current_position_is_stable(self):
        self._role("A", 10)
        b = self._role("B", 20)
        self._move(b, 1)
        self.assertEqual(self._names(), ["A", "B"])

    def test_move_does_not_touch_other_team(self):
        self._role("A", 10)
        b = self._role("B", 20)
        foreign = self._role("X", 77, team=self.other_team)
        self._move(b, 0)
        foreign.refresh_from_db()
        self.assertEqual(foreign.display_order, 77)

    # --- next_display_order ------------------------------------------

    def test_next_display_order_empty_is_ten(self):
        self.assertEqual(next_display_order(self.team.team_roles), 10)

    def test_next_display_order_is_max_plus_ten(self):
        self._role("A", 10), self._role("B", 45)
        self.assertEqual(next_display_order(self.team.team_roles), 55)

    def test_next_display_order_ignores_other_teams(self):
        self._role("A", 10)
        self._role("X", 500, team=self.other_team)
        self.assertEqual(next_display_order(self.team.team_roles), 20)
