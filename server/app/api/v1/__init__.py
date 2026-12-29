from fastapi import APIRouter

from . import admin, agents, audit, auth, calendar, events, llm, system, tasks

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(calendar.router, prefix='/api/v1')
api_router.include_router(events.router, prefix='/api/v1')
api_router.include_router(tasks.router, prefix='/api/v1')
api_router.include_router(audit.router, prefix='/api/v1')
api_router.include_router(auth.router, prefix='/api/v1')
api_router.include_router(agents.router, prefix='/api/v1')
api_router.include_router(admin.router, prefix='/api/v1')
api_router.include_router(llm.router, prefix='/api/v1')
