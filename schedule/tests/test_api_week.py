"""Tests for GET /api/v1/schedule/week/."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from schedule.models import (
    EmployeeTeam,
    Team,
    TeamMembership,
    TeamRole,
)
from schedule.tests._helpers import login_as
from schedule.tests.factories import (
    make_company,
    make_employee,
    make_management_user,
    make_viewer_user,
)

User = get_user_model()


def _make_employee_on_team(
    company, team, *, user=None, email, show_team_schedules=True, with_pattern=True
):
    emp = make_employee(
        company=company,
        with_pattern=with_pattern,
        email=email,
        show_team_schedules=show_team_schedules,
        user=user,
    )
    EmployeeTeam.objects.create(
        employee=emp, team=team, valid_from=timezone.localdate()
    )
    return emp


class WeekEndpointTests(TestCase):
    def setUp(self):
        self.company = make_company()
        self.admin = make_management_user(company=self.company)
        self.admin_emp = make_employee(
            company=self.company,
            user=self.admin,
            with_pattern=True,
            email="admin@x.com",
        )
        self.today = timezone.localdate()

    # ---- Auth ----------------------------------------------------------

    def test_anonymous_returns_401(self):
        response = self.client.get("/api/v1/schedule/week/")
        self.assertEqual(response.status_code, 401)

    # ---- me scope ------------------------------------------------------

    def test_me_scope_returns_self(self):
        login_as(self.client, self.admin, self.company)
        response = self.client.get("/api/v1/schedule/week/?scope=me")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["scope"], "me")
        self.assertEqual(len(data["employees"]), 1)
        self.assertEqual(data["employees"][0]["id"], str(self.admin_emp.id))

    def test_me_scope_without_employee_403(self):
        lonely = make_viewer_user(company=self.company)
        login_as(self.client, lonely, self.company)
        response = self.client.get("/api/v1/schedule/week/?scope=me")
        self.assertEqual(response.status_code, 403)

    # ---- company scope -------------------------------------------------

    def test_company_scope_by_admin_returns_all(self):
        other_emp = make_employee(
            company=self.company, with_pattern=True, email="other@x.com"
        )
        login_as(self.client, self.admin, self.company)
        response = self.client.get("/api/v1/schedule/week/?scope=company")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        ids = {e["id"] for e in data["employees"]}
        self.assertIn(str(self.admin_emp.id), ids)
        self.assertIn(str(other_emp.id), ids)

    def test_company_scope_by_member_without_flag_403(self):
        member = make_viewer_user(company=self.company)
        make_employee(
            company=self.company, user=member, with_pattern=True, email="m@x.com"
        )
        login_as(self.client, member, self.company)
        response = self.client.get("/api/v1/schedule/week/?scope=company")
        self.assertEqual(response.status_code, 403)

    def test_company_scope_by_member_with_flag_returns_all(self):
        self.company.allow_member_view_all = True
        self.company.save()
        member = make_viewer_user(company=self.company)
        emp = make_employee(
            company=self.company, user=member, with_pattern=True, email="m@x.com"
        )
        login_as(self.client, member, self.company)
        response = self.client.get("/api/v1/schedule/week/?scope=company")
        self.assertEqual(response.status_code, 200)
        ids = {e["id"] for e in response.json()["employees"]}
        self.assertIn(str(emp.id), ids)
        self.assertIn(str(self.admin_emp.id), ids)

    # ---- team scope ----------------------------------------------------

    def test_team_scope_member_with_flag_returns_team_roster(self):
        team = Team.objects.create(
            company=self.company, name="Kitchen", allow_member_view_all=True
        )
        member = make_viewer_user(company=self.company, username="kitchen-member")
        emp = _make_employee_on_team(self.company, team, user=member, email="km@x.com")
        peer = _make_employee_on_team(
            self.company,
            team,
            email="kp@x.com",
        )
        login_as(self.client, member, self.company)
        response = self.client.get("/api/v1/schedule/week/?scope=team")
        self.assertEqual(response.status_code, 200)
        ids = {e["id"] for e in response.json()["employees"]}
        self.assertIn(str(emp.id), ids)
        self.assertIn(str(peer.id), ids)
        self.assertNotIn(str(self.admin_emp.id), ids)  # not on team

    def test_team_scope_member_without_flag_403(self):
        team = Team.objects.create(
            company=self.company, name="Kitchen", allow_member_view_all=False
        )
        member = make_viewer_user(company=self.company)
        _make_employee_on_team(self.company, team, user=member, email="km@x.com")
        login_as(self.client, member, self.company)
        response = self.client.get("/api/v1/schedule/week/?scope=team")
        self.assertEqual(response.status_code, 403)

    def test_team_scope_show_team_schedules_false_403(self):
        team = Team.objects.create(
            company=self.company, name="Kitchen", allow_member_view_all=True
        )
        member = make_viewer_user(company=self.company)
        _make_employee_on_team(
            self.company,
            team,
            user=member,
            email="km@x.com",
            show_team_schedules=False,
        )
        login_as(self.client, member, self.company)
        response = self.client.get("/api/v1/schedule/week/?scope=team")
        self.assertEqual(response.status_code, 403)

    def test_team_scope_team_admin_without_flag_returns_roster(self):
        team = Team.objects.create(
            company=self.company, name="Kitchen", allow_member_view_all=False
        )
        admin_user = make_viewer_user(company=self.company, username="team-admin")
        TeamMembership.objects.create(
            user=admin_user, team=team, role="admin", valid_from=timezone.localdate()
        )
        member_emp = _make_employee_on_team(self.company, team, email="km@x.com")
        login_as(self.client, admin_user, self.company)
        response = self.client.get("/api/v1/schedule/week/?scope=team")
        self.assertEqual(response.status_code, 200)
        ids = {e["id"] for e in response.json()["employees"]}
        self.assertIn(str(member_emp.id), ids)

    def test_employee_row_includes_team_and_role(self):
        from schedule.models import EmployeeTeam, Team, TeamRole

        team = Team.objects.create(company=self.company, name="Kitchen")
        role = TeamRole.objects.create(team=team, name="Head Chef")
        EmployeeTeam.objects.create(
            employee=self.admin_emp,
            team=team,
            role=role,
            is_default=True,
            valid_from=self.today,
        )

        login_as(self.client, self.admin, self.company)
        data = self.client.get("/api/v1/schedule/week/?scope=me").json()

        row = data["employees"][0]
        self.assertEqual(row["team_name"], "Kitchen")
        self.assertEqual(row["team_role_name"], "Head Chef")

    def test_employee_without_team_has_null_team_fields(self):
        # self.admin_emp has no EmployeeTeam assignment.
        login_as(self.client, self.admin, self.company)
        data = self.client.get("/api/v1/schedule/week/?scope=me").json()
        row = data["employees"][0]
        self.assertIsNone(row["team_name"])
        self.assertIsNone(row["team_role_name"])

    # ---- shape ---------------------------------------------------------

    def test_cells_shape_and_total_minutes(self):
        login_as(self.client, self.admin, self.company)
        data = self.client.get("/api/v1/schedule/week/?scope=me").json()
        cells = data["employees"][0]["cells"]
        self.assertEqual(len(cells), 6)
        for cell in cells:
            self.assertIn(
                cell["kind"],
                {
                    "default",
                    "override",
                    "off_override",
                    "day_override",
                    "not_employed",
                    "none",
                },
            )
            self.assertIn("start", cell)
            self.assertIn("end", cell)
        # make_employee(with_pattern=True) creates an empty pattern, so
        # every cell is kind="none" and total is 0.
        self.assertEqual(data["employees"][0]["total_minutes"], 0)

    def test_week_ref_contains_navigation(self):
        login_as(self.client, self.admin, self.company)
        data = self.client.get("/api/v1/schedule/week/?scope=me").json()
        week = data["week"]
        for key in ("start", "title", "prev", "next", "is_current", "can_go_back"):
            self.assertIn(key, week)

    def test_invalid_week_400(self):
        login_as(self.client, self.admin, self.company)
        response = self.client.get("/api/v1/schedule/week/?week=not-a-date")
        self.assertEqual(response.status_code, 400)

    def test_unknown_scope_400(self):
        login_as(self.client, self.admin, self.company)
        response = self.client.get("/api/v1/schedule/week/?scope=bogus")
        self.assertEqual(response.status_code, 400)

    # ---- viewer_can ----------------------------------------------------

    def test_viewer_can_admin(self):
        login_as(self.client, self.admin, self.company)
        data = self.client.get("/api/v1/schedule/week/?scope=company").json()
        self.assertTrue(data["viewer_can"]["can_add_shift"])
        self.assertTrue(data["viewer_can"]["can_delete_shift"])
        self.assertTrue(data["viewer_can"]["change_employee_day_override"])
        self.assertTrue(data["viewer_can"]["change_day_override"])
        self.assertTrue(data["viewer_can"]["add_employee"])
        self.assertTrue(data["viewer_can"]["print"])

    def test_viewer_can_employee_all_false(self):
        member = make_viewer_user(company=self.company)
        make_employee(
            company=self.company, user=member, with_pattern=True, email="m@x.com"
        )
        login_as(self.client, member, self.company)
        data = self.client.get("/api/v1/schedule/week/?scope=me").json()
        self.assertFalse(data["viewer_can"]["can_add_shift"])
        self.assertFalse(data["viewer_can"]["can_delete_shift"])
        self.assertFalse(data["viewer_can"]["change_employee_day_override"])
        self.assertFalse(data["viewer_can"]["change_day_override"])
        self.assertFalse(data["viewer_can"]["add_employee"])
        self.assertFalse(data["viewer_can"]["print"])

    def test_team_admin_with_show_team_schedules_false_still_sees_admin_team_only(self):
        # Team A: user is admin (via TeamMembership), allow_member_view_all=False.
        # Team B: user is a member (via EmployeeTeam), allow_member_view_all=True,
        #         but their own show_team_schedules=False.
        # Expected: user sees team A's roster, NOT team B's.
        team_a = Team.objects.create(
            company=self.company, name="Admin Team", allow_member_view_all=False
        )
        team_b = Team.objects.create(
            company=self.company, name="Member Team", allow_member_view_all=True
        )
        admin_user = make_viewer_user(company=self.company, username="mixed-admin")
        TeamMembership.objects.create(
            user=admin_user, team=team_a, role="admin", valid_from=timezone.localdate()
        )
        _make_employee_on_team(
            self.company,
            team_b,
            user=admin_user,
            email="ma@x.com",
            show_team_schedules=False,
        )
        team_a_member = _make_employee_on_team(self.company, team_a, email="tam@x.com")
        team_b_peer = _make_employee_on_team(self.company, team_b, email="tbp@x.com")

        login_as(self.client, admin_user, self.company)
        response = self.client.get("/api/v1/schedule/week/?scope=team")
        self.assertEqual(response.status_code, 200)
        ids = {e["id"] for e in response.json()["employees"]}
        self.assertIn(str(team_a_member.id), ids)  # admin team visible
        self.assertNotIn(str(team_b_peer.id), ids)  # member team blocked

    def test_team_scope_scopes_to_selected_team(self):
        # Two teams, user is admin of both, session selects team A.
        # Roster must show ONLY team A's members.
        team_a = Team.objects.create(
            company=self.company, name="Kitchen", allow_member_view_all=True
        )
        team_b = Team.objects.create(
            company=self.company, name="Front", allow_member_view_all=True
        )
        member_a = _make_employee_on_team(self.company, team_a, email="a@x.com")
        member_b = _make_employee_on_team(self.company, team_b, email="b@x.com")
        TeamMembership.objects.create(
            user=self.admin, team=team_a, role="admin", valid_from=timezone.localdate()
        )
        TeamMembership.objects.create(
            user=self.admin, team=team_b, role="admin", valid_from=timezone.localdate()
        )

        login_as(self.client, self.admin, self.company, team=team_a)
        data = self.client.get("/api/v1/schedule/week/?scope=team").json()
        ids = {e["id"] for e in data["employees"]}
        self.assertIn(str(member_a.id), ids)
        self.assertNotIn(str(member_b.id), ids)

    def test_team_scope_without_session_team_returns_union(self):
        team_a = Team.objects.create(
            company=self.company, name="Kitchen", allow_member_view_all=True
        )
        team_b = Team.objects.create(
            company=self.company, name="Front", allow_member_view_all=True
        )
        member_a = _make_employee_on_team(self.company, team_a, email="a@x.com")
        member_b = _make_employee_on_team(self.company, team_b, email="b@x.com")
        TeamMembership.objects.create(
            user=self.admin, team=team_a, role="admin", valid_from=timezone.localdate()
        )
        TeamMembership.objects.create(
            user=self.admin, team=team_b, role="admin", valid_from=timezone.localdate()
        )

        login_as(self.client, self.admin, self.company)  # no team session
        data = self.client.get("/api/v1/schedule/week/?scope=team").json()
        ids = {e["id"] for e in data["employees"]}
        self.assertIn(str(member_a.id), ids)
        self.assertIn(str(member_b.id), ids)

    # sorting --------------------------------------

    def test_employees_sorted_by_start_date(self):
        # Two employees with distinct start dates; the earlier-started
        # employee sorts first. Both are unassigned, so they tie on team and
        # role, and the stable sort keeps the original start-date order.
        later = make_employee(
            company=self.company,
            with_pattern=True,
            email="later@x.com",
            start_date=self.today - timedelta(days=30),
        )
        earlier = make_employee(
            company=self.company,
            with_pattern=True,
            email="earlier@x.com",
            start_date=self.today - timedelta(days=90),
        )
        login_as(self.client, self.admin, self.company)
        data = self.client.get("/api/v1/schedule/week/?scope=company").json()
        ids = [e["id"] for e in data["employees"]]
        self.assertLess(ids.index(str(earlier.id)), ids.index(str(later.id)))

    # ---- team / role ordering -------------------------------------------

    def _mk_team(self, name, order):
        return Team.objects.create(company=self.company, name=name, display_order=order)

    def _emp_on(self, team, email, role=None):
        emp = _make_employee_on_team(self.company, team, email=email)
        if role is not None:
            EmployeeTeam.objects.filter(employee=emp, team=team).update(
                role=role, is_default=True
            )
        return emp

    def _company_rows(self):
        login_as(self.client, self.admin, self.company)
        return self.client.get("/api/v1/schedule/week/?scope=company").json()[
            "employees"
        ]

    def _row_ids(self, rows):
        return [r["id"] for r in rows]

    def test_sorted_by_team_display_order_unassigned_last(self):
        kitchen = self._mk_team("Kitchen", 10)
        front = self._mk_team("Front", 20)
        k = self._emp_on(kitchen, "k@x.com")  # created first on purpose
        f = self._emp_on(front, "f@x.com")
        rows = self._company_rows()
        self.assertEqual(
            self._row_ids(rows),
            [str(k.id), str(f.id), str(self.admin_emp.id)],
        )

    def test_equal_team_orders_sort_by_team_name(self):
        kitchen = self._mk_team("Kitchen", 0)
        front = self._mk_team("Front", 0)
        k = self._emp_on(kitchen, "k@x.com")
        f = self._emp_on(front, "f@x.com")
        rows = self._company_rows()
        self.assertEqual(
            self._row_ids(rows),
            [str(f.id), str(k.id), str(self.admin_emp.id)],
        )

    def test_within_team_sorted_by_role_order_unroled_last(self):
        team = self._mk_team("Kitchen", 10)
        chef = TeamRole.objects.create(team=team, name="Chef", display_order=20)
        cook = TeamRole.objects.create(team=team, name="Cook", display_order=10)
        e_none = self._emp_on(team, "none@x.com")  # created first on purpose
        e_chef = self._emp_on(team, "chef@x.com", role=chef)
        e_cook = self._emp_on(team, "cook@x.com", role=cook)
        rows = self._company_rows()
        self.assertEqual(
            self._row_ids(rows),
            [str(e_cook.id), str(e_chef.id), str(e_none.id), str(self.admin_emp.id)],
        )

    def test_role_order_does_not_leak_across_teams(self):
        # Team order wins even when the later team's role has a lower
        # display_order than the earlier team's.
        team_a = self._mk_team("A", 10)
        team_b = self._mk_team("B", 20)
        role_a = TeamRole.objects.create(team=team_a, name="Late", display_order=90)
        role_b = TeamRole.objects.create(team=team_b, name="Early", display_order=10)
        e_b = self._emp_on(team_b, "b@x.com", role=role_b)
        e_a = self._emp_on(team_a, "a@x.com", role=role_a)
        rows = self._company_rows()
        self.assertEqual(
            self._row_ids(rows)[:2],
            [str(e_a.id), str(e_b.id)],
        )

    def test_multi_team_employee_grouped_under_default_team(self):
        team_a = self._mk_team("A", 10)
        team_b = self._mk_team("B", 20)
        team_c = self._mk_team("C", 30)
        multi = self._emp_on(team_a, "multi@x.com")  # non-default link to A
        EmployeeTeam.objects.create(
            employee=multi, team=team_c, is_default=True, valid_from=self.today
        )
        only_b = self._emp_on(team_b, "b@x.com")
        rows = self._company_rows()
        # If multi were grouped under A they would come first.
        self.assertEqual(
            self._row_ids(rows)[:2],
            [str(only_b.id), str(multi.id)],
        )

    def test_row_includes_team_and_role_order_values(self):
        team = self._mk_team("Kitchen", 30)
        role = TeamRole.objects.create(team=team, name="Chef", display_order=20)
        EmployeeTeam.objects.create(
            employee=self.admin_emp,
            team=team,
            role=role,
            is_default=True,
            valid_from=self.today,
        )
        login_as(self.client, self.admin, self.company)
        row = self.client.get("/api/v1/schedule/week/?scope=me").json()["employees"][0]
        self.assertEqual(row["team_order"], 30)
        self.assertEqual(row["team_role_order"], 20)

    def test_order_fields_null_when_unassigned_or_roleless(self):
        team = self._mk_team("Kitchen", 30)
        roleless = self._emp_on(team, "r@x.com")
        rows = {r["id"]: r for r in self._company_rows()}
        unassigned = rows[str(self.admin_emp.id)]
        self.assertIsNone(unassigned["team_order"])
        self.assertIsNone(unassigned["team_role_order"])
        self.assertEqual(rows[str(roleless.id)]["team_order"], 30)
        self.assertIsNone(rows[str(roleless.id)]["team_role_order"])
