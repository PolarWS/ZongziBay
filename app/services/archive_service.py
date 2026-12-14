"""Safe extraction of subtitle files from common archive formats."""

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import libarchive


SUBTITLE_EXTENSIONS = {
    ".ass", ".dfxp", ".idx", ".lrc", ".mpl", ".sami", ".scc", ".smi",
    ".srt", ".ssa", ".sub", ".sup", ".ttml", ".vtt",
}

MAX_ARCHIVE_ENTRIES = 10_000
MAX_SUBTITLE_FILE_SIZE = 64 * 1024 * 1024
MAX_SUBTITLE_TOTAL_SIZE = 512 * 1024 * 1024


class ArchiveExtractionError(Exception):
    """An archive could not be read safely or contained no usable subtitles."""


@dataclass(frozen=True)
class ExtractedSubtitle:
    relative_path: str
    size: int


def _safe_member_path(member_name: str) -> PurePosixPath | None:
    normalized = member_name.replace("\\", "/")
    if not normalized or normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        return None

    parts = [part for part in normalized.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." or "\x00" in part for part in parts):
        return None
    return PurePosixPath(*parts)


def extract_subtitle_files(archive_path: str, destination: str) -> list[ExtractedSubtitle]:
    """Extract regular subtitle members while rejecting unsafe paths and oversized output.

    libarchive reads formats supported by the platform libarchive build, including ZIP,
    7z, RAR, TAR and their compressed variants. Only subtitle files are written.
    """
    destination_path = Path(destination).resolve()
    destination_path.mkdir(parents=True, exist_ok=True)
    extracted: list[ExtractedSubtitle] = []
    total_size = 0
    entry_count = 0

    try:
        with libarchive.file_reader(archive_path) as archive:
            for entry in archive:
                entry_count += 1
                if entry_count > MAX_ARCHIVE_ENTRIES:
                    raise ArchiveExtractionError("压缩包文件数量超过上限")
                if not entry.isreg or entry.issym or entry.islnk:
                    continue

                relative_path = _safe_member_path(entry.pathname or "")
                extension = Path(relative_path.name).suffix.lower() if relative_path else ""
                if relative_path is None or extension not in SUBTITLE_EXTENSIONS:
                    continue

                declared_size = max(0, int(entry.size or 0))
                if declared_size > MAX_SUBTITLE_FILE_SIZE:
                    raise ArchiveExtractionError(f"字幕文件过大: {relative_path.name}")
                if total_size + declared_size > MAX_SUBTITLE_TOTAL_SIZE:
                    raise ArchiveExtractionError("压缩包内字幕总大小超过上限")

                target_path = (destination_path / Path(*relative_path.parts)).resolve()
                if destination_path not in target_path.parents:
                    continue
                target_path.parent.mkdir(parents=True, exist_ok=True)

                written = 0
                with target_path.open("wb") as output:
                    for block in entry.get_blocks():
                        written += len(block)
                        if written > MAX_SUBTITLE_FILE_SIZE or total_size + written > MAX_SUBTITLE_TOTAL_SIZE:
                            raise ArchiveExtractionError("解压后的字幕内容超过大小上限")
                        output.write(block)

                total_size += written
                extracted.append(
                    ExtractedSubtitle(relative_path=relative_path.as_posix(), size=written)
                )
    except ArchiveExtractionError:
        shutil.rmtree(destination_path, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(destination_path, ignore_errors=True)
        raise ArchiveExtractionError(
            "无法读取压缩包，格式可能不受支持、文件已损坏或压缩包需要密码"
        ) from exc

    if not extracted:
        shutil.rmtree(destination_path, ignore_errors=True)
        raise ArchiveExtractionError("压缩包内没有可识别的字幕文件")

    return extracted
