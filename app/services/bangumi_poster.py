from functools import lru_cache
from io import BytesIO

import requests
from PIL import Image, ImageOps

from app.services.bangumi_service import _USER_AGENT

POSTER_PATH_PATTERN = r"^[a-f0-9]{2}/[a-f0-9]{2}/[0-9]+_[a-zA-Z0-9]+\.(?:jpe?g|png|webp|gif)$"
_MAX_SOURCE_BYTES = 8 * 1024 * 1024
_MAX_SOURCE_PIXELS = 25_000_000


class BangumiPosterUnavailable(Exception):
    pass


@lru_cache(maxsize=384)
def get_bangumi_poster(path: str, width: int) -> bytes:
    """下载 Bangumi 原图，按推荐页 2:3 的居中裁切生成 WebP。"""
    url = f"https://lain.bgm.tv/pic/cover/l/{path}"
    try:
        with requests.get(
            url,
            headers={"User-Agent": _USER_AGENT},
            timeout=(3, 5),
            stream=True,
            allow_redirects=False,
        ) as response, BytesIO() as original:
            if response.status_code != 200:
                raise BangumiPosterUnavailable(f"Bangumi HTTP {response.status_code}")
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if original.tell() + len(chunk) > _MAX_SOURCE_BYTES:
                    raise BangumiPosterUnavailable("Bangumi cover exceeds the download limit")
                original.write(chunk)

            original.seek(0)
            with Image.open(original, formats=("JPEG", "PNG", "WEBP", "GIF")) as image:
                if image.width * image.height > _MAX_SOURCE_PIXELS:
                    raise BangumiPosterUnavailable("Bangumi cover exceeds the pixel limit")
                ImageOps.exif_transpose(image, in_place=True)
                if image.mode not in ("RGB", "RGBA"):
                    image = image.convert("RGBA" if image.has_transparency_data else "RGB")
                # 裁切后可用宽度也受原图高度限制，避免放大小图。
                output_width = max(1, min(width, image.width, image.height * 2 // 3))
                output_height = min(image.height, output_width * 3 // 2)
                poster = ImageOps.fit(image, (output_width, output_height), Image.Resampling.LANCZOS)
                with BytesIO() as output:
                    poster.save(output, format="WEBP", quality=83)
                    return output.getvalue()
    except (requests.RequestException, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise BangumiPosterUnavailable("Unable to load Bangumi cover") from exc
