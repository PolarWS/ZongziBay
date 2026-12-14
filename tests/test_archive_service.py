from base64 import b64decode
import tarfile
import zipfile
from pathlib import Path
from unittest.mock import Mock

import libarchive
import pytest

from app.core.db import db
from app.schemas.assrt import AssrtFileListItem, AssrtSubDetail
from app.services.archive_service import ArchiveExtractionError, ExtractedSubtitle, extract_subtitle_files
from app.services.assrt_service import AssrtService, _seasoned_destination
from app.services.task_monitor import TaskMonitor


SUBTITLE_MEMBERS = {"Season 1/E01.zh.srt": b"one", "Show.S02E01.zh.srt": b"two"}
# Minimal stored archives containing SUBTITLE_MEMBERS, independently validated with 7-Zip.
RAR_FIXTURES = {
    "rar4": (
        "UmFyIRoHAM+QcwAADQAAAAAAAADmEnQAgDMAAwAAAAMAAAAC8YZsegAAIVgUMBMAIAAAAFNlYXNvbiAxL0UwMS56aC5zcnRv"
        "bmXfjnQAgDIAAwAAAAMAAAACZorKEQAAIVgUMBIAIAAAAFNob3cuUzAyRTAxLnpoLnNydHR3bwSwewAABwA="
    ),
    "rar5": (
        "UmFyIRoHAQDFGjMyAwEAAHbXIJQgAgIDBAMg8YZsegAAE1NlYXNvbiAxL0UwMS56aC5zcnRvbmU11/FxHwICAwQDIGaKyhEA"
        "ABJTaG93LlMwMkUwMS56aC5zcnR0d28Zsjo1AwUAAA=="
    ),
}


def test_extracts_subtitles_from_zip_and_ignores_other_files(tmp_path):
    archive_path = tmp_path / "seasons.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("Show/Season 1/Show.S01E01.zh.srt", "season one")
        archive.writestr("Show/Season 2/Show.S02E01.ass", "season two")
        archive.writestr("Show/Season 2/video.mkv", "video")

    extracted = extract_subtitle_files(str(archive_path), str(tmp_path / "output"))

    assert [item.relative_path for item in extracted] == [
        "Show/Season 1/Show.S01E01.zh.srt",
        "Show/Season 2/Show.S02E01.ass",
    ]
    assert (tmp_path / "output" / "Show" / "Season 1" / "Show.S01E01.zh.srt").read_text() == "season one"
    assert not (tmp_path / "output" / "Show" / "Season 2" / "video.mkv").exists()


