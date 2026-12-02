"""Tests for /api/v1/employees/ and /api/v1/employees/options/."""

from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from schedule.models import Company, CompanyMembership, Employee, Title
from schedule.tests.factories import make_manager_user


def _company(name, slug):
    return Company.objects.create(name=name, slug=slug, cycle_epoch=date(2026, 1, 5))


def _user_at(company, role, username):
    user = make_manager_user(username=username)
    user.company_memberships.exclude(company=company).delete()
    CompanyMembership.objects.update_or_create(
        user=user,
        company=company,
        defaults={"role": role, "status": CompanyMembership.STATUS_ACTIVE},
    )
    return user


def _emp(company, email, *, first="Test", last="User", last_day=None, active=True):
    return Employee.objects.create(
        company=company,
        first_name=first,
        last_name=last,
        email=email,
        start_date=date(2025, 1, 5),
        last_day=last_day,
        is_active=active,
    )


class EmployeeApiTests(TestCase):
    def setUp(self):
        self.company = _company("Acme", "acme")
        self.other = _company("Other Co", "other")
        self.admin = _user_at(self.company, CompanyMembership.ROLE_ADMIN, "admin")
        self.member = _user_at(self.company, CompanyMembership.ROLE_MEMBER, "member")
        self.url = "/api/v1/employees/"
        self.options_url = "/api/v1/employees/options/"
        self.today = timezone.localdate()

    def _post(self, body):
        return self.client.post(self.url, data=body, content_type="application/json")

    # --- GET list ----------------------------------------------------

    def test_list_empty(self):
        self.client.force_login(self.admin)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), [])

    def test_list_active_by_default(self):
        _emp(self.company, "a@x.com", first="Ada", last="Okafor")
        _emp(self.company, "b@x.com", first="Ben", last="Tremblay")
        _emp(
            self.company,
            "c@x.com",
            first="Carl",
            last="Former",
            last_day=self.today - timedelta(days=1),
            active=False,
        )
        self.client.force_login(self.admin)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        names = [e["last_name"] for e in res.json()]
        self.assertEqual(names, ["Okafor", "Tremblay"])  # sorted, no Carl

    def test_list_former_explicit(self):
        _emp(self.company, "a@x.com", last="Okafor")
        _emp(
            self.company,
            "c@x.com",
            last="Former",
            last_day=self.today - timedelta(days=1),
            active=False,
        )
        self.client.force_login(self.admin)
        res = self.client.get(self.url + "?status=former")
        self.assertEqual(res.status_code, 200)
        names = [e["last_name"] for e in res.json()]
        self.assertEqual(names, ["Former"])

    def test_future_deactivation_is_active_status(self):
        # last_day in future → shows in active list, even though is_active
        # is False (deactivation scheduled). Matches Django's settings view.
        _emp(
            self.company,
            "leaving@x.com",
            last="Leaving",
            last_day=self.today + timedelta(days=14),
            active=False,
        )
        self.client.force_login(self.admin)
        active = [e["last_name"] for e in self.client.get(self.url).json()]
        former = [
            e["last_name"] for e in self.client.get(self.url + "?status=former").json()
        ]
        self.assertEqual(active, ["Leaving"])
        self.assertEqual(former, [])

    def test_list_scoped_to_session_company(self):
        _emp(self.company, "mine@x.com", last="Mine")
        _emp(self.other, "theirs@x.com", last="Theirs")
        self.client.force_login(self.admin)
        names = [e["last_name"] for e in self.client.get(self.url).json()]
        self.assertEqual(names, ["Mine"])

    def test_list_unknown_status_is_400(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url + "?status=x").status_code, 400)

    def test_list_anonymous_is_401(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_list_plain_member_is_403(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_list_response_shape(self):
        title = Title.objects.create(company=self.company, name="Dr.")
        e = _emp(self.company, "a@x.com", first="Ada", last="Okafor")
        e.title = title
        e.save()
        self.client.force_login(self.admin)
        row = self.client.get(self.url).json()[0]
        self.assertEqual(row["first_name"], "Ada")
        self.assertEqual(row["title"], "Dr.")
        self.assertEqual(row["email"], "a@x.com")
        self.assertIsNone(row["team_name"])
        self.assertIsNone(row["role_name"])
        self.assertEqual(row["start_date"], "2025-01-05")
        self.assertIsNone(row["last_day"])
        self.assertTrue(row["is_active"])

    # --- GET options -------------------------------------------------

    def test_options_returns_active_only(self):
        _emp(self.company, "a@x.com", first="Ada", last="Okafor")
        _emp(
            self.company,
            "c@x.com",
            first="Carl",
            last="Former",
            last_day=self.today - timedelta(days=1),
            active=False,
        )
        self.client.force_login(self.admin)
        res = self.client.get(self.options_url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res.json(),
            [
                {
                    "id": str(Employee.objects.get(email="a@x.com").id),
                    "name": "Ada Okafor",
                }
            ],
        )

    # --- POST create -------------------------------------------------

    def test_create_employee(self):
        self.client.force_login(self.admin)
        res = self._post(
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "jane@x.com",
                "start_date": "2026-02-01",
                "title_id": None,
            }
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["first_name"], "Jane")
        self.assertEqual(data["last_name"], "Doe")
        self.assertEqual(data["email"], "jane@x.com")
        self.assertTrue(data["is_active"])
        self.assertIsNone(data["last_day"])
        self.assertTrue(
            Employee.objects.filter(company=self.company, email="jane@x.com").exists()
        )

    def test_create_with_title(self):
        title = Title.objects.create(company=self.company, name="Dr.")
        self.client.force_login(self.admin)
        res = self._post(
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "jane@x.com",
                "start_date": "2026-02-01",
                "title_id": str(title.id),
            }
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["title"], "Dr.")

    def test_create_bad_title_is_field_error(self):
        from uuid import uuid4

        self.client.force_login(self.admin)
        res = self._post(
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "jane@x.com",
                "start_date": "2026-02-01",
                "title_id": str(uuid4()),
            }
        )
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "title_id")

    def test_create_blank_first_name_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._post(
            {
                "first_name": "  ",
                "last_name": "Doe",
                "email": "jane@x.com",
                "start_date": "2026-02-01",
            }
        )
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "first_name")

    def test_create_blank_last_name_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._post(
            {
                "first_name": "Jane",
                "last_name": "  ",
                "email": "jane@x.com",
                "start_date": "2026-02-01",
            }
        )
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "last_name")

    def test_create_invalid_email_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._post(
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "not-an-email",
                "start_date": "2026-02-01",
            }
        )
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "email")

    def test_create_duplicate_email_active_is_field_error(self):
        _emp(self.company, "jane@x.com")
        self.client.force_login(self.admin)
        res = self._post(
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "jane@x.com",
                "start_date": "2026-02-01",
            }
        )
        self.assertEqual(res.status_code, 422)
        detail = res.json()["detail"][0]
        self.assertEqual(detail["loc"][-1], "email")
        self.assertIn("already uses", detail["msg"])

    def test_create_duplicate_email_former_is_field_error(self):
        _emp(
            self.company,
            "former@x.com",
            last="Former",
            last_day=self.today - timedelta(days=1),
            active=False,
        )
        self.client.force_login(self.admin)
        res = self._post(
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "former@x.com",
                "start_date": "2026-02-01",
            }
        )
        self.assertEqual(res.status_code, 422)
        detail = res.json()["detail"][0]
        self.assertEqual(detail["loc"][-1], "email")
        self.assertIn("former employee", detail["msg"])

    def test_create_links_existing_user_by_email(self):
        # User exists (via signup) but isn't an Employee at this company yet.
        u = User.objects.create_user(
            username="existing", email="existing@x.com", password="x"
        )
        self.client.force_login(self.admin)
        res = self._post(
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "existing@x.com",
                "start_date": "2026-02-01",
            }
        )
        self.assertEqual(res.status_code, 201)
        emp = Employee.objects.get(email="existing@x.com")
        self.assertEqual(emp.user_id, u.id)

    def test_create_does_not_relink_if_user_already_employee_here(self):
        # User is already an Employee at this company → don't steal the
        # relationship from the existing Employee row (would violate
        # unique_employee_per_user_per_company).
        u = User.objects.create_user(
            username="existing", email="existing@x.com", password="x"
        )
        _emp(self.company, "existing@x.com", first="Existing", last="Person")
        Employee.objects.filter(email="existing@x.com").update(user=u)
        self.client.force_login(self.admin)
        # Creating a second employee with a different email won't link.
        res = self._post(
            {
                "first_name": "Another",
                "last_name": "Person",
                "email": "different@x.com",
                "start_date": "2026-02-01",
            }
        )
        self.assertEqual(res.status_code, 201)

    def test_create_scoped_to_session_company(self):
        self.client.force_login(self.admin)
        self._post(
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "jane@x.com",
                "start_date": "2026-02-01",
            }
        )
        emp = Employee.objects.get(email="jane@x.com")
        self.assertEqual(emp.company_id, self.company.id)

    def test_create_invalid_start_date_is_field_error(self):
        self.client.force_login(self.admin)
        res = self._post(
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "jane@x.com",
                "start_date": "not-a-date",
            }
        )
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"][-1], "start_date")

    def test_create_member_is_403(self):
        self.client.force_login(self.member)
        res = self._post(
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "jane@x.com",
                "start_date": "2026-02-01",
            }
        )
        self.assertEqual(res.status_code, 403)
