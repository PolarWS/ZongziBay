import logging
import os
from typing import Any, List, Optional

import requests
from tmdbv3api import TMDb, Movie, TV, Search, Trending, Discover
from tmdbv3api.exceptions import TMDbException

from app.core.config import config
from app.core.logging_config import exception_summary
from app.schemas.base import BusinessException, ErrorCode

logger = logging.getLogger(__name__)


def _tmdb_error(exc: Exception, subject: str) -> BusinessException:
    """把 tmdbv3api 抛出的异常翻译成业务异常。

    否则 TMDbException 会一路逃到全局兜底处理器：接口只回 "服务器内部错误"，
    且该错误路径会静默关闭 keep-alive 连接（见 app/core/handlers.py 的说明）。
    """
    msg = str(exc)
    low = msg.lower()
    if "could not be found" in low or "not found" in low:
        return BusinessException(code=ErrorCode.NOT_FOUND_ERROR, message=f"TMDB 中未找到该{subject}")
    if "no api key" in low:
        return BusinessException(code=ErrorCode.SYSTEM_ERROR, message="TMDB API Key 未配置")
    logger.warning("TMDB 详情请求失败 media_type=%s error=%s", subject, exception_summary(exc))
    return BusinessException(code=ErrorCode.SYSTEM_ERROR, message=f"TMDB 请求失败: {msg}")

# 英文区国家优先级（用于从 alternative_titles 中选取英文标题）
_ENGLISH_COUNTRIES = ("US", "GB", "AU", "CA")

# tmdbv3api 的 TMDb.__init__ 会把 _base 硬编码为官方地址，且部分方法会在内部
# 新建实例（例如 Movie.search() 内部 new 一个 Search()），导致仅修改实例属性
# 无法让 api_domain 配置生效。这里统一 patch TMDb.__init__，使所有新建对象
# 都采用当前配置的域名。
_TMDB_API_DOMAIN = "api.themoviedb.org"
_ORIG_TMDB_INIT = TMDb.__init__


def _tmdb_base_url() -> str:
    """当前配置对应的 TMDB API base（含 /3）。"""
    return f"https://{_TMDB_API_DOMAIN}/3"


def _patched_tmdb_init(self, *args, **kwargs):
    _ORIG_TMDB_INIT(self, *args, **kwargs)
    self._base = _tmdb_base_url()


TMDb.__init__ = _patched_tmdb_init



def _attr_or_key(obj: Any, key: str) -> Optional[str]:
    """从 tmdbv3api AsObj 或 dict 中取属性/键值"""
    if obj is None:
        return None
    v = getattr(obj, key, None)
    if v is not None:
        return str(v).strip() if v else None
    if isinstance(obj, dict):
        v = obj.get(key)
        return str(v).strip() if v else None
    return None


