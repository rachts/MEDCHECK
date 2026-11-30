from routers.auth import router as auth_router
from routers.chat import router as chat_router
from routers.check import router as check_router
from routers.client_error import router as client_error_router
from routers.india import router as india_router
from routers.medicines import router as medicines_router

__all__ = [
    "auth_router",
    "chat_router",
    "check_router",
    "client_error_router",
    "india_router",
    "medicines_router",
]
