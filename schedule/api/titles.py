"""Company-scoped titles management.

Physical location is schedule/api/ because Title lives in
schedule/models.py; URL prefix is /companies/<id>/titles/ because
titles are a company-admin resource, not a scheduling one. Mounted at
/companies/ in work_schedule/api/urls.py — same prefix as company_router
and accounts_router; the path segments are distinct so no collision.

Response surface: only `id` and `name` are exposed. `display_order` and
`show_in_name` are internal (settings UI doesn't expose reorder or
"show in name" — deferred). Ordering comes from the model's
Meta.ordering = ["display_order", "name"].
"""

from uuid import UUID

from django.db import IntegrityError, transaction
from ninja import Router
from ninja.errors import HttpError

from schedule.errors import FieldError, RuleError
from schedule.models import Employee, Title
from work_schedule.api.auth import session_auth
from work_schedule.api.permissions import HasPerm

from .schemas import TitleCreate, TitleSchema, TitleUpdate

titles_router = Router(tags=["titles"], auth=session_auth)


def _get_company(request, company_id: UUID):
    """Return the tenant, or 404 if company_id doesn't match the session.

    Strict on session-company discipline: a platform admin acting on
    another tenant must switch their session first via
    /api/v1/companies/select/. Mirrors the company profile endpoint.
    """
    company = request.company
    if company is None:
        raise HttpError(400, "No company in context.")
    if company.id != company_id:
        raise HttpError(404, "Not found.")
    return company


def _get_title(company, title_id: UUID) -> Title:
    try:
        return Title.objects.get(pk=title_id, company=company)
    except Title.DoesNotExist:
        raise HttpError(404, "Title not found.")


def _clean_name(raw: str) -> str:
    name = (raw or "").strip()
    if not name:
        raise FieldError("name", "Title is required.")
    if len(name) > 20:
        raise FieldError("name", "Title must be 20 characters or fewer.")
    return name


@titles_router.get(
    "/{company_id}/titles/",
    auth=HasPerm("schedule.view_title"),
    response=list[TitleSchema],
)
def list_titles(request, company_id: UUID):
    company = _get_company(request, company_id)
    return [
        {"id": str(t.id), "name": t.name} for t in Title.objects.filter(company=company)
    ]


@titles_router.post(
    "/{company_id}/titles/",
    auth=HasPerm("schedule.add_title"),
    response={201: TitleSchema},
)
def create_title(request, company_id: UUID, payload: TitleCreate):
    company = _get_company(request, company_id)
    name = _clean_name(payload.name)
    if Title.objects.filter(company=company, name__iexact=name).exists():
        raise FieldError("name", "A title with that name already exists.")
    try:
        with transaction.atomic():
            last = (
                Title.objects.filter(company=company).order_by("-display_order").first()
            )
            next_order = (last.display_order + 10) if last else 10
            title = Title.objects.create(
                company=company, name=name, display_order=next_order
            )
    except IntegrityError:
        raise FieldError("name", "A title with that name already exists.")
    return 201, {"id": str(title.id), "name": title.name}


@titles_router.patch(
    "/{company_id}/titles/{title_id}/",
    auth=HasPerm("schedule.change_title"),
    response=TitleSchema,
)
def update_title(request, company_id: UUID, title_id: UUID, payload: TitleUpdate):
    company = _get_company(request, company_id)
    title = _get_title(company, title_id)
    name = _clean_name(payload.name)
    if (
        Title.objects.filter(company=company, name__iexact=name)
        .exclude(pk=title.pk)
        .exists()
    ):
        raise FieldError("name", "A title with that name already exists.")
    title.name = name
    try:
        title.save(update_fields=["name"])
    except IntegrityError:
        raise FieldError("name", "A title with that name already exists.")
    return {"id": str(title.id), "name": title.name}


@titles_router.delete(
    "/{company_id}/titles/{title_id}/",
    auth=HasPerm("schedule.delete_title"),
    response={204: None},
)
def delete_title(request, company_id: UUID, title_id: UUID):
    company = _get_company(request, company_id)
    title = _get_title(company, title_id)
    in_use = Employee.objects.filter(company=company, title=title).count()
    if in_use > 0:
        noun = "employee uses" if in_use == 1 else "employees use"
        raise RuleError(f"{in_use} {noun} this title. Change theirs first.")
    title.delete()
    return 204, None
