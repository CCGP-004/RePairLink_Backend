from fastapi import APIRouter

from app.api.v1 import (
    admin,
    auth,
    categories,
    inquiries,
    locations,
    notifications,
    providers,
    reports,
    requests,
    users,
    ws,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(locations.router)
api_router.include_router(categories.router)
api_router.include_router(providers.router)
api_router.include_router(requests.router)
api_router.include_router(reports.router)
api_router.include_router(inquiries.router)
api_router.include_router(notifications.router)
api_router.include_router(admin.router)
api_router.include_router(ws.router)
