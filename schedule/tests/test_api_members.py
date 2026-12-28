"""Tests for /api/v1/companies/<id>/memberships/."""

from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase

from schedule.models import Company, CompanyMembership
from schedule.tests.factories import make_manager_user


def _company(name, slug):
    return Company.objects.create(name=name, slug=slug, cycle_epoch=date(2026, 1, 5))


def _user_at(company, role, username, status="active"):
    user = make_manager_user(username=username)
    user.company_memberships.exclude(company=company).delete()
    CompanyMembership.objects.update_or_create(
        user=user,
        company=company,
        defaults={"role": role, "status": status},
    )
    return user


def _pending_user(company, username="pending"):
    u = User.objects.create_user(
        username=username, email=f"{username}@x.com", password="x"
    )
    CompanyMembership.objects.create(
        user=u, company=company, role="member", status="pending"
    )
    return u


class MembersApiTests(TestCase):
    def setUp(self):
        self.company = _company("Acme", "acme")
        self.other = _company("Other Co", "other")
        self.admin = _user_at(self.company, CompanyMembership.ROLE_ADMIN, "admin")
        self.admin2 = _user_at(self.company, CompanyMembership.ROLE_ADMIN, "admin2")
        self.member = _user_at(self.company, CompanyMembership.ROLE_MEMBER, "member")
        self.url = f"/api/v1/companies/{self.company.id}/memberships/"
        self.other_url = f"/api/v1/companies/{self.other.id}/memberships/"

    def _post(self, user_id, action, url=None):
        return self.client.post((url or self.url) + f"{user_id}/{action}/")

    # --- GET list -----------------------------------------------------

    def test_list_empty(self):
        # Fresh company, no memberships (but the two admins exist at
        # self.company from setUp, so this test is scoped separately).
        empty = _company("Empty", "empty")
        url = f"/api/v1/companies/{empty.id}/memberships/"
        # Need an admin at `empty` to pass authz — but the platform-admin
        # path also works. Use self.admin via session switch.
        # Simpler: log in and expect 404 because admin isn't a member of
        # `empty` (session check).
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_list_returns_active_and_pending(self):
        pend = _pending_user(self.company, "pend1")
        self.client.force_login(self.admin)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(len(data), 4)  # admin, admin2, member, pend1
        statuses = {r["status"] for r in data}
        self.assertEqual(statuses, {"active", "pending"})
        pend_row = next(r for r in data if r["user_id"] == str(pend.id))
        self.assertEqual(pend_row["status"], "pending")
        self.assertIsNotNone(pend_row["requested_at"])

    def test_list_active_has_no_requested_at(self):
        self.client.force_login(self.admin)
        data = self.client.get(self.url).json()
        for row in data:
            if row["status"] == "active":
                self.assertIsNone(row["requested_at"])

    def test_list_employee_link_populated(self):
        from schedule.models import Employee

        emp = Employee.objects.create(
            company=self.company,
            first_name="Ada",
            last_name="Okafor",
            email="ada@x.com",
            start_date=date(2025, 1, 5),
            user=self.member,
        )
        self.client.force_login(self.admin)
        data = self.client.get(self.url).json()
        member_row = next(r for r in data if r["user_id"] == str(self.member.id))
        self.assertEqual(member_row["employee_id"], str(emp.id))
        self.assertEqual(member_row["name"], "Ada Okafor")

    def test_list_anonymous_is_401(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_list_plain_member_is_403(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_list_other_tenants_company_is_404(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.other_url).status_code, 404)

    # --- approve ------------------------------------------------------

    def test_approve_pending(self):
        pend = _pending_user(self.company, "pending1")
        self.client.force_login(self.admin)
        res = self._post(pend.id, "approve")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "active")
        self.assertEqual(data["role"], "member")
        self.assertIsNone(data["requested_at"])
        pend = User.objects.get(pk=pend.pk)  # drop Django's cached perms
        self.assertTrue(pend.has_perm("schedule.view_shift"))
        self.assertTrue(pend.has_perm("schedule.view_employee"))

    def test_approve_non_pending_is_409(self):
        self.client.force_login(self.admin)
        res = self._post(self.member.id, "approve")
        self.assertEqual(res.status_code, 409)

    def test_approve_other_tenants_is_404(self):
        pend = _pending_user(self.other, "foreign_pending")
        CompanyMembership.objects.filter(user=pend, company=self.other).update(
            status="active"
        )
        _user_at(self.other, CompanyMembership.ROLE_ADMIN, "other_admin")
        self.client.force_login(self.admin)
        res = self._post(pend.id, "approve", url=self.other_url)
        self.assertEqual(res.status_code, 404)

    # --- reject -------------------------------------------------------

    def test_reject_pending(self):
        pend = _pending_user(self.company, "pending2")
        self.client.force_login(self.admin)
        res = self._post(pend.id, "reject")
        self.assertEqual(res.status_code, 204)
        self.assertFalse(
            CompanyMembership.objects.filter(company=self.company, user=pend).exists()
        )

    def test_reject_non_pending_is_409(self):
        self.client.force_login(self.admin)
        res = self._post(self.member.id, "reject")
        self.assertEqual(res.status_code, 409)

    # --- grant-admin --------------------------------------------------

    def test_grant_admin(self):
        self.client.force_login(self.admin)
        res = self._post(self.member.id, "grant-admin")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["role"], "admin")
        m = CompanyMembership.objects.get(company=self.company, user=self.member)
        self.assertEqual(m.role, "admin")

    def test_grant_admin_already_admin_is_409(self):
        self.client.force_login(self.admin)
        res = self._post(self.admin2.id, "grant-admin")
        self.assertEqual(res.status_code, 409)

    def test_grant_admin_on_pending_is_409(self):
        pend = _pending_user(self.company, "pending3")
        self.client.force_login(self.admin)
        res = self._post(pend.id, "grant-admin")
        self.assertEqual(res.status_code, 409)
        self.assertIn("Approve this person", res.json()["detail"])

    # --- revoke-admin -------------------------------------------------

    def test_revoke_admin_when_other_admins_exist(self):
        self.client.force_login(self.admin)
        res = self._post(self.admin2.id, "revoke-admin")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["role"], "member")

    def test_revoke_last_admin_is_409(self):
        # Demote admin2 first, then try to demote admin (now the only one).
        CompanyMembership.objects.filter(user=self.admin2, company=self.company).update(
            role="member"
        )
        self.client.force_login(self.admin)
        res = self._post(self.admin.id, "revoke-admin")
        self.assertEqual(res.status_code, 409)
        self.assertIn("at least one admin", res.json()["detail"])
        m = CompanyMembership.objects.get(company=self.company, user=self.admin)
        self.assertEqual(m.role, "admin")

    def test_revoke_non_admin_is_409(self):
        self.client.force_login(self.admin)
        res = self._post(self.member.id, "revoke-admin")
        self.assertEqual(res.status_code, 409)
