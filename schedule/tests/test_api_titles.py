"""Tests for /api/v1/companies/<id>/titles/."""

from datetime import date

from django.test import TestCase

from schedule.models import Company, CompanyMembership, Employee, Title
from schedule.tests.factories import make_manager_user


def _company(name, slug):
    return Company.objects.create(name=name, slug=slug, cycle_epoch=date(2026, 1, 5))


def _user_at(company, role, username):
    """User whose only membership is `role` at `company`. Same helper
    shape as test_api_company.py — usernames must be unique per call."""
    user = make_manager_user(username=username)
    user.company_memberships.exclude(company=company).delete()
    CompanyMembership.objects.update_or_create(
        user=user,
        company=company,
        defaults={"role": role, "status": CompanyMembership.STATUS_ACTIVE},
    )
    return user


class TitlesApiTests(TestCase):
    def setUp(self):
        self.company = _company("Acme", "acme")
        self.other = _company("Other Co", "other")
        self.admin = _user_at(self.company, CompanyMembership.ROLE_ADMIN, "admin")
        self.member = _user_at(self.company, CompanyMembership.ROLE_MEMBER, "member")
        self.url = f"/api/v1/companies/{self.company.id}/titles/"
        self.other_url = f"/api/v1/companies/{self.other.id}/titles/"

    def _post(self, body, url=None):
        return self.client.post(
            url or self.url, data=body, content_type="application/json"
        )

    def _patch(self, tid, body, url=None):
        return self.client.patch(
            (url or self.url) + f"{tid}/",
            data=body,
            content_type="application/json",
        )

    def _delete(self, tid, url=None):
        return self.client.delete((url or self.url) + f"{tid}/")

    # --- GET ---------------------------------------------------------

    def test_list_empty(self):
        self.client.force_login(self.admin)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), [])

    def test_list_returns_only_this_tenants_titles(self):
        Title.objects.create(company=self.company, name="Dr.")
        Title.objects.create(company=self.company, name="Ms.")
        Title.objects.create(company=self.other, name="Other")
        self.client.force_login(self.admin)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        names = [t["name"] for t in res.json()]
        self.assertEqual(sorted(names), ["Dr.", "Ms."])

    def test_anonymous_is_401(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_plain_member_is_403(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_other_tenants_company_is_404(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.other_url).status_code, 404)

    # --- POST --------------------------------------------------------

    def test_create_title(self):
        self.client.force_login(self.admin)
        res = self._post({"name": "Dr."})
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["name"], "Dr.")
        self.assertIn("id", data)
        self.assertTrue(Title.objects.filter(company=self.company, name="Dr.").exists())

    def test_create_trims_name(self):
        self.client.force_login(self.admin)
        res = self._post({"name": "  Dr.  "})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["name"], "Dr.")

    def test_create_blank_name_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._post({"name": "   "})
        self.assertEqual(res.status_code, 422)
        err = res.json()["detail"][0]
        self.assertEqual(err["loc"][-1], "name")
        self.assertEqual(err["msg"], "Title is required.")

    def test_create_duplicate_name_is_field_error(self):
        Title.objects.create(company=self.company, name="Dr.")
        self.client.force_login(self.admin)
        res = self._post({"name": "Dr."})
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "name")

    def test_create_overlong_name_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._post({"name": "x" * 21})
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "name")

    def test_member_cannot_create(self):
        self.client.force_login(self.member)
        self.assertEqual(self._post({"name": "Dr."}).status_code, 403)

    # --- PATCH -------------------------------------------------------

    def test_update_title(self):
        t = Title.objects.create(company=self.company, name="Dr.")
        self.client.force_login(self.admin)
        res = self._patch(t.id, {"name": "Prof."})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["name"], "Prof.")
        t.refresh_from_db()
        self.assertEqual(t.name, "Prof.")

    def test_update_duplicate_name_is_field_error(self):
        Title.objects.create(company=self.company, name="Ms.")
        t = Title.objects.create(company=self.company, name="Dr.")
        self.client.force_login(self.admin)
        res = self._patch(t.id, {"name": "Ms."})
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "name")

    def test_update_self_name_unchanged_ok(self):
        t = Title.objects.create(company=self.company, name="Dr.")
        self.client.force_login(self.admin)
        res = self._patch(t.id, {"name": "Dr."})
        self.assertEqual(res.status_code, 200)

    def test_update_other_tenants_title_is_404(self):
        t = Title.objects.create(company=self.other, name="Other Title")
        self.client.force_login(self.admin)
        res = self._patch(t.id, {"name": "Hijack"}, url=self.other_url)
        self.assertEqual(res.status_code, 404)
        t.refresh_from_db()
        self.assertEqual(t.name, "Other Title")

    # --- DELETE ------------------------------------------------------

    def test_delete_title(self):
        t = Title.objects.create(company=self.company, name="Dr.")
        self.client.force_login(self.admin)
        res = self._delete(t.id)
        self.assertEqual(res.status_code, 204)
        self.assertFalse(Title.objects.filter(pk=t.id).exists())

    def test_delete_in_use_is_409(self):
        t = Title.objects.create(company=self.company, name="Dr.")
        Employee.objects.create(
            company=self.company,
            first_name="A",
            last_name="B",
            email="a@x.com",
            title=t,
            start_date=date(2026, 1, 5),
        )
        self.client.force_login(self.admin)
        res = self._delete(t.id)
        self.assertEqual(res.status_code, 409)
        self.assertIn("1 employee uses", res.json()["detail"])
        self.assertTrue(Title.objects.filter(pk=t.id).exists())

    def test_delete_other_tenants_title_is_404(self):
        t = Title.objects.create(company=self.other, name="Other Title")
        self.client.force_login(self.admin)
        res = self._delete(t.id, url=self.other_url)
        self.assertEqual(res.status_code, 404)
        self.assertTrue(Title.objects.filter(pk=t.id).exists())
