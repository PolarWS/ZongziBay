from fastapi import APIRouter, Response

from app.core.version import get_version
from app.schemas.base import BaseResponse

router = APIRouter()


@router.get("", response_model=BaseResponse, summary="服务健康检查")
async def health_check(response: Response):
    """
    健康检查接口
    返回服务运行状态
    """
    response.headers["X-ZongziBay-Version"] = get_version()
    return BaseResponse.success(message="ok")
