from io import BytesIO
from unittest.mock import MagicMock, Mock

import pytest
import requests
from PIL import Image

from app.services import bangumi_poster

COVER_PATH = "ab/cd/321_cover.png"
POSTER_URL = "/api/v1/bangumi/poster"


@pytest.fixture
def upstream(monkeypatch):
    bangumi_poster.get_bangumi_poster.cache_clear()
    response = MagicMock(status_code=200)
    response.__enter__.return_value = response
    request = Mock(return_value=response)
    monkeypatch.setattr(bangumi_poster.requests, "get", request)
    yield request
    bangumi_poster.get_bangumi_poster.cache_clear()


@pytest.mark.parametrize(
    "source_size, width, expected_size",
    [((800, 600), 320, (320, 480)), ((800, 1200), 640, (640, 960)), ((100, 90), 320, (60, 90))],
)
def test_poster_api_serves_cached_webp(client, token, upstream, source_size, width, expected_size):
    with BytesIO() as image_file, Image.new("RGB", source_size, "blue") as source:
        source.save(image_file, format="PNG")
        upstream.return_value.iter_content.return_value = [image_file.getvalue()]
    url = f"{POSTER_URL}/{width}/{COVER_PATH}"

    first = client.get(url, headers={"Authorization": f"Bearer {token}"})
    second = client.get(url, headers={"Authorization": f"Bearer {token}"})

    assert first.status_code == second.status_code == 200
    assert first.headers["Content-Type"] == "image/webp"
    assert first.headers["Cache-Control"] == "private, max-age=604800"
    assert first.content == second.content
    with Image.open(BytesIO(first.content)) as poster:
        assert poster.format == "WEBP"
        assert poster.size == expected_size
    upstream.assert_called_once()
    assert upstream.call_args.args == (f"https://lain.bgm.tv/pic/cover/l/{COVER_PATH}",)
    assert upstream.call_args.kwargs["allow_redirects"] is False


@pytest.mark.parametrize("path", [f"100/{COVER_PATH}", "320/invalid-cover.png"])
def test_poster_api_validates_parameters_before_request(client, token, upstream, path):
    response = client.get(f"{POSTER_URL}/{path}", headers={"Authorization": f"Bearer {token}"})

    assert response.json()["code"] == 40000
    upstream.assert_not_called()


def test_poster_api_returns_502_on_upstream_timeout(client, token, upstream):
    upstream.side_effect = requests.Timeout

    response = client.get(f"{POSTER_URL}/320/{COVER_PATH}", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 502
    assert response.content == b""


def test_poster_api_rejects_cover_over_download_limit(client, token, upstream, monkeypatch):
    monkeypatch.setattr(bangumi_poster, "_MAX_SOURCE_BYTES", 5)
    upstream.return_value.iter_content.return_value = [b"123", b"456"]
    decode = Mock()
    monkeypatch.setattr(bangumi_poster.Image, "open", decode)

    response = client.get(f"{POSTER_URL}/320/{COVER_PATH}", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 502
    decode.assert_not_called()
