"""Company profile: GET/PATCH /api/v1/companies/<id>/."""

from uuid import UUID

from ninja import Router
from ninja.errors import HttpError

from schedule.services import update_company
from work_schedule.api.permissions import CompanyAdmin

from .schemas import CompanyOut, CompanyPatchIn

router = Router(tags=["company"])


def _own_company(request, company_id: UUID):
    """The id in the path must be the session company. Anything else is
    a 404 (not 403) so ids of other tenants can't be probed. Platform
    admins switch companies via the picker like everyone else."""
    company = request.company
    if company is None or company.pk != company_id:
        raise HttpError(404, "Company not found.")
    return company


# {uuid:company_id}, not {company_id}: this router shares the /companies/
# prefix with accounts' POST /select/, and the uuid converter means
# "select" can never match this pattern whatever order they register in.


@router.get("/{uuid:company_id}/", auth=CompanyAdmin(), response=CompanyOut)
def get_company(request, company_id: UUID):
    return _own_company(request, company_id)


@router.patch("/{uuid:company_id}/", auth=CompanyAdmin(), response=CompanyOut)
def patch_company(request, company_id: UUID, payload: CompanyPatchIn):
    company = _own_company(request, company_id)
    return update_company(company, **payload.model_dump(exclude_unset=True))
