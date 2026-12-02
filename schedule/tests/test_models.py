from datetime import date

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from schedule.models import (
    EmployeeTeam,
    Shift,
    ShiftOverride,
    Team,
    TeamRole,
    Title,
)

from .factories import make_company, make_employee, make_title


class EmployeeStrTests(TestCase):
    def test_with_title_shown(self):
        title = make_title("Dr.")
        emp = make_employee(title=title, first_name="Jane", last_name="Doe")
        self.assertEqual(str(emp), "Dr. Jane Doe")

    def test_with_title_hidden(self):
        company = make_company()
        title = Title.objects.create(name="Prof.", show_in_name=False, company=company)
        emp = make_employee(
            title=title, first_name="Jane", last_name="Doe", company=company
        )
        self.assertEqual(str(emp), "Jane Doe")

    def test_without_title(self):
        emp = make_employee(first_name="Jane", last_name="Doe")
        self.assertEqual(str(emp), "Jane Doe")


class UniqueConstraintsTests(TestCase):
    def test_two_active_employees_cannot_share_email(self):
        company = make_company()
        make_employee(email="x@example.com", company=company)
        with self.assertRaises(IntegrityError):
            make_employee(email="x@example.com", company=company)

    def test_inactive_employee_can_share_email_with_active(self):
        company = make_company()
        first = make_employee(email="x@example.com", company=company)
        first.is_active = False
        first.save()
        # Should succeed
        make_employee(email="x@example.com", company=company)

    def test_shift_unique_per_week_offset_and_day(self):
        emp = make_employee(with_pattern=True)
        pattern = emp.patterns.first()
        Shift.objects.create(
            pattern=pattern,
            week_offset=0,
            day=0,
            start_time="09:00",
            end_time="17:00",
        )
        with self.assertRaises(IntegrityError):
            Shift.objects.create(
                pattern=pattern,
                week_offset=0,
                day=0,
                start_time="10:00",
                end_time="18:00",
            )

    def test_shift_override_unique_per_date(self):
        emp = make_employee()
        d = timezone.localdate()
        ShiftOverride.objects.create(employee=emp, date=d, is_off=True)
        with self.assertRaises(IntegrityError):
            ShiftOverride.objects.create(employee=emp, date=d, is_off=False)


class OrderingTests(TestCase):
    def test_titles_ordered_by_display_then_name(self):
        company = make_company()
        Title.objects.create(name="Z", display_order=10, company=company)
        Title.objects.create(name="A", display_order=10, company=company)
        Title.objects.create(name="M", display_order=5, company=company)
        names = list(Title.objects.values_list("name", flat=True))
        self.assertEqual(names, ["M", "A", "Z"])


class EmploymentPeriodTests(TestCase):
    def test_str_open_period(self):
        emp = make_employee()
        period = emp.periods.first()
        self.assertIn("present", str(period))

    def test_str_closed_period(self):
        emp = make_employee()
        period = emp.periods.first()
        period.end_date = date(2026, 6, 30)
        period.save()
        self.assertIn("2026-06-30", str(period))


class DayOverrideTests(TestCase):
    def test_str(self):
        from schedule.models import DayOverride

        d = DayOverride.objects.create(
            date=date(2026, 12, 25), status="holiday", company=make_company()
        )
        self.assertIn("Holiday", str(d))


class EmployeeTeamIntegrityTests(TestCase):
    def setUp(self):
        self.company = make_company()
        self.team_a = Team.objects.create(company=self.company, name="Kitchen")
        self.team_b = Team.objects.create(company=self.company, name="Front")
        self.role_a = TeamRole.objects.create(team=self.team_a, name="Head Chef")
        self.employee = make_employee(company=self.company)

    def test_role_from_wrong_team_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            EmployeeTeam.objects.create(
                employee=self.employee,
                team=self.team_b,
                role=self.role_a,  # role belongs to team_a
                valid_from=timezone.localdate(),
            )
        self.assertIn("role", ctx.exception.message_dict)

    def test_role_from_correct_team_accepted(self):
        et = EmployeeTeam.objects.create(
            employee=self.employee,
            team=self.team_a,
            role=self.role_a,
            valid_from=timezone.localdate(),
        )
        self.assertEqual(et.role, self.role_a)

    def test_null_role_accepted(self):
        et = EmployeeTeam.objects.create(
            employee=self.employee,
            team=self.team_b,
            role=None,
            valid_from=timezone.localdate(),
        )
        self.assertIsNone(et.role)

    def test_cross_company_assignment_rejected(self):
        other_company = make_company(name="Other", slug="other-co")
        other_team = Team.objects.create(company=other_company, name="Kitchen")
        with self.assertRaises(ValidationError) as ctx:
            EmployeeTeam.objects.create(
                employee=self.employee,
                team=other_team,
                valid_from=timezone.localdate(),
            )
        self.assertIn("team", ctx.exception.message_dict)
