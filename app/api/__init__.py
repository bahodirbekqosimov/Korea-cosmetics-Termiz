"""Barcha routerlar `/api/v1` ostida."""

from fastapi import APIRouter

from app.api import admin, catalog, engagement, orders, users

api_router = APIRouter(prefix="/api/v1")
for module in (users, catalog, engagement, orders, admin):
    api_router.include_router(module.router)
