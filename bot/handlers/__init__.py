from aiogram import Router

from . import admin, common, shop, wallet


def setup_routers() -> Router:
    router = Router(name="root")
    router.include_router(common.router)
    router.include_router(admin.router)
    router.include_router(wallet.router)
    router.include_router(shop.router)
    return router
