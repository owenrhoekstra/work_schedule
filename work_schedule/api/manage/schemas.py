"""Schemas for the settings ("manage") surface."""

from uuid import UUID

from ninja import Schema


class CompanyOut(Schema):
    # Deliberately tiny. slug (frozen), cycle_epoch (editing it would
    # shift every multi-week rotation), domain, site_url and app_name are
    # not part of the settings contract.
    id: UUID
    name: str
    allow_member_view_all: bool


class CompanyPatchIn(Schema):
    name: str | None = None
    allow_member_view_all: bool | None = None
