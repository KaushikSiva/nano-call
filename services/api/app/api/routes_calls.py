from fastapi import APIRouter

from app.products.agent_economy.router import router as agent_economy_router

router = APIRouter()
router.include_router(agent_economy_router)
