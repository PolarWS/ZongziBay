"""真实服务商接口联调测试（默认跳过，按需触发）

覆盖 5 个外部服务：

    TMDB           电影搜索 / 详情 / 英文标题 / 发现   —— 用内置的默认 api_key
    ASSRT          配额 / 字幕搜索                    —— 用内置的默认 token
    Anime Garden   资源搜索 / 字幕组 / 响应契约        —— 公开接口
    Bangumi        每日放送 / 条目详情                 —— 公开接口
    PirateBay      种子搜索                          —— 公开接口

为什么默认跳过
--------------
这些用例会真的打外部接口，用的还是「默认给用户使用」的公共 key。放进每次 CI
会撞限流（ASSRT 509 / TMDB 429），上游抖动也会让 PR 无端变红。所以默认只跑
mock 单测，需要时手动触发：

    ZONGZI_LIVE_TESTS=1 python -m pytest tests/test_live_providers.py -v

    # Windows PowerShell
    $env:ZONGZI_LIVE_TESTS=1; python -m pytest tests/test_live_providers.py -v

断言的是「我们依赖的字段还在」，而不是「接口返回 200」：上游一改字段，
这里就会红，比等到线上整页搜索失败再发现要好。

不覆盖
------
qBittorrent / Transmission / Aria2 / 磁力解析：需要真实下载器实例，
属于容器内集成环节，见 tests/docker/。
"""
import os
from unittest.mock import patch

import pytest
import requests

from app.schemas.base import BusinessException
from app.services.anime_garden_service import AnimeGardenService
from app.services.bangumi_service import BangumiService
from app.services.piratebay_service import PirateBayService

_LIVE = os.getenv("ZONGZI_LIVE_TESTS") == "1"

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not _LIVE,
        reason="真实服务商接口联调：设置 ZONGZI_LIVE_TESTS=1 后运行",
    ),
]


def _config_patch(module: str, values: dict):
    """把 config.get 换成固定值，用来注入内置 key（不改用户的 config.yml）"""
    return patch(
        f"{module}.config.get",
        side_effect=lambda key, default=None: values.get(key, default),
    )


def _error_text(exc: Exception) -> str:
    return str(getattr(exc, "message", None) or exc)


# ---------------------------------------------------------------------------
# TMDB（内置默认 api_key）
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def tmdb_service():
    from app.api.v1.system import _DEFAULT_TMDB_API_KEY
    from app.services.tmdb_service import TMDBService

    values = {
        "tmdb.api_key": _DEFAULT_TMDB_API_KEY,
        "tmdb.language": "zh-CN",
        "tmdb.api_domain": "https://api.themoviedb.org",
    }
    # tmdbv3api 把 api_key/language 存在环境变量里，用完要还原，避免污染其它用例
    old_key = os.environ.get("TMDB_API_KEY")
    old_lang = os.environ.get("TMDB_LANGUAGE")
    with _config_patch("app.services.tmdb_service", values):
        svc = TMDBService()
    yield svc
    for name, old in (("TMDB_API_KEY", old_key), ("TMDB_LANGUAGE", old_lang)):
        if old is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = old


class TestTmdbLive:
    def test_search_movies(self, tmdb_service):
        from app.services.tmdb_service import _attr_or_key

        items = tmdb_service.search_movies("盗梦空间")
        assert items, "TMDB 电影搜索返回空（key 失效或接口变更）"
        assert _attr_or_key(items[0], "id")
        assert _attr_or_key(items[0], "title")

    def test_movie_details(self, tmdb_service):
        data = tmdb_service.get_movie_details(550)  # Fight Club
        assert data.get("id") == 550
        assert data.get("title"), "详情缺 title"
        assert isinstance(data.get("cast"), list), "详情缺演员阵容"

    def test_movie_english_title(self, tmdb_service):
        assert tmdb_service.get_movie_english_title(550) == "Fight Club"

    def test_discover_top_rated_anime(self, tmdb_service):
        items, total = tmdb_service.get_top_rated_anime(1)
        assert total > 0, "发现接口 total_results 丢失"
        assert items, "发现接口无结果"


