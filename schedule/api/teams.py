"""Teams management (Settings → Teams).

See module structure in prior version. Behavioral changes:
  - unassign/revoke close with valid_to=today (history preserved)
  - delete blocks when any employee or membership history exists
  - assign_member rejects future valid_from (deferred to ISSUES.html)
  - grant/revoke admin manage the user's team-admin perms
  - all Model.DoesNotExist catches also catch ValueError + ValidationError
    (str → UUID or str → int coercion errors)
"""

from datetime import date as _date
from uuid import UUID

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from ninja import Router
from ninja.errors import HttpError

from schedule.admin_grants import (
    grant_team_admin_perms,
    revoke_team_admin_perms,
)
from schedule.errors import FieldError, RuleError
from schedule.models import (
    Company,
    CompanyMembership,
    Employee,
    EmployeeTeam,
    Team,
    TeamMembership,
    TeamRole,
)
from schedule.ordering import lock_scope, move_to_position, next_display_order
from schedule.selectors import (
    _team_row,
    team_admins_rows,
    team_list_for_user,
    team_members_rows,
    team_roles_rows,
)
from work_schedule.api.auth import session_auth
from work_schedule.api.permissions import HasPerm, MemberWithPerm

from .schemas import (
    AssignMember,
    GrantAdminBody,
    TeamAdminSchema,
    TeamCreate,
    TeamMemberSchema,
    TeamRoleCreate,
    TeamRoleSchema,
    TeamRoleUpdate,
    TeamSchema,
    TeamUpdate,
    UpdateMemberRole,
)

teams_router = Router(tags=["teams"], auth=session_auth)  # /companies/
team_detail_router = Router(tags=["teams"], auth=session_auth)  # /teams/


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _company_from_path(request, company_id: UUID) -> Company:
    company = request.company
    if company is None:
        raise HttpError(400, "No company in context.")
    if company.id != company_id:
        raise HttpError(404, "Not found.")
    return company


def _team_in_company(request, team_id: str) -> Team:
    company = request.company
    if company is None:
        raise HttpError(400, "No company in context.")
    try:
        return Team.objects.get(pk=team_id, company=company)
    except Team.DoesNotExist, ValueError, DjangoValidationError:
        raise HttpError(404, "Team not found.")


def _require_team_access(request, team: Team) -> None:
    if getattr(request, "is_company_admin", False):
        return
    if not TeamMembership.objects.filter(
        user=request.user,
        team=team,
        role="admin",
        valid_to__isnull=True,
    ).exists():
        raise HttpError(403, "Forbidden.")


def _clean_team_name(raw: str) -> str:
    name = (raw or "").strip()
    if not name:
        raise FieldError("name", "Team name is required.")
    if len(name) > 100:
        raise FieldError("name", "Team name must be 100 characters or fewer.")
    return name


def _clean_role_name(raw: str) -> str:
    name = (raw or "").strip()
    if not name:
        raise FieldError("name", "Role name is required.")
    if len(name) > 100:
        raise FieldError("name", "Role name must be 100 characters or fewer.")
    return name


def _parse_date(field: str, raw: str) -> _date:
    try:
        return _date.fromisoformat(raw)
    except ValueError, TypeError:
        raise FieldError(field, "Choose a valid date.")


def _employee_in_company(company: Company, employee_id: str) -> Employee:
    try:
        return Employee.objects.get(pk=employee_id, company=company)
    except Employee.DoesNotExist, ValueError, DjangoValidationError:
        raise FieldError("employee_id", "That employee doesn't exist.")


def _role_on_team(team: Team, role_id: str) -> TeamRole:
    try:
        return TeamRole.objects.get(pk=role_id, team=team)
    except TeamRole.DoesNotExist, ValueError, DjangoValidationError:
        raise FieldError("role_id", "That role doesn't exist on this team.")


# ---------------------------------------------------------------------------
# Teams
# ---------------------------------------------------------------------------


@teams_router.get(
    "/{company_id}/teams/",
    auth=MemberWithPerm("schedule.view_team"),
    response=list[TeamSchema],
)
def list_teams(request, company_id: UUID):
    company = _company_from_path(request, company_id)
    return team_list_for_user(company, request.user)


