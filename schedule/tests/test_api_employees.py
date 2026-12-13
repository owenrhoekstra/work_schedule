"""Tests for /api/v1/employees/ and /api/v1/employees/options/, plus employee
reactivation (service + API).

Service tests call services.reactivate_employee directly. API tests assume
the router is mounted at /api/v1/employees/ and that a user with a single
active membership auto-resolves request.company (TenantMiddleware); if your
suite has a helper that pins the session company, use it in `_post`.
"""

import json
from datetime import date, time, timedelta
from unittest import mock

from django.contrib.auth.models import Permission, User
from django.template.loader import render_to_string
from django.test import TestCase, override_settings
from django.utils import timezone

from schedule import notifications, services
from schedule.errors import FieldError, RuleError
from schedule.models import (
    Company,
    CompanyMembership,
    Employee,
    EmployeeTeam,
    EmploymentPeriod,
    Shift,
    ShiftPattern,
    TeamMembership,
    Title,
)
from schedule.tests.factories import make_manager_user

from .factories import (
    make_company,
    make_employee,
    make_management_user,
    make_team,
    make_team_role,
    make_viewer_user,
)

_LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}

WELCOME_BACK = "schedule.notifications.send_welcome_back_email"
WELCOME = "schedule.notifications.send_welcome_email"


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


def _monday(d):
    return d - timedelta(days=d.weekday())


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


class ReactivateBase(TestCase):
    def setUp(self):
        self.company = make_company()
        self.today = timezone.localdate()
        self.hired = self.today - timedelta(days=200)
        self.last_day = self.today - timedelta(days=20)

    def make_former(self, email="former@example.com", **kwargs):
        """An employee as settings_deactivate_employee leaves them."""
        emp = make_employee(
            email=email, company=self.company, start_date=self.hired, **kwargs
        )
        emp.is_active = False
        emp.last_day = self.last_day
        emp.save(update_fields=["is_active", "last_day"])
        emp.periods.filter(end_date__isnull=True).update(
            end_date=self.last_day + timedelta(days=1)
        )
        return emp

    def reactivate(self, emp, **kw):
        kw.setdefault("start_date", self.today)
        kw.setdefault("resume_pattern", True)
        kw.setdefault("keep_teams", True)
        return services.reactivate_employee(emp, **kw)


