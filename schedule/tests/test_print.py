from datetime import date, timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from schedule.models import EmployeeTeam, Team, TeamRole
from schedule.scheduling import _ordinal
from schedule.views import _build_schedule_rows

from ._helpers import login_as
from .factories import (
    make_company,
    make_employee,
    make_management_user,
    make_member_user,
    make_staff_user,
    make_team_role,
)

_LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}


def _make_manager(username="printmgr"):
    return make_management_user(username)


def _first_monday_of_june(year):
    """The Monday of the first week that overlaps June in `year`.

    Used by the range-label tests so the anchor date is a real Monday
    in June for whatever year the tests happen to run in.
    """
    d = date(year, 6, 1)
    return d + timedelta(days=(7 - d.weekday()) % 7)


@override_settings(CACHES=_LOCMEM_CACHES)
class PrintScheduleTests(TestCase):
    def setUp(self):
        self.client.force_login(_make_manager())
        role = make_team_role("Receptionist", order=20)
        make_employee(role=role)

    def test_anonymous_redirected_to_login(self):
        self.client.logout()
        resp = self.client.get(reverse("print_schedule"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/accounts/login/", resp.url)

    def test_staff_without_management_gets_403(self):
        self.client.logout()
        self.client.force_login(make_staff_user("printstaff"))
        resp = self.client.get(reverse("print_schedule"))
        self.assertEqual(resp.status_code, 403)

    def test_defaults_to_current_week_and_one_week(self):
        resp = self.client.get(reverse("print_schedule"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context["weeks"]), 1)
        today = timezone.localdate()
        this_monday = today - timedelta(days=today.weekday())
        self.assertEqual(resp.context["anchor"], this_monday)

    def test_weeks_param_respected(self):
        resp = self.client.get(reverse("print_schedule"), {"weeks": "3"})
        self.assertEqual(len(resp.context["weeks"]), 3)

    def test_weeks_param_clamped_high(self):
        resp = self.client.get(reverse("print_schedule"), {"weeks": "99"})
        self.assertEqual(len(resp.context["weeks"]), 4)

    def test_weeks_param_clamped_low(self):
        resp = self.client.get(reverse("print_schedule"), {"weeks": "0"})
        self.assertEqual(len(resp.context["weeks"]), 1)

    def test_weeks_param_invalid_falls_back_to_one(self):
        resp = self.client.get(reverse("print_schedule"), {"weeks": "abc"})
        self.assertEqual(len(resp.context["weeks"]), 1)

    def test_week_param_respected(self):
        resp = self.client.get(reverse("print_schedule"), {"week": "2026-06-03"})
        self.assertEqual(resp.context["anchor"], date(2026, 6, 1))

    def test_week_param_invalid_falls_back_to_current(self):
        resp = self.client.get(reverse("print_schedule"), {"week": "nonsense"})
        today = timezone.localdate()
        this_monday = today - timedelta(days=today.weekday())
        self.assertEqual(resp.context["anchor"], this_monday)

    def test_consecutive_weeks_are_ordered(self):
        resp = self.client.get(
            reverse("print_schedule"), {"week": "2026-06-01", "weeks": "3"}
        )
        anchors = [w["week_start"] for w in resp.context["weeks"]]
        self.assertEqual(
            anchors,
            [date(2026, 6, 1), date(2026, 6, 8), date(2026, 6, 15)],
        )

    def test_color_defaults_to_color_mode(self):
        resp = self.client.get(reverse("print_schedule"))
        self.assertEqual(resp.context["color_mode"], "color")

    def test_color_param_bw(self):
        resp = self.client.get(reverse("print_schedule"), {"color": "bw"})
        self.assertEqual(resp.context["color_mode"], "bw")

    def test_color_param_invalid_falls_back_to_color(self):
        resp = self.client.get(reverse("print_schedule"), {"color": "rainbow"})
        self.assertEqual(resp.context["color_mode"], "color")

    # ----- range label -----
    #
    # The label composes the first week's title with the short form of
    # the last week's title. `_week_title_for` appends a year suffix
    # only when the week's year differs from the current year, so
    # anchoring tests in the current year keeps the expected strings
    # stable across calendar rollovers.

    def test_range_label_single_week(self):
        anchor = _first_monday_of_june(timezone.localdate().year)
        resp = self.client.get(
            reverse("print_schedule"),
            {"week": anchor.isoformat(), "weeks": "1"},
        )
        self.assertEqual(
            resp.context["range_label"],
            f"Week of June {_ordinal(anchor.day)}",
        )

    def test_range_label_multi_week(self):
        anchor = _first_monday_of_june(timezone.localdate().year)
        end = anchor + timedelta(weeks=1)
        resp = self.client.get(
            reverse("print_schedule"),
            {"week": anchor.isoformat(), "weeks": "2"},
        )
        self.assertEqual(
            resp.context["range_label"],
            f"Week of June {_ordinal(anchor.day)} – June {_ordinal(end.day)}",
        )

    def test_paper_has_mode_class(self):
        resp = self.client.get(reverse("print_schedule"), {"color": "bw"})
        self.assertContains(resp, "mode-bw")


@override_settings(CACHES=_LOCMEM_CACHES)
class PrintRowOrderTests(TestCase):
    """The print rows must follow the same team/role order as the week API."""

    def setUp(self):
        self.company = make_company()
        self.today = timezone.localdate()
        self.week_start = self.today - timedelta(days=self.today.weekday())

    def _team(self, name, order):
        return Team.objects.create(company=self.company, name=name, display_order=order)

    def _emp(self, email, team=None, role=None, **kwargs):
        emp = make_employee(
            company=self.company, with_pattern=True, email=email, **kwargs
        )
        if team is not None:
            EmployeeTeam.objects.create(
                employee=emp,
                team=team,
                role=role,
                is_default=True,
                valid_from=self.today,
            )
        return emp

    def _order(self, **kwargs):
        rows, _ = _build_schedule_rows(self.week_start, self.company, **kwargs)
        return [r["employee"].pk for r in rows]

    def test_rows_follow_team_order_unassigned_last(self):
        kitchen = self._team("Kitchen", 20)
        front = self._team("Front", 10)
        unassigned = self._emp("u@x.com")  # created first on purpose
        k = self._emp("k@x.com", team=kitchen)
        f = self._emp("f@x.com", team=front)
        self.assertEqual(self._order(), [f.pk, k.pk, unassigned.pk])

    def test_rows_follow_role_order_within_team(self):
        team = self._team("Kitchen", 10)
        chef = TeamRole.objects.create(team=team, name="Chef", display_order=20)
        cook = TeamRole.objects.create(team=team, name="Cook", display_order=10)
        e_none = self._emp("none@x.com", team=team)  # created first on purpose
        e_chef = self._emp("chef@x.com", team=team, role=chef)
        e_cook = self._emp("cook@x.com", team=team, role=cook)
        self.assertEqual(self._order(), [e_cook.pk, e_chef.pk, e_none.pk])

    def test_ties_keep_start_date_order(self):
        # Same team, no roles: the stable sort preserves start-date order.
        team = self._team("Kitchen", 10)
        later = self._emp(
            "later@x.com", team=team, start_date=self.today - timedelta(days=30)
        )
        earlier = self._emp(
            "earlier@x.com", team=team, start_date=self.today - timedelta(days=90)
        )
        self.assertEqual(self._order(), [earlier.pk, later.pk])

    def test_single_employee_path_still_works(self):
        team = self._team("Kitchen", 10)
        self._emp("a@x.com", team=team)
        target = self._emp("b@x.com", team=team)
        self.assertEqual(self._order(employee_pk=target.pk), [target.pk])

    def test_print_page_rows_follow_team_order(self):
        manager = make_management_user("printorder", company=self.company)
        login_as(self.client, manager, self.company)
        kitchen = self._team("Kitchen", 20)
        front = self._team("Front", 10)
        unassigned = self._emp("u@x.com")  # created first on purpose
        k = self._emp("k@x.com", team=kitchen)
        f = self._emp("f@x.com", team=front)

        resp = self.client.get(reverse("print_schedule"))

        self.assertEqual(resp.status_code, 200)
        rows = resp.context["weeks"][0]["rows"]
        self.assertEqual([r["employee"].pk for r in rows], [f.pk, k.pk, unassigned.pk])


@override_settings(CACHES=_LOCMEM_CACHES)
class QRCodeTests(TestCase):
    def setUp(self):
        self.client.force_login(_make_manager())

    def test_requires_auth(self):
        self.client.logout()
        resp = self.client.get(reverse("qr_code"))
        self.assertEqual(resp.status_code, 302)

    def test_returns_svg(self):
        resp = self.client.get(reverse("qr_code"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "image/svg+xml")
        self.assertIn(b"<svg", resp.content[:200])

    def test_staff_with_view_shift_can_view(self):
        """SEC-006: qr_code is permission-only — no Management layer.

        Policy decision logged in SECURITY_SWEEP.md: qr_code gets
        `permission_required` per "every view has a perm" but not
        `company_admin_required` and the permission (it's a login URL,
        no data).
        """
        self.client.logout()
        self.client.force_login(make_staff_user("qrstaff"))
        resp = self.client.get(reverse("qr_code"))
        self.assertEqual(resp.status_code, 200)

    def test_user_without_view_shift_gets_403(self):
        user = make_member_user()
        self.client.force_login(user)
        resp = self.client.get(reverse("qr_code"))
        self.assertEqual(resp.status_code, 403)


@override_settings(CACHES=_LOCMEM_CACHES)
class HomePrintButtonTests(TestCase):
    def test_management_sees_print_button(self):
        self.client.force_login(_make_manager("homeprint"))
        resp = self.client.get(reverse("home"))
        self.assertContains(resp, "print-modal")

    def test_non_management_does_not_see_print_button(self):
        self.client.force_login(make_staff_user("noprint"))
        resp = self.client.get(reverse("home"))
        self.assertNotContains(resp, "print-modal")
