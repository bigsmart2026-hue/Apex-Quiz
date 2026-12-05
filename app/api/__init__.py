"""Main API router."""
from fastapi import APIRouter
from app.api.routes import auth, banks, quiz, health, study_aids
from app.arena import routes as arena


api_router = APIRouter(prefix="/api")

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(banks.router)
api_router.include_router(quiz.router)
api_router.include_router(study_aids.router)
api_router.include_router(arena.router)
api_router.include_router(arena.content_router)
api_router.include_router(arena.room_router)
api_router.include_router(arena.event_router)


@api_router.get("/")
async def api_root():
    """API root endpoint."""
    return {
        "name": "Apex Quiz API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/health",
        "arena": "/api/arena/v1/health",
    }