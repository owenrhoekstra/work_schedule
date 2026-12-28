"""Write-side services for the schedule app.

Pure mutations that both the Django HTML views and the Ninja API
endpoints call. No HTTP concerns, no authz — callers validate
permissions and day-override state before invoking.

Companion to selectors.py (reads). Together they're the seam that lets
HTML and API stay consistent as the SPA replaces Django templates.
"""

import logging
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from schedule.admin_grants import grant_member_baseline_perms
from schedule.errors import FieldError, RuleError
from schedule.models import Company

from . import notifications
from .models import (
    CompanyMembership,
    Employee,
    EmploymentPeriod,
    Shift,
    ShiftOverride,
    ShiftPattern,
)
from .scheduling import _cell_display, _ordinal, _parse_time

logger = logging.getLogger(__name__)


class OverrideError(Exception):
    """Raised when an override mutation is rejected."""


@dataclass
class OverrideResult:
    previous_display: str
    new_display: str
    notification_sent: bool
    notification_error: str | None


@transaction.atomic
def apply_override(
    employee: Employee,
    override_date: date,
    action: str,
    start_str: str | None,
    end_str: str | None,
    notify: bool,
) -> OverrideResult:
    """Create, update, or clear a per-day shift override.

    Mirrors the mutation half of views.set_override. Returns
    OverrideResult with the display before and after plus notification
    outcome. Raises OverrideError for invalid input.

    `action`:
        "save"  — set start_time/end_time from start_str/end_str
        "off"   — mark the day off entirely
        "reset" — delete the override, falling back to the default pattern

    Notifications are sent only when `notify` is set AND the display
    actually changed. A no-op save with notify=True returns
    notification_sent=False, notification_error=None — no message, no
    email, matching the Django view's pre-refactor behavior.
    """
    if action not in ("save", "off", "reset"):
        raise OverrideError(f"Unknown action: {action!r}")

    previous_display = _cell_display(employee, override_date)

    if action == "reset":
        ShiftOverride.objects.filter(employee=employee, date=override_date).delete()
    elif action == "off":
        ShiftOverride.objects.update_or_create(
            employee=employee,
            date=override_date,
            defaults={"is_off": True, "start_time": None, "end_time": None},
        )
    else:  # save
        try:
            start = _parse_time(start_str)
            end = _parse_time(end_str)
        except ValueError as exc:
            raise OverrideError(str(exc)) from exc
        if start is None or end is None:
            raise OverrideError("Set both start and end time.")
        if end <= start:
            raise OverrideError("End time must be after start time.")
        ShiftOverride.objects.update_or_create(
            employee=employee,
            date=override_date,
            defaults={"is_off": False, "start_time": start, "end_time": end},
        )

    new_display = _cell_display(employee, override_date)

    notification_sent = False
    notification_error: str | None = None
    if notify and previous_display != new_display:
        ok, error = notifications.send_shift_changes_email(
            employee,
            [
                {
                    "label": override_date.strftime("%A, %B ")
                    + _ordinal(override_date.day),
                    "old": previous_display,
                    "new": new_display,
                }
            ],
            kind="override",
        )
        notification_sent = ok
        notification_error = None if ok else error

    return OverrideResult(
        previous_display=previous_display,
        new_display=new_display,
        notification_sent=notification_sent,
        notification_error=notification_error,
    )


# ---------------------------------------------------------------------------
# Append to schedule/services.py (and add the two imports at the top).
#
#   from schedule.errors import FieldError, RuleError
#   from schedule.models import Company        # if not already imported
# ---------------------------------------------------------------------------


def update_company(company, *, name=None, allow_member_view_all=None):
    """Update the settings-editable fields of a company.

    None means "leave unchanged". The slug is deliberately never touched:
    it's an identifier (unique, reserved for per-tenant routing), so it's
    set once at creation and frozen. cycle_epoch is also not editable
    here: changing it would shift every multi-week rotation.
    """
    changed = []

    if name is not None:
        name = name.strip()
        if not name:
            raise FieldError("name", "Company name is required.")
        limit = Company._meta.get_field("name").max_length
        if len(name) > limit:
            raise FieldError("name", f"Use {limit} characters or fewer.")
        company.name = name
        changed.append("name")

    if allow_member_view_all is not None:
        company.allow_member_view_all = allow_member_view_all
        changed.append("allow_member_view_all")

    if changed:
        company.save(update_fields=changed)
    return company


