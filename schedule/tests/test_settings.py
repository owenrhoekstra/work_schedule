from datetime import date, timedelta

from django.contrib.auth.models import Group, Permission, User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from schedule.models import Company

from .factories import (
    make_employee,
    make_management_user,
    make_staff_user,
)

_LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}


def make_manager():
    return make_management_user(username="mgr")


@override_settings(CACHES=_LOCMEM_CACHES)
class DeactivationViewTests(TestCase):
    def setUp(self):
        self.client.force_login(make_manager())
        self.emp = make_employee()

    def test_immediate_deactivation_flips_user(self):
        user = make_staff_user("victim")
        self.emp.user = user
        self.emp.save()
        past = timezone.localdate() - timedelta(days=1)
        self.client.post(
            reverse("settings_deactivate_employee", args=[self.emp.pk]),
            {"last_day": past.isoformat()},
        )
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    def test_future_deactivation_keeps_user_active(self):
        user = make_staff_user("soonleaving")
        self.emp.user = user
        self.emp.save()
        future = timezone.localdate() + timedelta(days=30)
        self.client.post(
            reverse("settings_deactivate_employee", args=[self.emp.pk]),
            {"last_day": future.isoformat()},
        )
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_deactivation_closes_period(self):
        last = date(2026, 6, 30)
        self.client.post(
            reverse("settings_deactivate_employee", args=[self.emp.pk]),
            {"last_day": last.isoformat()},
        )
        self.assertEqual(self.emp.periods.first().end_date, date(2026, 7, 1))

    def test_cancel_reopens_period(self):
        self.client.post(
            reverse("settings_deactivate_employee", args=[self.emp.pk]),
            {"last_day": "2026-06-30"},
        )
        self.client.post(
            reverse("settings_cancel_deactivation", args=[self.emp.pk]),
        )
        self.emp.refresh_from_db()
        self.assertIsNone(self.emp.last_day)
        self.assertTrue(self.emp.is_active)
        self.assertIsNone(self.emp.periods.first().end_date)

    def test_cancel_reactivates_user(self):
        user = make_staff_user("cancelme")
        self.emp.user = user
        self.emp.save()
        past = timezone.localdate() - timedelta(days=1)
        self.client.post(
            reverse("settings_deactivate_employee", args=[self.emp.pk]),
            {"last_day": past.isoformat()},
        )
        self.client.post(
            reverse("settings_cancel_deactivation", args=[self.emp.pk]),
        )
        user.refresh_from_db()
        self.assertTrue(user.is_active)


def test_deactivate_closes_only_this_companys_periods(self):
    other = Company.objects.create(
        name="Other", slug="other", cycle_epoch=self.company.cycle_epoch
    )
    person = User.objects.create_user("shared", password="x")
    emp_here = make_employee(company=self.company, user=person)
    emp_there = make_employee(company=other, user=person)

    manager = make_management_user()
    self.client.force_login(manager)
    self.client.post(
        reverse("settings_deactivate_employee", args=[emp_here.pk]),
        {"last_day": (timezone.localdate() + timedelta(days=1)).isoformat()},
    )

    self.assertEqual(emp_here.periods.filter(end_date__isnull=True).count(), 0)
    self.assertEqual(emp_there.periods.filter(end_date__isnull=True).count(), 1)
    emp_there.refresh_from_db()
    self.assertTrue(emp_there.is_active)


def test_deactivate_other_company_employee_404s_and_changes_nothing(self):
    other = Company.objects.create(
        name="Other", slug="other", cycle_epoch=self.company.cycle_epoch
    )
    outsider = make_employee(company=other)

    self.client.force_login(make_management_user())
    resp = self.client.post(
        reverse("settings_deactivate_employee", args=[outsider.pk]),
        {"last_day": timezone.localdate().isoformat()},
    )

    self.assertEqual(resp.status_code, 404)
    self.assertEqual(outsider.periods.filter(end_date__isnull=True).count(), 1)


@override_settings(CACHES=_LOCMEM_CACHES)
class DeactivationPermissionTests(TestCase):
    """CodeRabbit #7: deactivation endpoints require the semantically
    matching perm.

    Deactivate = destructive → delete_employee.
    Cancel deactivation = restorative → change_employee.

    Both endpoints previously required change_employee while their
    buttons gated on delete_employee — a user with delete but not
    change saw the button and got a 403 on click.
    """

    def setUp(self):
        self.emp = make_employee()

    def _user_with(self, *codenames):
        user = User.objects.create_user(
            username="dtest_" + "_".join(codenames), password="p"
        )
        for codename in codenames:
            user.user_permissions.add(Permission.objects.get(codename=codename))
        mgmt, _ = Group.objects.get_or_create(name="Management")
        user.groups.add(mgmt)
        return user

    # ----- deactivate -----

    def test_deactivate_with_delete_employee_succeeds(self):
        user = self._user_with("view_employee", "delete_employee")
        self.client.force_login(user)
        resp = self.client.post(
            reverse("settings_deactivate_employee", args=[self.emp.pk]),
            {"last_day": (timezone.localdate() + timedelta(days=7)).isoformat()},
        )
        self.assertEqual(resp.status_code, 302)
        self.emp.refresh_from_db()
        self.assertFalse(self.emp.is_active)

    def test_deactivate_with_change_employee_only_gets_403(self):
        user = self._user_with("view_employee", "change_employee")
        self.client.force_login(user)
        resp = self.client.post(
            reverse("settings_deactivate_employee", args=[self.emp.pk]),
            {"last_day": (timezone.localdate() + timedelta(days=7)).isoformat()},
        )
        self.assertEqual(resp.status_code, 403)
        self.emp.refresh_from_db()
        self.assertTrue(self.emp.is_active)

    # ----- cancel deactivation -----

    def test_cancel_deactivation_with_change_employee_succeeds(self):
        self.emp.is_active = False
        self.emp.last_day = timezone.localdate() + timedelta(days=7)
        self.emp.save()
        user = self._user_with("view_employee", "change_employee")
        self.client.force_login(user)
        resp = self.client.post(
            reverse("settings_cancel_deactivation", args=[self.emp.pk]),
        )
        self.assertEqual(resp.status_code, 302)

    def test_cancel_deactivation_with_delete_employee_only_gets_403(self):
        self.emp.is_active = False
        self.emp.last_day = timezone.localdate() + timedelta(days=7)
        self.emp.save()
        user = self._user_with("view_employee", "delete_employee")
        self.client.force_login(user)
        resp = self.client.post(
            reverse("settings_cancel_deactivation", args=[self.emp.pk]),
        )
        self.assertEqual(resp.status_code, 403)
