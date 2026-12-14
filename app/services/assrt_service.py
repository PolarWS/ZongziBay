# ASSRT 字幕站 API 封装：搜索、详情、相似；字幕为 HTTP 直链，由本程序下载后走任务队列（移动/重命名），不经过 qB
import logging
import os
import re
import ssl
import uuid
from contextlib import closing
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Any, Dict, List, Optional, Tuple

import requests

from app.core.config import config
from app.core.db import db
from app.core.logging_config import exception_summary
from app.schemas.assrt import (
    AssrtFileListItem,
    AssrtLang,
    AssrtLangList,
    AssrtProducer,
    AssrtSubDetail,
    AssrtSubItem,
)
from app.schemas.base import BusinessException, ErrorCode
from app.schemas.notification import NotificationType
from app.services.archive_service import (
    ArchiveExtractionError,
    ExtractedSubtitle,
    SUBTITLE_EXTENSIONS,
    extract_subtitle_files,
)

logger = logging.getLogger(__name__)


_SEASON_PATTERNS = (
    re.compile(r"(?:^|[^A-Za-z0-9])S(\d{1,2})(?=E|[^0-9]|$)", re.IGNORECASE),
    re.compile(r"(?:^|[^0-9])(\d{1,2})x\d{1,3}(?:[^0-9]|$)", re.IGNORECASE),
    re.compile(r"E\d{1,3}S(\d{1,2})", re.IGNORECASE),
    re.compile(r"Season[ _.-]*(\d{1,2})", re.IGNORECASE),
    re.compile(r"第([0-9]{1,2})季"),
    re.compile(r"第([一二三四五六七八九十]+)季"),
)
_CHINESE_SEASONS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3,
    "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}


def _safe_relative_parts(value: Optional[str]) -> tuple[str, ...]:
    """Normalize a requested relative subtitle path without allowing traversal."""
    raw = (value or "").replace("\\", "/")
    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        raw = raw.lstrip("/")
        raw = re.sub(r"^[A-Za-z]:/?", "", raw)
    parts = tuple(
        part for part in PurePosixPath(raw).parts
        if part not in ("", ".", "..") and "\x00" not in part
    )
    return parts


def _season_from_path(value: str) -> Optional[int]:
    for pattern in _SEASON_PATTERNS:
        match = pattern.search(value)
        if not match:
            continue
        raw = match.group(1)
        if raw.isdigit():
            season = int(raw)
        elif "十" in raw:
            tens, _, units = raw.partition("十")
            season = (_CHINESE_SEASONS.get(tens, 1) if tens else 1) * 10
            season += _CHINESE_SEASONS.get(units, 0) if units else 0
        else:
            season = _CHINESE_SEASONS.get(raw)
        if season is not None and 0 <= season <= 99:
            return season
    return None


def _seasoned_destination(
    requested_name: Optional[str], source_name: str, extracted: Optional[ExtractedSubtitle] = None
) -> tuple[str, str]:
    """Return target directory and filename, grouping recognizable seasons together."""
    requested_parts = _safe_relative_parts(requested_name)
    if not requested_parts:
        requested_parts = _safe_relative_parts(source_name)
    if not requested_parts:
        requested_parts = ("subtitle.srt",)

    if extracted is None:
        source_parts = _safe_relative_parts(source_name)
    else:
        source_parts = _safe_relative_parts(extracted.relative_path)
    source_parts = source_parts or (Path(source_name).name or "subtitle.srt",)

    source_season_index = next(
        (index for index, part in enumerate(source_parts[:-1]) if _season_from_path(part) is not None),
        None,
    )
    requested_season_index = next(
        (index for index, part in enumerate(requested_parts[:-1]) if _season_from_path(part) is not None),
        None,
    )
    if extracted is None:
        season_source = "/".join((*source_parts, *requested_parts))
        season = _season_from_path(season_source)
    else:
        season = _season_from_path(source_parts[-1])
        if season is None and source_season_index is not None:
            season = _season_from_path(source_parts[source_season_index])
        if season is None and requested_season_index is not None:
            season = _season_from_path(requested_parts[requested_season_index])

    if extracted is None:
        base_parts = requested_parts[:-1]
        filename = requested_parts[-1]
        if season is not None and requested_season_index is None:
            base_parts = (*base_parts, f"Season {season}")
        return "/".join(base_parts), filename

    prefix = requested_parts[:-1]
    if source_season_index is not None:
        if requested_season_index is not None:
            prefix = requested_parts[:requested_season_index]
        season_folder = f"Season {season}" if season is not None else source_parts[source_season_index]
        output_parts = (*prefix, season_folder, *source_parts[source_season_index + 1:])
    elif requested_season_index is not None:
        prefix = requested_parts[:requested_season_index]
        season_folder = f"Season {season}" if season is not None else requested_parts[requested_season_index]
        output_parts = (*prefix, season_folder, *source_parts)
    elif season is not None:
        output_parts = (*prefix, f"Season {season}", source_parts[-1])
    else:
        relative_parts = source_parts
        if prefix and relative_parts and relative_parts[0].casefold() == prefix[-1].casefold():
            relative_parts = relative_parts[1:]
        output_parts = (*prefix, *(relative_parts or source_parts[-1:]))
    return "/".join(output_parts[:-1]), output_parts[-1]


