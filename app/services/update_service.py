import hashlib
import logging
import os
import platform
import re
import shutil
import tarfile
import tempfile
import threading
import time
from pathlib import Path, PurePosixPath

import requests
from fastapi import HTTPException

from app.core.logging_config import exception_summary
from app.core.update_state import BUSY_PHASES, UPDATE_DIR_ENV, UpdateState
from app.core.version import get_version

try:
    import fcntl
except ImportError:
    fcntl = None

logger = logging.getLogger(__name__)
REPOSITORY = "PolarWS/ZongziBay"
MAX_RELEASE_BYTES = 1_500_000_000
MAX_UNPACKED_BYTES = 2_500_000_000
MAX_RELEASE_FILES = 30_000
DOWNLOAD_CHUNK_BYTES = 1024 * 1024
VERSION_PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-([a-zA-Z]+)[.-]?(\d+))?(?:\+[\w.-]+)?$")
PRERELEASE_ORDER = {"dev": 0, "a": 1, "alpha": 1, "b": 2, "beta": 2, "rc": 3, "pre": 3, "preview": 3}


def version_key(value: str) -> tuple[int, int, int, int, int, int]:
    match = VERSION_PATTERN.fullmatch(value)
    if not match:
        raise ValueError("无效的版本号")
    major, minor, patch = (int(match.group(index)) for index in (1, 2, 3))
    label = match.group(4)
    if label is None:
        return major, minor, patch, 1, 0, 0
    stage = PRERELEASE_ORDER.get(label.lower())
    if stage is None:
        raise ValueError("不支持的预发布版本号")
    return major, minor, patch, 0, stage, int(match.group(5))


def update_directory() -> Path:
    return Path(os.environ.get(UPDATE_DIR_ENV, "/app/config/updates")).resolve()


def architecture_asset() -> str:
    architecture = platform.machine().lower()
    architecture = {"x86_64": "amd64", "aarch64": "arm64"}.get(architecture, architecture)
    if architecture not in {"amd64", "arm64"}:
        raise HTTPException(status_code=400, detail=f"不支持当前设备架构: {architecture}")
    return f"zongzibay_{architecture}.tar.gz"


def copy_release(archive: Path, destination: Path, current_version: str, target_version: str) -> None:
    archive_root = "zongzibay"
    required = {"requirements.txt", "VERSION", "entrypoint.sh"}
    payload_roots = {("app",), ("sql",), ("web", ".output", "public")}
    seen: set[str] = set()
    size = 0
    with tarfile.open(archive, mode="r:*") as bundle:
        members = bundle.getmembers()
        if len(members) > MAX_RELEASE_FILES:
            raise ValueError("更新包内文件数量超出限制")
        for member in members:
            path = PurePosixPath(member.name)
            if path.parts == (archive_root,) and member.isdir():
                continue
            if path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0] != archive_root:
                raise ValueError("更新包内含有非法文件路径")
            parts = path.parts[1:]
            if parts in {("web",), ("web", ".output")} and member.isdir():
                continue
            if not parts or not (
                (len(parts) == 1 and parts[0] in required)
                or any(parts[:len(root)] == root for root in payload_roots)
            ):
                raise ValueError("更新包内含有非应用文件")
            if not (member.isfile() or member.isdir()):
                raise ValueError("更新包内含有不支持的文件类型")
            if member.isfile():
                size += member.size
                if size > MAX_UNPACKED_BYTES:
                    raise ValueError("更新包解压后超过大小限制")
                if len(parts) == 1 and parts[0] in seen:
                    raise ValueError("更新包内含有重复文件")
                if len(parts) == 1:
                    seen.add(parts[0])
        if seen != required:
            raise ValueError("更新包缺少启动所需文件")
        for expected in payload_roots:
            if not any(member.isfile() and PurePosixPath(member.name).parts[1:1 + len(expected)] == expected for member in members):
                raise ValueError(f"更新包缺少运行文件: {'/'.join(expected)}")
        bundle.extractall(destination, members=members, filter="data")
    packaged = destination / archive_root
    for item in ("app", "sql", "web/.output/public"):
        if not (packaged / item).is_dir():
            raise ValueError(f"更新包缺少目录: {item}")
    packaged_version = (packaged / "VERSION").read_text(encoding="utf-8").strip()
    if version_key(packaged_version) != version_key(target_version) or version_key(packaged_version) <= version_key(current_version):
        raise ValueError("更新包版本与 GitHub Release 不符，或不高于当前版本")
    for item in list(packaged.iterdir()):
        os.replace(item, destination / item.name)
    packaged.rmdir()