@override_settings(CACHES=_LOCMEM_CACHES)
class ReactivateServiceTests(ReactivateBase):
    # -- core ---------------------------------------------------------------

    def test_opens_new_period_and_clears_last_day(self):
        emp = self.make_former()
        self.reactivate(emp)
        emp.refresh_from_db()
        self.assertTrue(emp.is_active)
        self.assertIsNone(emp.last_day)
        open_periods = emp.periods.filter(end_date__isnull=True)
        self.assertEqual(open_periods.count(), 1)
        self.assertEqual(open_periods.get().start_date, self.today)

    def test_keeps_hire_date_and_old_period(self):
        emp = self.make_former()
        self.reactivate(emp)
        emp.refresh_from_db()
        self.assertEqual(emp.start_date, self.hired)
        old = emp.periods.get(end_date__isnull=False)
        self.assertEqual(old.start_date, self.hired)
        self.assertEqual(old.end_date, self.last_day + timedelta(days=1))

    def test_rejects_employee_with_no_last_day(self):
        emp = make_employee(company=self.company)
        with self.assertRaises(RuleError):
            self.reactivate(emp)

    def test_rejects_future_last_day(self):
        emp = make_employee(company=self.company, start_date=self.hired)
        emp.is_active = False
        emp.last_day = self.today + timedelta(days=5)
        emp.save(update_fields=["is_active", "last_day"])
        with self.assertRaises(RuleError):
            self.reactivate(emp)

    def test_second_call_is_rejected(self):
        emp = self.make_former()
        self.reactivate(emp)
        with self.assertRaises(RuleError):
            self.reactivate(emp)

    def test_rejects_existing_open_period(self):
        emp = self.make_former()
        EmploymentPeriod.objects.create(employee=emp, start_date=self.last_day)
        with self.assertRaises(RuleError):
            self.reactivate(emp)

    # -- start date ---------------------------------------------------------

    def test_start_before_day_after_last_day_is_a_field_error(self):
        emp = self.make_former()
        with self.assertRaises(FieldError) as ctx:
            self.reactivate(emp, start_date=self.last_day)
        self.assertEqual(ctx.exception.field, "start_date")
        emp.refresh_from_db()
        self.assertFalse(emp.is_active)

    def test_start_on_day_after_last_day_is_allowed(self):
        emp = self.make_former()
        self.reactivate(emp, start_date=self.last_day + timedelta(days=1))
        self.assertTrue(
            emp.periods.filter(
                end_date__isnull=True, start_date=self.last_day + timedelta(days=1)
            ).exists()
        )

    # -- email --------------------------------------------------------------

    def test_rejects_when_active_employee_took_the_email(self):
        emp = self.make_former(email="taken@example.com")
        make_employee(email="taken@example.com", company=self.company)
        with self.assertRaises(RuleError):
            self.reactivate(emp)
        emp.refresh_from_db()
        self.assertEqual(emp.last_day, self.last_day)
        self.assertFalse(emp.is_active)

    def test_same_email_in_another_company_is_fine(self):
        emp = self.make_former(email="shared@example.com")
        other = make_company(name="Other")
        make_employee(email="shared@example.com", company=other)
        self.reactivate(emp)
        emp.refresh_from_db()
        self.assertTrue(emp.is_active)

    # -- teams --------------------------------------------------------------

    def _link(self, emp, name, **kw):
        team = make_team(company=self.company, name=name)
        return EmployeeTeam.objects.create(employee=emp, team=team, **kw)

    def test_keep_teams_leaves_links_open(self):
        emp = self.make_former()
        link = self._link(emp, "Kitchen", is_default=True, valid_from=self.hired)
        result = self.reactivate(emp, keep_teams=True)
        link.refresh_from_db()
        self.assertIsNone(link.valid_to)
        self.assertEqual(result.teams_closed, 0)

    def test_clearing_teams_closes_links_at_departure(self):
        emp = self.make_former()
        link = self._link(emp, "Kitchen", is_default=True, valid_from=self.hired)
        result = self.reactivate(emp, keep_teams=False)
        link.refresh_from_db()
        self.assertEqual(link.valid_to, self.last_day + timedelta(days=1))
        self.assertEqual(result.teams_closed, 1)
        self.assertFalse(emp.team_links.filter(valid_to__isnull=True).exists())

    def test_clearing_teams_deletes_links_created_after_departure(self):
        emp = self.make_former()
        late = self._link(emp, "Front", valid_from=self.last_day + timedelta(days=5))
        self.reactivate(emp, keep_teams=False)
        self.assertFalse(EmployeeTeam.objects.filter(pk=late.pk).exists())

    def test_clearing_teams_does_not_touch_other_employees(self):
        emp = self.make_former()
        bystander = make_employee(
            email="by@example.com",
            company=self.company,
            role=make_team_role(company=self.company),
        )
        self.reactivate(emp, keep_teams=False)
        self.assertTrue(bystander.team_links.filter(valid_to__isnull=True).exists())

    # -- patterns: resume ---------------------------------------------------

    def _closed_pattern(self, emp, closed_to, cycle_weeks=2):
        pattern = ShiftPattern.objects.create(
            employee=emp,
            effective_from=_monday(self.hired),
            effective_to=closed_to,
            cycle_weeks=cycle_weeks,
        )
        Shift.objects.create(
            pattern=pattern,
            week_offset=1,
            day=2,
            start_time=time(9, 0),
            end_time=time(17, 0),
        )
        return pattern

    def test_closed_pattern_is_copied_forward_not_reopened(self):
        emp = self.make_former()
        closed_to = _monday(self.hired) + timedelta(days=28)
        old = self._closed_pattern(emp, closed_to)

        result = self.reactivate(emp, resume_pattern=True)

        old.refresh_from_db()
        self.assertEqual(old.effective_to, closed_to)  # history untouched
        new = emp.patterns.get(effective_from=_monday(self.today))
        self.assertIsNone(new.effective_to)
        self.assertEqual(new.cycle_weeks, 2)
        self.assertEqual(
            list(
                new.shifts.values_list("week_offset", "day", "start_time", "end_time")
            ),
            [(1, 2, time(9, 0), time(17, 0))],
        )
        self.assertTrue(result.pattern_resumed)

    def test_original_keeps_its_own_shifts(self):
        emp = self.make_former()
        old = self._closed_pattern(emp, _monday(self.hired) + timedelta(days=28))
        self.reactivate(emp, resume_pattern=True)
        self.assertEqual(old.shifts.count(), 1)

    def test_pattern_running_into_the_return_week_is_left_alone(self):
        emp = self.make_former()
        runs_to = _monday(self.today) + timedelta(days=7)
        pattern = self._closed_pattern(emp, runs_to)
        result = self.reactivate(emp, resume_pattern=True)
        pattern.refresh_from_db()
        self.assertEqual(pattern.effective_to, runs_to)
        self.assertEqual(emp.patterns.count(), 1)
        self.assertFalse(result.pattern_resumed)

    def test_resume_same_week_return_starts_the_copy_the_following_monday(self):
        # Left Wednesday, back Friday. A copy starting that Monday would add
        # default shifts to Monday to Wednesday of the earlier stint.
        wednesday = _monday(self.today - timedelta(days=30)) + timedelta(days=2)
        self.last_day = wednesday
        emp = self.make_former()
        closed_to = _monday(self.hired) + timedelta(days=28)
        old = self._closed_pattern(emp, closed_to)
        friday = wednesday + timedelta(days=2)

        result = self.reactivate(emp, start_date=friday, resume_pattern=True)

        old.refresh_from_db()
        self.assertEqual(old.effective_to, closed_to)
        self.assertTrue(result.pattern_resumed)
        copy = emp.patterns.exclude(pk=old.pk).get()
        self.assertEqual(copy.effective_from, _monday(friday) + timedelta(days=7))
        self.assertFalse(emp.patterns.filter(effective_from=_monday(friday)).exists())

    def test_resume_leaves_an_open_pattern_alone(self):
        emp = self.make_former(with_pattern=True)
        result = self.reactivate(emp, resume_pattern=True)
        self.assertIsNone(emp.patterns.get().effective_to)
        self.assertFalse(result.pattern_resumed)

    def test_resume_with_no_patterns_is_a_noop(self):
        emp = self.make_former()
        result = self.reactivate(emp, resume_pattern=True)
        self.assertFalse(result.pattern_resumed)

    # -- patterns: fresh ----------------------------------------------------

    def test_fresh_closes_open_pattern_at_start_week(self):
        emp = self.make_former(with_pattern=True)
        result = self.reactivate(emp, resume_pattern=False)
        self.assertEqual(emp.patterns.get().effective_to, _monday(self.today))
        self.assertEqual(result.patterns_closed, 1)

    def test_fresh_deletes_patterns_that_start_after_departure(self):
        emp = self.make_former(with_pattern=True)
        late = ShiftPattern.objects.create(
            employee=emp,
            effective_from=_monday(self.last_day) + timedelta(days=14),
        )
        result = self.reactivate(emp, resume_pattern=False)
        self.assertFalse(ShiftPattern.objects.filter(pk=late.pk).exists())
        self.assertEqual(result.patterns_deleted, 1)

    def test_fresh_keeps_history_from_the_earlier_stint(self):
        emp = self.make_former()
        first_from = _monday(self.hired)
        switch = first_from + timedelta(days=28)
        first = ShiftPattern.objects.create(
            employee=emp, effective_from=first_from, effective_to=switch
        )
        second = ShiftPattern.objects.create(employee=emp, effective_from=switch)
        self.reactivate(emp, resume_pattern=False)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.effective_to, switch)
        self.assertEqual(second.effective_to, _monday(self.today))

    def test_fresh_with_future_start_closes_at_that_weeks_monday(self):
        emp = self.make_former(with_pattern=True)
        start = self.today + timedelta(days=10)
        self.reactivate(emp, start_date=start, resume_pattern=False)
        self.assertEqual(emp.patterns.get().effective_to, _monday(start))

    def test_fresh_ends_a_pattern_that_began_the_week_they_left(self):
        # Left on a Wednesday, back that Friday: the same Monday-to-Saturday week.
        wednesday = _monday(self.today - timedelta(days=30)) + timedelta(days=2)
        self.last_day = wednesday
        emp = self.make_former()
        friday = wednesday + timedelta(days=2)
        week_monday = _monday(friday)
        pattern = ShiftPattern.objects.create(employee=emp, effective_from=week_monday)

        result = self.reactivate(emp, start_date=friday, resume_pattern=False)

        pattern.refresh_from_db()
        self.assertEqual(pattern.effective_to, week_monday + timedelta(days=7))
        self.assertEqual(result.patterns_closed, 1)
        self.assertEqual(result.patterns_deleted, 0)

    def test_fresh_same_week_return_keeps_the_earlier_stints_days(self):
        # Their pattern covered Monday to Wednesday of the week they left.
        # Closing it at that Monday would strip those worked days.
        wednesday = _monday(self.today - timedelta(days=30)) + timedelta(days=2)
        self.last_day = wednesday
        emp = self.make_former(with_pattern=True)
        friday = wednesday + timedelta(days=2)

        self.reactivate(emp, start_date=friday, resume_pattern=False)

        self.assertEqual(
            emp.patterns.get().effective_to, _monday(friday) + timedelta(days=7)
        )

    # -- linked user --------------------------------------------------------

    def test_inactive_user_is_reactivated(self):
        user = User.objects.create_user("returning", password="pass")
        user.is_active = False
        user.save()
        emp = self.make_former(user=user)
        result = self.reactivate(emp)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(result.user_reactivated)

    def test_active_user_is_left_alone(self):
        user = User.objects.create_user("stillactive", password="pass")
        emp = self.make_former(user=user)
        result = self.reactivate(emp)
        self.assertFalse(result.user_reactivated)

    def test_employee_without_user_is_fine(self):
        emp = self.make_former()
        result = self.reactivate(emp)
        self.assertFalse(result.user_reactivated)


