import logging
import os
import sys

import requests

_LOG_FORMAT = "%(asctime)s - %(levelname)s - %(name)s - %(message)s"
_LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


def configure_logging() -> None:
    level = os.getenv("ZONGZIBAY_LOG_LEVEL", "INFO").strip().upper()
    logging.basicConfig(
        level=logging.INFO, format=_LOG_FORMAT, datefmt=_LOG_DATE_FORMAT, stream=sys.stdout
    )
    if level not in _LEVELS:
        logging.getLogger("zongzibay").warning("日志级别设置无效，使用 INFO")
        level = "INFO"

    for name in ("app", "zongzibay", "uvicorn", "uvicorn.error"):
        logging.getLogger(name).setLevel(level)

    # Uvicorn CLI 在导入应用前安装自己的处理器。复用这些处理器，统一输出格式。
    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_LOG_DATE_FORMAT)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        for handler in logging.getLogger(name).handlers:
            handler.setFormatter(formatter)

    # 访问日志和 HTTP 客户端的 INFO 日志会输出含查询参数的 URL。
    for name in ("uvicorn.access", "httpx", "httpcore", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)


def exception_summary(exc: BaseException) -> str:
    """提供诊断所需的异常类型和 HTTP 状态，避免记录上游 URL 或响应内容。"""
    if isinstance(exc, requests.RequestException) and exc.response is not None:
        return f"{type(exc).__name__} (HTTP {exc.response.status_code})"
    return type(exc).__name__