def test_extracts_subtitles_from_tar_gz(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    subtitle = source_dir / "S03E02.srt"
    subtitle.write_text("episode", encoding="utf-8")
    archive_path = tmp_path / "subtitles.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        archive.add(subtitle, arcname="Season 3/S03E02.srt")

    extracted = extract_subtitle_files(str(archive_path), str(tmp_path / "output"))

    assert extracted[0].relative_path == "Season 3/S03E02.srt"
    assert (tmp_path / "output" / "Season 3" / "S03E02.srt").read_text(encoding="utf-8") == "episode"


def test_rejects_unsafe_archive_paths(tmp_path):
    archive_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("../outside.srt", "unsafe")

    with pytest.raises(ArchiveExtractionError, match="没有可识别的字幕"):
        extract_subtitle_files(str(archive_path), str(tmp_path / "output"))

    assert not (tmp_path / "outside.srt").exists()


@pytest.mark.parametrize(
    ("requested", "source", "expected"),
    [
        ("Show/archive.rar", "Show.S02E04.zh.srt", ("Show/Season 2", "Show.S02E04.zh.srt")),
        ("Show/archive.zip", "第十一季/episode.srt", ("Show/Season 11", "episode.srt")),
        ("Show/archive.rar", "Season 3/episode.srt", ("Show/Season 3", "episode.srt")),
        ("Show/Season 1/archive.rar", "Season 1/episode.srt", ("Show/Season 1", "episode.srt")),
        ("Show/Show.S01-S04.rar", "01.zh.srt", ("Show", "01.zh.srt")),
        ("Show/archive.rar", "Show/episode.srt", ("Show", "episode.srt")),
    ],
)
def test_seasoned_destination(requested, source, expected):
    actual = _seasoned_destination(requested, source, ExtractedSubtitle(source, 10))

    assert actual == expected


def run_subtitle_task(tmp_path, monkeypatch, detail, items, downloads):
    download_root = tmp_path / "downloads"
    library = tmp_path / "library"
    monkeypatch.setattr("app.services.assrt_service.config.get", lambda *_args: {})
    monkeypatch.setattr("app.services.task_monitor.magnet_service._get_client", lambda: None)
    service = AssrtService()
    monkeypatch.setattr(service, "get_sub_detail", lambda _id: detail)

    def download(url, **_kwargs):
        response = Mock()
        response.iter_content.return_value = [downloads[url]]
        return response

    monkeypatch.setattr("app.services.assrt_service.requests.get", download)
    task_id = service.create_subtitle_download_task_placeholder(
        detail.id, str(library), str(download_root), items
    )
    assert db.get_download_task_by_id(task_id)["taskStatus"] == "pending_download"
    service.fill_subtitle_downloads_and_start_moving(task_id, detail.id, items)
    TaskMonitor()._check_tasks()
    return task_id, library


@pytest.mark.parametrize("archive_format", ["zip", "rar4", "rar5", "7zip", "tar.gz"])
def test_batch_task_archives_multiseason_subtitles(tmp_path, monkeypatch, _test_database, archive_format):
    archive_path = tmp_path / "incoming"
    if archive_format in RAR_FIXTURES:
        archive_path.write_bytes(b64decode(RAR_FIXTURES[archive_format]))
    else:
        format_name, compression = ("pax", "gzip") if archive_format == "tar.gz" else (archive_format, None)
        with libarchive.file_writer(str(archive_path), format_name, compression) as archive:
            for name, content in SUBTITLE_MEMBERS.items():
                archive.add_file_from_memory(name, len(content), content)
            archive.add_file_from_memory("notes.txt", 5, b"notes")

    # The upstream filename may be wrong. The reader chooses the format using the payload.
    detail = AssrtSubDetail(
        id=123,
        native_name="Show",
        filename="show-subtitles.pack",
        url="https://sub.example/show.pack",
    )
    task_id, library = run_subtitle_task(
        tmp_path, monkeypatch, detail, [(None, "Show/show-subtitles.pack")],
        {detail.url: archive_path.read_bytes()},
    )

    assert db.get_download_task_by_id(task_id)["taskStatus"] == "completed"
    assert {ft["file_status"] for ft in db.get_file_tasks(task_id)} == {"completed"}
    assert {p.relative_to(library).as_posix(): p.read_bytes() for p in library.rglob("*") if p.is_file()} == {
        "Show/Season 1/E01.zh.srt": b"one",
        "Show/Season 2/Show.S02E01.zh.srt": b"two",
    }


def test_batch_task_keeps_same_named_direct_subtitles_from_different_seasons(
    tmp_path, monkeypatch, _test_database
):
    filelist = [
        AssrtFileListItem(f="E01.zh.srt", url="https://sub.example/season-1/E01.zh.srt"),
        AssrtFileListItem(f="E01.zh.srt", url="https://sub.example/season-2/E01.zh.srt"),
    ]
    detail = AssrtSubDetail(id=124, native_name="Show", filelist=filelist)
    items = [(0, "Show/Season 1/E01.zh.srt"), (1, "Show/Season 2/E01.zh.srt")]
    task_id, library = run_subtitle_task(
        tmp_path, monkeypatch, detail, items, {filelist[0].url: b"one", filelist[1].url: b"two"}
    )

    assert [(library / Path(name)).read_bytes() for _, name in items] == [b"one", b"two"]
    assert db.get_download_task_by_id(task_id)["taskStatus"] == "completed"
    assert {ft["file_status"] for ft in db.get_file_tasks(task_id)} == {"completed"}


def test_batch_task_recovers_missing_direct_link_from_release(tmp_path, monkeypatch, _test_database):
    import requests

    pack = tmp_path / "subtitles.zip"
    with zipfile.ZipFile(pack, "w") as archive:
        archive.writestr("Season 1/E01.zh.srt", "season one")
        archive.writestr("Season 2/E01.zh.srt", "season two")
        archive.writestr("unselected.ass", "unselected")
    entry = AssrtFileListItem(f="Season 2/E01.zh.srt", url="https://sub.example/missing.srt")
    detail = AssrtSubDetail(id=126, filename="subtitles.zip", url="https://sub.example/subtitles.zip", filelist=[entry])
    requested_urls = []

    class Downloads(dict):
        def __getitem__(self, url):
            requested_urls.append(url)
            if url == entry.url:
                response = requests.Response()
                response.status_code = 404
                response.raise_for_status()
            return super().__getitem__(url)

    task_id, library = run_subtitle_task(
        tmp_path, monkeypatch, detail, [(0, "Show/Renamed.zh.srt")],
        Downloads({detail.url: pack.read_bytes()}),
    )

    assert requested_urls == [entry.url, detail.url]
    assert db.get_download_task_by_id(task_id)["taskStatus"] == "completed"
    assert {p.relative_to(library).as_posix(): p.read_bytes() for p in library.rglob("*") if p.is_file()} == {
        "Show/Renamed.zh.srt": b"season two",
    }


def test_batch_task_reports_unreadable_archive(tmp_path, monkeypatch, _test_database):
    detail = AssrtSubDetail(
        id=125,
        native_name="Show",
        filename="broken.rar",
        url="https://sub.example/broken.rar",
    )
    task_id, library = run_subtitle_task(
        tmp_path, monkeypatch, detail, [(None, "Show/broken.rar")],
        {detail.url: b"not an archive"},
    )

    assert db.get_download_task_by_id(task_id)["taskStatus"] == "error"
    [file_task] = db.get_file_tasks(task_id)
    assert file_task["file_status"] == "failed"
    assert "无法读取压缩包" in file_task["errorMessage"]
    assert not library.exists()