class TMDBService:
    """TMDB API 服务，封装电影、剧集搜索及详情"""

    def __init__(self):
        self.tmdb = TMDb()
        self.movie = Movie()
        self.tv = TV()
        self.search = Search()
        self.trending = Trending()
        self.discover = Discover()
        # 子对象创建完毕后再应用配置，确保 _base 被正确覆盖
        self.reload_config()

    def _objs(self):
        """返回所有会实际发起请求的 tmdbv3api 子对象（用于同步 _base）。"""
        return tuple(
            obj for obj in (
                getattr(self, name, None)
                for name in ("movie", "tv", "search", "trending", "discover", "tmdb")
            ) if obj is not None
        )

    def reload_config(self) -> None:
        """从当前运行时配置刷新 TMDB 客户端参数（设置页保存后可立即生效）。"""
        self.tmdb.api_key = config.get("tmdb.api_key") or ""
        self.tmdb.language = config.get("tmdb.language", "zh-CN")
        api_domain = (config.get("tmdb.api_domain", "https://api.themoviedb.org") or "https://api.themoviedb.org").strip()
        # 兼容旧配置：去掉误填的 http(s):// 前缀和末尾 /
        if api_domain.startswith("https://"):
            api_domain = api_domain[8:]
        elif api_domain.startswith("http://"):
            api_domain = api_domain[7:]
        api_domain = api_domain.rstrip("/")
        base = f"https://{api_domain}/3"
        # 记录到模块级，使 tmdbv3api 后续内部新建的实例（如 Movie.search() 里的
        # Search()）也能拿到正确域名
        global _TMDB_API_DOMAIN
        _TMDB_API_DOMAIN = api_domain
        self.tmdb._base = base
        # 已存在的子对象也要立即同步
        for obj in self._objs():
            obj._base = base

    @staticmethod
    def _extract_results(raw) -> List[Any]:
        """从 tmdbv3api 返回值中安全提取结果列表。
        
        tmdbv3api 的 AsObj 正常迭代时直接产出每个结果项（AsObj 实例），
        但在某些边界情况下会退化为迭代字典 key（字符串）。
        这里先尝试正常迭代，发现是字符串就回退到取 .results 属性。
        """
        if isinstance(raw, list):
            return raw
        try:
            items = list(raw)
            # 如果迭代产出了字符串，说明遍历的是 dict 的 key 而非结果
            if items and isinstance(items[0], str):
                if hasattr(raw, 'results'):
                    inner = raw.results
                    return list(inner) if not isinstance(inner, list) else inner
                return []
            return items
        except Exception:
            return []

    @staticmethod
    def _extract_total(raw, fallback_obj=None) -> int:
        """从 tmdbv3api 返回值中安全提取总数"""
        total = getattr(raw, 'total_results', None)
        if total is None and fallback_obj is not None:
            total = getattr(fallback_obj, 'total_results', 0)
        try:
            return int(total or 0)
        except Exception:
            return 0

    def search_movies(self, query: str, page: int = 1) -> List[Any]:
        """搜索电影"""
        if not query or not query.strip():
            return []
        raw = self.movie.search(query.strip(), page=page)
        return self._extract_results(raw)

    def search_tv_shows(self, query: str, page: int = 1) -> List[Any]:
        """搜索电视剧/番剧"""
        if not query or not query.strip():
            return []
        raw = self.tv.search(query.strip(), page=page)
        return self._extract_results(raw)

    def search_movies_with_total(self, query: str, page: int = 1) -> tuple:
        """搜索电影并返回总数"""
        if not query or not query.strip():
            return [], 0
        raw = self.movie.search(query.strip(), page=page)
        return self._extract_results(raw), self._extract_total(raw, self.movie)

    def search_tv_shows_with_total(self, query: str, page: int = 1) -> tuple:
        """搜索剧集并返回总数"""
        if not query or not query.strip():
            return [], 0
        raw = self.tv.search(query.strip(), page=page)
        return self._extract_results(raw), self._extract_total(raw, self.tv)

    def search_multi(self, query: str, page: int = 1) -> List[Any]:
        """混合搜索（电影、电视、人物等）"""
        return self.search.multi(query, page=page)

    @staticmethod
    def _detail_to_dict(detail: Any) -> dict:
        """将 tmdbv3api 详情对象转换为完整原始 dict（含嵌套结构）"""
        raw = getattr(detail, "_json", None)
        if isinstance(raw, dict):
            return dict(raw)
        if isinstance(detail, dict):
            return dict(detail)
        if hasattr(detail, "__dict__"):
            return {k: v for k, v in detail.__dict__.items() if not k.startswith("_")}
        return {}

    def _get_cast(self, api_obj: Any, media_id: int, limit: int = 15) -> List[dict]:
        """获取主要演员阵容（按 TMDB 顺序取前 N 位）"""
        try:
            credits = api_obj.credits(media_id)
            cast_raw = getattr(credits, "cast", None)
            cast_list = list(cast_raw) if cast_raw else []
            result: List[dict] = []
            for c in cast_list[:limit]:
                name = _attr_or_key(c, "name")
                if not name:
                    continue
                result.append({
                    "id": getattr(c, "id", None) if not isinstance(c, dict) else c.get("id"),
                    "name": name,
                    "character": _attr_or_key(c, "character"),
                    "profile_path": _attr_or_key(c, "profile_path"),
                })
            return result
        except Exception as e:
            logger.debug("获取演员阵容失败 media_id=%s error=%s", media_id, exception_summary(e))
            return []

    def get_movie_details(self, movie_id: int) -> Any:
        """获取电影详情（含主要演员阵容）"""
        try:
            detail = self.movie.details(movie_id)
        except TMDbException as e:
            raise _tmdb_error(e, "电影") from e
        data = self._detail_to_dict(detail)
        data["cast"] = self._get_cast(self.movie, movie_id)
        return data

    def get_tv_details(self, tv_id: int) -> Any:
        """获取电视剧详情（含主要演员阵容）"""
        try:
            detail = self.tv.details(tv_id)
        except TMDbException as e:
            raise _tmdb_error(e, "剧集") from e
        data = self._detail_to_dict(detail)
        data["cast"] = self._get_cast(self.tv, tv_id)
        return data

    def get_movie_english_title(self, movie_id: int) -> Optional[str]:
        """获取电影的英文标题（供海盗湾等英文搜索使用）。优先 en-US 详情主标题，再 fallback 到 alternative_titles。"""
        try:
            old_lang = self.tmdb.language
            self.tmdb.language = "en-US"
            try:
                detail = self.movie.details(movie_id)
                title = _attr_or_key(detail, "title")
                if title:
                    return title
            finally:
                self.tmdb.language = old_lang
        except Exception as e:
            logger.debug("获取电影英文主标题失败 movie_id=%s error=%s", movie_id, exception_summary(e))
        try:
            raw = self.movie.alternative_titles(movie_id)
            titles = raw if isinstance(raw, list) else list(raw) if raw else []
            for country in _ENGLISH_COUNTRIES:
                for t in titles:
                    if (_attr_or_key(t, "iso_3166_1") or "").upper() == country:
                        title = _attr_or_key(t, "title")
                        if title:
                            return title
            for t in titles:
                title = _attr_or_key(t, "title")
                if title:
                    return title
            return None
        except Exception as e:
            logger.debug("获取电影英文标题 alternative_titles 失败 movie_id=%s error=%s", movie_id, exception_summary(e))
            return None

    def get_tv_english_title(self, tv_id: int) -> Optional[str]:
        """获取剧集的英文标题（供海盗湾等英文搜索使用）。优先 en-US 详情主标题（避免取到工作名如 Montauk），再 fallback 到 alternative_titles。"""
        try:
            old_lang = self.tmdb.language
            self.tmdb.language = "en-US"
            try:
                detail = self.tv.details(tv_id)
                name = _attr_or_key(detail, "name")
                if name:
                    return name
            finally:
                self.tmdb.language = old_lang
        except Exception as e:
            logger.debug("获取剧集英文主标题失败 tv_id=%s error=%s", tv_id, exception_summary(e))
        try:
            raw = self.tv.alternative_titles(tv_id)
            results = raw if isinstance(raw, list) else list(raw) if raw else []
            for country in _ENGLISH_COUNTRIES:
                for t in results:
                    if (_attr_or_key(t, "iso_3166_1") or "").upper() == country:
                        title = _attr_or_key(t, "title")
                        if title:
                            return title
            for t in results:
                title = _attr_or_key(t, "title")
                if title:
                    return title
            return None
        except Exception as e:
            logger.debug("获取剧集英文标题 alternative_titles 失败 tv_id=%s error=%s", tv_id, exception_summary(e))
            return None

    @staticmethod
    def _total_from_raw(raw: Any, fallback: int) -> int:
        """从 TMDB 列表响应或环境变量取 total_results（tmdbv3api 会把 total_results 写入 os.environ）"""
        total = getattr(raw, "total_results", None)
        if total is None:
            try:
                total = os.environ.get("total_results")
            except Exception:
                pass
        try:
            return int(total) if total is not None else fallback
        except (TypeError, ValueError):
            return fallback

    def get_trending_movies(self, page: int = 1, window: str = "week") -> tuple:
        """热播电影，window: day | week，返回 (list, total)"""
        try:
            raw = self.trending.movie_day(page=page) if window == "day" else self.trending.movie_week(page=page)
            results = self._extract_results(raw)
            return results, self._total_from_raw(raw, len(results))
        except requests.RequestException as e:
            logger.warning("TMDB 热播电影请求失败 page=%s error=%s", page, exception_summary(e))
            return [], 0

    def get_trending_tv(self, page: int = 1, window: str = "week") -> tuple:
        """热播剧集，window: day | week，返回 (list, total)"""
        try:
            raw = self.trending.tv_day(page=page) if window == "day" else self.trending.tv_week(page=page)
            results = self._extract_results(raw)
            return results, self._total_from_raw(raw, len(results))
        except requests.RequestException as e:
            logger.warning("TMDB 热播剧集请求失败 page=%s error=%s", page, exception_summary(e))
            return [], 0

    def get_popular_movies(self, page: int = 1) -> tuple:
        """热门电影，返回 (list, total)"""
        try:
            raw = self.movie.popular(page=page)
            results = self._extract_results(raw) if not isinstance(raw, list) else raw
            return results, self._total_from_raw(raw, len(results))
        except requests.RequestException as e:
            logger.warning("TMDB 热门电影请求失败 page=%s error=%s", page, exception_summary(e))
            return [], 0

    def get_popular_tv(self, page: int = 1) -> tuple:
        """热门剧集，返回 (list, total)"""
        try:
            raw = self.tv.popular(page=page)
            results = self._extract_results(raw) if not isinstance(raw, list) else raw
            return results, self._total_from_raw(raw, len(results))
        except requests.RequestException as e:
            logger.warning("TMDB 热门剧集请求失败 page=%s error=%s", page, exception_summary(e))
            return [], 0

    def get_top_rated_movies(self, page: int = 1) -> tuple:
        """高分电影，返回 (list, total)"""
        try:
            raw = self.movie.top_rated(page=page)
            results = self._extract_results(raw) if not isinstance(raw, list) else raw
            return results, self._total_from_raw(raw, len(results))
        except requests.RequestException as e:
            logger.warning("TMDB 高分电影请求失败 page=%s error=%s", page, exception_summary(e))
            return [], 0

    def get_top_rated_tv(self, page: int = 1) -> tuple:
        """高分剧集，返回 (list, total)"""
        try:
            raw = self.tv.top_rated(page=page)
            results = self._extract_results(raw) if not isinstance(raw, list) else raw
            return results, self._total_from_raw(raw, len(results))
        except requests.RequestException as e:
            logger.warning("TMDB 高分剧集请求失败 page=%s error=%s", page, exception_summary(e))
            return [], 0

    def get_top_rated_anime(self, page: int = 1) -> tuple:
        """历史高分番剧（动画剧集）。

        用 TMDB discover 按题材=动画(16) 过滤，评分降序，且要求足够票数以过滤冷门条目。
        返回 (list, total)，与其它列表接口保持一致。
        """
        params = {
            "with_genres": "16",
            "sort_by": "vote_average.desc",
            "vote_count.gte": 300,
            "page": page,
        }
        try:
            raw = self.discover.discover_tv_shows(params)
            results = self._extract_results(raw)
            total = self._total_from_raw(raw, len(results))
            if not total:
                total = getattr(self.discover, "total_results", 0) or len(results)
            return results, int(total or 0)
        except requests.RequestException as e:
            logger.warning("TMDB 高分番剧请求失败 page=%s error=%s", page, exception_summary(e))
            return [], 0
        except Exception as e:
            logger.warning("TMDB 高分番剧解析失败 page=%s error=%s", page, exception_summary(e))
            return [], 0

    def get_search_suggestions(self, query: str, limit: int = 10, media_type: str = "") -> List[str]:
        """获取搜索补全提示，支持按类型过滤"""
        if not query or not query.strip():
            return []
        try:
            suggestions = []
            if media_type == "movie":
                results = self._extract_results(self.movie.search(query.strip()))
                for r in results:
                    title = getattr(r, 'title', None) or (r.get('title') if isinstance(r, dict) else None)
                    if title:
                        suggestions.append(title)
            elif media_type == "tv":
                results = self._extract_results(self.tv.search(query.strip()))
                for r in results:
                    name = getattr(r, 'name', None) or (r.get('name') if isinstance(r, dict) else None)
                    if name:
                        suggestions.append(name)
            else:
                results = self.search.multi(query.strip())
                for result in results:
                    if hasattr(result, 'title'):
                        suggestions.append(result.title)
                    elif hasattr(result, 'name'):
                        suggestions.append(result.name)
            return list(dict.fromkeys(suggestions))[:limit]  # 去重并截取
        except Exception as e:
            logger.warning("TMDB 搜索建议获取失败 error=%s", exception_summary(e))
            return []


tmdb_service = TMDBService()