@override_settings(CACHES=_LOCMEM_CACHES)
class ReactivateApiTests(ReactivateBase):
    URL = "/api/v1/employees/{}/reactivate/"

    def setUp(self):
        super().setUp()
        self.admin = make_management_user(company=self.company)

    def _post(self, user, emp_id, body=None):
        self.client.force_login(user)
        payload = {"start_date": self.today.isoformat()}
        payload.update(body or {})
        return self.client.post(
            self.URL.format(emp_id),
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_admin_reactivates(self):
        emp = self.make_former()
        res = self._post(self.admin, emp.pk)
        self.assertEqual(res.status_code, 200, res.content)
        body = res.json()
        self.assertIsNone(body["employee"]["last_day"])
        self.assertTrue(body["employee"]["is_active"])
        self.assertFalse(body["user_reactivated"])
        emp.refresh_from_db()
        self.assertIsNone(emp.last_day)

    def test_options_are_passed_through(self):
        emp = self.make_former(with_pattern=True)
        res = self._post(
            self.admin, emp.pk, {"resume_pattern": False, "keep_teams": False}
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(emp.patterns.get().effective_to, _monday(self.today))

    def test_anonymous_is_rejected(self):
        emp = self.make_former()
        res = self.client.post(
            self.URL.format(emp.pk),
            data=json.dumps({"start_date": self.today.isoformat()}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 401)

    def test_non_admin_with_perms_is_forbidden(self):
        emp = self.make_former()
        res = self._post(make_manager_user(company=self.company), emp.pk)
        self.assertEqual(res.status_code, 403)

    def test_viewer_is_forbidden(self):
        emp = self.make_former()
        res = self._post(make_viewer_user(company=self.company), emp.pk)
        self.assertEqual(res.status_code, 403)

    def test_other_companys_employee_is_404(self):
        other = make_company(name="Other")
        emp = make_employee(
            email="away@example.com", company=other, start_date=self.hired
        )
        emp.is_active = False
        emp.last_day = self.last_day
        emp.save(update_fields=["is_active", "last_day"])
        emp.periods.filter(end_date__isnull=True).update(
            end_date=self.last_day + timedelta(days=1)
        )
        res = self._post(self.admin, emp.pk)
        self.assertEqual(res.status_code, 404)
        emp.refresh_from_db()
        self.assertEqual(emp.last_day, self.last_day)

    def test_active_employee_is_409(self):
        emp = make_employee(company=self.company)
        res = self._post(self.admin, emp.pk)
        self.assertEqual(res.status_code, 409)

    def test_early_start_date_is_422(self):
        emp = self.make_former()
        res = self._post(self.admin, emp.pk, {"start_date": self.last_day.isoformat()})
        self.assertEqual(res.status_code, 422)

    def test_garbage_date_is_422(self):
        emp = self.make_former()
        res = self._post(self.admin, emp.pk, {"start_date": "not-a-date"})
        self.assertEqual(res.status_code, 422)

    def test_email_collision_is_409(self):
        emp = self.make_former(email="dup@example.com")
        make_employee(email="dup@example.com", company=self.company)
        res = self._post(self.admin, emp.pk)
        self.assertEqual(res.status_code, 409)

    # -- authorization paths ------------------------------------------------
    # None of these users is in the Platform Admin group, so each one
    # exercises the company-admin check on its own.

    def _plain_user(self, username, role="member"):
        user = User.objects.create_user(
            username, password="pass", email=f"{username}@example.com"
        )
        CompanyMembership.objects.create(
            user=user, company=self.company, role=role, status="active"
        )
        return user

    def _grant(self, user, *codenames):
        for codename in codenames:
            user.user_permissions.add(
                Permission.objects.get(
                    codename=codename, content_type__app_label="schedule"
                )
            )

    def _assert_still_former(self, emp):
        emp.refresh_from_db()
        self.assertFalse(emp.is_active)
        self.assertEqual(emp.last_day, self.last_day)
        self.assertFalse(emp.periods.filter(end_date__isnull=True).exists())

    def test_company_admin_with_the_perm_is_allowed(self):
        admin = self._plain_user("planner", role="admin")
        self._grant(admin, "delete_employee")
        self.assertFalse(admin.groups.filter(name="Platform Admin").exists())
        emp = self.make_former()
        res = self._post(admin, emp.pk)
        self.assertEqual(res.status_code, 200, res.content)
        emp.refresh_from_db()
        self.assertTrue(emp.is_active)

    def test_company_admin_without_the_perm_is_forbidden(self):
        admin = self._plain_user("bareadmin", role="admin")
        emp = self.make_former()
        res = self._post(admin, emp.pk)
        self.assertEqual(res.status_code, 403)
        self._assert_still_former(emp)

    def test_team_admin_with_the_perm_is_forbidden(self):
        team = make_team(company=self.company)
        team_admin = self._plain_user("teamlead", role="member")
        self._grant(team_admin, "delete_employee")
        TeamMembership.objects.create(
            user=team_admin, team=team, role="admin", valid_from=self.hired
        )
        emp = self.make_former()
        res = self._post(team_admin, emp.pk)
        self.assertEqual(res.status_code, 403)
        self._assert_still_former(emp)


class NotifyBase(TestCase):
    def setUp(self):
        self.company = make_company()
        self.today = timezone.localdate()
        self.hired = self.today - timedelta(days=200)
        self.last_day = self.today - timedelta(days=20)

    def make_former(self, email="former@example.com", **kwargs):
        emp = make_employee(
            email=email, company=self.company, start_date=self.hired, **kwargs
        )
        emp.is_active = False
        emp.last_day = self.last_day
        emp.save(update_fields=["is_active", "last_day"])
        emp.periods.filter(end_date__isnull=True).update(
            end_date=self.last_day + timedelta(days=1)
        )
        return emp

    def make_linked_former(self):
        user = User.objects.create_user("returning", password="pass")
        return self.make_former(user=user)

    def reactivate(self, emp, **kw):
        kw.setdefault("start_date", self.today)
        kw.setdefault("resume_pattern", True)
        kw.setdefault("keep_teams", True)
        return services.reactivate_employee(emp, **kw)


@override_settings(CACHES=_LOCMEM_CACHES)
class ReactivateNotifyServiceTests(NotifyBase):
    def test_no_email_unless_asked(self):
        emp = self.make_linked_former()
        with mock.patch(WELCOME_BACK) as back, mock.patch(WELCOME) as welcome:
            result = self.reactivate(emp)
        back.assert_not_called()
        welcome.assert_not_called()
        self.assertFalse(result.notification_sent)
        self.assertIsNone(result.notification_error)

    def test_linked_user_gets_welcome_back(self):
        emp = self.make_linked_former()
        with (
            mock.patch(WELCOME_BACK, return_value=(True, None)) as back,
            mock.patch(WELCOME) as welcome,
        ):
            result = self.reactivate(emp, notify=True)
        back.assert_called_once()
        called_employee, called_start = back.call_args.args
        self.assertEqual(called_employee.pk, emp.pk)
        self.assertEqual(called_start, self.today)
        welcome.assert_not_called()
        self.assertTrue(result.notification_sent)
        self.assertIsNone(result.notification_error)

    def test_employee_without_user_gets_the_signup_welcome(self):
        emp = self.make_former()
        with (
            mock.patch(WELCOME_BACK) as back,
            mock.patch(WELCOME, return_value=(True, None)) as welcome,
        ):
            result = self.reactivate(emp, notify=True)
        welcome.assert_called_once()
        back.assert_not_called()
        self.assertTrue(result.notification_sent)

    def test_failed_email_does_not_undo_the_reactivation(self):
        emp = self.make_linked_former()
        with mock.patch(WELCOME_BACK, return_value=(False, "Could not send email.")):
            result = self.reactivate(emp, notify=True)
        self.assertFalse(result.notification_sent)
        self.assertEqual(result.notification_error, "Could not send email.")
        emp.refresh_from_db()
        self.assertTrue(emp.is_active)
        self.assertIsNone(emp.last_day)

    def test_no_email_when_reactivation_is_rejected(self):
        emp = make_employee(company=self.company)  # not a former employee
        with mock.patch(WELCOME_BACK) as back, mock.patch(WELCOME) as welcome:
            with self.assertRaises(RuleError):
                self.reactivate(emp, notify=True)
        back.assert_not_called()
        welcome.assert_not_called()

    def test_email_goes_to_a_reactivated_user_not_a_stale_one(self):
        """The eligibility check reads employee.user.is_active, so the
        user must already be switched back on when the email is built."""
        user = User.objects.create_user("returning", password="pass")
        user.is_active = False
        user.save()
        emp = self.make_former(user=user)
        seen = {}

        def capture(employee, start_date):
            seen["user_active"] = employee.user.is_active
            seen["last_day"] = employee.last_day
            return True, None

        with mock.patch(WELCOME_BACK, side_effect=capture):
            self.reactivate(emp, notify=True)
        self.assertTrue(seen["user_active"])
        self.assertIsNone(seen["last_day"])

    def test_email_exception_is_reported_not_raised(self):
        emp = self.make_linked_former()
        with mock.patch(WELCOME_BACK, side_effect=RuntimeError("cache down")):
            with self.assertLogs("schedule.services", level="ERROR"):
                result = self.reactivate(emp, notify=True)
        self.assertFalse(result.notification_sent)
        self.assertEqual(
            result.notification_error, "Could not send email. Please try again."
        )
        emp.refresh_from_db()
        self.assertTrue(emp.is_active)
        self.assertIsNone(emp.last_day)


@override_settings(CACHES=_LOCMEM_CACHES)
class WelcomeBackEmailTests(NotifyBase):
    def test_sends_with_the_right_template_and_context(self):
        emp = self.make_linked_former()
        emp.last_day = None
        emp.is_active = True
        emp.save(update_fields=["is_active", "last_day"])
        with mock.patch("schedule.notifications.send_email") as send:
            ok, error = notifications.send_welcome_back_email(emp, self.today)
        self.assertTrue(ok)
        self.assertIsNone(error)
        kwargs = send.call_args.kwargs
        self.assertEqual(kwargs["template"], "emails/welcome_back.html")
        self.assertEqual(kwargs["to"], emp.email)
        self.assertEqual(kwargs["context"]["start_date"], self.today)
        self.assertIn("login_url", kwargs["context"])

    def test_refuses_an_employee_with_no_account(self):
        emp = self.make_former()
        emp.last_day = None
        emp.save(update_fields=["last_day"])
        with mock.patch("schedule.notifications.send_email") as send:
            ok, error = notifications.send_welcome_back_email(emp, self.today)
        self.assertFalse(ok)
        self.assertIn("hasn't signed up", error)
        send.assert_not_called()

    def test_second_send_inside_the_cooldown_is_refused(self):
        emp = self.make_linked_former()
        emp.last_day = None
        emp.save(update_fields=["last_day"])
        with mock.patch("schedule.notifications.send_email"):
            first = notifications.send_welcome_back_email(emp, self.today)
            second = notifications.send_welcome_back_email(emp, self.today)
        self.assertTrue(first[0])
        self.assertFalse(second[0])

    def test_both_templates_render(self):
        ctx = {
            "employee_name": "Jordan",
            "start_date": self.today,
            "login_url": "https://example.com/accounts/login/",
            "app_name": "Test App",
            "site_url": "https://example.com",
        }
        html = render_to_string("emails/welcome_back.html", ctx)
        text = render_to_string("emails/welcome_back.txt", ctx)
        for body in (html, text):
            self.assertIn("Jordan", body)
            self.assertIn("https://example.com/accounts/login/", body)
        self.assertIn(f"{self.today:%B} {self.today.day}", text)


@override_settings(CACHES=_LOCMEM_CACHES)
class ReactivateNotifyApiTests(NotifyBase):
    URL = "/api/v1/employees/{}/reactivate/"

    def setUp(self):
        super().setUp()
        self.admin = make_management_user(company=self.company)

    def _post(self, emp, **body):
        self.client.force_login(self.admin)
        payload = {"start_date": self.today.isoformat(), **body}
        return self.client.post(
            self.URL.format(emp.pk),
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_default_request_reports_no_notification(self):
        emp = self.make_linked_former()
        res = self._post(emp)
        self.assertEqual(res.status_code, 200, res.content)
        body = res.json()
        self.assertFalse(body["notification_sent"])
        self.assertIsNone(body["notification_error"])

    def test_notify_true_reports_success(self):
        emp = self.make_linked_former()
        with mock.patch(WELCOME_BACK, return_value=(True, None)):
            res = self._post(emp, notify=True)
        self.assertEqual(res.status_code, 200, res.content)
        self.assertTrue(res.json()["notification_sent"])

    def test_notify_failure_is_200_with_the_error(self):
        emp = self.make_linked_former()
        with mock.patch(WELCOME_BACK, return_value=(False, "Could not send email.")):
            res = self._post(emp, notify=True)
        self.assertEqual(res.status_code, 200, res.content)
        body = res.json()
        self.assertFalse(body["notification_sent"])
        self.assertEqual(body["notification_error"], "Could not send email.")
        self.assertTrue(body["employee"]["is_active"])