class UpdateService:
    def __init__(self):
        self.thread_lock = threading.Lock()
        self.release_cache: tuple[float, object] | None = None

    def releases(self) -> list[dict]:
        now = time.monotonic()
        if self.release_cache is not None and now - self.release_cache[0] < 60:
            return self.release_cache[1]
        response = requests.get(f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=30", timeout=(5, 10))
        response.raise_for_status()
        self.release_cache = (now, response.json())
        return self.release_cache[1]

    def status(self) -> dict:
        directory = update_directory()
        state = UpdateState.read(directory) if (directory / "state.json").exists() else UpdateState()
        version = get_version()
        latest_version = None
        try:
            asset_name = architecture_asset()
            for release in self.releases():
                if any(asset.get("name") == asset_name for asset in release.get("assets", [])):
                    tag = release.get("tag_name", "")
                    candidate = tag.removeprefix("v")
                    if version_key(candidate) >= version_key(version):
                        latest_version = candidate
                    break
        except (requests.RequestException, ValueError, HTTPException) as exc:
            logger.debug("在线更新检查失败 version=%s error=%s", version, exception_summary(exc))
        return {"current_version": version, "latest_version": latest_version, **state.__dict__}

    def start(self) -> dict:
        if fcntl is None or not Path("/proc/self/mountinfo").is_file():
            raise HTTPException(status_code=400, detail="在线更新仅支持 Linux Docker 容器")
        directory = update_directory()
        with self.thread_lock:
            directory.mkdir(parents=True, exist_ok=True)
            lock = open(directory / "update.lock", "a+b")
            try:
                try:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise HTTPException(status_code=409, detail="更新已在进行中") from exc
                try:
                    state = UpdateState.read(directory)
                except (OSError, ValueError, TypeError) as exc:
                    raise HTTPException(status_code=500, detail="更新状态文件无效") from exc
                if state.phase in BUSY_PHASES:
                    raise HTTPException(status_code=409, detail="更新已在进行中")
                if not os.access(directory, os.W_OK):
                    raise HTTPException(status_code=400, detail="当前安装目录不可写，无法在线更新")
                state = UpdateState(active_slot=state.active_slot, phase="downloading", message="正在检查 GitHub Release")
                state.write(directory)
                logger.info("在线更新已启动 version=%s", get_version())
                threading.Thread(target=self.run, args=(directory,), name="release-updater", daemon=True).start()
                return self.status()
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
                lock.close()

    def run(self, directory: Path) -> None:
        try:
            with open(directory / "update.lock", "a+b") as lock:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                self._download_and_install(directory)
        except Exception as exc:
            if isinstance(exc, requests.RequestException):
                logger.error("在线更新请求失败 error=%s", exception_summary(exc))
            else:
                logger.exception("在线更新失败")
            try:
                self.save(directory, phase="error", message=str(exc)[:500])
            except OSError:
                logger.exception("保存在线更新失败状态时出错")
        finally:
            for staged_release in directory.glob(".release-*"):
                if staged_release.is_dir():
                    shutil.rmtree(staged_release, ignore_errors=True)

    def _download_and_install(self, directory: Path) -> None:
        releases = self.releases()
        asset_name = architecture_asset()
        release = next((item for item in releases if any(asset.get("name") == asset_name for asset in item.get("assets", []))), None)
        if release is None:
            raise ValueError("GitHub 尚未发布包含当前设备架构更新包的 Release")
        tag = release.get("tag_name", "")
        target_version = tag.removeprefix("v") if tag.startswith("v") else tag
        try:
            target = version_key(target_version)
            current = version_key(get_version())
        except ValueError as exc:
            raise ValueError("GitHub Release 或当前应用的版本号无效") from exc
        if target <= current:
            raise ValueError("当前已是最新正式版本")
        asset = next((item for item in release.get("assets", []) if item.get("name") == asset_name), None)
        if not asset or not str(asset.get("digest", "")).startswith("sha256:"):
            raise ValueError("最新 GitHub Release 缺少对应架构的更新包或 SHA-256 校验值")
        length = asset.get("size", 0)
        if not isinstance(length, int) or not 0 < length <= MAX_RELEASE_BYTES:
            raise ValueError("GitHub Release 更新包大小不合法")
        self.save(directory, phase="downloading", target_version=target_version, downloaded_bytes=0, total_bytes=length, message="正在从 GitHub 下载更新包")
        response = requests.get(asset["browser_download_url"], stream=True, timeout=(15, 90))
        response.raise_for_status()
        digest = hashlib.sha256()
        archive = directory / "release.tar.partial"
        downloaded = 0
        with response, archive.open("wb") as output:
            for chunk in response.iter_content(chunk_size=DOWNLOAD_CHUNK_BYTES):
                if not chunk:
                    continue
                downloaded += len(chunk)
                if downloaded > length or downloaded > MAX_RELEASE_BYTES:
                    raise ValueError("下载文件超过 GitHub Release 声明的大小")
                digest.update(chunk)
                output.write(chunk)
                self.save(directory, phase="downloading", target_version=target_version, downloaded_bytes=downloaded, total_bytes=length, message="正在从 GitHub 下载更新包")
        if downloaded != length or digest.hexdigest() != asset["digest"].removeprefix("sha256:"):
            raise ValueError("下载完成但文件大小或 SHA-256 校验失败")
        self.save(directory, phase="verifying", target_version=target_version, downloaded_bytes=downloaded, total_bytes=length, message="已校验更新包，正在准备新版本")
        state = UpdateState.read(directory)
        slot = state.next_slot()
        previous_slot = state.active_slot
        slot_directory = directory / slot
        if slot_directory.exists():
            shutil.rmtree(slot_directory)
        staging = Path(tempfile.mkdtemp(prefix=f".release-{slot}-", dir=directory))
        copy_release(archive, staging, get_version(), target_version)
        archive.unlink()
        for name in ("app", "sql", "web", "VERSION"):
            if not (staging / name).exists():
                raise ValueError(f"更新后缺少必要文件: {name}")
        (staging / "VERSION").write_text(f"{target_version}\n", encoding="utf-8")
        if slot_directory.exists():
            shutil.rmtree(slot_directory)
        os.replace(staging, slot_directory)
        state = UpdateState(slot, target_version, "restarting", downloaded, length, "新版本已就绪，正在重启容器", previous_slot)
        state.write(directory)
        logger.info("更新包已验证并安装，即将重启 current_version=%s target_version=%s slot=%s",
                    get_version(), target_version, slot)
        threading.Timer(1, os._exit, args=(75,)).start()

    @staticmethod
    def save(directory: Path, **values) -> None:
        previous = UpdateState.read(directory)
        state = UpdateState(**{**previous.__dict__, **values})
        state.write(directory)


update_service = UpdateService()
