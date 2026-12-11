from datetime import date

from django.db import IntegrityError, transaction
from django.test import TestCase

from schedule.models import EmploymentPeriod

from .factories import make_employee


class EmploymentPeriodSignalTests(TestCase):
    def test_creating_employee_creates_period(self):
        emp = make_employee(start_date=date(2026, 1, 1))
        self.assertEqual(emp.periods.count(), 1)
        period = emp.periods.first()
        self.assertEqual(period.start_date, date(2026, 1, 1))
        self.assertIsNone(period.end_date)

    def test_employee_with_last_day_on_create_gets_closed_period(self):
        emp = make_employee(
            start_date=date(2026, 1, 1),
            last_day=date(2026, 3, 31),
        )
        period = emp.periods.first()
        self.assertEqual(period.end_date, date(2026, 4, 1))

    def test_existing_employee_update_does_not_create_second_period(self):
        emp = make_employee()
        self.assertEqual(emp.periods.count(), 1)
        emp.first_name = "Changed"
        emp.save()
        self.assertEqual(emp.periods.count(), 1)

    def test_resave_does_not_create_another_period(self):
        emp = make_employee()
        # Close the signal's period so a second open one is legal.
        emp.periods.update(end_date=date(2029, 12, 31))
        EmploymentPeriod.objects.create(
            employee=emp, start_date=date(2030, 1, 1), end_date=None
        )
        emp.save()
        self.assertEqual(emp.periods.count(), 2)

    def test_second_open_period_is_rejected(self):
        emp = make_employee()  # signal already created one open period
        with self.assertRaises(IntegrityError), transaction.atomic():
            EmploymentPeriod.objects.create(
                employee=emp, start_date=date(2030, 1, 1), end_date=None
            )
        self.assertEqual(emp.periods.filter(end_date__isnull=True).count(), 1)
