from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group, Permission, User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from schedule.models import Employee, ShiftOverride, ShiftPattern, Title

from .factories import (
    make_company,
    make_employee,
    make_management_user,
    make_manager_user,
    make_staff_user,
    make_superuser,
    make_team_role,
)

_LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}


@override_settings(CACHES=_LOCMEM_CACHES)
class SendWelcomeViewTests(TestCase):
    def setUp(self):
        self.admin = make_superuser()
        self.client.force_login(self.admin)
        self.emp = make_employee()

    @patch("schedule.notifications.send_email")
    def test_success(self, mock_send):
        resp = self.client.post(reverse("send_welcome", args=[self.emp.pk]))
        self.assertEqual(resp.status_code, 302)
        mock_send.assert_called_once()

    @patch("schedule.notifications.send_email")
    def test_cooldown_blocks(self, mock_send):
        self.client.post(reverse("send_welcome", args=[self.emp.pk]))
        mock_send.reset_mock()
        self.client.post(reverse("send_welcome", args=[self.emp.pk]))
        mock_send.assert_not_called()

    @patch("schedule.notifications.send_email")
    def test_next_employee_defaults_redirects_there(self, mock_send):
        resp = self.client.post(
            reverse("send_welcome", args=[self.emp.pk]),
            {"next": "employee_defaults"},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse("employee_defaults", args=[self.emp.pk]))

    @patch("schedule.notifications.send_email")
    def test_missing_next_defaults_to_employee_defaults(self, mock_send):
        resp = self.client.post(reverse("send_welcome", args=[self.emp.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse("employee_defaults", args=[self.emp.pk]))


@override_settings(CACHES=_LOCMEM_CACHES)
class WriteWithoutReadPermissionTests(TestCase):
    """CodeRabbit #3 regression: write endpoints require the read perm.

    Distinct from Sec006AccessMatrixTests. That class exercises the
    Management gate with a perm-only user (has ALL schedule perms, not
    in Management). This class exercises the read-perm gate with a
    write-only user (in Management, has the write perm, lacks the
    read perm). Each view has TWO @permission_required decorators
    post-CR#3; this class pins the second one.

    Views chosen: one per read perm kind (view_shift for roster-
    rendering endpoints, view_employee for pattern-rendering endpoints).
    """

    def setUp(self):
        self.role = make_team_role()
        self.emp = make_employee(role=self.role, with_pattern=True)

    def _write_only_user(self, *write_codenames):
        user = User.objects.create_user(
            username="writeonly_" + "_".join(write_codenames), password="p"
        )
        for codename in write_codenames:
            user.user_permissions.add(Permission.objects.get(codename=codename))
        mgmt, _ = Group.objects.get_or_create(name="Management")
        user.groups.add(mgmt)
        return user

    def test_schedule_change_requires_view_employee(self):
        user = self._write_only_user("change_shift")
        self.client.force_login(user)
        resp = self.client.get(reverse("schedule_change", args=[self.emp.pk]))
        self.assertEqual(resp.status_code, 403)
