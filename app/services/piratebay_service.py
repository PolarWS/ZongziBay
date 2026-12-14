import logging
import re
import urllib.parse
from typing import List

import requests

from app.core.config import config
from app.core.logging_config import exception_summary
from app.schemas.base import BusinessException, ErrorCode
from app.schemas.piratebay import PirateBayTorrent

logger = logging.getLogger(__name__)


class PirateBayService:
    """海盗湾 API 搜索服务"""

    def __init__(self):
        self.base_url = config.get("piratebay.url", "https://apibay.org/q.php")
        self.params_template = config.get("piratebay.params", "q=[q]&cat=200")

    def search(self, query: str) -> List[PirateBayTorrent]:
        """在海盗湾搜索种子"""
        params = {}
        # 解析 params 模板，将 [q] 替换为实际关键词
        if isinstance(self.params_template, str):
            try:
                parsed_items = urllib.parse.parse_qsl(self.params_template)
                for key, value in parsed_items:
                    if "[q]" in value:
                        value = value.replace("[q]", str(query))
                    params[key] = value
            except Exception as e:
                logger.warning("海盗湾搜索参数模板解析失败，使用默认参数 error=%s", exception_summary(e))
                params = {"q": query, "cat": "200"}  # 降级为默认参数
        elif isinstance(self.params_template, dict):
            for k, v in self.params_template.items():
                if isinstance(v, str):
                    v = v.replace("[q]", str(query))
                params[k] = v
        else:
            params = {"q": query, "cat": "200"}

        try:
            logger.debug("开始海盗湾搜索")
            response = requests.get(self.base_url, params=params)
            response.raise_for_status()
            data = response.json()

            # 海盗湾无结果时返回单元素列表 "No results returned"
            if isinstance(data, list) and len(data) == 1 and data[0].get("name") == "No results returned":
                logger.debug("海盗湾搜索完成 results=0")
                return []

            results = []
            skipped = 0
            for item in data:
                try:
                    item_name = self._fix_name(item.get("name", ""), item.get("username", ""))
                    item["name"] = item_name
                    torrent = PirateBayTorrent(**item)
                    # API 不返回 magnet，需根据 info_hash 和 trackers 生成
                    torrent.magnet = self._generate_magnet_link(torrent.info_hash, torrent.name)
                    results.append(torrent)
                except Exception:
                    skipped += 1
                    continue
            if skipped:
                logger.warning("海盗湾搜索跳过无法解析的结果 skipped=%s", skipped)
            logger.debug("海盗湾搜索完成 results=%s", len(results))
            return results
        except requests.RequestException as e:
            logger.warning("海盗湾搜索请求失败 error=%s", exception_summary(e))
            raise

    def _generate_magnet_link(self, info_hash: str, name: str) -> str:
        """生成磁力链接（不含 trackers，trackers 在下载时由 task_service 追加）"""
        return f"magnet:?xt=urn:btih:{info_hash}&dn={urllib.parse.quote(name)}"

    def _fix_name(self, name: str, username: str) -> str:
        """修正种子名称"""
        s = (name or "").strip()
        u = (username or "").strip()
        if not s:
            return s
        # 部分种子名称以 "-" 结尾，需拼接发布者名
        if s.endswith("-") and u and u not in s:
            return s + u
        return s
