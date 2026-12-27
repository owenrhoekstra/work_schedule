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
active admins — Company can never end up unmanageable. Concurrent
revokes are serialized via select_for_update on the admin rows, so two
simultaneous requests can't both see one remaining admin and both
succeed.

Promotion to admin grants all schedule.* perms; demotion revokes them
unless the user is still admin somewhere. See schedule/admin_grants.py.
"""

from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from ninja import Router
from ninja.errors import HttpError

from schedule.admin_grants import (
    grant_company_admin_perms,
    grant_member_baseline_perms,
    revoke_company_admin_perms,
)
from schedule.errors import RuleError
from schedule.models import Company, CompanyMembership
from schedule.selectors import company_members_for_list
from work_schedule.api.auth import session_auth
from work_schedule.api.permissions import HasPerm

from .schemas import CompanyMemberSchema

members_router = Router(tags=["members"], auth=session_auth)


def _get_company(request, company_id: UUID) -> Company:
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
    except (
        CompanyMembership.DoesNotExist,
        ValueError,
        DjangoValidationError,
    ):
        raise HttpError(404, "Membership not found.")


def _row_for(company, user_id: str) -> dict:
    rows = company_members_for_list(company)
    return next(r for r in rows if r["user_id"] == str(user_id))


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
    with transaction.atomic():
        try:
            m = (
                CompanyMembership.objects.select_for_update()
                .select_related("user")
                .get(company=company, user_id=user_id)
            )
        except (
            CompanyMembership.DoesNotExist,
            ValueError,
            DjangoValidationError,
        ):
            raise HttpError(404, "Membership not found.")
        if m.status != CompanyMembership.STATUS_PENDING:
            raise RuleError("That request was already handled.")
        m.status = CompanyMembership.STATUS_ACTIVE
        m.role = CompanyMembership.ROLE_MEMBER
        m.save(update_fields=["status", "role"])
        if not m.user.is_active:
            m.user.is_active = True
            m.user.save(update_fields=["is_active"])
        grant_member_baseline_perms(m.user)
    return _row_for(company, user_id)


@members_router.post(
    "/{company_id}/memberships/{user_id}/reject/",
    auth=HasPerm("schedule.delete_companymembership"),
    response={204: None},
)
def reject_membership(request, company_id: UUID, user_id: str):
    company = _get_company(request, company_id)
    with transaction.atomic():
        try:
            m = CompanyMembership.objects.select_for_update().get(
                company=company, user_id=user_id
            )
        except (
            CompanyMembership.DoesNotExist,
            ValueError,
            DjangoValidationError,
        ):
            raise HttpError(404, "Membership not found.")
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
    with transaction.atomic():
        m.role = CompanyMembership.ROLE_ADMIN
        m.save(update_fields=["role"])
        # Grant perms so the SPA's admin controls (rendered from /me/
        # permissions) match what the API will accept.
        grant_company_admin_perms(m.user)
    return _row_for(company, user_id)


@members_router.post(
    "/{company_id}/memberships/{user_id}/revoke-admin/",
    auth=HasPerm("schedule.change_companymembership"),
    response=CompanyMemberSchema,
)
def revoke_admin(request, company_id: UUID, user_id: str):
    company = _get_company(request, company_id)

    with transaction.atomic():
        # Lock every active admin row at this company so concurrent
        # revokes serialize. Without this, two requests can both count
        # one remaining admin, both succeed, and leave the company with
        # zero admins.
        admin_locks = list(
            CompanyMembership.objects.select_for_update()
            .select_related("user")
            .filter(
                company=company,
                role=CompanyMembership.ROLE_ADMIN,
                status=CompanyMembership.STATUS_ACTIVE,
            )
        )
        target = next(
            (a for a in admin_locks if str(a.user_id) == str(user_id)),
            None,
        )
        if target is None:
            # Either the user isn't admin, or a concurrent request
            # already demoted them. Both are 409; use _get_membership
            # for a clean error message.
            m = _get_membership(company, user_id)
            raise RuleError(f"{m.user} isn't an admin.")

        if len(admin_locks) <= 1:
            raise RuleError("A company needs at least one admin.")

        target.role = CompanyMembership.ROLE_MEMBER
        target.save(update_fields=["role"])
        # The lock-selected instance carries .user (select_related).
        revoke_company_admin_perms(target.user)

    return _row_for(company, user_id)
