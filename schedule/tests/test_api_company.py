"""GET/PATCH /api/v1/companies/<id>/ (settings: company profile)."""

from datetime import date

from django.test import TestCase

from schedule.models import Company, CompanyMembership
from schedule.tests.factories import make_manager_user


def _company(name, slug):
    return Company.objects.create(name=name, slug=slug, cycle_epoch=date(2026, 1, 5))


def _user_at(company, role):
    """A user whose ONLY membership is `role` at `company`, so
    TenantMiddleware auto-selects it.

    Uses make_manager_user() for the perms setup (all schedule perms);
    role is set via update_or_create afterwards so the caller fully
    controls authz state.
    """
    user = make_manager_user(username=f"user-{role}")
    user.company_memberships.exclude(company=company).delete()
    CompanyMembership.objects.update_or_create(
        user=user,
        company=company,
        defaults={"role": role, "status": CompanyMembership.STATUS_ACTIVE},
    )
    return user


class CompanyApiTests(TestCase):
    def setUp(self):
        self.company = _company("Acme", "acme")
        self.other = _company("Other Co", "other")
        self.admin = _user_at(self.company, CompanyMembership.ROLE_ADMIN)
        self.member = _user_at(self.company, CompanyMembership.ROLE_MEMBER)
        self.url = f"/api/v1/companies/{self.company.id}/"
        self.other_url = f"/api/v1/companies/{self.other.id}/"

    def _patch(self, body, url=None):
        return self.client.patch(
            url or self.url, data=body, content_type="application/json"
        )

    # --- GET ---------------------------------------------------------

    def test_admin_gets_profile(self):
        self.client.force_login(self.admin)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        # Locks the contract: nothing internal leaks (slug, cycle_epoch...).
        self.assertEqual(
            res.json(),
            {
                "id": str(self.company.id),
                "name": "Acme",
                "allow_member_view_all": False,
            },
        )

    def test_anonymous_is_401(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_plain_member_is_403(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_other_tenants_company_is_404(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.other_url).status_code, 404)

    # --- PATCH -------------------------------------------------------

    def test_patch_updates_fields_and_leaves_internals_alone(self):
        self.client.force_login(self.admin)
        res = self._patch({"name": "  Acme Foods ", "allow_member_view_all": True})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["name"], "Acme Foods")  # trimmed
        self.assertTrue(res.json()["allow_member_view_all"])

        self.company.refresh_from_db()
        self.assertEqual(self.company.name, "Acme Foods")
        self.assertTrue(self.company.allow_member_view_all)
        self.assertEqual(self.company.slug, "acme")  # slug is frozen
        self.assertEqual(self.company.cycle_epoch, date(2026, 1, 5))

    def test_patch_is_partial(self):
        self.client.force_login(self.admin)
        res = self._patch({"allow_member_view_all": True})
        self.assertEqual(res.status_code, 200)
        self.company.refresh_from_db()
        self.assertEqual(self.company.name, "Acme")
        self.assertTrue(self.company.allow_member_view_all)

    def test_blank_name_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._patch({"name": "   "})
        self.assertEqual(res.status_code, 422)
        err = res.json()["detail"][0]
        self.assertEqual(err["loc"][-1], "name")  # the SPA maps on this
        self.assertEqual(err["msg"], "Company name is required.")
        self.company.refresh_from_db()
        self.assertEqual(self.company.name, "Acme")

    def test_overlong_name_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._patch({"name": "x" * 201})
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "name")

    def test_member_cannot_patch(self):
        self.client.force_login(self.member)
        res = self._patch({"name": "Hijacked"})
        self.assertEqual(res.status_code, 403)
        self.company.refresh_from_db()
        self.assertEqual(self.company.name, "Acme")

    def test_cannot_patch_other_tenants_company(self):
        self.client.force_login(self.admin)
        res = self._patch({"name": "Hijacked"}, url=self.other_url)
        self.assertEqual(res.status_code, 404)
        self.other.refresh_from_db()
        self.assertEqual(self.other.name, "Other Co")
