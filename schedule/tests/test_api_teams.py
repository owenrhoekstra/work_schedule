"""Tests for /api/v1/companies/<cid>/teams/ and /api/v1/teams/<tid>/..."""

from datetime import date
from unittest import mock

from django.contrib.auth.models import User
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from schedule.models import (
    Company,
    CompanyMembership,
    Employee,
    EmployeeTeam,
    Team,
    TeamMembership,
    TeamRole,
)
from schedule.tests.factories import make_manager_user


def _company(name, slug):
    return Company.objects.create(name=name, slug=slug, cycle_epoch=date(2026, 1, 5))


def _user_at(company, role, username, *, grant_perms=True):
    """User with the given membership role at `company`.

    grant_perms=True (default): all schedule.* perms (matches
    make_manager_user). Set False to test promotion flows where the
    user starts with no perms.
    """
    from schedule.tests.factories import make_member_user

    if grant_perms:
        user = make_manager_user(username=username)
    else:
        user = make_member_user(username=username)
    user.company_memberships.exclude(company=company).delete()
    CompanyMembership.objects.update_or_create(
        user=user,
        company=company,
        defaults={"role": role, "status": CompanyMembership.STATUS_ACTIVE},
    )
    return user


def _emp(company, email, first="Test", last="User"):
    return Employee.objects.create(
        company=company,
        first_name=first,
        last_name=last,
        email=email,
        start_date=date(2025, 1, 5),
    )


def _team(company, name="Kitchen"):
    return Team.objects.create(company=company, name=name)


def _team_admin(user, team, since=None):
    return TeamMembership.objects.create(
        user=user,
        team=team,
        role="admin",
        valid_from=since or timezone.localdate(),
    )


