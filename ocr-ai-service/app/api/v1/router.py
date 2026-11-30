from fastapi import APIRouter

from app.api.v1.routes import agent, analytics, courses, dev, engagement, health

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(courses.router, prefix="/courses", tags=["courses"])
api_router.include_router(agent.router, prefix="/agent", tags=["agent"])
api_router.include_router(engagement.router, prefix="/engagement", tags=["engagement"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
api_router.include_router(dev.router, prefix="/dev", tags=["dev"])