# ---------------------------------------------------------------------------
# Employee lifecycle: reactivation
# ---------------------------------------------------------------------------


@dataclass
class ReactivateResult:
    employee: Employee
    user_reactivated: bool
    teams_closed: int
    patterns_deleted: int
    patterns_closed: int
    pattern_resumed: bool
    notification_sent: bool = False
    notification_error: str | None = None


def _monday_on_or_before(d: date) -> date:
    return d - timedelta(days=d.weekday())


@transaction.atomic
def _reactivate_in_transaction(
    employee: Employee,
    *,
    start_date: date,
    resume_pattern: bool,
    keep_teams: bool,
) -> ReactivateResult:
    """The database half of reactivate_employee. Atomic, sends nothing.

    Inverse of settings_deactivate_employee. Callers validate permission
    and company scope; this validates state. Raises FieldError for a bad
    start date and RuleError when the employee can't be reactivated.

    Always:
      - Employee.is_active -> True, last_day cleared. start_date on the
        Employee stays the original hire date; the rehire date lives on
        the new EmploymentPeriod. The old (closed) period is untouched.
      - Linked User.is_active -> True if it was off. The employee link is
        what gates login, so a returning employee with a deactivated
        account would otherwise be locked out. CompanyMembership and
        TeamMembership (admin grants) are never touched.

    keep_teams:
      True  -> open EmployeeTeam links stay as they are.
      False -> open links close at the end of the previous stint
               (valid_to = last_day + 1, so history shows when they left).
               Links created after they left never took effect and are
               deleted. They must be re-assigned afterwards.

    resume_pattern:
      True  -> an open pattern, or one that runs into the return week,
               already covers them and is left alone. If the latest
               pattern was closed before the return week, it is copied
               forward as a new pattern starting that week. The closed
               original is never reopened: that would add default shifts
               to weeks it deliberately didn't cover.
      False -> delete patterns that start after their last day (never
               effective), then close any pattern still running at the
               Monday on or before start_date. Patterns that covered
               their earlier stint are history and are kept.

    Patterns are week-granular. If they return in the same week they left,
    the return Monday falls inside their earlier stint, so that Monday is
    not used as a boundary: it would change shifts on days they already
    worked. Instead the boundary is the following Monday. Consequences:
      - resume: the copy starts the following Monday, so the return week
        itself has no copied shifts.
      - fresh: the earlier pattern still covers the return week, then ends.
    """
    locked = (
        Employee.objects.select_for_update(of=("self",))
        .select_related("user")
        .get(pk=employee.pk, company_id=employee.company_id)
    )

    today = timezone.localdate()
    if locked.last_day is None or locked.last_day >= today:
        raise RuleError("Only former employees can be reactivated.")

    if locked.periods.filter(end_date__isnull=True).exists():
        raise RuleError("This employee already has an open employment period.")

    last_end = locked.periods.aggregate(latest=Max("end_date"))["latest"]
    earliest = max(
        d for d in (locked.last_day + timedelta(days=1), last_end) if d is not None
    )
    if start_date < earliest:
        raise FieldError(
            "start_date",
            f"Start date can't be before {earliest:%B} {earliest.day}, "
            f"{earliest.year}, the day after their last day.",
        )

    # Deactivation set is_active=False to free the email, so someone may
    # have taken it since.
    if (
        Employee.objects.filter(
            company_id=locked.company_id, email__iexact=locked.email, is_active=True
        )
        .exclude(pk=locked.pk)
        .exists()
    ):
        raise RuleError(f"Another active employee already uses {locked.email}.")

    departed_on = locked.last_day

    # -- employee + period ---------------------------------------------------
    locked.is_active = True
    locked.last_day = None
    locked.save(update_fields=["is_active", "last_day"])
    EmploymentPeriod.objects.create(employee=locked, start_date=start_date)

    # -- teams ---------------------------------------------------------------
    teams_closed = 0
    if not keep_teams:
        open_links = locked.team_links.filter(valid_to__isnull=True)
        open_links.filter(valid_from__gte=earliest).delete()
        teams_closed = open_links.filter(valid_from__lt=earliest).update(
            valid_to=earliest
        )

    # -- patterns ------------------------------------------------------------
    patterns_deleted = 0
    patterns_closed = 0
    pattern_resumed = False
    monday = _monday_on_or_before(start_date)
    # Week-granular patterns can't start mid-week. When they return in the
    # week they left, the return Monday is inside their earlier stint, so
    # use the following Monday and leave those earlier days untouched.
    boundary = monday + timedelta(days=7) if monday <= departed_on else monday
    if resume_pattern:
        latest = locked.patterns.order_by("-effective_from").first()
        # Open, or running into the return week: already covers them. If it
        # ended before then, copy it forward rather than reopening it.
        if (
            latest is not None
            and latest.effective_to is not None
            and latest.effective_to <= boundary
        ):
            snapshot = ShiftPattern.objects.create(
                employee=locked,
                effective_from=boundary,
                cycle_weeks=latest.cycle_weeks,
            )
            Shift.objects.bulk_create(
                Shift(
                    pattern=snapshot,
                    week_offset=shift.week_offset,
                    day=shift.day,
                    start_time=shift.start_time,
                    end_time=shift.end_time,
                )
                for shift in latest.shifts.all()
            )
            pattern_resumed = True
    else:
        stale = locked.patterns.filter(effective_from__gt=departed_on)
        patterns_deleted = stale.count()
        stale.delete()
        # Everything left started on or before their last day, so it is
        # earlier than the boundary and ending it there is always valid.
        patterns_closed = (
            locked.patterns.filter(
                Q(effective_to__isnull=True) | Q(effective_to__gt=boundary)
            )
        ).update(effective_to=boundary)

    # -- linked user ---------------------------------------------------------
    user_reactivated = False
    user = locked.user
    if user is not None and not user.is_active:
        user.is_active = True
        user.save(update_fields=["is_active"])
        user_reactivated = True

    if user is not None:
        CompanyMembership.objects.get_or_create(
            user=user,
            company_id=locked.company_id,
            defaults={"role": "member", "status": "active"},
        )
        grant_member_baseline_perms(user)

    return ReactivateResult(
        employee=locked,
        user_reactivated=user_reactivated,
        teams_closed=teams_closed,
        patterns_deleted=patterns_deleted,
        patterns_closed=patterns_closed,
        pattern_resumed=pattern_resumed,
    )


