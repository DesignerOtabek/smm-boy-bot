from aiogram import Router

from admin.handlers import router as admin_router
from .balance import router as balance_router
from .catalog import router as catalog_router
from .orders import router as orders_router
from .profile import router as profile_router
from .promo import router as promo_router
from .referral import router as referral_router
from .start import router as start_router
from .support import router as support_router


def setup_routers() -> Router:
    root = Router(name="root")
    sub_routers = (
        start_router,
        catalog_router,
        balance_router,
        orders_router,
        profile_router,
        promo_router,
        referral_router,
        support_router,
        admin_router,
    )
    for r in sub_routers:
        r._parent_router = None
        root.include_router(r)
    return root
