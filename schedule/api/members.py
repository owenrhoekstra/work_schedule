"""Company membership management (Settings → Members).

Covers:
  GET  /companies/<id>/memberships/                   list (active + pending)
  POST /companies/<id>/memberships/<uid>/approve/     pending → active
  POST /companies/<id>/memberships/<uid>/reject/      delete pending
  POST /companies/<id>/memberships/<uid>/grant-admin/ role → admin
  POST /companies/<id>/memberships/<uid>/revoke-admin/ role → member

Every endpoint requires company admin (HasPerm includes the admin
check) AND the specific schedule.* perm. Structural guard:
revoke-admin blocks if the operation would leave the company with zero
active admins — Company can never end up unmanageable.

User.is_active is deliberately untouched: access is gated on
CompanyMembership.status via viable_memberships. Conflating account
state with membership state is the ISSUES.md bug we're actively
avoiding.
"""

from uuid import UUID

from django.db import transaction
from ninja import Router
from ninja.errors import HttpError

from schedule.errors import RuleError
from schedule.models import Company, CompanyMembership
from schedule.selectors import company_members_for_list
from work_schedule.api.auth import session_auth
from work_schedule.api.permissions import HasPerm

from .schemas import CompanyMemberSchema

members_router = Router(tags=["members"], auth=session_auth)


def _get_company(request, company_id: UUID) -> Company:
    """Company from the path must match session company. Platform
    admins switch sessions via /companies/select/ — same discipline as
    the titles and company profile endpoints."""
    company = request.company
    if company is None:
        raise HttpError(400, "No company in context.")
    if company.id != company_id:
        raise HttpError(404, "Not found.")
    return company


def _get_membership(company, user_id: str) -> CompanyMembership:
    try:
        return CompanyMembership.objects.select_related("user").get(
            company=company, user_id=user_id
        )
    except CompanyMembership.DoesNotExist, ValueError:
        raise HttpError(404, "Membership not found.")


@members_router.get(
    "/{company_id}/memberships/",
    auth=HasPerm("schedule.view_companymembership"),
    response=list[CompanyMemberSchema],
)
def list_memberships(request, company_id: UUID):
    company = _get_company(request, company_id)
    return company_members_for_list(company)


@members_router.post(
    "/{company_id}/memberships/{user_id}/approve/",
    auth=HasPerm("schedule.change_companymembership"),
    response=CompanyMemberSchema,
)
def approve_membership(request, company_id: UUID, user_id: str):
    company = _get_company(request, company_id)
    m = _get_membership(company, user_id)
    if m.status != CompanyMembership.STATUS_PENDING:
        raise RuleError("That request was already handled.")
    with transaction.atomic():
        m.status = CompanyMembership.STATUS_ACTIVE
        m.role = CompanyMembership.ROLE_MEMBER
        m.save(update_fields=["status", "role"])
    return company_members_for_list(company)[
        # Re-derive the row so employee_id / name reflect post-approval state
        next(
            i
            for i, r in enumerate(company_members_for_list(company))
            if r["user_id"] == str(user_id)
        )
    ]


@members_router.post(
    "/{company_id}/memberships/{user_id}/reject/",
    auth=HasPerm("schedule.delete_companymembership"),
    response={204: None},
)
def reject_membership(request, company_id: UUID, user_id: str):
    company = _get_company(request, company_id)
    m = _get_membership(company, user_id)
    if m.status != CompanyMembership.STATUS_PENDING:
        raise RuleError("That request was already handled.")
    m.delete()
    return 204, None


@members_router.post(
    "/{company_id}/memberships/{user_id}/grant-admin/",
    auth=HasPerm("schedule.change_companymembership"),
    response=CompanyMemberSchema,
)
def grant_admin(request, company_id: UUID, user_id: str):
    company = _get_company(request, company_id)
    m = _get_membership(company, user_id)
    if m.status != CompanyMembership.STATUS_ACTIVE:
        raise RuleError("Approve this person before making them an admin.")
    if m.role == CompanyMembership.ROLE_ADMIN:
        raise RuleError("Already an admin.")
    m.role = CompanyMembership.ROLE_ADMIN
    m.save(update_fields=["role"])
    return company_members_for_list(company)[
        next(
            i
            for i, r in enumerate(company_members_for_list(company))
            if r["user_id"] == str(user_id)
        )
    ]


@members_router.post(
    "/{company_id}/memberships/{user_id}/revoke-admin/",
    auth=HasPerm("schedule.change_companymembership"),
    response=CompanyMemberSchema,
)
def revoke_admin(request, company_id: UUID, user_id: str):
    company = _get_company(request, company_id)
    m = _get_membership(company, user_id)
    if m.role != CompanyMembership.ROLE_ADMIN:
        raise RuleError(f"{m.user} isn't an admin.")

    # Guard: block if this would leave the company with no active admins.
    other_active_admins = (
        CompanyMembership.objects.filter(
            company=company,
            role=CompanyMembership.ROLE_ADMIN,
            status=CompanyMembership.STATUS_ACTIVE,
        )
        .exclude(pk=m.pk)
        .count()
    )
    if other_active_admins == 0:
        raise RuleError("A company needs at least one admin.")

    m.role = CompanyMembership.ROLE_MEMBER
    m.save(update_fields=["role"])
    return company_members_for_list(company)[
        next(
            i
            for i, r in enumerate(company_members_for_list(company))
            if r["user_id"] == str(user_id)
        )
    ]
