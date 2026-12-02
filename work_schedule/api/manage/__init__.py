"""Settings-surface routers (Branch C). Mounted in api/urls.py."""

from .company import router as company_router

__all__ = ["company_router"]
