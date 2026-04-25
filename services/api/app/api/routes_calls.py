from fastapi import APIRouter

from app.products.agent_economy.router import router as agent_economy_router
from app.products.voice_ops.router import router as voice_ops_router

router = APIRouter()
router.include_router(voice_ops_router)
router.include_router(agent_economy_router)