@teams_router.post(
    "/{company_id}/teams/",
    auth=HasPerm("schedule.add_team"),
    response={201: TeamSchema},
)
def create_team(request, company_id: UUID, payload: TeamCreate):
    company = _company_from_path(request, company_id)
    name = _clean_team_name(payload.name)
    if Team.objects.filter(company=company, name__iexact=name).exists():
        raise FieldError("name", "A team with that name already exists.")
    try:
        with transaction.atomic():
            lock_scope(company)
            team = Team.objects.create(
                company=company,
                name=name,
                display_order=next_display_order(company.teams),
                allow_member_view_all=payload.allow_member_view_all,
            )
    except IntegrityError:
        raise FieldError("name", "A team with that name already exists.")
    return 201, _team_row(request.company, team, member_count=0)


@team_detail_router.get(
    "/{team_id}/",
    auth=MemberWithPerm("schedule.view_team"),
    response=TeamSchema,
)
def get_team(request, team_id: str):
    team = _team_in_company(request, team_id)
    _require_team_access(request, team)
    return _team_row(request.company, team)


@team_detail_router.patch(
    "/{team_id}/",
    auth=MemberWithPerm("schedule.change_team"),
    response=TeamSchema,
)
def update_team(request, team_id: str, payload: TeamUpdate):
    team = _team_in_company(request, team_id)
    _require_team_access(request, team)

    # Reordering affects every team in the company, so it's company-admin
    # only. Checked up front so nothing is written on a 403.
    if payload.position is not None and not getattr(request, "is_company_admin", False):
        raise HttpError(403, "Only company admins can reorder teams.")

    # Save only the fields the request actually sent, so a request can't
    # write back stale values for fields it didn't supply.
    changed: list[str] = []
    if payload.name is not None:
        name = _clean_team_name(payload.name)
        if (
            Team.objects.filter(company=team.company, name__iexact=name)
            .exclude(pk=team.pk)
            .exists()
        ):
            raise FieldError("name", "A team with that name already exists.")
        team.name = name
        changed.append("name")
    if payload.allow_member_view_all is not None:
        team.allow_member_view_all = payload.allow_member_view_all
        changed.append("allow_member_view_all")

    try:
        with transaction.atomic():
            # Lock the company before the team row, so both moves queue here.
            if payload.position is not None:
                lock_scope(team.company)
            if changed:
                team.save(update_fields=changed)
            if payload.position is not None:
                move_to_position(
                    team.company, team.company.teams, team, payload.position
                )
    except IntegrityError:
        if "name" not in changed:
            raise
        raise FieldError("name", "A team with that name already exists.")
    return _team_row(request.company, team)


@team_detail_router.delete(
    "/{team_id}/",
    auth=HasPerm("schedule.delete_team"),
    response={204: None},
)
def delete_team(request, team_id: str):
    """Delete a team only if it has no assignment or admin history.

    EmployeeTeam and TeamMembership carry valid_to for history; deleting
    the team would cascade-erase every closed row too. A team that has
    ever been used is undeletable — rename it instead.
    """
    team = _team_in_company(request, team_id)
    has_members = team.employee_links.exists()
    has_admins = team.memberships.exists()
    if has_members or has_admins:
        raise RuleError(
            "This team has assignment or admin history and can't be "
            "deleted. Rename it instead."
        )
    team.delete()
    return 204, None


# ---------------------------------------------------------------------------
# Members (EmployeeTeam)
# ---------------------------------------------------------------------------


@team_detail_router.get(
    "/{team_id}/employees/",
    auth=MemberWithPerm("schedule.view_employeeteam"),
    response=list[TeamMemberSchema],
)
def list_members(request, team_id: str):
    team = _team_in_company(request, team_id)
    _require_team_access(request, team)
    return team_members_rows(request.company, team)


@team_detail_router.post(
    "/{team_id}/employees/",
    auth=MemberWithPerm("schedule.add_employeeteam"),
    response={201: TeamMemberSchema},
)
def assign_member(request, team_id: str, payload: AssignMember):
    team = _team_in_company(request, team_id)
    _require_team_access(request, team)
    emp = _employee_in_company(team.company, payload.employee_id)
    valid_from = _parse_date("valid_from", payload.valid_from)

    # Future-dated assignments aren't honoured by the selectors yet
    # (they filter on valid_to only). Reject for now; supporting future
    # starts is a follow-up (see docs/ISSUES.html).
    if valid_from > timezone.localdate():
        raise FieldError("valid_from", "Future start dates aren't supported yet.")

    if EmployeeTeam.objects.filter(
        employee=emp, team=team, valid_to__isnull=True
    ).exists():
        raise FieldError("employee_id", "Already on this team.")

    try:
        with transaction.atomic():
            if payload.is_default:
                EmployeeTeam.objects.filter(
                    employee=emp, is_default=True, valid_to__isnull=True
                ).update(is_default=False)
            link = EmployeeTeam.objects.create(
                employee=emp,
                team=team,
                is_default=payload.is_default,
                valid_from=valid_from,
            )
    except IntegrityError:
        raise FieldError("employee_id", "Already on this team.")

    return 201, {
        "employee_id": str(link.employee_id),
        "name": f"{emp.first_name} {emp.last_name}".strip(),
        "is_default": link.is_default,
        "role_id": str(link.role_id) if link.role_id else None,
        "valid_from": link.valid_from.isoformat(),
    }


