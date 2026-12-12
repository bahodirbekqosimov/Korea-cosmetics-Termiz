"""Admin panel API: hammasi `/admin` ostida, xodim tokeni bilan."""

from fastapi import APIRouter

from app.api.admin import bot, catalog, orders, products, reports, showcase, staff

router = APIRouter(prefix="/admin")
for module in (staff, catalog, products, showcase, orders, reports, bot):
    router.include_router(module.router)