def _friendly_net_error(e: Exception) -> str:
    """把网络异常的原始文本压成一句用户能看懂的话。

    requests 抛出的文本形如
      HTTPSConnectionPool(host='file1.assrt.net', port=443): Max retries exceeded
      with url: /onthefly/... (Caused by SSLError(SSLEOFError(8, '[SSL: ...')))
    它会被原样塞进通知和接口响应，用户看到只会一头雾水。真实原因仍然由调用方
    写进日志，这里只负责给用户一句结论。
    """
    if isinstance(e, requests.HTTPError) and e.response is not None and e.response.status_code in (404, 410):
        return "字幕服务器上的下载链接已失效"
    reason: Any = e
    # requests 把底层原因挂在 __cause__ 上，逐层剥到最内层才能认出真实类型
    for _ in range(5):
        inner = getattr(reason, "__cause__", None)
        if inner is None:
            break
        reason = inner
    if isinstance(reason, ssl.SSLError):
        return "与字幕服务器建立安全连接时被中断，请稍后重试"
    if isinstance(reason, (requests.ConnectTimeout, requests.ReadTimeout, TimeoutError)):
        return "连接字幕服务器超时，请稍后重试"
    if isinstance(reason, requests.ConnectionError):
        return "无法连接到字幕服务器，请检查网络后重试"
    return "请求字幕服务器失败，请稍后重试"


def _resolve_download_path(relative_path: str) -> str:
    """将配置中的相对路径（如 /downloads）解析为本机路径：拼上 download_root_path 或 root_path。"""
    if not relative_path or not str(relative_path).strip():
        return relative_path or ""
    paths_cfg = config.get("paths", {}) or {}
    root = paths_cfg.get("download_root_path") or paths_cfg.get("root_path") or ""
    if not root:
        return os.path.abspath(os.path.expanduser(str(relative_path)))
    normalized = str(relative_path).replace("\\", "/").strip()
    if normalized.startswith("/"):
        rel = normalized.lstrip("/")
        if not rel:
            return os.path.normpath(root)
        return os.path.normpath(os.path.join(root, *rel.split("/")))
    return os.path.abspath(os.path.expanduser(relative_path))


def _choose_subtitle_download_relative_by_target(target_path: Optional[str]) -> str:
    """
    根据归档目标路径推断字幕临时下载目录的相对路径：
    - 若目标等于 movie_target_path，则用 movie_download_path
    - 若目标等于 tv_target_path，则用 tv_download_path
    - 若目标等于 anime_target_path，则用 anime_download_path
    - 否则统一用 default_download_path
    """
    paths_cfg = config.get("paths", {}) or {}
    default_rel = paths_cfg.get("default_download_path") or "/temp"
    target_norm = (target_path or "").strip().replace("\\", "/")
    if not target_norm:
        return default_rel

    movie_target = (paths_cfg.get("movie_target_path") or "").replace("\\", "/")
    tv_target = (paths_cfg.get("tv_target_path") or "").replace("\\", "/")
    anime_target = (paths_cfg.get("anime_target_path") or "").replace("\\", "/")

    if movie_target and target_norm == movie_target:
        return paths_cfg.get("movie_download_path") or default_rel
    if tv_target and target_norm == tv_target:
        return paths_cfg.get("tv_download_path") or default_rel
    if anime_target and target_norm == anime_target:
        return paths_cfg.get("anime_download_path") or default_rel
    return default_rel


def _get_subtitle_download_dir_for_target(target_path: Optional[str]) -> str:
    """根据目标路径选择字幕临时下载目录，并拼上 download_root_path / root_path。"""
    rel = _choose_subtitle_download_relative_by_target(target_path)
    dir_path = _resolve_download_path(rel)
    try:
        os.makedirs(dir_path, exist_ok=True)
    except OSError as e:
        logger.warning("创建字幕下载目录失败 %s: %s", dir_path, e)
    return dir_path


def _get_subtitle_download_dir() -> str:
    """
    兼容旧逻辑的兜底：不区分类型时的字幕临时下载目录。
    优先 paths.subtitle_download_path，其次 paths.default_download_path，最后 /temp。
    """
    paths_cfg = config.get("paths", {}) or {}
    raw = paths_cfg.get("subtitle_download_path") or paths_cfg.get("default_download_path") or "/temp"
    return _resolve_download_path(raw)

# ASSRT 错误码与说明（文档）
ASSRT_ERROR_MESSAGES = {
    1: "用户不存在",
    101: "搜索关键词长度必须大于3",
    20000: "请求缺少参数",
    20001: "Token不存在或无效",
    20400: "API终结点不存在",
    20900: "字幕不存在",
    30000: "服务器异常",
    30001: "数据库不可用",
    30002: "搜索引擎不可用",
    30300: "API暂时不可用",
    30900: "请求配额超限",
}


def _raise_if_error(resp: Dict[str, Any]) -> None:
    status = resp.get("status", 0)
    if status == 0:
        return
    msg = ASSRT_ERROR_MESSAGES.get(status) or resp.get("errmsg", f"ASSRT 错误 {status}")
    if 20000 <= status < 30000:
        raise BusinessException(code=ErrorCode.PARAMS_ERROR.code, message=msg)
    if status >= 30000:
        raise BusinessException(code=ErrorCode.SYSTEM_ERROR.code, message=msg)
    raise BusinessException(code=ErrorCode.PARAMS_ERROR.code, message=msg)