@team_detail_router.patch(
    "/{team_id}/employees/{employee_id}/",
    auth=MemberWithPerm("schedule.change_employeeteam"),
    response=TeamMemberSchema,
)
def update_member_role(
    request, team_id: str, employee_id: str, payload: UpdateMemberRole
):
    team = _team_in_company(request, team_id)
    _require_team_access(request, team)
    try:
        link = EmployeeTeam.objects.select_related("employee").get(
            team=team, employee_id=employee_id, valid_to__isnull=True
        )
    except EmployeeTeam.DoesNotExist, ValueError, DjangoValidationError:
        raise HttpError(404, "That employee isn't on this team.")

    if payload.role_id is None:
        link.role = None
    else:
        role = _role_on_team(team, payload.role_id)
        link.role = role
    link.save(update_fields=["role"])
    return {
        "employee_id": str(link.employee_id),
        "name": f"{link.employee.first_name} {link.employee.last_name}".strip(),
        "is_default": link.is_default,
        "role_id": str(link.role_id) if link.role_id else None,
        "valid_from": link.valid_from.isoformat(),
    }


@team_detail_router.delete(
    "/{team_id}/employees/{employee_id}/",
    auth=MemberWithPerm("schedule.delete_employeeteam"),
    response={204: None},
)
def unassign_member(request, team_id: str, employee_id: str):
    """Close the assignment instead of deleting it (history preservation).

    Sets valid_to=today and clears is_default. The EmployeeTeam row stays
    for the record; the schedule sees no active assignment.
    """
    team = _team_in_company(request, team_id)
    _require_team_access(request, team)
    try:
        link = EmployeeTeam.objects.get(
            team=team, employee_id=employee_id, valid_to__isnull=True
        )
    except EmployeeTeam.DoesNotExist, ValueError, DjangoValidationError:
        raise HttpError(404, "That employee isn't on this team.")
    link.valid_to = timezone.localdate()
    link.is_default = False
    link.save(update_fields=["valid_to", "is_default"])
    return 204, None


# ---------------------------------------------------------------------------
# Admins (TeamMembership)
# ---------------------------------------------------------------------------


@team_detail_router.get(
    "/{team_id}/memberships/",
    auth=MemberWithPerm("schedule.view_teammembership"),
    response=list[TeamAdminSchema],
)
def list_admins(request, team_id: str):
    team = _team_in_company(request, team_id)
    _require_team_access(request, team)
    return team_admins_rows(request.company, team)


@team_detail_router.post(
    "/{team_id}/memberships/",
    auth=HasPerm("schedule.add_teammembership"),
    response={201: TeamAdminSchema},
)
def grant_admin(request, team_id: str, payload: GrantAdminBody):
    team = _team_in_company(request, team_id)

    try:
        user = User.objects.get(pk=payload.user_id)
    except User.DoesNotExist, ValueError, DjangoValidationError:
        raise FieldError("user_id", "Choose a person.")

    if not CompanyMembership.objects.filter(
        user=user, company=team.company, status="active"
    ).exists():
        raise FieldError("user_id", "That user isn't an active member of this company.")

    if TeamMembership.objects.filter(
        user=user, team=team, role="admin", valid_to__isnull=True
    ).exists():
        raise FieldError("user_id", "Already an admin of this team.")

    try:
        with transaction.atomic():
            TeamMembership.objects.filter(
                user=user, team=team, role="member", valid_to__isnull=True
            ).update(valid_to=timezone.localdate())
            TeamMembership.objects.create(
                user=user,
                team=team,
                role="admin",
                valid_from=timezone.localdate(),
            )
            grant_team_admin_perms(user)
    except IntegrityError:
        raise FieldError("user_id", "Already an admin of this team.")

    emp = Employee.objects.filter(company=team.company, user=user).first()
    if emp:
        name = f"{emp.first_name} {emp.last_name}".strip()
        email = emp.email
    else:
        name = f"{user.first_name} {user.last_name}".strip() or user.username
        email = user.email
    return 201, {"user_id": str(user.id), "name": name, "email": email}


