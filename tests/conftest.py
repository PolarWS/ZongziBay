"""
pytest 公共配置
测试环境使用临时数据库文件，避免污染本地数据
"""
import os
import tempfile
from pathlib import Path

import bcrypt
import pytest
from fastapi.testclient import TestClient


def pytest_configure(config):
    """在收集测试前设置数据目录，确保应用首次导入时使用临时配置和数据库。"""
    data_dir = tempfile.TemporaryDirectory(prefix="zongzibay-tests-")
    config.add_cleanup(data_dir.cleanup)
    (Path(data_dir.name) / "config.yml").touch()

    env = pytest.MonkeyPatch()
    config.add_cleanup(env.undo)
    env.delenv("APP_ENV", raising=False)
    for key in tuple(os.environ):
        if key.startswith(("ZONGZI_", "ZONGZIBAY_")) and key != "ZONGZI_LIVE_TESTS":
            env.delenv(key)
    env.setenv("ZONGZIBAY_DATA_DIR", data_dir.name)
    env.setenv("ZONGZIBAY_UPDATE_DIR", str(Path(data_dir.name) / "updates"))
    env.setenv("ZONGZI_SECURITY_USERNAME", "admin")
    # 登录测试发送明文，直接注入哈希可以绕过配置加载时的 SHA-256 预处理。
    password_hash = bcrypt.hashpw(b"password123", bcrypt.gensalt(rounds=4)).decode("ascii")
    env.setenv("ZONGZI_SECURITY_PASSWORD", password_hash)


@pytest.fixture(autouse=True)
def _reset_login_rate_limiter():
    """每个测试前重置登录限流器。

    登录限流器是进程级单例，跨测试文件共享；完整测试套件大量登录会触发
    每分钟 30 次限制，导致后续测试登录失败。测试环境应视为可信，跳过限流。
    """
    from app.core.rate_limiter import login_rate_limiter
    login_rate_limiter.reset("testclient")
    yield
    login_rate_limiter.reset("testclient")


@pytest.fixture(scope="session")
def _test_database():
    from app.core.db import db

    get_conn = db.get_conn
    connections = set()

    def track_connection():
        connection = get_conn()
        connections.add(connection)
        return connection

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(db, "get_conn", track_connection)
        try:
            db.init_db()
            db.ensure_api_token_table()
            yield
        finally:
            # TestClient 在其他线程中处理请求，Windows 要求关闭所有连接后才能删除数据库。
            for connection in connections:
                connection.close()


@pytest.fixture
def client(_test_database):
    """FastAPI 测试客户端。显式初始化临时库表结构，避免依赖 lifespan 执行顺序。"""
    from app.main import app

    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        test_client.close()


@pytest.fixture
def token(client):
    """登录获取 token，供需要认证的接口使用"""
    resp = client.post(
        "/api/v1/users/login",
        data={"username": "admin", "password": "password123"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["code"] == 200
    return data["data"]["access_token"]