def _parse_lang(raw: Any) -> Optional[AssrtLang]:
    if not raw or not isinstance(raw, dict):
        return None
    langlist = raw.get("langlist")
    if isinstance(langlist, dict):
        langlist = AssrtLangList(**{k: v for k, v in langlist.items() if k in AssrtLangList.model_fields})
    else:
        langlist = None
    return AssrtLang(langlist=langlist, desc=raw.get("desc"))


def _lang_from_m_lang(raw: Dict[str, Any]) -> Optional[AssrtLang]:
    """从旧版 assrt 接口的字段构造语言信息。

    旧版响应里语种信息分散在两处：
      - m_langn: ["langeng", "langchs", ...]  语种键名列表
      - m_extras: {"langeng": "1", "langchs": "1", ...} 各语种开关
      - m_lang:  "英&nbsp;简&nbsp;繁&nbsp;双语"  人类可读描述
    """
    keys = raw.get("m_langn")
    if not isinstance(keys, (list, tuple)):
        keys = []
    extras = raw.get("m_extras") if isinstance(raw.get("m_extras"), dict) else {}
    values: Dict[str, bool] = {}
    for k in keys:
        if not isinstance(k, str):
            continue
        if k in AssrtLangList.model_fields:
            values[k] = True
    # 兜底：m_extras 里直接带 langxxx 开关
    for k in ("langchs", "langcht", "langeng", "langjpn", "langkor", "langdou"):
        if k in extras and k in AssrtLangList.model_fields:
            values.setdefault(k, bool(extras.get(k) not in (None, "", "0", 0, False)))
    if not values:
        return None
    try:
        langlist = AssrtLangList(**values)
    except Exception:
        return None
    desc = raw.get("m_lang")
    return AssrtLang(langlist=langlist, desc=str(desc) if desc else None)


def _normalize_sub_raw(raw: Dict[str, Any]) -> Dict[str, Any]:
    """兼容旧版 assrt 接口字段名。

    官方当前接口返回 id / native_name / upload_time / subtype 等字段，但部分
    镜像（如 api.makedie.me）仍返回旧版字段：fileid / m_title_bot / uploadtime /
    m_subtype / m_langn。这里统一映射为新版字段名，避免解析出 0 条结果。
    """
    if not isinstance(raw, dict):
        return raw
    if raw.get("id") or not raw.get("fileid"):
        return raw
    out = dict(raw)
    # id <- fileid（可能是字符串或数字）
    try:
        out["id"] = int(str(raw.get("fileid")).strip())
    except (TypeError, ValueError):
        return raw
    out.setdefault("native_name", raw.get("m_title_bot") or raw.get("m_title"))
    out.setdefault("upload_time", raw.get("uploadtime"))
    # subtype: 旧版 subtype 是数字代号，m_subtype 才是可读名（如 Subrip(srt)）
    out["subtype"] = raw.get("m_subtype") or raw.get("subtype")
    # 语种：旧版用 m_langn/m_extras，新版是嵌套 lang.langlist
    if not isinstance(out.get("lang"), dict):
        lang = _lang_from_m_lang(raw)
        if lang is not None:
            out["lang"] = lang.model_dump()
    if "vote_score" not in out:
        try:
            out["vote_score"] = int(float(raw.get("score") or 0))
        except (TypeError, ValueError):
            out["vote_score"] = 0
    return out


# ASSRT 文件服务器：国内网络下 HTTP(80) 会在握手阶段被 RST，
# 同一主机改用 HTTPS(443) 却能通（但仍有较大概率被重置，需要重试）。
_SUBTITLE_DOWNLOAD_RETRY = 25


def _subtitle_url_candidates(url: str) -> List[str]:
    """生成字幕下载的候选 URL：强制 https，并重复多次以便重试。

    ASSRT API 返回的下载链接形如 http://file1.assrt.net/...，
    直接请求会 ConnectionResetError；改成 https 后可正常下载。
    """
    if not url:
        return []
    u = url.strip()
    if u.startswith("http://"):
        u = "https://" + u[len("http://"):]
    return [u] * _SUBTITLE_DOWNLOAD_RETRY


def _download_subtitle_url(url: str, destination: Path, sub_id: int) -> None:
    urls = _subtitle_url_candidates(url)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        partial = Path(temporary) / "download"
        for attempt, candidate in enumerate(urls, 1):
            try:
                with closing(requests.get(candidate, timeout=30, stream=True)) as response:
                    response.raise_for_status()
                    with partial.open("wb") as output:
                        for chunk in response.iter_content(chunk_size=8192):
                            if chunk:
                                output.write(chunk)
                partial.replace(destination)
                return
            except requests.RequestException as exc:
                status = exc.response.status_code if exc.response is not None else None
                logger.debug("字幕下载尝试失败 sub_id=%s attempt=%s error=%s", sub_id, attempt, exception_summary(exc))
                if status in (404, 410) or attempt == len(urls):
                    raise