class TeamsApiTests(TestCase):
    def setUp(self):
        self.company = _company("Acme", "acme")
        self.other = _company("Other Co", "other")
        self.admin = _user_at(self.company, CompanyMembership.ROLE_ADMIN, "admin")
        self.member = _user_at(self.company, CompanyMembership.ROLE_MEMBER, "member")
        self.team_a = _team(self.company, "Kitchen")
        self.team_b = _team(self.company, "Front")
        self.other_team = _team(self.other, "Other Kitchen")
        self.team_admin_user = _user_at(
            self.company, CompanyMembership.ROLE_MEMBER, "team_admin"
        )
        _team_admin(self.team_admin_user, self.team_a)

    def _list_url(self, cid=None):
        return f"/api/v1/companies/{cid or self.company.id}/teams/"

    def _team_url(self, tid, suffix=""):
        return f"/api/v1/teams/{tid}/{suffix}"

    def _post(self, url, body=None):
        return self.client.post(url, data=body or {}, content_type="application/json")

    def _patch(self, url, body):
        return self.client.patch(url, data=body, content_type="application/json")

    # --- list --------------------------------------------------------

    def test_list_company_admin_sees_all(self):
        self.client.force_login(self.admin)
        res = self.client.get(self._list_url())
        self.assertEqual(res.status_code, 200)
        names = sorted(t["name"] for t in res.json())
        self.assertEqual(names, ["Front", "Kitchen"])

    def test_list_team_admin_sees_only_their_teams(self):
        self.client.force_login(self.team_admin_user)
        res = self.client.get(self._list_url())
        self.assertEqual(res.status_code, 200)
        names = [t["name"] for t in res.json()]
        self.assertEqual(names, ["Kitchen"])

    def test_list_plain_member_empty(self):
        self.client.force_login(self.member)
        res = self.client.get(self._list_url())
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), [])

    def test_list_anonymous_401(self):
        self.assertEqual(self.client.get(self._list_url()).status_code, 401)

    def test_list_other_tenant_404(self):
        self.client.force_login(self.admin)
        res = self.client.get(self._list_url(self.other.id))
        self.assertEqual(res.status_code, 404)

    def test_list_member_count_reflects_active_only(self):
        emp = _emp(self.company, "a@x.com")
        EmployeeTeam.objects.create(
            employee=emp, team=self.team_a, valid_from=date(2025, 1, 5)
        )
        self.client.force_login(self.admin)
        res = self.client.get(self._list_url())
        kitchen = next(t for t in res.json() if t["name"] == "Kitchen")
        self.assertEqual(kitchen["member_count"], 1)

    # --- create ------------------------------------------------------

    def test_create_team(self):
        self.client.force_login(self.admin)
        res = self._post(
            self._list_url(),
            {"name": "Bar", "allow_member_view_all": False},
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["name"], "Bar")
        self.assertEqual(data["member_count"], 0)
        self.assertTrue(Team.objects.filter(company=self.company, name="Bar").exists())

    def test_create_duplicate_name_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._post(self._list_url(), {"name": "Kitchen"})
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "name")

    def test_create_blank_name_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._post(self._list_url(), {"name": "  "})
        self.assertEqual(res.status_code, 422)

    def test_create_team_admin_403(self):
        self.client.force_login(self.team_admin_user)
        res = self._post(self._list_url(), {"name": "Bar"})
        self.assertEqual(res.status_code, 403)

    # --- detail ------------------------------------------------------

    def test_get_team_company_admin(self):
        self.client.force_login(self.admin)
        res = self.client.get(self._team_url(self.team_a.id))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["name"], "Kitchen")

    def test_get_team_team_admin_of_this_team(self):
        self.client.force_login(self.team_admin_user)
        res = self.client.get(self._team_url(self.team_a.id))
        self.assertEqual(res.status_code, 200)

    def test_get_team_team_admin_of_other_team_403(self):
        self.client.force_login(self.team_admin_user)
        res = self.client.get(self._team_url(self.team_b.id))
        self.assertEqual(res.status_code, 403)

    def test_get_team_other_tenant_404(self):
        self.client.force_login(self.admin)
        res = self.client.get(self._team_url(self.other_team.id))
        self.assertEqual(res.status_code, 404)

    # --- update ------------------------------------------------------

    def test_update_team(self):
        self.client.force_login(self.admin)
        res = self._patch(
            self._team_url(self.team_a.id),
            {"name": "Kitchen (Renamed)", "allow_member_view_all": True},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["name"], "Kitchen (Renamed)")
        self.assertTrue(res.json()["allow_member_view_all"])

    def test_update_duplicate_name_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._patch(
            self._team_url(self.team_a.id),
            {"name": "Front", "allow_member_view_all": False},
        )
        self.assertEqual(res.status_code, 422)

    def test_update_team_admin_of_this_team_ok(self):
        self.client.force_login(self.team_admin_user)
        res = self._patch(
            self._team_url(self.team_a.id),
            {"name": "Kitchen+", "allow_member_view_all": True},
        )
        self.assertEqual(res.status_code, 200)

    def test_update_team_admin_of_other_team_403(self):
        self.client.force_login(self.team_admin_user)
        res = self._patch(
            self._team_url(self.team_b.id),
            {"name": "Front+", "allow_member_view_all": True},
        )
        self.assertEqual(res.status_code, 403)

    # --- delete ------------------------------------------------------

    def test_delete_empty_team(self):
        empty = Team.objects.create(company=self.company, name="Empty")
        self.client.force_login(self.admin)
        res = self.client.delete(self._team_url(empty.id))
        self.assertEqual(res.status_code, 204)
        self.assertFalse(Team.objects.filter(pk=empty.id).exists())

    def test_delete_with_members_is_409(self):
        emp = _emp(self.company, "a@x.com")
        EmployeeTeam.objects.create(
            employee=emp, team=self.team_a, valid_from=date(2025, 1, 5)
        )
        self.client.force_login(self.admin)
        res = self.client.delete(self._team_url(self.team_a.id))
        self.assertEqual(res.status_code, 409)
        self.assertIn("history", res.json()["detail"])
        self.assertTrue(Team.objects.filter(pk=self.team_a.id).exists())

    def test_delete_team_admin_403(self):
        self.client.force_login(self.team_admin_user)
        res = self.client.delete(self._team_url(self.team_a.id))
        self.assertEqual(res.status_code, 403)

    # --- members -----------------------------------------------------

    def test_list_members_empty(self):
        self.client.force_login(self.admin)
        res = self.client.get(self._team_url(self.team_a.id, "employees/"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), [])

    def test_assign_member(self):
        emp = _emp(self.company, "a@x.com", first="Ada", last="Okafor")
        self.client.force_login(self.admin)
        res = self._post(
            self._team_url(self.team_a.id, "employees/"),
            {
                "employee_id": str(emp.id),
                "is_default": False,
                "valid_from": "2026-02-01",
            },
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["employee_id"], str(emp.id))
        self.assertEqual(data["name"], "Ada Okafor")
        self.assertFalse(data["is_default"])
        self.assertIsNone(data["role_id"])

    def test_assign_as_default_clears_other_defaults(self):
        emp = _emp(self.company, "a@x.com")
        EmployeeTeam.objects.create(
            employee=emp,
            team=self.team_b,
            is_default=True,
            valid_from=date(2025, 1, 5),
        )
        self.client.force_login(self.admin)
        res = self._post(
            self._team_url(self.team_a.id, "employees/"),
            {
                "employee_id": str(emp.id),
                "is_default": True,
                "valid_from": "2026-02-01",
            },
        )
        self.assertEqual(res.status_code, 201)
        # Old default cleared
        front_link = EmployeeTeam.objects.get(employee=emp, team=self.team_b)
        self.assertFalse(front_link.is_default)
        # New default set
        kitchen_link = EmployeeTeam.objects.get(employee=emp, team=self.team_a)
        self.assertTrue(kitchen_link.is_default)

    def test_assign_duplicate_is_field_error(self):
        emp = _emp(self.company, "a@x.com")
        EmployeeTeam.objects.create(
            employee=emp, team=self.team_a, valid_from=date(2025, 1, 5)
        )
        self.client.force_login(self.admin)
        res = self._post(
            self._team_url(self.team_a.id, "employees/"),
            {
                "employee_id": str(emp.id),
                "is_default": False,
                "valid_from": "2026-02-01",
            },
        )
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "employee_id")

    def test_assign_other_tenant_employee_is_field_error(self):
        other_emp = _emp(self.other, "other@x.com")
        self.client.force_login(self.admin)
        res = self._post(
            self._team_url(self.team_a.id, "employees/"),
            {
                "employee_id": str(other_emp.id),
                "is_default": False,
                "valid_from": "2026-02-01",
            },
        )
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "employee_id")

    def test_assign_team_admin_ok(self):
        emp = _emp(self.company, "a@x.com")
        self.client.force_login(self.team_admin_user)
        res = self._post(
            self._team_url(self.team_a.id, "employees/"),
            {
                "employee_id": str(emp.id),
                "is_default": False,
                "valid_from": "2026-02-01",
            },
        )
        self.assertEqual(res.status_code, 201)

    def test_update_member_role(self):
        emp = _emp(self.company, "a@x.com")
        role = TeamRole.objects.create(team=self.team_a, name="Chef")
        EmployeeTeam.objects.create(
            employee=emp, team=self.team_a, valid_from=date(2025, 1, 5)
        )
        self.client.force_login(self.admin)
        res = self._patch(
            self._team_url(self.team_a.id, f"employees/{emp.id}/"),
            {"role_id": str(role.id)},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["role_id"], str(role.id))

    def test_update_member_role_wrong_team_is_field_error(self):
        emp = _emp(self.company, "a@x.com")
        other_role = TeamRole.objects.create(team=self.team_b, name="Server")
        EmployeeTeam.objects.create(
            employee=emp, team=self.team_a, valid_from=date(2025, 1, 5)
        )
        self.client.force_login(self.admin)
        res = self._patch(
            self._team_url(self.team_a.id, f"employees/{emp.id}/"),
            {"role_id": str(other_role.id)},
        )
        self.assertEqual(res.status_code, 422)

    def test_unassign_member(self):
        emp = _emp(self.company, "a@x.com")
        EmployeeTeam.objects.create(
            employee=emp, team=self.team_a, valid_from=date(2025, 1, 5)
        )
        self.client.force_login(self.admin)
        res = self.client.delete(self._team_url(self.team_a.id, f"employees/{emp.id}/"))
        self.assertEqual(res.status_code, 204)
        self.assertFalse(
            EmployeeTeam.objects.filter(
                employee=emp, team=self.team_a, valid_to__isnull=True
            ).exists()
        )

    # --- admins ------------------------------------------------------

    def test_list_admins(self):
        self.client.force_login(self.admin)
        res = self.client.get(self._team_url(self.team_a.id, "memberships/"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.json()), 1)
        self.assertEqual(res.json()[0]["user_id"], str(self.team_admin_user.id))

    def test_grant_admin(self):
        # Need an active company member who isn't yet a team admin
        u = User.objects.create_user(username="newbie", email="new@x.com", password="x")
        CompanyMembership.objects.create(
            user=u, company=self.company, role="member", status="active"
        )
        self.client.force_login(self.admin)
        res = self._post(
            self._team_url(self.team_a.id, "memberships/"),
            {"user_id": str(u.id)},
        )
        self.assertEqual(res.status_code, 201)
        self.assertTrue(
            TeamMembership.objects.filter(
                user=u, team=self.team_a, role="admin", valid_to__isnull=True
            ).exists()
        )

    def test_grant_admin_already_admin_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._post(
            self._team_url(self.team_a.id, "memberships/"),
            {"user_id": str(self.team_admin_user.id)},
        )
        self.assertEqual(res.status_code, 422)

    def test_grant_admin_non_member_is_field_error(self):
        u = User.objects.create_user(username="stranger", email="s@x.com", password="x")
        self.client.force_login(self.admin)
        res = self._post(
            self._team_url(self.team_a.id, "memberships/"),
            {"user_id": str(u.id)},
        )
        self.assertEqual(res.status_code, 422)

    def test_grant_admin_team_admin_403(self):
        u = User.objects.create_user(username="newbie", email="new@x.com", password="x")
        CompanyMembership.objects.create(
            user=u, company=self.company, role="member", status="active"
        )
        self.client.force_login(self.team_admin_user)
        res = self._post(
            self._team_url(self.team_a.id, "memberships/"),
            {"user_id": str(u.id)},
        )
        self.assertEqual(res.status_code, 403)

    def test_revoke_admin(self):
        self.client.force_login(self.admin)
        res = self.client.delete(
            self._team_url(self.team_a.id, f"memberships/{self.team_admin_user.id}/")
        )
        self.assertEqual(res.status_code, 204)
        self.assertFalse(
            TeamMembership.objects.filter(
                user=self.team_admin_user,
                team=self.team_a,
                role="admin",
                valid_to__isnull=True,
            ).exists()
        )

    # --- roles -------------------------------------------------------

    def test_create_role(self):
        self.client.force_login(self.admin)
        res = self._post(self._team_url(self.team_a.id, "roles/"), {"name": "Chef"})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["name"], "Chef")
        self.assertEqual(res.json()["position"], 0)

    def test_create_duplicate_role_is_field_error(self):
        TeamRole.objects.create(team=self.team_a, name="Chef")
        self.client.force_login(self.admin)
        res = self._post(self._team_url(self.team_a.id, "roles/"), {"name": "Chef"})
        self.assertEqual(res.status_code, 422)

    def test_move_role(self):
        a = TeamRole.objects.create(team=self.team_a, name="A", display_order=10)
        b = TeamRole.objects.create(team=self.team_a, name="B", display_order=20)
        c = TeamRole.objects.create(team=self.team_a, name="C", display_order=30)
        self.client.force_login(self.admin)
        # Move C to position 0
        res = self._patch(
            self._team_url(self.team_a.id, f"roles/{c.id}/"), {"position": 0}
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["position"], 0)
        ordered = list(
            TeamRole.objects.filter(team=self.team_a).order_by("display_order", "name")
        )
        self.assertEqual([r.name for r in ordered], ["C", "A", "B"])

    def test_delete_role_in_use_is_409(self):
        emp = _emp(self.company, "a@x.com")
        role = TeamRole.objects.create(team=self.team_a, name="Chef")
        EmployeeTeam.objects.create(
            employee=emp, team=self.team_a, role=role, valid_from=date(2025, 1, 5)
        )
        self.client.force_login(self.admin)
        res = self.client.delete(self._team_url(self.team_a.id, f"roles/{role.id}/"))
        self.assertEqual(res.status_code, 409)
        self.assertIn("member", res.json()["detail"])
        self.assertTrue(TeamRole.objects.filter(pk=role.id).exists())

    def test_delete_role_ok(self):
        role = TeamRole.objects.create(team=self.team_a, name="Chef")
        self.client.force_login(self.admin)
        res = self.client.delete(self._team_url(self.team_a.id, f"roles/{role.id}/"))
        self.assertEqual(res.status_code, 204)
        self.assertFalse(TeamRole.objects.filter(pk=role.id).exists())

    # --- role cross-tenant + permission-boundary tests ----------------

    def test_create_role_other_tenant_404(self):
        self.client.force_login(self.admin)
        res = self._post(self._team_url(self.other_team.id, "roles/"), {"name": "Chef"})
        self.assertEqual(res.status_code, 404)

    def test_update_role_other_tenant_404(self):
        other_role = TeamRole.objects.create(team=self.other_team, name="Foreign")
        self.client.force_login(self.admin)
        res = self._patch(
            self._team_url(self.other_team.id, f"roles/{other_role.id}/"),
            {"name": "Hijacked"},
        )
        self.assertEqual(res.status_code, 404)

    def test_delete_role_other_tenant_404(self):
        other_role = TeamRole.objects.create(team=self.other_team, name="Foreign")
        self.client.force_login(self.admin)
        res = self.client.delete(
            self._team_url(self.other_team.id, f"roles/{other_role.id}/")
        )
        self.assertEqual(res.status_code, 404)

    def test_create_role_team_admin_own_team_ok(self):
        self.client.force_login(self.team_admin_user)
        res = self._post(self._team_url(self.team_a.id, "roles/"), {"name": "Chef"})
        self.assertEqual(res.status_code, 201)

    def test_create_role_team_admin_other_team_403(self):
        self.client.force_login(self.team_admin_user)
        res = self._post(self._team_url(self.team_b.id, "roles/"), {"name": "Chef"})
        self.assertEqual(res.status_code, 403)

    def test_update_role_team_admin_other_team_403(self):
        role_b = TeamRole.objects.create(team=self.team_b, name="Server")
        self.client.force_login(self.team_admin_user)
        res = self._patch(
            self._team_url(self.team_b.id, f"roles/{role_b.id}/"),
            {"name": "Hijacked"},
        )
        self.assertEqual(res.status_code, 403)

    def test_delete_role_team_admin_other_team_403(self):
        role_b = TeamRole.objects.create(team=self.team_b, name="Server")
        self.client.force_login(self.team_admin_user)
        res = self.client.delete(self._team_url(self.team_b.id, f"roles/{role_b.id}/"))
        self.assertEqual(res.status_code, 403)

    def test_update_member_role_other_tenant_404(self):
        other_emp = _emp(self.other, "other@x.com")
        EmployeeTeam.objects.create(
            employee=other_emp,
            team=self.other_team,
            valid_from=date(2025, 1, 5),
        )
        other_role = TeamRole.objects.create(team=self.other_team, name="X")
        self.client.force_login(self.admin)
        res = self._patch(
            self._team_url(self.other_team.id, f"employees/{other_emp.id}/"),
            {"role_id": str(other_role.id)},
        )
        self.assertEqual(res.status_code, 404)

    # --- ordering ----------------------------------------------------

    def _set_orders(self, **orders):
        """e.g. _set_orders(team_a=20, team_b=10) sets display_order by attribute."""
        for attr, value in orders.items():
            Team.objects.filter(pk=getattr(self, attr).pk).update(display_order=value)

    def _names_in_order(self):
        return list(
            Team.objects.filter(company=self.company)
            .order_by("display_order", "name")
            .values_list("name", flat=True)
        )

    def test_list_sorted_by_display_order(self):
        self._set_orders(team_a=10, team_b=20)
        self.client.force_login(self.admin)
        data = self.client.get(self._list_url()).json()
        self.assertEqual([t["name"] for t in data], ["Kitchen", "Front"])
        self.assertEqual([t["position"] for t in data], [0, 1])

    def test_list_ties_sort_by_name(self):
        # Every existing company starts here: all display_order = 0.
        self.client.force_login(self.admin)
        data = self.client.get(self._list_url()).json()
        self.assertEqual([t["name"] for t in data], ["Front", "Kitchen"])
        self.assertEqual([t["position"] for t in data], [0, 1])

    def test_list_team_admin_position_is_company_wide(self):
        # Team admin only sees Kitchen, but its position is its index
        # among ALL company teams, not among the visible ones.
        self._set_orders(team_a=20, team_b=10)
        self.client.force_login(self.team_admin_user)
        data = self.client.get(self._list_url()).json()
        self.assertEqual([(t["name"], t["position"]) for t in data], [("Kitchen", 1)])

    def test_get_team_includes_position(self):
        self._set_orders(team_a=20, team_b=10)
        self.client.force_login(self.admin)
        res = self.client.get(self._team_url(self.team_a.id))
        self.assertEqual(res.json()["position"], 1)

    def test_create_team_appends_to_end(self):
        self._set_orders(team_a=10, team_b=20)
        self.client.force_login(self.admin)
        res = self._post(self._list_url(), {"name": "Bar"})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["position"], 2)
        bar = Team.objects.get(company=self.company, name="Bar")
        self.assertEqual(bar.display_order, 30)

    def test_create_first_team_gets_ten(self):
        Team.objects.filter(company=self.company).delete()
        self.client.force_login(self.admin)
        res = self._post(self._list_url(), {"name": "Bar"})
        self.assertEqual(res.json()["position"], 0)
        bar = Team.objects.get(company=self.company, name="Bar")
        self.assertEqual(bar.display_order, 10)

    def test_create_team_ignores_other_company_orders(self):
        Team.objects.filter(pk=self.other_team.pk).update(display_order=500)
        self._set_orders(team_a=10, team_b=20)
        self.client.force_login(self.admin)
        self._post(self._list_url(), {"name": "Bar"})
        bar = Team.objects.get(company=self.company, name="Bar")
        self.assertEqual(bar.display_order, 30)

    def test_move_team_up(self):
        self._set_orders(team_a=10, team_b=20)  # Kitchen, Front
        self.client.force_login(self.admin)
        res = self._patch(self._team_url(self.team_b.id), {"position": 0})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["position"], 0)
        self.assertEqual(self._names_in_order(), ["Front", "Kitchen"])

    def test_move_team_down(self):
        self._set_orders(team_a=10, team_b=20)  # Kitchen, Front
        self.client.force_login(self.admin)
        res = self._patch(self._team_url(self.team_a.id), {"position": 1})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["position"], 1)
        self.assertEqual(self._names_in_order(), ["Front", "Kitchen"])

    def test_move_team_from_all_zero_state(self):
        # Fresh company: Front, Kitchen tie at 0 and sort by name.
        self.client.force_login(self.admin)
        res = self._patch(self._team_url(self.team_a.id), {"position": 0})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self._names_in_order(), ["Kitchen", "Front"])
        orders = list(
            Team.objects.filter(company=self.company)
            .order_by("display_order")
            .values_list("name", "display_order")
        )
        self.assertEqual(orders, [("Kitchen", 10), ("Front", 20)])

    def test_move_team_clamps_out_of_range_positions(self):
        bar = _team(self.company, "Bar")
        self._set_orders(team_a=10, team_b=20)
        Team.objects.filter(pk=bar.pk).update(display_order=30)
        self.client.force_login(self.admin)
        self._patch(self._team_url(self.team_a.id), {"position": 999})
        self.assertEqual(self._names_in_order(), ["Front", "Bar", "Kitchen"])
        self._patch(self._team_url(bar.id), {"position": -5})
        self.assertEqual(self._names_in_order(), ["Bar", "Front", "Kitchen"])

    def test_move_team_renumbers_in_steps_of_ten(self):
        bar = _team(self.company, "Bar")
        self._set_orders(team_a=10, team_b=55)
        Team.objects.filter(pk=bar.pk).update(display_order=90)  # gappy
        self.client.force_login(self.admin)
        self._patch(self._team_url(bar.id), {"position": 0})
        orders = list(
            Team.objects.filter(company=self.company)
            .order_by("display_order")
            .values_list("name", "display_order")
        )
        self.assertEqual(orders, [("Bar", 10), ("Kitchen", 20), ("Front", 30)])

    def test_move_team_leaves_other_company_untouched(self):
        Team.objects.filter(pk=self.other_team.pk).update(display_order=7)
        self.client.force_login(self.admin)
        self._patch(self._team_url(self.team_a.id), {"position": 0})
        self.other_team.refresh_from_db()
        self.assertEqual(self.other_team.display_order, 7)

    def test_move_team_team_admin_403_and_writes_nothing(self):
        self._set_orders(team_a=20, team_b=10)  # Kitchen is at position 1
        self.client.force_login(self.team_admin_user)
        res = self._patch(
            self._team_url(self.team_a.id), {"name": "Hacked", "position": 0}
        )
        self.assertEqual(res.status_code, 403)
        self.team_a.refresh_from_db()
        self.assertEqual(self.team_a.name, "Kitchen")  # name not saved either
        self.assertEqual(self.team_a.display_order, 20)
        self.team_b.refresh_from_db()
        self.assertEqual(self.team_b.display_order, 10)

    def test_move_team_other_tenant_404(self):
        self.client.force_login(self.admin)
        res = self._patch(self._team_url(self.other_team.id), {"position": 0})
        self.assertEqual(res.status_code, 404)

    def test_update_name_only_keeps_flag(self):
        Team.objects.filter(pk=self.team_a.pk).update(allow_member_view_all=True)
        self.client.force_login(self.admin)
        res = self._patch(self._team_url(self.team_a.id), {"name": "Galley"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["name"], "Galley")
        self.assertTrue(res.json()["allow_member_view_all"])

    def test_update_flag_only_keeps_name(self):
        self.client.force_login(self.admin)
        res = self._patch(
            self._team_url(self.team_a.id), {"allow_member_view_all": True}
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["name"], "Kitchen")
        self.assertTrue(res.json()["allow_member_view_all"])

    def test_update_without_position_leaves_order_alone(self):
        self._set_orders(team_a=20, team_b=10)
        self.client.force_login(self.admin)
        self._patch(self._team_url(self.team_a.id), {"name": "Galley"})
        self.team_a.refresh_from_db()
        self.team_b.refresh_from_db()
        self.assertEqual(
            (self.team_a.display_order, self.team_b.display_order), (20, 10)
        )

    def test_position_only_move_does_not_save_team_fields(self):
        self.client.force_login(self.admin)
        with mock.patch.object(Team, "save") as save:
            res = self._patch(self._team_url(self.team_a.id), {"position": 1})
        self.assertEqual(res.status_code, 200)
        save.assert_not_called()

    def test_failed_move_rolls_back_rename(self):
        self.client.force_login(self.admin)
        with mock.patch(
            "schedule.api.teams.move_to_position", side_effect=IntegrityError
        ):
            res = self._patch(
                self._team_url(self.team_a.id), {"name": "Galley", "position": 1}
            )
        self.assertEqual(res.status_code, 422)
        self.team_a.refresh_from_db()
        self.assertEqual(self.team_a.name, "Kitchen")