@team_detail_router.delete(
    "/{team_id}/memberships/{user_id}/",
    auth=HasPerm("schedule.delete_teammembership"),
    response={204: None},
)
def revoke_admin(request, team_id: str, user_id: str):
    """Close the admin tenure instead of deleting it (history preservation).

    Sets valid_to=today. Revokes team-admin perms if the user isn't
    still admin of any team or any company.
    """
    team = _team_in_company(request, team_id)
    try:
        membership = TeamMembership.objects.select_related("user").get(
            team=team, user_id=user_id, role="admin", valid_to__isnull=True
        )
    except (
        TeamMembership.DoesNotExist,
        ValueError,
        DjangoValidationError,
    ):
        raise HttpError(404, "That person isn't an admin of this team.")
    with transaction.atomic():
        membership.valid_to = timezone.localdate()
        membership.save(update_fields=["valid_to"])
        revoke_team_admin_perms(membership.user)
    return 204, None


# ---------------------------------------------------------------------------
# Roles (TeamRole)
# ---------------------------------------------------------------------------


@team_detail_router.get(
    "/{team_id}/roles/",
    auth=MemberWithPerm("schedule.view_teamrole"),
    response=list[TeamRoleSchema],
)
def list_roles(request, team_id: str):
    team = _team_in_company(request, team_id)
    _require_team_access(request, team)
    return team_roles_rows(request.company, team)


@team_detail_router.post(
    "/{team_id}/roles/",
    auth=MemberWithPerm("schedule.add_teamrole"),
    response={201: TeamRoleSchema},
)
def create_role(request, team_id: str, payload: TeamRoleCreate):
    team = _team_in_company(request, team_id)
    _require_team_access(request, team)
    name = _clean_role_name(payload.name)
    if TeamRole.objects.filter(team=team, name__iexact=name).exists():
        raise FieldError("name", "This team already has a role with that name.")
    try:
        with transaction.atomic():
            lock_scope(team)
            role = TeamRole.objects.create(
                team=team,
                name=name,
                display_order=next_display_order(team.team_roles),
            )
    except IntegrityError:
        raise FieldError("name", "This team already has a role with that name.")
    position = sum(
        1
        for r in team.team_roles.all()
        if (r.display_order, r.name) < (role.display_order, role.name)
    )
    return 201, {
        "id": str(role.id),
        "name": role.name,
        "position": position,
    }


@team_detail_router.patch(
    "/{team_id}/roles/{role_id}/",
    auth=MemberWithPerm("schedule.change_teamrole"),
    response=TeamRoleSchema,
)
def update_role(request, team_id: str, role_id: str, payload: TeamRoleUpdate):
    team = _team_in_company(request, team_id)
    _require_team_access(request, team)
    try:
        role = TeamRole.objects.get(pk=role_id, team=team)
    except TeamRole.DoesNotExist, ValueError, DjangoValidationError:
        raise HttpError(404, "Role not found.")

    with transaction.atomic():
        # Lock the team before writing any of its roles.
        lock_scope(team)

        if payload.name is not None:
            name = _clean_role_name(payload.name)
            if (
                TeamRole.objects.filter(team=team, name__iexact=name)
                .exclude(pk=role.pk)
                .exists()
            ):
                raise FieldError("name", "This team already has a role with that name.")
            role.name = name
            role.save(update_fields=["name"])

        if payload.position is not None:
            move_to_position(team, team.team_roles, role, payload.position)

    sorted_roles = list(team.team_roles.order_by("display_order", "name"))
    position = next(i for i, r in enumerate(sorted_roles) if r.pk == role.pk)
    return {
        "id": str(role.id),
        "name": role.name,
        "position": position,
    }


@team_detail_router.delete(
    "/{team_id}/roles/{role_id}/",
    auth=MemberWithPerm("schedule.delete_teamrole"),
    response={204: None},
)
def delete_role(request, team_id: str, role_id: str):
    team = _team_in_company(request, team_id)
    _require_team_access(request, team)
    try:
        role = TeamRole.objects.get(pk=role_id, team=team)
    except TeamRole.DoesNotExist, ValueError, DjangoValidationError:
        raise HttpError(404, "Role not found.")

    in_use = EmployeeTeam.objects.filter(role=role, valid_to__isnull=True).count()
    if in_use > 0:
        noun = "member has" if in_use == 1 else "members have"
        raise RuleError(f"{in_use} {noun} this role. Reassign them first.")

    role.delete()
    return 204, None
