"""Router registration for /api/v1/."""

from accounts.api import me_router
from accounts.api import router as accounts_router
from accounts.api import teams_router as team_select_router
from schedule.api import router as schedule_router
from schedule.api.members import members_router
from schedule.api.settings_employees import employees_router
from schedule.api.teams import team_detail_router
from schedule.api.teams import teams_router as company_teams_router
from schedule.api.titles import titles_router
from work_schedule.api.api import api
from work_schedule.api.errors import register_error_handlers
from work_schedule.api.manage import company_router
from work_schedule.api.smoke import router as smoke_router


def register_routers() -> None:
    register_error_handlers(api)
    api.add_router("/smoke/", smoke_router)
    api.add_router("/me/", me_router)
    api.add_router("/schedule/", schedule_router)

    # /companies/ — several routers share this prefix because they
    # expose distinct sub-paths (list, profile, titles, memberships,
    # teams list/create). No collision; Ninja resolves in registration
    # order and each router's patterns are disjoint.
    api.add_router("/companies/", accounts_router)
    api.add_router("/companies/", company_router)
    api.add_router("/companies/", titles_router)
    api.add_router("/companies/", members_router)
    api.add_router("/companies/", company_teams_router)

    api.add_router("/employees/", employees_router)

    # /teams/ — ORDER MATTERS. team_select_router exposes the literal
    # POST /teams/select/ (session team selection). team_detail_router
    # exposes GET/PATCH/DELETE /teams/<team_id>/... where team_id is a
    # str. If team_detail_router registers first, /teams/select/ matches
    # /{team_id}/ with team_id="select" and 404s. Mount
    # team_select_router first so the literal path wins.
    api.add_router("/teams/", team_select_router)
    api.add_router("/teams/", team_detail_router)
