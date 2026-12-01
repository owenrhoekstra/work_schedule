"""Router registration for /api/v1/."""

from accounts.api import me_router, teams_router
from accounts.api import router as accounts_router
from schedule.api import router as schedule_router
from schedule.api.members import members_router
from schedule.api.settings_employees import employees_router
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
    api.add_router("/companies/", accounts_router)
    # Company profile (GET/PATCH /companies/<uuid>/). Same prefix as the
    # accounts router; the uuid converter keeps the two from colliding.
    api.add_router("/companies/", company_router)
    # Titles: /companies/<uuid>/titles/ — same prefix, distinct subpath.
    api.add_router("/companies/", titles_router)
    api.add_router("/companies/", members_router)
    api.add_router("/employees/", employees_router)
    api.add_router("/teams/", teams_router)
