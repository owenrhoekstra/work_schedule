"""Employee list + create for Settings → Employees.

Per-employee edits (identity, deactivation, pattern changes) live on
the Django reading page and are not exposed here. This API covers:

  - GET  /employees/?status=active|former   bulk list
  - GET  /employees/options/                picker (active only, id+name)
  - POST /employees/                        create

Tenant comes from request.company (session-scoped). Employees created
here inherit that company; there's no path-based company_id.
"""

from datetime import date
from uuid import UUID

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from ninja import Router
from ninja.errors import HttpError

from schedule import services
from schedule.errors import FieldError
from schedule.models import CompanyMembership, Employee, Title
from schedule.selectors import (
    _employee_list_row,
    employees_for_list,
    employees_for_options,
)
from work_schedule.api.auth import session_auth
from work_schedule.api.permissions import HasPerm, MemberWithPerm

from .schemas import (
    EmployeeCreate,
    EmployeeOptionSchema,
    EmployeeSchema,
    ReactivateIn,
    ReactivateOut,
)

employees_router = Router(tags=["employees"], auth=session_auth)


# Route order matters: Ninja matches literal segments before typed
# params within a router. Declared first so "/options/" wins over any
# future "/{employee_id}/" route.
@employees_router.get(
    "/options/",
    auth=MemberWithPerm("schedule.view_employee"),
    response=list[EmployeeOptionSchema],
)
def list_employee_options(request):
    return employees_for_options(request.company)


@employees_router.get(
    "/",
    auth=HasPerm("schedule.view_employee"),
    response=list[EmployeeSchema],
)
def list_employees(request, status: str = "active"):
    if status not in ("active", "former"):
        raise HttpError(400, f"Unknown status: {status!r}")
    return employees_for_list(request.company, status)


def _parse_start_date(raw: str) -> date:
    try:
        return date.fromisoformat(raw)
    except ValueError, TypeError:
        raise FieldError("start_date", "Choose a valid start date.")


def _clean_name(field: str, raw: str, label: str) -> str:
    name = (raw or "").strip()
    if not name:
        raise FieldError(field, f"{label} is required.")
    if len(name) > 100:
        raise FieldError(field, f"{label} must be 100 characters or fewer.")
    return name


def _clean_email(raw: str) -> str:
    from django.core.validators import validate_email

    email = (raw or "").strip()
    if not email:
        raise FieldError("email", "Email is required.")
    try:
        validate_email(email)
    except DjangoValidationError:
        raise FieldError("email", "Enter a valid email address.")
    return email


def _resolve_title(company, title_id: str | None) -> Title | None:
    if not title_id:
        return None
    try:
        return Title.objects.get(pk=title_id, company=company)
    except Title.DoesNotExist, ValueError, DjangoValidationError:
        raise FieldError("title_id", "That title doesn't exist.")


def _check_email_unique(company, email: str) -> None:
    """Match Django's EmployeeForm.clean_email behavior.

    Rejects both active and former employees sharing this email at the
    same company. Active → "already uses". Former → "reactivate them".
    The DB's unique constraint is conditional on is_active=True, so a
    former employee's email could technically be reused — but the
    manager should reactivate rather than create a duplicate.
    """
    existing = (
        Employee.objects.filter(company=company, email__iexact=email)
        .order_by("-is_active")
        .first()
    )
    if existing is None:
        return
    from django.utils import timezone as _tz

    if existing.last_day and existing.last_day < _tz.localdate():
        raise FieldError(
            "email",
            f"This email belongs to a former employee ({existing}). "
            f"Reactivate them instead.",
        )
    raise FieldError("email", "Another employee already uses this email.")


@employees_router.post(
    "/",
    auth=HasPerm("schedule.add_employee"),
    response={201: EmployeeSchema},
)
def create_employee(request, payload: EmployeeCreate):
    company = request.company

    first_name = _clean_name("first_name", payload.first_name, "First name")
    last_name = _clean_name("last_name", payload.last_name, "Last name")
    email = _clean_email(payload.email)
    start_date = _parse_start_date(payload.start_date)
    title = _resolve_title(company, payload.title_id)
    _check_email_unique(company, email)

    # Mirror Django's add_employee: link an existing User by email if
    # that user isn't already an Employee at this company. Silent skip
    # when the user is already here (avoids UniqueConstraint clash).
    linked_user = None
    matching = User.objects.filter(email__iexact=email).first()
    if (
        matching
        and not Employee.objects.filter(user=matching, company=company).exists()
    ):
        linked_user = matching

    try:
        with transaction.atomic():
            employee = Employee.objects.create(
                company=company,
                first_name=first_name,
                last_name=last_name,
                email=email,
                start_date=start_date,
                title=title,
                user=linked_user,
            )
            if linked_user:
                CompanyMembership.objects.get_or_create(
                    user=linked_user,
                    company=company,
                    defaults={"role": "member", "status": "pending"},
                )
    except IntegrityError:
        raise FieldError("email", "Another employee already uses this email.")

    return 201, _employee_list_row(employee)


@employees_router.post(
    "/{employee_id}/reactivate/",
    # Mirrors settings_deactivate_employee's gate. When perms are retired,
    # swap for CompanyAdmin().
    auth=HasPerm("schedule.delete_employee"),
    response=ReactivateOut,
)
def reactivate_employee(request, employee_id: UUID, payload: ReactivateIn):
    """Bring a former employee back with a new employment period.

    Company scoping is in the lookup: an employee at another company is
    indistinguishable from a nonexistent one (404). FieldError/RuleError
    from the service map to 422/409 via work_schedule.api.errors.
    """
    try:
        employee = Employee.objects.select_related("title").get(
            pk=employee_id, company=request.company
        )
    except Employee.DoesNotExist:
        raise HttpError(404, "Employee not found.")

    result = services.reactivate_employee(
        employee,
        start_date=payload.start_date,
        resume_pattern=payload.resume_pattern,
        keep_teams=payload.keep_teams,
        notify=payload.notify,
    )
    return {
        "employee": _employee_list_row(result.employee),
        "user_reactivated": result.user_reactivated,
        "notification_sent": result.notification_sent,
        "notification_error": result.notification_error,
    }
