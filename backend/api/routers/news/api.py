import logging

from fastapi import APIRouter, Depends

from api.dependencies import get_current_user
from infrastructure.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("")
async def get_news(user: User = Depends(get_current_user)):
    pass
