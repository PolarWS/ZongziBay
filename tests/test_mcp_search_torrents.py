"""MCP search_torrents 回归测试

重点覆盖 Anime Garden 分支：AnimeGardenService.search() 返回的是 dict
（{status, complete, resources, pagination}），早期 MCP 代码按列表切片，
TypeError 被 except 吞掉，导致动漫结果恒为空且无任何报错。
"""
import asyncio
from unittest.mock import patch

import pytest

from app.mcp.server import _format_size, search_torrents


def _anime_payload():
    return {
        "status": "OK",
        "complete": None,
        "resources": [
            {
                "id": 2480279,
                "provider": "dmhy",
                "providerId": "732671",
                "title": "[绿茶字幕组] 赛博朋克：边缘行者 2 [09][WebRip][1080p]",
                "href": "https://example.com/topic/732671",
                "type": "动画",
                "magnet": "magnet:?xt=urn:btih:PIOIWUUQ6SO7N264YOV67KKFXT25YHQB",
                "size": 433166336,
                "createdAt": "2026-12-12T17:02:00.000Z",
                "fetchedAt": "2026-12-12T17:05:00.015Z",
                "publisher": {"id": 4773, "name": "LCFBJ"},
                "fansub": {"id": 678, "name": "绿茶字幕组"},
                "subjectId": 513878,
            }
        ],
        "pagination": {"page": 1, "pageSize": 10, "complete": False},
        "filter": {"search": ["赛博朋克"]},
        "timestamp": None,
    }


class TestSearchTorrentsAnime:
    @patch("app.mcp.server.require_scope")
    @patch("app.mcp.server.anime_garden_service.search", return_value=_anime_payload())
    def test_anime_results_are_returned(self, mock_search, mock_scope):
        out = asyncio.run(search_torrents("赛博朋克", source="anime"))

        assert "赛博朋克：边缘行者 2" in out
        assert "magnet:?xt=urn:btih:PIOIWUUQ6SO7N264YOV67KKFXT25YHQB" in out
        assert "共找到 1 条结果" in out
        mock_search.assert_called_once_with("赛博朋克", 1, 10)

    @patch("app.mcp.server.require_scope")
    @patch("app.mcp.server.anime_garden_service.search", return_value=_anime_payload())
    def test_size_is_human_readable(self, mock_search, mock_scope):
        """433166336 字节应显示成 MB，而不是裸字节数或 413 GB"""
        out = asyncio.run(search_torrents("赛博朋克", source="anime"))

        assert "413.10 MB" in out
        assert "433166336" not in out

    @patch("app.mcp.server.require_scope")
    @patch("app.mcp.server.anime_garden_service.search", return_value=_anime_payload())
    def test_team_is_shown(self, mock_search, mock_scope):
        out = asyncio.run(search_torrents("赛博朋克", source="anime"))

        assert "字幕组: 绿茶字幕组" in out

    @patch("app.mcp.server.require_scope")
    @patch("app.mcp.server.anime_garden_service.search")
    def test_search_failure_does_not_break_tool(self, mock_search, mock_scope):
        mock_search.side_effect = RuntimeError("upstream down")

        out = asyncio.run(search_torrents("赛博朋克", source="anime"))

        assert out == "未找到相关种子资源。"

    @patch("app.mcp.server.require_scope")
    @patch("app.mcp.server.anime_garden_service.search", return_value={"resources": None})
    def test_empty_resources(self, mock_search, mock_scope):
        out = asyncio.run(search_torrents("空结果", source="anime"))

        assert out == "未找到相关种子资源。"


class TestFormatSize:
    @pytest.mark.parametrize(
        "byte_value, expected",
        [
            (433166336, "413.10 MB"),
            (5153959936, "4.80 GB"),
            (1048576, "1.00 MB"),
            (0, "未知"),
            (None, "未知"),
            ("oops", "oops"),
        ],
    )
    def test_values(self, byte_value, expected):
        assert _format_size(byte_value) == expected