def _download_file_from_release(detail: AssrtSubDetail, archive_url: str, filename: str, destination: Path) -> None:
    # 只从整包取出已勾选的文件。遇到同名文件时优先匹配完整路径。
    expected = PurePosixPath(filename.replace("\\", "/"))
    with TemporaryDirectory(dir=destination.parent) as temporary:
        archive = Path(temporary) / "release"
        _download_subtitle_url(archive_url, archive, detail.id)
        unpacked = Path(temporary) / "subtitles"
        try:
            entries = extract_subtitle_files(str(archive), str(unpacked))
        except ArchiveExtractionError:
            release_name = PurePosixPath((detail.filename or "").replace("\\", "/"))
            if release_name.name.casefold() == expected.name.casefold() and release_name.suffix.lower() in SUBTITLE_EXTENSIONS:
                archive.replace(destination)
                return
            raise

        paths = [PurePosixPath(entry.relative_path) for entry in entries]
        matches = [path for path in paths if path.as_posix().casefold() == expected.as_posix().casefold()]
        if not matches and len(expected.parts) == 1:
            matches = [path for path in paths if path.name.casefold() == expected.name.casefold()]
        if len(matches) != 1:
            raise ArchiveExtractionError("整包内找不到唯一匹配的所选字幕文件")
        (unpacked / Path(*matches[0].parts)).replace(destination)


def _has_sub_id(raw: Any) -> bool:
    """判断一条字幕记录是否带有可用 ID（兼容旧版 fileid 字段）。"""
    if not isinstance(raw, dict):
        return False
    if raw.get("id"):
        return True
    fid = raw.get("fileid")
    if fid is None or fid == "":
        return False
    try:
        int(str(fid).strip())
        return True
    except (TypeError, ValueError):
        return False


def _sub_item_from_raw(raw: Dict[str, Any]) -> AssrtSubItem:
    raw = _normalize_sub_raw(raw)
    lang = _parse_lang(raw.get("lang"))
    return AssrtSubItem(
        id=raw.get("id", 0),
        native_name=raw.get("native_name"),
        revision=raw.get("revision", 0),
        subtype=raw.get("subtype"),
        upload_time=raw.get("upload_time"),
        vote_score=raw.get("vote_score", 0),
        release_site=raw.get("release_site"),
        videoname=raw.get("videoname"),
        lang=lang,
    )


def _sub_detail_from_raw(raw: Dict[str, Any]) -> AssrtSubDetail:
    item = _sub_item_from_raw(raw)
    filelist = raw.get("filelist")
    if isinstance(filelist, list):
        filelist = [
            AssrtFileListItem(url=f.get("url"), f=f.get("f"), s=f.get("s"))
            for f in filelist
            if isinstance(f, dict)
        ]
    else:
        filelist = None
    producer = raw.get("producer")
    if isinstance(producer, dict):
        producer = AssrtProducer(
            uploader=producer.get("uploader"),
            verifier=producer.get("verifier"),
            producer=producer.get("producer"),
            source=producer.get("source"),
        )
    else:
        producer = None
    return AssrtSubDetail(
        **item.model_dump(),
        filename=raw.get("filename"),
        size=raw.get("size"),
        url=raw.get("url"),
        view_count=raw.get("view_count"),
        down_count=raw.get("down_count"),
        title=raw.get("title"),
        filelist=filelist,
        producer=producer,
    )