# ---------------------------------------------------------------------------
# ASSRT（内置默认 token）
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def assrt_service():
    from app.api.v1.system import _DEFAULT_ASSRT_TOKEN
    from app.services.assrt_service import AssrtService

    values = {
        "subtitle.assrt.token": _DEFAULT_ASSRT_TOKEN,
        "subtitle.assrt.base_url": "https://api.assrt.net",
    }
    with _config_patch("app.services.assrt_service", values):
        svc = AssrtService()
    assert svc.is_available(), "内置 token 未被识别"
    return svc


def _skip_if_rate_limited(exc: Exception) -> None:
    text = _error_text(exc)
    if any(k in text for k in ("509", "429", "配额", "频繁")):
        pytest.skip(f"默认 token 触发限流（不是代码问题）：{text}")


@pytest.fixture(scope="module")
def assrt_search(assrt_service):
    """搜索结果在模块内复用，少打一次接口 = 少消耗默认 token 的配额"""
    try:
        return assrt_service.search_subs("葬送的芙莉莲")
    except BusinessException as e:
        _skip_if_rate_limited(e)
        raise


class TestAssrtLive:
    def test_quota(self, assrt_service):
        try:
            quota = assrt_service.get_quota()
        except BusinessException as e:
            _skip_if_rate_limited(e)
            raise
        assert quota >= 0

    def test_search_subs(self, assrt_search):
        items, total = assrt_search
        assert total > 0, "ASSRT 搜索返回 0 条（默认 token 失效或字段又变了）"
        first = items[0]
        assert first.id > 0
        assert first.native_name or first.videoname, "列表项缺字幕名"

    def test_sub_detail(self, assrt_service, assrt_search):
        items, _ = assrt_search
        if not items:
            pytest.skip("没有搜到字幕，跳过详情检查")
        try:
            detail = assrt_service.get_sub_detail(items[0].id)
        except BusinessException as e:
            _skip_if_rate_limited(e)
            raise
        assert detail.id == items[0].id
        assert detail.url or detail.filelist, "详情缺下载地址"


# ---------------------------------------------------------------------------
# Anime Garden（公开接口）
# ---------------------------------------------------------------------------

class TestAnimeGardenLive:
    def test_upstream_payload_parses(self):
        """用真实上游响应喂给解析器：钉住「上游字段缺失也能解析」这条契约"""
        svc = AnimeGardenService()
        resp = requests.get(
            svc.base_url,
            params={"search": ["赛博朋克"], "page": 1, "pageSize": 3},
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()

        assert data.get("status")
        assert isinstance(data.get("resources"), list)

        parsed = svc._parse_response(data)
        assert parsed["resources"], "上游返回 0 条资源，无法验证解析链路"
        for r in parsed["resources"]:
            assert r["title"]
            assert r["magnet"].startswith("magnet:?xt=urn:btih:")
            assert r["size"] > 0, "size 字段丢失或为 0"
            assert r["createdAt"]
        assert parsed["complete"] in (True, False, None)

    def test_search_service(self):
        result = AnimeGardenService().search("赛博朋克", page=1, page_size=5)
        assert result["resources"], "搜索返回空"
        assert result["pagination"], "分页信息丢失"
        assert result["query_used"]

    def test_get_teams(self):
        teams = AnimeGardenService().get_teams()
        assert teams, "字幕组列表为空"
        assert teams[0].get("id")
        assert teams[0].get("name")


# ---------------------------------------------------------------------------
# Bangumi（公开接口）
# ---------------------------------------------------------------------------

class TestBangumiLive:
    def test_calendar(self):
        days = BangumiService().get_calendar()
        assert days, "每日放送返回空"
        items = [it for d in days for it in d["items"]]
        assert items, "每日放送所有分组都为空"
        assert items[0]["id"] and items[0]["name"]

    def test_subject_detail(self):
        data = BangumiService().get_subject(400602)  # 间谍过家家
        assert data["id"] == 400602
        assert data["name"]
        assert data["url"].endswith("/400602")


# ---------------------------------------------------------------------------
# PirateBay（公开接口，部分地区不可达）
# ---------------------------------------------------------------------------

class TestPirateBayLive:
    def test_search(self):
        try:
            results = PirateBayService().search("Fight Club")
        except requests.RequestException as e:
            pytest.skip(f"apibay 在当前网络不可达（地区/DNS 限制）：{e}")
        assert results, "海盗湾返回空结果"
        first = results[0]
        assert first.info_hash
        assert first.magnet.startswith("magnet:?xt=urn:btih:")
