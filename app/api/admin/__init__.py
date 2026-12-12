"""Admin panel API: hammasi `/admin` ostida, xodim tokeni bilan."""

from fastapi import APIRouter

from app.api.admin import catalog, orders, products, reports, showcase, staff

router = APIRouter(prefix="/admin")
for module in (staff, catalog, products, showcase, orders, reports):
    router.include_router(module.router)
