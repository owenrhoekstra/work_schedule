"""Permission grants coupled to membership role changes.

Django permissions are global (not company-scoped), but the API still
enforces `is_company_admin(user, request.company)` separately, so
granting schedule.* perms on promote does NOT leak cross-tenant access
— HasPerm re-checks the company admin gate per request. The perms
justify the buttons the SPA renders based on /me/ permissions.

Promotion happens in three places:
  - CompanyMembership admin (via /memberships/<uid>/grant-admin/)
  - TeamMembership admin (via /teams/<tid>/memberships/)
  - Seed commands (bootstrap_company)

Demo/signup-created admins (bootstrap_company) do NOT go through the
grant path — a data backfill is a follow-up (see docs/ISSUES.html).
"""

from django.contrib.auth.models import Permission

# Team admins need this subset to use the Teams API:
#   - view + change team (rename, toggle allow_member_view_all)
#   - CRUD assignments
#   - read admin list of own team
#   - CRUD team roles
#   - view employees (to pick from in assign dialog)
#   - view shifts (schedule read)
TEAM_ADMIN_PERMS = (
    "view_team",
    "change_team",
    "view_employeeteam",
    "add_employeeteam",
    "change_employeeteam",
    "delete_employeeteam",
    "view_teammembership",
    "view_teamrole",
    "add_teamrole",
    "change_teamrole",
    "delete_teamrole",
    "view_employee",
    "view_shift",
)

# Held by ordinary members too; never revoked on demotion.
MEMBER_BASELINE_PERMS = ("view_shift", "view_employee")


def _all_schedule_perms() -> list[Permission]:
    return list(Permission.objects.filter(content_type__app_label="schedule"))


def _team_perms() -> list[Permission]:
    return list(
        Permission.objects.filter(
            content_type__app_label="schedule",
            codename__in=TEAM_ADMIN_PERMS,
        )
    )


def _member_baseline_perms() -> list[Permission]:
    return list(
        Permission.objects.filter(
            content_type__app_label="schedule",
            codename__in=MEMBER_BASELINE_PERMS,
        )
    )


def _admin_only_schedule_perms() -> list[Permission]:
    return list(
        Permission.objects.filter(content_type__app_label="schedule").exclude(
            codename__in=MEMBER_BASELINE_PERMS
        )
    )


def _admin_only_team_perms() -> list[Permission]:
    return list(
        Permission.objects.filter(
            content_type__app_label="schedule",
            codename__in=TEAM_ADMIN_PERMS,
        ).exclude(codename__in=MEMBER_BASELINE_PERMS)
    )


def grant_company_admin_perms(user) -> None:
    """Grant all schedule.* permissions. Called on company admin promotion."""
    user.user_permissions.add(*_all_schedule_perms())


def revoke_company_admin_perms(user) -> None:
    """Revoke all schedule.* permissions on demotion, unless the user
    is still admin at another company. Re-grants the team-admin subset
    if they still administer any team."""
    if user.company_memberships.filter(role="admin", status="active").exists():
        return
    user.user_permissions.remove(*_admin_only_schedule_perms())
    if user.team_memberships.filter(role="admin", valid_to__isnull=True).exists():
        user.user_permissions.add(*_team_perms())


def grant_team_admin_perms(user) -> None:
    """Grant the team-admin subset. Idempotent."""
    user.user_permissions.add(*_team_perms())


def revoke_team_admin_perms(user) -> None:
    """Revoke the team-admin subset on team demotion, unless still admin
    of any company or any other team."""
    if user.company_memberships.filter(role="admin", status="active").exists():
        return
    if user.team_memberships.filter(role="admin", valid_to__isnull=True).exists():
        return
    user.user_permissions.remove(*_admin_only_team_perms())


def grant_member_baseline_perms(user) -> None:
    """Grant the perms every active member needs. Idempotent."""
    user.user_permissions.add(*_member_baseline_perms())