class AssrtService:
    """ASSRT API 服务"""

    def __init__(self):
        self.reload_config()

    def reload_config(self) -> None:
        """从当前运行时配置刷新 token/base_url。"""
        self._token = (config.get("subtitle.assrt.token") or "").strip()
        base = (config.get("subtitle.assrt.base_url") or "https://api.assrt.net").strip()
        self._base_url = base.rstrip("/") if base else "https://api.assrt.net"

    def is_available(self) -> bool:
        return bool(self._token and len(self._token) >= 32)

    def _request(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if not self.is_available():
            raise BusinessException(code=ErrorCode.SYSTEM_ERROR.code, message="字幕服务 ASSRT 未配置或未启用")
        url = f"{self._base_url}/v1{path}"
        req_params = {"token": self._token}
        if params:
            req_params.update(params)
        try:
            r = requests.get(url, params=req_params, timeout=15)
            r.raise_for_status()
            data = r.json()
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else 0
            logger.warning("ASSRT 请求失败 endpoint=%s error=%s", path, exception_summary(e))
            if code == 509:
                raise BusinessException(
                    code=ErrorCode.SYSTEM_ERROR.code,
                    message="ASSRT 返回 509：接口限流或配额用尽，请稍后再试或检查ASSRT配额",
                )
            if code == 429:
                raise BusinessException(
                    code=ErrorCode.SYSTEM_ERROR.code,
                    message="ASSRT 请求过于频繁(429)，请稍后再试",
                )
            raise BusinessException(
                code=ErrorCode.SYSTEM_ERROR.code,
                message=f"请求字幕服务失败（HTTP {code}），请稍后重试",
            )
        except requests.RequestException as e:
            logger.warning("ASSRT 请求失败 endpoint=%s error=%s", path, exception_summary(e))
            raise BusinessException(
                code=ErrorCode.SYSTEM_ERROR.code, message=_friendly_net_error(e)
            )
        if not isinstance(data, dict):
            logger.warning("ASSRT 响应格式异常 endpoint=%s type=%s", path, type(data).__name__)
            raise BusinessException(code=ErrorCode.SYSTEM_ERROR.code, message="字幕服务返回格式异常")
        status = data.get("status")
        if isinstance(status, int) and (status == 20001 or status >= 30000):
            logger.warning("ASSRT 返回业务错误 endpoint=%s status=%s", path, status)
        _raise_if_error(data)
        return data

    def search_subs(
        self,
        q: str,
        pos: int = 0,
        cnt: int = 15,
        is_file: bool = False,
        no_muxer: bool = False,
    ) -> Tuple[List[AssrtSubItem], int]:
        """搜索字幕。返回 (列表, 总数)。"""
        q = (q or "").strip()
        if len(q) < 3:
            raise BusinessException(code=ErrorCode.PARAMS_ERROR.code, message="搜索关键词长度必须大于3")
        cnt = max(1, min(15, cnt))
        params: Dict[str, Any] = {"q": q, "pos": pos, "cnt": cnt}
        if is_file:
            params["is_file"] = 1
        if no_muxer:
            params["no_muxer"] = 1
        data = self._request("/sub/search", params)
        sub = data.get("sub") or {}
        subs = sub.get("subs") or []
        items = [_sub_item_from_raw(s) for s in subs if _has_sub_id(s)]
        total = len(items)
        return items, total

    def get_sub_detail(self, sub_id: int) -> AssrtSubDetail:
        """获取字幕详情（含下载链接）。"""
        if not (0 < sub_id < 10**7):
            raise BusinessException(code=ErrorCode.PARAMS_ERROR.code, message="字幕 ID 无效")
        data = self._request("/sub/detail", {"id": sub_id})
        sub = data.get("sub") or {}
        subs = sub.get("subs") or []
        if not subs or not isinstance(subs[0], dict):
            raise BusinessException(code=ErrorCode.NOT_FOUND_ERROR.code, message="字幕不存在")
        return _sub_detail_from_raw(subs[0])

    def get_similar_subs(self, sub_id: int) -> List[AssrtSubItem]:
        """获取与某字幕类似的其他字幕（最多 5 条）。"""
        if not (0 < sub_id < 10**7):
            raise BusinessException(code=ErrorCode.PARAMS_ERROR.code, message="字幕 ID 无效")
        data = self._request("/sub/similar", {"id": sub_id})
        sub = data.get("sub") or {}
        subs = sub.get("subs") or []
        return [_sub_item_from_raw(s) for s in subs if _has_sub_id(s)]

    def get_quota(self) -> int:
        """获取当前 API 配额（次/分钟）。"""
        data = self._request("/user/quota")
        user = data.get("user") or {}
        return int(user.get("quota", 0))

    def _download_sub_to_path(
        self,
        detail: AssrtSubDetail,
        sub_id: int,
        file_index: Optional[int] = None,
        download_dir: Optional[str] = None,
    ) -> Tuple[str, str]:
        """HTTP 下载字幕到临时目录，返回 (绝对路径, 文件名)。"""
        if not download_dir:
            download_dir = _get_subtitle_download_dir()
        # 调用方显式传 download_path 时走的是 _resolve_download_path，不经过
        # _get_subtitle_download_dir_for_target，目录不会被创建，open() 会直接
        # FileNotFoundError（用户看到「保存失败: [Errno 2] No such file or directory」）。
        # 这里统一兜底创建；失败只记日志，让后面的报错保留真实原因。
        try:
            os.makedirs(download_dir, exist_ok=True)
        except OSError as e:
            logger.warning("创建字幕下载目录失败 %s: %s", download_dir, e)
        release_url = (detail.url or "").strip()
        selected_name = None
        if file_index is not None and detail.filelist:
            idx = int(file_index)
            if idx < 0 or idx >= len(detail.filelist):
                raise BusinessException(code=ErrorCode.PARAMS_ERROR.code, message="文件索引超出范围")
            entry = detail.filelist[idx]
            file_url = (entry.url or "").strip()
            selected_name = entry.f
            filename = selected_name or f"sub_{sub_id}_{idx}.srt"
        else:
            file_url = release_url
            filename = detail.filename or f"sub_{sub_id}.rar"

        fallback_name = selected_name if release_url and file_url != release_url else None
        if not file_url and not fallback_name:
            raise BusinessException(code=ErrorCode.OPERATION_ERROR.code, message="无下载链接")

        basename = PurePosixPath(filename.replace("\\", "/")).name or f"sub_{sub_id}"
        safe = re.sub(r"[^\w\-. ]", "_", basename).strip() or f"sub_{sub_id}"
        filename = safe[:200] if len(safe) > 200 else safe
        saved_path = Path(download_dir).absolute() / filename
        try:
            if file_url:
                try:
                    _download_subtitle_url(file_url, saved_path, sub_id)
                    return str(saved_path), filename
                except requests.HTTPError as exc:
                    status = exc.response.status_code if exc.response is not None else None
                    if not fallback_name or status not in (404, 410):
                        raise
            if fallback_name:
                _download_file_from_release(detail, release_url, fallback_name, saved_path)
            return str(saved_path), filename
        except requests.RequestException as exc:
            logger.warning("字幕下载失败 sub_id=%s file_index=%s error=%s", sub_id, file_index, exception_summary(exc))
            raise BusinessException(code=ErrorCode.SYSTEM_ERROR.code, message=_friendly_net_error(exc)) from exc
        except ArchiveExtractionError as exc:
            raise BusinessException(code=ErrorCode.OPERATION_ERROR.code, message=str(exc)) from exc
        except OSError as exc:
            logger.warning("字幕写入失败 %s: %s", saved_path, exc)
            raise BusinessException(code=ErrorCode.SYSTEM_ERROR.code, message=f"保存失败: {exc}") from exc

    def _create_subtitle_download_task_with_detail(
        self,
        detail: AssrtSubDetail,
        sub_id: int,
        file_index: Optional[int],
        target_path: Optional[str],
        file_rename: Optional[str],
        download_path: Optional[str] = None,
    ) -> Tuple[int, str, str, str]:
        """
        使用已拿到的 detail（含下载链接）直接 HTTP 下载并写入任务表，不再请求 ASSRT 详情接口。
        返回 (task_id, task_name, source_path, target_path)。
        """
        final_target = (target_path or "").strip().replace("\\", "/")
        # 优先使用前端传入的下载目录；未传则按目标路径推断（电影/剧集/番剧/默认）
        if download_path:
            download_root = _resolve_download_path(download_path)
        else:
            download_root = _get_subtitle_download_dir_for_target(final_target)
        download_dir = os.path.join(download_root, f"subtitle_{uuid.uuid4().hex[:12]}")
        os.makedirs(download_dir, exist_ok=True)
        saved_path, filename = self._download_sub_to_path(detail, sub_id, file_index, download_dir=download_dir)
        source_dir = os.path.dirname(saved_path)
        task_name = (detail.native_name or f"字幕 {sub_id}").strip()
        if len(task_name) > 200:
            task_name = task_name[:200]
        file_tasks: list[dict[str, str]] = []
        if file_index is None:
            extracted_dir = os.path.join(download_dir, f"archive_{sub_id}_{uuid.uuid4().hex[:12]}")
            try:
                extracted_files = extract_subtitle_files(saved_path, extracted_dir)
            except ArchiveExtractionError as exc:
                if Path(filename).suffix.lower() not in SUBTITLE_EXTENSIONS:
                    raise BusinessException(
                        code=ErrorCode.OPERATION_ERROR.code,
                        message=str(exc),
                    ) from exc
                extracted_files = []

            if extracted_files:
                source_prefix = os.path.relpath(extracted_dir, download_dir).replace("\\", "/")
                for extracted in extracted_files:
                    dest_dir_relative, dest_filename = _seasoned_destination(
                        file_rename, extracted.relative_path, extracted
                    )
                    file_tasks.append({
                        "sourcePath": f"{source_prefix}/{extracted.relative_path}",
                        "targetPath": dest_dir_relative,
                        "file_rename": dest_filename,
                    })
                os.remove(saved_path)
            else:
                dest_dir_relative, dest_filename = _seasoned_destination(file_rename, filename)
                file_tasks.append({
                    "sourcePath": filename,
                    "targetPath": dest_dir_relative,
                    "file_rename": dest_filename,
                })
        else:
            dest_dir_relative, dest_filename = _seasoned_destination(file_rename, filename)
            file_tasks.append({
                "sourcePath": filename,
                "targetPath": dest_dir_relative,
                "file_rename": dest_filename,
            })
        if not final_target:
            final_target = (config.get("paths.default_target_path") or "").replace("\\", "/")
        conn = db.get_conn()
        try:
            task_id = db.insert_download_task(
                taskName=task_name,
                taskInfo=f"ASSRT字幕 #{sub_id}",
                sourceUrl=f"subtitle:{sub_id}",
                sourcePath=download_dir,
                targetPath=final_target,
                taskStatus="moving",
                commit=False,
            )
            for file_task in file_tasks:
                db.insert_file_task(
                    downloadTaskId=task_id,
                    sourcePath=file_task["sourcePath"],
                    targetPath=file_task["targetPath"],
                    file_rename=file_task["file_rename"],
                    file_status="pending",
                    commit=False,
                )
            conn.commit()
            db.insert_notification(
                title="字幕任务已添加",
                content=f"字幕「{task_name}」共 {len(file_tasks)} 个文件已加入任务队列，将由监控移动至目标路径",
                type=NotificationType.SUCCESS.value,
            )
            return task_id, task_name, source_dir, final_target
        except Exception as e:
            conn.rollback()
            logger.error("字幕任务写入失败: %s", e)
            raise BusinessException(
                code=ErrorCode.OPERATION_ERROR.code,
                message=f"添加字幕任务失败: {e}",
            )

    def create_subtitle_download_task(
        self,
        sub_id: int,
        file_index: Optional[int] = None,
        target_path: Optional[str] = None,
        file_rename: Optional[str] = None,
        download_path: Optional[str] = None,
    ) -> Tuple[int, str, str, str]:
        """
        字幕为 HTTP 直链，qB 不支持；由本程序下载后写入任务表，由 task_monitor 移动/重命名。
        返回 (task_id, task_name, source_path, target_path)。
        """
        detail = self.get_sub_detail(sub_id)
        return self._create_subtitle_download_task_with_detail(
            detail, sub_id, file_index, target_path, file_rename, download_path
        )

    def create_subtitle_download_task_placeholder(
        self,
        sub_id: int,
        target_path: Optional[str],
        download_path: Optional[str],
        items: List[Tuple[Optional[int], Optional[str]]],
    ) -> int:
        """
        仅创建一条 download_task 与多条 file_task（sourcePath 为空），不请求 ASSRT、不下载。
        任务立即出现在列表；后台再下载并回填 sourcePath、将状态改为 moving。
        返回 task_id。
        """
        if not items:
            raise BusinessException(code=ErrorCode.PARAMS_ERROR.code, message="至少选择一个文件")
        task_name = f"字幕 {sub_id}"
        final_target = (target_path or "").strip().replace("\\", "/")
        if not final_target:
            final_target = (config.get("paths.default_target_path") or "").replace("\\", "/")
        # 优先使用前端传入的下载目录；未传则按目标路径推断
        if download_path:
            download_dir = _resolve_download_path(download_path)
        else:
            download_dir = _get_subtitle_download_dir_for_target(final_target)
        conn = db.get_conn()
        try:
            task_id = db.insert_download_task(
                taskName=task_name,
                taskInfo=f"ASSRT字幕 #{sub_id}",
                sourceUrl=f"subtitle:{sub_id}",
                sourcePath=download_dir,
                targetPath=final_target,
                taskStatus="pending_download",
                commit=False,
            )
            for _file_index, file_rename in items:
                dest_full = (file_rename or "").strip().replace("\\", "/") or "sub.srt"
                dest_dir_relative = os.path.dirname(dest_full)
                if dest_dir_relative and dest_dir_relative != ".":
                    dest_filename = os.path.basename(dest_full) or "sub.srt"
                else:
                    dest_dir_relative = ""
                    dest_filename = os.path.basename(dest_full) or "sub.srt"
                db.insert_file_task(
                    downloadTaskId=task_id,
                    sourcePath="",
                    targetPath=dest_dir_relative,
                    file_rename=dest_filename,
                    file_status="pending",
                    commit=False,
                )
            conn.commit()
            return task_id
        except Exception as e:
            conn.rollback()
            logger.error("字幕占位任务写入失败: %s", e)
            raise BusinessException(
                code=ErrorCode.OPERATION_ERROR.code,
                message=f"添加字幕任务失败: {e}",
            )

    def fill_subtitle_downloads_and_start_moving(
        self,
        task_id: int,
        sub_id: int,
        items: List[Tuple[Optional[int], Optional[str]]],
    ) -> None:
        """
        后台下载字幕，展开被选中的整包，并回填最终归档文件列表。
        """
        if not items:
            return
        detail = self.get_sub_detail(sub_id)
        task_name = (detail.native_name or f"字幕 {sub_id}").strip()
        if len(task_name) > 200:
            task_name = task_name[:200]

        # 每个任务使用独立工作目录，避免同名字幕包相互覆盖。
        conn = db.get_conn()
        cur = conn.cursor()
        cur.execute("SELECT sourcePath FROM download_task WHERE id = ?", (task_id,))
        row = cur.fetchone()
        download_dir = None
        if row:
            # sqlite3.Row 支持按下标或列名访问
            download_dir = row["sourcePath"] if isinstance(row, dict) or hasattr(row, "keys") else row[0]
        if not download_dir:
            download_dir = _get_subtitle_download_dir()

        task_download_dir = os.path.join(download_dir, f"subtitle_{task_id}")
        os.makedirs(task_download_dir, exist_ok=True)
        db.update_download_task_source_path(task_id, task_download_dir)

        final_file_tasks: list[dict[str, str]] = []
        ok_count = 0
        fail_count = 0
        last_err_msg = ""
        for index, (file_index, file_rename) in enumerate(items):
            filename = ""
            try:
                # 不同季的直链字幕可能同名，所以每个下载项也需要独立目录。
                item_dir = os.path.join(task_download_dir, str(index))
                saved_path, filename = self._download_sub_to_path(
                    detail, sub_id, file_index, download_dir=item_dir
                )
                source_path = f"{index}/{filename}"
                if file_index is None:
                    extracted_dir = os.path.join(task_download_dir, f"archive_{index}")
                    try:
                        extracted_files = extract_subtitle_files(saved_path, extracted_dir)
                    except ArchiveExtractionError:
                        if Path(filename).suffix.lower() not in SUBTITLE_EXTENSIONS:
                            raise
                        extracted_files = []

                    if extracted_files:
                        for extracted in extracted_files:
                            target_dir, target_name = _seasoned_destination(
                                file_rename, extracted.relative_path, extracted
                            )
                            final_file_tasks.append({
                                "sourcePath": f"archive_{index}/{extracted.relative_path}",
                                "targetPath": target_dir,
                                "file_rename": target_name,
                                "file_status": "pending",
                            })
                        ok_count += len(extracted_files)
                        os.remove(saved_path)
                    else:
                        target_dir, target_name = _seasoned_destination(file_rename, filename)
                        final_file_tasks.append({
                            "sourcePath": source_path,
                            "targetPath": target_dir,
                            "file_rename": target_name,
                            "file_status": "pending",
                        })
                        ok_count += 1
                else:
                    target_dir, target_name = _seasoned_destination(file_rename, filename)
                    final_file_tasks.append({
                        "sourcePath": source_path,
                        "targetPath": target_dir,
                        "file_rename": target_name,
                        "file_status": "pending",
                    })
                    ok_count += 1
            except Exception as e:
                fail_count += 1
                err_msg = getattr(e, "message", None) or str(e)
                last_err_msg = err_msg
                if isinstance(e, (BusinessException, ArchiveExtractionError)):
                    logger.warning("字幕文件处理失败 task_id=%s item_index=%s error=%s", task_id, index, err_msg)
                else:
                    logger.exception("字幕文件下载或解包失败 task_id=%s item_index=%s", task_id, index)
                final_file_tasks.append({
                    "sourcePath": "",
                    "targetPath": "",
                    "file_rename": file_rename or filename or "",
                    "file_status": "failed",
                    "errorMessage": err_msg,
                })
                db.insert_notification(
                    title="字幕下载失败",
                    content=f"字幕「{task_name}」第 {index + 1} 个文件处理失败: {err_msg}",
                    type=NotificationType.ERROR.value,
                )
        db.replace_file_tasks(task_id, final_file_tasks)
        if ok_count == 0:
            db.update_download_task_name_and_status(task_id, task_name, "error", task_info=task_name)
            logger.error("字幕下载任务失败 task_id=%s sub_id=%s failed=%s", task_id, sub_id, fail_count or len(items))
            db.insert_notification(
                title="字幕任务失败",
                content=(
                    f"字幕「{task_name}」全部 {fail_count or len(items)} 个文件下载失败，任务已终止"
                    + (f"：{last_err_msg}" if last_err_msg else "")
                ),
                type=NotificationType.ERROR.value,
            )
            return
        db.update_download_task_name_and_status(task_id, task_name, "moving", task_info=task_name)
        logger.info("字幕下载阶段结束 task_id=%s sub_id=%s status=moving downloaded=%s failed=%s",
                    task_id, sub_id, ok_count, fail_count)
        if fail_count:
            db.insert_notification(
                title="字幕任务部分失败",
                content=(
                    f"字幕「{task_name}」成功 {ok_count} 个、失败 {fail_count} 个；"
                    f"成功文件将继续移动至目标路径"
                ),
                type=NotificationType.WARNING.value,
            )
        else:
            db.insert_notification(
                title="字幕任务已添加",
                content=f"字幕「{task_name}」共 {len(items)} 个文件已下载并加入队列，将由监控移动至目标路径",
                type=NotificationType.SUCCESS.value,
            )

    def create_subtitle_download_tasks_batch(
        self,
        sub_id: int,
        target_path: Optional[str],
        items: List[Tuple[Optional[int], Optional[str]]],
    ) -> List[Tuple[int, str, str, str]]:
        """
        批量创建字幕下载任务：只请求一次 ASSRT 详情，只创建一条 download_task，下多份文件为多条 file_task。
        （若需「先占位再后台下载」请用 create_subtitle_download_task_placeholder + fill_subtitle_downloads_and_start_moving）
        """
        if not items:
            return []
        detail = self.get_sub_detail(sub_id)
        task_name = (detail.native_name or f"字幕 {sub_id}").strip()
        if len(task_name) > 200:
            task_name = task_name[:200]
        final_target = (target_path or "").strip().replace("\\", "/")
        if not final_target:
            final_target = (config.get("paths.default_target_path") or "").replace("\\", "/")
        download_dir = _get_subtitle_download_dir_for_target(final_target)
        conn = db.get_conn()
        try:
            task_id = db.insert_download_task(
                taskName=task_name,
                taskInfo=f"ASSRT字幕 #{sub_id}",
                sourceUrl=f"subtitle:{sub_id}",
                sourcePath=download_dir,
                targetPath=final_target,
                taskStatus="moving",
                commit=False,
            )
            for file_index, file_rename in items:
                saved_path, filename = self._download_sub_to_path(detail, sub_id, file_index)
                dest_full = ((file_rename or filename) or "").strip() or filename
                dest_full = dest_full.replace("\\", "/")
                dest_dir_relative = os.path.dirname(dest_full)
                if dest_dir_relative and dest_dir_relative != ".":
                    dest_filename = os.path.basename(dest_full) or filename
                else:
                    dest_dir_relative = ""
                    dest_filename = os.path.basename(dest_full) or filename
                db.insert_file_task(
                    downloadTaskId=task_id,
                    sourcePath=filename,
                    targetPath=dest_dir_relative,
                    file_rename=dest_filename,
                    file_status="pending",
                    commit=False,
                )
            conn.commit()
            db.insert_notification(
                title="字幕任务已添加",
                content=f"字幕「{task_name}」共 {len(items)} 个文件已加入任务队列，将由监控移动至目标路径",
                type=NotificationType.SUCCESS.value,
            )
            return [(task_id, task_name, download_dir, final_target)]
        except Exception as e:
            conn.rollback()
            logger.error("字幕批量任务写入失败: %s", e)
            raise BusinessException(
                code=ErrorCode.OPERATION_ERROR.code,
                message=f"添加字幕任务失败: {e}",
            )


assrt_service = AssrtService()