def reactivate_employee(
    employee: Employee,
    *,
    start_date: date,
    resume_pattern: bool,
    keep_teams: bool,
    notify: bool = False,
) -> ReactivateResult:
    """Bring a former employee back with a new employment period.

    See _reactivate_in_transaction for exactly what changes and which
    errors it raises.

    The email goes out only after that transaction has committed, so a
    rollback can never leave someone emailed about a reactivation that
    didn't happen. A failed email never undoes the reactivation: the
    outcome comes back on the result, like OverrideResult, including
    when sending raises.

    `notify` picks the template by account state. A linked user gets the
    welcome-back email (they already have a login). An employee with no
    linked user hasn't signed up, so they get the welcome email with the
    signup link instead.
    """
    result = _reactivate_in_transaction(
        employee,
        start_date=start_date,
        resume_pattern=resume_pattern,
        keep_teams=keep_teams,
    )
    if notify:
        reactivated = result.employee
        # The reactivation has committed. Whatever goes wrong sending (cache
        # down, eligibility lookup, mail backend) is reported, never raised.
        try:
            if reactivated.user_id:
                ok, error = notifications.send_welcome_back_email(
                    reactivated, start_date
                )
            else:
                ok, error = notifications.send_welcome_email(reactivated)
        except Exception:
            logger.exception(
                "Reactivation email failed for employee %s", reactivated.pk
            )
            ok, error = False, "Could not send email. Please try again."
        result.notification_sent = ok
        result.notification_error = None if ok else error
    return result
